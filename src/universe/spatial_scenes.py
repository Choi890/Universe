"""Published nearby-galaxy coordinates and inspectable local 3D scenes."""

from dataclasses import dataclass
from functools import cached_property
import json
import math
from pathlib import Path
from urllib.parse import quote
import webbrowser

import numpy as np

from .camera_motion import (
    DRAG_THRESHOLD, ORBIT_HINT, ease_zoom,
    ScreenOrbit, approach_offset, blend_orientation, flight_progress, keyboard_turn,
    scaled_flight_duration, track_arrival_target, wheel_zoom_multiplier,
)
from .ephemeris import SOLAR_FLUX_AT_1_AU
from .galactic_center import (
    EARLY_TINT, LATE_TINT, SGR_A_HOST, eht_image_width_au, load_s_stars, orbital_speed_kms,
    shadow_radius_au,
)
from .galaxy_geometry import galaxy_cloud
from .galaxy_volume import EmissionPlate, MILKY_WAY_PLATE
from .light import focal_pixels, galaxy_light, style_light_points
from .orbits import solve_kepler_radians


HUBBLE = "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/"
FORNAX = "https://chandra.si.edu/photo/2019/fornax/"
VIRGO_SURVEY = "https://doi.org/10.1088/0004-637X/694/1/556"
PC_TO_LY = 3.261563777
SOLAR_RADIUS_AU = 695_700 / 149_597_870.7
EARTH_RADIUS_M = 6_378_100.0
EARTH_RADIUS_AU = EARTH_RADIUS_M / 149_597_870_700.0
EARTH_GM = 3.986004e14  # IAU nominal terrestrial mass parameter, m³/s²
GRAVITATIONAL_CONSTANT = 6.67430e-11  # m³ kg⁻¹ s⁻²
STEFAN_BOLTZMANN = 5.670374419e-8  # W/m²/K⁴
SCIENCE_DIR = Path(__file__).resolve().parents[2] / "assets" / "science"
SYSTEMS_FILE = SCIENCE_DIR / "planet_systems.json"
DEEP_FILE = SCIENCE_DIR / "deep_sky.npz"
FLOWS_SOURCE = "https://doi.org/10.26093/cds/vizier.19440094"
S_STARS_SOURCE = "https://doi.org/10.3847/1538-4357/aa5c41"
AU_LIGHT_HOURS = 149_597_870.7 / 299_792.458 / 3600


# Optical-band eclipse measurements, with one-sigma uncertainties.
OPTICAL_ALBEDOS = {
    "hd189733b": (0.076, 0.016, "CHEOPS"),  # Krenn et al. 2023, 10.1051/0004-6361/202245016
    "hd209458b": (0.096, 0.016, "CHEOPS"),  # Brandeker et al. 2022, 10.1051/0004-6361/202243082
    "kepler-7b": (0.350, 0.020, "Kepler"),  # Demory et al. 2013, 10.1088/2041-8205/776/2/L25
}


def significant(value, digits=4):
    """Thousands-grouped value to a few significant figures.

    Catalogue luminosities carry only a few significant figures; printing
    more also lets float jitter in the camera-tracked distance rewrite the
    HUD text, and so rebuild its glyphs, every frame.
    """
    if value == 0 or not math.isfinite(value):
        return f"{value:,.0f}"
    value = round(value, digits - 1 - math.floor(math.log10(abs(value))))
    decimals = max(0, digits - 1 - math.floor(math.log10(abs(value))))
    return f"{value:,.{decimals}f}"


@dataclass(frozen=True)
class NearbyGalaxy:
    key: str
    name: str
    radec: tuple
    distance_mly: float
    diameter_ly: float
    family: str
    source: str
    viewing_angles: tuple | None = None
    optical_axis_ratio: float | None = None


@dataclass(frozen=True)
class Exoplanet:
    name: str
    axis: float
    radius: float | None
    period: float
    eccentricity: float | None
    phase: float
    entity: object
    transit_bjd: float | None = None
    periastron_degrees: float = 0.0
    inclination_degrees: float | None = None
    earth_masses: float | None = None
    calculated_element: str | None = None

    @cached_property
    def optical_albedo(self):
        return OPTICAL_ALBEDOS.get("".join(self.name.casefold().split()))

    @property
    def surface_physics(self):
        if self.earth_masses is None or self.radius is None:
            return None
        radius_m = self.radius * EARTH_RADIUS_M
        gm = self.earth_masses * EARTH_GM
        return gm / radius_m**2, math.sqrt(2 * gm / radius_m) / 1000

    def orbital_irradiance(self, flux_at_1_au):
        """Return minimum, time-weighted mean and maximum flux for the catalogued ellipse."""
        eccentricity = self.eccentricity
        if flux_at_1_au is None or eccentricity is None or not 0 <= eccentricity < 1:
            return None
        reference = flux_at_1_au / self.axis**2
        return (reference / (1 + eccentricity)**2,
                reference / math.sqrt(1 - eccentricity**2),
                reference / (1 - eccentricity)**2)

    @property
    def bulk_density(self):
        """Mean density in g/cm³ assuming a sphere at the catalogued radius."""
        if self.earth_masses is None or self.radius is None:
            return None
        mass = self.earth_masses * EARTH_GM / GRAVITATIONAL_CONSTANT
        volume = (4 / 3) * math.pi * (self.radius * EARTH_RADIUS_M)**3
        return mass / volume / 1000

    def position(self, eccentric_anomaly):
        eccentricity = self.eccentricity or 0
        x = self.axis * (np.cos(eccentric_anomaly) - eccentricity)
        z = self.axis * np.sqrt(1 - eccentricity ** 2) * np.sin(eccentric_anomaly)
        angle = math.radians(self.periastron_degrees)
        along_plane = x * math.sin(angle) + z * math.cos(angle)
        inclination = math.radians(90 if self.inclination_degrees is None else self.inclination_degrees)
        return (x * math.cos(angle) - z * math.sin(angle),
                along_plane * math.cos(inclination), along_plane * math.sin(inclination))

    def orbit_vertices(self):
        eccentric_anomaly = np.linspace(0.0, math.tau, 129)
        if self.eccentricity:
            # Uniform true-anomaly samples add detail near the star, where a
            # small change in distance can be large in a close camera view.
            e = self.eccentricity
            half_angle = eccentric_anomaly[1:-1] * .5
            near_star = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(half_angle),
                                       np.sqrt(1 + e) * np.cos(half_angle))
            eccentric_anomaly = np.union1d(eccentric_anomaly, near_star)
        return list(zip(*self.position(eccentric_anomaly)))

    def mean_anomaly(self, julian_date, elapsed_days):
        if self.transit_bjd is None:
            return self.phase + 360 * (elapsed_days % self.period) / self.period
        elapsed = (julian_date - self.transit_bjd + elapsed_days) % self.period
        return self.transit_mean_degrees + 360 * elapsed / self.period

    @cached_property
    def transit_mean_degrees(self):
        eccentricity = self.eccentricity or 0
        periastron = math.radians(self.periastron_degrees)
        true_anomaly = math.pi / 2 - periastron
        if eccentricity and self.inclination_degrees not in (None, 90):
            sin_i_squared = math.sin(math.radians(self.inclination_degrees)) ** 2

            def projected_slope(anomaly):
                longitude = anomaly + periastron
                projection = 1 - sin_i_squared * math.sin(longitude) ** 2
                return (2 * eccentricity * math.sin(anomaly) * projection
                        - (1 + eccentricity * math.cos(anomaly)) * sin_i_squared * math.sin(2 * longitude))

            # Locate the local minimum near inferior conjunction, with the
            # planet on the near side throughout the bracket.
            for subdivisions in range(9, -1, -1):
                width = (math.pi / 4) / (2 ** subdivisions)
                lower, upper = true_anomaly - width, true_anomaly + width
                if not projected_slope(lower) < 0 < projected_slope(upper):
                    continue
                for _ in range(44):
                    middle = (lower + upper) / 2
                    if projected_slope(middle) > 0:
                        upper = middle
                    else:
                        lower = middle
                true_anomaly = (lower + upper) / 2
                break
        eccentric_anomaly = math.atan2(math.sqrt(1 - eccentricity**2) * math.sin(true_anomaly),
                                       eccentricity + math.cos(true_anomaly))
        return math.degrees(eccentric_anomaly - eccentricity * math.sin(eccentric_anomaly))

    @property
    def apastron(self):
        return self.axis * (1 + (self.eccentricity or 0))


# NED object positions (ICRS). Distances follow the linked Hubble releases or
# the ACS Fornax/Virgo SBF surveys. Model cutoffs are approximate optical extents.
GALAXIES = (
    NearbyGalaxy("M31", "M31 · 안드로메다은하", (10.684708, 41.26875), 2.5, 152_000, "spiral",
                 "https://science.nasa.gov/missions/hubble/hubble-zooms-into-the-rosy-tendrils-of-andromeda/", (77, 35)),
    NearbyGalaxy("M33", "M33 · 삼각형자리은하", (23.46208, 30.66022), 3, 60_000, "triangulum",
                 "https://www.eso.org/public/images/eso1424a/", (54, 23)),
    NearbyGalaxy("M32", "M32 · NGC 221", (10.674270, 40.865170), 2.50, 5818, "elliptical",
                 HUBBLE + "messier-32/", (0, -20), 6 / 8),
    NearbyGalaxy("M110", "M110 · NGC 205", (10.091905, 41.685419), 2.69, 13302, "elliptical",
                 HUBBLE + "messier-110/", (0, -15), 10 / 17),
    NearbyGalaxy("M87", "M87 · 처녀자리은하단", (187.705930, 12.391123), 54, 132_000, "elliptical",
                 HUBBLE + "messier-87/"),
    NearbyGalaxy("M49", "M49 · 처녀자리은하단", (187.444990, 8.000411), 56, 157_000, "elliptical",
                 "https://science.nasa.gov/missions/hubble/hubble-captures-the-brilliant-heart-of-a-massive-galaxy/"),
    NearbyGalaxy("NGC 1399", "NGC 1399 · 화로자리은하단", (54.62094, -35.45066), 68, 130_000, "elliptical", FORNAX),
    NearbyGalaxy("NGC 1404", "NGC 1404 · 화로자리은하단", (54.71628, -35.59435), 66, 82_000, "elliptical", FORNAX),
)
# Image centre (RA, Dec), field of view in arcminutes, and clockwise north angle.
GALAXY_MOSAICS = {
    "M31": ("m31_heic1112f.jpg", (10.7523333, 41.2596417), (361.93, 234.08), -1.9, .08),
    "M33": ("m33_eso1424a.jpg", (23.4671667, 30.6739361), (68.01, 57.04), -90.0, .07),
}
CLUSTERS = (
    ("Virgo", "처녀자리은하단", ("M87", "M49"), VIRGO_SURVEY),
    ("Fornax", "화로자리은하단", ("NGC 1399", "NGC 1404"), VIRGO_SURVEY),
)


class SpatialScenes:
    def __init__(self, view, equatorial_to_galactic, star_points):
        self.view = view
        self.solar = view.solar
        self.camera = view.camera
        self.star_points = star_points
        self.deep = self.solar.Entity(parent=view.root, enabled=False)
        self.system = self.solar.Entity(parent=view.root, enabled=False)
        self.mode = None
        self.map_return_rotation = None
        self.zoom_distance = None
        self.drag = ScreenOrbit()
        self.deep_index = -1
        self.deep_rendered = {}
        self.deep_labels = []
        self.system_host = ""
        self.system_objects = []
        self.system_index = 0
        self.system_days = 0.0
        self.system_playing = False
        self.system_orbits_pinned = False
        self.system_pointer_start = None
        self.system_pointer_dragged = False
        self.center_mode = False
        self.center_data = None
        tables = json.loads(SYSTEMS_FILE.read_text(encoding="utf-8")) if SYSTEMS_FILE.is_file() else {}
        self.systems = {name.casefold(): (name, data) for name, data in tables.get("systems", {}).items()}
        self.planet_names = {
            "".join(planet[0].casefold().split()): (host, index + 2)
            for host, record in self.systems.values()
            for index, planet in enumerate(record[2])
        }
        self.unavailable_orbits = {
            "".join(name.casefold().split()): (name, record, None) if isinstance(record, str) else (name, *record)
            for name, record in tables.get("unavailable_orbits", {}).items()
        }
        self.catalogue_nodes = {}
        self.convert = equatorial_to_galactic
        self.positions = np.array([
            equatorial_to_galactic(*target.radec, target.distance_mly / PC_TO_LY)[[0, 2, 1]]
            for target in GALAXIES
        ])
        self.transforms = [self.disk_transform(target, equatorial_to_galactic) for target in GALAXIES]
        self.targets = [target.name for target in GALAXIES] + [name for _, name, _, _ in CLUSTERS]
        self.aliases = [target.key.casefold() for target in GALAXIES] + [key.casefold() for key, _, _, _ in CLUSTERS]
        for name in (target.name.split(" · ", 1)[0] for target in GALAXIES):
            self.deep_labels.append(self.solar.Text(parent=view.ui, text=name, origin=(0, 0), scale=.65,
                                                    background=True, enabled=False))

    @staticmethod
    def disk_transform(target, convert):
        if target.viewing_angles is None:
            return np.identity(3)
        ra, dec = target.radec
        sight = convert(ra, dec, 1)[[0, 2, 1]]
        east = convert(ra + 90, 0, 1)[[0, 2, 1]]
        north = convert(ra + 180, 90 - dec, 1)[[0, 2, 1]]
        inclination, position = np.radians(target.viewing_angles)
        major = north * np.cos(position) + east * np.sin(position)
        sky_minor = east * np.cos(position) - north * np.sin(position)
        minor = sky_minor * np.cos(inclination) + sight * np.sin(inclination)
        return np.array((major, np.cross(minor, major), minor))

    def close(self):
        self.mode = None
        self.arrival = None
        self.system_pointer_start = None
        self.deep.enabled = self.system.enabled = False
        for label in self.deep_labels:
            label.enabled = False

    def search(self, query):
        normalized = query.replace(" ", "")
        for index, alias in enumerate(self.aliases):
            label = self.targets[index].casefold().split(" · ")[-1]
            if normalized in {alias.replace(" ", ""), label.replace(" ", "")}:
                self.open_deep(index)
                return True
        if query in self.systems:
            if self.mode == "system" and self.system_host.casefold() == query:
                self.begin_arrival(True)
                self.select_system_target(0)
                return True
            return self.view.approach_system(query) or self.open_system(query)
        target = self.planet_names.get("".join(query.split()))
        if target is None:
            return False
        host, index = target
        if self.mode != "system" or self.system_host != host:
            if self.view.approach_system(host, index):
                return True
        return self.inspect_system(host, index)

    def inspect_system(self, host, index=None):
        if index is None:
            return self.open_system(host)
        if self.mode != "system" or self.system_host != host:
            if not self.open_system(host):
                return False
            # Start from the system overview without discarding the map view.
            start, _, _ = self.arrival
            _, _, orientation = start
            offset = orientation.xform(self.solar.Vec3(0, 0, -self.distance))
            self.arrival = ((np.zeros(3), offset, orientation), 0.0, None)
        else:
            self.begin_arrival(True)
        self.select_system_target(index)
        return True

    def open_deep(self, index=-1):
        self.view.close_observation()
        self.remember_map_orientation()
        self.begin_arrival(self.mode == "deep")
        self.mode = "deep"
        self.system.enabled = False
        self.deep.enabled = True
        if not self.deep_rendered:
            self.build_catalogue()
            center = np.array(tuple(self.view.galaxy_geometry.position)) / 1e6
            positions, colors = galaxy_cloud(.018, count=85_000)
            self.deep_rendered["Milky Way"] = galaxy_light(
                self.deep, "Milky Way in Local Group", positions, colors, .018, center,
                self.view.point_shader, self.star_points, local_center=center, plate=MILKY_WAY_PLATE)
            for i, target in enumerate(GALAXIES):
                radius = target.diameter_ly / PC_TO_LY / 2e6
                positions, colors = galaxy_cloud(radius, family=target.family, seed=23 + i, count=150_000)
                if target.optical_axis_ratio is not None:
                    # Align the modeled short axis to the observed apparent width.
                    positions[:, 2] *= target.optical_axis_ratio / .81
                positions = positions @ self.transforms[i]
                plate = self.observed_disk_emission(target, radius, self.transforms[i][1])
                self.deep_rendered[i] = galaxy_light(
                    self.deep, target.key, positions, colors, radius, self.positions[i],
                    self.view.point_shader, self.star_points, local_center=self.positions[i], plate=plate)
        self.deep_index = index
        self.yaw, self.pitch = -18.0, 27.0
        self.drag.reset()
        if index == -1:
            self.focus = np.array((0.0, 4.0, 0.0))
            self.distance = 36.0
        elif index < len(GALAXIES):
            self.focus = self.positions[index]
            self.distance = GALAXIES[index].diameter_ly / PC_TO_LY / 1e6 * 1.33
            direction = -self.focus / np.linalg.norm(self.focus)
            self.yaw = math.degrees(math.atan2(direction[0], -direction[2]))
            self.pitch = math.degrees(math.asin(direction[1]))
        else:
            cluster = index - len(GALAXIES)
            members = self.cluster_positions[cluster]
            self.focus = members.mean(axis=0)
            extent = np.linalg.norm(members - self.focus, axis=1)
            self.distance = float(np.quantile(extent, .94) * 2.9)

    def remember_map_orientation(self):
        if self.mode is None:
            self.map_return_rotation = self.camera.getQuat()

    def begin_arrival(self, same_scale):
        start = None
        if same_scale and self.rendered_focus is not None:
            focus = self.rendered_focus
            start = (focus, self.camera.position - self.solar.Vec3(*focus), self.camera.getQuat())
        if not same_scale:
            self.rendered_focus = None
            start = (None, None, self.camera.getQuat())
        self.zoom_distance = None
        self.arrival = (start, 0.0, None)

    def observed_disk_emission(self, target, radius, normal):
        mosaic = GALAXY_MOSAICS.get(target.key)
        if mosaic is None:
            return None
        filename, (ra, dec), field, north_angle, background = mosaic
        north = self.convert(ra + 180, 90 - dec, 1)[[0, 2, 1]]
        east = self.convert(ra + 90, 0, 1)[[0, 2, 1]]
        angle = np.radians(north_angle)
        right = north * np.sin(angle) - east * np.cos(angle)
        up = north * np.cos(angle) + east * np.sin(angle)
        distance = target.distance_mly / PC_TO_LY
        widths = 2 * distance * np.tan(np.radians(np.array(field) / 120))
        offset = (self.convert(*target.radec, distance) - self.convert(ra, dec, distance))[[0, 2, 1]]
        origin = (.5 + (offset @ right) / widths[0], .5 + (offset @ up) / widths[1])
        return EmissionPlate(
            SCIENCE_DIR / filename,
            tuple(map(float, right * radius / widths[0])), tuple(map(float, up * radius / widths[1])),
            tuple(map(float, normal)), tuple(map(float, origin)), math.cos(math.radians(target.viewing_angles[0])), background,
        )

    def build_catalogue(self):
        positions_by_key = {galaxy.key: position for galaxy, position in zip(GALAXIES, self.positions)}
        self.cluster_positions = [np.array([positions_by_key[key] for key in members])
                                  for _, _, members, _ in CLUSTERS]
        if not DEEP_FILE.is_file():
            return
        with np.load(DEEP_FILE, allow_pickle=False) as data:
            flows = data["flows"]
            positions = self.convert(*flows[:, :3].T).T[:, (0, 2, 1)]
            members = flows[:, 3] > 1
            for name, mask, tint, size in (("Field galaxies", ~members, (126, 161, 213), 1.0),
                                           ("Galaxy groups", members, (227, 188, 137), 2.0)):
                geometry = self.star_points(self.deep, name, positions[mask],
                                            np.tile((*tint, 255), (mask.sum(), 1)), size)
                self.catalogue_nodes[name] = style_light_points(geometry, self.view.point_shader, 0, .55, 1.2, 2.6)
            for i, key in enumerate(("virgo", "fornax")):
                positions = self.convert(*data[key].T).T[:, (0, 2, 1)]
                self.cluster_positions[i] = positions
                self.catalogue_nodes[key] = self.star_points(self.deep, key, positions,
                                                              np.tile((152, 203, 249, 255), (len(positions), 1)), 4.0)

    def open_system(self, host):
        if host == SGR_A_HOST:
            return self.open_center()
        target = self.systems.get(host.casefold())
        if target is None:
            return False
        from panda3d.core import TransparencyAttrib
        from ursina import Mesh, destroy

        self.view.close_observation()
        self.remember_map_orientation()
        self.close()
        self.mode, self.system.enabled = "system", True
        self.center_mode = False
        self.begin_arrival(False)
        for child in tuple(self.system.children):
            destroy(child)
        self.system_host, (radius, temperature, planets, *stellar_luminosity) = target
        if not temperature:
            tint = (225, 225, 225)
        elif temperature < 4200:
            tint = (249, 166, 112)
        elif temperature < 6600:
            tint = (247, 227, 205)
        else:
            tint = (195, 218, 250)
        self.system_star_radius = radius * SOLAR_RADIUS_AU if radius is not None else None
        log_luminosity = stellar_luminosity[0] if stellar_luminosity else None
        self.system_flux_at_1_au = None
        self.system_flux_source = ""
        if log_luminosity is not None:
            self.system_flux_at_1_au = SOLAR_FLUX_AT_1_AU * 10 ** log_luminosity
            self.system_flux_source = "카탈로그 광도"
        elif temperature and self.system_star_radius is not None:
            self.system_flux_at_1_au = STEFAN_BOLTZMANN * temperature**4 * self.system_star_radius**2
            self.system_flux_source = "반지름·유효온도"
        if self.system_star_radius is not None:
            # Globe meshes wind inward like the solar bodies': draw both faces,
            # or the horizon culler removes the only faces left to see.
            self.solar.Entity(parent=self.system, model=self.solar.new_sphere_model(),
                              scale=self.system_star_radius, double_sided=True,
                              color=self.solar.rgb(*tint), shader=self.solar.unlit_shader)
        self.system_objects = []
        self.orbit_lines = []
        self.system_index, self.system_days, self.system_playing = 0, 0.0, False
        for i, (name, axis, radius, period, *elements) in enumerate(planets):
            body = self.solar.Entity(parent=self.system)
            if radius is not None:
                body.model = self.solar.new_sphere_model()
                body.double_sided = True
                body.scale = radius * EARTH_RADIUS_AU
                body.shader = self.view.exoplanet_shader
                body.set_shader_input("stellar_tint", tuple(channel / max(tint) for channel in tint))
                body.set_shader_input("irradiance_ratio", 1.0)
            else:
                marker = self.star_points(body, name, np.zeros((1, 3)), [(135, 195, 245, 255)], 2)
                style_light_points(marker, self.view.point_shader, 0, .85, 5., 5.)
            eccentricity = elements[0] if elements else None
            transit, periastron = elements[1:3] if len(elements) >= 3 else (None, 0.0)
            inclination = elements[3] if len(elements) >= 4 else None
            mass = elements[4] if len(elements) >= 5 else None
            calculated_element = elements[5] if len(elements) >= 6 else None
            planet = Exoplanet(
                name, axis, radius, period, eccentricity, i * 137.5, body,
                transit, periastron, inclination, mass, calculated_element,
            )
            if radius is not None:
                reflectance = planet.optical_albedo
                body.set_shader_input("geometric_albedo", reflectance[0] if reflectance else 0.16)
            self.system_objects.append(planet)
            orbit = Mesh(vertices=planet.orbit_vertices(), mode="line", thickness=1)
            line = self.solar.Entity(parent=self.system, model=orbit,
                                     color=self.solar.rgb(71, 98, 132),
                                     shader=self.solar.unlit_shader)
            line.setTransparency(TransparencyAttrib.M_alpha)
            line.setDepthWrite(False)
            self.orbit_lines.append(line)
        self.yaw, self.pitch = 0.0, 67.0
        self.drag.reset()
        self.distance = max(planet.apastron for planet in self.system_objects) * 2.5
        return True

    def open_center(self):
        """Enter the S-star cluster: published orbits around Sgr A*, to scale in AU."""
        if self.center_data is None:
            self.center_data = load_s_stars(self.convert) or False
        if not self.center_data:
            return False
        from panda3d.core import ColorBlendAttrib, TransparencyAttrib
        from ursina import Mesh, destroy

        self.view.close_observation()
        self.remember_map_orientation()
        self.close()
        self.mode, self.system.enabled = "system", True
        self.center_mode = True
        self.begin_arrival(False)
        for child in tuple(self.system.children):
            destroy(child)
        mass, distance_pc, _, stars = self.center_data
        self.system_host = SGR_A_HOST
        self.system_star_radius = shadow_radius_au(mass)
        self.system_flux_at_1_au = None
        self.system_flux_source = ""
        # The shadow: light that would reach us from inside it is captured.
        self.solar.Entity(parent=self.system, model=self.solar.new_sphere_model(),
                          scale=self.system_star_radius, color=self.solar.rgb(0, 0, 0),
                          shader=self.solar.unlit_shader, double_sided=True)
        texture = self.solar.load_texture("sgr_a_eht_ring")
        if texture:
            # EHT 2017 image at its measured angular size, added over the shadow.
            ring = self.solar.Entity(parent=self.system, model="quad", texture=texture, billboard=True,
                                     scale=eht_image_width_au(distance_pc), shader=self.solar.unlit_shader)
            ring.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_one,
                                                 ColorBlendAttrib.O_one))
            ring.setDepthTest(False)
            ring.setDepthWrite(False)
            ring.setBin("fixed", 5)
        self.system_objects = []
        self.orbit_lines = []
        self.system_index, self.system_days, self.system_playing = 0, 0.0, False
        # Point sizes are in pixels: keep the K-band brightness order legible at 4K.
        pixel_scale = max(1.0, self.solar.window.size[1] / 1080)
        for star in stars:
            star.entity = body = self.solar.Entity(parent=self.system)
            tint = EARLY_TINT if star.early else LATE_TINT
            size = float(np.clip(11.0 - (star.k_mag - 10) * 1.1, 5.0, 11.0)) * pixel_scale
            marker = self.star_points(body, star.name, np.zeros((1, 3)), [tint], size)
            style_light_points(marker, self.view.point_shader, 0, 1.6, size, size)
            self.system_objects.append(star)
            orbit = Mesh(vertices=star.orbit_vertices(), mode="line", thickness=1)
            line = self.solar.Entity(parent=self.system, model=orbit,
                                     color=self.solar.rgb(*(channel * 2 // 5 for channel in tint[:3])),
                                     shader=self.solar.unlit_shader)
            line.setTransparency(TransparencyAttrib.M_alpha)
            line.setDepthWrite(False)
            self.orbit_lines.append(line)
        self.yaw, self.pitch = 0.0, 35.0
        self.drag.reset()
        self.select_system_target(0)
        return True

    def select_system_target(self, index):
        self.system_index = index
        if index == 0 and self.center_mode:
            # Frame the inner cluster, the S2 class of orbits, not the outliers.
            self.distance = float(np.median([star.apastron for star in self.system_objects])) * 1.6
        elif index == 1 and self.center_mode:
            self.distance = 4.0
        elif index >= 2 and self.center_mode:
            self.distance = self.system_objects[index - 2].periastron * 4.0
        elif index == 0:

            self.distance = max(planet.apastron for planet in self.system_objects) * 2.5
        elif index == 1:
            self.distance = (self.system_star_radius * 5 if self.system_star_radius is not None
                             else min(planet.apastron for planet in self.system_objects) * 1.5)
        else:
            planet = self.system_objects[index - 2]
            self.distance = (planet.radius * EARTH_RADIUS_AU * 5 if planet.radius is not None
                             else max(0.000015, planet.axis * 0.12))

    def pick_system_target(self):
        camera = self.camera
        x, y = self.solar.cursor_lens_position()
        direction = (camera.forward
                     + camera.right * (x * math.tan(math.radians(camera.lens.getHfov()) * .5))
                     + camera.up * (y * math.tan(math.radians(camera.lens.getVfov()) * .5))).normalized()
        targets = [(1, self.solar.Vec3(0, 0, 0), self.system_star_radius)]
        targets.extend((index, planet.entity.position, (planet.radius or 0.) * EARTH_RADIUS_AU)
                       for index, planet in enumerate(self.system_objects, 2))
        best = (2, float("inf"))
        selected = None
        focal = focal_pixels(camera, self.solar.window)
        for index, position, radius in targets:
            offset = position - camera.position
            depth = offset.dot(direction)
            if radius is None or depth <= 0:
                continue
            pick_radius = max(radius, depth * 4.0 / focal)
            miss_squared = (offset - direction * depth).length_squared()
            if miss_squared > pick_radius**2:
                continue
            exact = radius > 0 and miss_squared <= radius**2
            hit_radius = radius if exact else pick_radius
            half_chord = math.sqrt(hit_radius**2 - miss_squared)
            hit = max(depth - half_chord, camera.clip_plane_near)
            if hit > min(depth + half_chord, camera.clip_plane_far):
                continue
            rank = (not exact, hit)
            if rank < best:
                best, selected = rank, index
        if selected is not None and selected != self.system_index:
            self.begin_arrival(True)
            self.select_system_target(selected)

    def input(self, key):
        if key == "escape":
            self.close()
        elif self.mode == "deep" and key in {"home", "end"}:
            self.open_deep()
            if key == "end":
                self.focus = np.zeros(3)
                self.distance = 650.0
        elif key == "o":
            if self.mode == "system" and self.center_mode:
                webbrowser.open(S_STARS_SOURCE)
            elif self.mode == "system":
                webbrowser.open("https://exoplanetarchive.ipac.caltech.edu/overview/" + quote(self.system_host))
            elif 0 <= self.deep_index < len(GALAXIES):
                webbrowser.open(GALAXIES[self.deep_index].source)
            elif self.deep_index >= len(GALAXIES):
                webbrowser.open(CLUSTERS[self.deep_index - len(GALAXIES)][3])
            else:
                webbrowser.open(FLOWS_SOURCE)
        elif self.mode == "system" and key == "left mouse down":
            mouse = self.solar.mouse
            self.system_pointer_start = (mouse.x, mouse.y)
            self.system_pointer_dragged = False
        elif self.mode == "system" and key == "left mouse up":
            if self.system_pointer_start is not None and not self.system_pointer_dragged:
                x, y = self.system_pointer_start
                mouse = self.solar.mouse
                if math.hypot(mouse.x - x, mouse.y - y) < DRAG_THRESHOLD:
                    self.pick_system_target()
            self.system_pointer_start = None
        elif key in {"page up", "page down"}:
            step = 1 if key == "page down" else -1
            if self.mode == "deep":
                index = (self.deep_index + 1 + step) % (len(self.targets) + 1) - 1
                self.open_deep(index)
            else:
                self.begin_arrival(True)
                self.select_system_target((self.system_index + step) % (len(self.system_objects) + 2))
        elif key in {"scroll up", "scroll down"}:
            target = self.distance if self.zoom_distance is None else self.zoom_distance
            minimum = 0.000015
            if self.mode == "system" and self.system_index:
                radius = self.system_star_radius
                if self.system_index >= 2:
                    planet_radius = self.system_objects[self.system_index - 2].radius
                    radius = None if planet_radius is None else planet_radius * EARTH_RADIUS_AU
                if radius is not None:
                    minimum = max(0.0000002, radius * 1.05)
            maximum = max(self.distance, 1200.0)
            self.zoom_distance = float(np.clip(target * wheel_zoom_multiplier(key == "scroll up"), minimum, maximum))
        elif key == "space" and self.mode == "system":
            self.system_playing = not self.system_playing
        elif key == "l" and self.mode == "system":
            self.system_orbits_pinned = not self.system_orbits_pinned

    def system_text(self):
        """Title, details and controls for an exoplanet system."""
        title = self.system_host
        if self.system_index == 1:
            radius_text = (f"{self.system_star_radius / SOLAR_RADIUS_AU:g} 태양 반지름"
                           if self.system_star_radius is not None else "자료 없음")
            title += f" · 중심별 · 반지름 {radius_text}"
        elif self.system_index >= 2:
            planet = self.system_objects[self.system_index - 2]
            radius_text = f"{planet.radius:g} 지구 반지름" if planet.radius is not None else "자료 없음"
            title = f"{planet.name} · 반지름 {radius_text} · 장반경 {planet.axis:g} AU"
            self.focus = np.array(tuple(planet.entity.position))
        message = (f"NASA Exoplanet Archive · 행성 {len(self.system_objects)}개 · 공개 반지름과 궤도 크기\n"
                   "공개 이심률 적용 · 값이 없는 궤도는 원으로 표시 · 방향·위상·표면 미확인")
        orbit_hint = "L 궤도선 고정 해제" if self.system_orbits_pinned else "L 궤도선 고정"
        controls = (f"클릭 천체 관찰 · {ORBIT_HINT} · PgUp/PgDn 이전·다음 천체 · Esc 지도\n"
                    f"Space 예시 궤도 재생/정지 · {orbit_hint} · O 출처 · Tab 검색")
        live = ""
        if self.system_index >= 2:
            message += "\n" + ("통과 시각 기반 위상 근사" if planet.transit_bjd is not None else "관측 위상 미적용 · 예시 궤도")
            if planet.eccentricity is None:
                message += "\n이심률 미확인 · 원형 근사"
            else:
                message += f"\n공개 이심률 {planet.eccentricity:g}"
            if planet.inclination_degrees is not None:
                message += f" · 공전면 기울기 {planet.inclination_degrees:g}°"
            if planet.calculated_element == "axis":
                message += "\n장반경 · 케플러 법칙으로 추정"
            elif planet.calculated_element == "period":
                message += f"\n공전 주기 {planet.period:g}일 · 케플러 법칙으로 추정"
            albedo = planet.optical_albedo
            if albedo is not None:
                value, error, mission = albedo
                message += f"\n{mission} 광학 기하 반사율 {value:.3f} ± {error:.3f} · 램버트 산란 근사"
            elif planet.radius is not None:
                message += "\n반사율 자료 미적용 · 관찰용 밝기"
            else:
                message += "\n파란 점은 궤도 모델상의 위치 표식"
            if planet.earth_masses is not None:
                message += f"\n질량 {planet.earth_masses:g} 지구 질량"
            if (surface := planet.surface_physics) is not None:
                gravity, escape_speed = surface
                message += f" · 중력 {gravity:.2f} m/s² · 탈출속도 {escape_speed:.2f} km/s"
            if (density := planet.bulk_density) is not None:
                message += f"\n평균 밀도 추정 {density:.3g} g/cm³ · 구형 근사"
            if (irradiance := planet.orbital_irradiance(self.system_flux_at_1_au)) is not None:
                minimum, average, maximum = irradiance
                message += f"\n궤도 평균 {significant(average)} W/m²"
                if planet.eccentricity:
                    message += f" · 원일점 {significant(minimum)} / 근일점 {significant(maximum)} W/m²"
            if self.system_flux_at_1_au is not None and (distance_squared := float(self.focus @ self.focus)) > 0:
                flux = self.system_flux_at_1_au / distance_squared
                live = f"항성 복사량 추정 {significant(flux)} W/m² · {self.system_flux_source}"
        return title, message, controls, live

    def center_text(self):
        """Title, details and controls for the S-star cluster around Sgr A*."""
        mass, distance_pc, source, stars = self.center_data
        live = ""
        year = 2000.0 + (self.solar.start_jd + self.solar.sim_days + self.system_days - 2451545.0) / 365.25
        title = f"궁수자리 A* · S성단 궤도 {len(stars)}개 · {year:.2f}년"
        message = (f"{source} · 거리 {distance_pc / 1000:g} kpc · 질량 {mass / 1e6:.2f}백만 태양질량\n"
                   "관측 위치·시선속도로 맞춘 케플러 궤도 · 파란 점 조기형(B형) · 주황 점 만기형 거성")
        if self.system_index == 1:
            schwarzschild = self.system_star_radius * 2 / math.sqrt(27)
            title = f"궁수자리 A* · 초대질량 블랙홀 · {mass / 1e6:.2f}백만 태양질량"
            message = (f"슈바르츠실트 반지름 {schwarzschild:.3f} AU · 그림자 반지름 {self.system_star_radius:.3f} AU "
                       "(비회전 블랙홀)\nEHT 2017 관측 영상 · 고리 지름 51.8 µas를 실제 크기로 배치 · "
                       "EHT Collaboration 2022")
        elif self.system_index >= 2:
            star = self.system_objects[self.system_index - 2]
            separation = float(np.linalg.norm(tuple(star.entity.position)))
            speed = orbital_speed_kms(star, separation, mass)
            kind = "조기형 B형 주계열성" if star.early else "만기형 거성"
            next_periapsis = star.periapsis_year + math.ceil((year - star.periapsis_year) / star.period_years) \
                * star.period_years
            title = (f"{star.name} · 장반경 {star.axis:,.0f} AU · 주기 {star.period_years:g}년 · "
                     f"이심률 {star.eccentricity:g}")
            message = (f"{kind} · K {star.k_mag:g}등급 · 근점 {star.periastron:,.0f} AU\n"
                       f"공전면 기울기 {star.inclination:g}° · 승교점 {star.node:g}° · 근점 인수 {star.periapsis:g}°")
            live = (f"블랙홀까지 {separation:,.0f} AU (빛으로 {separation * AU_LIGHT_HOURS:,.1f}시간)\n"
                    f"궤도 속도 {speed:,.0f} km/s (광속의 {speed / 2997.92458:.2f}%) · "
                    f"다음 근점 통과 {next_periapsis:.1f}년")
        speed = "재생 중 · 1초에 1년" if self.system_playing else "현재 시점"
        orbit_hint = "L 궤도선 고정 해제" if self.system_orbits_pinned else "L 궤도선 고정"
        controls = (f"클릭 천체 관찰 · {ORBIT_HINT} · PgUp/PgDn 이전·다음 천체 · Esc 지도\n"
                    f"Space 시간 재생/정지 ({speed}) · {orbit_hint} · O 출처 · Tab 검색")
        return title, message, controls, live

    def update(self, dt):
        solar, view = self.solar, self.view
        if self.zoom_distance is not None:
            self.distance = ease_zoom(self.distance, self.zoom_distance, dt)
        if not view.search_panel.enabled:
            self.drag.turn(*keyboard_turn(solar.held_keys, dt))
            mouse = solar.mouse
            if self.mode == "system" and self.system_pointer_start is not None:
                x, y = self.system_pointer_start
                self.system_pointer_dragged |= math.hypot(mouse.x - x, mouse.y - y) >= DRAG_THRESHOLD
            left_drag = mouse.left and (self.mode != "system" or self.system_pointer_dragged)
            if (left_drag or mouse.right) and not mouse.middle:
                self.drag.drag(solar.mouse, solar.window)
        live = ""
        if self.mode == "deep":
            title = "국부 우주 · 은하와 은하단"
            message = "선택한 은하의 관측 좌표와 공개 거리 · 은하 내부는 형태 기반 재구성"
            if 0 <= self.deep_index < len(GALAXIES):
                galaxy = GALAXIES[self.deep_index]
                title = galaxy.name
                message = f"거리 약 {galaxy.distance_mly:g}백만 광년 · ICRS {galaxy.radec[0]:.4f}°, {galaxy.radec[1]:+.4f}°\n형태 기반 3D 재구성"
                if galaxy.optical_axis_ratio is not None:
                    message += f"\n안드로메다 위성은하 · 광학 장축 약 {galaxy.diameter_ly:,}광년"
                if galaxy.key == "M31" and (SCIENCE_DIR / GALAXY_MOSAICS["M31"][0]).is_file():
                    message += "\nESA/Hubble & Digitized Sky Survey 2 · Acknowledgment: Davide De Martin (ESA/Hubble)"
                if galaxy.key == "M33":
                    message += " · ESO/VST 관측 영상 기반 빛 분포"
            elif self.deep_index >= len(GALAXIES):
                cluster = self.deep_index - len(GALAXIES)
                _, title, _, _ = CLUSTERS[cluster]
                message = f"관측 거리로 배치한 표본 은하 {len(self.cluster_positions[cluster])}개 · 시선 거리 오차 포함"
            if self.deep_index == -1 and self.distance >= 100:
                title = "우주 거대 구조 · Cosmicflows-4"
                message = "공개 거리와 방향을 변환한 은하·은하군 위치 · 표본은 하늘의 관측 범위를 따릅니다"
            controls = (f"PgUp/PgDn 은하·은하단 선택 · {ORBIT_HINT} · O 출처 · Tab 검색\n"
                        "Home 국부 우주 · End 거대 구조 · Esc 지도 · B 우리은하 · 1 태양계")
            for name, node in self.catalogue_nodes.items():
                if name in {"Field galaxies", "Galaxy groups"}:
                    gain = .24 + .35 * float(np.clip(self.distance / 5, 0, 1))
                    node.setShaderInput("strength", gain)
                else:
                    node.show() if .08 < self.distance < 75 else node.hide()
            unit = "Mpc"
        else:
            rate = 365.25 if self.center_mode else 1.5
            self.system_days += dt * rate if self.system_playing else 0
            self.focus = np.zeros(3)
            for planet in self.system_objects:
                mean = planet.mean_anomaly(solar.start_jd + solar.sim_days, self.system_days)
                anomaly = solve_kepler_radians(mean, planet.eccentricity or 0)
                planet.entity.position = tuple(float(axis) for axis in planet.position(anomaly))
                if planet.radius is not None and self.system_flux_at_1_au is not None:
                    distance_squared = planet.entity.position.length_squared()
                    if distance_squared > 0:
                        ratio = self.system_flux_at_1_au / (distance_squared * SOLAR_FLUX_AT_1_AU)
                        planet.entity.set_shader_input("irradiance_ratio", ratio)
            if self.center_mode:
                title, message, controls, live = self.center_text()
            else:
                title, message, controls, live = self.system_text()
            if self.system_index >= 2:
                self.focus = np.array(tuple(self.system_objects[self.system_index - 2].entity.position))
            unit = "AU"
        offset = view.orbit_offset(self.yaw, self.pitch) * self.distance
        self.drag.apply(self.camera, self.focus, offset)
        distance = self.distance
        rendered_focus = self.focus
        if self.arrival is not None:
            start, elapsed, duration = self.arrival
            if start is not None and start[0] is None:
                _, _, orientation = start
                start = (self.focus.copy(), orientation.xform(solar.Vec3(0, 0, -2.5 * self.distance)), orientation)
            if duration is None:
                duration = 1.45
                if start is not None:
                    start_focus, start_offset, _ = start
                    span = max(start_offset.length(), np.linalg.norm(self.focus - start_focus))
                    duration = scaled_flight_duration(span, self.distance)
            elapsed += dt
            progress = flight_progress(elapsed, duration)
            self.arrival = None if progress >= 1.0 else (start, elapsed, duration)
            if progress < 1.0:
                if start is None:
                    distance = self.distance * 2.5 ** (1.0 - progress)
                    self.drag.apply(self.camera, self.focus, offset * (distance / self.distance))
                else:
                    start_focus, start_offset, orientation = start
                    rendered_focus = start_focus + (self.focus - start_focus) * progress
                    target_offset = self.camera.position - solar.Vec3(*self.focus)
                    relative = approach_offset(start_offset, target_offset, progress)
                    self.camera.position = solar.Vec3(*rendered_focus) + relative
                    orientation = blend_orientation(orientation, self.camera.getQuat(), progress)
                    if self.mode == "system" and self.system_index:
                        destination = solar.Vec3(*self.focus) - self.camera.position
                        orientation = track_arrival_target(orientation, destination, progress)
                    self.camera.setQuat(orientation)
                    distance = relative.length()
        self.rendered_focus = rendered_focus.copy()
        self.camera.clip_plane_near = max(.0000001, min(.06, distance * .002))
        if self.mode == "deep":
            self.camera.clip_plane_far = 2400
        else:
            outer_orbit = max(planet.apastron for planet in self.system_objects)
            system_extent = self.camera.position.length() + outer_orbit
            self.camera.clip_plane_far = max(distance * 5, system_extent * 1.1, 1.0)
            for index, (planet, orbit) in enumerate(zip(self.system_objects, self.orbit_lines)):
                show_path = (self.system_orbits_pinned
                             or self.system_index == index + 2 and planet.radius is None
                             or self.system_index == 1 and self.system_star_radius is None)
                opacity = 1.0 if show_path else flight_progress(distance, planet.apastron * .65)
                visible = opacity > .003
                if orbit.enabled != visible:
                    orbit.enabled = visible
                if visible:
                    orbit.setAlphaScale(opacity)
        if self.mode == "deep":
            eye = np.array(tuple(self.camera.position))
            focal = focal_pixels(self.camera, solar.window)
            for light in self.deep_rendered.values():
                light.update(focal, eye)
            for label, position in zip(self.deep_labels, self.positions):
                label.position, visible = solar.world_to_ui_position(solar.Vec3(*position))
                label.y += .021
                label.enabled = visible and .11 < distance < 80
        for entity, value in ((view.title, title), (view.details, message), (view.controls, controls),
                              (view.details_live, live), (view.scale_text, f"카메라 거리 {distance:.5g} {unit}")):
            if getattr(entity, "raw_text", None) != value:
                entity.text = value
        # Values that move with the orbit sit in their own short text under the
        # details, so a playing orbit rebuilds one or two lines, not the whole panel.
        view.details_live.y = view.details.y - view.details.height * view.details.scale_y
        view.scale_text.enabled = True

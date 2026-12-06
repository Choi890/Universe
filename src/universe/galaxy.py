"""A three-dimensional map of published Milky Way measurements."""

import json
import math
from pathlib import Path
from urllib.parse import quote

import numpy as np

from .camera_motion import (
    DRAG_THRESHOLD, ORBIT_HINT, PAN_HINT, ease_zoom, map_pan,
    ScreenOrbit, approach_offset, blend_orientation, flight_progress, level_orientation, pullback_focus_fraction, scaled_flight_duration,
    keyboard_turn, track_arrival_target, wheel_zoom_multiplier,
)
from .galactic_center import SGR_A_HOST
from .galaxy_geometry import MILKY_WAY_RADIUS_PC, MODEL_MIN_DISTANCE_PC, galaxy_cloud
from .galaxy_volume import MILKY_WAY_PLATE
from .light import (STELLAR_POINT_VERTEX, POINT_FRAGMENT, POINT_GEOMETRY, POINT_VERTEX,
                    focal_pixels, galaxy_light, magnitude_at_distance, stellar_flux_attributes, style_light_points)
from .solar_data import J2000_JD
from .spatial_scenes import SpatialScenes
from .stellar_motion import GAIA_EPOCH_JD, KM_S_TO_PC_DAY, STELLAR_MOTION_FILE, galactic_velocity, integrate_nearby_orbits
from .volumes import (
    CAS_A_SOURCE, DIAMETER_LY, GasVolume, HOMUNCULUS_FILE, HOMUNCULUS_SOURCE, PILLARS_SOURCE, PROFILES,
    BUBBLE_SOURCE, CATS_EYE_SOURCE, DUMBBELL_SOURCE, HELIX_SOURCE, RING_NEBULA_SOURCE, SN1006_SHOCK, SN1006_SOURCE,
    ease_volume_motion, planetary_nebula_rotation,
)


DATA_FILE = Path(__file__).resolve().parents[2] / "assets" / "science" / "milky_way.npz"
GAIA_DR4_FILE = DATA_FILE.with_name("gaia_dr4_nearby.npz")
GAIA_DR4_EPOCH_JD = J2000_JD + 17.5 * 365.25
HIPPARCOS_CROSSMATCH_FILE = DATA_FILE.with_name("hipparcos_gaia.npz")
NEARBY_STAR_LIMIT_PC = 1200.0
NEBULA_FILE = DATA_FILE.with_name("nebulae.json")
ICRS_TO_GALACTIC = np.array([
    [-0.0548755604, -0.8734370902, -0.4838350155],
    [0.4941094279, -0.4448296300, 0.7469822445],
    [-0.8676661490, -0.1980763734, 0.4559837762],
])
PARSEC_TO_LIGHT_YEARS = 3.261563777
ANGULAR_VOLUME_DIAMETER_ARCSEC = {
    "C006": 88., "C011": math.degrees(9. / 7000.) * 3600., "C063": 900., "M027": 600., "M057": 134.,
}


def nebula_render_diameter_pc(identifier, distance_pc):
    angular = ANGULAR_VOLUME_DIAMETER_ARCSEC.get(identifier)
    if angular is not None:
        return distance_pc * math.radians(angular / 3600.)
    return DIAMETER_LY[identifier] / PARSEC_TO_LIGHT_YEARS
MAX_MAP_DISTANCE_PC = 47_000.0
MAP_FAR_PLANE_PC = 350_000.0
# SIMBAD cross-identifiers for the existing Hipparcos and Gaia astrometry.
NAMED_STAR_HIP = {
    "sirius": 32349, "시리우스": 32349,
    "vega": 91262, "베가": 91262, "직녀성": 91262,
    "arcturus": 69673, "아르크투루스": 69673,
    "proxima centauri": 70890, "프록시마 센타우리": 70890,
}
SUN, CENTER, OPEN_CLUSTER, GLOBULAR, MASER, PLANET_SYSTEM, NEBULA, PULSAR = range(8)
KINDS = ("태양계", "은하 중심", "산개성단", "구상성단", "별 형성 영역", "외계행성계", "성운", "펄서")
SOURCES = ("AU 기준점", "ESO GRAVITY · EHT", "Gaia DR3 · Hunt & Reffert",
           "Gaia EDR3 · Baumgardt & Vasiliev", "VLBI · BeSSeL / VERA", "NASA Exoplanet Archive", "NASA 성운",
           "ATNF PSRCAT 2.9")
COLORS = ((235, 230, 178), (255, 171, 104), (106, 188, 255),
          (195, 142, 243), (255, 195, 112), (137, 210, 179), (244, 142, 194), (255, 124, 110))
NEBULA_NAMES_KO = {
    "M001": "게성운", "M008": "석호 성운", "M016": "독수리 성운",
    "M020": "삼렬 성운", "M027": "아령 성운", "M042": "오리온 성운",
    "M057": "고리 성운", "C006": "고양이 눈 성운", "C011": "거품 성운",
    "C020": "북아메리카 성운", "C063": "나선 성운", "C092": "용골자리 성운",
    "C103": "타란툴라 성운", "B1022": "말머리 성운", "CAS-A": "카시오페이아 A",
    "TYCHO": "티코 초신성 잔해", "IC-443": "해파리 성운", "J0617": "J0617 펄서풍 성운",
    "B0424": "백조자리 고리", "CYGNUS-RIM": "백조자리 고리 북동쪽 가장자리",
    "ETA-CAR": "호문쿨루스 성운",
    "SN-1006": "SN 1006 초신성 잔해",
    "NGC-2237": "장미 성운", "NGC-2024": "불꽃 성운",
}
EXOPLANET_REFERENCE_IMAGES = {
    "V2376 Ori b": (
        ("v2376-ori-hubble-webb.png", "HST / JWST · Vila et al. (2025), Fig. 1 · CC BY 4.0",
         1536 / 1080, "https://arxiv.org/html/2509.04944v1#S1.F1"),
        ("v2376-ori-muse.png", "VLT / MUSE · Vila et al. (2025), Fig. 2 · CC BY 4.0",
         2033 / 1391, "https://arxiv.org/html/2509.04944v1#S3.F2"),
        ("v2376-ori-astrometry.png", "상대 위치 관측 · Vila et al. (2025), Fig. 4 · CC BY 4.0",
         1., "https://arxiv.org/html/2509.04944v1#A2.F4"),
    ),
    "mu2 Sco b": (
        ("mu2-sco-irdis.jpg", "VLT / SPHERE · Squicciarini et al. (2022), Fig. 4 · CC BY 4.0",
         4200 / 1540, "https://arxiv.org/html/2205.02279v1#S4.F4"),
        ("mu2-sco-orbit-fit.png", "궤도 적합 예시 · Squicciarini et al. (2022), Fig. 10 · CC BY 4.0",
         1190 / 515, "https://arxiv.org/html/2205.02279v1#S6.F10"),
    ),
}
EXOPLANET_PROJECTED_SEPARATIONS = {
    # Angular and projected separations from the discovery papers, not orbital elements.
    "V2376 Ori b": ("0.23 ± 0.03", "71 ± 21"),
    "mu2 Sco b": ("1.709 ± 0.005", "290 ± 10"),
}


def spherical_cartesian(longitude_deg, latitude_deg, distance):
    longitude, latitude = np.radians([longitude_deg, latitude_deg])
    in_plane = distance * np.cos(latitude)
    return np.array((in_plane * np.cos(longitude), in_plane * np.sin(longitude), distance * np.sin(latitude)))


def equatorial_to_galactic(ra, dec, distance):
    return ICRS_TO_GALACTIC @ spherical_cartesian(ra, dec, distance)


def dr4_star_colors(bp_rp):
    warm = np.clip((bp_rp - .8) / 3.0, 0, 1)
    cool = np.clip((.8 - bp_rp) / 1.5, 0, 1)
    return np.column_stack((255 - 50 * cool, 255 - 45 * warm - 12 * cool,
                            255 - 72 * warm, np.full(len(bp_rp), 255)))


def homunculus_rotation(ra, dec, model_axis, icrs_to_scene=ICRS_TO_GALACTIC[[0, 2, 1]]):
    from panda3d.core import Quat

    # Polar axis from Earth: PA 312° east of north and 42° to the line of sight.
    sight = icrs_to_scene @ spherical_cartesian(ra, dec, 1)
    east = icrs_to_scene @ spherical_cartesian(ra + 90, 0, 1)
    north = icrs_to_scene @ spherical_cartesian(ra + 180, 90 - dec, 1)
    pa, inclination = np.radians((312, 42))
    target = sight * np.cos(inclination) + np.sin(inclination) * (north * np.cos(pa) + east * np.sin(pa))
    target /= np.linalg.norm(target)
    # The printable mesh does not identify individual poles. Align its axis.
    dot = float(model_axis @ target)
    if dot < 0:
        target = -target
        dot = -dot
    rotation = Quat(1 + dot, *np.cross(model_axis, target))
    rotation.normalize()
    return rotation


STAR_VERTEX_DTYPE = np.dtype([("xyz", "<f4", 3), ("rgba", "u1", 4)])


def update_star_vertices(node, positions):
    geom = node.node().modifyGeom(0)
    data = geom.modifyVertexData().modifyArray(0).modifyHandle()
    records = np.frombuffer(data.getData(), dtype=STAR_VERTEX_DTYPE).copy()
    records["xyz"] = positions
    data.setData(records.tobytes())


def star_points(parent, name, positions, colors, size, *, dynamic=False, photometry=None):
    from panda3d.core import Geom, GeomNode, GeomPoints, GeomVertexArrayFormat, GeomVertexData, GeomVertexFormat, InternalName

    data = np.empty(len(positions), dtype=STAR_VERTEX_DTYPE)
    data["xyz"], data["rgba"] = positions, colors
    vertex_format = GeomVertexFormat.getV3c4()
    if photometry is not None:
        vertex_format = GeomVertexFormat(vertex_format)
        channel = GeomVertexArrayFormat()
        channel.addColumn(InternalName.make("stellarPhotometry"), 2, Geom.NTFloat32, Geom.COther)
        vertex_format.addArray(channel)
        vertex_format = GeomVertexFormat.registerFormat(vertex_format)
    vertices = GeomVertexData(name, vertex_format, Geom.UHDynamic if dynamic else Geom.UHStatic)
    vertices.setNumRows(len(data))
    vertices.modifyArray(0).modifyHandle().setData(data.tobytes())
    if photometry is not None:
        vertices.modifyArray(1).modifyHandle().setData(photometry.tobytes())
    primitive = GeomPoints(Geom.UHStatic)
    primitive.setIndexType(Geom.NTUint32)
    primitive.addNextVertices(len(data))
    primitive.closePrimitive()
    geom = Geom(vertices)
    geom.addPrimitive(primitive)
    node = GeomNode(name)
    node.addGeom(geom)
    path = parent.attachNewNode(node)
    path.setLightOff()
    path.setRenderModeThickness(size)
    return path


class GalaxyView:
    def __init__(self, solar):
        from panda3d.core import Shader
        from ursina import InputField

        self.solar = solar
        self.camera = solar.camera
        self.root = solar.Entity(enabled=False)
        self.catalogue_root = solar.Entity(parent=self.root)
        self.point_shader = Shader.make(Shader.SL_GLSL, vertex=POINT_VERTEX,
                                        fragment=POINT_FRAGMENT, geometry=POINT_GEOMETRY)
        self.model_stage = solar.Entity(parent=self.root, enabled=False)
        self.configure_model_lighting()
        self.ui = solar.Entity(parent=self.camera.ui, enabled=False)
        with np.load(DATA_FILE, allow_pickle=False) as catalog:
            self.stars = catalog["stars"][:, (0, 2, 1)].copy()
            self.star_ids = catalog["star_ids"]
            self.star_details = catalog["star_details"]
            self.white_dwarf_probability = catalog.get("white_dwarf_probability")
            self.white_dwarf_hydrogen_fit = catalog.get("white_dwarf_hydrogen_fit")
            self.objects = catalog["objects"][:, (0, 2, 1)].copy()
            self.names = catalog["names"]
            self.kinds = catalog["kinds"]
            self.distances = catalog["distances"]
            self.notes = catalog["notes"]
        self.white_dwarfs_only = False
        self.white_dwarf_mask = None if self.white_dwarf_probability is None else np.isfinite(self.white_dwarf_probability)
        self.system_map_indices = {str(self.names[index]).casefold(): int(index)
                                   for index in np.flatnonzero(self.kinds == PLANET_SYSTEM)}
        self.pending_system = None
        self.nebulae = json.loads(NEBULA_FILE.read_text(encoding="utf-8"))["objects"] if NEBULA_FILE.is_file() else []
        self.nebula_positions = {}
        self.nebula_orientations = {}
        for index, entry in enumerate(self.nebulae):
            distance = entry["distance_pc"]
            if entry["radec_deg"] is not None and distance is not None:
                self.nebula_positions[index] = equatorial_to_galactic(*entry["radec_deg"], distance[1])[[0, 2, 1]]
                if entry["id"] in {"M027", "M057", "C006", "C011", "C063"}:
                    self.nebula_orientations[index] = planetary_nebula_rotation(
                        entry["id"], *entry["radec_deg"], ICRS_TO_GALACTIC[[0, 2, 1]]
                    )
                if entry["id"] == "ETA-CAR" and HOMUNCULUS_FILE.is_file():
                    with np.load(HOMUNCULUS_FILE, allow_pickle=False) as grid:
                        if "model_axis" in grid.files:
                            self.nebula_orientations[index] = homunculus_rotation(*entry["radec_deg"], grid["model_axis"])
        self.nebula_diameters = {
            index: nebula_render_diameter_pc(self.nebulae[index]["id"], self.nebulae[index]["distance_pc"][1])
            for index in self.nebula_positions if self.nebulae[index]["id"] in DIAMETER_LY
        }
        self.nebula_offset = len(self.objects)
        if self.nebula_positions:
            self.objects = np.vstack((self.objects, np.array(list(self.nebula_positions.values()), dtype=np.float32)))
            self.kinds = np.append(self.kinds, np.full(len(self.nebula_positions), NEBULA, dtype=np.uint8))
        magnitude, bp_rp = self.star_details[:, :2].T
        warm = np.clip((np.nan_to_num(bp_rp, nan=.8) - .8) / 3.0, 0, 1)
        cool = np.clip((.8 - np.nan_to_num(bp_rp, nan=.8)) / 1.5, 0, 1)
        star_colors = np.column_stack((255 - 50 * cool, 255 - 35 * warm - 12 * cool,
                                       255 - 72 * warm, np.full(len(magnitude), 255)))
        photometry = stellar_flux_attributes(magnitude_at_distance(magnitude, self.star_details[:, 3], 10.0))
        self.star_velocity = None
        self.star_radial_data = None
        if STELLAR_MOTION_FILE.is_file():
            with np.load(STELLAR_MOTION_FILE, allow_pickle=False) as motion:
                if np.array_equal(motion["star_ids"], self.star_ids):
                    self.star_velocity = motion["velocities"][:, (0, 2, 1)].copy()
                    self.star_radial_measured = motion["radial_measured"]
                    if {"radial_velocity", "radial_error", "radial_dr3"} <= set(motion.files):
                        self.star_radial_data = (motion["radial_velocity"], motion["radial_error"], motion["radial_dr3"])
        self.reference_stars = self.stars.copy()
        self.star_epoch = GAIA_EPOCH_JD
        self.stellar_epoch_myr = 0
        self.star_node = star_points(self.catalogue_root, "Gaia GCNS", self.stars, star_colors, 1.0,
                                     dynamic=self.star_velocity is not None, photometry=photometry)
        self.stellar_photometry_shader = Shader.make(
            Shader.SL_GLSL, vertex=STELLAR_POINT_VERTEX, fragment=POINT_FRAGMENT, geometry=POINT_GEOMETRY,
        )
        style_light_points(self.star_node, self.stellar_photometry_shader, 0, 1.0, 1.85, 2.95)
        self.star_node.setShaderInput("observer", (0.0, 0.0, 0.0))
        self.dr4_starfield, self.dr4_star_count = self.create_dr4_starfield()
        self.layers = {}
        for kind, rgb in enumerate(COLORS):
            members = self.objects[self.kinds == kind]
            if kind == NEBULA:
                members = np.array([position for i, position in self.nebula_positions.items()
                                    if i not in self.nebula_diameters], dtype=np.float32)
            colors = np.tile((*rgb, 255), (len(members), 1))
            size = {SUN: 7.0, CENTER: 7.0, PLANET_SYSTEM: 2.0, NEBULA: 5.0}.get(kind, 3.0)
            if len(members):
                self.layers[kind] = star_points(self.catalogue_root, SOURCES[kind], members, colors, size)

        self.title = solar.Text(parent=self.ui, text="우리은하 · 관측 지도", position=(-0.86, 0.47),
                                origin=(-0.5, 0.5), scale=1.13, color=solar.rgb(230, 240, 255))
        self.details = solar.Text(parent=self.ui, position=(-0.86, 0.415), origin=(-0.5, 0.5),
                                  scale=0.77, color=solar.rgb(182, 210, 244))
        self.details_live = solar.Text(parent=self.ui, position=(-0.86, 0.415), origin=(-0.5, 0.5),
                                       scale=0.77, color=solar.rgb(182, 210, 244))
        self.scale_text = solar.Text(parent=self.ui, position=(-0.86, -0.447), origin=(-0.5, 0),
                                     scale=0.74, color=solar.rgb(182, 210, 244))
        self.legend = [
            solar.Text(parent=self.ui, text=f"● {KINDS[kind]}", position=(0.85, -0.28 - row * 0.036),
                       origin=(0.5, 0), scale=0.64, color=solar.rgb(*COLORS[kind]))
            for row, kind in enumerate((OPEN_CLUSTER, GLOBULAR, MASER, PULSAR, PLANET_SYSTEM, NEBULA))
        ]
        self.counts = np.bincount(self.kinds, minlength=len(KINDS))
        self.controls = solar.Text(parent=self.ui, origin=(0, -0.5), position=(0, -0.477), scale=0.72, background=True)
        self.names_on_map = {
            index: solar.Text(parent=self.ui, text=name, origin=(0, 0), scale=0.7,
                              color=solar.rgb(*COLORS[self.kinds[index]]), background=True)
            for index, name in enumerate(self.names)
            if self.kinds[index] in {SUN, CENTER}
        }
        self.pick_marker = solar.Text(parent=self.ui, text="○", origin=(0, 0), scale=1.05,
                                      color=solar.rgb(255, 220, 133), enabled=False)
        center = self.objects[int(np.flatnonzero(self.kinds == CENTER)[0])]
        self.galaxy_geometry = solar.Entity(parent=self.root)
        positions, colors = galaxy_cloud(MILKY_WAY_RADIUS_PC)
        # Cold-dust scale height and length in pc, Misiriotis et al. (2006), Table 2.
        self.disk = galaxy_light(self.galaxy_geometry, "Milky Way", positions, colors, MILKY_WAY_RADIUS_PC,
                                 center, self.point_shader, star_points, plate=MILKY_WAY_PLATE,
                                 dust_scale=(100.0, 5000.0))
        self.galaxy_geometry.position = tuple(center)
        sky_volumes = solar.solar_sky.nebulae
        self.volume = GasVolume(solar, self.root, shared=sky_volumes[0][3] if sky_volumes else None)
        self.map_volumes = {}
        for index in self.nebula_diameters:
            volume = GasVolume(solar, self.catalogue_root, shared=self.volume)
            volume.configure(self.nebulae[index]["id"])
            self.map_volumes[index] = volume
        self.map_volume_centers = np.array(
            [self.nebula_positions[index] for index in self.map_volumes], dtype=float
        ).reshape(-1, 3)
        self.map_volume_diameters = np.array(
            [self.nebula_diameters[index] for index in self.map_volumes], dtype=float
        )
        self.map_volume_camera = None
        self.map_volume_motion = 0.0
        self.map_volume_render_view = None
        self.hipparcos_aliases = {}
        self.hipparcos_to_gaia = {}
        self.hipparcos_entries = {}
        self.hipparcos_ids = np.empty(0, dtype=np.int64)
        self.hipparcos_positions = np.empty((0, 3))
        self.hipparcos_without_gaia = np.empty(0, dtype=bool)
        self.hipparcos_velocity = None
        self.hipparcos_day = J2000_JD  # VizieR _RA.icrs and _DE.icrs
        self.map_starfield, self.nearby_starfield = self.create_observed_stars()
        self.nebula_ionizing_stars = {}
        for index in self.nebula_positions:
            entry = self.nebulae[index]
            if star := entry.get("ionizing_star"):
                distance = entry["distance_pc"][1]
                position = equatorial_to_galactic(*star["radec_deg"], distance)[[0, 2, 1]]
                offset_pc = position - self.nebula_positions[index]
                apparent_mag = star.get("apparent_mag", star.get("v_mag"))
                photometry = stellar_flux_attributes(magnitude_at_distance(apparent_mag, distance, 10.))
                point = star_points(self.root, star["name"], np.zeros((1, 3)),
                                    [(255, 255, 255, 255)], 2, photometry=photometry)
                scale = 2.0 / self.nebula_diameters.get(index, 2.0)
                point.setPos(*(offset_pc * scale))
                style_light_points(point, self.stellar_photometry_shader, 0, .82, 1.3, 4.5)
                point.hide()
                self.nebula_ionizing_stars[index] = (point, offset_pc)
        self.orbit_yaw, self.orbit_pitch = 12.0, 12.0
        self.map_drag, self.nebula_drag = ScreenOrbit(), ScreenOrbit()
        self.observing = False
        self.catalogue_root.position = (0, 0, 0)
        self.catalogue_root.scale = 1
        self.pending_nebula = None
        self.model_object = None
        self.orbitless_reference_index = -1
        self.shared_nebula_model = None
        self.cassiopeia_models = {}
        self.nebula_layer_group = None
        self.nebula_reference_index = -1
        self.unavailable_models = set()
        self.nebula_load = None
        self.model_distance = 3.9
        self.spatial = SpatialScenes(self, equatorial_to_galactic, star_points)
        self.search_panel = solar.Entity(parent=self.ui, z=-4, enabled=False)
        solar.Entity(parent=self.search_panel, model="quad", position=(0, 0.265, 0.03),
                     scale=(0.83, 0.235), color=solar.rgba(13, 21, 34, 245))
        solar.Text(parent=self.search_panel, text="천체 이름 또는 Gaia 숫자 ID",
                   origin=(0, 0), position=(0, 0.33), scale=0.83)
        self.search_field = InputField(parent=self.search_panel, position=(0, 0.26), scale=(0.72, 0.045),
                                       character_limit=55, color=solar.rgb(31, 46, 69))
        self.search_status = solar.Text(parent=self.search_panel, position=(0, 0.195),
                                        origin=(0, 0), scale=0.70, color=solar.rgb(175, 205, 242))
        self.object_search_names = [name.casefold() for name in self.names]
        self.pulsar_search_names = {}
        for index in np.flatnonzero(self.kinds[:len(self.names)] == PULSAR):
            for name in self.object_search_names[index].split(" / "):
                identifier = name.removeprefix("psr ")
                self.pulsar_search_names.setdefault(identifier, []).append(int(index))
        self.active = False
        self.return_after_map_arrival = False
        self.show_planets = False
        self.catalogue_markers = False
        self.selected = None
        self.press = None
        self.dragged = False
        self.yaw, self.pitch = 0.0, 75.0
        self.focus = np.zeros(3)
        self.distance = self.zoom = 40_000.0

    def update_nearby_stars(self, *, force=False):
        if self.star_velocity is None:
            return
        if self.stellar_epoch_myr and not force:
            return
        day = self.solar.start_jd + self.solar.sim_days
        if not force and abs(day - self.star_epoch) < 1.0:
            return
        if self.stellar_epoch_myr:
            valid = self.star_radial_measured
            positions = self.reference_stars.copy()
            positions[valid] = integrate_nearby_orbits(
                self.reference_stars[valid], self.star_velocity[valid], self.galaxy_geometry.position,
                self.stellar_epoch_myr,
            )
        else:
            elapsed = np.clip(day - GAIA_EPOCH_JD, -365250.0, 365250.0)
            positions = self.reference_stars + self.star_velocity * float(elapsed * KM_S_TO_PC_DAY)
        if self.selected and self.selected[0] == "star":
            index = self.selected[1]
            self.focus += positions[index] - self.stars[index]
        self.stars = positions
        update_star_vertices(self.star_node, positions)
        self.star_epoch = day

    def update_hipparcos_positions(self):
        if self.hipparcos_velocity is None:
            return
        day = self.solar.start_jd + self.solar.sim_days
        elapsed = float(np.clip(day - J2000_JD, -365250.0, 365250.0))
        if abs(J2000_JD + elapsed - self.hipparcos_day) < 1.0:
            return
        positions = self.hipparcos_reference + self.hipparcos_velocity * (elapsed * KM_S_TO_PC_DAY)
        if self.selected and self.selected[0] == "hip":
            index = self.hipparcos_index[self.selected[1]]
            self.focus += positions[index] - self.hipparcos_positions[index]
        self.hipparcos_positions[:] = positions
        update_star_vertices(self.map_starfield, positions)
        if self.nearby_starfield is not None:
            update_star_vertices(self.nearby_starfield, positions[self.hipparcos_without_gaia])
        self.hipparcos_day = J2000_JD + elapsed

    def set_stellar_epoch(self, offset_myr):
        offset_myr = max(-10, min(10, offset_myr))
        if self.star_velocity is None or self.stellar_epoch_myr == offset_myr:
            return
        self.stellar_epoch_myr = offset_myr
        if offset_myr and self.selected:
            label, index = self.selected
            measured = {"star": self.star_radial_measured, "dr4": self.dr4_orbit_mask}.get(label)
            if measured is None or not measured[index]:
                self.selected = None
        self.update_star_filter()
        self.update_nearby_stars(force=True)
        if self.dr4_starfield is not None and self.dr4_orbit_mask is not None:
            mask = self.dr4_orbit_mask if offset_myr else None
            self.apply_star_filter(self.dr4_starfield, self.dr4_star_count, mask)
            self.update_dr4_positions(force=True)
        if offset_myr and self.distance >= NEARBY_STAR_LIMIT_PC:
            self.begin_map_arrival()
            self.focus = np.zeros(3)
            self.distance = self.zoom = 245.0

    def star_visibility_mask(self):
        mask = self.white_dwarf_mask if self.white_dwarfs_only else None
        if self.stellar_epoch_myr:
            return self.star_radial_measured if mask is None else mask & self.star_radial_measured
        return mask

    def update_star_filter(self):
        self.apply_star_filter(self.star_node, len(self.stars), self.star_visibility_mask())

    @staticmethod
    def apply_star_filter(node, count, mask):
        from panda3d.core import Geom, GeomPoints

        primitive = GeomPoints(Geom.UHStatic)
        primitive.setIndexType(Geom.NTUint32)
        if mask is None:
            primitive.addNextVertices(count)
            primitive.closePrimitive()
        else:
            indices = np.flatnonzero(mask).astype("<u4")
            primitive.modifyVertices().modifyHandle().setData(indices.tobytes())
        node.node().modifyGeom(0).setPrimitive(0, primitive)

    def create_observed_stars(self):
        source = DATA_FILE.with_name("hipparcos.tsv")
        if not source.is_file():
            return None, None
        catalog = np.loadtxt(source, delimiter="\t")
        hip_ids, ra, dec, magnitude, bv, parallax = catalog[:, :6].T
        parallax_error = catalog[:, 6] if catalog.shape[1] > 6 else np.full(len(catalog), np.nan)
        valid = (parallax >= .35) & np.isfinite(magnitude)
        distance = 1000.0 / parallax[valid]
        position = equatorial_to_galactic(ra[valid], dec[valid], distance).T[:, (0, 2, 1)]
        identifiers = hip_ids[valid].astype(np.int64)
        self.hipparcos_ids = identifiers
        self.hipparcos_positions = position
        self.hipparcos_index = {identifier: i for i, identifier in enumerate(identifiers)}
        if catalog.shape[1] >= 9:
            pm_ra, pm_dec = catalog[valid, 7:9].T
            measured_motion = np.isfinite(pm_ra) & np.isfinite(pm_dec)
            self.hipparcos_reference = position.copy()
            self.hipparcos_velocity = np.zeros_like(position)
            self.hipparcos_velocity[measured_motion] = galactic_velocity(
                distance[measured_motion], ra[valid][measured_motion], dec[valid][measured_motion],
                pm_ra[measured_motion], pm_dec[measured_motion], np.zeros(np.count_nonzero(measured_motion)),
            )[:, (0, 2, 1)]
        self.hipparcos_entries = dict(zip(identifiers, zip(position, distance, magnitude[valid],
                                                          parallax[valid], parallax_error[valid])))
        color_index = np.nan_to_num(bv[valid], nan=.42)
        warm = np.clip(color_index / 2.0, 0, 1)
        cool = np.clip((.42 - color_index) / .9, 0, 1)
        colors = 255 * np.column_stack((1 - .22 * cool, 1 - .16 * warm, 1 - .48 * warm, np.ones(len(distance))))
        photometry = stellar_flux_attributes(magnitude_at_distance(magnitude[valid], distance, 10.0))
        dynamic = self.hipparcos_velocity is not None
        stars = star_points(self.catalogue_root, "Hipparcos parallax", position, colors, 2,
                            photometry=photometry, dynamic=dynamic)
        style_light_points(stars, self.stellar_photometry_shader, 0, .82, 1.3, 4.5)
        stars.setShaderInput("observer", (0., 0., 0.))
        if not HIPPARCOS_CROSSMATCH_FILE.is_file():
            return stars, None
        with np.load(HIPPARCOS_CROSSMATCH_FILE, allow_pickle=False) as matches:
            pairs = dict(zip(matches["hip_ids"], matches["gaia_ids"]))
        # SIMBAD identifies the two catalogue entries as Proxima Centauri.
        pairs[70890] = 5853498713190525696
        hip_ids = np.fromiter(pairs, dtype=np.int64)
        gaia_ids = np.fromiter(pairs.values(), dtype=np.int64)
        overlaps = np.isin(gaia_ids, self.star_ids[np.isfinite(self.star_details[:, 0])])
        duplicate_hip = hip_ids[overlaps]
        self.hipparcos_aliases = dict(zip(gaia_ids[overlaps], duplicate_hip))
        self.hipparcos_to_gaia = dict(zip(duplicate_hip, gaia_ids[overlaps]))
        remaining = ~np.isin(identifiers, duplicate_hip)
        self.hipparcos_without_gaia = remaining
        near_stars = star_points(self.catalogue_root, "Hipparcos sources outside Gaia GCNS rendering",
                                 position[remaining], colors[remaining], 2,
                                 photometry=photometry[remaining], dynamic=dynamic)
        style_light_points(near_stars, self.stellar_photometry_shader, 0, .82, 1.3, 4.5)
        near_stars.setShaderInput("observer", (0., 0., 0.))
        near_stars.hide()
        return stars, near_stars

    def configure_model_lighting(self):
        vertex = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;
out vec3 normal;
out vec3 world_position;
out vec2 uv;
out vec3 mesh_color;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    normal = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
    world_position = (p3d_ModelMatrix * p3d_Vertex).xyz;
    uv = p3d_MultiTexCoord0;
    mesh_color = p3d_Color.rgb;
}
"""
        self.model_shader = self.solar.Shader(
            name="nebula_model",
            language=self.solar.Shader.GLSL,
            vertex=vertex,
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform int has_nebula_texture;
uniform int has_nebula_vertex_color;
uniform vec3 nebula_color;
in vec3 normal;
in vec2 uv;
in vec3 mesh_color;
out vec4 fragColor;
void main() {
    vec3 n = normalize(normal);
    vec3 base = has_nebula_texture != 0 ? texture(p3d_Texture0, uv).rgb : nebula_color;
    if (has_nebula_vertex_color != 0) base *= mesh_color;
    float key = max(dot(n, normalize(vec3(-0.48, 0.58, -0.64))), 0.0);
    float bounce = max(dot(n, normalize(vec3(0.60, -0.2, -0.35))), 0.0);
    fragColor = vec4(base * (0.44 + 0.47 * key + 0.13 * bounce), 1.0);
}
""",
        )
        self.emission_model_shader = self.solar.Shader(
            name="nebula_emission", language=self.solar.Shader.GLSL, vertex=vertex,
            fragment="""
#version 140
uniform sampler2D emission_map;
uniform float emission_opacity;
in vec2 uv;
out vec4 fragColor;
void main() {
    vec4 emission = texture(emission_map, uv);
    if (emission.a < .004) discard;
    fragColor = vec4(pow(emission.rgb, vec3(.7)), emission.a * emission_opacity);
}
""",
        )
        self.exoplanet_shader = self.solar.Shader(
            name="exoplanet_reflected_light",
            language=self.solar.Shader.GLSL,
            vertex=vertex,
            fragment="""
#version 140
uniform vec3 stellar_tint;
uniform float irradiance_ratio;
uniform float geometric_albedo;
in vec3 normal;
in vec3 world_position;
out vec4 fragColor;
void main() {
    float incidence = max(dot(normalize(normal), normalize(-world_position)), 0.0);
    float exposure = clamp(pow(max(irradiance_ratio, 0.000001), 0.25), 0.08, 3.0);
    // A Lambert sphere has geometric albedo two thirds of its diffuse reflectance.
    vec3 linear_rgb = stellar_tint * (1.5 * geometric_albedo * incidence * exposure);
    fragColor = vec4(pow(vec3(1.0) - exp(-linear_rgb), vec3(1.0 / 2.2)), 1.0);
}
""",
        )

    @property
    def scale_transfer_active(self):
        return self.flyin is not None or self.flyout_time is not None

    def start(self, solar_pose, overview="3"):
        self.active = self.root.enabled = self.ui.enabled = True
        self.camera.clip_plane_far = MAP_FAR_PLANE_PC
        self.set_stellar_epoch(0)
        self.go_to(overview)
        self.solar_pose = solar_pose
        self.press, self.dragged = None, False
        self.flyout_time = 0.0
        self.update(0)

    def return_to_solar_system(self):
        if self.return_after_map_arrival:
            return
        if self.spatial.mode:
            self.go_to("3", animate=True)
            self.return_after_map_arrival = True
            return
        elif self.observing:
            self.close_observation()
        if self.flyin is None:
            focus, _, _ = self.rendered_map_pose or (self.focus, self.distance, self.pitch)
            relative = self.camera.position - self.solar.Vec3(*focus)
            self.flyin = (focus, relative, self.camera.getQuat(), 0.0)
            self.press, self.dragged = None, False
            self.flyout_time = None

    def leave_spatial_view(self):
        if self.spatial.mode is not None:
            self.begin_map_arrival(from_spatial=True)
            if self.rendered_map_pose is not None:
                focus, distance, self.pitch = self.rendered_map_pose
                self.focus = focus.copy()
                self.distance = self.zoom = distance
            rotation = self.spatial.map_return_rotation
            if rotation is not None:
                baseline = level_orientation(-self.orbit_offset(self.yaw, self.pitch))
                self.map_drag.rotation = rotation * baseline.conjugate()
                self.map_drag.rotation.normalize()
            self.spatial.close()

    def stop(self):
        self.close_search()
        self.spatial.close()
        self.close_observation()
        self.active = self.root.enabled = self.ui.enabled = False
        self.camera.clip_plane_far = 50_000

    def go_to(self, key, *, animate=False):
        self.return_after_map_arrival = False
        was_spatial = self.spatial.mode is not None
        self.close_observation()
        if animate:
            self.begin_map_arrival(from_spatial=was_spatial)
        else:
            self.flyout_time = None
            self.flyin = None
            self.rendered_map_pose = None
            self.map_arrival = None
        self.map_drag.reset()
        self.spatial.close()
        self.yaw, self.pitch = 0.0, 75.0
        center = int(np.flatnonzero(self.kinds == CENTER)[0])
        if key == "2":
            self.focus = np.zeros(3)
            self.distance = self.zoom = 245.0
        elif key == "3":
            self.focus = self.objects[center].astype(float)
            self.pitch = 87.0
            self.distance = self.zoom = 42_000.0
        elif key == "end":
            self.focus = self.objects[center].astype(float)
            self.yaw, self.pitch = 100.0, 87.0
            self.distance = self.zoom = MAX_MAP_DISTANCE_PC
        else:
            self.focus = self.objects[center].astype(float)
            self.distance = self.zoom = 520.0
        self.selected = ("object", center) if key == "4" else None

    def input(self, key):
        if getattr(self.solar, "reference_expanded", False) and key in {
            "left mouse down", "left mouse up", "scroll up", "scroll down",
        }:
            return
        if key == "f" and (self.observing or self.orbitless_reference_index >= 0):
            self.press, self.dragged = None, False
            self.solar.toggle_reference_size()
        elif key == "7":
            self.spatial.open_deep()
        elif key == "8":
            self.approach_system("TRAPPIST-1") or self.spatial.open_system("TRAPPIST-1")
        elif key in {"2", "3", "4", "b"}:
            self.go_to("3" if key == "b" else key, animate=True)
        elif key == "6" and self.nebulae:
            index = next((index for index, item in enumerate(self.nebulae) if item["id"] == "M042"), 0)
            self.select_nebula(index, observe=True)
        elif key == "tab":
            self.press, self.dragged = None, False
            self.search_panel.enabled = True
            self.search_field.active = True
            self.search_status.text = ""
        elif self.spatial.mode:
            self.spatial.input(key)
        elif self.observing:
            self.observation_input(key)
        elif key in {"o", "i"} and self.selected and self.selected[0] == "orbitless":
            import webbrowser

            host = self.names[self.selected[1]]
            if key == "o":
                webbrowser.open("https://exoplanetarchive.ipac.caltech.edu/overview/" + quote(host, safe=""))
            elif (references := EXOPLANET_REFERENCE_IMAGES.get(self.orbitless_planet_name)) is not None:
                index = self.orbitless_reference_index + 1
                if index >= len(references):
                    self.hide_orbitless_reference()
                else:
                    filename, caption, aspect, source = references[index]
                    texture = self.solar.load_texture(f"assets/textures/nebulae/{filename}")
                    if texture:
                        self.solar.display_reference_image(texture, caption, aspect)
                    else:
                        self.hide_orbitless_reference()
                        webbrowser.open(source)
                    self.orbitless_reference_index = index
        elif key == "j" and self.white_dwarf_mask is not None:
            self.white_dwarfs_only = not self.white_dwarfs_only
            self.update_star_filter()
            if self.white_dwarfs_only:
                if self.selected and (self.selected[0] in {"hip", "dr4"}
                                      or (self.selected[0] == "star" and not self.white_dwarf_mask[self.selected[1]])):
                    self.selected = None
                if self.distance >= NEARBY_STAR_LIMIT_PC:
                    self.begin_map_arrival()
                    self.focus = np.zeros(3)
                    self.distance = self.zoom = 245.0
        elif key in {"enter", "n"} and self.selected:
            label, index = self.selected
            if label == "nebula":
                self.select_nebula(index, observe=True)
            elif key == "enter" and label == "object":
                self.open_catalogue_system(index)
        elif key == "l":
            self.catalogue_markers = not self.catalogue_markers
        elif key == "5":
            self.show_planets = not self.show_planets
        elif key in {",", ".", "/"}:
            self.set_stellar_epoch(0 if key == "/" else self.stellar_epoch_myr + (1 if key == "." else -1))
        elif key == "end":
            self.go_to(key, animate=True)
        elif (self.scale_transfer_active and key in {"scroll up", "scroll down", "left mouse down", "left mouse up"}
              or self.map_arrival is not None and key in {"scroll up", "scroll down"}):
            return
        elif key in {"scroll up", "scroll down"}:
            self.zoom = float(np.clip(self.zoom * wheel_zoom_multiplier(key == "scroll up"), 0.7, MAX_MAP_DISTANCE_PC))
        elif key == "left mouse down":
            self.press = (self.solar.mouse.x, self.solar.mouse.y)
            self.dragged = False
        elif key == "left mouse up":
            if self.press is not None and not self.dragged:
                self.pick()
            self.press = None

    def close_search(self):
        self.search_field.active = False
        self.search_panel.enabled = False

    def submit_search(self):
        query = self.search_field.text.strip().casefold()
        if not query:
            return
        if self.spatial.search(query):
            self.close_search()
            return
        if (record := self.spatial.unavailable_orbits.get("".join(query.split()))) is not None:
            name, host, direction = record
            index = self.system_map_indices.get(host.casefold())
            if index is not None:
                self.orbitless_planet_name = name
                self.set_stellar_epoch(0)
                self.show_planets = True
                distance = float(np.clip(self.distances[index, 1] * 0.06, 8, 120))
                self.focus_selection("orbitless", index, self.objects[index], distance)
                return
            status = f"{name} · 모항성 {host}\nNASA 확인 행성 · 3D 궤도 구성에 필요한 자료 부족"
            if direction is not None:
                ra, dec = direction
                status += f"\n하늘 방향 ICRS {ra:.5f}°, {dec:+.5f}° · 지도 거리 자료 미적용"
            self.search_status.text = status
            return
        nebula_matches = [index for index, item in enumerate(self.nebulae)
                          if any(query == name.casefold() for name in item["aliases"])
                          or (query.replace(" ", "") == NEBULA_NAMES_KO.get(item["id"], "").replace(" ", ""))]
        if not nebula_matches and len(query) >= 3:
            nebula_matches = [index for index, item in enumerate(self.nebulae) if query in item["name"].casefold()]
        if len(nebula_matches) == 1:
            self.select_nebula(nebula_matches[0], observe=True)
            self.close_search()
            return
        if (hip_alias := NAMED_STAR_HIP.get(" ".join(query.split()))) is not None:
            query = f"hip {hip_alias}"
        identifier = None
        dr4_only = query.startswith("gaia dr4 ")
        if dr4_only:
            query = query.removeprefix("gaia dr4 ").strip()
        if query.isascii() and query.isdecimal() and len(query) <= 19 and int(query) <= np.iinfo(np.int64).max:
            identifier = int(query)
        elif query.startswith("hip"):
            hip = query[3:].strip()
            if hip.isascii() and hip.isdecimal() and len(hip) <= 6:
                hip_id = int(hip)
                identifier = self.hipparcos_to_gaia.get(hip_id)
                if identifier is None and hip_id in self.hipparcos_entries:
                    if self.stellar_epoch_myr:
                        self.search_status.text = "Hipparcos 기준 위치만 제공됩니다 · / 현재 위치 보기"
                        return
                    if self.white_dwarfs_only:
                        self.white_dwarfs_only = False
                        self.update_star_filter()
                    self.update_hipparcos_positions()
                    position = self.hipparcos_entries[hip_id][0]
                    self.focus_selection("hip", hip_id, position, 26.0)
                    return
        if identifier is not None:
            stars = () if dr4_only else np.flatnonzero(self.star_ids == identifier)
            if len(stars):
                index = int(stars[0])
                if self.stellar_epoch_myr and not self.star_radial_measured[index]:
                    self.search_status.text = "시선속도 자료가 없습니다 · / 현재 위치 보기"
                    return
                if self.white_dwarfs_only and not self.white_dwarf_mask[index]:
                    self.white_dwarfs_only = False
                    self.update_star_filter()
                self.update_nearby_stars()
                self.focus_selection("star", index, self.stars[index], 26.0)
                return
            stars = np.flatnonzero(self.dr4_star_ids == identifier)
            if stars.size:
                index = int(stars[0])
                if self.stellar_epoch_myr and (self.dr4_orbit_mask is None or not self.dr4_orbit_mask[index]):
                    self.set_stellar_epoch(0)
                if self.white_dwarfs_only:
                    self.white_dwarfs_only = False
                    self.update_star_filter()
                self.update_dr4_positions()
                self.focus_selection("dr4", index, self.dr4_positions[index], 26.0)
                return
        exact = [index for index, name in enumerate(self.object_search_names) if name == query]
        pulsar_matches = self.pulsar_search_names.get("".join(query.split()).removeprefix("psr"), [])
        if not exact and len(pulsar_matches) == 1:
            exact = pulsar_matches
        matches = exact or pulsar_matches or [index for index, name in enumerate(self.object_search_names) if query in name]
        if exact or len(matches) == 1:
            index = matches[0]
            if self.kinds[index] == PLANET_SYSTEM:
                self.show_planets = True
            distance = np.clip(self.distances[index, 1] * 0.16, 32, 1600)
            self.focus_selection("object", index, self.objects[index], distance)
        elif matches:
            self.search_status.text = " · ".join(self.names[matches[:4]])
        elif nebula_matches:
            self.search_status.text = " · ".join(self.nebulae[index]["name"] for index in nebula_matches[:3])
        else:
            self.search_status.text = "카탈로그에서 찾지 못했습니다."

    def focus_selection(self, label, index, position, distance):
        was_spatial = self.spatial.mode is not None
        self.spatial.close()
        self.close_observation()
        self.selected = (label, index)
        self.begin_map_arrival(from_spatial=was_spatial)
        self.focus = position.astype(float)
        self.distance = self.zoom = distance
        self.close_search()

    def open_catalogue_system(self, index):
        if self.kinds[index] == CENTER and self.spatial.center_data is not False:
            # Fly to Sgr A* on the map, then enter the S-star cluster in AU.
            self.focus_selection("object", index, self.objects[index], 6.0)
            self.pending_system = SGR_A_HOST, None
            return True
        if self.kinds[index] != PLANET_SYSTEM:
            return False
        host = self.names[index]
        if host.casefold() not in self.spatial.systems:
            return False
        return self.approach_system(host) or self.spatial.open_system(host)

    def approach_system(self, host, planet_index=None):
        index = self.system_map_indices.get(host.casefold())
        if index is None:
            return False
        self.set_stellar_epoch(0)
        self.show_planets = True
        distance = float(np.clip(self.distances[index, 1] * 0.06, 8, 120))
        self.focus_selection("object", index, self.objects[index], distance)
        self.pending_system = host, planet_index
        return True

    def begin_map_arrival(self, *, from_spatial=False):
        self.return_after_map_arrival = False
        self.press, self.dragged = None, False
        focus, distance, _ = self.rendered_map_pose or (self.focus, self.distance, self.pitch)
        if from_spatial:
            # The scene uses AU or Mpc. Transfer the view direction into the
            # parsec map, beginning outside the previous map framing.
            offset = -self.camera.forward * min(MAX_MAP_DISTANCE_PC, distance * 2.5)
        else:
            offset = self.camera.position - self.solar.Vec3(*focus)
        self.map_arrival = (focus.copy(), offset, self.camera.getQuat(), 0.0, None)
        self.flyout_time = None
        self.flyin = None

    def cancel_map_arrival(self):
        _, distance, pitch = self.rendered_map_pose or (self.focus, self.distance, self.pitch)
        self.pitch = pitch
        self.focus = np.asarray(tuple(self.camera.position + self.camera.forward * distance))
        self.distance = self.zoom = distance
        baseline = level_orientation(-self.orbit_offset(self.yaw, self.pitch))
        self.map_drag.rotation = self.camera.getQuat() * baseline.conjugate()
        self.map_drag.rotation.normalize()
        self.rendered_map_pose = (self.focus.copy(), distance, pitch)
        self.map_arrival = None
        self.pending_nebula = self.pending_system = None
        self.return_after_map_arrival = False

    def visible_kind(self, kind):
        return kind != PLANET_SYSTEM or self.show_planets

    def nebula_inspection_diameter(self, index):
        if index in self.nebula_diameters:
            return self.nebula_diameters[index]
        entry = self.nebulae[index]
        if (angular := entry.get("angular_diameter_deg")) and entry["distance_pc"]:
            return 2 * entry["distance_pc"][1] * math.tan(math.radians(angular * .5))
        return 2.0

    def select_nebula(self, index, observe=False):
        was_spatial = self.spatial.mode is not None
        self.close_observation()
        self.selected = ("nebula", index)
        identifier = self.nebulae[index]["id"]
        model_distance = 3.0 if identifier == "M016" else 3.9
        if observe:
            self.spatial.close()
        if index in self.nebula_positions:
            self.begin_map_arrival(from_spatial=was_spatial)
            self.focus = self.nebula_positions[index].copy()
            if observe:
                self.distance = self.zoom = model_distance * self.nebula_inspection_diameter(index) * 0.5
                self.pending_nebula = index
                self.preload_nebula_model(self.nebulae[index])
                return
            distance = self.nebulae[index]["distance_pc"][1]
            framing = float(np.clip(distance * 0.06, 20, 600))
            if index in self.nebula_diameters:
                framing = min(framing, self.nebula_diameters[index] * 20)
            self.distance = self.zoom = framing
        if observe:
            self.open_observation(index, model_distance)

    def open_observation(self, index, distance, *, from_map=False):
        self.pending_nebula = None
        self.standalone_return_pose = None
        if from_map:
            self.orbit_yaw, self.orbit_pitch = self.yaw, self.rendered_map_pose[2]
            self.nebula_drag.rotation = self.map_drag.rotation
        else:
            if self.map_arrival is not None:
                self.cancel_map_arrival()
            self.standalone_return_pose = (
                self.solar.Vec3(self.camera.position), self.camera.getQuat(),
            )
            self.orbit_yaw, self.orbit_pitch = 12.0, 12.0
            self.nebula_drag.reset()
        entry = self.nebulae[index]
        identifier = entry["id"]
        self.model_distance = self.model_render_distance = distance
        # A map flight already reaches the inspection distance in parsecs.
        # Only standalone previews need a separate approach.
        self.model_arrival_time = None if from_map else 0.0
        self.observation_volume_motion = self.map_volume_motion if from_map else 1.0
        if identifier in PROFILES:
            self.volume.configure(identifier)
        if "model" in entry and (identifier == "M001" or identifier not in PROFILES):
            self.show_nebula_model(entry)
        self.observing = True

    def preload_nebula_model(self, entry):
        source = entry.get("model", {})
        path = DATA_FILE.parents[2] / source.get("file", "")
        if path.suffix != ".bam" or entry["id"] in self.unavailable_models:
            return
        if self.nebula_load is not None:
            identifier, request = self.nebula_load
            if identifier == entry["id"]:
                return
            request.cancel()
        from panda3d.core import Filename
        from ursina.application import base

        request = base.loader.loadModel(Filename.fromOsSpecific(str(path)), okMissing=True, blocking=False)
        self.nebula_load = entry["id"], request

    def show_nebula_model(self, entry, *, variant=None):
        from panda3d.core import TransparencyAttrib

        identifier = entry["id"] if variant is None else (entry["id"], variant)
        if identifier in self.unavailable_models:
            return
        source = entry[variant or "model"]
        if "layers" in source:
            self.show_nebula_layers(identifier, source["layers"])
            return
        cached = self.cassiopeia_models.get(variant) if entry["id"] == "CAS-A" else None
        if cached is not None:
            self.activate_nebula_model(cached, variant)
            return
        try:
            path = DATA_FILE.parents[2] / source["file"]
            staged = self.nebula_load
            if staged is not None and staged[0] == identifier and staged[1].done():
                model = staged[1].result()
                self.nebula_load = None
            else:
                model = self.solar.load_model(path.name, folder=path.parent)
            emission = self.solar.load_texture(source["emission"]) if "emission" in source else None
        except (OSError, KeyError, ValueError, RuntimeError):
            model = None
        if not model or ("emission" in source and not emission):
            self.unavailable_models.add(identifier)
            return
        if entry["id"] == "CAS-A":
            entity = self.solar.Entity(parent=self.model_stage, shader=self.model_shader)
            self.cassiopeia_models[variant] = entity
        else:
            if self.shared_nebula_model is None:
                self.shared_nebula_model = self.solar.Entity(parent=self.model_stage, shader=self.model_shader)
            entity = self.shared_nebula_model
        self.activate_nebula_model(entity, variant)
        self.model_object.model = model
        self.model_object.double_sided = source.get("double_sided", False)
        self.model_object.shader = self.emission_model_shader if emission else self.model_shader
        self.model_object.setTransparency(TransparencyAttrib.M_alpha if emission else TransparencyAttrib.M_none)
        self.model_object.setDepthWrite(not emission)
        if emission:
            self.model_object.set_shader_input("emission_map", emission)
            self.model_object.set_shader_input("emission_opacity", 1.0)
        else:
            self.model_object.set_shader_input("has_nebula_texture", int(source["textured"]))
            self.model_object.set_shader_input("has_nebula_vertex_color", int(source.get("vertex_colors", False)))
            self.model_object.set_shader_input("nebula_color", tuple(source["color"]))
        self.model_object.position = (0, 0, 0)
        self.model_object.scale = 1
        self.model_object.rotation = (0, 0, 0)
        if emission:
            # The VR mesh sits off-center in the parent remnant scene.
            # Center this standalone view on the published component.
            lower, upper = self.model_object.model.getTightBounds(self.model_object)
            self.model_object.model.setPos(self.model_object.model.getPos() - (lower + upper) * .5)
        if extent := source.get("preview_extent"):
            self.model_object.scale = 2.0 / extent
        else:
            self.solar.normalize_imported_model(self.model_object, 1.0)
        self.model_object.rotation = (15, -12, 0)

    def activate_nebula_model(self, entity, variant):
        if self.model_object is not None and self.model_object is not entity:
            self.model_object.enabled = False
        if self.nebula_layer_group is not None:
            self.nebula_layer_group.enabled = False
        self.model_object = entity
        entity.enabled = True
        self.nebula_model_variant = variant
        self.model_stage.enabled = True

    def show_nebula_layers(self, identifier, layers):
        from panda3d.core import TransparencyAttrib

        if self.nebula_layer_group is None:
            assets = []
            try:
                for layer in layers:
                    path = DATA_FILE.parents[2] / layer["file"]
                    mesh = self.solar.load_model(path.name, folder=path.parent)
                    emission = self.solar.load_texture(layer["emission"])
                    if not mesh or not emission:
                        raise ValueError(f"Missing IC 443 asset: {path.name}")
                    assets.append((mesh, emission, layer))
            except (OSError, KeyError, ValueError, RuntimeError):
                self.unavailable_models.add(identifier)
                return
            group = self.solar.Entity(parent=self.model_stage)
            for mesh, emission, layer in assets:
                component = self.solar.Entity(parent=group, model=mesh, shader=self.emission_model_shader)
                component.set_shader_input("emission_map", emission)
                component.set_shader_input("emission_opacity", layer["opacity"])
                component.setTransparency(TransparencyAttrib.M_alpha)
                component.setDepthWrite(False)
                component.setBin("fixed", layer["order"])
            self.solar.normalize_imported_model(group, 1.0)
            self.nebula_layer_group = group
        if self.model_object is not None:
            self.model_object.enabled = False
        self.nebula_layer_group.enabled = True
        self.model_stage.enabled = True

    def close_observation(self):
        self.pending_system = None
        self.hide_orbitless_reference()
        if getattr(self, "nebula_reference_index", -1) >= 0:
            self.solar.hide_reference_image()
            self.nebula_reference_index = -1
        if self.observing:
            for point, _ in self.nebula_ionizing_stars.values():
                point.hide()
        if self.observing and self.selected and self.selected[0] == "nebula" and self.selected[1] in self.nebula_positions:
            index = self.selected[1]
            self.focus = self.nebula_positions[index].copy()
            radius = self.nebula_inspection_diameter(index) * 0.5
            self.distance = self.zoom = self.camera.position.length() * radius
            self.camera.position = self.solar.Vec3(*self.focus) + self.camera.position * radius
            self.yaw, self.pitch = self.orbit_yaw, self.orbit_pitch
            self.map_drag.rotation = self.nebula_drag.rotation
            self.rendered_map_pose = self.focus.copy(), self.distance, self.pitch
        elif self.observing and self.standalone_return_pose is not None:
            position, orientation = self.standalone_return_pose
            self.camera.position = position
            self.camera.setQuat(orientation)
        self.standalone_return_pose = None
        self.pending_nebula = None
        self.press, self.dragged = None, False
        self.observing = False
        self.model_stage.enabled = False
        self.volume.entity.enabled = False
        self.catalogue_root.position = (0, 0, 0)
        self.catalogue_root.scale = 1
        self.catalogue_root.enabled = True

    def hide_orbitless_reference(self):
        if getattr(self, "orbitless_reference_index", -1) >= 0:
            self.solar.hide_reference_image()
            self.orbitless_reference_index = -1

    def observation_input(self, key):
        _, index = self.selected
        entry = self.nebulae[index]
        if key in {"escape", "n"}:
            self.close_observation()
        elif key == "l":
            self.catalogue_markers = not self.catalogue_markers
        elif key == "u":
            regions = self.linked_nebula_regions(entry)
            if len(regions) > 1:
                self.select_nebula(regions[(regions.index(index) + 1) % len(regions)], observe=True)
        elif key == "i" and entry["images"]:
            images = entry["images"]
            keys = self.solar.held_keys
            step = -1 if any(keys.get(key, 0) for key in ("shift", "left shift", "right shift")) else 1
            self.nebula_reference_index = (self.nebula_reference_index + 1 + step) % (len(images) + 1) - 1
            if self.nebula_reference_index < 0:
                self.solar.hide_reference_image()
            else:
                image = images[self.nebula_reference_index]
                texture = self.solar.load_texture(image["texture"])
                if texture:
                    instrument = "/".join(name for name in ("NIRCam", "MIRI")
                                          if f"-{name.lower()}-" in image["texture"])
                    caption = f"NASA {image['mission']} {instrument}".strip()
                    self.solar.display_reference_image(texture, caption, image["aspect"])
                else:
                    self.solar.hide_reference_image()
        elif key in {"page up", "page down"}:
            step = -1 if key == "page up" else 1
            for offset in range(1, len(self.nebulae) + 1):
                candidate = (index + offset * step) % len(self.nebulae)
                if self.nebulae[candidate]["id"] in PROFILES or "model" in self.nebulae[candidate]:
                    self.select_nebula(candidate, observe=True)
                    break
        elif key == "g" and entry["id"] == "SN-1006" and SN1006_SHOCK in self.volume.emission_grids:
            self.volume.configure("SN-1006" if self.volume.identifier == SN1006_SHOCK else SN1006_SHOCK)
        elif key == "g" and "model" in entry and entry["id"] in PROFILES:
            if (self.model_stage.enabled and "iron_model" in entry
                    and self.nebula_model_variant is None
                    and (entry["id"], "iron_model") not in self.unavailable_models):
                self.show_nebula_model(entry, variant="iron_model")
            elif self.model_stage.enabled:
                self.model_stage.enabled = False
            else:
                self.show_nebula_model(entry)
        elif key == "o":
            import webbrowser

            if self.nebula_reference_index >= 0:
                webbrowser.open(entry["images"][self.nebula_reference_index]["url"])
            elif entry["id"] == "M016" and self.volume.has_pillars:
                webbrowser.open(PILLARS_SOURCE)
            elif entry["id"] == "M057":
                webbrowser.open(RING_NEBULA_SOURCE)
            elif entry["id"] == "C063":
                webbrowser.open(HELIX_SOURCE)
            elif entry["id"] == "M027":
                webbrowser.open(DUMBBELL_SOURCE)
            elif entry["id"] == "C006":
                webbrowser.open(CATS_EYE_SOURCE)
            elif entry["id"] == "C011":
                webbrowser.open(BUBBLE_SOURCE)
            elif entry["id"] == "CAS-A" and "CAS-A" in self.volume.emission_grids and not self.model_stage.enabled:
                webbrowser.open(CAS_A_SOURCE)
            elif entry["id"] == "ETA-CAR" and "ETA-CAR" in self.volume.emission_grids:
                webbrowser.open(HOMUNCULUS_SOURCE)
            elif entry["id"] == "SN-1006" and "SN-1006" in self.volume.emission_grids:
                webbrowser.open(SN1006_SOURCE)
            else:
                if self.model_stage.enabled:
                    source = entry[getattr(self, "nebula_model_variant", None) or "model"]
                else:
                    source = entry["images"][0]
                webbrowser.open(source["url"])
        elif key in {"scroll up", "scroll down"}:
            factor = wheel_zoom_multiplier(key == "scroll up")
            self.model_distance = float(np.clip(self.model_distance * factor, 1.86, 9.0))

    @staticmethod
    def orbit_offset(yaw, pitch):
        yaw, pitch = math.radians(yaw), math.radians(pitch)
        return np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)))

    def linked_nebula_regions(self, entry):
        parent = entry.get("parent_nebula", entry["id"])
        return [index for index, candidate in enumerate(self.nebulae)
                if candidate.get("parent_nebula", candidate["id"]) == parent]

    def update_observation(self, dt):
        if self.nebula_reference_index >= 0:
            self.solar.layout_reference_image()
        _, index = self.selected
        entry = self.nebulae[index]
        self.galaxy_geometry.enabled = False
        mouse = self.solar.mouse
        turn = keyboard_turn(self.solar.held_keys, dt)
        controls_active = dt and not self.search_panel.enabled and not getattr(self.solar, "reference_expanded", False)
        rotating = False
        if controls_active:
            self.nebula_drag.turn(*turn)
            rotating = any(turn)
            if (mouse.left or mouse.right) and not mouse.middle:
                self.nebula_drag.drag(mouse, self.solar.window)
                rotating |= any(mouse.velocity)
        moving = (rotating or self.model_arrival_time is not None
                  or not math.isclose(self.model_render_distance, self.model_distance, rel_tol=.002))
        self.observation_volume_motion = ease_volume_motion(self.observation_volume_motion, moving, dt)
        self.model_render_distance = ease_zoom(self.model_render_distance, self.model_distance, dt)
        distance = self.model_render_distance
        if self.model_arrival_time is not None:
            self.model_arrival_time += dt
            arrival = flight_progress(self.model_arrival_time, 1.35)
            distance *= 2.5 ** (1.0 - arrival)
            if arrival >= 1.0:
                self.model_arrival_time = None
        position = self.orbit_offset(self.orbit_yaw, self.orbit_pitch) * distance
        self.nebula_drag.apply(self.camera, (0, 0, 0), position)
        position = self.camera.position
        center = self.nebula_positions.get(index)
        if center is not None:
            # Unmeasured models retain their existing local inspection scale.
            # The surrounding catalogue remains in the same parsec frame.
            scale = 2.0 / self.nebula_inspection_diameter(index)
            self.catalogue_root.enabled = True
            self.catalogue_root.scale = scale
            self.catalogue_root.position = tuple(-scale * center)
            eye = center + np.array(tuple(position)) / scale
            self.set_map_clip_planes(position.length() / scale, scale)
            self.update_observed_starfield(eye, include_gaia=True, include_hipparcos=True)
            if index in self.nebula_ionizing_stars:
                point, offset_pc = self.nebula_ionizing_stars[index]
                # The vertex is at the point's local origin. Keep photometry in parsecs.
                eye_from_star = np.asarray(tuple(position)) / scale - offset_pc
                point.setShaderInput("observer", tuple(float(axis) for axis in eye_from_star))
                point.show()
            for kind, layer in self.layers.items():
                layer.show() if self.catalogue_markers and self.visible_kind(kind) else layer.hide()
            self.update_map_volumes(eye=eye, exclude=index, moving=self.observation_volume_motion)
        else:
            self.catalogue_root.enabled = False
            self.camera.clip_plane_near = 0.02
            self.camera.clip_plane_far = 30
        self.volume.show(position, not self.model_stage.enabled and entry["id"] in PROFILES,
                         moving=self.observation_volume_motion,
                         orientation=self.nebula_orientations.get(index))

    def overview_visible(self):
        distance = self.rendered_map_pose[1] if self.rendered_map_pose else self.distance
        return not self.observing and distance >= MODEL_MIN_DISTANCE_PC

    def set_map_clip_planes(self, distance_pc, units_per_pc=1.0):
        # Preserve parsec-space visibility when inspection rescales the scene.
        near = max(0.0004, min(20.0, distance_pc * 0.001)) * units_per_pc
        far = MAP_FAR_PLANE_PC * units_per_pc
        if not math.isclose(self.camera.clip_plane_near, near, rel_tol=1e-6):
            self.camera.clip_plane_near = near
        if not math.isclose(self.camera.clip_plane_far, far, rel_tol=1e-6):
            self.camera.clip_plane_far = far

    def pick(self):
        origin = np.array(tuple(self.camera.position))
        right, up, forward = (np.array(tuple(vector)) for vector in
                              (self.camera.right, self.camera.up, self.camera.forward))
        fov = np.tan(np.radians([self.camera.lens.getHfov(), self.camera.lens.getVfov()]) / 2)
        cursor = self.solar.cursor_lens_position()
        # Project directly to the cursor-relative lens plane. The residuals
        # remain homogeneous until a candidate passes the pick radius.
        camera_axes = np.column_stack((right / fov[0] - cursor[0] * forward,
                                       up / fov[1] - cursor[1] * forward, forward))
        candidates = () if self.stellar_epoch_myr else (("object", self.objects),)
        if self.rendered_map_pose and self.rendered_map_pose[1] < NEARBY_STAR_LIMIT_PC:
            candidates += (("star", self.stars),)
        if self.dr4_starfield is not None and not self.dr4_starfield.isHidden():
            candidates += (("dr4", self.dr4_positions),)
        if any(field is not None and not field.isHidden() for field in (self.map_starfield, self.nearby_starfield)):
            candidates += (("hip", self.hipparcos_positions),)
        best = (0.025 ** 2, None)
        for label, objects in candidates:
            mask = None
            if label == "star":
                mask = self.star_visibility_mask()
            elif label == "dr4" and self.stellar_epoch_myr:
                mask = self.dr4_orbit_mask
            elif label == "hip" and self.map_starfield.isHidden():
                mask = self.hipparcos_without_gaia
            elif label == "object" and not self.show_planets:
                mask = self.kinds != PLANET_SYSTEM
            visible_ids = np.flatnonzero(mask) if mask is not None else None
            points = objects if visible_ids is None else objects[visible_ids]
            local = (points - origin) @ camera_axes
            depth = local[:, 2]
            residual = local[:, 0] ** 2 + local[:, 1] ** 2
            depth_squared = depth ** 2
            valid = ((depth > self.camera.clip_plane_near) & (depth < self.camera.clip_plane_far)
                     & (residual < best[0] * depth_squared))
            indexes = np.flatnonzero(valid)
            if indexes.size:
                score = residual[indexes] / depth_squared[indexes]
                match = int(np.argmin(score))
                index = indexes[match]
                if visible_ids is not None:
                    index = visible_ids[index]
                identifier = self.hipparcos_ids[index] if label == "hip" else index
                best = score[match], (label, int(identifier))
        if best[1] is None and self.map_arrival is not None:
            return
        self.hide_orbitless_reference()
        self.selected = best[1]
        if self.selected and self.selected[0] == "object" and self.selected[1] >= self.nebula_offset:
            nebula_index = tuple(self.nebula_positions)[self.selected[1] - self.nebula_offset]
            entry = self.nebulae[nebula_index]
            self.select_nebula(nebula_index, observe=entry["id"] in PROFILES or "model" in entry)
        elif self.selected:
            label, index = self.selected
            if label == "star":
                self.focus_selection(label, index, self.stars[index], 26.0)
            elif label == "dr4":
                self.focus_selection(label, index, self.dr4_positions[index], 26.0)
            elif label == "hip":
                self.focus_selection(label, index, self.hipparcos_entries[index][0], 26.0)
            elif not self.open_catalogue_system(index):
                distance = float(np.clip(self.distances[index, 1] * 0.16, 32, 1600))
                self.focus_selection(label, index, self.objects[index], distance)

    def update(self, dt):
        mouse = self.solar.mouse
        keys = self.solar.held_keys
        if self.search_panel.enabled and not self.search_field.active:
            self.search_field.active = True
        viewport = tuple(float(value) for value in self.solar.window.size)
        if viewport != getattr(self, "light_viewport", None):
            self.root.setShaderInput("lightViewport", viewport)
            self.light_viewport = viewport
        edge = self.solar.window.aspect_ratio * 0.5
        self.title.x = self.details.x = self.details_live.x = self.scale_text.x = -edge + 0.035
        if self.spatial.mode:
            self.catalogue_root.enabled = self.galaxy_geometry.enabled = False
            for label in (*self.legend, *self.names_on_map.values(), self.pick_marker):
                label.enabled = False
            self.spatial.update(dt)
            return
        if self.observing:
            for label in (*self.legend, *self.names_on_map.values()):
                label.enabled = False
            self.update_observation(dt)
            self.update_text()
            return
        if self.orbitless_reference_index >= 0:
            self.solar.layout_reference_image()
        self.catalogue_root.enabled = True
        if self.press is not None:
            self.dragged |= math.hypot(mouse.x - self.press[0], mouse.y - self.press[1]) >= DRAG_THRESHOLD
        map_controls = (not self.search_panel.enabled and not self.scale_transfer_active
                        and not getattr(self.solar, "reference_expanded", False)
                        and self.map_arrival is None)
        if map_controls:
            self.map_drag.turn(*keyboard_turn(keys, dt))
            if mouse.middle:
                self.dragged = True
            elif (self.dragged and self.press is not None) or mouse.right:
                self.map_drag.drag(mouse, self.solar.window)
        self.distance = ease_zoom(self.distance, self.zoom, dt) if dt else self.zoom
        if map_controls and self.pending_nebula is None and self.pending_system is None:
            pan = map_pan(self.camera, keys, mouse, self.solar.window, self.distance, dt)
            if pan is not None:
                self.focus += np.array(tuple(pan))
        focus, distance, pitch = self.focus, self.distance, self.pitch
        blend = None
        return_pose = None
        arrival_pose = None
        finished_flyout = False
        if self.flyin is not None:
            start_focus, start_offset, start_rotation, elapsed = self.flyin
            elapsed += dt
            progress = flight_progress(elapsed, 2.4)
            self.flyin = start_focus, start_offset, start_rotation, elapsed
            focus = start_focus
            return_pose = start_offset, start_rotation
            blend = 1.0 - progress
        elif self.flyout_time is not None:
            self.flyout_time += dt
            progress = flight_progress(self.flyout_time, 2.6)
            blend = progress
            if progress >= 1.0:
                self.flyout_time = None
                finished_flyout = True
        elif self.map_arrival is not None:
            start_focus, start_offset, start_rotation, elapsed, duration = self.map_arrival
            elapsed += dt
            if duration is None:
                span = max(start_offset.length(), np.linalg.norm(focus - start_focus))
                duration = scaled_flight_duration(span, distance)
            progress = flight_progress(elapsed, duration)
            self.map_arrival = None if progress >= 1.0 else (start_focus, start_offset, start_rotation, elapsed, duration)
            focus = start_focus + (focus - start_focus) * progress
            if self.map_arrival is not None:
                arrival_pose = start_focus, start_offset, start_rotation, progress
        offset = self.orbit_offset(self.yaw, pitch)
        self.map_drag.apply(self.camera, focus, offset * distance)
        if arrival_pose is not None:
            start_focus, start_offset, start_rotation, progress = arrival_pose
            pivot = self.solar.Vec3(*focus)
            relative = approach_offset(start_offset, self.camera.position - pivot, progress)
            if self.selected is None and distance >= MODEL_MIN_DISTANCE_PC:
                # Keep the departure region framed until the wider view can contain it.
                fraction = pullback_focus_fraction(relative.length(), start_offset.length(), distance, progress)
                focus = start_focus + (self.focus - start_focus) * fraction
                pivot = self.solar.Vec3(*focus)
            self.camera.position = pivot + relative
            orientation = blend_orientation(start_rotation, self.camera.getQuat(), progress)
            if self.selected is not None:
                direction = self.solar.Vec3(*self.focus) - self.camera.position
                orientation = track_arrival_target(orientation, direction, progress)
            self.camera.setQuat(orientation)
            distance = relative.length()
        if blend is not None:
            anchor, orientation = self.solar_pose
            pivot = self.solar.Vec3(*focus)
            target_offset, target_rotation = return_pose or (self.camera.position - pivot, self.camera.getQuat())
            solar_offset = self.solar.Vec3(*anchor)
            relative = approach_offset(solar_offset, target_offset, blend)
            center_fraction = pullback_focus_fraction(
                relative.length(), solar_offset.length(), target_offset.length(), blend
            )
            focus = focus * center_fraction
            pivot = self.solar.Vec3(*focus)
            self.camera.position = pivot + relative
            heading = blend_orientation(orientation, target_rotation, blend)
            if return_pose is None:
                # Follow the visible center as the frame widens from the Sun to the galaxy.
                heading = track_arrival_target(heading, -relative, blend)
            self.camera.setQuat(heading)
            distance = relative.length()
            if self.flyin is not None and blend <= 0.0:
                self.solar.leave_galaxy()
                return
        self.rendered_map_pose = focus.copy(), distance, pitch
        if self.return_after_map_arrival and self.map_arrival is None:
            self.return_after_map_arrival = False
            self.return_to_solar_system()
        if finished_flyout:
            self.solar.finish_galaxy_menu_arrival()
        if self.pending_system is not None and self.map_arrival is None:
            host, planet_index = self.pending_system
            self.pending_system = None
            self.spatial.inspect_system(host, planet_index)
            self.update(0)
            return
        waiting_for_model = (self.pending_nebula is not None and self.nebula_load is not None
                             and self.nebula_load[0] == self.nebulae[self.pending_nebula]["id"]
                             and not self.nebula_load[1].done())
        if self.pending_nebula is not None and self.map_arrival is None and not waiting_for_model:
            index = self.pending_nebula
            self.open_observation(index, distance * 2.0 / self.nebula_inspection_diameter(index), from_map=True)
            for label in (*self.legend, *self.names_on_map.values()):
                label.enabled = False
            self.update_observation(0.0)
            self.update_text()
            return
        self.set_map_clip_planes(distance)
        if self.stellar_epoch_myr:
            self.map_volume_render_view = None
            for volume in self.map_volumes.values():
                if volume.entity.enabled:
                    volume.entity.enabled = False
        else:
            self.update_map_volumes(dt=dt)
        self.update_observed_starfield(
            self.camera.position, include_gaia=distance < NEARBY_STAR_LIMIT_PC, include_hipparcos=distance < 6500
        )
        light_visibility = 0.0 if self.stellar_epoch_myr else float(np.clip(distance / MODEL_MIN_DISTANCE_PC * 2 - 1, 0, 1))
        show_markers = not self.stellar_epoch_myr and (self.catalogue_markers or not light_visibility)
        for kind, layer in self.layers.items():
            visible = not self.stellar_epoch_myr and (show_markers or kind == PLANET_SYSTEM) and self.visible_kind(kind)
            layer.show() if visible else layer.hide()
        for index, label in self.names_on_map.items():
            visible = False
            if show_markers:
                position, visible = self.solar.world_to_ui_position(self.solar.Vec3(*self.objects[index]))
                if visible:
                    label.position = position
                    label.y += 0.019
            if label.enabled != visible:
                label.enabled = visible
        if self.galaxy_geometry.enabled != (light_visibility > 0):
            self.galaxy_geometry.enabled = light_visibility > 0
        if light_visibility:
            self.disk.update(focal_pixels(self.camera, self.solar.window), np.array(tuple(self.camera.position)),
                             light_visibility)
        legend_visibility = [show_markers] * (len(self.legend) - 2)
        legend_visibility.extend((self.show_planets and not self.stellar_epoch_myr,
                                  show_markers and bool(self.nebula_positions)))
        for label, visible in zip(self.legend, legend_visibility):
            label.x = edge - 0.035
            if label.enabled != visible:
                label.enabled = visible
        self.update_text()

    def create_dr4_starfield(self):
        self.dr4_star_ids = np.empty(0, dtype=np.int64)
        self.dr4_velocity = None
        self.dr4_orbit_mask = None
        if not GAIA_DR4_FILE.is_file():
            return None, 0
        with np.load(GAIA_DR4_FILE, allow_pickle=False) as data:
            keep = ~np.isin(data["source_id"], self.star_ids)
            if not np.any(keep):
                return None, 0
            self.dr4_star_ids = data["source_id"][keep]
            self.dr4_astrometry = np.column_stack(
                [data[name][keep] for name in ("parallax", "parallax_error", "phot_g_mean_mag")],
            )
            parallax, _, apparent_magnitude = self.dr4_astrometry.T
            distance = 1000.0 / parallax
            ra, dec = data["ra"][keep], data["dec"][keep]
            self.dr4_reference = equatorial_to_galactic(ra, dec, distance)[[0, 2, 1]].T
            self.dr4_positions = self.dr4_reference
            self.dr4_elapsed_days = 0.0
            if {"pmra", "pmdec", "radial_velocity"} <= set(data.files):
                pmra, pmdec, radial = (data[name][keep] for name in ("pmra", "pmdec", "radial_velocity"))
                self.dr4_has_motion = np.isfinite(pmra) & np.isfinite(pmdec)
                self.dr4_radial_velocity = radial
                self.dr4_orbit_mask = self.dr4_has_motion & np.isfinite(radial)
                self.dr4_velocity = galactic_velocity(
                    distance, ra, dec, np.where(self.dr4_has_motion, pmra, 0.),
                    np.where(self.dr4_has_motion, pmdec, 0.), radial,
                )[:, [0, 2, 1]]
            magnitude = magnitude_at_distance(apparent_magnitude, distance, 10.0)
            bp_rp = data["bp_rp"][keep]
        colors = dr4_star_colors(bp_rp)
        photometry = stellar_flux_attributes(magnitude)
        node = star_points(self.catalogue_root, "ESA Gaia DR4", self.dr4_positions, colors, 1.0,
                           dynamic=self.dr4_velocity is not None, photometry=photometry)
        style_light_points(node, self.stellar_photometry_shader, 0, 1.0, 1.85, 2.95)
        node.hide()
        return node, len(distance)

    def update_dr4_positions(self, *, force=False):
        if self.dr4_velocity is None:
            return
        if self.stellar_epoch_myr:
            if not force:
                return
            elapsed = 0.0
            valid = self.dr4_orbit_mask
            positions = self.dr4_reference.copy()
            # The existing galactic orbit model takes J2016 as its origin.
            reference = self.dr4_reference[valid] + self.dr4_velocity[valid] * (
                (GAIA_EPOCH_JD - GAIA_DR4_EPOCH_JD) * KM_S_TO_PC_DAY
            )
            positions[valid] = integrate_nearby_orbits(
                reference, self.dr4_velocity[valid], self.galaxy_geometry.position, self.stellar_epoch_myr,
            )
        else:
            day = self.solar.start_jd + self.solar.sim_days
            elapsed = float(np.clip(day - GAIA_DR4_EPOCH_JD, -365250., 365250.))
            if not force and abs(elapsed - self.dr4_elapsed_days) < 1.0:
                return
            positions = self.dr4_reference + self.dr4_velocity * (elapsed * KM_S_TO_PC_DAY)
        if self.selected and self.selected[0] == "dr4":
            index = self.selected[1]
            self.focus += positions[index] - self.dr4_positions[index]
        self.dr4_positions = positions
        self.dr4_elapsed_days = elapsed
        update_star_vertices(self.dr4_starfield, positions)

    def update_observed_starfield(self, eye, *, include_gaia, include_hipparcos):
        observer = tuple(float(axis) for axis in eye)
        show_hipparcos = include_hipparcos and not self.stellar_epoch_myr and not self.white_dwarfs_only
        if self.map_starfield is not None and show_hipparcos:
            self.update_hipparcos_positions()
        use_filtered = show_hipparcos and include_gaia and self.nearby_starfield is not None
        for node, visible in ((self.map_starfield, show_hipparcos and not use_filtered),
                              (self.nearby_starfield, use_filtered)):
            if node is not None:
                if visible:
                    node.setShaderInput("observer", observer)
                    node.show()
                else:
                    node.hide()
        if include_gaia:
            self.update_nearby_stars()
            self.star_node.setShaderInput("observer", observer)
            self.star_node.show()
        else:
            self.star_node.hide()
        if self.dr4_starfield is not None:
            if include_gaia and not self.white_dwarfs_only and (not self.stellar_epoch_myr or self.dr4_orbit_mask is not None):
                self.update_dr4_positions()
                self.dr4_starfield.setShaderInput("observer", observer)
                self.dr4_starfield.show()
            else:
                self.dr4_starfield.hide()

    def update_map_volumes(self, *, eye=None, exclude=None, moving=None, dt=None):
        if eye is None:
            eye = np.array(tuple(self.camera.position))
        forward = np.array(tuple(self.camera.forward))
        screen_axes = np.array((tuple(self.camera.right), tuple(self.camera.up)))
        half_fov = np.radians((self.camera.lens.getHfov(), self.camera.lens.getVfov())) * .5
        slope = np.tan(half_fov)
        plane_length = np.hypot(1.0, slope)
        focal = focal_pixels(self.camera, self.solar.window)
        if moving is None:
            previous = self.map_volume_camera
            self.map_volume_camera = eye, screen_axes
            camera_moved = previous is not None and (
                np.linalg.norm(eye - previous[0]) > max(self.distance, .001) * 1e-5
                or np.max(np.abs(screen_axes - previous[1])) > 1e-5
            )
            moving = (camera_moved or not math.isclose(self.distance, self.zoom, rel_tol=.002)
                      or self.scale_transfer_active or self.map_arrival is not None)
            self.map_volume_motion = (float(moving) if dt is None
                                      else ease_volume_motion(self.map_volume_motion, moving, dt))
            moving = self.map_volume_motion
        render_view = tuple(eye), tuple(forward), tuple(screen_axes.flat), tuple(slope), focal, exclude, moving
        if render_view == getattr(self, "map_volume_render_view", None):
            return
        self.map_volume_render_view = render_view
        centers = self.map_volume_centers
        diameters = self.map_volume_diameters
        delta = centers - eye
        depth = delta @ forward
        # The enclosing sphere keeps rotated volume corners inside the culling margin.
        radius = diameters * (math.sqrt(3.0) * .5)
        margin = depth[:, None] * slope + radius[:, None] * plane_length
        in_frame = (depth > -radius) & np.all(np.abs(delta @ screen_axes.T) <= margin, axis=1)
        angular_pixels = focal * diameters / np.maximum(np.linalg.norm(delta, axis=1), diameters * .5)
        fade = np.clip((angular_pixels - 1.5) / 3.0, 0.0, 1.0)
        opacity = fade * fade * (3.0 - 2.0 * fade)
        for row, (index, volume) in enumerate(self.map_volumes.items()):
            visible = index != exclude and in_frame[row] and opacity[row] > 0
            volume.show(eye, bool(visible), centers[row], diameters[row],
                        moving=moving, opacity=opacity[row],
                        orientation=self.nebula_orientations.get(index))

    def update_text(self):
        selection = self.selected
        title = "우리은하 · 관측 지도"
        controls = (f"{ORBIT_HINT} · {PAN_HINT} · 클릭 천체 접근 · 1 태양계 · B 우리은하\n"
                    "2 태양 근방 · End 우리은하 정면 · 4 은하 중심 · 5 외계행성계 표식\n"
                    "6 성운 · 7 국부 우주 · 8 외계행성계 · L 관측 표식 · Tab 검색")
        if selection and selection[0] == "nebula":
            _, index = selection
            entry = self.nebulae[index]
            message = self.nebula_details(entry)
            if self.observing:
                title = NEBULA_NAMES_KO.get(entry["id"], entry["name"])
                if self.model_stage.enabled and entry["id"] == "SN-1987A":
                    message += "\n대마젤란은하 · 찬드라 관측으로 제약한 2017년(관측 30년) 시뮬레이션 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "CYGNUS-RIM":
                    message += "\n찬드라 공개 충격파·가스 구름 상호작용 시뮬레이션 · 국소 영역 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "V745-SCO":
                    message += "\n찬드라 X선 관측으로 제약한 2014년 신성 폭발 모형 · 보기용 비율"
                elif self.model_stage.enabled and entry["id"] == "U-SCO":
                    message += "\n찬드라 공개 3D 모형 · 2010년 신성 분출 초기 18시간 모의실험 · 보기용 비율"
                elif self.model_stage.enabled and entry["id"] == "G292":
                    message += "\n찬드라 X선 자료로 제약한 분출물 형상 · 공개 출력용 모델 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "IC-443":
                    message += "\n찬드라 공개 시뮬레이션 · 충격파·분출물·분자 가스와 X선 관측 구조 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "J0617":
                    message += "\n찬드라 X선 기반 펄서 주변 방출 구조 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "TYCHO":
                    message += "\n찬드라 X선 관측으로 제약한 3D 모의실험 · 분출물(주황)과 충격파(파랑)의 단면 · 보기용 배치"
                elif self.model_stage.enabled and entry["id"] == "DG-TAU":
                    message += "\n찬드라 X선 기반 3D 시각화 · 어린 별의 원반과 양방향 제트 · 보기용 배율과 색상"
                elif self.model_stage.enabled and entry["id"] == "BP-TAU":
                    message += "\nNASA 공개 3D 시뮬레이션 · 찬드라가 관측한 X선 플레어와 원반 · 보기용 배율"
                elif self.model_stage.enabled and entry["id"] == "CAS-A":
                    if self.nebula_model_variant == "iron_model":
                        message += "\n찬드라 철 방출 구조 · NASA 공개 2025년 3D · 보기용 배율과 표시색"
                    else:
                        message += "\nNASA 공개 2023년 3D 모델 · 보기용 배율과 표시색"
                elif self.model_stage.enabled and entry["id"] == "M001":
                    message += "\nNASA 찬드라 X선 기반 중심부 3D · 펄서·원반·제트 · 보기용 배율"
                elif self.model_stage.enabled:
                    message += "\nNASA 공개 3D 재구성"
                elif entry["id"] == "M016" and self.volume.has_pillars:
                    message += "\nNASA/STScI 창조의 기둥 3D 형상을 가스와 먼지로 렌더링 · 밀도·색은 시각화"
                elif entry["id"] == "CAS-A" and "CAS-A" in self.volume.emission_grids:
                    message += "\n찬드라 관측 기반 껍질·제트·중심 천체 · 껍질 폭 약 10광년 · 색은 시각화"
                elif entry["id"] == "ETA-CAR" and "ETA-CAR" in self.volume.emission_grids:
                    message += "\nNASA·ESO 관측 기반 3D 형상 · 폭 약 1광년 · 색은 시각화"
                elif entry["id"] == "SN-1006" and "SN-1006" in self.volume.emission_grids:
                    if self.volume.identifier == SN1006_SHOCK:
                        message += "\n찬드라 바깥 충격파 모형 · 공개된 일부 구간 · 별도 배율"
                    else:
                        message += "\n찬드라 관측 기반 분출물 모형 · 잔해 전체 폭 약 60광년 기준 · 색은 시각화"
                elif entry["id"] == "M057":
                    message += "\n허블 영상·분광 연구 기반 주고리 · 밀도와 색은 시각화"
                elif entry["id"] == "C063":
                    message += "\n허블·CTIO 관측 기반 내부 원반과 외곽 고리 · 밀도와 색은 시각화"
                elif entry["id"] == "M027":
                    message += "\n분광 관측 기반 산소·질소 방출층 · 시선 깊이와 색은 시각화"
                elif entry["id"] == "C006":
                    message += "\n허블·분광 관측 기반 중심부와 바깥 고리 9개 · 밀도와 색은 시각화"
                elif entry["id"] == "C011":
                    width = self.nebula_diameters[index] * PARSEC_TO_LIGHT_YEARS * (7. / 9.)
                    message += f"\n가스 껍질 약 {width:.1f}광년 · BD +60°2522의 관측 방향과 공통 거리 적용"
                elif entry["id"] in PROFILES:
                    message += "\nNASA 공개 형태에 기반한 가스 재구성 · 깊이·밀도·색은 시각화"
                    diameter = DIAMETER_LY.get(entry["id"])
                    if diameter is not None:
                        message += f" · 공개 폭 약 {diameter:g} 광년"
                else:
                    message += "\n이 천체의 3D 형태 자료는 아직 장면에 등록되지 않았습니다."
                if "angular_diameter_deg" in entry and index in self.nebula_positions:
                    width = self.nebula_inspection_diameter(index) * PARSEC_TO_LIGHT_YEARS
                    message += f"\n관측 각지름 {entry['angular_diameter_deg']:.2f}° · 주 방출 구조 폭 약 {width:.0f}광년"
                controls = f"{ORBIT_HINT}\nPgUp/PgDn 이전·다음 성운 · L 지도 표식 · O 출처 · Tab 검색 · Esc 지도 · 1 태양계"
                if entry["images"]:
                    controls += " · I / Shift+I 관측 사진 · F 사진 확대"
                if len(self.linked_nebula_regions(entry)) > 1:
                    controls += " · U 같은 잔해의 관측 지점"
                if ("model" in entry and entry["id"] in PROFILES
                        and entry["id"] not in self.unavailable_models):
                    controls += " · G NASA 3D"
                elif entry["id"] == "SN-1006" and SN1006_SHOCK in self.volume.emission_grids:
                    controls += " · G 분출물/충격파 전환"
                self.pick_marker.enabled = False
            else:
                message = f"{entry['name']} · N 3D 보기\n{message}"
                position = self.nebula_positions.get(index)
                self.pick_marker.enabled = False
                if position is not None:
                    self.pick_marker.position, self.pick_marker.enabled = self.solar.world_to_ui_position(
                        self.solar.Vec3(*position)
                    )
        elif selection is None and self.overview_visible():
            title = "우리은하 · 3D 구조"
            message = "Reid et al. (2019) · ESO/NASA/JPL-Caltech/R. Hurt 외부 시점 재구성"
            self.pick_marker.enabled = False
        elif selection is None:
            message = (f"Gaia 근방 별 {len(self.stars):,}개 · 산개성단 {self.counts[OPEN_CLUSTER]:,}개 · "
                       f"구상성단 {self.counts[GLOBULAR]:,}개 · 별 형성 영역 {self.counts[MASER]:,}곳\n"
                       f"외계행성계 {self.counts[PLANET_SYSTEM]:,}곳 · 성운 {len(self.nebulae):,}곳 · "
                       f"펄서 {self.counts[PULSAR]:,}개")
            if self.dr4_star_count and not self.stellar_epoch_myr and not self.white_dwarfs_only:
                message += f" · Gaia DR4 {self.dr4_star_count:,}개 (J2017.5 관측 기준)"
            self.pick_marker.enabled = False
        else:
            label, index = selection
            if label == "star":
                position = self.stars[index]
                magnitude, _, low, median, high = self.star_details[index]
                name = f"Gaia EDR3 {self.star_ids[index]}"
                hip_id = self.hipparcos_aliases.get(self.star_ids[index])
                if hip_id is not None:
                    name += f" · HIP {hip_id}"
                description = "Gaia GCNS"
                if self.white_dwarf_probability is not None:
                    probability = self.white_dwarf_probability[index]
                    if np.isfinite(probability):
                        description += f" · 백색왜성 후보 (카탈로그 확률 {probability:.1%})"
                        if self.white_dwarf_hydrogen_fit is not None:
                            temperature, temperature_error, mass, mass_error = self.white_dwarf_hydrogen_fit[index]
                            fit = []
                            if np.isfinite(temperature):
                                error = f" ±{temperature_error:,.0f}" if np.isfinite(temperature_error) else ""
                                fit.append(f"유효온도 {temperature:,.0f}{error} K")
                            if np.isfinite(mass):
                                error = f" ±{mass_error:.2f}" if np.isfinite(mass_error) else ""
                                fit.append(f"질량 {mass:.2f}{error} 태양 질량")
                            if fit:
                                description += "\n순수 수소 대기 모형 · " + " · ".join(fit)
                if self.star_velocity is not None:
                    description += " · 고유운동 및 시선속도 적용" if self.star_radial_measured[index] else " · 고유운동 적용"
                if self.star_radial_data is not None and self.star_radial_measured[index]:
                    speeds, errors, from_dr3 = self.star_radial_data
                    source = "Gaia DR3" if from_dr3[index] else "GCNS 채택값"
                    error = f" ±{errors[index]:.2f}" if np.isfinite(errors[index]) else ""
                    description += f" · 시선속도 {speeds[index]:+.2f}{error} km/s ({source})"
                if self.stellar_epoch_myr:
                    description += " · 은하 중력 모형"
                    median = float(np.linalg.norm(position))
                    low = high = median
                if np.isfinite(magnitude):
                    separation = np.linalg.norm(position - np.asarray(tuple(self.camera.position)))
                    camera_magnitude = magnitude_at_distance(magnitude, self.star_details[index, 3], separation)
                    description += f" · 관측 G {magnitude:.2f} · 카메라 기준 G {camera_magnitude:.2f}"
            elif label == "dr4":
                position = self.dr4_positions[index]
                parallax, error, magnitude = self.dr4_astrometry[index]
                median = 1000.0 / parallax
                low, high = 1000.0 / (parallax + error), 1000.0 / (parallax - error)
                name = f"Gaia DR4 {self.dr4_star_ids[index]}"
                description = (f"ESA Gaia DR4 · J2017.5 기준 위치 · 시차 {parallax:.3f} ± {error:.3f} mas"
                               f" · 관측 G {magnitude:.2f}")
                if self.dr4_velocity is not None:
                    if self.dr4_has_motion[index]:
                        description += " · 고유운동 적용"
                    radial = self.dr4_radial_velocity[index]
                    if np.isfinite(radial):
                        description += f" · 시선속도 {radial:+.2f} km/s 적용"
                if self.stellar_epoch_myr:
                    median = float(np.linalg.norm(position))
                    low = high = median
                    description += " · 은하 중력 모형"
            elif label == "hip":
                position, median, magnitude, parallax, error = self.hipparcos_entries[index]
                low = high = median
                name = f"HIP {index}"
                separation = np.linalg.norm(position - np.asarray(tuple(self.camera.position)))
                camera_magnitude = magnitude_at_distance(magnitude, median, separation)
                measured = f"{parallax:.2f} ± {error:.2f}" if np.isfinite(error) else f"{parallax:.2f}"
                description = (f"Hipparcos · 역시차 거리 추정 · 시차 {measured} mas · 관측 V {magnitude:.2f}"
                               f" · 카메라 기준 V {camera_magnitude:.2f}")
            else:
                position = self.objects[index]
                low, median, high = self.distances[index]
                kind = self.kinds[index]
                name = self.names[index]
                description = f"{KINDS[kind]} · {SOURCES[kind]}"
                if kind == PLANET_SYSTEM and name.casefold() in self.spatial.systems:
                    description += " · Enter 3D 보기"
                if self.notes[index]:
                    description += f"\n{self.notes[index]}"
                if label == "orbitless":
                    name = f"{self.orbitless_planet_name} · 모항성 {name}"
                    description += "\nNASA 확인 행성 · 모항성 위치 표시 · 3D 궤도 자료 부족"
                    separation = EXOPLANET_PROJECTED_SEPARATIONS.get(self.orbitless_planet_name)
                    if separation is not None:
                        angular, projected = separation
                        description += f"\n항성–행성 관측 각거리 {angular}″ · 하늘 평면 투영 간격 {projected} AU"
                    if self.orbitless_planet_name == "mu2 Sco b":
                        description += "\n논문 궤도 적합 · 장반경 242.4 (+114.5/−52.1) AU · 이심률 0.56 (+0.27/−0.26)"
                    elif self.orbitless_planet_name == "V2376 Ori b":
                        description += "\nVLT/MUSE 분광 관측 · 이온화 산소 [O II] 방출 구조"
                    controls += " · O NASA 관측 기록"
                    if self.orbitless_planet_name in EXOPLANET_REFERENCE_IMAGES:
                        controls += " · I 관측 사진 · F 사진 확대"
            interval = f" · 거리 범위 {low:,.2f}–{high:,.2f} pc" if np.isfinite([low, high]).all() and high > low else ""
            message = f"{name} · 태양으로부터 {median:,.2f} pc ({median * PARSEC_TO_LIGHT_YEARS:,.1f} 광년){interval}\n{description}"
            self.pick_marker.position, self.pick_marker.enabled = self.solar.world_to_ui_position(self.solar.Vec3(*position))
        if self.star_velocity is not None and not self.observing:
            controls += "\n쉼표·마침표 별 궤도 ±100만 년 · / 현재 시점"
        if self.white_dwarf_mask is not None and not self.observing:
            controls += " · J 백색왜성 후보"
        self.scale_text.enabled = not self.observing and (self.stellar_epoch_myr != 0 or not self.overview_visible())
        if getattr(self.title, "raw_text", None) != title:
            self.title.text = title
        if getattr(self.controls, "raw_text", None) != controls:
            self.controls.text = controls
        if getattr(self.details, "raw_text", None) != message:
            self.details.text = message
        if getattr(self.details_live, "raw_text", None):
            self.details_live.text = ""
        distance = self.rendered_map_pose[1] if self.rendered_map_pose else self.distance
        scale = f"카메라 거리 {distance:,.1f} pc"
        if self.stellar_epoch_myr:
            scale += f" · J2016.0 기준 {self.stellar_epoch_myr:+d}백만 년 · 시선속도 자료가 있는 별만"
        if self.white_dwarfs_only:
            scale += " · 백색왜성 후보만"
        if getattr(self.scale_text, "raw_text", None) != scale:
            self.scale_text.text = scale

    def nebula_details(self, entry):
        radec, distance = entry["radec_deg"], entry["distance_pc"]
        precision = 2 if entry["position_source"] == "NASA Hubble Skymap" else 5
        location = (f"ICRS 적경 {radec[0]:.{precision}f}° · 적위 {radec[1]:+.{precision}f}° · {entry['position_source']}"
                    if radec else "공개 좌표 없음")
        depth = "공개 거리 없음"
        if distance is not None:
            low, median, high = distance
            reference = entry.get("distance_reference_target")
            subject = f"{reference} 기준 거리" if reference else "공개 거리"
            depth = f"{subject} 약 {median * PARSEC_TO_LIGHT_YEARS:,.0f} 광년"
            if low is not None and high is not None:
                depth += f" ({low * PARSEC_TO_LIGHT_YEARS:,.0f}–{high * PARSEC_TO_LIGHT_YEARS:,.0f} 광년)"
            if source := entry.get("distance_source"):
                depth += f" · {source}"
        return f"{location} · {depth}"

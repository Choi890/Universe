"""Observed, Sun-centred sky shared by all solar-system camera modes."""

import csv
import json
import math

import numpy as np

from .galaxy import DATA_FILE, ICRS_TO_GALACTIC, NEBULA_FILE, NEBULA_NAMES_KO, nebula_render_diameter_pc
from .galaxy import (GAIA_DR4_EPOCH_JD, GAIA_DR4_FILE, dr4_star_colors, homunculus_rotation,
                     spherical_cartesian, star_points, update_star_vertices)
from .light import POINT_FRAGMENT, POINT_GEOMETRY, focal_pixels, style_light_points
from .performance import set_live_input
from .solar_data import J2000_JD
from .stellar_motion import KM_S_TO_PC_DAY, icrs_velocity
from .volumes import CAS_A_FILE, HOMUNCULUS_FILE, SN1006_FILE, GasVolume, planetary_nebula_rotation


SCIENCE_DIR = DATA_FILE.parent
SKY_UNITS_PER_PC = 8.0
AU_PER_PC = 648000.0 / math.pi
OBLIQUITY = math.radians(23.439291111)
C, S = math.cos(OBLIQUITY), math.sin(OBLIQUITY)
# The solar scene exchanges the ecliptic Y and Z axes to keep Y up.
ICRS_TO_SCENE = np.array(((1, 0, 0), (0, -S, C), (0, C, S)))
SCENE_TO_GALACTIC = ICRS_TO_GALACTIC @ ICRS_TO_SCENE.T


SKY_VERTEX = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 ray;
void main() {
    ray = p3d_Vertex.xyz;
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""

SKY_FRAGMENT = """
#version 140
uniform sampler2D skyLight;
uniform vec3 galX;
uniform vec3 galY;
uniform vec3 galZ;
in vec3 ray;
out vec4 fragColor;
void main() {
    vec3 direction = normalize(ray);
    vec3 gal = vec3(dot(galX, direction), dot(galY, direction), dot(galZ, direction));
    // NASA SVS plate carrée: origin centred, longitude increasing to the left.
    vec2 uv = vec2(.5 - atan(gal.y, gal.x) / 6.28318530718, .5 + asin(clamp(gal.z, -1.0, 1.0)) / 3.14159265359);
    fragColor = vec4(texture(skyLight, uv).rgb, 1.0);
}
"""

SKY_STAR_VERTEX = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec3 observerPc;
uniform float sceneUnitsPerPc;
uniform float strength;
uniform float minPixels;
uniform float maxPixels;
uniform vec2 lightViewport;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec2 stellarPhotometry;
out vec3 sampleColor;
out float samplePixels;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    float w = gl_Position.w;
    if (w <= 0.0 || abs(gl_Position.z) > w ||
        any(greaterThan(abs(gl_Position.xy), vec2(w) + w * maxPixels / lightViewport))) {
        samplePixels = 0.0;
        sampleColor = vec3(0.0);
        return;
    }
    float brightness = stellarPhotometry.x;
    float reference = stellarPhotometry.y;
    if (reference > 0.0) {
        vec3 starPc = sceneUnitsPerPc > 0.0 ? p3d_Vertex.xyz / sceneUnitsPerPc
                                           : normalize(p3d_Vertex.xyz) * reference;
        vec3 offset = starPc - observerPc;
        float distanceRatioSquared = max(dot(offset, offset), 1e-14) / (reference * reference);
        // Same magnitude-distance curve expressed directly in squared distance.
        brightness *= pow(distanceRatioSquared, -.425);
    }
    brightness = clamp(brightness, .003, 1.0);
    vec3 tint = p3d_Color.rgb * brightness;
    samplePixels = mix(minPixels, maxPixels, sqrt(max(tint.r, max(tint.g, tint.b))));
    sampleColor = tint * strength;
}
"""


def sky_position(ra, dec, distance):
    return (ICRS_TO_SCENE @ spherical_cartesian(ra, dec, distance)).T


def stellar_colors(magnitude, bv):
    # A display curve for measured apparent V magnitudes and B-V. Missing
    # colour measurements are shown neutrally.
    light = np.clip(sky_reference_brightness(magnitude), .003, 1.0)
    return stellar_tints(bv) * np.column_stack((light, light, light, np.ones(len(light))))


def sky_reference_brightness(magnitude):
    return .9 * np.power(10.0, -.17 * (magnitude - 1.0))


def stellar_tints(bv):
    warm = np.clip(np.nan_to_num(bv, nan=0.0) / 2, 0, 1)
    cool = np.where(np.isfinite(bv), np.clip((.34 - bv) / .8, 0, 1), 0)
    return 255 * np.column_stack((1 - .18 * cool, 1 - .21 * warm, 1 - .50 * warm, np.ones(len(bv))))


class SolarSky:
    def __init__(self, solar):
        from panda3d.core import Filename, Shader, Texture, TexturePool

        self.solar = solar
        self.root = solar.Entity(name="Observed galactic sky")
        self.objects = solar.Entity(parent=self.root)
        path = SCIENCE_DIR / "solar_sky_nasa_svs.png"
        if path.is_file():
            image = TexturePool.load_texture(Filename.from_os_specific(str(path)))
            if image:
                image.set_minfilter(Texture.FT_linear_mipmap_linear)
                image.set_wrap_u(Texture.WM_repeat)
                image.set_wrap_v(Texture.WM_clamp)
                shader = solar.Shader(name="observed_galactic_sky", language=solar.Shader.GLSL,
                                      vertex=SKY_VERTEX, fragment=SKY_FRAGMENT)
                dome = solar.Entity(parent=self.root, model="sphere", scale=32000,
                                    shader=shader, double_sided=True)
                dome.set_shader_input("skyLight", image)
                for name, axis in zip(("galX", "galY", "galZ"), SCENE_TO_GALACTIC):
                    dome.set_shader_input(name, tuple(float(value) for value in axis))
                dome.setBin("background", 0)
                dome.setDepthTest(False)
                dome.setDepthWrite(False)

        self.point_shader = Shader.make(Shader.SL_GLSL, vertex=SKY_STAR_VERTEX,
                                        fragment=POINT_FRAGMENT, geometry=POINT_GEOMETRY)
        self.objects.setShaderInput("observerPc", (0., 0., 0.))
        self.objects.setShaderInput("sceneUnitsPerPc", 0.)
        self.hipparcos_velocity = None
        self.hipparcos_elapsed_day = 0.0
        self.load_stars()
        self.dr4_velocity = None
        self.load_dr4_stars()
        self.nebulae = self.load_nebulae()
        self.nebula_positions = np.array([entry[1] for entry in self.nebulae]).reshape(-1, 3)
        self.nebula_diameters = np.array([entry[2] for entry in self.nebulae])
        self.visible_nebulae = set()
        self.sky_camera_position = None
        self.sky_viewport = None
        self.sky_observer = None
        self.nebula_view = None
        self.selected = -1

    def add_stars(self, name, ra, dec, magnitude, bv, distance, *, dynamic=False, measured_distance=None):
        depth = np.clip(distance * SKY_UNITS_PER_PC, 7, 32000)
        positions = sky_position(ra, dec, depth)
        known = (np.isfinite(distance) & (distance > 0)) if measured_distance is None else measured_distance
        photometry = np.column_stack((sky_reference_brightness(magnitude), np.where(known, distance, 0))).astype("<f4")
        stars = style_light_points(star_points(self.objects, name, positions, stellar_tints(bv), 2,
                                               dynamic=dynamic, photometry=photometry),
                                   self.point_shader, 0, .98, 1.8, 5.9)
        stars.setDepthTest(False)
        stars.setBin("background", 2)
        return stars

    def load_stars(self):
        hipparcos = SCIENCE_DIR / "hipparcos.tsv"
        if hipparcos.is_file():
            catalog = np.loadtxt(hipparcos, delimiter="\t")
            _, ra, dec, magnitude, bv, parallax = catalog[:, :6].T
            distance = np.divide(1000.0, parallax, out=np.full_like(parallax, 4000.0), where=parallax > .25)
            dynamic = catalog.shape[1] >= 9
            self.hipparcos_node = self.add_stars("ESA Hipparcos visual stars", ra, dec, magnitude, bv, distance,
                                                 dynamic=dynamic, measured_distance=parallax > .25)
            if dynamic:
                pm_ra, pm_dec = catalog[:, 7:9].T
                measured = np.isfinite(pm_ra) & np.isfinite(pm_dec)
                depth = np.clip(distance * SKY_UNITS_PER_PC, 7, 32000)
                self.hipparcos_reference = sky_position(ra, dec, depth)
                velocity = icrs_velocity(depth, ra, dec, np.where(measured, pm_ra, 0),
                                         np.where(measured, pm_dec, 0), np.zeros_like(depth))
                self.hipparcos_velocity = velocity @ ICRS_TO_SCENE.T

        archive = SCIENCE_DIR / "solar_hosts.csv"
        if archive.is_file():
            with archive.open(encoding="utf-8", newline="") as source:
                entries = [row for row in csv.DictReader(source) if float(row["sy_vmag"]) > 7.5]
            if entries:
                ra, dec, distance, magnitude, blue = np.array([
                    (float(e["ra"]), float(e["dec"]), float(e["sy_dist"]),
                     float(e["sy_vmag"]), float(e["sy_bmag"] or "nan")) for e in entries
                ]).T
                # The bright hosts are already represented in the Hipparcos sky.
                self.add_stars("NASA Archive host stars", ra, dec, magnitude, blue - magnitude, distance)

    def load_dr4_stars(self):
        if not GAIA_DR4_FILE.is_file():
            return
        with np.load(GAIA_DR4_FILE, allow_pickle=False) as data:
            ra, dec = data["ra"], data["dec"]
            distance = 1000.0 / data["parallax"]
            photometry = np.column_stack((sky_reference_brightness(data["phot_g_mean_mag"]), distance)).astype("<f4")
            colors = dr4_star_colors(data["bp_rp"])
            self.dr4_reference = sky_position(ra, dec, distance * SKY_UNITS_PER_PC)
            if {"pmra", "pmdec", "radial_velocity"} <= set(data.files):
                pmra, pmdec = data["pmra"], data["pmdec"]
                measured = np.isfinite(pmra) & np.isfinite(pmdec)
                velocity = icrs_velocity(distance, ra, dec, np.where(measured, pmra, 0.),
                                         np.where(measured, pmdec, 0.), data["radial_velocity"])
                self.dr4_velocity = (velocity @ ICRS_TO_SCENE.T) * SKY_UNITS_PER_PC
        self.dr4_elapsed_days = 0.
        node = star_points(self.objects, "ESA Gaia DR4", self.dr4_reference, colors, 1.0,
                           dynamic=self.dr4_velocity is not None, photometry=photometry)
        self.dr4_node = style_light_points(node, self.point_shader, 0, .98, 1.8, 5.9)
        self.dr4_node.setShaderInput("sceneUnitsPerPc", SKY_UNITS_PER_PC)
        self.dr4_node.setDepthTest(False)
        self.dr4_node.setBin("background", 2)

    def load_nebulae(self):
        result = []
        if not NEBULA_FILE.is_file():
            return result
        entries = {entry["id"]: entry for entry in json.loads(NEBULA_FILE.read_text(encoding="utf-8"))["objects"]}
        identifiers = ["M042", "NGC-2237", "M001", "M057", "M027", "C063", "C006"]
        identifiers.extend(identifier for identifier, asset in (
            ("CAS-A", CAS_A_FILE), ("SN-1006", SN1006_FILE), ("ETA-CAR", HOMUNCULUS_FILE),
        ) if asset.is_file())
        for identifier in identifiers:
            entry = entries.get(identifier)
            if not entry or not entry["radec_deg"] or not entry["distance_pc"]:
                continue
            position = sky_position(*entry["radec_deg"], entry["distance_pc"][1])
            diameter = nebula_render_diameter_pc(identifier, entry["distance_pc"][1])
            volume = GasVolume(self.solar, self.objects, shared=result[0][3] if result else None)
            volume.configure(identifier)
            volume.sky_orientation = (planetary_nebula_rotation(identifier, *entry["radec_deg"], ICRS_TO_SCENE)
                                      if identifier in {"M057", "M027", "C063", "C006"} else None)
            if identifier == "ETA-CAR":
                with np.load(HOMUNCULUS_FILE, allow_pickle=False) as grid:
                    if "model_axis" in grid.files:
                        volume.sky_orientation = homunculus_rotation(
                            *entry["radec_deg"], grid["model_axis"], ICRS_TO_SCENE,
                        )
            volume.entity.setDepthTest(False)
            volume.entity.setBin("background", 1)
            volume.entity.enabled = False
            result.append((NEBULA_NAMES_KO.get(identifier, entry["name"]), position, diameter, volume))
        return result

    def point_to_next_nebula(self):
        if not self.nebulae:
            return
        self.selected = (self.selected + 1) % len(self.nebulae)
        _, position, _, _ = self.nebulae[self.selected]
        offset = -position / np.linalg.norm(position)
        self.solar.begin_camera_flight()
        self.solar.view_yaw = math.degrees(math.atan2(offset[0], -offset[2]))
        self.solar.view_pitch = math.degrees(math.asin(offset[1]))
        self.solar.map_drag.reset()
        self.solar.update_camera(force=True)

    def update(self, observer_pc):
        if self.dr4_velocity is not None:
            day = self.solar.start_jd + self.solar.sim_days
            elapsed = float(np.clip(day - GAIA_DR4_EPOCH_JD, -365250., 365250.))
            if abs(elapsed - self.dr4_elapsed_days) >= 1.0:
                positions = self.dr4_reference + self.dr4_velocity * (elapsed * KM_S_TO_PC_DAY)
                update_star_vertices(self.dr4_node, positions)
                self.dr4_elapsed_days = elapsed
        if self.hipparcos_velocity is not None:
            elapsed = float(np.clip(self.solar.start_jd + self.solar.sim_days - J2000_JD, -365250., 365250.))
            if abs(elapsed - self.hipparcos_elapsed_day) >= 1.0:
                positions = self.hipparcos_reference + self.hipparcos_velocity * (elapsed * KM_S_TO_PC_DAY)
                update_star_vertices(self.hipparcos_node, positions)
                self.hipparcos_elapsed_day = elapsed
        camera = self.solar.camera
        camera_position = camera.position
        if camera_position != self.sky_camera_position:
            self.root.position = camera_position
            self.sky_camera_position = camera_position
        viewport = tuple(float(value) for value in self.solar.window.size)
        if viewport != self.sky_viewport:
            self.root.setShaderInput("lightViewport", viewport)
            self.sky_viewport = viewport
        observer_position = tuple(float(value) for value in observer_pc)
        if observer_position != self.sky_observer:
            self.objects.position = tuple(-value * SKY_UNITS_PER_PC for value in observer_position)
            set_live_input(self.objects, "observerPc", observer_position)
            self.sky_observer = observer_position
        if not self.nebulae:
            return
        forward = tuple(camera.forward)
        focal = focal_pixels(camera, self.solar.window)
        view = observer_position, forward, focal
        if view == self.nebula_view:
            return
        self.nebula_view = view
        relative = self.nebula_positions - observer_pc
        distances = np.linalg.norm(relative, axis=1)
        apparent = focal * self.nebula_diameters
        apparent /= np.maximum(distances, self.nebula_diameters)
        visible = set(np.flatnonzero((relative @ forward > distances * .43) & (apparent >= .65)))
        observer = observer_pc * SKY_UNITS_PER_PC
        for index in self.visible_nebulae - visible:
            self.nebulae[index][3].show(observer, False)
        for index in sorted(visible):
            _, position, diameter, volume = self.nebulae[index]
            volume.show(observer, True, position * SKY_UNITS_PER_PC, diameter * SKY_UNITS_PER_PC,
                        opacity=min(1, apparent[index] / 2), orientation=volume.sky_orientation)
        self.visible_nebulae = visible

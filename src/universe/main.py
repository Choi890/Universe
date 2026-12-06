from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
import json
import math
from pathlib import Path
import random
from typing import Any

import numpy as np

from .atmospheres import (
    CIRCULATIONS, CLOUD_ADVECTION_GLSL, angular_wind_profile,
    atmosphere_patterns, mars_season_longitude,
)
from .camera_motion import (
    DRAG_THRESHOLD, ORBIT_HINT, PAN_HINT, ease_zoom, map_pan,
    ScreenOrbit, approach_offset, blend_orientation, flight_progress, keyboard_turn, level_orientation,
    screen_delta, screen_mouse_motion, scaled_flight_duration, track_arrival_target, wheel_zoom_multiplier,
)
from .ephemeris import (
    COMET_FLYBY_DIRECTIONS, COMET_FLYBY_TIMES, DART_BINARY_IDS, Ephemeris,
    SOLAR_FLUX_AT_1_AU, solar_flux, ecliptic_spin_orientation,
)
from .flight import propagate_probe
from .galaxy import DATA_FILE as GALAXY_DATA_FILE, GalaxyView, NEBULA_FILE, NEBULA_NAMES_KO
from .orbits import (
    conic_orbit_au,
    heliocentric_position_au,
    julian_day,
    moon_position_km,
    orbital_path_au,
    simple_orbit_path_au,
    simple_orbit_position_au,
)
from .solar_data import AU_KM, EARTH_RADIUS_KM, J2000_JD, MOONS, SOLAR_BODIES, BodySpec, MoonSpec
from .light import focal_pixels
from .lines import set_line_viewport, smooth_line
from .performance import HORIZON_CULLER, ScenePipeline, install_frame_optimizations, set_live_input
from .solar_sky import AU_PER_PC, SCENE_TO_GALACTIC, SolarSky
from .surfaces import (KERBEROS_LOBE_AXES, KERBEROS_LOBE_CENTERS, MOON_MODEL_DIR, PLUTO_MOON_RADII, TERRAIN_DSKS,
                       dsk_surface_contact, earth_geodetic_latitude, globe_geometry, load_radial_grid, load_reference_radii,
                       body_fixed_plate_bound, moon_plate_contact, read_body_fixed_plates, rosetta_direct_sunlight,
                       open_surface_dsk, radial_collision_grid, radial_grid_contact)


SECONDS_PER_DAY = 86_400.0
REALTIME_DAYS_PER_SECOND = 1.0 / SECONDS_PER_DAY
WEATHER_PREVIEW_MULTIPLIER = 1024.0
MIN_TIME_MULTIPLIER = 1.0 / 1024.0
MAX_TIME_MULTIPLIER = 4096.0
DISTANCE_UNITS_PER_AU = 95.0
GALAXY_HANDOFF_AU = 300.0
SOLAR_TO_GALAXY_AXES = SCENE_TO_GALACTIC[[0, 2, 1]]
MOON_DISTANCE_BOOST = 95.0
MINOR_ORBIT_COUNT = 92
PICK_MIN_SCREEN_RADIUS = 0.045
PICK_MAX_SCREEN_RADIUS = 0.18
MIN_DISPLAY_SOLAR_IRRADIANCE = 0.00085
MAX_DISPLAY_SOLAR_IRRADIANCE = 7.0
TERRAIN_SHADOW_GLSL = """
uniform int terrain_shadow_enabled;
uniform float terrain_shadow_min_bias;
uniform mat4 terrain_shadow_projection;
uniform sampler2D terrain_shadow_depth;

float terrain_sun_visibility(vec3 local_position, float lambert) {
    if (terrain_shadow_enabled == 0) {
        return 1.0;
    }
    vec4 clip = terrain_shadow_projection * vec4(local_position, 1.0);
    vec3 projected = clip.xyz / clip.w * 0.5 + 0.5;
    // Convert screen derivatives to the receiver's depth slope in shadow UV.
    vec3 dx = dFdx(projected);
    vec3 dy = dFdy(projected);
    // Derivatives need the full fragment quad, but night-side pixels
    // cannot receive direct sunlight and need no depth comparison.
    if (lambert <= 0.0) {
        return 1.0;
    }
    float determinant = dx.x * dy.y - dx.y * dy.x;
    vec2 gradient = vec2(0.0);
    float bias = mix(0.0025, 0.0009, lambert);
    if (abs(determinant) > 1e-12) {
        gradient = vec2(dx.z * dy.y - dx.y * dy.z, dx.x * dy.z - dx.z * dy.x) / determinant;
        if (max(abs(gradient.x), abs(gradient.y)) < 8.0) {
            bias = terrain_shadow_min_bias;
        } else {
            gradient = vec2(0.0);
        }
    }
    ivec2 size = textureSize(terrain_shadow_depth, 0);
    vec2 size_uv = vec2(size);
    vec2 shadow_pixel = projected.xy * size_uv;
    ivec2 center = ivec2(floor(shadow_pixel));
    ivec3 offsets = ivec3(-1, 0, 1);
    ivec3 columns = center.x + offsets;
    ivec3 rows = center.y + offsets;
    vec3 weight_x = max(vec3(0.0), 1.5 - abs(vec3(columns) + 0.5 - shadow_pixel.x));
    vec3 weight_y = max(vec3(0.0), 1.5 - abs(vec3(rows) + 0.5 - shadow_pixel.y));
    columns = clamp(columns, ivec3(0), ivec3(size.x - 1));
    rows = clamp(rows, ivec3(0), ivec3(size.y - 1));
    vec3 delta_x = (vec3(columns) + 0.5) / size_uv.x - projected.x;
    vec3 delta_y = (vec3(rows) + 0.5) / size_uv.y - projected.y;
    float terrain_light = 0.0;
    float weight_sum = 0.0;
    for (int y = 0; y < 3; ++y) {
        for (int x = 0; x < 3; ++x) {
            float weight = weight_x[x] * weight_y[y];
            ivec2 tap = ivec2(columns[x], rows[y]);
            vec2 delta_uv = vec2(delta_x[x], delta_y[y]);
            float receiver_depth = projected.z + dot(gradient, delta_uv);
            float depth = texelFetch(terrain_shadow_depth, tap, 0).r;
            terrain_light += step(receiver_depth - bias, depth) * weight;
            weight_sum += weight;
        }
    }
    terrain_light /= weight_sum;
    return terrain_light;
}
"""

SOLAR_OCCLUSION_GLSL = """
uniform int photometric_scale;
uniform float observation_exposure;
uniform float sun_radius;
uniform vec4 eclipsing_body;

// Fraction of a uniformly luminous solar disc visible from this surface point.
float solar_visibility(vec3 point, vec3 to_sun) {
    if (eclipsing_body.w <= 0.0) {
        return 1.0;
    }
    vec3 to_occulter = eclipsing_body.xyz - point;
    float solar_angle = asin(clamp(sun_radius / length(to_sun), 0.0, 1.0));
    float ratio = asin(clamp(eclipsing_body.w / length(to_occulter), 0.0, 1.0)) / solar_angle;
    vec3 sun_direction = normalize(to_sun);
    vec3 body_direction = normalize(to_occulter);
    float separation = atan(length(cross(sun_direction, body_direction)),
                            dot(sun_direction, body_direction)) / solar_angle;
    if (separation >= 1.0 + ratio) {
        return 1.0;
    }
    if (separation <= abs(1.0 - ratio)) {
        return max(0.0, 1.0 - ratio * ratio);
    }
    float a = (separation * separation + 1.0 - ratio * ratio) / (2.0 * separation);
    float b = (separation - a) / ratio;
    float overlap = acos(clamp(a, -1.0, 1.0)) + ratio * ratio * acos(clamp(b, -1.0, 1.0))
                    - separation * sqrt(max(0.0, 1.0 - a * a));
    return clamp(1.0 - overlap / 3.14159265, 0.0, 1.0);
}
"""
# Leave scheduling headroom above the 120 FPS playback target.
TARGET_FPS = 144
# Longest ET span a time-warped display position is extrapolated before an exact SPICE refresh.
WARP_DISPLAY_SAMPLE_SECONDS = 120.0
SPHERE_PATCH_QUADS = 128
# Dynamic resolution keeps frames at or above this rate.
TARGET_FPS_FLOOR = 120.0
TARGET_ROWS = 9
TARGET_ROW_HEIGHT = 0.047
PLANET_SHORTCUTS = dict(zip("23456789", ("mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune")))
SYSTEM_VIEW_DISTANCE = 4700.0
MAX_VIEW_DISTANCE = 9200.0
TEXTURE_DIR = Path(__file__).resolve().parents[2] / "assets" / "textures"
MODEL_DIR = Path(__file__).resolve().parents[2] / "assets" / "models"
EYES_ASTEROID_MODEL_FILE = MODEL_DIR / "asteroids" / "eyes_asteroid_models.json"
CERES_MODEL_FILE = MODEL_DIR / "ceres" / "Ceres_1_1000.glb"
BODY_FIXED_ASTEROID_SOURCES = {
    "itokawa": "NASA PDS", "lutetia": "NASA PDS", "ryugu": "JAXA Hayabusa2",
    "steins": "NASA PDS",
    "kleopatra": "NASA JPL · Shepard 2018", "toutatis": "NASA PDS radar",
    "psyche": "NASA JPL radar",
    "betulia": "NASA JPL radar", "hw1": "NASA JPL radar",
    "da1950": "NASA PDS radar",
    "geographos": "NASA PDS radar", "bacchus": "NASA PDS radar",
    "castalia": "NASA PDS radar", "golevka": "NASA PDS radar",
    "ky26": "NASA PDS radar", "ml14": "NASA PDS radar",
    "rashalom": "NASA PDS radar",
    "mithra": "NASA PDS radar",
    "nereus": "NASA PDS radar",
    "sk92": "NASA PDS radar",
    "wt24": "NASA PDS radar",
    "yorp": "NASA PDS radar",
    "ev5": "NASA PDS radar",
}
OBSERVED_ASTEROID_SPIN_POLES = {
    "ky26": (36.0, -44.0),  # Santana-Ros et al. 2025, SAGE #1
    "kleopatra": (74.0, 20.0),  # Shepard et al. 2018
    "psyche": (36.0, -8.0),  # Shepard et al. 2021
    "da1950": (187.4, -89.5),  # Busch et al. 2007, retrograde solution
}
BODY_FIXED_COMET_SOURCES = {
    "wild2": "NASA PDS Stardust",
    "hartley2": "NASA PDS EPOXI",
    "tempel1": "NASA PDS Deep Impact / Stardust-NExT",
}
# Geometric albedo, phase slopes (mag/degree), and slope break (degrees).
COMET_PHOTOMETRY = {
    "67p": (.062, .077, .041, 15.),  # Ciarniello et al., Rosetta VIRTIS-M
    "wild2": (.059, .0513, .0513, 0.),  # Li et al., 10.1016/j.icarus.2009.06.002
    "hartley2": (.045, .046, .046, 0.),  # Li et al., Icarus 222 (2013), Hartley 2
    "tempel1": (.059, .046, .046, 0.),  # Li et al., 10.1016/j.icarus.2012.02.011
}
PDS_ASTEROID_MODELS = {
    key: MODEL_DIR / "asteroids" / key / f"{key}_shape_{resolution}.glb"
    for key, resolution in (("ida", "2k"), ("mathilde", "2k"), ("bennu", "4k"))
}
ARROKOTH_MODEL = MODEL_DIR / "asteroids" / "arrokoth" / "arrokoth.glb"
ARROKOTH_MVIC_EPOCH = datetime(2019, 1, 1, 5, 26, tzinfo=timezone.utc)
# Cassini Final Mission Report, INMS table 3-2-7. JPL Horizons geometric
# Cassini (-82) relative to Rhea (605), ECLIPJ2000, at the R4 encounter.
RHEA_R4_EPOCH = datetime(2013, 3, 9, 18, 17, 26, tzinfo=timezone.utc)
RHEA_R4_OBSERVER_KM = (-842.1030369275832, -971.0905787214514, 1206.991929064865)
# Cassini Final Mission Report RSS encounter epoch and Horizons geometric
# spacecraft vector relative to Hyperion (607) in ECLIPJ2000.
HYPERION_H1_EPOCH = datetime(2005, 9, 26, 2, 24, 47, tzinfo=timezone.utc)
HYPERION_H1_OBSERVER_KM = (-81.09505506814457, -514.3910222724365, -307.1985142202836)
DART_OBSERVATION_EPOCH = datetime(2022, 9, 26, 23, 0, tzinfo=timezone.utc)
DART_IMPACT_EPOCH = datetime(2022, 9, 26, 23, 14, 24, tzinfo=timezone.utc)
DART_POSITION_UNAVAILABLE = "DART 관측 모델 범위 밖"
DART_DETAIL_KERNELS = {
    "didymos": "didymos_g_02329mm_spc_0000n00000_v003.bds",
    "dimorphos": "dimorphos_g_00487mm_spc_0000n00000_v004.bds",
}
# Comet-style geometric observer direction in ECLIPJ2000, from the New
# Horizons OD147 reconstructed spacecraft and target SPKs at the published minute.
ARROKOTH_MVIC_DIRECTION = (-0.11470458, 0.88884564, 0.44361727)
# Its longest bounding-box axis is shorter than the end-to-end vertex span.
ARROKOTH_BOUNDS_RATIO = 2974.9746 / 3142.2498
PDS_ASTEROID_MAPS = {"ida": "ida_galileo", "bennu": "bennu_ocams"}
ASTEROID_MODEL_DIAMETER_KM = {
    "vesta": 572.6, "ida": 58.8, "mathilde": 66.0, "eros": 33.0,
    "gaspra": 18.2, "bennu": 0.56473,
}
# Annulus center and width in km, followed by normal optical depth.
MEASURED_RING_BANDS = {
    "jupiter": (
        (106200, 33600, 3e-6), (125970, 5940, 5e-6),
        (155145, 52410, 1e-7), (201625, 40550, 1e-7), (250950, 58100, 1e-7),
    ),
    "uranus": (
        (39600, 3500, .0045), (41838, 1.53, .3), (42234, 2.28, .5), (42571, 2.33, .3),
        (44718, 8.46, .4), (45661, 9.49, .3), (47176, 1.6, .4), (47627, 2.15, .3),
        (48300, 4.6, .5), (50024, 2.3, .1), (51149, 58.1, 1.4),
        (67300, 3800, 5.6e-6), (97700, 17000, 8.5e-6),
    ),
    "neptune": (
        (41900, 2000, .0001), (53200, 100, .01), (55200, 4000, .0001), (62933, 15, .02),
    ),
}
KST = timezone(timedelta(hours=9), "KST")
KOREAN_FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/malgun.ttf"),
    Path("C:/Windows/Fonts/malgunbd.ttf"),
    Path("C:/Windows/Fonts/NotoSansKR-VF.ttf"),
)

NASA_REFERENCE_TEXTURES = {
    "itokawa": "itokawa_hayabusa",
    "ryugu": "ryugu_hayabusa2",
    "67p": "rosetta_pia18419",
    "wild2": "comet_pia05578",
    "hartley2": "comet_pia13624",
    "tempel1": "comet_pia13860",
    "arrokoth": "arrokoth_mvic",
    "didymos": "didymos_draco",
    "dimorphos": "dimorphos_draco",
    "phoebe": "cassini_pia18411",
    "pan": "cassini_pia21436",
    "daphnis": "cassini_pia21056",
    "atlas": "cassini_pia21449",
    "prometheus": "cassini_pia17207",
    "pandora": "cassini_pia21055",
    "helene": "cassini_pia09015",
    "telesto": "cassini_pia07702",
    "calypso": "cassini_pia12598",
    "janus": "cassini_pia12714",
    "epimetheus": "cassini_pia21335",
    "mimas": "mimas_cassini_voyager",
    "tethys": "tethys_cassini",
    "dione": "dione_cassini_voyager",
    "europa": "europa_galileo_voyager",
    "callisto": "callisto_galileo_voyager",
    "rhea": "cassini_pia14660",
    "hyperion": "cassini_pia07740",
    "iapetus": "iapetus_cassini_voyager",
    "titan": "titan_cassini_visible",
    "phobos": "phobos_hirise",
    "deimos": "deimos_hirise",
    "sun": "sun_hmi_source",
    "mercury": "mercury_mdis",
    "venus": "venus_source",
    "mars": "mars",
    "jupiter": "jupiter_source",
    "saturn": "saturn_source",
    "uranus": "uranus_true_color",
    "neptune": "neptune_voyager",
    "ceres": "ceres_nasa",
    "pluto": "pluto_new_horizons",
    "enceladus": "enceladus_cassini",
    "triton": "triton_voyager2",
    "proteus": "proteus_voyager",
    "bennu": "bennu_ocams",
}
NASA_MOON_MODEL_ALBEDO = {"mimas": "Mimas_diff.jpg", "hyperion": "Hyperion.jpg"}
REGISTERED_MOON_MAPS = {
    "phoebe": "phoebe_cassini",
    "ariel": "ariel_voyager",
    "umbriel": "umbriel_voyager",
    "titania": "titania_voyager",
    "oberon": "oberon_voyager",
    "miranda": "miranda_voyager",
    "mimas": "mimas_cassini_voyager",
    "tethys": "tethys_cassini",
    "dione": "dione_cassini_voyager",
    "europa": "europa_galileo_voyager",
    "callisto": "callisto_galileo_voyager",
    "rhea": "rhea_cassini_voyager",
    "iapetus": "iapetus_cassini_voyager",
}

PLANET_MATERIALS = {
    "mercury": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.012, "terminator": 0.045, "saturation": 1.0},
    "venus": {"atmosphere": (244, 233, 209), "atmosphere_strength": 0.33, "ambient": 0.045, "terminator": 0.100, "saturation": 0.90},
    "mars": {"atmosphere": (224, 118, 82), "atmosphere_strength": 0.16, "ambient": 0.035, "terminator": 0.060, "saturation": 1.08},
    "jupiter": {"atmosphere": (240, 211, 176), "atmosphere_strength": 0.25, "ambient": 0.040, "terminator": 0.090, "saturation": 1.06},
    "saturn": {"atmosphere": (232, 213, 177), "atmosphere_strength": 0.10, "ambient": 0.035, "terminator": 0.070, "saturation": 1.04},
    "67p": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.0, "terminator": 0.05, "saturation": 1.0},
    "uranus": {"atmosphere": (168, 232, 228), "atmosphere_strength": 0.26, "ambient": 0.042, "terminator": 0.110, "saturation": 0.90},
    "neptune": {"atmosphere": (128, 173, 211), "atmosphere_strength": 0.13, "ambient": 0.045, "terminator": 0.105, "saturation": 1.0},
    "pluto": {"atmosphere": (190, 210, 255), "atmosphere_strength": 0.08, "ambient": 0.025, "terminator": 0.050, "saturation": 0.95},
    "ceres": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.025, "terminator": 0.045, "saturation": 0.90},
    "enceladus": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.025, "terminator": 0.045, "saturation": 1.0},
    "titan": {"atmosphere": (133, 167, 210), "atmosphere_strength": 0.16, "ambient": 0.022, "terminator": 0.12, "saturation": 1.0},
    "vesta": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.025, "terminator": 0.045, "saturation": 1.0},
    "asteroid": {"atmosphere": (0, 0, 0), "atmosphere_strength": 0.0, "ambient": 0.070, "terminator": 0.095, "saturation": 0.92},
}

DISPLAY_NAMES_KO = {
    "sun": "태양",
    "mercury": "수성",
    "venus": "금성",
    "earth": "지구",
    "mars": "화성",
    "jupiter": "목성",
    "saturn": "토성",
    "uranus": "천왕성",
    "neptune": "해왕성",
    "ceres": "세레스",
    "pluto": "명왕성",
    "moon": "달",
    "phobos": "포보스",
    "deimos": "데이모스",
    "io": "이오",
    "europa": "유로파",
    "ganymede": "가니메데",
    "callisto": "칼리스토",
    "enceladus": "엔셀라두스",
    "pan": "판",
    "daphnis": "다프니스",
    "atlas": "아틀라스",
    "prometheus": "프로메테우스",
    "pandora": "판도라",
    "helene": "헬레네",
    "telesto": "텔레스토",
    "calypso": "칼립소",
    "janus": "야누스",
    "epimetheus": "에피메테우스",
    "mimas": "미마스",
    "dione": "디오네",
    "tethys": "테티스",
    "rhea": "레아",
    "titan": "타이탄",
    "hyperion": "히페리온",
    "iapetus": "이아페투스",
    "phoebe": "포이베",
    "miranda": "미란다",
    "ariel": "아리엘",
    "umbriel": "움브리엘",
    "titania": "티타니아",
    "oberon": "오베론",
    "triton": "트리톤",
    "larissa": "라리사",
    "proteus": "프로테우스",
    "charon": "카론",
    "styx": "스틱스",
    "nix": "닉스",
    "kerberos": "케르베로스",
    "hydra": "히드라",
}

ORBIT_LINE_COLORS = {
    "mercury": (178, 181, 186, 188),
    "venus": (228, 201, 132, 190),
    "earth": (122, 176, 238, 200),
    "mars": (224, 129, 88, 188),
    "jupiter": (225, 198, 142, 196),
    "saturn": (230, 212, 153, 198),
    "uranus": (142, 220, 225, 188),
    "neptune": (118, 154, 230, 190),
    "ceres": (166, 160, 150, 132),
    "pluto": (154, 165, 188, 128),
}

MINOR_ORBIT_LABELS = (
    "2018 VG18",
    "2014 NW65",
    "1995 SN55",
    "1P/Halley",
    "2P/Encke",
    "2060 Chiron",
)

MINOR_ORBIT_PRESETS = {
    "2018 VG18": (78.0, 0.71, 24.0, 18.0, 284.0),
    "2014 NW65": (36.0, 0.46, 18.5, 116.0, 42.0),
    "1995 SN55": (24.0, 0.48, 5.0, 205.0, 118.0),
    "1P/Halley": (17.8, 0.967, 162.3, 58.4, 111.3),
    "2P/Encke": (2.22, 0.85, 11.8, 334.6, 186.5),
    "2060 Chiron": (13.7, 0.38, 6.9, 209.3, 339.0),
}

ASTEROID_SHAPE_PROFILES = {
    "vesta": {"axes": (1.04, 0.86, 0.92), "roughness": 0.055, "ridge": 0.02, "seed": 4.1},
    "ida": {"axes": (1.58, 0.48, 0.42), "roughness": 0.105, "ridge": 0.00, "seed": 8.7},
    "mathilde": {"axes": (1.12, 0.78, 0.64), "roughness": 0.125, "ridge": 0.00, "seed": 12.4},
    "eros": {"axes": (1.52, 0.54, 0.46), "roughness": 0.115, "ridge": 0.00, "seed": 18.2},
    "gaspra": {"axes": (1.28, 0.64, 0.54), "roughness": 0.110, "ridge": 0.00, "seed": 23.6},
    "bennu": {"axes": (0.92, 0.78, 0.90), "roughness": 0.065, "ridge": 0.18, "seed": 31.3},
}

EYES_ASTEROID_ALBEDO_TEXTURES = {
    "bennu": "bennu_whole.jpg",
    "vesta": "vesta_04.png",
    "eros": "eros_diff.jpg",
    "gaspra": "gaspra_albedo.jpg",
    "ida": "asteroid_02_diff.jpg",
    "mathilde": "asteroid_03_diff.jpg",
}


@dataclass
class BodyRuntime:
    spec: BodySpec
    entity: Any
    label: Any
    visual_radius: float
    position_au: np.ndarray
    ring_entities: list[Any] | None = None
    glow_entity: Any | None = None
    position_source: str = ""
    map_radius: float = 0.0
    map_scale: Any = None


@dataclass
class MoonRuntime:
    spec: MoonSpec
    entity: Any
    visual_radius: float
    position_au: np.ndarray | None = None
    plate_path: Path | None = None


# Best observed map first; body_texture falls back to the plain body key.
BODY_TEXTURE_PREFERENCES = {
    "sun": ("sun_hmi",), "mercury": ("mercury_mdis",), "pluto": ("pluto_new_horizons",), "mars": ("mars_viking",),
    "moon": ("moon_lroc_8k", "moon_lroc"), "enceladus": ("enceladus_cassini",), "titan": ("titan_visible_haze",),
    "triton": ("triton_voyager2",), "venus": ("venus_uvi",), "saturn": ("saturn_cassini", "saturn_opal"),
    "earth": ("earth_blue_marble",), "io": ("io_usgs",), "ganymede": ("ganymede_usgs",),
}


@dataclass
class MinorOrbitLabel:
    entity: Any
    base_scale: float
    world_position: Any


def _load_ursina() -> dict[str, Any]:
    # Ursina와 Panda3D는 그래픽 런타임이 필요하므로 앱 실행 시점에만 import한다.
    # 이렇게 하면 테스트 코드가 궤도 계산 함수만 import할 때 3D 엔진 의존성 때문에 실패하지 않는다.
    try:
        import ursina
        from ursina.shaders import unlit_shader
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "Ursina is not installed. Run: python -m pip install -r requirements.txt"
        ) from exc

    names = ("AmbientLight Entity Mesh PointLight Shader Text Ursina Vec3 camera color held_keys load_model "
             "load_texture mouse scene time window").split()
    return {name: getattr(ursina, name) for name in names} | {"unlit_shader": unlit_shader}


def visual_radius_for_body(body: BodySpec) -> float:
    if body.kind == "star":
        return 3.35
    if body.kind in {"asteroid", "comet"}:
        return max(0.075, min(0.20, (body.radius_km / EARTH_RADIUS_KM) ** 0.35 * 0.46))
    if body.kind == "dwarf":
        return max(0.13, (body.radius_km / EARTH_RADIUS_KM) ** 0.50 * 0.36)
    return max(0.34, (body.radius_km / EARTH_RADIUS_KM) ** 0.55 * 0.72)


def visual_radius_for_moon(moon: MoonSpec) -> float:
    return max(0.045, (moon.radius_km / EARTH_RADIUS_KM) ** 0.52 * 0.20)


def key_value(held_keys: Any, key: str) -> float:
    try:
        return float(held_keys[key])
    except Exception:
        return 0.0


def vec_length(vec: Any) -> float:
    return math.sqrt(vec.x * vec.x + vec.y * vec.y + vec.z * vec.z)


def vec_normalized(vec: Any, vec3_factory: Any) -> Any:
    length = vec_length(vec)
    if length <= 1e-8:
        return vec3_factory(0, 0, 0)
    return vec / length


def normalize_degrees(value: float) -> float:
    return value % 360.0


def signed_degrees(value: float) -> float:
    return (value + 180.0) % 360.0 - 180.0


def greenwich_mean_sidereal_time_degrees(jd: float) -> float:
    centuries = (jd - J2000_JD) / 36_525.0
    return normalize_degrees(
        280.46061837
        + 360.98564736629 * (jd - J2000_JD)
        + 0.000387933 * centuries * centuries
        - centuries * centuries * centuries / 38_710_000.0
    )


def subsolar_point_degrees(jd: float) -> tuple[float, float]:
    days = jd - J2000_JD
    mean_longitude = normalize_degrees(280.460 + 0.9856474 * days)
    mean_anomaly = math.radians(normalize_degrees(357.528 + 0.9856003 * days))
    ecliptic_longitude = math.radians(
        normalize_degrees(
            mean_longitude
            + 1.915 * math.sin(mean_anomaly)
            + 0.020 * math.sin(2.0 * mean_anomaly)
        )
    )
    obliquity = math.radians(23.439 - 0.0000004 * days)

    right_ascension = normalize_degrees(
        math.degrees(math.atan2(math.cos(obliquity) * math.sin(ecliptic_longitude), math.cos(ecliptic_longitude)))
    )
    declination = math.degrees(math.asin(math.sin(obliquity) * math.sin(ecliptic_longitude)))
    longitude = signed_degrees(right_ascension - greenwich_mean_sidereal_time_degrees(jd))
    return longitude, declination


def geographic_light_dot(
    latitude_degrees: float,
    longitude_degrees: float,
    subsolar_latitude_degrees: float,
    subsolar_longitude_degrees: float,
) -> float:
    latitude = math.radians(latitude_degrees)
    longitude = math.radians(longitude_degrees)
    subsolar_latitude = math.radians(subsolar_latitude_degrees)
    subsolar_longitude = math.radians(subsolar_longitude_degrees)
    return (
        math.sin(latitude) * math.sin(subsolar_latitude)
        + math.cos(latitude)
        * math.cos(subsolar_latitude)
        * math.cos(longitude - subsolar_longitude)
    )


def geographic_surface_vector(latitude_degrees: float, longitude_degrees: float) -> tuple[float, float, float]:
    latitude = math.radians(latitude_degrees)
    longitude = math.radians(longitude_degrees)
    cos_latitude = math.cos(latitude)
    return (
        -cos_latitude * math.cos(longitude),
        math.sin(latitude),
        -cos_latitude * math.sin(longitude),
    )


def rotation_y_for_solar_alignment(
    surface_vector: tuple[float, float, float],
    target_light_vector: tuple[float, float, float],
    axis_tilt_degrees: float,
) -> float:
    tilt = math.radians(axis_tilt_degrees)
    local_x, local_y, local_z = surface_vector
    tilted_x = local_x
    tilted_z = local_y * math.sin(tilt) + local_z * math.cos(tilt)
    target_x, _, target_z = target_light_vector
    return normalize_degrees(
        math.degrees(math.atan2(target_x, target_z) - math.atan2(tilted_x, tilted_z))
    )


def configure_panda_runtime_options() -> None:
    try:
        from panda3d.core import ConfigVariableBool, loadPrcFileData

        loadPrcFileData(
            "",
            # The scene is anti-aliased with FXAA in ScenePipeline: at 4K, 4x MSAA
            # multiplied the cost of every full-screen shader (sky, gas, planets).
            "sync-video false\nframebuffer-multisample false\nmultisamples 0\n"
            "textures-power-2 none\n"
            # Cull and draw run on their own threads, overlapping the next
            # frame's Python update (one frame of pipeline latency).
            "threading-model Cull/Draw",
        )
        # Ursina enables automatic resizing in its window PRC file.
        ConfigVariableBool("textures-auto-power-2").setValue(False)
        loadPrcFileData("", f"clock-mode limited\nclock-frame-rate {TARGET_FPS}")
    except Exception:
        pass


class SolarSystemScene:
    physical_scale = False

    def __init__(self, api: dict[str, Any]):
        # SolarSystemScene은 3D 장면의 중앙 컨트롤러다.
        # 천체 Entity, 궤도선, 카메라 상태, 시뮬레이션 시간, UI 텍스트를 모두 보관하고 매 프레임 갱신한다.
        self.api = api
        self.Entity = api["Entity"]
        self.Mesh = api["Mesh"]
        self.Shader = api["Shader"]
        self.Text = api["Text"]
        self.Vec3 = api["Vec3"]
        self.camera = api["camera"]
        self.color = api["color"]
        self.held_keys = api["held_keys"]
        self.mouse = api["mouse"]
        self.scene = api["scene"]
        self.time = api["time"]
        self.unlit_shader = api["unlit_shader"]
        self.window = api["window"]
        self.load_model = api["load_model"]
        self.load_texture = api["load_texture"]
        self.configure_text_font()

        self.start_datetime = datetime.now(timezone.utc)
        self.start_jd = julian_day(self.start_datetime)
        self.ephemeris = Ephemeris()
        self.start_et = self.ephemeris.epoch(self.start_datetime)
        self.dart_impact_et = self.ephemeris.epoch(DART_IMPACT_EPOCH)
        self.origin_au = np.zeros(3)
        self.galaxy_departure_pending = False
        self.galaxy_return_view = None
        self.galaxy_menu_target = None
        self.sim_days = 0.0
        self.time_scale = REALTIME_DAYS_PER_SECOND
        self.paused = False
        self.show_orbits = True
        self.show_labels = True
        self.show_moons = True
        self.camera_mode = "orbit"
        self.galaxy: GalaxyView | None = None
        self.hidden_solar_nodes: list[Any] = []

        self.view_yaw = 0.0
        self.view_pitch = 56.0
        self.view_distance = SYSTEM_VIEW_DISTANCE
        self.zoom_distance = SYSTEM_VIEW_DISTANCE
        self.map_distance = SYSTEM_VIEW_DISTANCE
        self.map_center = self.Vec3(0, 0, 0)
        self.inspect_yaw = 0.0
        self.inspect_pitch = 8.0
        self.map_drag = ScreenOrbit()
        self.inspect_drag = ScreenOrbit()
        self.focus = self.Vec3(0, 0, 0)
        self.free_speed = 180.0
        self.flight_velocity = self.Vec3(0, 0, 0)
        self.probe_velocity: np.ndarray | None = None
        self.probe_surface = None
        self.inspect_return_flight: tuple[Any, Any, np.ndarray] | None = None
        self.inspect_runtime: BodyRuntime | None = None
        self.inspect_lod = None
        self.inspect_lod_level = 0
        self.eclipse_inputs = {}
        self.lighting_state = None
        self.physical_effect_clock = None
        self.shader_camera_position = None
        self.lighting_inputs = {}
        self.physical_irradiance = {}
        self.pointer_origin: tuple[float, float] | None = None
        self.left_dragging = False
        self.skip_look_frame = False
        self.target_index = 0
        self.target_pressed_index: tuple[str, int | None] | None = None

        self.body_runtime: dict[str, BodyRuntime] = {}
        self.moon_runtime: list[MoonRuntime] = []
        self.orbit_entities: list[Any] = []
        self.calculated_orbits: list[Any] = []
        self.orbit_frame = self.Entity()
        self.ecliptic_entities: list[Any] = []
        self.minor_orbit_labels: list[MinorOrbitLabel] = []
        self.lit_entities: list[Any] = []
        self.sun_light: Any | None = None
        self.textures = self.load_textures()
        self.reference_radii = load_reference_radii()
        # The rounded-up DSK bound encloses both Rosetta terrain resolutions.
        self.reference_radii["67p"] = (TERRAIN_DSKS["67p"][1],) * 3
        self.generic_sphere_meshes = {}
        self.globe_triangles = {}
        self.wind_profiles, self.weather_patterns = self.create_weather_textures()
        self.previous_weather_multiplier = 1.0
        self.venus_radar_visible = False
        self.titan_surface_visible = False
        self.venus_radar_model = None
        self.venus_cloud_model = None
        self.eyes_asteroid_models = self.load_eyes_asteroid_model_manifest()
        self.earth_shader = self.create_earth_shader()
        self.planet_shader = self.create_planet_shader()
        self.saturn_ring_shader = self.create_saturn_ring_shader()
        self.sun_shader = self.create_sun_shader()

        self.configure_window()
        from .terrain_shadow import TerrainShadow

        # Allocate the inactive shadow target before the first camera flight.
        self.terrain_shadow = TerrainShadow(self.graphics_window) if self.graphics_window is not None else None
        self.create_lighting()
        self.solar_sky = SolarSky(self)
        self.create_ecliptic_reference()
        self.create_minor_orbit_network()
        self.create_bodies()
        self.probe_attractors = (*(
            runtime for runtime in self.body_runtime.values() if runtime.spec.key not in DART_BINARY_IDS
        ), *self.moon_runtime)
        self.probe_mu = np.array([
            self.ephemeris.gravitational_parameter(runtime.spec.key, runtime.spec.mass_kg)
            for runtime in self.probe_attractors
        ])
        self.probe_radii = np.array([runtime.spec.radius_km for runtime in self.probe_attractors])
        self.create_ui()
        if GALAXY_DATA_FILE.is_file():
            # Build the catalogue and its scene graph before camera controls
            # start, so the first solar-to-galactic handoff can run continuously.
            self.galaxy = GalaxyView(self)
        self.set_physical_scale(True)
        self.update_body_positions()
        self.update_camera(force=True)
        self.update_physical_effects()
        self.update_labels()
        self.update_ui()
        from ursina import application

        install_frame_optimizations(application.base)

    def rgb(self, r: int, g: int, b: int) -> Any:
        return self.color.rgb32(r, g, b)

    def rgba(self, r: int, g: int, b: int, a: int) -> Any:
        return self.color.rgba32(r, g, b, a)

    def configure_text_font(self) -> None:
        for font_path in KOREAN_FONT_CANDIDATES:
            if not font_path.exists():
                continue
            try:
                from ursina import application

                application.fonts_folder = font_path.parent
                self.Text.default_font = font_path.name
            except Exception:
                pass
            return

    def display_name_for_body(self, body: BodySpec) -> str:
        return DISPLAY_NAMES_KO.get(body.key, body.name)

    def load_textures(self) -> dict[str, Any]:
        from concurrent.futures import ThreadPoolExecutor

        from panda3d.core import Filename, SamplerState, TexturePool
        from ursina import application

        textures: dict[str, Any] = {}
        project_root = TEXTURE_DIR.parents[1]
        window = application.base.win
        graphics = window.getGsg() if window else None
        max_texture_size = graphics.getMaxTextureDimension() if graphics else 0
        registered_maps = set(REGISTERED_MOON_MAPS.values())
        is_registered_png = lambda path: path.stem in registered_maps and path.suffix.lower() == ".png"
        paths = sorted((path for path in TEXTURE_DIR.glob("*.*") if path.suffix.lower() in {".jpg", ".jpeg", ".png"}),
                       key=lambda path: not is_registered_png(path))
        # Panda3D releases the GIL while decoding images, so warming the TexturePool in parallel
        # lets the sequential Ursina loads below become cache hits (same resolved filename).
        with ThreadPoolExecutor() as pool:
            list(pool.map(lambda path: TexturePool.loadTexture(Filename.fromOsSpecific(str(path.resolve()))),
                          [path for path in paths if path.stem not in registered_maps or is_registered_png(path)]))
        for path in paths:
            if path.stem in registered_maps and path.stem in textures:
                continue
            try:
                texture = self.load_texture(path.relative_to(project_root).as_posix())
            except Exception:
                continue
            if texture:
                if (path.stem in registered_maps and path.suffix.lower() == ".png"
                        and max_texture_size > 0
                        and max(texture._texture.getXSize(), texture._texture.getYSize()) > max_texture_size
                        and path.with_suffix(".jpg").is_file()):
                    continue
                texture.filtering = "mipmap"
                texture._texture.setMagfilter(SamplerState.FTLinear)
                texture._texture.setAnisotropicDegree(16)
                texture._texture.setWrapV(SamplerState.WMClamp)
                if path.stem in {"eros_nearmsi", "phobos", "phobos_viking_8k", "deimos", "titan_cassini_iss",
                                  "ryugu_onc_albedo"} or path.stem in REGISTERED_MOON_MAPS.values():
                    texture._texture.setWrapU(SamplerState.WMRepeat)
                textures[path.stem] = texture
        return textures

    def load_eyes_asteroid_model_manifest(self) -> dict[str, Any]:
        if not EYES_ASTEROID_MODEL_FILE.exists():
            return {}
        try:
            data = json.loads(EYES_ASTEROID_MODEL_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def create_uv_sphere_mesh(
        self, segments: int = 128, rings: int = 64, key: str | None = None, *, radial_grid=None
    ) -> Any:
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, NodePath

        radii = self.reference_radii.get(key, (1.0, 1.0, 1.0)) if key else (1.0, 1.0, 1.0)
        vertices, normals, uvs = globe_geometry(segments, rings, radii, radial_grid, bilobed=key == "kerberos")
        if key == "earth" and radial_grid is not None:
            uvs[:, 1] = .5 + earth_geodetic_latitude((uvs[:, 1] - .5) * np.pi) / np.pi
        name = f"{key or 'globe'} {segments} segments"
        data = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
        packed = np.column_stack((vertices, normals, uvs)).astype("<f4")
        data.modifyArray(0).modifyHandle().setData(packed.tobytes())

        topology = segments, rings
        if segments >= 512:
            return self.create_patched_sphere(name, data, vertices, topology, key, radial_grid)
        triangles = self.globe_triangles.get(topology)
        if triangles is None:
            row_width = segments + 1
            a = (np.arange(rings, dtype=np.uint32)[:, None] * row_width
                 + np.arange(segments, dtype=np.uint32)).ravel()
            b, c, d = a + 1, a + row_width, a + row_width + 1
            # Reserve the all-ones index for Panda's primitive restart marker.
            compact = len(vertices) <= 65535
            indices = np.column_stack((a, b, c, b, d, c)).astype("<u2" if compact else "<u4", copy=False)
            triangles = GeomTriangles(Geom.UHStatic)
            triangles.setIndexType(Geom.NTUint16 if compact else Geom.NTUint32)
            triangles.modifyVertices().modifyHandle().setData(indices.tobytes())
            self.globe_triangles[topology] = triangles
        geometry = Geom(data)
        geometry.addPrimitive(triangles)
        node = GeomNode(name)
        node.addGeom(geometry)
        model = NodePath(node)
        if segments >= 512 and radial_grid is not None and key in {
            "ceres", "vesta", "enceladus", "titan", "earth", "moon", "mercury", "mars", "venus_radar",
            "pluto", "charon",
        }:
            model.setPythonTag("terrain_radius", float(np.max(np.linalg.norm(vertices, axis=1))))
        return model

    def create_patched_sphere(self, name, data, vertices, topology, key, radial_grid) -> Any:
        """A dense globe split into patches that share one vertex buffer.

        Panda culls each patch against the view frustum, and the horizon culler
        hides patches on the far side, so a close-up only submits the visible cap
        instead of millions of triangles.
        """
        from panda3d.core import Geom, GeomNode, GeomTriangles, NodePath, PandaNode

        segments, rings = topology
        row_width = segments + 1
        patches = self.globe_triangles.get((topology, "patches"))
        if patches is None:
            patches = []
            compact = len(vertices) <= 65535
            for r0 in range(0, rings, SPHERE_PATCH_QUADS):
                r1 = min(rings, r0 + SPHERE_PATCH_QUADS)
                for c0 in range(0, segments, SPHERE_PATCH_QUADS):
                    c1 = min(segments, c0 + SPHERE_PATCH_QUADS)
                    a = (np.arange(r0, r1, dtype=np.uint32)[:, None] * row_width
                         + np.arange(c0, c1, dtype=np.uint32)).ravel()
                    b, c, d = a + 1, a + row_width, a + row_width + 1
                    indices = np.column_stack((a, b, c, b, d, c)).astype("<u2" if compact else "<u4", copy=False)
                    triangles = GeomTriangles(Geom.UHStatic)
                    triangles.setIndexType(Geom.NTUint16 if compact else Geom.NTUint32)
                    triangles.modifyVertices().modifyHandle().setData(indices.tobytes())
                    patches.append((triangles, (r0, r1 + 1, c0, c1 + 1)))
            self.globe_triangles[(topology, "patches")] = patches
        grid = vertices.reshape(rings + 1, row_width, 3)
        lengths = np.linalg.norm(grid, axis=-1)
        directions = grid / np.maximum(lengths, 1e-12)[..., None]
        model = NodePath(PandaNode(name))
        centers, angles = [], []
        for index, (triangles, (r0, r1, c0, c1)) in enumerate(patches):
            block = directions[r0:r1, c0:c1].reshape(-1, 3)
            center = block.mean(axis=0)
            center /= max(np.linalg.norm(center), 1e-12)
            centers.append(center)
            angles.append(float(np.arccos(np.clip((block @ center).min(), -1.0, 1.0))))
            geometry = Geom(data)
            geometry.addPrimitive(triangles)
            node = GeomNode(f"{name} patch {index}")
            node.addGeom(geometry)
            model.attachNewNode(node)
        model.setPythonTag("horizon_patches", (np.array(centers), np.array(angles),
                                                float(lengths.min()), float(lengths.max())))
        if radial_grid is not None and key in {
            "ceres", "vesta", "enceladus", "titan", "earth", "moon", "mercury", "mars", "venus_radar",
            "pluto", "charon",
        }:
            model.setPythonTag("terrain_radius", float(lengths.max()))
        return model

    def new_sphere_model(self, key: str | None = None) -> Any:
        from panda3d.core import LODNode, NodePath

        globe = NodePath(LODNode(f"{key or 'globe'} detail"))
        radial_grid = load_radial_grid(key) if key and key != "venus" else None
        if key in {"earth", "mars", "moon", "mercury", "venus_radar"}:
            close = 1536
        else:
            close = 1024 if key in {"enceladus", "titan", "ceres", "vesta", "pluto", "charon"} else 512
        levels = ((close, 6, 0), (192, 24, 6), (64, 1e12, 24))
        thresholds = ((70, 90), (36, 48))
        if close > 512:
            levels = ((close, 3, 0), (512, 6, 3), *levels[1:])
            thresholds = ((360, 460), (125, 160), (36, 48))
        globe.setPythonTag("inspection_lod_thresholds", thresholds)
        for segments, far, near in levels:
            if key is None:
                mesh = self.generic_sphere_meshes.get(segments)
                if mesh is None:
                    mesh = self.create_uv_sphere_mesh(segments, segments // 2)
                    self.generic_sphere_meshes[segments] = mesh
                # A private node preserves per-entity render state while the
                # copied GeomNode shares Panda's immutable vertex/index data.
                mesh = mesh.copyTo(globe)
            else:
                mesh = self.create_uv_sphere_mesh(segments, segments // 2, key, radial_grid=radial_grid)
                mesh.reparentTo(globe)
            if mesh.hasPythonTag("horizon_patches"):
                HORIZON_CULLER.add(mesh)
            globe.node().addSwitch(far, near)
        return globe

    def load_plate_terrain_model(self, key: str, reference_radius: float) -> Any | None:
        import spiceypy as spice
        from panda3d.core import LODNode, NodePath

        from .ephemeris import LOCAL_TO_IAU

        close_path = TERRAIN_DSKS[key][0]
        if not close_path.is_file():
            return None
        distant_asset = {
            "67p": "67p_rosetta_6k.bds", "eros": "eros_near_64.bds", "phobos": "phobos_275.bds",
        }.get(key)
        far_path = close_path.with_name(distant_asset) if distant_asset else None
        if key in DART_DETAIL_KERNELS:
            detail_path = close_path.with_name(DART_DETAIL_KERNELS[key])
            if detail_path.is_file():
                close_path, far_path = detail_path, close_path
        if far_path == close_path:
            far_path = None
        model = NodePath(LODNode(f"{key} measured terrain"))
        levels = ((close_path, 8., 0.), (far_path, 1e12, 8.)) if far_path and far_path.is_file() else ((close_path, 1e12, 0.),)
        if len(levels) > 1:
            model.setPythonTag("inspection_lod_thresholds", ((120, 150),))
        region_layers = {}
        region_asset = close_path.with_name("67p_shap7_regions.npz")
        if key == "67p" and region_asset.is_file():
            with np.load(region_asset) as archive:
                for resolution in ("199k", "6k"):
                    regions = archive[f"region_{resolution}"].astype(np.float32)
                    offsets = archive[f"match_distance_m_{resolution}"]
                    region_layers[f"67p_rosetta_{resolution}"] = np.where(offsets <= 35, regions, -1)
        for path, far, near in levels:
            handle, segment = open_surface_dsk(path)
            vertex_count, plate_count = spice.dskz02(handle, segment)
            vertices = (spice.dskv02(handle, segment, 1, vertex_count) @ LOCAL_TO_IAU
                        / reference_radius).astype(np.float32)
            # Reflecting the IAU coordinates also reverses triangle winding.
            plates = spice.dskp02(handle, segment, 1, plate_count)[:, [0, 2, 1]] - 1
            regions = region_layers.get(path.stem)
            if regions is not None and len(regions) != plate_count:
                regions = None
            if path == close_path and regions is not None:
                model.setPythonTag("shap7_regions", True)
            node = self.terrain_geom_node(path.stem, vertices, plates, regions=regions)
            child = model.attachNewNode(node)
            if path == close_path or key in DART_DETAIL_KERNELS:
                child.setPythonTag("terrain_radius", float(np.max(np.linalg.norm(vertices, axis=1))))
            model.node().addSwitch(far, near)
        return model

    @staticmethod
    def terrain_geom_node(name, vertices, plates, *, regions=None):
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat

        a, b, c = plates.T
        face_normals = np.cross(vertices[b] - vertices[a], vertices[c] - vertices[a])
        # bincount scatters the area-weighted face normals onto vertices much faster than np.add.at.
        corners = plates.ravel()
        normals = np.stack([np.bincount(corners, np.repeat(axis, 3), len(vertices)) for axis in face_normals.T],
                           axis=1).astype(vertices.dtype)
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        # The kernel includes duplicate boundary vertices that no plate references.
        np.divide(normals, lengths, out=normals, where=lengths > 0.)
        data = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
        packed = np.zeros((len(vertices), 8), dtype="<f4")
        packed[:, :3], packed[:, 3:6] = vertices, normals
        if regions is not None:
            # Each face keeps a discrete category, while normals stay smooth.
            packed = packed[plates.ravel()]
            packed[:, 6] = np.repeat(regions + 1, 3)
            plates = np.arange(len(packed), dtype=np.uint32).reshape(-1, 3)
            data.setNumRows(len(packed))
        data.modifyArray(0).modifyHandle().setData(packed.tobytes())
        triangles = GeomTriangles(Geom.UHStatic)
        compact = len(packed) <= 65535
        triangles.setIndexType(Geom.NTUint16 if compact else Geom.NTUint32)
        triangles.modifyVertices().modifyHandle().setData(plates.astype("<u2" if compact else "<u4", copy=False).tobytes())
        geometry = Geom(data)
        geometry.addPrimitive(triangles)
        node = GeomNode(name)
        node.addGeom(geometry)
        return node

    def load_body_fixed_plate_model(self, path: Path, reference_radius: float) -> Any:
        from panda3d.core import NodePath

        from .ephemeris import LOCAL_TO_IAU

        vertices, plates = read_body_fixed_plates(path)
        vertices = (vertices @ LOCAL_TO_IAU / reference_radius).astype(np.float32)
        model = NodePath(self.terrain_geom_node(path.stem, vertices, plates[:, [0, 2, 1]]))
        model.setPythonTag("terrain_radius", float(np.max(np.linalg.norm(vertices, axis=1))))
        return model

    def load_asteroid_plate_lods(self, path: Path, reference_radius: float) -> Any:
        from panda3d.core import Filename, LODNode, Loader, NodePath

        distant = self.load_body_fixed_plate_model(path, reference_radius)
        detailed = path.with_name(f"{path.stem}_full.bam")
        if not detailed.is_file():
            return distant
        node = Loader.getGlobalPtr().loadSync(Filename.fromOsSpecific(str(detailed.resolve())))
        if node is None:
            return distant
        nearby = NodePath(node)
        lower, upper = nearby.getTightBounds()
        radius = math.hypot(*(max(abs(lo), abs(hi)) for lo, hi in zip(lower, upper)))
        nearby.setPythonTag("terrain_radius", radius)
        model = NodePath(LODNode(f"{path.stem} observed detail"))
        nearby.reparentTo(model)
        distant.reparentTo(model)
        model.node().addSwitch(8.0, 0.0)
        model.node().addSwitch(1e12, 8.0)
        model.setPythonTag("inspection_lod_thresholds", ((120, 150),))
        return model

    @staticmethod
    def measured_shadow_mesh(model):
        if model is None:
            return None
        if model.hasPythonTag("terrain_radius"):
            return model
        if model.getNumChildren():
            candidate = model.getChild(0)
            if candidate.hasPythonTag("terrain_radius"):
                return candidate
        return None

    @staticmethod
    def imported_shadow_mesh(model):
        # The shadow receiver reads untransformed vertex coordinates. Only
        # share imported geometry whose vertices already use model space.
        meshes = model.findAllMatches("**/+GeomNode")
        if len(meshes) != 1 or not model.getTransform().isIdentity():
            return None
        mesh = meshes[0]
        if not mesh.getTransform(model).isIdentity():
            return None
        bounds = mesh.getTightBounds()
        if not bounds:
            return None
        lower, upper = bounds
        radius = math.hypot(*(max(abs(lo), abs(hi)) for lo, hi in zip(lower, upper)))
        if radius <= 0:
            return None
        mesh.setPythonTag("terrain_radius", radius)
        return mesh

    def load_eyes_asteroid_model(self, key: str) -> Any | None:
        config = self.eyes_asteroid_models.get(key)
        if not config:
            return None
        local_path = config.get("local")
        if not isinstance(local_path, str):
            return None
        model_path = Path(__file__).resolve().parents[2] / local_path
        if not model_path.exists():
            return None
        try:
            return self.load_model(model_path.relative_to(Path(__file__).resolve().parents[2]).as_posix())
        except Exception:
            return None

    def eyes_asteroid_rotation(self, key: str) -> tuple[float, float, float]:
        config = self.eyes_asteroid_models.get(key, {})
        rotation = config.get("rotate", {}) if isinstance(config, dict) else {}
        if not isinstance(rotation, dict):
            return 0.0, 0.0, 0.0
        return (
            float(rotation.get("x", 0.0)),
            float(rotation.get("y", 0.0)),
            float(rotation.get("z", 0.0)),
        )

    def load_eyes_asteroid_albedo_texture(self, key: str) -> Any | None:
        texture_name = EYES_ASTEROID_ALBEDO_TEXTURES.get(key)
        if not texture_name:
            return None
        texture_path = MODEL_DIR / "asteroids" / key / texture_name
        if not texture_path.exists():
            return None
        try:
            return self.load_texture(texture_path.relative_to(Path(__file__).resolve().parents[2]).as_posix())
        except Exception:
            return None

    def apply_texture_to_model_tree(self, entity: Any, texture: Any) -> None:
        from panda3d.core import InternalName, MaterialAttrib, TextureAttrib, TextureStage

        # Use the imported UVs with the simulator's single-albedo shader.
        # glTF material stages (including normal maps) live on each Geom.
        stage = TextureStage("surface albedo")
        stage.setTexcoordName(InternalName.make("texcoord.0"))
        for path in entity.model.findAllMatches("**/+GeomNode"):
            path.clearTexture()
            path.clearMaterial()
            node = path.node()
            for index in range(node.getNumGeoms()):
                state = node.getGeomState(index).removeAttrib(TextureAttrib).removeAttrib(MaterialAttrib)
                node.setGeomState(index, state)
        entity.model.clearTexture()
        entity.model.setTexture(stage, texture._texture, 1)

    def normalize_imported_model(self, entity: Any, radius: float, eyes_scale: Any = None) -> None:
        try:
            bounds = entity.getTightBounds()
        except Exception:
            bounds = None
        if not bounds:
            return

        minimum, maximum = bounds
        extents = (
            max(1e-8, float(maximum.x - minimum.x)),
            max(1e-8, float(maximum.y - minimum.y)),
            max(1e-8, float(maximum.z - minimum.z)),
        )
        if isinstance(eyes_scale, list) and len(eyes_scale) == 3:
            max_axis = max(abs(float(value)) for value in eyes_scale) or 1.0
            axis_scale = tuple(abs(float(value)) / max_axis for value in eyes_scale)
        else:
            axis_scale = (1.0, 1.0, 1.0)

        adjusted_max_extent = max(extents[index] * axis_scale[index] for index in range(3))
        model_scale = (radius * 2.0) / adjusted_max_extent
        entity.scale = tuple(model_scale * axis_scale[index] for index in range(3))

    def asteroid_surface_multiplier(self, key: str, theta: float, phi: float) -> float:
        profile = ASTEROID_SHAPE_PROFILES.get(key, {})
        roughness = float(profile.get("roughness", 0.08))
        seed = float(profile.get("seed", 1.0))
        ridge = float(profile.get("ridge", 0.0))
        latitude = math.cos(theta)
        equator = math.sin(theta)

        harmonics = (
            0.52 * math.sin(phi * 2.0 + seed) * math.sin(theta * 1.7 + seed * 0.3)
            + 0.34 * math.sin(phi * 5.0 - seed * 0.6) * math.sin(theta * 3.0 + 0.4)
            + 0.24 * math.cos(phi * 9.0 + seed * 1.1) * math.sin(theta * 4.8)
            + 0.16 * math.sin((phi + theta) * 13.0 + seed)
        )
        crater_like_depressions = (
            -0.055 * math.exp(-((signed_degrees(math.degrees(phi) - seed * 13.0) / 34.0) ** 2 + ((latitude - 0.18) / 0.22) ** 2))
            -0.040 * math.exp(-((signed_degrees(math.degrees(phi) + seed * 9.0) / 26.0) ** 2 + ((latitude + 0.34) / 0.18) ** 2))
        )
        equatorial_ridge = ridge * math.exp(-(latitude / 0.22) ** 2) * (0.78 + 0.22 * math.sin(phi * 6.0 + seed))
        return max(0.62, 1.0 + roughness * harmonics + crater_like_depressions + equatorial_ridge * equator)

    def create_asteroid_rock_mesh(self, key: str, radius: float, segments: int = 96, rings: int = 48) -> Any:
        profile = ASTEROID_SHAPE_PROFILES.get(key, {})
        axis_x, axis_y, axis_z = profile.get("axes", (1.0, 0.72, 0.68))
        vertices = []
        normals = []
        uvs = []
        triangles = []

        for ring in range(rings + 1):
            v = ring / rings
            theta = math.pi * v
            y_unit = math.cos(theta)
            radial = math.sin(theta)
            for segment in range(segments + 1):
                u = segment / segments
                phi = math.tau * u
                rough_radius = radius * self.asteroid_surface_multiplier(key, theta, phi)
                x = math.cos(phi) * radial * rough_radius * axis_x
                y = y_unit * rough_radius * axis_y
                z = math.sin(phi) * radial * rough_radius * axis_z
                point = self.Vec3(x, y, z)
                normal_x = x / axis_x
                normal_y = y / axis_y
                normal_z = z / axis_z
                normal_length = max(1e-8, math.sqrt(normal_x * normal_x + normal_y * normal_y + normal_z * normal_z))
                vertices.append(point)
                normals.append(self.Vec3(normal_x / normal_length, normal_y / normal_length, normal_z / normal_length))
                uvs.append((u, 1.0 - v))

        row = segments + 1
        for ring in range(rings):
            for segment in range(segments):
                a = ring * row + segment
                b = a + 1
                c = a + row
                d = c + 1
                triangles.append((a, b, c))
                triangles.append((b, d, c))

        return self.Mesh(vertices=vertices, triangles=triangles, normals=normals, uvs=uvs, static=True)

    def body_texture(self, key: str) -> Any | None:
        preferred = BODY_TEXTURE_PREFERENCES.get(key, (f"{key}_opal",))
        return next((self.textures[name] for name in (*preferred, key) if self.textures.get(name)), None)

    def create_weather_textures(self) -> tuple[dict[str, Any], Any]:
        from panda3d.core import SamplerState, Texture as PandaTexture
        from PIL import Image
        from ursina import Texture

        widths = {body.key: self.reference_radii.get(body.key, (body.radius_km,))[0] for body in SOLAR_BODIES}
        winds = {key: angular_wind_profile(key, widths[key]) for key in CIRCULATIONS}
        winds["still"] = np.zeros(1, dtype=np.float32)
        textures = {}
        for key, values in winds.items():
            texture = PandaTexture(f"{key} cloud-top wind")
            texture.setup2dTexture(len(values), 1, PandaTexture.T_float, PandaTexture.F_r32)
            texture.setRamImage(values.tobytes())
            texture.setWrapU(SamplerState.WMClamp)
            texture.setMinfilter(SamplerState.FTLinear)
            texture.setMagfilter(SamplerState.FTLinear)
            textures[key] = texture
        weather = Texture(Image.fromarray(atmosphere_patterns()), filtering="mipmap")
        return textures, weather

    def load_pds_asteroid_surface(self, key: str) -> tuple[Any, Any] | None:
        path = PDS_ASTEROID_MODELS.get(key)
        if path is None or not path.is_file():
            return None
        model = self.load_model(path.name, folder=path.parent)
        if not model:
            return None
        texture_key = PDS_ASTEROID_MAPS.get(key)
        texture = self.textures.get(texture_key) if texture_key else None
        if texture is None:
            from ursina import Texture

            # Mathilde has no global reflectance map. Use its uniform dark material.
            tone = 94 / 255 if key == "mathilde" else 153 / 255
            texture = Texture.new((1, 1), (tone, tone, tone))
        return model, texture

    def load_arrokoth_surface(self) -> tuple[Any, Any] | None:
        from ursina import Texture

        if not ARROKOTH_MODEL.is_file():
            return None
        model = self.load_model(ARROKOTH_MODEL.name, folder=ARROKOTH_MODEL.parent)
        if model:
            textures = model.findAllTextures()
            if textures.getNumTextures():
                return model, Texture(textures.getTexture(0), filtering="mipmap")
        return None

    def load_ceres_surface(self) -> tuple[Any, Any] | None:
        if not CERES_MODEL_FILE.is_file():
            return None
        from ursina import Texture

        model = self.load_model(CERES_MODEL_FILE.name, folder=CERES_MODEL_FILE.parent)
        if model:
            albedo = model.findTexture("ceres_diff.jpg")
            if albedo:
                return model, Texture(albedo, filtering="mipmap")
        return None

    def current_sim_datetime(self) -> datetime:
        return self.start_datetime + timedelta(days=self.sim_days)

    def current_sim_datetime_kst(self) -> datetime:
        return self.current_sim_datetime().astimezone(KST)

    def time_multiplier(self) -> float:
        return self.time_scale / REALTIME_DAYS_PER_SECOND

    def set_time_multiplier(self, multiplier: float) -> None:
        multiplier = max(MIN_TIME_MULTIPLIER, min(MAX_TIME_MULTIPLIER, multiplier))
        self.time_scale = multiplier * REALTIME_DAYS_PER_SECOND

    def sync_to_real_time(self) -> None:
        self.set_sim_datetime(datetime.now(timezone.utc))

    def set_sim_datetime(self, epoch: datetime) -> None:
        self.start_datetime = epoch
        self.start_jd = julian_day(self.start_datetime)
        if hasattr(self, "ephemeris"):
            self.start_et = self.ephemeris.epoch(self.start_datetime)
            self.probe_velocity = None
            self.probe_surface = None
        self.sim_days = 0.0
        self.previous_weather_multiplier = 1.0
        self.set_time_multiplier(1.0)
        self.paused = False

    def toggle_weather_speed(self) -> None:
        rate = self.time_multiplier()
        if rate == WEATHER_PREVIEW_MULTIPLIER:
            self.set_time_multiplier(self.previous_weather_multiplier)
        else:
            self.previous_weather_multiplier = rate
            self.set_time_multiplier(WEATHER_PREVIEW_MULTIPLIER)

    def format_time_multiplier(self) -> str:
        multiplier = self.time_multiplier()
        if abs(multiplier - 1.0) < 1e-6:
            return "real time x1"
        if multiplier >= 1.0:
            return f"time x{multiplier:g}"
        return f"time x{multiplier:.4g}"

    def format_radius(self, radius_km: float) -> str:
        if radius_km < 1.0:
            return f"{radius_km * 1000.0:,.0f} m"
        if radius_km < 100.0:
            return f"{radius_km:,.1f} km"
        return f"{radius_km:,.0f} km"

    def create_earth_shader(self) -> Any:
        return self.Shader(
            name="earth_physical_shader",
            language=self.Shader.GLSL,
            vertex="""
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;

in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
in vec3 p3d_Normal;

out vec2 texcoord;
out vec3 world_normal;
out vec3 world_position;
out vec3 local_position;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    texcoord = p3d_MultiTexCoord0;
    local_position = p3d_Vertex.xyz;
    world_normal = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
    world_position = (p3d_ModelMatrix * p3d_Vertex).xyz;
}
""",
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform sampler2D night_texture;
uniform sampler2D cloud_texture;
uniform vec4 p3d_ColorScale;
uniform vec3 sun_position;
uniform vec3 camera_position;
uniform float cloud_strength;
uniform float atmosphere_strength;
uniform float solar_irradiance;

in vec2 texcoord;
in vec3 world_normal;
in vec3 world_position;
in vec3 local_position;

out vec4 fragColor;

""" + CLOUD_ADVECTION_GLSL + SOLAR_OCCLUSION_GLSL + TERRAIN_SHADOW_GLSL + """

void main() {
    vec3 normal = normalize(world_normal);
    vec3 light_dir = normalize(sun_position - world_position);
    vec3 view_dir = normalize(camera_position - world_position);
    float ndl = dot(normal, light_dir);
    float daylight = smoothstep(-0.055, 0.105, ndl);
    float twilight = smoothstep(-0.34, 0.18, ndl);
    float lambert = max(ndl, 0.0);
    float terrain_light = terrain_sun_visibility(local_position, lambert);
    float solar_display = clamp(pow(max(solar_irradiance, 0.00085), 0.31), 0.10, 1.72);

    // Capture the texture footprint before crossing a per-fragment branch.
    vec2 uv_dx = dFdx(texcoord);
    vec2 uv_dy = dFdy(texcoord);
    vec3 day = vec3(0.0);
    if (photometric_scale == 0 || lambert > 0.0) {
        day = textureGrad(p3d_Texture0, texcoord, uv_dx, uv_dy).rgb;
    }
    vec4 clouds = advected_clouds(cloud_texture, texcoord, 1.0);

    float cloud_opacity = clouds.a * cloud_strength;

    float ocean = smoothstep(0.18, 0.58, day.b - max(day.r, day.g) * 0.42);

    float rim = pow(1.0 - max(dot(normal, view_dir), 0.0), 2.45);
    float sunset = smoothstep(-0.16, 0.12, ndl) * (1.0 - smoothstep(0.10, 0.38, ndl));
    float light_root = sqrt(solar_display);
    vec3 atmosphere = vec3(0.30, 0.58, 1.0) * rim * atmosphere_strength * light_root * (0.26 + daylight);
    atmosphere += vec3(1.0, 0.38, 0.13) * rim * sunset * 0.22 * solar_display;

    vec3 night_lights = vec3(0.0);
    if (daylight < 1.0) {
        vec3 night = textureGrad(night_texture, texcoord, uv_dx, uv_dy).rgb;
        night_lights = night * 1.12 * (1.0 - daylight) * (1.0 - cloud_opacity * 0.75);
    }
    vec3 color;
    if (photometric_scale != 0) {
        float visibility = solar_visibility(world_position, sun_position - world_position);
        vec3 reflected = atmosphere * 0.24;
        float ocean_glint = 0.0;
        if (lambert > 0.0) {
            vec3 surface = mix(pow(day, vec3(2.2)) * terrain_light, vec3(0.76, 0.83, 0.92), cloud_opacity);
            reflected = surface * lambert * solar_irradiance + reflected;
            vec3 half_dir = normalize(light_dir + view_dir);
            float specular_peak = pow(max(dot(normal, half_dir), 0.0), 72.0) * ocean;
            ocean_glint = specular_peak * lambert * (1.0 - cloud_opacity) * solar_irradiance * terrain_light;
        }
        color = (reflected + vec3(ocean_glint * 0.25)) * visibility + pow(night_lights, vec3(2.2)) * 0.006;
    } else {
        vec3 lit_day = day * (0.040 + terrain_light * solar_display * (0.30 + 0.98 * lambert));
        vec3 cloud_light = vec3(0.92, 0.95, 1.0) * solar_display * (0.34 + 0.85 * lambert);
        lit_day = mix(lit_day, cloud_light, cloud_opacity);
        vec3 night_surface = day * (0.038 + 0.040 * light_root);
        night_surface += clouds.rgb * clouds.a * cloud_strength * (0.018 + 0.034 * twilight);
        vec3 dusk_scatter = day * twilight * (1.0 - daylight) * (0.12 + 0.08 * solar_display);
        vec3 half_dir = normalize(light_dir + view_dir);
        float specular_peak = pow(max(dot(normal, half_dir), 0.0), 72.0) * ocean;
        float specular = specular_peak * daylight
                         * 0.34 * solar_display * (1.0 - cloud_opacity) * terrain_light;
        color = mix(night_surface + night_lights + dusk_scatter, lit_day, daylight);
        color += vec3(specular);
        color += atmosphere;
    }
    color = vec3(1.0) - exp(-color * (0.94 * observation_exposure));
    if (photometric_scale != 0) {
        color = pow(color, vec3(1.0 / 2.2));
    }
    fragColor = vec4(color * p3d_ColorScale.rgb, 1.0);
}
""",
        )

    def create_planet_shader(self) -> Any:
        return self.Shader(
            name="solar_lit_planet_shader",
            language=self.Shader.GLSL,
            vertex="""
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
uniform vec2 texture_scale;
uniform vec2 texture_offset;

in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
in vec3 p3d_Normal;

out vec2 texcoord;
out vec3 world_normal;
out vec3 world_position;
out vec3 local_position;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    texcoord = (p3d_MultiTexCoord0 * texture_scale) + texture_offset;
    world_normal = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
    world_position = (p3d_ModelMatrix * p3d_Vertex).xyz;
    local_position = p3d_Vertex.xyz;
}
""",
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform mat4 p3d_ModelMatrix;
uniform vec3 sun_position;
uniform vec3 camera_position;
uniform vec3 atmosphere_color;
uniform float atmosphere_strength;
uniform float ambient_light;
uniform float terminator_softness;
uniform float specular_strength;
uniform float color_saturation;
uniform float solar_irradiance;
uniform int spherical_albedo;
uniform vec4 nucleus_photometry;
uniform int arrokoth_photometry;
uniform int show_shap7_regions;
uniform vec2 texture_offset;
uniform int weather_mode;
uniform sampler2D weather_patterns;
uniform vec2 mars_season;
uniform sampler2D ring_shadow_profile;
uniform vec2 ring_shadow_range;

in vec2 texcoord;
in vec3 world_normal;
in vec3 world_position;
in vec3 local_position;

out vec4 fragColor;

""" + CLOUD_ADVECTION_GLSL + SOLAR_OCCLUSION_GLSL + TERRAIN_SHADOW_GLSL + """

void main() {
    vec3 normal = normalize(world_normal);
    vec3 light_dir = normalize(sun_position - world_position);
    vec3 view_dir = normalize(camera_position - world_position);
    float ndl = dot(normal, light_dir);
    float lambert = max(ndl, 0.0);
    float physical_softness = clamp(terminator_softness, 0.045, 0.145);
    float daylight = smoothstep(-physical_softness, physical_softness, ndl);
    float twilight = smoothstep(-0.34, 0.12, ndl);
    float solar_display = clamp(pow(max(solar_irradiance, 0.00085), 0.31), 0.07, 1.76);

    float category = round(texcoord.x);
    if (show_shap7_regions != 0) {
        vec3 tint = vec3(0.35);
        if (category > 0.0) {
            float hue = category * 0.61803399;
            vec3 rgb = clamp(abs(fract(hue + vec3(0.0, 0.666667, 0.333333)) * 6.0 - 3.0) - 1.0, 0.0, 1.0);
            tint = mix(vec3(0.26), rgb * 0.82, 0.82);
        }
        fragColor = vec4(tint * (0.45 + 0.55 * max(dot(normal, view_dir), 0.0)), 1.0);
        return;
    }

    vec2 albedo_uv = texcoord;
    if (spherical_albedo != 0) {
        // Panda's Y-up left-handed coordinates put east along +Z for this model.
        vec3 direction = normalize(local_position);
        albedo_uv = vec2(0.5 + atan(direction.z, direction.x) / 6.2831853,
                         0.5 + asin(clamp(direction.y, -1.0, 1.0)) / 3.1415927) + texture_offset;
    }
    vec2 dx = dFdx(albedo_uv);
    vec2 dy = dFdy(albedo_uv);
    if (spherical_albedo != 0) {
        // Adjacent fragments across the longitude seam are less than one turn apart.
        dx.x -= round(dx.x);
        dy.x -= round(dy.x);
    }
    vec4 sampled_albedo;
    if (weather_mode == 1) {
        sampled_albedo = advected_clouds(p3d_Texture0, albedo_uv, 1.0);
    } else {
        sampled_albedo = textureGrad(p3d_Texture0, albedo_uv, dx, dy);
    }
    if (sampled_albedo.a < 0.04) {
        discard;
    }
    vec3 albedo = sampled_albedo.rgb;
    float phase_gain = 1.0;
    if (nucleus_photometry.x > 0.0) {
        // Calibrate a Lambert-equivalent surface against the observed disk
        // brightness. Remove the Lambert phase term already in the lighting.
        float phase = min(acos(clamp(dot(light_dir, view_dir), -1.0, 1.0)), radians(110.0));
        float angle = degrees(phase);
        float breakpoint = nucleus_photometry.w;
        float delta_mag = nucleus_photometry.y * min(angle, breakpoint)
                        + nucleus_photometry.z * max(angle - breakpoint, 0.0);
        float lambert_phase = (sin(phase) + (3.14159265 - phase) * cos(phase)) / 3.14159265;
        phase_gain = pow(10.0, -0.4 * delta_mag) / max(lambert_phase, 0.01);
        // SHAP7 IDs are packed as ID + 1; 0 denotes no reliable match.
        // OSIRIS regional normal-albedo contrast, applied to the VIRTIS baseline.
        float regional_gain = 1.0;
        if (category == 9.0) {
            regional_gain = 1.16; // Hapi, SHAP7 ID 8
        } else if (category == 3.0 || category == 7.0) {
            regional_gain = 0.91; // Apis (ID 2) and Seth (ID 6), midpoint of the reported 8–10% decrease
        }
        albedo *= pow(1.5 * nucleus_photometry.x * regional_gain, 1.0 / 2.2);
    }
    float luminance = dot(albedo, vec3(0.299, 0.587, 0.114));
    albedo = mix(vec3(luminance), albedo, color_saturation);
    if (weather_mode == 2) {
        float latitude = (texcoord.y - 0.5) * 180.0;
        float tropical_belt = exp(-pow((latitude - 10.0) / 21.0, 2.0));
        float polar_hood = smoothstep(48.0, 77.0, abs(latitude)) * 0.40;
        vec2 weather = advected_clouds(weather_patterns, texcoord, 1.0).rg;
        float ice = smoothstep(0.30, 0.71, weather.r) * (tropical_belt * mars_season.x + polar_hood);
        float dust = smoothstep(0.26, 0.66, weather.g) * mars_season.y;
        albedo = mix(albedo, vec3(0.93, 0.56, 0.28), dust * 0.40);
        albedo = mix(albedo, vec3(0.78, 0.86, 0.96), ice * 0.67);
    }

    float terrain_light = terrain_sun_visibility(local_position, lambert);
    daylight *= terrain_light;
    twilight *= terrain_light;
    float ring_light = 1.0;
    if (ring_shadow_range.y > 0.0) {
        // Globe scale is uniform. Transform the solar ray to its equatorial plane.
        vec3 ray = normalize(transpose(mat3(p3d_ModelMatrix)) * light_dir);
        float safe_y = (ray.y < 0.0 ? -1.0 : 1.0) * max(abs(ray.y), 0.0001);
        vec2 crossing = local_position.xz - ray.xz * (local_position.y / safe_y);
        float u = (length(crossing) - ring_shadow_range.x) / (ring_shadow_range.y - ring_shadow_range.x);
        // Sample before fragment-dependent branches so the mip gradients remain defined.
        float opacity = texture(ring_shadow_profile, vec2(u, 0.5)).a;
        if (lambert > 0.0 && abs(ray.y) > 0.0001 && local_position.y * ray.y < 0.0 && u > 0.0 && u < 1.0) {
            ring_light = pow(max(1.0 - opacity, 0.001), 1.0 / max(abs(ray.y), 0.12));
        }
    }
    vec3 half_dir = normalize(light_dir + view_dir);
    float specular_peak = pow(max(dot(normal, half_dir), 0.0), 96.0) * specular_strength;
    float rim = pow(1.0 - max(dot(normal, view_dir), 0.0), 2.35);
    vec3 color;
    if (photometric_scale != 0) {
        float visibility = solar_visibility(world_position, sun_position - world_position);
        vec3 surface = pow(max(albedo, vec3(0.0)), vec3(2.2)) * lambert;
        vec3 scattering = atmosphere_color * rim * atmosphere_strength * daylight * 0.24;
        float reflection = specular_peak * lambert;
        color = (surface + scattering + vec3(reflection)) * solar_irradiance * visibility * ring_light * phase_gain * terrain_light;
    } else {
        float light_root = sqrt(solar_display);
        vec3 day_color = albedo * (0.024 + solar_display * (0.18 + 0.88 * lambert) * mix(0.10, 1.0, ring_light));
        vec3 night_color = albedo * (0.026 + ambient_light * 0.55 + 0.020 * light_root);
        color = mix(night_color, day_color, daylight);
        color += albedo * twilight * (1.0 - daylight) * 0.10 * light_root;
        float specular = specular_peak * daylight * solar_display;
        float limb_light = 0.22 + 0.78 * smoothstep(-0.20, 0.18, ndl);
        vec3 atmosphere = atmosphere_color * rim * atmosphere_strength * limb_light * light_root;
        color = (color + atmosphere + vec3(specular)) * pow(phase_gain, 1.0 / 2.2);
    }
    if (arrokoth_photometry != 0) {
        // Hofgartner et al. (2021), Table 1 and section 3, LORRI band.
        const float angles[6] = float[6](0.0, 11.8, 12.0, 13.0, 15.7, 32.6);
        const float factors[6] = float[6](0.456, 0.109, 0.111, 0.105, 0.098, 0.057);
        float angle = degrees(acos(clamp(dot(light_dir, view_dir), -1.0, 1.0)));
        float phase = factors[0];
        for (int i = 0; i < 5; ++i) {
            float t = clamp((angle - angles[i]) / (angles[i + 1] - angles[i]), 0.0, 1.0);
            phase += t * (factors[i + 1] - factors[i]);
        }
        float emission = max(dot(normal, view_dir), 0.0);
        float radiance = 0.97 * phase * lambert / max(lambert + emission, 1e-5) + 0.03 * lambert;
        float illumination = photometric_scale != 0 ? solar_irradiance : solar_display;
        color = vec3(radiance * illumination * terrain_light);
    }
    color = vec3(1.0) - exp(-color * (1.04 * observation_exposure));
    if (photometric_scale != 0) {
        color = pow(color, vec3(1.0 / 2.2));
    }
    fragColor = vec4(color * p3d_ColorScale.rgb, sampled_albedo.a * p3d_ColorScale.a);
}
""",
        )

    def create_saturn_ring_shader(self) -> Any:
        return self.Shader(
            name="saturn_ring_shader",
            language=self.Shader.GLSL,
            vertex="""
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 ring_uv;
out vec3 world_position;
out vec3 planet_center;
out vec3 ring_normal;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    ring_uv = p3d_MultiTexCoord0;
    world_position = (p3d_ModelMatrix * p3d_Vertex).xyz;
    planet_center = p3d_ModelMatrix[3].xyz;
    ring_normal = normalize(mat3(p3d_ModelMatrix) * vec3(0.0, 1.0, 0.0));
}
""",
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform vec3 sun_position;
uniform vec3 camera_position;
uniform float planet_radius;
uniform float polar_ratio;
uniform float solar_irradiance;
uniform int photometric_scale;
uniform float observation_exposure;
uniform float optical_depth;
uniform vec2 ring_gap_edges;
uniform vec3 ring_albedo;
in vec2 ring_uv;
in vec3 world_position;
in vec3 planet_center;
in vec3 ring_normal;
out vec4 fragColor;

void main() {
    vec4 profile = texture(p3d_Texture0, ring_uv);
    vec3 light = normalize(sun_position - planet_center);
    vec3 view = normalize(camera_position - world_position);
    vec3 normal = normalize(ring_normal);
    float sun_angle = dot(normal, light);
    float view_angle = dot(normal, view);

    // Intersect the ray toward the Sun with the oblate globe.
    vec3 point = (world_position - planet_center) / planet_radius;
    vec3 ray = normalize(light + normal * sun_angle * (1.0 / polar_ratio - 1.0));
    float nearest = max(0.0, -dot(point, ray));
    float clear = smoothstep(0.985, 1.015, length(point + nearest * ray));

    float lighting = 0.60 + 0.38 * sqrt(abs(sun_angle));
    if (sun_angle * view_angle < 0.0) {
        lighting *= 0.82 - 0.16 * profile.a;
    }
    // Screen-space integration keeps narrow gaps from flickering at a distance.
    float r = length(point);
    float half_pixel = max(0.5 * fwidth(r), 0.000001);
    float coverage = clamp((min(ring_gap_edges.y, r + half_pixel) - max(ring_gap_edges.x, r - half_pixel))
                           / (2.0 * half_pixel), 0.0, 1.0);
    profile.a *= 1.0 - coverage;
    float alpha = 1.0 - pow(max(1.0 - profile.a, 0.001), 1.0 / max(abs(view_angle), 0.26));
    if (optical_depth > 0.0) {
        float path_depth = optical_depth / max(abs(view_angle), 0.035);
        alpha = 1.0 - exp(-path_depth);
        if (photometric_scale == 0) {
            fragColor = vec4(vec3(0.46, 0.49, 0.54) * lighting, alpha * clear);
            return;
        }
        vec3 reflected = ring_albedo * (solar_irradiance * observation_exposure) * abs(sun_angle) * clear;
        fragColor = vec4(pow(1.0 - exp(-reflected), vec3(1.0 / 2.2)), alpha);
        return;
    }
    if (photometric_scale != 0) {
        vec3 linear_color = pow(profile.rgb, vec3(2.2)) * (solar_irradiance * observation_exposure) * abs(sun_angle) * clear;
        fragColor = vec4(pow(1.0 - exp(-linear_color), vec3(1.0 / 2.2)), alpha);
        return;
    }
    fragColor = vec4(profile.rgb * lighting * mix(0.10, 1.0, clear), alpha);
}
""",
        )

    def create_sun_shader(self) -> Any:
        return self.Shader(
            name="sun_photosphere_shader",
            language=self.Shader.GLSL,
            vertex="""
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;

in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
in vec3 p3d_Normal;

out vec2 texcoord;
out vec3 world_normal;
out vec3 world_position;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    texcoord = p3d_MultiTexCoord0;
    world_normal = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
    world_position = (p3d_ModelMatrix * p3d_Vertex).xyz;
}
""",
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform vec3 camera_position;
uniform float sun_time;
uniform float granule_age;

in vec2 texcoord;
in vec3 world_normal;
in vec3 world_position;

out vec4 fragColor;

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash(i);
    float b = hash(i + vec2(1.0, 0.0));
    float c = hash(i + vec2(0.0, 1.0));
    float d = hash(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void main() {
    vec3 normal = normalize(world_normal);
    vec3 view_dir = normalize(camera_position - world_position);
    float limb = max(dot(normal, view_dir), 0.0);

    float sin_latitude = sin((texcoord.y - 0.5) * 3.14159265);
    float rotation_days = 25.0 + 10.0 * sin_latitude * sin_latitude;
    float drift = sun_time * (1.0 / rotation_days - 1.0 / 25.38);
    vec2 source_uv = vec2(texcoord.x - drift, texcoord.y);
    float intensity = dot(texture(p3d_Texture0, source_uv).rgb, vec3(0.299, 0.587, 0.114));

    vec2 cells = source_uv * vec2(2500.0, 1250.0);
    float detail = 1.0 - smoothstep(0.6, 1.4, max(fwidth(cells.x), fwidth(cells.y)));
    float age = floor(granule_age);
    float next_age = mod(age + 1.0, 2048.0);
    float granulation = mix(noise(cells + vec2(age * 19.0, age * 27.0)),
                            noise(cells + vec2(next_age * 19.0, next_age * 27.0)),
                            smoothstep(0.0, 1.0, fract(granule_age)));
    intensity *= 1.0 + detail * (granulation - 0.5) * 0.16;

    float limb_darkening = 0.44 + 0.56 * pow(limb, 0.65);
    vec3 color = vec3(1.00, 0.968, 0.90) * intensity * limb_darkening;
    fragColor = vec4(clamp(color * 1.24, 0.0, 1.0) * p3d_ColorScale.rgb, 1.0);
}
""",
        )

    def configure_terrain_shadow_inputs(self, entity: Any) -> None:
        from panda3d.core import Mat4

        entity.set_shader_input("terrain_shadow_enabled", 0)
        entity.set_shader_input("terrain_shadow_min_bias", 0.00012)
        entity.set_shader_input("terrain_shadow_projection", Mat4.identMat())
        entity.set_shader_input("terrain_shadow_depth", self.weather_patterns)

    def configure_earth_material(self, entity: Any) -> None:
        self.configure_terrain_shadow_inputs(entity)
        night_texture = self.textures.get("earth_night") or self.textures.get("earth")
        cloud_texture = self.textures.get("earth_clouds") or self.textures.get("earth")
        if night_texture:
            entity.set_shader_input("night_texture", night_texture)
        if cloud_texture:
            entity.set_shader_input("cloud_texture", cloud_texture)
        entity.set_shader_input("cloud_strength", 0.82 if self.textures.get("earth_clouds") else 0.0)
        entity.set_shader_input("atmosphere_strength", 0.92)
        entity.set_shader_input("wind_profile", self.wind_profiles["earth"])
        entity.set_shader_input("cloud_clock", CIRCULATIONS["earth"].clock(0.0))
        entity.set_shader_input("solar_irradiance", 1.0)

    def configure_planet_material(self, entity: Any, key: str, *, spherical_albedo: bool = False) -> None:
        settings = PLANET_MATERIALS.get(
            "67p" if key in COMET_PHOTOMETRY else key,
            {"atmosphere": (185, 198, 220), "atmosphere_strength": 0.03, "ambient": 0.025, "terminator": 0.050, "saturation": 0.92},
        )
        atmosphere = settings["atmosphere"]
        entity.set_shader_input("texture_scale", (1.0, 1.0))
        entity.set_shader_input("texture_offset", (0.0, 0.0))
        entity.set_shader_input("spherical_albedo", int(spherical_albedo))
        entity.set_shader_input("show_shap7_regions", 0)
        self.configure_terrain_shadow_inputs(entity)
        entity.set_shader_input("nucleus_photometry", COMET_PHOTOMETRY.get(key, (0., 0., 0., 0.)))
        entity.set_shader_input("arrokoth_photometry", int(key == "arrokoth"))
        entity.set_shader_input("wind_profile", self.wind_profiles.get(key, self.wind_profiles["still"]))
        entity.set_shader_input("cloud_clock", (0.0, 0.0, 0.0, 0.0))
        entity.set_shader_input("weather_mode", 2 if key == "mars" else int(key in CIRCULATIONS))
        entity.set_shader_input("weather_patterns", self.weather_patterns)
        entity.set_shader_input("mars_season", (0.0, 0.0))
        rings = self.textures.get("saturn_rings")
        entity.set_shader_input("ring_shadow_profile", rings if rings and key == "saturn" else self.weather_patterns)
        entity.set_shader_input("ring_shadow_range",
                                (66970 / 60268, 140230 / 60268) if rings and key == "saturn" else (0.0, 0.0))
        entity.set_shader_input(
            "atmosphere_color",
            self.Vec3(atmosphere[0] / 255.0, atmosphere[1] / 255.0, atmosphere[2] / 255.0),
        )
        entity.set_shader_input("atmosphere_strength", float(settings["atmosphere_strength"]))
        entity.set_shader_input("ambient_light", float(settings["ambient"]))
        entity.set_shader_input("terminator_softness", float(settings["terminator"]))
        entity.set_shader_input("specular_strength", float(settings.get("specular", 0.0)))
        entity.set_shader_input("color_saturation", float(settings["saturation"]))
        entity.set_shader_input("solar_irradiance", 1.0)
        self.lit_entities.append(entity)

    def configure_sun_material(self, entity: Any) -> None:
        entity.set_shader_input("sun_time", 0.0)
        entity.set_shader_input("granule_age", 0.0)

    def body_scale(self, body: BodySpec, radius: float) -> Any:
        diameter = radius * 2.0
        return (diameter, diameter, diameter)

    def set_mouse_locked(self, locked: bool) -> None:
        if self.mouse_is_locked() == locked:
            return
        self.skip_look_frame = True
        graphics_window = getattr(self, "graphics_window", None)
        if graphics_window is None:
            self.mouse.locked = locked
            return

        from panda3d.core import WindowProperties

        # Ursina's mouse.locked setter resubmits the startup window geometry.
        # Request only the cursor changes and keep Ursina's mouse tracking in sync.
        mode = WindowProperties.M_confined if locked else WindowProperties.M_absolute
        properties = WindowProperties()
        properties.set_mouse_mode(mode)
        properties.set_cursor_hidden(locked)
        graphics_window.request_properties(properties)
        self.window.set_mouse_mode(mode)
        self.window.set_cursor_hidden(locked)
        self.mouse._locked = locked
        self.mouse._locked_mouse_last_frame = True

    def mouse_is_locked(self) -> bool:
        try:
            return bool(self.mouse.locked)
        except AttributeError:
            return False

    def configure_window(self) -> None:
        from panda3d.core import OmniBoundingVolume
        from ursina import application

        self.graphics_window = application.base.win
        self.window.title = "Universe - Solar System"
        self.window.color = self.rgb(0, 0, 0)
        self.window.fps_counter.enabled = True
        self.window.entity_counter.enabled = False
        self.window.collider_counter.enabled = False
        self.window.exit_button.visible = False
        try:
            self.window.vsync = False
        except Exception:
            pass
        try:
            from panda3d.core import ClockObject

            clock = ClockObject.getGlobalClock()
            clock.setMode(ClockObject.MLimited)
            clock.setFrameRate(TARGET_FPS)
        except Exception:
            pass
        self.camera.clip_plane_far = 50000
        self.camera.clip_plane_near = 0.02
        self.camera.ui_lens.setFilmSize(self.window.aspect_ratio, 1.0)
        self.camera.ui_display_region.setClearDepthActive(True)
        try:
            # Frustum culling with float-safe bounds, FXAA and dynamic resolution.
            self.scene_pipeline = ScenePipeline(application.base, TARGET_FPS_FLOOR)
        except Exception:
            # Without the pipeline, Panda's own lens bounds can reject a body the
            # camera is sitting next to, so culling stays off as before.
            self.scene_pipeline = None
            application.base.cam.node().setCullBounds(OmniBoundingVolume())
            set_line_viewport(application.base.render, self.window.size)
        self.camera.fov = 68
        self.set_mouse_locked(False)

    def create_lighting(self) -> None:
        self.api["AmbientLight"](color=self.rgba(3, 4, 7, 255))

    def create_ecliptic_reference(self) -> None:
        for radius_au, alpha in ((1.0, 42), (2.8, 26), (5.2, 30), (9.6, 28), (19.2, 24), (30.1, 24)):
            vertices = []
            radius = radius_au * DISTANCE_UNITS_PER_AU
            for index in range(241):
                angle = math.tau * index / 240
                vertices.append(self.Vec3(math.cos(angle) * radius, 0, math.sin(angle) * radius))
            mesh = self.Mesh(vertices=vertices, mode="line", thickness=1)
            self.ecliptic_entities.append(smooth_line(
                self.Entity(
                    parent=self.orbit_frame,
                    model=mesh,
                    color=self.rgba(72, 88, 118, alpha),
                    shader=self.unlit_shader,
                ),
                self.orbit_line_width(1.0),
            ))

    def random_minor_orbit(self, rng: random.Random, index: int) -> tuple[float, float, float, float, float]:
        if index < len(MINOR_ORBIT_LABELS):
            preset = MINOR_ORBIT_PRESETS[MINOR_ORBIT_LABELS[index]]
            return (
                preset[0],
                preset[1],
                math.radians(preset[2]),
                math.radians(preset[3]),
                math.radians(preset[4]),
            )

        family = rng.random()
        if family < 0.48:
            semi_major_axis = rng.uniform(1.7, 4.4)
            eccentricity = rng.uniform(0.04, 0.28)
            inclination = math.radians(rng.uniform(-11.0, 11.0))
        elif family < 0.78:
            semi_major_axis = rng.uniform(0.9, 9.0)
            eccentricity = rng.uniform(0.20, 0.72)
            inclination = math.radians(rng.uniform(-28.0, 28.0))
        elif family < 0.93:
            semi_major_axis = rng.uniform(8.5, 33.0)
            eccentricity = rng.uniform(0.10, 0.55)
            inclination = math.radians(rng.uniform(-38.0, 38.0))
        else:
            semi_major_axis = rng.uniform(18.0, 70.0)
            eccentricity = rng.uniform(0.35, 0.78)
            inclination = math.radians(rng.uniform(-64.0, 64.0))

        longitude_node = rng.uniform(0.0, math.tau)
        argument_perihelion = rng.uniform(0.0, math.tau)
        return semi_major_axis, eccentricity, inclination, longitude_node, argument_perihelion

    def create_minor_orbit_network(self) -> None:
        rng = random.Random(7301)
        for index in range(MINOR_ORBIT_COUNT):
            a, e, inclination, node, perihelion = self.random_minor_orbit(rng, index)
            color_roll = rng.random()
            if color_roll < 0.18:
                line_color = self.rgba(202, 219, 246, 74)
            elif color_roll < 0.32:
                line_color = self.rgba(230, 212, 148, 80)
            else:
                line_color = self.rgba(132, 142, 158, 62)

            mesh = self.Mesh(
                vertices=[
                    self.au_to_scene_vec(point)
                    for point in conic_orbit_au(a, e, inclination, node, perihelion, np.linspace(0.0, math.tau, 360))
                ],
                mode="line",
                thickness=1,
            )
            self.orbit_entities.append(smooth_line(
                self.Entity(
                    parent=self.orbit_frame,
                    model=mesh,
                    color=line_color,
                    shader=self.unlit_shader,
                ),
                self.orbit_line_width(0.8),
            ))

            if index >= len(MINOR_ORBIT_LABELS):
                continue

            label_point = conic_orbit_au(a, e, inclination, node, perihelion, rng.uniform(0.0, math.tau))
            label_world_position = self.au_to_scene_vec(label_point)
            label = self.Text(
                text=MINOR_ORBIT_LABELS[index],
                parent=self.camera.ui,
                origin=(0, 0),
                position=(0, 0),
                scale=0.24,
                color=self.rgba(205, 214, 226, 182),
                background=True,
                always_on_top=True,
            )
            self.minor_orbit_labels.append(MinorOrbitLabel(label, 0.24, label_world_position))

    def create_bodies(self) -> None:
        for body in SOLAR_BODIES:
            radius = visual_radius_for_body(body)
            eyes_model_loaded = False
            dawn_texture = self.textures.get(f"{body.key}_dawn")
            dawn_surface = bool(dawn_texture is not None and load_radial_grid(body.key) is not None)
            terrain_model = (self.load_plate_terrain_model("eros", self.reference_radii.get("eros", (17.,))[0])
                             if body.key == "eros" else None)
            if body.key == "arrokoth" and body.key in self.ephemeris.orientations:
                terrain_model = self.load_plate_terrain_model(body.key, body.radius_km)
            if body.key in DART_BINARY_IDS:
                et = self.ephemeris.epoch(DART_OBSERVATION_EPOCH)
                if self.ephemeris.position(body.key, et) is None or self.ephemeris.orientation(body.key, et) is None:
                    continue
                terrain_model = self.load_plate_terrain_model(body.key, body.radius_km)
                if terrain_model is None:
                    continue
            if body.key in BODY_FIXED_ASTEROID_SOURCES:
                asset = MODEL_DIR / "asteroids" / body.key / f"{body.key}.obj"
                if not asset.is_file():
                    continue
                # The archived KY26 shape predates the revised diameter.
                source_radius = .0132125437 if body.key == "ky26" else body.radius_km
                terrain_model = self.load_asteroid_plate_lods(asset, source_radius)
            if body.key in BODY_FIXED_COMET_SOURCES:
                asset = MODEL_DIR / "comets" / f"{body.key}.obj"
                if not asset.is_file():
                    continue
                # The PDS Wild 2 OBJ uses metres; the other nuclei use kilometres.
                source_radius = body.radius_km * (1000 if body.key == "wild2" else 1)
                terrain_model = self.load_body_fixed_plate_model(asset, source_radius)
            if body.key == "67p":
                nucleus_radius = self.reference_radii[body.key][0]
                terrain_model = self.load_plate_terrain_model(body.key, nucleus_radius)
                nucleus = MODEL_DIR / "comets" / "67p.obj"
                if terrain_model is None and nucleus.is_file():
                    terrain_model = self.load_body_fixed_plate_model(nucleus, nucleus_radius)
            measured_surface = dawn_surface or terrain_model is not None
            observed_surface = None
            if not measured_surface:
                observed_surface = (self.load_ceres_surface() if body.key == "ceres"
                                    else self.load_pds_asteroid_surface(body.key))
            if body.key == "arrokoth" and not measured_surface:
                observed_surface = self.load_arrokoth_surface()
                if observed_surface is None:
                    continue
            if terrain_model is not None:
                texture = self.textures.get("eros_nearmsi") if body.key == "eros" else None
                if body.key == "ryugu":
                    texture = self.textures.get("ryugu_onc_albedo")
                if body.key == "arrokoth" or body.key in DART_BINARY_IDS:
                    from ursina import Texture

                    # The default cube texture contains face shading.
                    texture = Texture.new((1, 1), (.8, .8, .8))
                model, texture = terrain_model, texture or "white_cube"
            elif dawn_surface:
                model, texture = self.new_sphere_model(body.key), dawn_texture
            elif observed_surface:
                model, texture = observed_surface
            elif body.kind == "asteroid":
                model = self.load_eyes_asteroid_model(body.key)
                if model:
                    texture = self.load_eyes_asteroid_albedo_texture(body.key) or self.body_texture(body.key)
                    eyes_model_loaded = True
                else:
                    texture = self.body_texture(body.key)
                    if not texture:
                        continue
                    model = self.create_asteroid_rock_mesh(body.key, radius)
            else:
                texture = self.body_texture(body.key)
                model = self.new_sphere_model(body.key)
            if measured_surface:
                scale = radius
            else:
                scale = 1.0 if observed_surface or body.kind == "asteroid" else self.body_scale(body, radius)
            # A globe mesh extends one unit from its center. Match framing and
            # ring size to the rendered radius without rescaling the orbit view.
            display_radius = scale[0] if isinstance(scale, tuple) else radius
            shader = None
            if body.key == "earth":
                shader = self.earth_shader
            elif body.kind == "star":
                shader = self.sun_shader
            elif texture:
                shader = self.planet_shader

            entity = self.Entity(
                model=model,
                texture=texture,
                color=(self.rgba(255, 255, 255, 255)
                       if (texture or eyes_model_loaded) and (body.key not in BODY_FIXED_ASTEROID_SOURCES
                          or (body.key == "ryugu" and self.textures.get("ryugu_onc_albedo")))
                       else self.rgb(*body.color_rgb)),
                scale=scale,
                shader=shader,
                collider="sphere",
                double_sided=True,
            )
            entity.body_key = body.key
            entity.terrain_shadow_mesh = self.measured_shadow_mesh(model)
            if observed_surface and body.key in PDS_ASTEROID_MODELS:
                entity.terrain_shadow_mesh = self.imported_shadow_mesh(entity.model)
            if body.key == "67p":
                entity.has_shap7_regions = terrain_model is not None and terrain_model.hasPythonTag("shap7_regions")
                entity.show_shap7_regions = False
            entity.eyes_model_loaded = eyes_model_loaded
            entity.measured_surface = measured_surface
            if eyes_model_loaded:
                self.normalize_imported_model(entity, radius, self.eyes_asteroid_models[body.key].get("scale"))
                if texture:
                    self.apply_texture_to_model_tree(entity, texture)
            elif observed_surface:
                self.normalize_imported_model(entity, radius * ARROKOTH_BOUNDS_RATIO * .9 if body.key == "arrokoth" else radius)
                self.apply_texture_to_model_tree(entity, texture)

            label = self.Text(
                text=self.display_name_for_body(body),
                parent=self.camera.ui,
                origin=(0, 0),
                position=(0, 0),
                scale=0.42,
                color=(
                    self.rgba(214, 218, 224, 224)
                    if body.kind == "asteroid"
                    else self.rgba(235, 242, 255, 245)
                    if body.kind == "planet"
                    else self.rgba(220, 232, 255, 230)
                ),
                background=True,
                always_on_top=True,
            )

            runtime = BodyRuntime(body, entity, label, display_radius, np.zeros(3, dtype=float))
            runtime.map_radius = display_radius
            runtime.map_scale = self.Vec3(entity.scale)
            if body.key == "earth":
                self.configure_earth_material(entity)
            elif body.kind == "star":
                self.configure_sun_material(entity)
            elif body.kind != "star" and texture:
                self.configure_planet_material(
                    entity, "asteroid" if body.kind == "asteroid" and not dawn_surface
                    and not (body.key == "arrokoth" and measured_surface) else body.key,
                    spherical_albedo=terrain_model is not None or bool(observed_surface and body.key in PDS_ASTEROID_MODELS),
                )
                if body.key in DART_BINARY_IDS:
                    entity.set_shader_input("terrain_shadow_min_bias", 0.00035)

            if body.kind == "star":
                self.sun_light = self.api["PointLight"](
                    parent=entity,
                    color=self.rgba(255, 244, 214, 255),
                    shadows=False,
                )
                try:
                    self.sun_light._light.setAttenuation((0.25, 0.0, 0.000012))
                except Exception:
                    pass
                glow_texture = self.textures.get("sun_glow")
                if glow_texture:
                    runtime.glow_entity = self.Entity(
                        parent=self.scene,
                        model="quad",
                        texture=glow_texture,
                        position=entity.position,
                        scale=radius * 14.0,
                        color=self.rgba(255, 248, 231, 135),
                        shader=self.unlit_shader,
                        double_sided=True,
                    )
                    runtime.glow_entity.set_billboard_point_world()
            if body.ring or body.key in MEASURED_RING_BANDS:
                runtime.ring_entities = self.create_ring_entities(body, display_radius)

            self.body_runtime[body.key] = runtime
            if body.orbital_elements or body.simple_orbit:
                self.create_orbit_path(body)

        for moon in MOONS:
            radius = visual_radius_for_moon(moon)
            shape_path = MOON_MODEL_DIR / f"{moon.key}.glb"
            terrain = (self.load_plate_terrain_model(moon.key, self.reference_radii.get(moon.key, (moon.radius_km,))[0])
                       if moon.key in {"phobos", "deimos"} else None)
            cassini_path = shape_path.with_suffix(".obj")
            plate_path = None
            if terrain is None and cassini_path.is_file():
                radius_km = self.reference_radii.get(moon.key, (moon.radius_km,))[0]
                terrain = self.load_body_fixed_plate_model(cassini_path, radius_km)
                body_fixed_plate_bound(cassini_path)
                plate_path = cassini_path
            shape = self.load_model(shape_path.name, folder=shape_path.parent) if terrain is None and shape_path.is_file() else None
            imported_albedo = None
            albedo_name = NASA_MOON_MODEL_ALBEDO.get(moon.key)
            if shape is not None and albedo_name is not None:
                from ursina import Texture

                diffuse = shape.findTexture(albedo_name)
                if diffuse:
                    imported_albedo = Texture(diffuse, filtering="mipmap")
                else:
                    shape = None
            moon_texture = self.body_texture(moon.key) if shape is None else None
            if terrain is not None and moon.key == "phobos":
                moon_texture = self.textures.get("phobos_viking_8k") or moon_texture
            registered_map = self.textures.get(REGISTERED_MOON_MAPS.get(moon.key)) if shape is None else None
            if registered_map:
                moon_texture = registered_map
            observed_albedo = shape is not None or moon_texture is not None
            uniform_albedo = (moon.key in PLUTO_MOON_RADII or moon.key in {"larissa", "proteus"}
                              or terrain is not None) and not observed_albedo
            model = terrain or shape or self.new_sphere_model(moon.key)
            entity = self.Entity(
                model=model,
                texture="white_cube" if uniform_albedo else moon_texture,
                color=self.rgba(255, 255, 255, 255) if observed_albedo else self.rgb(*moon.color_rgb),
                scale=1.0 if shape is not None else radius * 2.0,
                shader=self.planet_shader if observed_albedo or uniform_albedo else None,
                double_sided=True,
            )
            entity.terrain_shadow_mesh = self.measured_shadow_mesh(model)
            entity.measured_surface = (
                terrain is not None or entity.terrain_shadow_mesh is not None or bool(registered_map)
            )
            if shape is not None:
                self.normalize_imported_model(entity, 1.0)
                entity.model.setScale(entity.scale)
                entity.scale = radius * 2.0
            if imported_albedo is not None:
                self.apply_texture_to_model_tree(entity, imported_albedo)
            if observed_albedo or uniform_albedo:
                self.configure_planet_material(entity, "asteroid" if terrain is not None else moon.key,
                                               spherical_albedo=terrain is not None or bool(registered_map))
                if registered_map or imported_albedo is not None:
                    entity.set_shader_input("atmosphere_strength", 0.)
                if terrain is not None and moon.key in {"phobos", "deimos"}:
                    entity.set_shader_input("texture_offset", (.5, 0.))
                if uniform_albedo:
                    entity.set_shader_input("atmosphere_strength", 0.)
            self.moon_runtime.append(MoonRuntime(moon, entity, radius, plate_path=plate_path))

    def create_ring_mesh(self, inner_radius: float, outer_radius: float, segments: int) -> Any:
        vertices = []
        triangles = []
        uvs = []
        for index in range(segments):
            angle = math.tau * index / segments
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)
            vertices.append(self.Vec3(cos_a * inner_radius, 0, sin_a * inner_radius))
            vertices.append(self.Vec3(cos_a * outer_radius, 0, sin_a * outer_radius))
            uvs.extend(((0.0, 0.5), (1.0, 0.5)))

        for index in range(segments):
            inner_a = index * 2
            outer_a = inner_a + 1
            inner_b = ((index + 1) % segments) * 2
            outer_b = inner_b + 1
            triangles.append((inner_a, outer_a, outer_b))
            triangles.append((inner_a, outer_b, inner_b))

        return self.Mesh(vertices=vertices, triangles=triangles, uvs=uvs, mode="triangle")

    def create_ring_entities(self, body: BodySpec, radius: float) -> list[Any]:
        bands = MEASURED_RING_BANDS.get(body.key)
        if bands is not None:
            equatorial, _, polar = self.reference_radii.get(body.key, (body.radius_km,) * 3)
            units_per_km = radius / equatorial
            rings = []
            for center, width, depth in bands:
                inner = (center - width / 2) * units_per_km
                outer = (center + width / 2) * units_per_km
                ring = self.Entity(
                    model=self.create_ring_mesh(inner, outer, segments=1024),
                    texture="white_cube",
                    shader=self.saturn_ring_shader,
                    double_sided=True,
                )
                ring.setTransparency(True)
                ring.setDepthWrite(False)
                ring.set_shader_input("planet_radius", radius)
                ring.set_shader_input("polar_ratio", polar / equatorial)
                ring.set_shader_input("ring_gap_edges", (0.0, 0.0))
                ring.set_shader_input("optical_depth", depth)
                ring.set_shader_input("ring_albedo", (0.018, 0.016, 0.015))
                self.lit_entities.append(ring)
                rings.append(ring)
            return rings
        if not body.ring:
            return []

        inner = radius * body.ring.inner_radius_multiple
        outer = radius * body.ring.outer_radius_multiple
        profile = self.textures.get("saturn_rings") if body.key == "saturn" else None
        if profile:
            from panda3d.core import SamplerState

            profile.filtering = "mipmap"
            profile._texture.setWrapU(SamplerState.WMClamp)
            ring = self.Entity(
                model=self.create_ring_mesh(inner, outer, segments=2048),
                texture=profile,
                shader=self.saturn_ring_shader,
                double_sided=True,
            )
            ring.setDepthWrite(False)
            equatorial, _, polar = self.reference_radii.get("saturn", (60268.0, 60268.0, 54364.0))
            ring.set_shader_input("planet_radius", radius)
            ring.set_shader_input("polar_ratio", polar / equatorial)
            # The texture already contains the Encke Gap. Resolve the narrower Keeler Gap in the shader.
            ring.set_shader_input("ring_gap_edges", (136487 / equatorial, 136522 / equatorial))
            ring.set_shader_input("optical_depth", 0.0)
            ring.set_shader_input("ring_albedo", (0.0, 0.0, 0.0))
            self.lit_entities.append(ring)
            return [ring]

        ring_entities = []
        base_r, base_g, base_b, base_a = body.ring.rgba
        band_count = 14
        width = (outer - inner) / band_count
        for index in range(band_count):
            band_inner = inner + width * index
            band_outer = band_inner + width * 0.72
            variation = 0.70 + 0.18 * math.sin(index * 1.7) + 0.12 * math.sin(index * 4.3)
            alpha = int(base_a * variation)
            color_shift = 18 * math.sin(index * 0.9)
            ring_entities.append(
                self.Entity(
                    model=self.create_ring_mesh(band_inner, band_outer, segments=384),
                    color=self.rgba(
                        max(0, min(255, int(base_r + color_shift))),
                        max(0, min(255, int(base_g + color_shift * 0.6))),
                        max(0, min(255, int(base_b + color_shift * 0.3))),
                        max(5, min(210, alpha)),
                    ),
                    shader=self.unlit_shader,
                    double_sided=True,
                )
            )
        return ring_entities

    def orbit_line_width(self, pixels: float) -> float:
        """Line width in window pixels, scaled so orbits keep their 1080p weight at 4K."""
        return pixels * self.window.size[1] / 1080

    def create_orbit_path(self, body: BodySpec) -> None:
        if body.orbital_elements:
            points = orbital_path_au(body.orbital_elements, self.start_jd, 420)
        elif body.simple_orbit:
            points = simple_orbit_path_au(body.simple_orbit, 420)
        else:
            return

        r, g, b, alpha = ORBIT_LINE_COLORS.get(
            body.key,
            (154, 152, 145, 112)
            if body.kind == "asteroid"
            else (118, 137, 168, 124 if body.kind == "planet" else 84),
        )
        mesh = self.Mesh(
            vertices=[self.au_to_scene_vec(point) for point in points],
            mode="line",
            thickness=1,
        )
        orbit = self.Entity(
            parent=self.orbit_frame,
            model=mesh,
            color=self.rgba(r, g, b, alpha),
            shader=self.unlit_shader,
        )
        smooth_line(orbit, self.orbit_line_width(1.6 if body.kind == "planet" else 1.0))
        self.orbit_entities.append(orbit)
        # This map guide uses a fixed orbital period around the initial epoch.
        if body.orbital_elements:
            years = body.orbital_elements.a**1.5
        else:
            years = body.simple_orbit.orbital_period_days / 365.25
        interval = min(years, 20.0) if body.simple_orbit and body.kind != "dwarf" else years
        epochs = self.start_et + np.linspace(-0.5, 0.5, 421) * (interval * 365.25 * SECONDS_PER_DAY)
        positions = [self.ephemeris.position(body.key, epoch) for epoch in epochs]
        if all(position is not None for position in positions):
            track = self.Mesh(
                vertices=[self.au_to_scene_vec(position[0]) for position in positions],
                mode="line",
                thickness=1,
            )
            self.calculated_orbits.append(smooth_line(
                self.Entity(parent=self.orbit_frame, model=track, color=orbit.color, shader=self.unlit_shader),
                self.orbit_line_width(1.6 if body.kind == "planet" else 1.0),
            ))

    def create_ui(self) -> None:
        self.title_text = self.Text(
            text="태양계",
            parent=self.camera.ui,
            origin=(-0.5, 0.5),
            position=(-0.86, 0.47),
            scale=1.05,
            color=self.rgba(231, 238, 255, 245),
        )
        self.info_text = self.Text(
            text="",
            parent=self.camera.ui,
            origin=(-0.5, 0.5),
            position=(-0.86, 0.405),
            scale=0.66,
            color=self.rgba(177, 205, 246, 225),
        )
        self.controls_text = self.Text(
            text="",
            parent=self.camera.ui,
            origin=(0, -0.5),
            position=(0, -0.475),
            scale=0.67,
            color=self.rgba(199, 217, 239, 240),
        )
        self.controls_background = self.Entity(
            parent=self.camera.ui, model="quad", position=(0, -0.466, 0.04),
            scale=(0.90, 0.064), color=self.rgba(9, 15, 26, 220),
        )
        self.reference_image = self.Entity(
            parent=self.camera.ui,
            model="quad",
            position=(0.68, 0.235),
            scale=(0.28, 0.28),
            color=self.rgba(255, 255, 255, 245),
            enabled=False,
        )
        self.reference_caption = self.Text(
            text="",
            parent=self.camera.ui,
            origin=(0, 0),
            position=(0.68, 0.065),
            scale=0.47,
            color=self.rgba(220, 232, 255, 230),
            background=True,
            enabled=False,
        )
        self.reticle = self.Text(
            text="+", parent=self.camera.ui, origin=(0, 0), scale=1.15,
            color=self.rgba(228, 239, 255, 185), enabled=False,
        )
        self.target_panel = self.Entity(parent=self.camera.ui, z=-2, enabled=False)
        self.Entity(
            parent=self.target_panel, model="quad", position=(0, 0, 0.1),
            scale=(0.74, 0.66), color=self.rgba(14, 22, 37, 250),
        )
        self.Text(
            parent=self.target_panel, text="천체 선택", origin=(-0.5, 0),
            position=(-0.32, 0.285), scale=1.12, color=self.rgb(230, 240, 255),
        )
        self.target_footer = self.Text(
            parent=self.target_panel, position=(0, -0.285), origin=(0, 0), scale=0.65,
            color=self.rgb(167, 191, 222),
        )
        self.target_category = 0
        self.target_page = 0
        self.target_tabs = []
        for index, name in enumerate(("태양계", "위성", "성운", "은하")):
            x = (index - 1.5) * .175
            self.target_tabs.append(self.Entity(parent=self.target_panel, model="quad", position=(x, .224, 0),
                                                scale=(.161, .038)))
            self.Text(parent=self.target_panel, text=name, position=(x, .224, -.02), origin=(0, 0),
                      scale=.71, color=self.rgb(223, 234, 251))
        nebulae = json.loads(NEBULA_FILE.read_text(encoding="utf-8"))["objects"] if NEBULA_FILE.is_file() else []
        self.target_entries = [
            [(self.display_name_for_body(runtime.spec), runtime) for runtime in self.body_runtime.values()],
            [(self.display_name_for_body(moon.spec), moon.spec.key) for moon in self.moon_runtime],
            [(NEBULA_NAMES_KO.get(entry["id"], entry["name"]), i) for i, entry in enumerate(nebulae)],
            [("우리은하 전체", "3"), ("우리은하 정면", "end"), ("은하 중심", "4"), ("국부 우주", "7")]
            if GALAXY_DATA_FILE.is_file() else [],
        ]
        if not GALAXY_DATA_FILE.is_file():
            self.target_entries[2] = []
        self.target_rows = []
        self.target_row_text = []
        for index in range(2 * TARGET_ROWS):
            column, row = divmod(index, TARGET_ROWS)
            x, y = (-0.175 if column == 0 else 0.175), 0.171 - row * TARGET_ROW_HEIGHT
            background = self.Entity(
                parent=self.target_panel, model="quad", position=(x, y, 0),
                scale=(0.325, 0.041), color=self.rgb(26, 40, 58),
            )
            label = self.Text(
                parent=self.target_panel, origin=(-0.5, 0), position=(x - 0.145, y, -0.02),
                scale=0.71,
                color=self.rgb(223, 234, 251),
            )
            shortcut = self.Text(
                    parent=self.target_panel, origin=(0.5, 0), position=(x + 0.145, y, -0.02),
                    scale=0.63, color=self.rgb(155, 186, 224),
                )
            self.target_rows.append(background)
            self.target_row_text.append((label, shortcut))
        self.refresh_target_panel()

    def au_to_scene_vec(self, position_au: np.ndarray) -> Any:
        return self.Vec3(
            float(position_au[0] * DISTANCE_UNITS_PER_AU),
            float(position_au[2] * DISTANCE_UNITS_PER_AU),
            float(position_au[1] * DISTANCE_UNITS_PER_AU),
        )

    def earth_rotation_y_for_sun(self, jd: float, earth_position_au: np.ndarray, axis_tilt_degrees: float) -> float:
        subsolar_longitude, subsolar_latitude = subsolar_point_degrees(jd)
        surface_vector = geographic_surface_vector(subsolar_latitude, subsolar_longitude)
        earth_position = self.au_to_scene_vec(earth_position_au)
        light_direction = vec_normalized(self.Vec3(0, 0, 0) - earth_position, self.Vec3)
        return rotation_y_for_solar_alignment(
            surface_vector,
            (light_direction.x, light_direction.y, light_direction.z),
            axis_tilt_degrees,
        )

    def current_selected_body(self) -> BodyRuntime | None:
        return self.inspect_runtime if self.camera_mode == "inspect" else None

    def set_physical_scale(self, enabled: bool) -> None:
        self.physical_scale = enabled
        if not enabled:
            self.probe_velocity = None
            self.probe_surface = None
        units_per_km = DISTANCE_UNITS_PER_AU / AU_KM
        for runtime in self.body_runtime.values():
            body = runtime.spec
            equatorial_radius = self.reference_radii.get(body.key, (body.radius_km,))[0]
            diameter = 2 * equatorial_radius
            if not getattr(runtime.entity, "measured_surface", False):
                diameter = ASTEROID_MODEL_DIAMETER_KM.get(body.key, diameter)
            runtime.visual_radius = diameter * 0.5 * units_per_km if enabled else runtime.map_radius
            ratio = runtime.visual_radius / runtime.map_radius
            runtime.entity.scale = runtime.map_scale * ratio
            for ring in runtime.ring_entities or ():
                ring.scale = ratio
                if ring in self.lit_entities:
                    ring.set_shader_input("planet_radius", runtime.visual_radius)
        for moon in self.moon_runtime:
            equatorial_radius = self.reference_radii.get(moon.spec.key, (moon.spec.radius_km,))[0]
            moon.visual_radius = equatorial_radius * units_per_km if enabled else visual_radius_for_moon(moon.spec) * 2
            moon.entity.scale = moon.visual_radius
        selected = self.current_selected_body()
        if selected is not None:
            if selected.spec.kind == "moon":
                selected.visual_radius = selected.entity.scale_x
            self.zoom_distance = self.inspect_distance_for(selected)
        self.apply_scene_visibility()

    def inspect_distance_for(self, runtime: BodyRuntime) -> float:
        radius = runtime.visual_radius
        if self.physical_scale:
            return radius * (3.1 * runtime.spec.ring.outer_radius_multiple if runtime.spec.ring else 3.8)
        if runtime.spec.kind in {"asteroid", "comet", "dwarf", "moon"}:
            return radius * 3.8
        if runtime.spec.ring:
            radius *= runtime.spec.ring.outer_radius_multiple
        return max(1.45, radius * 2.85 + 0.65)

    def inspect_min_distance_for(self, runtime: BodyRuntime) -> float:
        radius = runtime.visual_radius
        if self.physical_scale:
            return radius * (1.35 * runtime.spec.ring.outer_radius_multiple if runtime.spec.ring else 1.15)
        if runtime.spec.kind in {"asteroid", "comet", "dwarf", "moon"}:
            return radius * 1.45
        if runtime.spec.ring:
            radius *= runtime.spec.ring.outer_radius_multiple
        return max(0.8, radius * 1.35)

    def begin_camera_flight(self) -> None:
        if hasattr(self, "origin_au"):
            self.inspect_flight = (self.Vec3(self.camera.position), self.origin_au.copy(), self.camera.getQuat())
            self.inspect_flight_time = 0.0
            self.inspect_flight_duration = None

    def enter_inspect_mode(self, runtime: BodyRuntime) -> None:
        self.begin_camera_flight()
        if runtime.spec.key in DART_BINARY_IDS and runtime.position_source == DART_POSITION_UNAVAILABLE:
            self.set_sim_datetime(DART_OBSERVATION_EPOCH)
            self.update_body_positions()
        self.probe_velocity = None
        self.probe_surface = None
        if self.camera_mode == "free":
            self.inspect_return_flight = (
                self.Vec3(self.camera.position), self.camera.getQuat(), self.origin_au.copy()
            )
        elif self.camera_mode != "inspect":
            self.inspect_return_flight = None
        elif self.inspect_runtime is not runtime:
            self.hide_reference_image()
        self.inspect_runtime = runtime
        self.camera_mode = "inspect"
        self.set_mouse_locked(False)
        self.view_distance = self.inspect_distance_for(runtime)
        self.zoom_distance = self.view_distance
        self.inspect_yaw = 0.0
        self.inspect_pitch = 8.0
        self.inspect_drag.reset()
        sun = self.body_runtime.get("sun")
        if runtime.spec.kind == "star":
            self.inspect_yaw = -90.0
        elif sun:
            world_direction = (sun.entity.position - runtime.entity.position).normalized()
            local_direction = runtime.entity.getQuat(self.scene).conjugate().xform(world_direction)
            self.inspect_yaw = math.degrees(math.atan2(local_direction.x, -local_direction.z)) + 25.0
            latitude = math.degrees(math.asin(max(-1.0, min(1.0, local_direction.y))))
            pitch_offset = 24.0 if runtime.spec.ring else 10.0
            self.inspect_pitch = max(-75.0, min(75.0, latitude + pitch_offset))
        self.show_reference_image(runtime)
        self.apply_scene_visibility()
        self.update_camera(force=True)

    def return_to_system_view(self, *, animate=False, distance=SYSTEM_VIEW_DISTANCE) -> None:
        self.map_center = self.Vec3(0, 0, 0)
        self.map_distance = distance
        self.view_yaw = 0.0
        self.view_pitch = 56.0
        self.map_drag.reset()
        self.restore_map_view(animate=animate)

    def restore_map_view(self, *, animate=False) -> None:
        self.free_return_transition = None
        self.inspect_flight = None
        if animate or self.camera_mode in {"inspect", "free"}:
            self.begin_camera_flight()
        self.camera_mode = "orbit"
        self.inspect_runtime = None
        self.inspect_return_flight = None
        self.probe_velocity = None
        self.probe_surface = None
        if hasattr(self, "origin_au"):
            self.origin_au = np.zeros(3)
        self.set_mouse_locked(False)
        self.view_distance = self.zoom_distance = self.map_distance
        self.hide_reference_image()
        self.apply_scene_visibility()
        self.update_camera(force=True)

    def exit_inspection(self) -> None:
        previous_flight = self.inspect_return_flight
        if previous_flight is None:
            self.restore_map_view()
            return
        start = (self.Vec3(self.camera.position), self.camera.getQuat(), self.origin_au.copy())
        self.enter_free_camera(lock_mouse=False)
        self.free_return_transition = (start, previous_flight, 0.0)

    def toggle_target_panel(self) -> None:
        self.target_panel.enabled = not self.target_panel.enabled
        self.pointer_origin = None
        self.left_dragging = False
        self.target_pressed_index = None
        if self.target_panel.enabled:
            self.set_mouse_locked(False)
            self.flight_velocity = self.Vec3(0, 0, 0)
            selected = self.current_selected_body()
            if self.target_category == 0 and selected and selected.spec.key in self.body_runtime:
                self.target_index = list(self.body_runtime).index(selected.spec.key)
            self.refresh_target_panel()

    def target_page_entries(self):
        size = len(self.target_rows)
        start = self.target_page * size
        return self.target_entries[self.target_category][start:start + size]

    def refresh_target_panel(self):
        entries = self.target_page_entries()
        shortcuts = {name: key for key, name in PLANET_SHORTCUTS.items()} if self.target_category == 0 else {}
        for index, (background, (label, shortcut)) in enumerate(zip(self.target_rows, self.target_row_text)):
            background.enabled = label.enabled = shortcut.enabled = index < len(entries)
            if background.enabled:
                name, target = entries[index]
                label.text = name
                shortcut.text = shortcuts.get(target.spec.key, "") if shortcuts else ""
        for index, tab in enumerate(self.target_tabs):
            tab.color = self.rgb(51, 99, 145) if index == self.target_category else self.rgb(26, 40, 58)
        pages = self.target_page_count()
        self.target_footer.text = (f"{self.target_page + 1}/{pages} · Q/E 분류 · PgUp/PgDn 페이지 · Esc / Tab 닫기"
                                   if pages > 1 else "Q/E 분류 · 방향키 + Enter 선택 · Esc / Tab 닫기")
        self.highlight_target_row(min(self.target_index, max(0, len(entries) - 1)))

    def target_page_count(self):
        return max(1, math.ceil(len(self.target_entries[self.target_category]) / len(self.target_rows)))

    def activate_target_row(self, index):
        entries = self.target_page_entries()
        if not 0 <= index < len(entries):
            return
        _, target = entries[index]
        if self.target_category == 0:
            self.choose_target(target)
        elif self.target_category == 1:
            self.inspect_moon(next(moon for moon in self.moon_runtime if moon.spec.key == target))
        else:
            self.enter_galaxy((self.target_category, target))

    def highlight_target_row(self, index: int) -> None:
        self.target_index = index
        for row, background in enumerate(self.target_rows):
            background.color = self.rgb(51, 99, 145) if row == index else self.rgb(26, 40, 58)

    def target_row_at_pointer(self) -> int | None:
        for index, background in enumerate(self.target_rows):
            if background.enabled and (
                abs(self.mouse.x - background.x) <= background.scale_x / 2
                and abs(self.mouse.y - background.y) <= background.scale_y / 2
            ):
                return index
        return None

    def target_tab_at_pointer(self):
        for index, tab in enumerate(self.target_tabs):
            if abs(self.mouse.x - tab.x) <= tab.scale_x / 2 and abs(self.mouse.y - tab.y) <= tab.scale_y / 2:
                return index
        return None

    def choose_target(self, runtime: BodyRuntime) -> None:
        if self.target_panel.enabled:
            self.toggle_target_panel()
        self.enter_inspect_mode(runtime)

    def inspect_adjacent_target(self, step: int) -> None:
        selected = self.current_selected_body()
        if selected is None:
            return
        is_moon = selected.spec.kind == "moon"
        targets = self.moon_runtime if is_moon else tuple(self.body_runtime.values())
        index = next(index for index, target in enumerate(targets) if target.spec.key == selected.spec.key)
        target = targets[(index + step) % len(targets)]
        self.choose_target(self.moon_inspection_target(target) if is_moon else target)

    def inspect_next_moon(self) -> None:
        selected = self.current_selected_body()
        previous = next((i for i, moon in enumerate(self.moon_runtime)
                         if selected and selected.spec.key == moon.spec.key), -1)
        moon = self.moon_runtime[(previous + 1) % len(self.moon_runtime)]
        self.inspect_moon(moon)

    def inspect_moon(self, moon):
        self.choose_target(self.moon_inspection_target(moon))

    def moon_inspection_target(self, moon: MoonRuntime) -> BodyRuntime:
        spec = moon.spec
        body = BodySpec(spec.key, spec.name, "moon", spec.radius_km, spec.mass_kg,
                        spec.orbital_period_days, spec.color_rgb)
        position = moon.position_au if moon.position_au is not None else np.zeros(3)
        return BodyRuntime(body, moon.entity, None, moon.entity.scale_x, position)

    def handle_body_click(self) -> None:
        runtime = self.runtime_from_cursor()
        if runtime is None and self.mouse_is_locked():
            return
        if not runtime:
            runtime = self.runtime_from_entity(getattr(self.mouse, "hovered_entity", None))
        if not runtime:
            for hit in getattr(self.mouse, "collisions", []) or []:
                runtime = self.runtime_from_entity(getattr(hit, "entity", None))
                if runtime:
                    break
        if runtime:
            self.handle_runtime_click(runtime)

    def handle_runtime_click(self, runtime: BodyRuntime) -> None:
        if self.camera_mode == "inspect":
            return
        self.enter_inspect_mode(runtime)

    def runtime_from_entity(self, entity: Any) -> BodyRuntime | None:
        current = entity
        for _ in range(8):
            if current is None:
                return None
            body_key = getattr(current, "body_key", None)
            if body_key:
                runtime = self.body_runtime.get(body_key)
                if runtime:
                    return runtime
            current = getattr(current, "parent", None)
        return None

    def cursor_lens_position(self) -> tuple[float, float]:
        if self.mouse_is_locked():
            return 0.0, 0.0
        aspect = max(0.001, float(getattr(self.window, "aspect_ratio", 1.0) or 1.0))
        return (
            float(getattr(self.mouse, "x", 0.0)) * 2.0 / aspect,
            float(getattr(self.mouse, "y", 0.0)) * 2.0,
        )

    def world_to_ui_position(self, world_position: Any) -> tuple[Any, bool]:
        try:
            from panda3d.core import Point2
        except Exception:
            return self.Vec3(0, 0, 0), False

        lens = getattr(self.camera, "lens", None)
        if not lens:
            return self.Vec3(0, 0, 0), False

        screen_point = Point2()
        try:
            camera_point = self.camera.getRelativePoint(self.scene, world_position)
            projected = bool(lens.project(camera_point, screen_point))
        except Exception:
            return self.Vec3(0, 0, 0), False
        if not projected:
            return self.Vec3(0, 0, 0), False

        aspect = max(0.001, float(getattr(self.window, "aspect_ratio", 1.0) or 1.0))
        visible = -1.05 <= float(screen_point.x) <= 1.05 and -1.05 <= float(screen_point.y) <= 1.05
        return self.Vec3(float(screen_point.x) * aspect * 0.5, float(screen_point.y) * 0.5, 0), visible

    def pick_screen_radius_for(self, runtime: BodyRuntime | MoonRuntime, camera_distance: float) -> float:
        radius = runtime.entity.scale_x if isinstance(runtime, MoonRuntime) else runtime.visual_radius
        ring = getattr(runtime.spec, "ring", None)
        if ring:
            radius *= ring.outer_radius_multiple
        fov = max(1.0, float(getattr(self.camera, "fov", 68.0) or 68.0))
        projected = radius / max(camera_distance, 0.001) / max(math.tan(math.radians(fov * 0.5)), 0.001)
        return max(PICK_MIN_SCREEN_RADIUS, min(PICK_MAX_SCREEN_RADIUS, projected * 2.4))

    def runtime_from_cursor(self) -> BodyRuntime | None:
        try:
            from panda3d.core import Point2
        except Exception:
            return None

        lens = getattr(self.camera, "lens", None)
        if not lens:
            return None

        cursor_x, cursor_y = self.cursor_lens_position()
        best_runtime: BodyRuntime | MoonRuntime | None = None
        best_screen_distance = float("inf")

        for runtime in (*self.body_runtime.values(), *self.moon_runtime):
            if not getattr(runtime.entity, "enabled", True):
                continue
            screen_point = Point2()
            try:
                camera_point = self.camera.getRelativePoint(self.scene, runtime.entity.position)
                projected = bool(lens.project(camera_point, screen_point))
            except Exception:
                continue
            if not projected:
                continue

            dx = float(screen_point.x) - cursor_x
            dy = float(screen_point.y) - cursor_y
            screen_distance = math.sqrt(dx * dx + dy * dy)
            camera_distance = max(0.001, (runtime.entity.position - self.camera.position).length())
            pick_radius = self.pick_screen_radius_for(runtime, camera_distance)
            if screen_distance <= pick_radius:
                if screen_distance < best_screen_distance:
                    best_screen_distance = screen_distance
                    best_runtime = runtime

        if isinstance(best_runtime, MoonRuntime):
            return self.moon_inspection_target(best_runtime)
        if best_runtime or self.mouse_is_locked():
            return best_runtime
        for runtime in self.body_runtime.values():
            label = runtime.label
            if label.enabled and abs(self.mouse.y - label.y) <= 0.015:
                if abs(self.mouse.x - label.x) <= label.width * label.scale_x / 2 + 0.006:
                    return runtime
        return None

    def show_reference_image(self, runtime: BodyRuntime, *, texture_key: str | None = None) -> None:
        texture_key = texture_key or NASA_REFERENCE_TEXTURES.get(runtime.spec.key, f"{runtime.spec.key}_source")
        radar_view = runtime.spec.key == "venus" and self.venus_radar_visible
        if radar_view:
            texture_key = "venus_magellan"
        elif runtime.spec.key == "titan" and self.titan_surface_visible:
            texture_key = "titan_cassini_iss"
        texture = self.textures.get(texture_key)
        if not texture and texture_key == "cassini_pia14660":
            texture_key = REGISTERED_MOON_MAPS["rhea"]
            texture = self.textures.get(texture_key)
        if not texture and runtime.spec.key == "uranus":
            texture = self.textures.get("uranus_source")
        if not texture and runtime.spec.key not in {"ceres", "pluto"}:
            texture = self.textures.get(runtime.spec.key)
        if not texture:
            self.hide_reference_image()
            return

        caption = {
            "itokawa_hayabusa": "ISAS/JAXA · Hayabusa AMICA · 2005",
            "ryugu_hayabusa2": "ISAS/JAXA · Hayabusa2 ONC · 2018",
            "cassini_pia17207": "NASA/JPL-Caltech/SSI · Cassini · PIA17207",
            "cassini_pia21055": "NASA/JPL/SSI · Cassini · PIA21055",
            "cassini_pia09015": "NASA/JPL/SSI · Cassini · PIA09015",
            "cassini_pia07702": "NASA/JPL/SSI · Cassini · PIA07702",
            "cassini_pia12598": "NASA/JPL/SSI · Cassini · PIA12598",
            "cassini_pia12714": "NASA/JPL/SSI · Cassini · PIA12714",
            "cassini_pia21335": "NASA/JPL/SSI · Cassini · PIA21335",
            "rosetta_pia18419": "ESA/Rosetta/MPS for OSIRIS Team · PIA18419",
            "comet_pia05578": "NASA/JPL-Caltech · Stardust · 2004 · PIA05578",
            "comet_pia13624": "NASA/JPL-Caltech/UMD/Brown · EPOXI · 2010 · PIA13624",
            "comet_pia13860": "NASA/JPL-Caltech/Cornell · Stardust-NExT · 2011 · PIA13860",
            "arrokoth_mvic": "NASA/JHUAPL/SwRI · New Horizons MVIC · 2019",
            "didymos_draco": "NASA/JHUAPL · DART DRACO · 두 천체",
            "dimorphos_draco": "NASA/JHUAPL · DART DRACO · 디모르포스 전경",
            "hera_dimorphos_crater": "ESA · Hera AFC · 충돌 이후 · 2026년 12월 3일 공개",
            "cassini_pia18411": "NASA/JPL-Caltech/SSI · Cassini · PIA18411",
            "cassini_pia14660": "NASA/JPL-Caltech/SSI · Cassini · PIA14660",
            "cassini_pia07740": "NASA/JPL-Caltech/SSI · Cassini · PIA07740 · 색상 강조",
            "cassini_pia21056": "NASA/JPL-Caltech/SSI · Cassini · PIA21056",
            "cassini_pia21436": "NASA/JPL-Caltech/SSI · Cassini · PIA21436",
            "cassini_pia21449": "NASA/JPL-Caltech/SSI · Cassini · PIA21449",
            "phobos_hirise": "NASA/JPL · HiRISE · PIA10369",
            "deimos_hirise": "NASA/JPL · HiRISE · PIA11826",
            "titan_cassini_iss": "Cassini ISS · NASA/JPL-Caltech/Univ. Arizona · PIA22770 · 938 nm",
            "titan_cassini_visible": "NASA/JPL/SSI · Cassini · PIA06230",
            "venus_magellan": "Magellan 레이더 지도",
            "mercury_mdis": "MESSENGER MDIS 전역 모자이크",
            "neptune_voyager": "NASA/Caltech · Voyager 2 · 1989 · 색상 강조",
            "sun_hmi_source": "SDO/HMI 연속광 · 2026년 9월 13일",
            "bennu_ocams": "OSIRIS-REx OCAMS 전역 모자이크",
            "pluto_new_horizons": "New Horizons 색상 지도 · 남극 보간",
            "enceladus_cassini": "Cassini ISS · USGS 전역 모자이크",
            "dione_cassini_voyager": "Cassini/Voyager · USGS · 154 m/픽셀 원본",
            "tethys_cassini": "Cassini ISS · USGS · 293 m/픽셀 원본",
            "europa_galileo_voyager": "Galileo/Voyager SSI · USGS 표면 지도",
            "callisto_galileo_voyager": "Galileo/Voyager SSI · USGS 표면 지도",
            "rhea_cassini_voyager": "Cassini/Voyager · USGS 표면 지도",
            "iapetus_cassini_voyager": "Cassini/Voyager · USGS 표면 지도",
            "mimas_cassini_voyager": "NASA/JPL/SSI · Cassini/Voyager · PIA14926",
            "triton_voyager2": "Voyager 2 · USGS 색상 지도 · 미관측 영역 채움",
            "proteus_voyager": "NASA/JPL · Voyager 2 · PIA03149",
        }.get(texture_key, f"{self.display_name_for_body(runtime.spec)} NASA/JPL image")
        width = max(1.0, float(getattr(texture, "width", 1) or 1))
        height = max(1.0, float(getattr(texture, "height", 1) or 1))
        self.body_reference_key = texture_key
        self.display_reference_image(texture, caption, width / height)

    def display_reference_image(self, texture: Any, caption: str, aspect: float) -> None:
        self.reference_image.texture = texture
        self.reference_aspect = aspect
        self.reference_image.enabled = True
        self.reference_caption.text = caption
        self.reference_caption.enabled = True
        self.layout_reference_image()

    def layout_reference_image(self) -> None:
        if self.reference_image.enabled:
            aspect = self.reference_aspect
            expanded = getattr(self, "reference_expanded", False)
            window_aspect = self.window.aspect_ratio
            layout = aspect, expanded, window_aspect
            if layout == getattr(self, "reference_layout", None):
                return
            self.reference_layout = layout
            if expanded:
                height = min(.74, window_aspect * .84 / aspect)
                x, y = 0., 0.
                caption_y = -.5 * height - .04
            else:
                height = min(.26, .30 / aspect)
                x, y, caption_y = window_aspect * .5 - .18, .235, .065
            self.reference_image.scale = (height * aspect, height)
            self.reference_image.x = self.reference_caption.x = x
            self.reference_image.y = y
            self.reference_caption.y = caption_y

    def toggle_reference_size(self) -> None:
        if self.reference_image.enabled:
            self.reference_expanded = not getattr(self, "reference_expanded", False)
            self.layout_reference_image()

    def hide_reference_image(self) -> None:
        if self.venus_radar_visible:
            self.set_venus_radar_view(False)
        if self.titan_surface_visible:
            self.set_titan_surface_view(False)
        self.reference_image.enabled = False
        self.reference_caption.enabled = False
        self.reference_expanded = False

    def toggle_venus_radar(self) -> None:
        runtime = self.inspect_runtime
        radar = self.textures.get("venus_magellan")
        if self.camera_mode != "inspect" or runtime is None or runtime.spec.key != "venus" or not radar:
            return
        self.set_venus_radar_view(not self.venus_radar_visible)
        self.show_reference_image(runtime)

    def set_venus_radar_view(self, enabled: bool) -> None:
        self.venus_radar_visible = enabled
        venus = self.body_runtime["venus"].entity
        if enabled and self.venus_radar_model is None and load_radial_grid("venus") is not None:
            self.venus_cloud_model = venus.model
            self.venus_radar_model = self.new_sphere_model("venus_radar")
        if self.venus_radar_model is not None:
            venus.model = self.venus_radar_model if enabled else self.venus_cloud_model
            venus.terrain_shadow_mesh = self.measured_shadow_mesh(venus.model)
        venus.texture = self.textures["venus_magellan"] if enabled else self.body_texture("venus")
        venus.set_shader_input("weather_mode", int(not enabled))

    def show_flyby_view(self, selected: BodyRuntime, epoch: datetime, direction, *, range_km=None) -> None:
        if direction is not None and range_km is None:
            self.begin_camera_flight()
        self.set_sim_datetime(epoch)
        self.update_body_positions()
        if range_km is not None:
            # Keep the starting pose relative to the inspected body across the epoch change.
            self.begin_camera_flight()
            radius_km = self.reference_radii.get(selected.spec.key, (selected.spec.radius_km,))[0]
            scale = (DISTANCE_UNITS_PER_AU / AU_KM if self.physical_scale else selected.entity.scale_x / radius_km)
            self.zoom_distance = range_km * scale
            self.paused = True
        if direction is not None:
            x, y, z = direction
            world_direction = self.Vec3(x, z, y).normalized()
            local_direction = selected.entity.getQuat(self.scene).conjugate().xform(world_direction)
            self.inspect_yaw = math.degrees(math.atan2(local_direction.x, -local_direction.z))
            self.inspect_pitch = math.degrees(math.asin(max(-1.0, min(1.0, local_direction.y))))
            self.inspect_drag.reset()

    def set_titan_surface_view(self, enabled: bool) -> None:
        self.titan_surface_visible = enabled
        titan = next(runtime.entity for runtime in self.moon_runtime if runtime.spec.key == "titan")
        titan.texture = self.textures["titan_cassini_iss"] if enabled else self.body_texture("titan")
        titan.set_shader_input("spherical_albedo", int(enabled))
        titan.set_shader_input("atmosphere_strength", 0. if enabled else PLANET_MATERIALS["titan"]["atmosphere_strength"])

    def apply_scene_visibility(self) -> None:
        for runtime in self.body_runtime.values():
            available = runtime.position_source != DART_POSITION_UNAVAILABLE
            runtime.entity.enabled = available
            runtime.label.enabled = self.show_labels and available
            if runtime.glow_entity:
                runtime.glow_entity.enabled = not self.physical_scale
            if runtime.ring_entities:
                for ring_entity in runtime.ring_entities:
                    ring_entity.enabled = True

        inspected = self.inspect_runtime if self.camera_mode == "inspect" else None
        for moon in self.moon_runtime:
            moon.entity.enabled = self.show_moons or (inspected is not None and inspected.entity is moon.entity)
        for entity in self.orbit_entities + self.ecliptic_entities:
            entity.enabled = self.show_orbits and not self.physical_scale
        for entity in getattr(self, "calculated_orbits", ()):
            entity.enabled = self.show_orbits and self.physical_scale and self.camera_mode == "orbit"
        for minor_label in getattr(self, "minor_orbit_labels", []):
            minor_label.entity.enabled = self.show_labels and self.show_orbits and not self.physical_scale

    def update(self) -> None:
        # Ursina가 매 프레임 호출하는 업데이트 루프다.
        # 시뮬레이션 시간을 진행하고, 천체 위치/소행성/카메라/조명/라벨/UI를 같은 프레임 기준으로 갱신한다.
        real_dt = max(0.0, self.time.dt)
        dt = min(real_dt, 0.05)
        simulated_days_delta = 0.0
        if not self.paused:
            simulated_days_delta = (dt if self.probe_velocity is not None else real_dt) * self.time_scale
            self.sim_days += simulated_days_delta
        if self.galaxy is not None and self.galaxy.active:
            if getattr(self, "terrain_shadow", None) is not None:
                self.terrain_shadow.update(None)
            self.galaxy.update(dt)
            return

        probe_centers = self.probe_centers_km() if self.probe_velocity is not None and simulated_days_delta else None
        current_et = self.start_et + self.sim_days * SECONDS_PER_DAY
        elapsed_since_sample = abs(current_et - self.body_sample_et)
        if probe_centers is not None or elapsed_since_sample >= 0.032:
            self.update_body_positions(
                display_only=self.probe_velocity is None and self.probe_surface is None
            )
            selected = self.current_selected_body()
            if selected is not None and selected.position_source == DART_POSITION_UNAVAILABLE:
                self.exit_inspection()
        if probe_centers is not None:
            self.advance_probe(probe_centers, simulated_days_delta * SECONDS_PER_DAY)
        if self.camera_mode == "free" and self.free_return_transition is not None:
            self.update_free_return(dt)
        elif not self.target_panel.enabled and not self.galaxy_departure_pending:
            if self.camera_mode == "free":
                self.update_free_camera(dt)
            else:
                if self.camera_mode == "inspect":
                    self.update_inspect_controls(dt)
                else:
                    self.update_view_controls(dt)
                self.view_distance = ease_zoom(self.view_distance, self.zoom_distance, dt)
        if self.camera_mode != "free":
            if getattr(self, "inspect_flight", None):
                self.inspect_flight_time += dt
            self.update_camera()
        if self.galaxy_departure_pending and self.inspect_flight is None:
            self.galaxy_departure_pending = False
            self.open_galaxy()
            return
        self.update_physical_effects()
        self.update_labels()
        self.update_ui()

    def input(self, key: str) -> None:
        if self.galaxy_departure_pending:
            if key == "escape":
                self.galaxy_departure_pending = False
                self.galaxy_menu_target = None
                self.restore_galaxy_departure_view(animate=True)
            return
        if getattr(self, "galaxy", None) is not None and self.galaxy.active:
            if self.galaxy.search_panel.enabled:
                if key in {"escape", "tab"}:
                    self.galaxy.close_search()
                elif key == "enter":
                    self.galaxy.submit_search()
            elif key == "escape" and getattr(self, "reference_expanded", False):
                self.toggle_reference_size()
            elif self.galaxy.map_arrival is not None and key == "escape":
                self.galaxy.cancel_map_arrival()
            elif self.galaxy.observing and key == "escape":
                self.galaxy.close_observation()
            elif key == "escape" and self.galaxy.spatial.mode:
                self.galaxy.leave_spatial_view()
            elif key in {"1", "escape"}:
                self.galaxy.return_to_solar_system()
            else:
                self.galaxy.input(key)
            return
        if key == "b" and GALAXY_DATA_FILE.is_file():
            self.enter_galaxy()
        elif key == "tab":
            self.toggle_target_panel()
        elif key == "1":
            if self.target_panel.enabled:
                self.toggle_target_panel()
            self.return_to_system_view(animate=True)
        elif self.target_panel.enabled and key not in PLANET_SHORTCUTS:
            self.handle_target_panel_input(key)
        elif key in PLANET_SHORTCUTS:
            self.choose_target(self.body_runtime[PLANET_SHORTCUTS[key]])
        elif key == "k":
            if self.camera_mode != "free":
                self.begin_camera_flight()
            self.set_physical_scale(not self.physical_scale)
            self.update_body_positions()
            if self.camera_mode != "free":
                self.update_camera(force=True)
        elif key == "j":
            self.toggle_probe_orbit()
        elif key in {"scroll up", "scroll down"}:
            self.adjust_zoom_or_speed(key == "scroll up")
        elif key in {"left mouse down", "left mouse up"}:
            self.handle_pointer_input(key)
        elif key == "right mouse down" and self.camera_mode == "free":
            self.set_mouse_locked(True)
        elif key == "c":
            self.toggle_camera_mode()
        elif key == "y":
            selected = self.current_selected_body()
            if selected and getattr(selected.entity, "has_shap7_regions", False):
                entity = selected.entity
                entity.show_shap7_regions = not entity.show_shap7_regions
                entity.set_shader_input("show_shap7_regions", int(entity.show_shap7_regions))
        elif key == "v":
            selected = self.current_selected_body()
            if selected and selected.spec.key in DART_BINARY_IDS and self.textures.get("hera_dimorphos_crater"):
                showing_hera = getattr(self, "body_reference_key", None) == "hera_dimorphos_crater"
                self.show_reference_image(selected, texture_key=None if showing_hera else "hera_dimorphos_crater")
            elif selected and selected.spec.key == "67p":
                mission_epoch = datetime(2015, 8, 13, tzinfo=timezone.utc)
                if self.ephemeris.orientation("67p", self.ephemeris.epoch(mission_epoch)) is not None:
                    self.set_sim_datetime(mission_epoch)
                    self.update_body_positions()
            elif selected and selected.spec.key in self.ephemeris.comet_encounter_attitudes:
                key = selected.spec.key
                self.show_flyby_view(selected, COMET_FLYBY_TIMES[key], COMET_FLYBY_DIRECTIONS.get(key))
            elif selected and selected.spec.key == "arrokoth" and selected.entity.measured_surface:
                self.show_flyby_view(selected, ARROKOTH_MVIC_EPOCH, ARROKOTH_MVIC_DIRECTION)
            elif selected and selected.spec.key == "rhea":
                self.show_flyby_view(selected, RHEA_R4_EPOCH, RHEA_R4_OBSERVER_KM,
                                     range_km=math.hypot(*RHEA_R4_OBSERVER_KM))
            elif selected and selected.spec.key == "hyperion":
                self.show_flyby_view(selected, HYPERION_H1_EPOCH, HYPERION_H1_OBSERVER_KM,
                                     range_km=math.hypot(*HYPERION_H1_OBSERVER_KM))
            elif selected and selected.spec.key == "titan" and self.textures.get("titan_cassini_iss"):
                self.set_titan_surface_view(not self.titan_surface_visible)
                self.show_reference_image(selected)
            else:
                self.toggle_venus_radar()
        elif key == "g":
            self.toggle_weather_speed()
        elif key == "escape":
            if self.camera_mode == "inspect":
                self.exit_inspection()
            elif self.mouse_is_locked():
                self.set_mouse_locked(False)
            else:
                self.restore_map_view()
        elif key == "f":
            self.focus_pointed_body()
        elif key == "r":
            if self.camera_mode == "free":
                start = (self.Vec3(self.camera.position), self.camera.getQuat(), self.origin_au.copy())
                destination = self.free_return_transition[1] if self.free_return_transition else start
                position, rotation, origin = destination
                heading = rotation.xform(self.Vec3(0, 0, 1))
                self.free_return_transition = (start, (position, level_orientation(heading), origin), 0.0)
            elif self.inspect_runtime:
                self.enter_inspect_mode(self.inspect_runtime)
            else:
                self.return_to_system_view(animate=True)
        elif key == "o":
            self.show_orbits = not self.show_orbits
            self.apply_scene_visibility()
        elif key == "l":
            self.show_labels = not self.show_labels
            self.apply_scene_visibility()
        elif key == "h" and self.camera_mode == "orbit":
            self.solar_sky.point_to_next_nebula()
        elif key in {"page up", "page down"} and self.camera_mode == "inspect":
            self.inspect_adjacent_target(1 if key == "page down" else -1)
        elif key == "u":
            self.inspect_next_moon()
        elif key == "m":
            self.show_moons = not self.show_moons
            self.apply_scene_visibility()
        elif key == "p" or (key == "space" and self.camera_mode != "free"):
            self.paused = not self.paused
        elif key == "t":
            self.sync_to_real_time()
            selected = self.current_selected_body()
            if selected and selected.spec.key in DART_BINARY_IDS and self.start_et >= self.dart_impact_et:
                self.exit_inspection()
        elif key == "[":
            self.set_time_multiplier(self.time_multiplier() * 0.5)
        elif key == "]":
            self.set_time_multiplier(self.time_multiplier() * 2.0)

    def enter_galaxy(self, target=None) -> None:
        if self.target_panel.enabled:
            self.toggle_target_panel()
        distance = self.view_distance if self.camera_mode == "orbit" else self.map_distance
        self.galaxy_return_view = (self.Vec3(self.map_center), distance, self.view_yaw,
                                   self.view_pitch, self.map_drag.rotation)
        self.return_to_system_view(animate=True, distance=GALAXY_HANDOFF_AU * DISTANCE_UNITS_PER_AU)
        self.galaxy_departure_pending = True
        self.galaxy_menu_target = target

    def restore_galaxy_departure_view(self, *, animate=False) -> None:
        saved = self.galaxy_return_view
        self.galaxy_return_view = None
        if saved is None:
            self.return_to_system_view(animate=animate)
            return
        self.map_center, self.map_distance, self.view_yaw, self.view_pitch, self.map_drag.rotation = saved
        self.restore_map_view(animate=animate)

    def open_galaxy(self) -> None:
        from panda3d.core import CS_yup_left, Quat, Vec3, look_at

        self.solar_handoff_pose = (
            self.Vec3(self.camera.position), self.origin_au.copy(), self.camera.getQuat(),
        )
        self.camera.scale = 1.0
        heliocentric_au = self.origin_au[[0, 2, 1]] + np.asarray(tuple(self.camera.position)) / DISTANCE_UNITS_PER_AU
        position = SOLAR_TO_GALAXY_AXES @ heliocentric_au / AU_PER_PC
        forward = SOLAR_TO_GALAXY_AXES @ np.asarray(tuple(self.camera.forward))
        up = SOLAR_TO_GALAXY_AXES @ np.asarray(tuple(self.camera.up))
        orientation = Quat()
        look_at(orientation, Vec3(*forward), Vec3(*up), CS_yup_left)
        if self.galaxy is None:
            self.galaxy = GalaxyView(self)
        self.hidden_solar_nodes = [
            node for node in self.scene.getChildren()
            if node not in (self.camera, self.galaxy.root) and not node.isHidden()
        ]
        for node in self.hidden_solar_nodes:
            node.hide()
        for overlay in (self.title_text, self.info_text, self.controls_text, self.controls_background, self.reticle):
            overlay.enabled = False
        for runtime in self.body_runtime.values():
            runtime.label.enabled = False
        for entry in self.minor_orbit_labels:
            entry.entity.enabled = False
        overview = "3"
        selection = self.galaxy_menu_target
        if selection == (3, "end"):
            overview = "end"
            self.galaxy_menu_target = None
        self.galaxy.start((position, orientation), overview)

    def finish_galaxy_menu_arrival(self):
        selection = getattr(self, "galaxy_menu_target", None)
        self.galaxy_menu_target = None
        if selection is not None:
            category, target = selection
            if category == 2:
                self.galaxy.select_nebula(target, observe=True)
            elif target != "3":
                self.galaxy.input(target)

    def leave_galaxy(self) -> None:
        self.galaxy_menu_target = None
        self.galaxy.stop()
        for node in self.hidden_solar_nodes:
            node.show()
        self.hidden_solar_nodes.clear()
        for overlay in (self.title_text, self.info_text, self.controls_text, self.controls_background):
            overlay.enabled = True
        self.restore_galaxy_departure_view()
        self.inspect_flight = self.solar_handoff_pose
        self.inspect_flight_time = 0.0
        self.inspect_flight_duration = None
        self.update_camera()
        self.update_physical_effects()
        self.update_labels()
        self.update_ui()

    def handle_target_panel_input(self, key: str) -> None:
        count = len(self.target_page_entries())
        if key == "escape":
            self.toggle_target_panel()
        elif key in {"q", "e"}:
            self.select_target_category((self.target_category + (1 if key == "e" else -1)) % len(self.target_tabs))
        elif key in {"page up", "page down", "scroll up", "scroll down"}:
            delta = -1 if key in {"page up", "scroll up"} else 1
            self.target_page = (self.target_page + delta) % self.target_page_count()
            self.target_index = 0
            self.refresh_target_panel()
        elif key in {"up arrow", "down arrow"} and count:
            delta = 1 if key == "down arrow" else -1
            self.highlight_target_row((self.target_index + delta) % count)
        elif key in {"left arrow", "right arrow"} and count:
            delta = TARGET_ROWS if key == "right arrow" else -TARGET_ROWS
            self.highlight_target_row(max(0, min(count - 1, self.target_index + delta)))
        elif key == "enter":
            self.activate_target_row(self.target_index)
        elif key == "left mouse down":
            tab = self.target_tab_at_pointer()
            self.target_pressed_index = ("tab", tab) if tab is not None else ("row", self.target_row_at_pointer())
        elif key == "left mouse up":
            pressed = self.target_pressed_index
            self.target_pressed_index = None
            if pressed is not None and pressed[1] is not None:
                kind, index = pressed
                if kind == "tab" and index == self.target_tab_at_pointer():
                    self.select_target_category(index)
                elif kind == "row" and index == self.target_row_at_pointer():
                    self.activate_target_row(index)

    def select_target_category(self, index: int) -> None:
        self.target_category, self.target_page, self.target_index = index, 0, 0
        self.target_pressed_index = None
        self.refresh_target_panel()

    def adjust_zoom_or_speed(self, forward: bool) -> None:
        factor = wheel_zoom_multiplier(forward)
        if self.camera_mode == "free":
            self.free_speed = max(2.0, min(6000.0, self.free_speed / factor))
            return
        selected = self.current_selected_body() if self.camera_mode == "inspect" else None
        minimum = self.inspect_min_distance_for(selected) if selected else 12.0
        maximum = self.inspect_distance_for(selected) * 3.0 if selected else MAX_VIEW_DISTANCE
        self.zoom_distance = max(minimum, min(maximum, self.zoom_distance * factor))
        if self.camera_mode == "orbit":
            self.map_distance = self.zoom_distance

    def check_pointer_drag(self) -> bool:
        if not self.left_dragging and self.pointer_origin is not None:
            x, y = self.pointer_origin
            self.left_dragging = math.hypot(self.mouse.x - x, self.mouse.y - y) >= DRAG_THRESHOLD
        return self.left_dragging

    def handle_pointer_input(self, key: str) -> None:
        if key == "left mouse down":
            self.pointer_origin = (self.mouse.x, self.mouse.y)
            self.left_dragging = bool(self.mouse.right or self.mouse.middle)
            return
        point_to_select = self.pointer_origin is not None and (
            self.mouse_is_locked() or not self.check_pointer_drag()
        )
        self.pointer_origin = None
        self.left_dragging = False
        if point_to_select and self.camera_mode != "inspect":
            self.handle_body_click()

    def focus_pointed_body(self) -> None:
        if self.inspect_runtime:
            self.enter_inspect_mode(self.inspect_runtime)
        else:
            self.handle_body_click()

    def update_view_controls(self, dt: float) -> None:
        self.map_drag.turn(*keyboard_turn(self.held_keys, dt))

        if getattr(self.mouse, "middle", False):
            self.left_dragging = True
        elif self.check_pointer_drag() or getattr(self.mouse, "right", False) or key_value(self.held_keys, "right mouse"):
            self.map_drag.drag(self.mouse, self.window)

        pan = map_pan(self.camera, self.held_keys, self.mouse, self.window, self.view_distance, dt)
        if pan is not None:
            self.map_center += pan

    def update_inspect_controls(self, dt: float) -> None:
        self.inspect_drag.turn(*keyboard_turn(self.held_keys, dt))

        dragging = (
            getattr(self.mouse, "left", False)
            or getattr(self.mouse, "right", False)
            or key_value(self.held_keys, "left mouse")
            or key_value(self.held_keys, "right mouse")
        )
        if dragging and not getattr(self.mouse, "middle", False):
            self.inspect_drag.drag(self.mouse, self.window)

    def toggle_camera_mode(self) -> None:
        if self.camera_mode == "free":
            self.restore_map_view()
        elif self.camera_mode == "inspect" and self.inspect_return_flight is not None:
            self.exit_inspection()
            self.set_mouse_locked(True)
        else:
            self.enter_free_camera(lock_mouse=True)

    def enter_free_camera(self, lock_mouse: bool) -> None:
        self.free_return_transition = None
        self.inspect_flight = None
        self.camera_mode = "free"
        self.inspect_runtime = None
        self.inspect_return_flight = None
        self.flight_velocity = self.Vec3(0, 0, 0)
        self.set_mouse_locked(lock_mouse)
        self.hide_reference_image()
        self.apply_scene_visibility()

    def probe_centers_km(self) -> np.ndarray:
        return np.array([runtime.position_au for runtime in self.probe_attractors]) * AU_KM

    def toggle_probe_orbit(self) -> None:
        if self.probe_velocity is not None or self.probe_surface:
            self.probe_velocity = None
            self.probe_surface = None
            return
        target = self.current_selected_body()
        if not self.physical_scale or target is None:
            return
        et = self.start_et + self.sim_days * SECONDS_PER_DAY
        motion = self.ephemeris.velocity(target.spec.key, et)
        mu = self.ephemeris.gravitational_parameter(target.spec.key, target.spec.mass_kg)
        if motion is None or motion[1] != "JPL SPICE" or mu <= 0:
            return
        position = self.camera.position
        local_km = np.array((position.x, position.z, position.y)) * (AU_KM / DISTANCE_UNITS_PER_AU)
        radius = np.linalg.norm(local_km)
        if radius <= 0:
            return
        radial = local_km / radius
        right = self.camera.right
        tangent = np.array((right.x, right.z, right.y))
        tangent -= (tangent @ radial) * radial
        if np.linalg.norm(tangent) < 1e-8:
            up = self.camera.up
            tangent = np.array((up.x, up.z, up.y))
            tangent -= (tangent @ radial) * radial
        tangent /= np.linalg.norm(tangent)
        circular_speed = math.sqrt(mu / radius)
        self.probe_velocity = motion[0] + tangent * circular_speed
        self.probe_surface = None
        self.origin_au += local_km / AU_KM
        self.camera.position = (0, 0, 0)
        self.enter_free_camera(lock_mouse=True)
        self.update_body_positions()

    def advance_probe(self, initial_centers: np.ndarray, seconds: float) -> None:
        centers = self.probe_centers_km()
        et = self.start_et + self.sim_days * SECONDS_PER_DAY
        contact_frames = np.eye(3)[None, :, :] / self.probe_radii[:, None, None]
        compound_contacts = {}
        terrain_contacts = {}
        for index, body in enumerate(self.probe_attractors):
            key = body.spec.key
            if key == "arrokoth" and body.entity.measured_surface:
                orientation = self.ephemeris.orientation(key, et)
                if orientation is not None:
                    terrain_contacts[index] = partial(
                        dsk_surface_contact, to_world=orientation[[0, 2, 1], :], key=key,
                    )
                    continue
            axes = self.reference_radii.get(key)
            if axes is None:
                continue
            terrain = radial_collision_grid(key)
            plate_path = getattr(body, "plate_path", None)
            if min(axes) == max(axes):
                contact_frames[index] = np.eye(3) / axes[0]
                if terrain is None and plate_path is None and key != "67p":
                    continue
            orientation = self.ephemeris.orientation(key, et)
            if key == "67p" and TERRAIN_DSKS[key][0].is_file():
                # Match the rendered fixed orientation outside CK coverage.
                to_world = np.eye(3)[[0, 2, 1], :] if orientation is None else orientation[[0, 2, 1], :]
                terrain_contacts[index] = partial(dsk_surface_contact, to_world=to_world, key=key)
                continue
            if orientation is not None:
                # Scene-local axes are (equatorial X, polar Z, equatorial Y).
                to_world = orientation[[0, 2, 1], :]
                contact_frames[index] = to_world.T / np.asarray(axes)[[0, 2, 1], None]
                if terrain is not None:
                    terrain_contacts[index] = partial(radial_grid_contact, to_world=to_world, terrain=terrain)
                elif key == "kerberos":
                    compound_contacts[index] = (KERBEROS_LOBE_CENTERS @ to_world.T,
                                                to_world.T / KERBEROS_LOBE_AXES[:, :, None])
                elif key in TERRAIN_DSKS and TERRAIN_DSKS[key][0].is_file():
                    terrain_contacts[index] = partial(dsk_surface_contact, to_world=to_world, key=key)
                elif plate_path is not None:
                    terrain_contacts[index] = partial(
                        moon_plate_contact, to_world=to_world, path=plate_path,
                    )
        position, velocity, contact = propagate_probe(
            self.origin_au * AU_KM, self.probe_velocity, initial_centers, centers,
            self.probe_mu, self.probe_radii, seconds, contact_frames=contact_frames,
            compound_contacts=compound_contacts, terrain_contacts=terrain_contacts,
        )
        self.origin_au = position / AU_KM
        if contact is not None:
            body = self.probe_attractors[contact]
            offset = self.au_to_scene_vec((position - centers[contact]) / AU_KM)
            local_offset = body.entity.getQuat().conjugate().xform(offset)
            self.probe_surface = body, local_offset
        self.probe_velocity = None if contact is not None else velocity
        self.place_body_positions()

    def update_free_return(self, dt: float) -> None:
        start, destination, elapsed = self.free_return_transition
        elapsed += dt
        progress = flight_progress(elapsed, 1.45)
        position, rotation, origin = start
        target_position, target_rotation, target_origin = destination
        self.camera.position = position + (target_position - position) * progress
        self.camera.setQuat(blend_orientation(rotation, target_rotation, progress))
        self.origin_au = target_origin.copy() if progress >= 1.0 else origin + (target_origin - origin) * progress
        self.place_body_positions()
        if self.physical_scale:
            clearance = min((runtime.entity.position - self.camera.position).length() - runtime.visual_radius
                            for runtime in self.body_runtime.values() if runtime.entity.enabled)
            self.set_near_plane(max(1e-8, clearance))
        self.free_return_transition = None if progress >= 1.0 else (start, destination, elapsed)

    def update_free_camera(self, dt: float) -> None:
        horizontal, vertical, roll = keyboard_turn(self.held_keys, dt)
        if self.mouse_is_locked() and not self.skip_look_frame:
            dx, dy = screen_mouse_motion(self.mouse, self.window, locked=True)
            horizontal += dx * 185.0
            vertical += dy * 185.0
        self.skip_look_frame = False

        delta = screen_delta(horizontal, vertical, roll)
        if delta is not None:
            rotation = delta * self.camera.getQuat()
            rotation.normalize()
            self.camera.setQuat(rotation)
        if self.probe_velocity is not None or self.probe_surface:
            clearance = min(runtime.entity.position.length() - runtime.visual_radius
                            for runtime in self.body_runtime.values() if runtime.entity.enabled)
            self.set_near_plane(max(1e-8, clearance))
            return

        movement = self.Vec3(0, 0, 0)
        movement += self.camera.forward * (key_value(self.held_keys, "w") - key_value(self.held_keys, "s"))
        movement += self.camera.right * (key_value(self.held_keys, "d") - key_value(self.held_keys, "a"))
        up = max(key_value(self.held_keys, "space"), key_value(self.held_keys, "e"))
        down = max(key_value(self.held_keys, "control"), key_value(self.held_keys, "q"))
        movement += self.camera.up * (up - down)

        speed = self.free_speed
        if key_value(self.held_keys, "shift"):
            speed *= 4.0
        if key_value(self.held_keys, "alt"):
            speed *= 0.2

        clearance = min(
            ((self.camera.position - runtime.entity.position).length() - runtime.visual_radius
             for runtime in self.body_runtime.values() if runtime.entity.enabled),
            default=speed,
        )
        speed = min(speed, max(1e-9 if self.physical_scale else 0.15, clearance * 3.5))
        desired_velocity = vec_normalized(movement, self.Vec3) * speed
        response = -math.expm1(-22.0 * dt)
        self.flight_velocity += (desired_velocity - self.flight_velocity) * response
        if self.flight_velocity.length() > speed:
            self.flight_velocity = self.flight_velocity.normalized() * speed
        self.camera.position += self.flight_velocity * dt
        if self.physical_scale:
            offset = self.camera.position
            if offset.length() > 0.015:
                self.origin_au += np.array((offset.x, offset.z, offset.y)) / DISTANCE_UNITS_PER_AU
                self.camera.position = (0, 0, 0)
                self.place_body_positions()
            self.set_near_plane(clearance)

    def spin_visibility_test(self, inspected: BodyRuntime | None):
        """Whether a body's rotation can be seen, so sub-pixel bodies skip SPICE attitude queries.

        Rotation still updates every sample for the inspected body, a landed
        probe's body and during probe flight, whose contact tests read it.
        """
        landed = self.probe_surface[0].entity if getattr(self, "probe_surface", None) else None
        camera = getattr(self, "camera", None)
        if getattr(self, "probe_velocity", None) is not None or camera is None or not hasattr(camera, "lens"):
            return lambda entity, radius: True
        focal = focal_pixels(camera, self.window)
        selected = inspected.entity if inspected is not None else None

        def visible(entity, radius):
            if entity is selected or entity is landed:
                return True
            # Rotation is invisible below about half a pixel of apparent radius.
            return radius * focal >= .5 * entity.getDistance(camera)

        return visible

    def update_body_positions(self, *, display_only: bool = False) -> None:
        from panda3d.core import Mat3, Quat

        current_jd = self.start_jd + self.sim_days
        absolute_days = current_jd - J2000_JD
        et = self.start_et + self.sim_days * SECONDS_PER_DAY
        if not display_only:
            self.ephemeris.clear_display_positions()
        if display_only:
            # Time warp spreads SPICE refreshes over frames (curved extrapolation between them).
            interval = .25 if self.time_scale == REALTIME_DAYS_PER_SECOND else WARP_DISPLAY_SAMPLE_SECONDS
            position_at = lambda key, epoch: self.ephemeris.display_position(key, epoch, interval)
        else:
            position_at = self.ephemeris.position

        for runtime in self.body_runtime.values():
            body = runtime.spec
            result = position_at(body.key, et)
            if body.key in DART_BINARY_IDS:
                available = result is not None and result[1] == "JPL SPICE"
                available = available and et < self.dart_impact_et
                if runtime.entity.enabled != available:
                    runtime.entity.enabled = available
                if not available:
                    runtime.position_source = DART_POSITION_UNAVAILABLE
                    continue
            source = "궤도 근사"
            if result is not None:
                position_au, source = result
            elif body.kind == "star":
                position_au = np.zeros(3, dtype=float)
                source = "태양 중심"
            elif body.orbital_elements:
                position_au = heliocentric_position_au(body.orbital_elements, current_jd)
            elif body.simple_orbit:
                position_au = simple_orbit_position_au(body.simple_orbit, absolute_days)
            else:
                position_au = np.zeros(3, dtype=float)

            runtime.position_au = position_au
            runtime.position_source = source

        inspected = self.current_selected_body()
        spin_visible = self.spin_visibility_test(inspected)
        for runtime in self.body_runtime.values():
            body = runtime.spec
            if runtime.position_source == DART_POSITION_UNAVAILABLE:
                continue
            if not spin_visible(runtime.entity, runtime.visual_radius):
                continue
            use_spice_orientation = (self.physical_scale or runtime.entity.measured_surface
                                     or (body.key == "venus" and self.venus_radar_visible))
            orientation = self.ephemeris.orientation(body.key, et) if use_spice_orientation and body.kind != "star" else None
            if orientation is None and body.key in OBSERVED_ASTEROID_SPIN_POLES:
                phase = (absolute_days % body.rotation_period_days) / body.rotation_period_days * 360.0
                longitude, latitude = OBSERVED_ASTEROID_SPIN_POLES[body.key]
                orientation = ecliptic_spin_orientation(longitude, latitude, phase)
            if orientation is not None:
                quaternion = Quat()
                quaternion.setFromMatrix(Mat3(*orientation.T.flatten()))
                runtime.entity.setQuat(quaternion)
            else:
                model_rotation_x, model_rotation_y, model_rotation_z = (
                    self.eyes_asteroid_rotation(body.key) if runtime.entity.eyes_model_loaded else (0.0, 0.0, 0.0)
                )
                runtime.entity.rotation_x = body.axis_tilt_degrees + model_rotation_x
                if body.rotation_period_days:
                    if body.key == "earth":
                        runtime.entity.rotation_y = self.earth_rotation_y_for_sun(
                            current_jd,
                            runtime.position_au,
                            body.axis_tilt_degrees,
                        )
                    elif runtime.entity.eyes_model_loaded:
                        spin_degrees = (absolute_days / body.rotation_period_days * 360.0) % 360.0
                        runtime.entity.rotation_y = model_rotation_y
                        runtime.entity.rotation_z = model_rotation_z + spin_degrees
                    else:
                        runtime.entity.rotation_y = (absolute_days / body.rotation_period_days * 360.0) % 360.0
                elif body.kind in {"asteroid", "comet"}:
                    runtime.entity.rotation_y = model_rotation_y
                    runtime.entity.rotation_z = model_rotation_z

            if runtime.ring_entities:
                for ring_entity in runtime.ring_entities:
                    ring_entity.setQuat(runtime.entity.getQuat())

        for moon_runtime in self.moon_runtime:
            moon = moon_runtime.spec
            parent = self.body_runtime.get(moon.parent_key)
            if not parent:
                continue
            result = position_at(moon.key, et)
            if result is not None:
                moon_runtime.position_au = result[0]
            else:
                local_km = moon_position_km(
                    moon.orbit_radius_km, moon.orbital_period_days, absolute_days,
                    moon.phase_degrees, moon.inclination_degrees,
                )
                moon_runtime.position_au = parent.position_au + local_km / AU_KM
            if inspected is not None and inspected.entity is moon_runtime.entity:
                inspected.position_au = moon_runtime.position_au
                inspected.position_source = "JPL SPICE" if result is not None else "근사 궤도"
            orientation = (self.ephemeris.orientation(moon.key, et)
                           if spin_visible(moon_runtime.entity, moon_runtime.visual_radius)
                           and (self.physical_scale or moon_runtime.entity.measured_surface
                                or (moon.key == "titan" and self.textures.get("titan_cassini_iss"))) else None)
            if orientation is not None:
                quaternion = Quat()
                quaternion.setFromMatrix(Mat3(*orientation.T.flatten()))
                moon_runtime.entity.setQuat(quaternion)
        if inspected is not None:
            self.origin_au = inspected.position_au.copy()
        elif self.probe_surface is not None:
            body, local_offset = self.probe_surface
            offset = body.entity.getQuat().xform(local_offset)
            self.origin_au = body.position_au + np.array((offset.x, offset.z, offset.y)) / DISTANCE_UNITS_PER_AU
        self.place_body_positions()
        self.body_sample_et = et

    def place_body_positions(self) -> None:
        self.lighting_state = None
        self.orbit_frame.position = self.au_to_scene_vec(-self.origin_au)
        groups = []
        positions = []
        for runtime in self.body_runtime.values():
            if runtime.position_source == DART_POSITION_UNAVAILABLE:
                continue
            entities = (runtime.entity, *(runtime.ring_entities or ()))
            if runtime.glow_entity:
                entities += (runtime.glow_entity,)
            groups.append(entities)
            positions.append(runtime.position_au)
        for moon in self.moon_runtime:
            if moon.position_au is None:
                continue
            position = moon.position_au
            if not self.physical_scale:
                parent_position = self.body_runtime[moon.spec.parent_key].position_au
                position = parent_position + (position - parent_position) * MOON_DISTANCE_BOOST
            groups.append((moon.entity,))
            positions.append(position)
        if positions:
            coordinates_au = np.asarray(positions, dtype=float)
            if self.physical_scale:
                from_sun = coordinates_au - self.body_runtime["sun"].position_au
                distance_squared = np.einsum("ij,ij->i", from_sun, from_sun)
                ratios = (1.0 / np.maximum(distance_squared, 1e-18)).tolist()
                self.physical_irradiance = {
                    entity: ratio for entities, ratio in zip(groups, ratios) for entity in entities
                }
            scene_positions = coordinates_au - self.origin_au
            scene_positions *= DISTANCE_UNITS_PER_AU
            for entities, coordinates in zip(groups, scene_positions[:, [0, 2, 1]].tolist()):
                for entity in entities:
                    entity.setPos(*coordinates)

    def solar_irradiance_for_position(self, position: Any, sun_position: Any) -> float:
        if self.physical_scale:
            distance_au = max(1e-9, (position - sun_position).length() / DISTANCE_UNITS_PER_AU)
            return solar_flux(distance_au) / SOLAR_FLUX_AT_1_AU
        distance_au = max(0.05, (position - sun_position).length() / DISTANCE_UNITS_PER_AU)
        irradiance = 1.0 / (distance_au * distance_au)
        return max(MIN_DISPLAY_SOLAR_IRRADIANCE, min(MAX_DISPLAY_SOLAR_IRRADIANCE, irradiance))

    def update_eclipse_inputs(self, sun: BodyRuntime) -> None:
        units_per_km = DISTANCE_UNITS_PER_AU / AU_KM
        sun_radius_au = sun.spec.radius_km / AU_KM
        eclipses = {}
        if self.physical_scale:
            pairs = []
            for moon in self.moon_runtime:
                if moon.position_au is not None:
                    parent = self.body_runtime[moon.spec.parent_key]
                    pairs.extend(((parent, moon), (moon, parent)))
            if pairs:
                positions = np.array([(target.position_au, blocker.position_au) for target, blocker in pairs])
                radii = np.array([(target.visual_radius, blocker.visual_radius) for target, blocker in pairs])
                toward_sun = sun.position_au - positions[:, 0]
                sun_distances = np.linalg.norm(toward_sun, axis=1)
                # A receiver at the Sun cannot have a blocker between it and the Sun.
                directions = toward_sun / np.where(sun_distances > 0, sun_distances, 1)[:, None]
                offsets = positions[:, 1] - positions[:, 0]
                depths = np.einsum("ij,ij->i", offsets, directions)
                candidates = np.flatnonzero((depths > 0) & (depths < sun_distances))
                penumbrae = depths[candidates] * sun_radius_au / sun_distances[candidates]
                margins = radii[candidates].sum(axis=1) / DISTANCE_UNITS_PER_AU + penumbrae
                lateral = offsets[candidates] - depths[candidates, None] * directions[candidates]
                for index in candidates[np.linalg.norm(lateral, axis=1) <= margins]:
                    target, blocker = pairs[index]
                    weight = blocker.visual_radius / DISTANCE_UNITS_PER_AU / depths[index]
                    previous = eclipses.get(target.entity)
                    if previous is None or weight > previous[0]:
                        position = self.au_to_scene_vec(blocker.position_au - self.origin_au)
                        eclipses[target.entity] = weight, (*position, blocker.visual_radius)
        receivers = (self.body_runtime["earth"].entity, *self.lit_entities)
        for entity in receivers:
            value = eclipses.get(entity, (0.0, (0, 0, 0, 0)))[1]
            previous = self.eclipse_inputs.get(entity)
            if previous is None:
                entity.set_shader_input("sun_radius", sun.spec.radius_km * units_per_km)
            if value != previous:
                set_live_input(entity, "eclipsing_body", value)
                self.eclipse_inputs[entity] = value

    def update_physical_effects(self) -> None:
        camera_position = self.camera.position
        local = np.array(tuple(camera_position)) / DISTANCE_UNITS_PER_AU
        self.solar_sky.update((self.origin_au[[0, 2, 1]] + local) / AU_PER_PC)
        earth = self.body_runtime.get("earth")
        sun = self.body_runtime.get("sun")
        if not earth or not sun:
            return

        inspected = self.inspect_runtime if self.camera_mode == "inspect" else None
        entity = inspected.entity if inspected else None
        mesh = self.update_inspection_lod(entity)
        if mesh is not None and self.terrain_shadow is not None:
            direction = entity.getQuat().conjugate().xform(sun.entity.position - entity.position)
            self.terrain_shadow.update(entity, mesh, direction)
        elif getattr(self, "terrain_shadow", None) is not None:
            self.terrain_shadow.update(None)
        if camera_position != self.shader_camera_position:
            set_live_input(self.scene, "camera_position", camera_position)
            self.shader_camera_position = camera_position
        lighting_state = self.physical_scale, entity
        if lighting_state != self.lighting_state:
            self.update_solar_lighting(sun, earth, inspected)
            self.lighting_state = lighting_state
        clock = self.start_jd, self.sim_days
        if clock == self.physical_effect_clock:
            return
        self.physical_effect_clock = clock
        for key, circulation in CIRCULATIONS.items():
            runtime = self.body_runtime.get(key)
            if runtime:
                set_live_input(runtime.entity, "cloud_clock", circulation.clock(self.sim_days))

        mars = self.body_runtime.get("mars")
        if mars:
            season = mars_season_longitude(self.start_jd + self.sim_days - J2000_JD)
            ice = 0.25 + 0.75 * max(0.0, math.cos(math.radians(season - 85.0))) ** 4
            dust = 0.22 + 0.78 * max(0.0, math.cos(math.radians(season - 270.0))) ** 3
            set_live_input(mars.entity, "mars_season", (ice, dust))

        set_live_input(sun.entity, "sun_time", self.sim_days)
        set_live_input(sun.entity, "granule_age", (self.sim_days * 144.0) % 2048.0)

    def update_solar_lighting(self, sun: BodyRuntime, earth: BodyRuntime, inspected: BodyRuntime | None) -> None:
        self.update_eclipse_inputs(sun)
        sun_position = sun.entity.position
        set_live_input(self.scene, "sun_position", sun_position)
        self.scene.setShaderInput("photometric_scale", int(self.physical_scale))
        exposure = 1.0
        exposed_entities = ()
        if self.physical_scale and inspected and inspected.spec.kind != "star":
            flux = self.physical_irradiance.get(inspected.entity)
            if flux is None:
                flux = self.solar_irradiance_for_position(inspected.entity.position, sun_position)
            exposure = max(0.14, min(1600.0, 0.95 / max(flux, 1e-9)))
            exposed_entities = (inspected.entity, *(inspected.ring_entities or ()))
        for entity in (earth.entity, *self.lit_entities):
            irradiance = self.physical_irradiance.get(entity) if self.physical_scale else None
            if irradiance is None:
                irradiance = self.solar_irradiance_for_position(entity.position, sun_position)
            if entity is not earth.entity and not self.physical_scale and inspected and entity is inspected.entity:
                irradiance = max(0.85, irradiance)
                if inspected.spec.key == "mercury":
                    irradiance = min(1.4, irradiance)
            observation_exposure = exposure if entity in exposed_entities else 1.0
            previous = self.lighting_inputs.get(entity)
            if previous is None or previous[0] != observation_exposure:
                set_live_input(entity, "observation_exposure", observation_exposure)
            # Orbital motion changes irradiance by ~1e-9 per sample; skip uploads
            # until the change could be seen (0.01%).
            if previous is None or abs(previous[1] - irradiance) > 1e-4 * abs(irradiance):
                set_live_input(entity, "solar_irradiance", irradiance)
                self.lighting_inputs[entity] = observation_exposure, irradiance
            else:
                self.lighting_inputs[entity] = observation_exposure, previous[1]

    def update_labels(self) -> None:
        if not self.show_labels or self.target_panel.enabled:
            for runtime in self.body_runtime.values():
                if runtime.label.enabled:
                    runtime.label.enabled = False
            for minor_label in getattr(self, "minor_orbit_labels", []):
                if minor_label.entity.enabled:
                    minor_label.entity.enabled = False
            return
        camera_position = self.camera.position
        wide_map = self.camera_mode != "inspect"
        distance_factor = 0.018 if wide_map else 0.010
        minimum_offset = 0.0 if self.physical_scale else 1.2
        for runtime in self.body_runtime.values():
            if not runtime.entity.enabled:
                if runtime.label.enabled:
                    runtime.label.enabled = False
                continue
            target_position = runtime.entity.position
            distance = (target_position - camera_position).length()
            label_offset = runtime.visual_radius + max(minimum_offset, distance * distance_factor)
            label_position, visible = self.world_to_ui_position(
                target_position + self.Vec3(0, label_offset, 0)
            )
            if runtime.label.enabled != visible:
                runtime.label.enabled = visible
            if not visible:
                continue
            runtime.label.position = label_position
            if runtime.spec.kind == "planet":
                runtime.label.scale = 0.42 if wide_map else 0.48
            elif runtime.spec.kind == "star":
                runtime.label.scale = 0.50 if wide_map else 0.58
            else:
                runtime.label.scale = 0.34 if wide_map else 0.42

        show_minor_labels = self.show_orbits and not self.physical_scale
        orbit_offset = self.orbit_frame.position if show_minor_labels else None
        for minor_label in getattr(self, "minor_orbit_labels", []):
            if orbit_offset is None:
                if minor_label.entity.enabled:
                    minor_label.entity.enabled = False
                continue
            label_position, visible = self.world_to_ui_position(minor_label.world_position + orbit_offset)
            if minor_label.entity.enabled != visible:
                minor_label.entity.enabled = visible
            if visible:
                minor_label.entity.position = label_position
                minor_label.entity.scale = minor_label.base_scale

    def update_inspection_lod(self, entity: Any) -> Any:
        from panda3d.core import LODNode

        model = getattr(entity, "model", None)
        node = model.node() if model else None
        lod = node if isinstance(node, LODNode) else None
        previous = getattr(self, "inspect_lod", None)
        level = 0
        if lod is not None and model.hasPythonTag("inspection_lod_thresholds"):
            from .light import focal_pixels

            distance = (self.camera.position - entity.position).length()
            pixels = focal_pixels(self.camera, self.window) * entity.scale_x / max(distance, 1e-9)
            # Use a different threshold on each side of every transition so a
            # small change in camera distance cannot flip the mesh repeatedly.
            thresholds = model.getPythonTag("inspection_lod_thresholds")
            previous_level = self.inspect_lod_level if lod == previous else len(thresholds)
            for boundary, (lower, upper) in enumerate(thresholds):
                threshold = lower if previous_level <= boundary else upper
                if pixels >= threshold:
                    break
                level += 1
        if previous is not None and previous != lod:
            previous.clearForceSwitch()
        if lod is not None and (lod != previous or level != self.inspect_lod_level):
            lod.forceSwitch(level)
        self.inspect_lod = lod
        self.inspect_lod_level = level
        if level:
            mesh = model.getChild(level)
            return mesh if mesh.hasPythonTag("terrain_radius") else None
        return getattr(entity, "terrain_shadow_mesh", None)

    def set_near_plane(self, scene_distance: float) -> None:
        near = max(1e-10, min(0.02, scene_distance * 0.025)) if self.physical_scale else 0.02
        # Keep very small near distances representable in Panda's lens
        # calculations. Scaling the camera and both planes inversely preserves
        # their world-space positions and leaves body scales unchanged.
        camera_scale = min(1.0, near / 1e-5)
        if not math.isclose(self.camera.scale_x, camera_scale, rel_tol=0.02):
            self.camera.scale = camera_scale
        near /= self.camera.scale_x
        far = 50000 / self.camera.scale_x
        if not math.isclose(self.camera.clip_plane_far, far, rel_tol=0.02):
            self.camera.clip_plane_far = far
        if not math.isclose(self.camera.clip_plane_near, near, rel_tol=0.02):
            self.camera.clip_plane_near = near

    def update_camera(self, force: bool = False) -> None:
        if force and hasattr(self, "ephemeris"):
            self.update_body_positions()
        selected = self.current_selected_body()
        self.focus = selected.entity.position if selected else self.map_center
        if force:
            self.view_distance = self.zoom_distance

        if self.camera_mode == "inspect" and selected:
            yaw = math.radians(self.inspect_yaw)
            pitch = math.radians(self.inspect_pitch)
        else:
            yaw = math.radians(self.view_yaw)
            pitch = math.radians(self.view_pitch)
        horizontal = math.cos(pitch) * self.view_distance
        offset = self.Vec3(
            math.sin(yaw) * horizontal,
            math.sin(pitch) * self.view_distance,
            -math.cos(yaw) * horizontal,
        )
        if self.camera_mode == "inspect" and selected:
            try:
                offset = selected.entity.getQuat(self.scene).xform(offset)
            except Exception:
                pass
        self.set_near_plane(self.view_distance)
        drag = self.inspect_drag if self.camera_mode == "inspect" else self.map_drag
        drag.apply(self.camera, self.focus, offset)
        flight = getattr(self, "inspect_flight", None)
        if flight is not None:
            start, origin, orientation = flight
            start = start + self.au_to_scene_vec(origin - self.origin_au)
            if self.inspect_flight_duration is None:
                self.inspect_flight_duration = scaled_flight_duration((start - self.focus).length(), offset.length())
            progress = flight_progress(self.inspect_flight_time, self.inspect_flight_duration)
            if progress >= 1.0:
                self.inspect_flight = None
            else:
                self.camera.position = self.focus + approach_offset(
                    start - self.focus, self.camera.position - self.focus, progress
                )
                heading = blend_orientation(orientation, self.camera.getQuat(), progress)
                if self.camera_mode == "inspect" and selected:
                    heading = track_arrival_target(heading, self.focus - self.camera.position, progress)
                self.camera.setQuat(heading)
                self.set_near_plane((self.camera.position - self.focus).length())

    def update_ui(self) -> None:
        self.layout_reference_image()
        selected = self.current_selected_body()
        self.title_text.x = self.info_text.x = -self.window.aspect_ratio * 0.5 + 0.035
        cursor_captured = self.camera_mode == "free" and self.mouse_is_locked()
        self.reticle.enabled = cursor_captured and not self.target_panel.enabled
        if self.target_panel.enabled and any(self.mouse.velocity):
            index = self.target_row_at_pointer()
            if index is not None and index != self.target_index:
                self.highlight_target_row(index)
        if self.camera_mode == "free":
            look_hint = "마우스 시점 · Esc 커서 해제" if cursor_captured else "우클릭 시점 고정 · Esc 지도"
            controls = (
                "WASD 이동 · Space/Ctrl 상승/하강 · Shift 가속 · Alt 정밀 · 휠 속도\n"
                f"{look_hint} · F 천체 관찰 · Tab 천체 선택 · C 지도"
            )
            if self.probe_velocity is not None:
                controls = f"{look_hint} · J 자유 비행 복귀 · Tab 천체 선택 · C 지도"
            elif self.probe_surface:
                controls = "탐사선 표면 접촉 · J 자유 비행 복귀 · Tab 천체 선택 · C 지도"
        elif self.camera_mode == "inspect":
            controls = (
                f"{ORBIT_HINT} · R 재정렬\n"
                "PgUp/PgDn 이전·다음 천체 · Tab 천체 선택 · U 위성 · C 비행 · Esc 이전 보기 · 1 태양계"
            )
            if self.physical_scale and selected and selected.spec.mass_kg > 0 and selected.position_source == "JPL SPICE":
                controls += " · J 궤도 투입"
        else:
            controls = (
                f"클릭 천체 관찰 · {ORBIT_HINT} · {PAN_HINT}\n"
                "Tab 천체 선택 · 2–9 행성 · U 위성 · H 성운 · C 비행 · Space 재생/정지 · 1 태양계"
            )
        controls += " · K " + ("실제 비율" if self.physical_scale else "확대 보기")
        if self.galaxy is not None or GALAXY_DATA_FILE.is_file():
            controls += " · B 우리은하"
        if getattr(self.controls_text, "raw_text", None) != controls:
            self.controls_text.text = controls
        sim_utc = self.current_sim_datetime()
        sim_kst = self.current_sim_datetime_kst()
        sim_time_text = f"{sim_utc:%Y-%m-%d %H:%M:%S UTC} / {sim_kst:%Y-%m-%d %H:%M:%S KST}"
        time_rate_text = self.format_time_multiplier()
        if selected:
            body = selected.spec
            title = self.display_name_for_body(body)
            distance = np.linalg.norm(selected.position_au)
            gravity = self.ephemeris.gravity(body.key, body.radius_km, body.mass_kg)
            gravity_text = f"{gravity:.3g} m/s²" if gravity else "자료 없음"
            size_text = f"반지름 {self.format_radius(body.radius_km)}"
            if body.key == "arrokoth":
                size_text = ("NASA PDS · 뉴호라이즌스 형상·자전 · LORRI 반사 모델 · V 관측 시점"
                             if selected.entity.measured_surface else "최대 길이 약 36 km · NASA VTAD · 자세 고정")
            if body.key in DART_BINARY_IDS:
                size_text = "NASA PDS · DART 충돌 전 형상과 자세"
                if self.textures.get("hera_dimorphos_crater"):
                    size_text += " · V: DART/Hera 관측 사진 전환"
            info = f"{selected.position_source} | {size_text} | 표면 중력 {gravity_text}"
            if distance:
                info += f" | {distance:.4f} AU | 일조량 {solar_flux(distance):,.2f} W/m²"
            info += f" | {sim_time_text} | {time_rate_text}"
            if body.key in {"ariel", "umbriel", "titania", "oberon", "miranda"} and self.textures.get(
                REGISTERED_MOON_MAPS[body.key]
            ):
                info += " | 보이저 2호 모자이크 · 미관측부 단색"
            if body.key == "phoebe" and self.textures.get("phoebe_cassini"):
                info += " | 카시니 ISS 모자이크 · 미관측부 단색"
            if body.key == "rhea" and self.textures.get(REGISTERED_MOON_MAPS["rhea"]):
                info += " | 카시니·보이저 USGS 전역 지도"
                if selected.entity.terrain_shadow_mesh is None:
                    info += " · NAIF 기준 타원체"
            if body.key == "rhea":
                info += " | V 카시니 R4 최근접 시점 · T 현재 시각"
            if body.key in {"larissa", "proteus"}:
                info += " | NAIF 기준 형상 · 단색 표면"
            if body.key == "67p":
                et = self.start_et + self.sim_days * SECONDS_PER_DAY
                attitude = "로제타 관측 자전" if self.ephemeris.orientation("67p", et) is not None else "자전 자세 고정"
                info += f" | {attitude} · V 로제타 관측 시점 · T 현재 시각"
                if getattr(selected.entity, "has_shap7_regions", False):
                    info += " · Y 표면 밝기" if selected.entity.show_shap7_regions else " · Y 지형 구역도"
                info += ("\nSHAP7 지형 구역 · 구역별 표시색 · 회색은 대응 거리 35 m 초과"
                         if getattr(selected.entity, "show_shap7_regions", False)
                         else "\nVIRTIS-M · 550 nm 평균 기하 반사율 6.2%")
                if getattr(selected.entity, "has_shap7_regions", False) and not selected.entity.show_shap7_regions:
                    info += " · OSIRIS Hapi/Apis/Seth 상대 밝기"
            if body.key in BODY_FIXED_ASTEROID_SOURCES:
                surface = ("ONC-T 550 nm 반사율 · 결측부 중간값" if body.key == "ryugu"
                           and self.textures.get("ryugu_onc_albedo") else "단색 표면")
                info += f" | {BODY_FIXED_ASTEROID_SOURCES[body.key]} 관측 형상 · {surface}"
                if body.key == "ky26":
                    info += "\n2025 관측 · 지름 11 ± 2 m · 자전 약 5.35분 · SAGE #1 자전축 · 기준 위상 근사"
                elif body.key == "betulia":
                    info += " · 2002 레이더 기준 위상 · 관측 주기 외삽"
                elif body.key == "hw1":
                    info += " · 2008 레이더 기준 위상 · 관측 주기 외삽"
                elif body.key == "psyche" and self.ephemeris.psyche_attitude:
                    info += " · NASA 임무 SPICE 자전 · PSYCHE_FIXED"
                elif body.key == "itokawa" and self.ephemeris.itokawa_attitude:
                    info += " · 하야부사 SPICE 자전 · 관측 기준 위상 외삽"
                elif body.key == "ryugu" and self.ephemeris.ryugu_attitude:
                    info += " · 하야부사2 SPICE 자전 · 관측 기준 위상 외삽"
                elif body.key in OBSERVED_ASTEROID_SPIN_POLES:
                    info += f" · 자전 {body.rotation_period_days * 24:.6g}시간 · 관측 자전축 · 기준 위상 근사"
            if body.key in BODY_FIXED_COMET_SOURCES:
                info += f" | {BODY_FIXED_COMET_SOURCES[body.key]} 핵 형상"
                if body.key in self.ephemeris.comet_encounter_attitudes:
                    info += " · 근접 통과 자세 고정 · V 탐사선 관측 시점"
                else:
                    info += " · 자전 자세 고정"
                albedo, slope, _, _ = COMET_PHOTOMETRY[body.key]
                info += f"\n평균 기하 반사율 {albedo:.1%} · 위상 감광 {slope:g} mag/°"
            if body.key == "hyperion":
                if selected.entity.terrain_shadow_mesh is not None:
                    info += " | NASA PDS · 카시니 ISS 형상 · 단색 반사율 · 자전 자세 고정"
                else:
                    info += " | NASA VTAD 지형 · 자전 자세 고정"
                info += " | V 카시니 H1 탐사선 위치 · T 현재 시각"
            if body.key == "venus" and self.camera_mode == "inspect" and self.textures.get("venus_magellan"):
                view = "구름" if self.venus_radar_visible else "Magellan 레이더"
                info += f" | V: {view}"
            if body.key == "titan" and selected.entity.terrain_shadow_mesh is not None:
                info += " | Cassini RADAR GTDR · 관측 기반 보간 고도"
            if body.key == "titan" and self.textures.get("titan_cassini_iss"):
                view = "대기 보기" if self.titan_surface_visible else "Cassini 근적외선 지표"
                info += f" | V: {view}"
            if self.camera_mode == "inspect" and (body.key in CIRCULATIONS or body.kind == "star"):
                info += " | G: 관측 배속 전환"
            if body.key == "neptune" and self.textures.get("neptune_opal"):
                info += " | 허블 OPAL 구름 지도 · 보이저 색 보정 (Irwin 외, 2024)"
        else:
            status = "paused" if self.paused else "running"
            title = "자유 비행" if self.camera_mode == "free" else "태양계"
            camera_detail = (
                f"순항 설정 {self.free_speed:.0f} u/s"
                if self.camera_mode == "free"
                else "orbit view"
            )
            if self.probe_velocity is not None:
                camera_detail = f"탐사선 태양 기준 {np.linalg.norm(self.probe_velocity):,.2f} km/s"
            elif self.probe_surface is not None:
                landed, offset = self.probe_surface
                if landed.spec.key == "67p":
                    title = "67P · 탐사선 표면 접촉"
                    sun_offset = self.body_runtime["sun"].position_au - self.origin_au
                    sun_local = landed.entity.getQuat().conjugate().xform(self.au_to_scene_vec(sun_offset))
                    sunlit = rosetta_direct_sunlight(
                        np.array(tuple(offset)) * (AU_KM / DISTANCE_UNITS_PER_AU),
                        np.array(tuple(sun_local)),
                    )
                    camera_detail = "태양 중심 방향 개방" if sunlit else "핵 지형이 태양 중심을 가림"
            sky = self.solar_sky
            nebula = f" · 성운 방향 {sky.nebulae[sky.selected][0]}" if sky.selected >= 0 and self.camera_mode == "orbit" else ""
            info = (
                f"태양, 행성, 왜소행성, 소행성, 주요 위성{nebula} | "
                f"{sim_time_text} | {time_rate_text} | {camera_detail} | {status}"
            )
        if getattr(self.title_text, "raw_text", None) != title:
            self.title_text.text = title
        if getattr(self.info_text, "raw_text", None) != info:
            self.info_text.text = info


def run() -> None:
    configure_panda_runtime_options()
    api = _load_ursina()
    app = api["Ursina"](title="Universe - Solar System")
    if app.win and (graphics := app.win.getGsg()):
        print(f"Graphics renderer: {graphics.getDriverVendor()} / {graphics.getDriverRenderer()}", flush=True)
        framebuffer = app.win.getFbProperties()
        print(
            f"Graphics framebuffer: {app.win.getXSize()}x{app.win.getYSize()}, "
            f"MSAA samples: {framebuffer.getMultisamples()}",
            flush=True,
        )
    scene_controller = SolarSystemScene(api)

    class RuntimeController(api["Entity"]):
        def update(self) -> None:
            scene_controller.update()

        def input(self, key: str) -> None:
            scene_controller.input(key)

    RuntimeController()
    app.run()

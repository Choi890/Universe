"""Cloud-top wind approximations for the renderer, in planet-fixed coordinates."""

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Circulation:
    # Representative (planetocentric latitude in degrees, zonal speed in m/s).
    # Positive speeds move features toward increasing texture longitude.
    jets: tuple[tuple[float, float], ...]
    persistence_days: float
    mean_turns_per_day: float = 0.0

    def clock(self, elapsed_days: float) -> tuple[float, float, float, float]:
        phase = (elapsed_days / self.persistence_days) % 1.0
        return (
            (elapsed_days * self.mean_turns_per_day) % 1.0,
            phase * self.persistence_days,
            (phase - 1.0) * self.persistence_days,
            phase,
        )


# These are simplified fits to characteristic wind directions and magnitudes.
# The symmetric profiles use absolute latitude.
CIRCULATIONS = {
    "venus": Circulation(((0, 0), (45, 0), (65, 18), (80, 24), (90, 0)), 2.0, -1 / 4.5 + 1 / 243.018),
    "earth": Circulation(((0, -5), (18, -11), (30, 4), (47, 29), (63, 12), (75, -4), (90, 0)), 4.0),
    "mars": Circulation(((0, -15), (22, -8), (43, 22), (65, 10), (90, 0)), 3.0),
    "jupiter": Circulation(
        ((0, 95), (7, 145), (14, -25), (21, 105), (27, -45), (35, 40),
         (42, -25), (50, 32), (60, -8), (73, 8), (90, 0)), 3.0,
    ),
    "saturn": Circulation(
        ((0, 430), (9, 335), (18, 120), (26, -25), (34, 90), (42, -20),
         (50, 95), (59, 12), (69, 52), (78, 70), (90, 0)), 2.0,
    ),
    "uranus": Circulation(((0, -65), (18, -42), (30, 15), (45, 112), (60, 185), (75, 90), (90, 0)), 3.0),
    "neptune": Circulation(((0, -390), (18, -303), (34, -145), (47, 50), (60, 230), (72, 180), (90, 0)), 2.0),
}


def angular_wind_profile(key: str, radius_km: float, width: int = 256) -> np.ndarray:
    """Sample rotations/day at latitude texel centers, from the south pole up."""
    latitude = np.abs(((np.arange(width) + 0.5) / width - 0.5) * 180.0)
    points, speed = np.array(CIRCULATIONS[key].jets).T
    speed_at_latitude = np.interp(latitude, points, speed)
    cosine = np.cos(np.deg2rad(latitude))
    # Ease the unresolved polar caps to rest instead of magnifying speeds at the poles.
    speed_at_latitude *= np.minimum(cosine / 0.19, 1.0) ** 2
    return (speed_at_latitude * 86.4 / (math.tau * radius_km * cosine)).astype(np.float32)


def mars_season_longitude(j2000_days: float) -> float:
    """Approximate Mars solar longitude Ls, using the main Mars24 terms."""
    mean_anomaly = math.radians((19.3871 + 0.52402073 * j2000_days) % 360.0)
    mean_sun = 270.3871 + 0.524038496 * j2000_days
    correction = sum(
        coefficient * math.sin(order * mean_anomaly)
        for order, coefficient in enumerate(
            (10.691 + 3.0e-7 * j2000_days, 0.623, 0.050, 0.005, 0.0005), start=1
        )
    )
    return (mean_sun + correction) % 360.0


def atmosphere_patterns(width: int = 384, height: int = 192) -> np.ndarray:
    """Two procedural fields wrapped over a sphere for cloud and dust detail."""
    longitude, latitude = np.meshgrid(
        (np.arange(width) + 0.5) * (math.tau / width),
        math.pi / 2 - (np.arange(height) + 0.5) * (math.pi / height),
    )
    directions = np.stack(
        (np.cos(latitude) * np.cos(longitude), np.sin(latitude), np.cos(latitude) * np.sin(longitude)),
        axis=-1,
    )
    rng = np.random.default_rng(499)
    fields = []
    for scales in ((9.0, 18.0, 37.0), (4.0, 11.0, 24.0)):
        field = np.zeros((height, width))
        for scale, strength in zip(scales, (1.0, 0.54, 0.24)):
            for _ in range(6):
                wave = rng.normal(size=3)
                wave *= scale / np.linalg.norm(wave)
                field += strength * np.cos(directions @ wave + rng.uniform(0, math.tau)) / 6
        fields.append(np.clip(0.22 + field * 1.1, 0, 1))
    return np.round(np.stack((*fields, np.zeros_like(fields[0])), axis=-1) * 255).astype(np.uint8)


CLOUD_ADVECTION_GLSL = """
uniform sampler2D wind_profile;
uniform vec4 cloud_clock;

vec4 advected_clouds(sampler2D source, vec2 uv, float speed_multiplier) {
    float speed = texture(wind_profile, vec2(clamp(uv.y, 0.0, 1.0), 0.5)).r * speed_multiplier;
    float u = uv.x - cloud_clock.x;
    float a = u - speed * cloud_clock.y;
    float b = u - speed * cloud_clock.z;
    float blend = smoothstep(0.33, 0.67, cloud_clock.w);
    vec2 dx = dFdx(uv);
    vec2 dy = dFdy(uv);
    dx.x -= round(dx.x);
    dy.x -= round(dy.x);
    vec2 wind_dx = vec2(dFdx(speed), 0.0);
    vec2 wind_dy = vec2(dFdy(speed), 0.0);
    vec4 early = textureGrad(source, vec2(a, uv.y), dx - wind_dx * cloud_clock.y, dy - wind_dy * cloud_clock.y);
    vec4 late = textureGrad(source, vec2(b, uv.y), dx - wind_dx * cloud_clock.z, dy - wind_dy * cloud_clock.z);
    return mix(early, late, blend);
}
"""

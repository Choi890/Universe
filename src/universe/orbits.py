from __future__ import annotations

from datetime import datetime, timezone
import math

import numpy as np

from .solar_data import J2000_JD, OrbitalElements, SimpleOrbit


def julian_day(moment: datetime) -> float:
    # 입력 시간이 timezone을 갖고 있지 않으면 UTC로 보고, 모든 계산 기준을 UTC로 맞춘다.
    # Julian day는 행성 위치 계산의 공통 시간 좌표라서 지역 시간 차이를 제거해야 한다.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)

    year = moment.year
    month = moment.month
    day = moment.day + (
        moment.hour
        + moment.minute / 60.0
        + (moment.second + moment.microsecond / 1_000_000.0) / 3600.0
    ) / 24.0

    if month <= 2:
        year -= 1
        month += 12

    a = year // 100
    b = 2 - a + a // 4
    return (
        math.floor(365.25 * (year + 4716))
        + math.floor(30.6001 * (month + 1))
        + day
        + b
        - 1524.5
    )


def wrap_degrees(value: float) -> float:
    return (value + 180.0) % 360.0 - 180.0


def solve_kepler_radians(mean_anomaly_degrees: float, eccentricity: float, iterations: int = 12) -> float:
    # 평균 근점 이각으로부터 케플러 방정식을 풀어 이심 근점 이각을 구한다.
    # 타원 궤도 위치를 계산하려면 이 값이 필요하므로 Newton 반복으로 빠르게 수렴시킨다.
    mean_anomaly = math.radians(wrap_degrees(mean_anomaly_degrees))
    if mean_anomaly == 0.0:
        return 0.0
    eccentric_anomaly = mean_anomaly if eccentricity < 0.8 else math.copysign(math.pi, mean_anomaly)

    for _ in range(iterations):
        numerator = eccentric_anomaly - eccentricity * math.sin(eccentric_anomaly) - mean_anomaly
        denominator = 1.0 - eccentricity * math.cos(eccentric_anomaly)
        delta = numerator / denominator
        eccentric_anomaly -= delta
        if abs(delta) <= 1e-12:
            return eccentric_anomaly

    # Near perihelion of a very eccentric ellipse, Newton can exhaust the
    # fast path. Kepler's equation is monotonic on a full elliptic orbit.
    lower, upper = -math.pi, math.pi
    for _ in range(52):
        middle = (lower + upper) * 0.5
        if middle - eccentricity * math.sin(middle) < mean_anomaly:
            lower = middle
        else:
            upper = middle
    return (lower + upper) * 0.5


def elements_at(elements: OrbitalElements, jd: float) -> dict[str, float]:
    centuries = (jd - J2000_JD) / 36_525.0
    return {
        "a": elements.a + elements.a_rate * centuries,
        "e": elements.e + elements.e_rate * centuries,
        "inclination": elements.inclination + elements.inclination_rate * centuries,
        "mean_longitude": elements.mean_longitude + elements.mean_longitude_rate * centuries,
        "longitude_perihelion": elements.longitude_perihelion
        + elements.longitude_perihelion_rate * centuries,
        "longitude_node": elements.longitude_node + elements.longitude_node_rate * centuries,
        "centuries": centuries,
    }


def rotate_orbital_plane(x_prime, y_prime, inclination: float, longitude_node: float,
                         argument_perihelion: float) -> np.ndarray:
    """Rotate in-plane coordinates (scalars or arrays, angles in radians) into the ecliptic frame."""
    cos_omega, sin_omega = math.cos(argument_perihelion), math.sin(argument_perihelion)
    cos_node, sin_node = math.cos(longitude_node), math.sin(longitude_node)
    cos_i, sin_i = math.cos(inclination), math.sin(inclination)
    return np.stack([
        (cos_omega * cos_node - sin_omega * sin_node * cos_i) * x_prime
        + (-sin_omega * cos_node - cos_omega * sin_node * cos_i) * y_prime,
        (cos_omega * sin_node + sin_omega * cos_node * cos_i) * x_prime
        + (-sin_omega * sin_node + cos_omega * cos_node * cos_i) * y_prime,
        sin_omega * sin_i * x_prime + cos_omega * sin_i * y_prime,
    ], axis=-1).astype(float)


def _ellipse(a: float, e: float, eccentric_anomaly):
    return a * (np.cos(eccentric_anomaly) - e), a * math.sqrt(1.0 - e * e) * np.sin(eccentric_anomaly)


def _elements_orbit(elements: OrbitalElements, jd: float, eccentric_anomaly) -> np.ndarray:
    current = elements_at(elements, jd)
    return rotate_orbital_plane(
        *_ellipse(current["a"], current["e"], eccentric_anomaly),
        math.radians(current["inclination"]),
        math.radians(current["longitude_node"]),
        math.radians(current["longitude_perihelion"] - current["longitude_node"]),
    )


def heliocentric_position_au(elements: OrbitalElements, jd: float) -> np.ndarray:
    # 현재 Julian day에 맞춰 공전 요소를 보정한 뒤 태양 중심 좌표를 계산한다.
    # 먼저 궤도면 안의 위치를 구하고, 이후 기울기/노드/근일점 경도를 반영해 3D 좌표로 회전한다.
    current = elements_at(elements, jd)
    centuries = current["centuries"]
    mean_anomaly = (
        current["mean_longitude"]
        - current["longitude_perihelion"]
        + elements.b * centuries * centuries
        + elements.c * math.cos(math.radians(elements.f * centuries))
        + elements.s * math.sin(math.radians(elements.f * centuries))
    )
    return _elements_orbit(elements, jd, solve_kepler_radians(mean_anomaly, current["e"]))


def orbital_path_au(elements: OrbitalElements, jd: float, samples: int = 256) -> np.ndarray:
    return _elements_orbit(elements, jd, np.linspace(0.0, math.tau, samples))


def _simple_orbit(orbit: SimpleOrbit, eccentric_anomaly) -> np.ndarray:
    x_prime, y_prime = _ellipse(orbit.semi_major_axis_au, orbit.eccentricity, eccentric_anomaly)
    inclination = math.radians(orbit.inclination_degrees)
    return np.stack([x_prime, y_prime * math.cos(inclination), y_prime * math.sin(inclination)], axis=-1).astype(float)


def simple_orbit_position_au(orbit: SimpleOrbit, elapsed_days: float) -> np.ndarray:
    mean_anomaly = orbit.phase_degrees + 360.0 * elapsed_days / orbit.orbital_period_days
    return _simple_orbit(orbit, solve_kepler_radians(mean_anomaly, orbit.eccentricity))


def simple_orbit_path_au(orbit: SimpleOrbit, samples: int = 256) -> np.ndarray:
    return _simple_orbit(orbit, np.linspace(0.0, math.tau, samples))


def conic_orbit_au(semi_major_axis: float, eccentricity: float, inclination: float, longitude_node: float,
                   argument_perihelion: float, true_anomaly) -> np.ndarray:
    """Ecliptic position(s) for a true anomaly (scalar or array); all angles in radians."""
    radius = semi_major_axis * (1.0 - eccentricity * eccentricity) / (1.0 + eccentricity * np.cos(true_anomaly))
    return rotate_orbital_plane(radius * np.cos(true_anomaly), radius * np.sin(true_anomaly),
                                inclination, longitude_node, argument_perihelion)


def moon_position_km(
    orbit_radius_km: float,
    orbital_period_days: float,
    elapsed_days: float,
    phase_degrees: float = 0.0,
    inclination_degrees: float = 0.0,
) -> np.ndarray:
    direction = -1.0 if orbital_period_days < 0.0 else 1.0
    period = abs(orbital_period_days)
    angle = math.radians(phase_degrees + direction * 360.0 * elapsed_days / period)
    inclination = math.radians(inclination_degrees)
    x = orbit_radius_km * math.cos(angle)
    y = orbit_radius_km * math.sin(angle) * math.cos(inclination)
    z = orbit_radius_km * math.sin(angle) * math.sin(inclination)
    return np.array([x, y, z], dtype=float)


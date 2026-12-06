"""The S-star cluster around Sgr A*, from published astrometric orbits."""

from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np


SCIENCE_DIR = Path(__file__).resolve().parents[2] / "assets" / "science"
S_STARS_FILE = SCIENCE_DIR / "s_stars.json"
SGR_A_HOST = "Sgr A*"
# Sgr A* radio position (ICRS), Reid & Brunthaler 2004, ApJ 616, 872.
SGR_A_RADEC = (266.41681663, -29.00782497)
# Emission ring diameter, Event Horizon Telescope Collaboration 2022, ApJL 930, L12.
EHT_RING_MICROARCSEC = 51.8
# The EHT release image spans this many ring diameters (measured radial peak).
EHT_IMAGE_RING_FRACTION = 452 / 1280
SCHWARZSCHILD_KM_PER_MSUN = 2.95325
AU_KM = 149_597_870.7
J2000 = 2451545.0
YEAR_DAYS = 365.25
EARLY_TINT = (176, 204, 255, 255)
LATE_TINT = (255, 196, 140, 255)


def sky_basis(convert, ra, dec):
    """Scene-axis unit vectors pointing east, north and away from the Sun."""
    east = convert(ra + 90, 0, 1)[[0, 2, 1]]
    north = convert(ra + 180, 90 - dec, 1)[[0, 2, 1]]
    away = convert(ra, dec, 1)[[0, 2, 1]]
    return east, north, away


@dataclass
class SStar:
    """A Keplerian orbit in the convention of Gillessen et al. (2017).

    The Thiele-Innes constants map the orbital ellipse to offsets north and
    east on the sky and along the line of sight, positive away from Earth.
    """

    name: str
    axis: float  # AU
    eccentricity: float
    inclination: float
    node: float
    periapsis: float
    periapsis_year: float
    period_years: float
    early: bool
    k_mag: float
    basis: tuple
    entity: object = None
    radius = None
    transit_bjd = None
    inclination_degrees = None
    calculated_element = None
    earth_masses = None
    optical_albedo = None
    surface_physics = None
    bulk_density = None

    @property
    def period(self):
        return self.period_years * YEAR_DAYS

    def __post_init__(self):
        i, node, peri = np.radians((self.inclination, self.node, self.periapsis))
        a = math.cos(peri) * math.cos(node) - math.sin(peri) * math.sin(node) * math.cos(i)
        b = math.cos(peri) * math.sin(node) + math.sin(peri) * math.cos(node) * math.cos(i)
        f = -math.sin(peri) * math.cos(node) - math.cos(peri) * math.sin(node) * math.cos(i)
        g = -math.sin(peri) * math.sin(node) + math.cos(peri) * math.cos(node) * math.cos(i)
        c, h = math.sin(peri) * math.sin(i), math.cos(peri) * math.sin(i)
        east, north, away = self.basis
        # Columns: scene direction of the ellipse's periapsis (X) and Y axes.
        self.frame = np.column_stack((a * north + b * east + c * away, f * north + g * east + h * away))

    def position(self, eccentric_anomaly):
        e = self.eccentricity
        local = np.array((np.cos(eccentric_anomaly) - e, np.sqrt(1 - e * e) * np.sin(eccentric_anomaly)))
        return tuple(self.axis * (self.frame @ local))

    def orbit_vertices(self):
        e = self.eccentricity
        anomaly = np.linspace(0.0, math.tau, 257)
        half = anomaly[1:-1] * .5
        near = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(half), np.sqrt(1 + e) * np.cos(half))
        anomaly = np.union1d(anomaly, near % math.tau)
        return list(zip(*self.position(anomaly)))

    def mean_anomaly(self, julian_date, elapsed_days):
        year = 2000.0 + (julian_date + elapsed_days - J2000) / YEAR_DAYS
        return 360.0 * ((year - self.periapsis_year) / self.period_years % 1.0)

    @property
    def apastron(self):
        return self.axis * (1 + self.eccentricity)

    @property
    def periastron(self):
        return self.axis * (1 - self.eccentricity)


def load_s_stars(convert):
    """Return the black-hole mass in solar masses, the distance in pc and the orbits."""
    if not S_STARS_FILE.is_file():
        return None
    data = json.loads(S_STARS_FILE.read_text(encoding="utf-8"))
    distance = data["distance_pc"]
    basis = sky_basis(convert, *SGR_A_RADEC)
    stars = [
        SStar(star["name"], star["a_arcsec"] * distance, star["e"], star["i_deg"], star["node_deg"],
              star["periapsis_deg"], star["tp_year"], star["period_year"], star["type"] != "late",
              star["k_mag"], basis)
        for star in data["stars"]
    ]
    stars.sort(key=lambda star: star.axis)
    return data["mass_msun"], distance, data["source"], stars


def shadow_radius_au(mass_msun):
    """Photon-capture radius, sqrt(27)/2 Schwarzschild radii, of a non-spinning black hole."""
    return math.sqrt(27) / 2 * SCHWARZSCHILD_KM_PER_MSUN * mass_msun / AU_KM


def eht_image_width_au(distance_pc):
    ring_au = EHT_RING_MICROARCSEC * 1e-6 * distance_pc
    return ring_au / EHT_IMAGE_RING_FRACTION


def orbital_speed_kms(star, separation_au, mass_msun):
    """Vis-viva speed in km/s at a separation, for the catalogued semi-major axis."""
    gm = 1.32712440018e11 * mass_msun  # km³/s²
    return math.sqrt(gm * (2 / (separation_au * AU_KM) - 1 / (star.axis * AU_KM)))

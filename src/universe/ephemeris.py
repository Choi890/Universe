"""Geometric heliocentric positions and body frames from local JPL kernels."""

from datetime import datetime, timezone
from functools import lru_cache
import math
from pathlib import Path

import numpy as np
import spiceypy as spice
from spiceypy.utils.exceptions import SpiceNOFRAMECONNECT, SpiceSPKINSUFFDATA

from .solar_data import AU_KM


ASSETS = Path(__file__).resolve().parents[2] / "assets" / "science"
SOLAR_FLUX_AT_1_AU = 1361.0  # W/m², IAU nominal total solar irradiance
BODY_IDS = {
    "67p": 1000012,
    "sun": 10, "mercury": 199, "venus": 299, "earth": 399, "mars": 499,
    "jupiter": 599, "saturn": 699, "uranus": 799, "neptune": 899, "pluto": 999,
    "moon": 301, "phobos": 401, "deimos": 402,
    "io": 501, "europa": 502, "ganymede": 503, "callisto": 504,
    "mimas": 601, "enceladus": 602, "tethys": 603, "dione": 604, "rhea": 605, "titan": 606, "hyperion": 607, "iapetus": 608, "phoebe": 609,
    "janus": 610, "epimetheus": 611, "helene": 612, "telesto": 613, "calypso": 614,
    "atlas": 615, "prometheus": 616, "pandora": 617,
    "pan": 618, "daphnis": 635,
    "ariel": 701, "umbriel": 702, "titania": 703, "oberon": 704, "miranda": 705, "triton": 801,
    "larissa": 807, "proteus": 808, "charon": 901,
    "nix": 902, "hydra": 903, "kerberos": 904, "styx": 905,
}
BARYCENTERS = {
    "mars": 4, "jupiter": 5, "saturn": 6, "uranus": 7, "neptune": 8, "pluto": 9,
}
DART_BINARY_IDS = {"didymos": 920065803, "dimorphos": 120065803}
HERA_BINARY_IDS = {"didymos": -658030, "dimorphos": -658031}
LOCAL_TO_IAU = np.array([[-1, 0, 0], [0, 0, -1], [0, 1, 0]])
# Weaver et al. (2016): J2000 pole and rotation period. Absolute spin phase
# is undetermined here, so use a fixed reference meridian at J2000.
PLUTO_MOON_SPIN = {
    "styx": (196., 61., 3.24), "nix": (350., 42., 1.829),
    "kerberos": (222., 72., 5.31), "hydra": (257., -24., .4295),
}


# Pole longitude/latitude (degrees), period (hours), radar reference ET,
# and phase from the Horizons Earth-target vector. The published +X axis
# lies in the sky plane and approaches Earth at each corresponding epoch.
RADAR_ROTATION_REFERENCES = {
    "hw1": (281.0, -31.0, 8.76243, 274729335.1824374, 176.842662170535),  # Magri et al. 2011, Table 3
    "betulia": (136.0, 22.0, 6.13836, 76175471.18490201, -179.243256170368),  # Magri et al. 2007, Table 6
}


COMET_FLYBY_TIMES = {
    "wild2": datetime(2004, 1, 2, 19, 21, 32, tzinfo=timezone.utc),
    "hartley2": datetime(2010, 11, 4, 13, 59, 47, 700000, tzinfo=timezone.utc),
    "tempel1": datetime(2011, 2, 15, 4, 39, 12, 417000, tzinfo=timezone.utc),
}
COMET_ATTITUDE_KERNELS = {
    "wild2": ("sdu_wild2_v01.tpc", 1000107),
    "hartley2": ("di_hartley_2_shapeset_v02.tpc", 1000041),
    "tempel1": ("sdu_tempel1_v01.tpc", 1000093),
}

# Comet-to-spacecraft unit vectors at COMET_FLYBY_TIMES, in ECLIPJ2000.
# NASA PDS reconstructed trajectories: Stardust (-29) sdu_w2_opnav.bsp
# and sdu_l_2011_t1.bsp; EPOXI (-140) dif_dixi_nav_v1.bsp.
# Use spkpos(spacecraft_id, et, "ECLIPJ2000", "NONE", comet_id).
COMET_FLYBY_DIRECTIONS = {
    "wild2": (0.36442070, 0.92601881, -0.09842115),
    "hartley2": (0.47415635, -0.67427948, -0.56614746),
    "tempel1": (-0.26754913, 0.96344987, -0.01348412),
}


@lru_cache(maxsize=64)
def ecliptic_spin_basis(longitude_deg, latitude_deg):
    longitude, latitude = np.radians((longitude_deg, latitude_deg))
    pole = np.array((np.cos(latitude) * np.cos(longitude),
                     np.cos(latitude) * np.sin(longitude), np.sin(latitude)))
    east = np.array((-np.sin(longitude), np.cos(longitude), 0.0))
    meridian = np.cross(east, pole)
    return meridian, east, pole


def ecliptic_spin_orientation(longitude_deg, latitude_deg, phase_deg):
    """Map a body-fixed mesh into the scene using an ecliptic spin pole."""
    meridian, east, pole = ecliptic_spin_basis(longitude_deg, latitude_deg)
    phase = math.radians(phase_deg)
    cosine, sine = math.cos(phase), math.sin(phase)
    body_to_ecliptic = np.column_stack((cosine * meridian + sine * east,
                                        cosine * east - sine * meridian, pole))
    return body_to_ecliptic[[0, 2, 1], :] @ LOCAL_TO_IAU


def solar_flux(distance_au: float) -> float:
    return SOLAR_FLUX_AT_1_AU / distance_au**2


class Ephemeris:
    def __init__(self, directory: Path = ASSETS / "ephemeris"):
        self.ids = BODY_IDS.copy()
        self.coverage = {}
        # key -> (epoch, expires, state, source, acceleration or None, stagger phase)
        self._display_states: dict[str, tuple] = {}
        self._orientation_epoch: float | None = None
        self._orientations_at_epoch: dict[str, np.ndarray | None] = {}
        self.orientations = set()
        self.pck_ids = {}
        self.psyche_attitude = self.itokawa_attitude = self.ryugu_attitude = False
        self.dart_attitude = self.rosetta_attitude = False
        self.comet_encounter_attitudes = {}
        self.time_available = (directory / "naif0012.tls").is_file()
        if not self.time_available:
            return

        for kernel in (directory / "naif0012.tls", directory / "gm_de440.tpc",
                       directory.parent / "pck00011.tpc", directory / "nh_arrokoth_002.tpc"):
            if kernel.is_file():
                spice.furnsh(str(kernel))
        psyche_kernel = directory / "psyche_v01.tpc"
        if psyche_kernel.is_file():
            spice.furnsh(str(psyche_kernel))
            self.psyche_attitude = True
        itokawa_kernels = tuple(directory / name for name in ("itokawa_fixed.tf", "itokawa_gaskell_n3.tpc"))
        if all(path.is_file() for path in itokawa_kernels):
            for kernel in itokawa_kernels:
                spice.furnsh(str(kernel))
            self.itokawa_attitude = True
        ryugu_kernels = tuple(directory / name for name in ("hyb2_ryugu_v01.tf", "ryugu_v10.tpc"))
        if all(path.is_file() for path in ryugu_kernels):
            for kernel in ryugu_kernels:
                spice.furnsh(str(kernel))
            self.ryugu_attitude = True
        dart_kernels = tuple(directory / name for name in ("didymos_system_008.tf", "didymos_system_15.tpc"))
        self.dart_attitude = all(path.is_file() for path in dart_kernels)
        if self.dart_attitude:
            for kernel in dart_kernels:
                spice.furnsh(str(kernel))
        for key, (filename, body_id) in COMET_ATTITUDE_KERNELS.items():
            kernel = directory / filename
            if kernel.is_file():
                spice.furnsh(str(kernel))
                epoch = self.epoch(COMET_FLYBY_TIMES[key])
                self.comet_encounter_attitudes[key] = spice.tipbod("ECLIPJ2000", body_id, epoch).T
        rosetta_kernels = tuple(directory / name for name in ("rosetta-frames.tf", "rosetta-clock.tsc"))
        self.rosetta_attitude = all(path.is_file() for path in rosetta_kernels) and any(directory.glob("rosetta-cg-*.bc"))
        if self.rosetta_attitude:
            for kernel in (*rosetta_kernels, *sorted(directory.glob("rosetta-cg-*.bc"))):
                spice.furnsh(str(kernel))
        for kernel in sorted(directory.glob("*.bsp")):
            spice.furnsh(str(kernel))
            ids = list(spice.spkobj(str(kernel)))
            if kernel.name.startswith("minor-") and len(ids) == 1:
                self.ids[kernel.stem.removeprefix("minor-")] = ids[0]
            for code in ids:
                window = spice.spkcov(str(kernel), code)
                intervals = self.coverage.setdefault(code, [])
                intervals.extend(spice.wnfetd(window, i) for i in range(spice.wncard(window)))
        for key in self.ids.keys() | {"ceres", "vesta", "eros"}:
            # Horizons SPK IDs and the IAU frame's PCK class ID can differ.
            frame = spice.namfrm(f"IAU_{key.upper()}")
            if frame:
                _, frame_class, class_id = spice.frinfo(frame)
                if frame_class == 2:
                    self.pck_ids[key] = class_id
                    if spice.bodfnd(class_id, "POLE_RA"):
                        self.orientations.add(key)

    def epoch(self, utc: datetime) -> float:
        return spice.str2et(utc.strftime("%Y-%m-%dT%H:%M:%S.%f")) if self.time_available else 0.0

    def position(self, key: str, et: float) -> tuple[np.ndarray, str] | None:
        result = self._geometric_ephemeris(key, et, spice.spkpos)
        if result is None:
            return None
        position, source = result
        return position / AU_KM, source

    def display_position(self, key: str, et: float, interval: float = .25) -> tuple[np.ndarray, str] | None:
        """Advance a display-only SPICE state for at most ``interval`` ET seconds.

        Consecutive samples give an acceleration, so the state advances on a
        parabola: over two minutes even Phobos stays within tens of metres.
        """
        if key in DART_BINARY_IDS:
            return self.position(key, et)
        samples = self._display_states
        sample = samples.get(key)
        if sample is not None:
            epoch, expires, state, source, acceleration, _ = sample
            if epoch <= et < expires:
                span = et - epoch
                velocity = state[3:] if acceleration is None else state[3:] + .5 * span * acceleration
                return (state[:3] + velocity * span) / AU_KM, source

        result = self._geometric_ephemeris(key, et, spice.spkezr)
        if result is None:
            samples.pop(key, None)
            return None
        state, source = result
        # Stagger refreshes so the catalogue does not refresh in one frame.
        phase = sample[5] if sample is not None else .14 + .056 * (len(samples) % 16)
        acceleration = None
        if sample is not None and sample[3] == source and 0. < et - sample[0] <= 4. * interval:
            acceleration = (state[3:] - sample[2][3:]) / (et - sample[0])
        if acceleration is None:
            # Refresh soon to measure an acceleration.
            interval = phase * min(interval, .25)
        elif sample[4] is None:
            interval *= phase
        # Starting a new coverage interval can replace a barycenter lookup
        # with a body-center lookup. At the start itself the new source is
        # already in use, but the end still bounds forward interpolation.
        boundaries = (edge for code in (self.ids.get(key), BARYCENTERS.get(key))
                      for start, end in self.coverage.get(code, ())
                      for edge in (start, end) if edge > et or edge == et == end)
        expires = min(et + interval, min(boundaries, default=float("inf")))
        samples[key] = et, expires, state, source, acceleration, phase
        return state[:3] / AU_KM, source

    def clear_display_positions(self) -> None:
        self._display_states.clear()

    def velocity(self, key: str, et: float) -> tuple[np.ndarray, str] | None:
        """Return geometric heliocentric ECLIPJ2000 velocity in km/s."""
        result = self._geometric_ephemeris(key, et, spice.spkezr)
        if result is None:
            return None
        state, source = result
        return state[3:], source

    def _geometric_ephemeris(self, key, et, lookup):
        if key in DART_BINARY_IDS:
            candidates = ((DART_BINARY_IDS[key], "JPL SPICE"), (HERA_BINARY_IDS[key], "ESA Hera SPICE"))
        else:
            candidates = ((self.ids.get(key), "JPL SPICE"), (BARYCENTERS.get(key), "JPL 질량중심"))
        for code, source in candidates:
            if not any(start <= et <= end for start, end in self.coverage.get(code, ())):
                continue
            try:
                values, _ = lookup(str(code), et, "ECLIPJ2000", "NONE", "SUN")
            except SpiceSPKINSUFFDATA:
                continue
            return values, source
        return None

    def orientation(self, key: str, et: float) -> np.ndarray | None:
        # Rendering and probe contact query the same epoch. Keep one epoch of
        # exact SPICE results, including bodies outside a kernel's coverage.
        if et != self._orientation_epoch:
            self._orientations_at_epoch.clear()
            self._orientation_epoch = et
        if key not in self._orientations_at_epoch:
            self._orientations_at_epoch[key] = self._compute_orientation(key, et)
        return self._orientations_at_epoch[key]

    def _compute_orientation(self, key: str, et: float) -> np.ndarray | None:
        if key in PLUTO_MOON_SPIN:
            ra, dec = np.deg2rad(PLUTO_MOON_SPIN[key][:2])
            period = PLUTO_MOON_SPIN[key][2]
            pole = np.array([np.cos(ra) * np.cos(dec), np.sin(ra) * np.cos(dec), np.sin(dec)])
            basis = spice.twovec(pole, 3, (1., 0., 0.), 1).T
            angle = 2 * np.pi * (et / (period * 86400.) % 1.)
            to_ecliptic = spice.pxform("J2000", "ECLIPJ2000", et) @ basis @ spice.rotate(-angle, 3)
        elif key == "67p" and self.rosetta_attitude:
            try:
                to_ecliptic = spice.pxform("67P/C-G_CK", "ECLIPJ2000", et)
            except SpiceNOFRAMECONNECT:
                return None
        elif key in RADAR_ROTATION_REFERENCES:
            longitude, latitude, period_hours, epoch, phase = RADAR_ROTATION_REFERENCES[key]
            turns = (et - epoch) / (period_hours * 3600)
            return ecliptic_spin_orientation(longitude, latitude, phase + 360.0 * (turns % 1.0))
        elif key in self.comet_encounter_attitudes:
            to_ecliptic = self.comet_encounter_attitudes[key]
        elif key == "psyche" and self.psyche_attitude:
            to_ecliptic = spice.pxform("PSYCHE_FIXED", "ECLIPJ2000", et)
        elif key == "itokawa" and self.itokawa_attitude:
            to_ecliptic = spice.pxform("ITOKAWA_FIXED", "ECLIPJ2000", et)
        elif key == "ryugu" and self.ryugu_attitude:
            to_ecliptic = spice.pxform("RYUGU_FIXED", "ECLIPJ2000", et)
        elif key in DART_BINARY_IDS and self.dart_attitude:
            if not any(start <= et <= end for start, end in self.coverage.get(DART_BINARY_IDS[key], ())):
                return None
            try:
                to_ecliptic = spice.pxform(f"{key.upper()}_FIXED", "ECLIPJ2000", et)
            except (SpiceNOFRAMECONNECT, SpiceSPKINSUFFDATA):
                return None
        elif key == "daphnis":
            # Cassini's historical shape solution uses zero libration about
            # the direction to Saturn. Derive that frame from the active SPK.
            if not any(start <= et <= end for start, end in self.coverage.get(635, ())):
                return None
            try:
                state, _ = spice.spkezr("635", et, "ECLIPJ2000", "NONE", "699")
            except SpiceSPKINSUFFDATA:
                return None
            to_ecliptic = spice.twovec(-state[:3], 1, np.cross(state[:3], state[3:]), 3).T
        elif key in self.orientations:
            to_ecliptic = spice.pxform(f"IAU_{key.upper()}", "ECLIPJ2000", et)
        else:
            return None
        return to_ecliptic[[0, 2, 1], :] @ LOCAL_TO_IAU

    def gravitational_parameter(self, key: str, mass_kg: float) -> float:
        if key in PLUTO_MOON_SPIN:
            # PLU060: Styx and Kerberos have upper limits rather than detections.
            return {"nix": .0015, "hydra": .0020}.get(key, 0.)
        if self.time_available:
            for code in (self.ids.get(key), self.pck_ids.get(key)):
                if code is not None and spice.bodfnd(code, "GM"):
                    _, values = spice.bodvcd(code, "GM", 1)
                    return values[0]
        return 6.67430e-20 * mass_kg

    def gravity(self, key: str, radius_km: float, mass_kg: float) -> float:
        return 1000.0 * self.gravitational_parameter(key, mass_kg) / radius_km**2

"""Heliocentric space motion for the Gaia EDR3 nearby-star catalogue."""

from pathlib import Path
import math

import numpy as np


STELLAR_MOTION_FILE = Path(__file__).resolve().parents[2] / "assets" / "science" / "gcns_motion.npz"
GAIA_EPOCH_JD = 2457389.0
KM_PER_PC = 3.085677581491367e13
KM_S_TO_PC_DAY = 86400 / KM_PER_PC
KM_S_TO_PC_MYR = KM_S_TO_PC_DAY * 365250000.0

# R^1.2 makes the volume integral of r^-1.8 exp[-(r/1.9 kpc)^2]
# regular at the origin. Tabulate the fraction of mass enclosed.
_BULGE_GRID = np.linspace(0.0, 16000.0 ** 1.2, 8193)
_BULGE_RADII = _BULGE_GRID ** (1 / 1.2)
_BULGE_WEIGHTS = np.exp(-(_BULGE_RADII / 1900.0) ** 2)
_BULGE_MASS = np.r_[0.0, np.cumsum(_BULGE_WEIGHTS[:-1] + _BULGE_WEIGHTS[1:])]


def milky_way_acceleration(positions):
    """Axisymmetric MWPotential2014 acceleration in (km/s)^2/pc, scene Y up."""
    local_radius, circular_speed = 8000.0, 220.0
    height = positions[..., 1]
    radial_squared = positions[..., 0] ** 2 + positions[..., 2] ** 2
    radius = np.maximum(np.sqrt(radial_squared + height**2), 1e-3)
    force_norm = circular_speed**2 / local_radius

    vertical = np.sqrt(height**2 + 280.0**2)
    disk_denominator = (radial_squared + (3000.0 + vertical) ** 2) ** 1.5
    disk_mass = .6 * force_norm * (local_radius**2 + 3280.0**2) ** 1.5 / local_radius
    disk = -positions * (disk_mass / disk_denominator)[..., None]
    disk[..., 1] *= (3000.0 + vertical) / vertical

    ratio = radius / 16000.0
    halo_mass = .35 * force_norm * local_radius**2 / (math.log1p(.5) - .5 / 1.5)
    halo = halo_mass * (np.log1p(ratio) - ratio / (1.0 + ratio))
    enclosed = np.interp(radius, _BULGE_RADII, _BULGE_MASS)
    reference = np.interp(local_radius, _BULGE_RADII, _BULGE_MASS)
    bulge = .05 * force_norm * local_radius**2 * enclosed / reference
    return disk - positions * ((halo + bulge) / radius**3)[..., None]


def integrate_nearby_orbits(reference, heliocentric_velocity, galactic_center, elapsed_myr):
    """Advance complete stellar states and the Sun with velocity Verlet."""
    sun = -np.asarray(galactic_center, dtype=float)
    inward = -sun[[0, 2]]
    inward /= np.linalg.norm(inward)
    tangential = np.array((-inward[1], inward[0]))
    circular = np.sqrt(np.dot(milky_way_acceleration(sun)[[0, 2]], -sun[[0, 2]]))
    # Schönrich et al. (2010) U, V and W relative to the local standard of rest.
    planar = 11.1 * inward + (circular + 12.24) * tangential
    solar_velocity = np.array((planar[0], 7.25, planar[1]))
    position = np.vstack((sun, reference + sun))
    velocity = np.vstack((solar_velocity, heliocentric_velocity + solar_velocity))
    steps = max(1, math.ceil(abs(elapsed_myr) / .20))
    dt = elapsed_myr / steps * KM_S_TO_PC_MYR
    acceleration = milky_way_acceleration(position)
    for _ in range(steps):
        position += (velocity + acceleration * (.5 * dt)) * dt
        next_acceleration = milky_way_acceleration(position)
        velocity += (acceleration + next_acceleration) * (.5 * dt)
        acceleration = next_acceleration
    return position[1:] - position[0]


def icrs_velocity(distance, ra, dec, pmra, pmdec, radial):
    """Convert proper motions and line-of-sight velocity to ICRS km/s."""
    ra, dec = np.deg2rad(ra), np.deg2rad(dec)
    ca, sa, cd, sd = np.cos(ra), np.sin(ra), np.cos(dec), np.sin(dec)
    sight = np.stack((ca * cd, sa * cd, sd), axis=-1)
    east = np.stack((-sa, ca, np.zeros_like(ra)), axis=-1)
    north = np.stack((-ca * sd, -sa * sd, cd), axis=-1)
    tangential = (distance * 0.004740470463)[..., None]
    icrs = tangential * (east * pmra[..., None] + north * pmdec[..., None])
    icrs += sight * np.nan_to_num(radial)[..., None]
    return icrs


def galactic_velocity(distance, ra, dec, pmra, pmdec, radial):
    """Convert ICRS proper motion and available radial velocities to Galactic km/s."""
    from .galaxy import ICRS_TO_GALACTIC

    return icrs_velocity(distance, ra, dec, pmra, pmdec, radial) @ ICRS_TO_GALACTIC.T

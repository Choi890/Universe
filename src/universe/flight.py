"""Newtonian, massless-probe dynamics in a heliocentric Cartesian frame."""

import math

import numpy as np


def heliocentric_acceleration(position, centers, gravitational_parameters, radii):
    offsets = centers - position
    distances = np.linalg.norm(offsets, axis=1)
    # Continue the field smoothly inside a homogeneous sphere. The flight
    # controller handles surface contact separately from the field calculation.
    local = offsets / np.maximum(distances, radii)[:, None] ** 3
    from_sun = np.linalg.norm(centers, axis=1)
    indirect = np.divide(centers, from_sun[:, None] ** 3,
                         out=np.zeros_like(centers), where=from_sun[:, None] > 0)
    return gravitational_parameters @ (local - indirect)


def compound_surface_offset(relative_position, offsets, frames):
    """Project an interior point along a ray from the shared body center."""
    length = np.linalg.norm(relative_position)
    direction = relative_position / length if length > 1e-12 else np.array([1., 0., 0.])
    local_start = np.einsum("nij,nj->ni", frames, -offsets)
    local_direction = frames @ direction
    a = np.sum(local_direction**2, axis=1)
    b = np.sum(local_start * local_direction, axis=1)
    c = np.sum(local_start**2, axis=1) - 1.
    discriminant = b**2 - a * c
    exits = (-b + np.sqrt(np.maximum(0., discriminant))) / a
    return direction * np.max(exits[discriminant >= 0.])


def propagate_probe(position, velocity, initial_centers, final_centers, mu, radii, seconds, *,
                    contact_frames=None, compound_contacts=None, terrain_contacts=None):
    """Advance by velocity Verlet. Compound lobes share an interior body center."""
    if contact_frames is None:
        contact_frames = np.eye(3)[None, :, :] / radii[:, None, None]
    contact_bodies = np.arange(len(radii))
    contact_offsets = np.zeros_like(initial_centers)
    if compound_contacts:
        regular = np.array([index not in compound_contacts for index in contact_bodies])
        contact_bodies = np.concatenate([contact_bodies[regular], *(
            np.full(len(offsets), index) for index, (offsets, _) in compound_contacts.items()
        )])
        contact_offsets = np.concatenate([contact_offsets[regular], *(
            offsets for offsets, _ in compound_contacts.values()
        )])
        contact_frames = np.concatenate([contact_frames[regular], *(
            frames for _, frames in compound_contacts.values()
        )])
    clearance = np.linalg.norm(initial_centers - position, axis=1)
    # Include bodies of unknown mass in contact tests only.
    known_mass = mu > 0
    periods_squared = np.maximum(clearance[known_mass], radii[known_mass]) ** 3 / mu[known_mass]
    orbit_time = np.sqrt(periods_squared.min(initial=np.inf))
    steps = max(1, math.ceil(seconds / min(15.0, 0.025 * orbit_time)))
    step = seconds / steps
    acceleration = heliocentric_acceleration(position, initial_centers, mu, radii)
    previous_centers = initial_centers
    for index in range(1, steps + 1):
        centers = initial_centers + (final_centers - initial_centers) * (index / steps)
        next_position = position + velocity * step + 0.5 * acceleration * step**2
        relative_start = position - previous_centers
        relative_step = (next_position - position) - (centers - previous_centers)
        local_start = np.einsum("nij,nj->ni", contact_frames, relative_start[contact_bodies] - contact_offsets)
        local_step = np.einsum("nij,nj->ni", contact_frames, relative_step[contact_bodies])
        # Test the swept segment in each body's moving frame. The nearest
        # approach separates the small contact radius from the long segment.
        lengths = np.linalg.norm(local_step, axis=1)
        unit = np.divide(local_step, lengths[:, None], out=np.zeros_like(local_step),
                         where=lengths[:, None] > 0)
        along = -np.einsum("ij,ij->i", local_start, unit)
        perpendicular = local_start + along[:, None] * unit
        chord_squared = 1.0 - np.einsum("ij,ij->i", perpendicular, perpendicular)
        entry = along - np.sqrt(np.maximum(0, chord_squared))
        inside = np.linalg.norm(local_start, axis=1) <= 1.0
        crosses = (chord_squared >= 0) & (entry >= 0) & (entry <= lengths)
        times = np.divide(entry, lengths, out=np.full_like(entry, np.inf), where=crosses & (lengths > 0))
        times[inside] = 0
        terrain_hit = None
        if terrain_contacts:
            for body, trace in terrain_contacts.items():
                times[contact_bodies == body] = np.inf
                result = trace(relative_start[body], relative_step[body])
                if result is not None and (terrain_hit is None or result[0] < terrain_hit[0]):
                    terrain_hit = (*result, body)
        first = times.min(initial=np.inf)
        if terrain_hit is not None and terrain_hit[0] <= first:
            _, offset, body = terrain_hit
            return final_centers[body] + offset, np.zeros(3), body
        if np.isfinite(first):
            primary = int(np.argmin(times))
            body = int(contact_bodies[primary])
            if inside[primary] and compound_contacts and body in compound_contacts:
                offset = compound_surface_offset(relative_start[body], *compound_contacts[body])
                return final_centers[body] + offset, np.zeros(3), body
            radial = local_start[primary] + times[primary] * local_step[primary]
            norm = np.linalg.norm(radial)
            direction = radial / norm if norm else np.array([1.0, 0.0, 0.0])
            offset = np.linalg.solve(contact_frames[primary], direction)
            return final_centers[body] + contact_offsets[primary] + offset, np.zeros(3), body
        next_acceleration = heliocentric_acceleration(next_position, centers, mu, radii)
        velocity = velocity + 0.5 * (acceleration + next_acceleration) * step
        position, acceleration = next_position, next_acceleration
        previous_centers = centers
    return position, velocity, None

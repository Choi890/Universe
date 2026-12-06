"""Reference ellipsoids and measured radial grids for the globe meshes."""

import atexit
from functools import cache
from pathlib import Path
import re

import numpy as np
from PIL import Image


SCIENCE_DIR = Path(__file__).resolve().parents[2] / "assets" / "science"
MOON_MODEL_DIR = SCIENCE_DIR.parent / "models" / "moons"
ENCELADUS_DSK = SCIENCE_DIR / "enceladus_park_256.bds"
ROSETTA_LOW_DSK = SCIENCE_DIR / "67p_rosetta_6k.bds"
ROSETTA_HIGH_DSK = SCIENCE_DIR / "67p_rosetta_199k.bds"
TERRAIN_DSKS = {
    "arrokoth": (SCIENCE_DIR / "mu69_porter_2024_v01.bds", 20.),
    "didymos": (SCIENCE_DIR / "didymos_g_09309mm_spc_0000n00000_v003.bds", .45),
    "dimorphos": (SCIENCE_DIR / "dimorphos_g_01940mm_spc_0000n00000_v004.bds", .093),
    "67p": (ROSETTA_HIGH_DSK if ROSETTA_HIGH_DSK.is_file() else ROSETTA_LOW_DSK, 2.643),
    # Rounded-up bounds enclose every vertex in the corresponding kernel.
    "enceladus": (ENCELADUS_DSK, 260.),
    "ceres": (SCIENCE_DIR / "ceres_dawn_256.bds", 490.),
    "vesta": (SCIENCE_DIR / "vesta_dawn_256.bds", 295.),
    "phobos": (SCIENCE_DIR / "phobos_gaskell_512.bds", 14.),
    "deimos": (SCIENCE_DIR / "deimos_005.bds", 9.),
    # NEAR's EROS_FIXED and IAU_EROS share PCK class ID 2000433.
    "eros": (SCIENCE_DIR / "eros_near_512.bds", 18.),
}
EARTH_EQUATOR_KM = 6378.1366
EARTH_POLE_KM = 6356.7519
NAIF_IDS = {
    "mercury": 199, "venus": 299, "earth": 399, "mars": 499,
    "jupiter": 599, "saturn": 699, "uranus": 799, "neptune": 899,
    "pluto": 999, "ceres": 2000001, "vesta": 2000004, "eros": 2000433,
    "moon": 301, "phobos": 401, "deimos": 402,
    "io": 501, "europa": 502, "ganymede": 503, "callisto": 504,
    "mimas": 601, "enceladus": 602, "tethys": 603, "dione": 604, "rhea": 605, "titan": 606, "hyperion": 607, "iapetus": 608, "phoebe": 609,
    "janus": 610, "epimetheus": 611, "helene": 612, "telesto": 613, "calypso": 614,
    "atlas": 615, "prometheus": 616, "pandora": 617,
    "pan": 618, "daphnis": 635,
    "ariel": 701, "umbriel": 702, "titania": 703, "oberon": 704, "miranda": 705, "triton": 801,
    "larissa": 807, "proteus": 808, "charon": 901,
}
# New Horizons imaging and approach photometry, Porter et al. (2025), Fig. 2.
PLUTO_MOON_RADII = {
    "styx": (5.5, 3.0, 2.5), "nix": (24.5, 17.0, 14.5),
    "kerberos": (7.5, 4.0, 3.5), "hydra": (27.0, 19.0, 14.0),
}
# Approximate lobe offsets and semiaxes in scene-local kilometres.
KERBEROS_LOBE_CENTERS = np.array([[-2., 0., 0.], [3.6, 0., 0.]])
KERBEROS_LOBE_AXES = np.array([[5.5, 3.5, 4.], [3.9, 2.35, 2.7]])


def kerberos_surface(directions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two intersecting lobes constrained by the observed outer dimensions."""
    # The fitted envelope is 15 x 8 x 7 km. Lobe offsets and widths are
    # approximate, using the resolved LORRI silhouette for the asymmetry.
    centers, axes = KERBEROS_LOBE_CENTERS, KERBEROS_LOBE_AXES
    rays = directions[..., None, :] / axes
    offsets = centers / axes
    a = np.sum(rays**2, axis=-1)
    b = np.sum(rays * offsets, axis=-1)
    c = np.sum(offsets**2, axis=-1) - 1
    distances = (b + np.sqrt(b**2 - a * c)) / a
    lobe = np.argmax(distances, axis=-1)
    position = directions * np.max(distances, axis=-1)[..., None]
    normal = (position - centers[lobe]) / axes[lobe]**2
    return position / PLUTO_MOON_RADII["kerberos"][0], normal


@cache
def open_surface_dsk(path):
    import spiceypy as spice

    handle = spice.dasopr(str(path))
    atexit.register(spice.dascls, handle)
    return handle, spice.dlabfs(handle)


@cache
def read_body_fixed_plates(path):
    lines = path.read_text(encoding="ascii").splitlines()
    v_rows = [line[2:] for line in lines if line.startswith("v ")]
    f_rows = [line[2:] for line in lines if line.startswith("f ")]
    # One bulk numpy conversion is far faster than splitting millions of tokens in Python.
    vertices = np.fromstring(" ".join(v_rows), dtype=np.float32, sep=" ").reshape(len(v_rows), -1)
    corners = re.sub(r"/\S*", "", " ".join(f_rows))
    plates = np.fromstring(corners, dtype=np.int32, sep=" ").reshape(len(f_rows), -1) - 1
    return vertices, plates


@cache
def body_fixed_plate_bound(path):
    vertices, _ = read_body_fixed_plates(path)
    return float(np.linalg.norm(vertices.astype(float), axis=1).max())


@cache
def moon_plate_collision_mesh(path):
    from .ephemeris import LOCAL_TO_IAU

    vertices, plates = read_body_fixed_plates(path)
    local = vertices.astype(float) @ LOCAL_TO_IAU
    a, b, c = local[plates].transpose(1, 0, 2)
    return a, b - a, c - a


def moon_plate_contact(start, step, *, to_world, path):
    """Trace the first crossing of the rendered body-fixed triangle mesh."""
    bound = body_fixed_plate_bound(path)
    squared_length = step @ step
    closest = float(np.clip(-(start @ step) / squared_length, 0., 1.)) if squared_length else 0.
    if np.linalg.norm(start + closest * step) > bound:
        return None
    corners, first_edges, second_edges = moon_plate_collision_mesh(path)
    local_start, local_step = start @ to_world, step @ to_world

    def intersect(origin, direction):
        p = np.cross(direction, second_edges)
        det = np.einsum("ij,ij->i", p, first_edges)
        valid = np.abs(det) > 1e-12
        inv = np.divide(1., det, out=np.zeros_like(det), where=valid)
        offset = origin - corners
        u = np.einsum("ij,ij->i", offset, p) * inv
        q = np.cross(offset, first_edges)
        v = (q @ direction) * inv
        t = np.einsum("ij,ij->i", second_edges, q) * inv
        hits = t[valid & (u >= -1e-10) & (v >= -1e-10) & (u + v <= 1. + 1e-10) & (t >= 0.)]
        return hits.min(initial=np.inf)

    radius = np.linalg.norm(local_start)
    if radius <= bound:
        radial = local_start / radius if radius else np.array([1., 0., 0.])
        surface_radius = 2 * bound - intersect(2 * bound * radial, -radial)
        if radius <= surface_radius:
            return 0., to_world @ (radial * surface_radius)
    if squared_length:
        fraction = intersect(local_start, local_step)
        if fraction <= 1.:
            return float(fraction), start + fraction * step
    return None


def dsk_surface_contact(start, step, *, to_world, key):
    """Intersect a heliocentric kilometre segment with a body's terrain plates."""
    from .ephemeris import LOCAL_TO_IAU
    import spiceypy as spice

    squared_length = step @ step
    fraction = float(np.clip(-(start @ step) / squared_length, 0., 1.)) if squared_length else 0.
    path, bound = TERRAIN_DSKS[key]
    if np.linalg.norm(start + fraction * step) > bound:
        return None
    handle, segment = open_surface_dsk(path)
    to_iau = LOCAL_TO_IAU @ to_world.T
    origin, direction = to_iau @ start, to_iau @ step
    radius = np.linalg.norm(origin)
    # Radial inside/outside classification assumes a star-shaped body.
    # A contact binary can have empty space along a ray inside its bound.
    if radius <= bound and key not in {"67p", "arrokoth"}:
        radial = origin / radius if radius else np.array([1., 0., 0.])
        _, surface, found = spice.dskx02(handle, segment, 2 * bound * radial, -radial)
        if found and radius <= np.linalg.norm(surface):
            return 0., to_iau.T @ surface
    if squared_length:
        _, hit, found = spice.dskx02(handle, segment, origin, direction)
        if found:
            fraction = float(((hit - origin) @ direction) / squared_length)
            if 0. <= fraction <= 1.:
                return fraction, to_iau.T @ hit
    return None


def rosetta_direct_sunlight(surface_local_km, sun_local_direction):
    """Test the centre ray to the Sun from a 67P surface contact."""
    import spiceypy as spice

    from .ephemeris import LOCAL_TO_IAU

    handle, segment = open_surface_dsk(TERRAIN_DSKS["67p"][0])
    direction = LOCAL_TO_IAU @ sun_local_direction
    direction /= np.linalg.norm(direction)
    point = LOCAL_TO_IAU @ surface_local_km
    # Put the ray origin outside the shape. The first intersection should
    # coincide with the landing site unless nearer terrain blocks the Sun.
    origin = point + 2 * TERRAIN_DSKS["67p"][1] * direction
    _, hit, found = spice.dskx02(handle, segment, origin, -direction)
    return not found or (hit - point) @ direction <= 0.001


def load_reference_radii() -> dict[str, tuple[float, float, float]]:
    kernel = SCIENCE_DIR / "pck00011.tpc"
    if not kernel.is_file():
        return PLUTO_MOON_RADII.copy()
    data = "\n".join(
        section.split(r"\begintext", 1)[0]
        for section in kernel.read_text(encoding="ascii").split(r"\begindata")[1:]
    )
    radii = {
        int(body_id): (float(x), float(y), float(z))
        for body_id, x, y, z in re.findall(
            r"BODY(\d+)_RADII\s*=\s*\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\)", data
        )
    }
    return {**PLUTO_MOON_RADII, **{key: radii[body_id] for key, body_id in NAIF_IDS.items() if body_id in radii}}


PLUTO_REFERENCE_KM = 1188.3
CHARON_REFERENCE_KM = 606.0


@cache
def load_radial_grid(key: str) -> np.ndarray | None:
    if key in {"ceres", "vesta"} and (path := SCIENCE_DIR / f"{key}_dawn_radius_km.npy").is_file():
        return np.load(path, allow_pickle=False) / {"ceres": 487.3, "vesta": 289.}[key]
    if key == "earth" and (path := SCIENCE_DIR / "earth_etopo_elevation.npz").is_file():
        with np.load(path, allow_pickle=False) as data:
            elevation = data["elevation_m"]
        height = elevation.shape[0]
        latitude = np.pi * (.5 - (np.arange(height) + .5) / height)
        geodetic = earth_geodetic_latitude(latitude)
        rows = np.clip((.5 - geodetic / np.pi) * height - .5, 0., height - 1)
        north = rows.astype(int)
        south = np.minimum(north + 1, height - 1)
        fraction = (rows - north).astype(np.float32)[:, None]
        heights = elevation[north] * (1 - fraction) + elevation[south] * fraction
        ellipsoid = 1. / np.hypot(np.cos(latitude) / EARTH_EQUATOR_KM,
                                  np.sin(latitude) / EARTH_POLE_KM)
        # The ETOPO vertical reference is the geoid. At globe scale its
        # undulation relative to the reference ellipsoid is omitted.
        return ((ellipsoid[:, None] + heights * .001) / EARTH_EQUATOR_KM).astype(np.float32)
    if key == "venus_radar":
        return load_radial_grid("venus")
    if key == "venus" and (path := SCIENCE_DIR / "venus_magellan_elevation.npz").is_file():
        with np.load(path, allow_pickle=False) as data:
            metres = data["elevation_m"]
        radii = metres.astype(np.float32) * .001 + 6051.
        radii[metres == -32768] = 6051.8
        return radii / 6051.8
    if key == "mercury" and (path := SCIENCE_DIR / "mercury_mdis_elevation.npz").is_file():
        with np.load(path, allow_pickle=False) as data:
            return (data["elevation_m"].astype(np.float32) * .001 + 2439.4) / 2440.53
    if key == "enceladus" and (path := SCIENCE_DIR / "enceladus_radius_km.npy").is_file():
        return np.load(path, allow_pickle=False) / 256.6
    if key == "titan" and (path := SCIENCE_DIR / "titan_cassini_elevation.npz").is_file():
        with np.load(path, allow_pickle=False) as data:
            return (2575.0 + data["elevation_m"] * .001) / 2575.15
    if key in {"pluto", "charon"} and (path := SCIENCE_DIR / f"{key}_new_horizons_elevation.npz").is_file():
        # New Horizons DEMs (Schenk et al. 2018) above the IAU reference sphere.
        reference = PLUTO_REFERENCE_KM if key == "pluto" else CHARON_REFERENCE_KM
        with np.load(path, allow_pickle=False) as data:
            return (reference + data["elevation_m"].astype(np.float32) * .001) / reference
    if key == "moon" and (path := SCIENCE_DIR / "ldem_16_uint.tif").is_file():
        with Image.open(path) as image:
            return (np.asarray(image, dtype=np.float32) * .0005 + 1727.4) / 1737.4
    if key == "moon" and (path := SCIENCE_DIR / "ldem_4.tif").is_file():
        with Image.open(path) as image:
            return (np.asarray(image, dtype=np.float64) + 1737.4) / 1737.4
    if key == "mars":
        for filename, ppd in (("megr90n000eb.img", 16), ("megr90n000cb.img", 4)):
            path = SCIENCE_DIR / filename
            if path.is_file():
                radius_m = np.fromfile(path, dtype=">i2").reshape(180 * ppd, 360 * ppd).astype(np.float32)
                radius_m += 3_396_000
                radius_m /= 3_396_190
                # MOLA starts at 0°E. The Viking color map is centered on 0°.
                return np.roll(radius_m, 180 * ppd, axis=1)
    return None


def sample_radial_grid(grid: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    height, width = grid.shape
    x = u * width - 0.5
    y = np.clip(v * height - 0.5, 0, height - 1)
    x0 = np.floor(x).astype(int)
    y0 = y.astype(int)
    y1 = np.minimum(y0 + 1, height - 1)
    wx = x - x0
    wy = y - y0
    return (
        (1 - wy) * ((1 - wx) * grid[y0, x0 % width] + wx * grid[y0, (x0 + 1) % width])
        + wy * ((1 - wx) * grid[y1, x0 % width] + wx * grid[y1, (x0 + 1) % width])
    )


def earth_geodetic_latitude(geocentric):
    return np.arctan2(np.sin(geocentric) * EARTH_EQUATOR_KM**2,
                      np.cos(geocentric) * EARTH_POLE_KM**2)


@cache
def radial_collision_grid(key):
    reference_km = {"moon": 1737.4, "mars": 3396.19, "mercury": 2440.53,
                    "venus": 6051.8, "earth": EARTH_EQUATOR_KM, "titan": 2575.15,
                    "pluto": PLUTO_REFERENCE_KM, "charon": CHARON_REFERENCE_KM}.get(key)
    if reference_km is None:
        return None
    grid = load_radial_grid(key)
    if grid is None:
        return None
    kilometres = grid * reference_km
    return kilometres, float(kilometres.max()), min(
        2 * np.pi / grid.shape[1], np.pi / grid.shape[0],
    ) * float(kilometres.min()) / 4


def radial_grid_contact(start, step, *, to_world, terrain):
    """Find the first sampled crossing of a rotating body's radial terrain."""
    grid, outer_radius, spacing = terrain
    length = np.linalg.norm(step)
    if length:
        direction = step / length
        closest = -(start @ direction)
        perpendicular = start + closest * direction
        chord_squared = outer_radius**2 - perpendicular @ perpendicular
        if chord_squared < 0:
            return None
        chord = np.sqrt(chord_squared)
        low, high = max(0., closest - chord), min(length, closest + chord)
        if high < low:
            return None
        travel = np.linspace(low, high, max(1, int(np.ceil((high - low) / spacing))) + 1)
    elif np.linalg.norm(start) <= outer_radius:
        direction, travel = np.zeros(3), np.zeros(1)
    else:
        return None

    def sample(offsets):
        points = (start + offsets[..., None] * direction) @ to_world
        distance = np.linalg.norm(points, axis=-1)
        rays = np.divide(points, distance[..., None], out=np.zeros_like(points), where=distance[..., None] > 0)
        rays[distance == 0, 0] = 1.
        u = np.arctan2(rays[..., 2], rays[..., 0]) / (2 * np.pi) % 1.
        v = np.arccos(np.clip(rays[..., 1], -1., 1.)) / np.pi
        surface = sample_radial_grid(grid, u, v)
        surface[v == 0.] = grid[0].mean()
        surface[v == 1.] = grid[-1].mean()
        return distance - surface, rays, surface

    crossings = np.flatnonzero(sample(travel)[0] <= 0)
    if not crossings.size:
        return None
    first = crossings[0]
    entered = travel[first]
    if first:
        outside = travel[first - 1]
        for _ in range(18):
            midpoint = (outside + entered) / 2
            if sample(np.array([midpoint]))[0][0] <= 0:
                entered = midpoint
            else:
                outside = midpoint
    _, rays, surface = sample(np.array([entered]))
    return float(entered / length) if length else 0., to_world @ (rays[0] * surface[0])


def globe_geometry(
    segments: int,
    rings: int,
    radii: tuple[float, float, float] = (1.0, 1.0, 1.0),
    radial_grid: np.ndarray | None = None,
    *,
    bilobed: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    u = np.linspace(0.0, 1.0, segments + 1)
    v = np.linspace(0.0, 1.0, rings + 1)
    phi, theta = np.meshgrid(u * np.pi * 2, v * np.pi)
    directions = np.stack(
        (np.cos(phi) * np.sin(theta), np.cos(theta), np.sin(phi) * np.sin(theta)), axis=-1
    )
    directions[[0, -1], :, 0::2] = 0.0
    directions[:, -1] = directions[:, 0]
    if bilobed:
        vertices, normals = kerberos_surface(directions)
    elif radial_grid is None:
        x, y, z = radii
        axes = np.array([x, z, y], dtype=float) / x  # IAU Z is the scene's vertical Y.
        vertices = directions * axes
        normals = directions / axes
    else:
        radius = sample_radial_grid(radial_grid, u[None, :], v[:, None])
        radius[0] = radial_grid[0].mean()
        radius[-1] = radial_grid[-1].mean()
        vertices = directions * radius[:, :, None]
        normals = directions.copy()
        ring_points = vertices[:, :-1]
        east = np.roll(ring_points, -1, axis=1) - np.roll(ring_points, 1, axis=1)
        south = ring_points[2:] - ring_points[:-2]
        normals[1:-1, :-1] = np.cross(east[1:-1], south)
        normals[:, -1] = normals[:, 0]
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    uvs = np.stack(np.meshgrid(u, 1.0 - v), axis=-1)
    return vertices.reshape(-1, 3), normals.reshape(-1, 3), uvs.reshape(-1, 2)

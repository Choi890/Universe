"""Voxelize the four base-free clouds in NASA/STScI's Pillars of Creation STL.

The offline converter requires SciPy; the running app uses the bundled grid.
"""

import argparse
from pathlib import Path
import struct
from urllib.parse import quote
from urllib.request import urlopen

import numpy as np
from scipy.ndimage import binary_closing, binary_fill_holes, gaussian_filter


SOURCE = ("https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/printable/"
          "pillars-of-creation/" + quote("Pillars of Creation (positions).stl", safe=""))
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "science" / "pillars_of_creation.npz"
GRID_SIZE = 224


def voxelize(data):
    face_count, = struct.unpack_from("<I", data, 80)
    faces = np.dtype([("normal", "<f4", 3), ("xyz", "<f4", (3, 3)), ("flag", "<u2")])
    triangles = np.frombuffer(data, offset=84, dtype=faces, count=face_count)["xyz"][:, :, (0, 2, 1)].copy()
    triangles[:, :, 2] *= -1
    flat = triangles.reshape(-1, 3)
    low, high = flat.min(axis=0), flat.max(axis=0)
    flat -= (low + high) * .5
    flat *= GRID_SIZE * .76 / max(high - low)
    flat += GRID_SIZE * .5
    a, b, c = triangles.transpose((1, 0, 2))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    rng = np.random.default_rng(16)
    weights = area.astype(np.float64)
    weights /= weights.sum()
    occupancy = np.zeros((GRID_SIZE, GRID_SIZE, GRID_SIZE), dtype=bool)
    for _ in range(12):
        indexes = rng.choice(len(area), size=400_000, p=weights)
        u, v = rng.random((2, len(indexes))).astype(np.float32)
        outside = u + v > 1
        u[outside], v[outside] = 1 - u[outside], 1 - v[outside]
        surface = (a[indexes] + u[:, None] * (b[indexes] - a[indexes]) +
                   v[:, None] * (c[indexes] - a[indexes])).astype(np.intp)
        x, y, z = surface.T
        occupancy[z, y, x] = True
    closed = binary_closing(occupancy, iterations=2)
    filled = binary_fill_holes(occupancy | closed)
    density = gaussian_filter(filled.astype(np.float32), sigma=.9)
    return np.rint(density * 255).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stl", type=Path, help="Use a previously downloaded NASA/STScI positioning STL")
    args = parser.parse_args()
    if args.stl:
        data = args.stl.read_bytes()
    else:
        with urlopen(SOURCE, timeout=60) as response:
            data = response.read()
    grid = voxelize(data)
    np.savez_compressed(OUTPUT, density=grid)
    print(f"{GRID_SIZE}³ cells, {np.count_nonzero(grid):,} occupied")


if __name__ == "__main__":
    main()

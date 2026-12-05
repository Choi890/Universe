"""Convert the Chandra Cassiopeia A ejecta, jets, and compact source into an emissive grid."""

import argparse
import io
from pathlib import Path
import re
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from scipy.ndimage import gaussian_filter


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ("https://www.chandra.harvard.edu/graphics/resources/illustrations/3d_files/"
          "CasA_supernova_remnant-ascii_vtks.zip")
OUTPUT = ROOT / "assets" / "science" / "cassiopeia_a_volume.npz"
SIDE = 192
SHELL_LAYERS = ("fekcorr", "newar", "newhetg", "newopt", "newsi")
FEATURE_LAYERS = ("newjets", "cco")
LAYERS = SHELL_LAYERS + FEATURE_LAYERS
# Representative colors for the published layer geometries, not spectra.
LAYER_COLORS = ((.22, 1, .35), (1, .52, .14), (.35, .65, 1), (.9, .35, .48), (1, .92, .34),
                (.66, .42, 1), (.9, .96, 1))


def triangles_from_vtk(data):
    points = re.search(rb"^POINTS (\d+) float\s*\n", data, re.M)
    strips = re.search(rb"^TRIANGLE_STRIPS (\d+) (\d+)\s*\n", data, re.M)
    if points is None or strips is None:
        raise ValueError("Expected ASCII VTK points and triangle strips")
    xyz = np.fromstring(data[points.end():strips.start()].decode("ascii"), sep=" ").reshape(-1, 3)
    end = data.index(b"CELL_DATA ", strips.end())
    indices = np.fromstring(data[strips.end():end].decode("ascii"), sep=" ", dtype=np.intp)
    if len(xyz) != int(points[1]) or len(indices) != int(strips[2]):
        raise ValueError("Incomplete VTK surface")
    faces = []
    cursor = 0
    for _ in range(int(strips[1])):
        stop = cursor + 1 + indices[cursor]
        strip = indices[cursor + 1:stop]
        if len(strip) >= 3:
            faces.append(np.lib.stride_tricks.sliding_window_view(strip, 3))
        cursor = stop
    if cursor != len(indices):
        raise ValueError("Incomplete VTK triangle strips")
    return xyz[np.concatenate(faces)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.archive:
        data = args.archive.read_bytes()
    else:
        with urlopen(SOURCE, timeout=45) as response:
            data = response.read()
    with ZipFile(io.BytesIO(data)) as archive:
        members = {Path(name).name: name for name in archive.namelist()}
        layers = [
            triangles_from_vtk(archive.read(members[f"{layer}-ascii.vtk"])) for layer in LAYERS
        ]
    rgba = render_layers(layers, LAYER_COLORS, len(SHELL_LAYERS))
    np.savez_compressed(OUTPUT, rgba=rgba, source=SOURCE, layers=LAYERS, colors=LAYER_COLORS)
    print(f"{sum(map(len, layers)):,} source triangles; {np.count_nonzero(rgba[..., 3]):,} emitting cells")


def render_layers(layers, colors, scale_layers):
    # Keep the shell's original frame and scale when adding the smaller layers.
    shell = layers[:scale_layers]
    low = np.min([layer.min(axis=(0, 1)) for layer in shell], axis=0)
    high = np.max([layer.max(axis=(0, 1)) for layer in shell], axis=0)
    center, scale = (high + low) / 2, (SIDE - 12) / (high - low).max()
    rng = np.random.default_rng(204)
    radiance = np.zeros((SIDE, SIDE, SIDE, 4), dtype=np.float32)
    for triangles, color in zip(layers, colors, strict=True):
        coordinates = (triangles - center) * scale + SIDE / 2
        if coordinates.min() < 0 or coordinates.max() >= SIDE:
            raise ValueError("A source structure lies outside the shell grid")
        a, b, c = coordinates.transpose(1, 0, 2)
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        selected = rng.choice(len(area), 960_000, p=area / area.sum())
        uv = rng.random((2, len(selected)))
        outside = uv.sum(axis=0) > 1
        uv[:, outside] = 1 - uv[:, outside]
        u, v = uv[:, :, None]
        surface = a[selected] + u * (b[selected] - a[selected]) + v * (c[selected] - a[selected])
        x, y, z = surface.astype(np.intp).T
        occupancy = np.zeros((SIDE, SIDE, SIDE), dtype=np.float32)
        occupancy[z, y, x] = 1
        density = gaussian_filter(occupancy, sigma=0.85)
        for channel, weight in enumerate((*color, 1)):
            radiance[..., channel] += density * weight
    radiance /= np.maximum(radiance[..., 3:4], 1)
    return np.rint(radiance * 255).astype(np.uint8)


if __name__ == "__main__":
    main()

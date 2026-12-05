"""Register the published SHAP7 region labels to the two Rosetta DSK meshes."""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import spiceypy as spice
from scipy.spatial import cKDTree

SOURCE = (
    "https://data.mendeley.com/public-files/datasets/2845znt54k/files/"
    "d6036dad-ade7-4645-afc1-6f8e86c36a4e/file_downloaded"
)
SOURCE_SHA256 = "9af9fbedcdc04046786a1c3cb614938245f39cacba69639ba1847fa50fb1e963"
SCIENCE = Path(__file__).resolve().parents[1] / "assets" / "science"


def load_regions(raw):
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("SHAP7 region source checksum mismatch")
    points, polygons = raw.decode("ascii").split("POINTS", 1)[1].split("POLYGONS", 1)
    polygons, cells = polygons.split("CELL_DATA", 1)
    vertices = np.fromstring(points.split("\n", 1)[1], dtype=float, sep=" ").reshape(-1, 3)
    faces = np.fromstring(polygons.split("\n", 1)[1], dtype=int, sep=" ").reshape(-1, 4)
    labels = np.fromstring(cells.split("LOOKUP_TABLE default\n", 1)[1], dtype=int, sep=" ")
    if len(faces) != len(labels) or not np.all(faces[:, 0] == 3):
        raise ValueError("Expected one region code per triangle")
    return vertices[faces[:, 1:]].mean(axis=1), labels.astype(np.uint8)


def dsk_centers(path):
    handle = spice.dasopr(str(path))
    try:
        segment = spice.dlabfs(handle)
        if spice.dskgd(handle, segment).frmcde != -1000012000:
            raise ValueError(f"Unexpected body-fixed frame in {path}")
        vertex_count, plate_count = spice.dskz02(handle, segment)
        vertices = spice.dskv02(handle, segment, 1, vertex_count)
        plates = spice.dskp02(handle, segment, 1, plate_count) - 1
        return vertices[plates].mean(axis=1)
    finally:
        spice.dascls(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vtk", type=Path, help="Read the archived regional VTK from disk")
    args = parser.parse_args()
    if args.vtk:
        raw = args.vtk.read_bytes()
    else:
        with urlopen(SOURCE, timeout=30) as response:
            raw = response.read()
    centers, labels = load_regions(raw)
    tree = cKDTree(centers)
    result = {}
    for resolution in ("199k", "6k"):
        distances, indices = tree.query(dsk_centers(SCIENCE / f"67p_rosetta_{resolution}.bds"))
        result[f"region_{resolution}"] = labels[indices]
        result[f"match_distance_m_{resolution}"] = (distances * 1000).astype(np.float32)
        print(f"{resolution}: {len(indices)} facets, median {np.median(distances) * 1000:.1f} m, "
              f"95th percentile {np.quantile(distances, 0.95) * 1000:.1f} m")
    np.savez_compressed(SCIENCE / "67p_shap7_regions.npz", **result)


if __name__ == "__main__":
    main()

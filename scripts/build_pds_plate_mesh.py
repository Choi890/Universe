"""Convert an archived body-fixed PDS OBJ into a packed Panda3D mesh."""

import argparse
from pathlib import Path

import numpy as np
from panda3d.core import Filename, NodePath

from universe.ephemeris import LOCAL_TO_IAU
from universe.main import SolarSystemScene


def columns(path, prefix, dtype):
    with path.open(encoding="ascii") as source:
        return np.loadtxt((line[2:] for line in source if line.startswith(prefix)),
                          dtype=dtype, ndmin=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("radius_km", type=float)
    args = parser.parse_args()
    vertices = columns(args.source, "v ", np.float32)
    plates = columns(args.source, "f ", np.int32)
    if vertices.shape[1] != 3 or plates.shape[1] != 3 or plates.min() < 1 or plates.max() > len(vertices):
        raise ValueError("Expected a triangular OBJ with one-based vertex indices")
    vertices = (vertices @ LOCAL_TO_IAU / args.radius_km).astype(np.float32)
    model = NodePath(SolarSystemScene.terrain_geom_node(args.output.stem, vertices, plates[:, [0, 2, 1]] - 1))
    output = args.output.with_suffix(".part")
    if not model.writeBamFile(Filename.fromOsSpecific(str(output.resolve()))):
        raise OSError(f"Could not write {output}")
    output.replace(args.output)
    print(f"{args.output}: {len(vertices):,} vertices, {len(plates):,} triangles")


if __name__ == "__main__":
    main()

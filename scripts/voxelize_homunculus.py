"""Convert the published Homunculus or SN 1006 STL to a display volume."""

import argparse
import struct
from urllib.request import urlopen

import numpy as np

from voxelize_cassiopeia import ROOT, render_layers

SOURCE = ("https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/printable/"
          "eta-carinae-homunculus-nebula/Eta%20Carinae%20Homunculus%20Nebula.stl")
OUTPUT = ROOT / "assets" / "science" / "homunculus_volume.npz"
SN1006_SOURCE = "https://www.chandra.si.edu/deadstar/images/SN1006_EJECTA_FullGlobe.stl"
SN1006_OUTPUT = OUTPUT.with_name("sn1006_volume.npz")
SHOCK_SOURCE = ("https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/printable/"
                "sn-1006/Blast%20quarter%20globe.stl")
SHOCK_OUTPUT = OUTPUT.with_name("sn1006_shock_volume.npz")


def load_triangles(source):
    with urlopen(source, timeout=45) as response:
        data = response.read()
    count, = struct.unpack_from("<I", data, 80)
    if len(data) != 84 + count * 50:
        raise ValueError("Unexpected binary STL length")
    face = np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attributes", "<u2")])
    return np.frombuffer(data, dtype=face, offset=84, count=count)["vertices"][:, :, [0, 2, 1]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--sn1006", action="store_true", help="Convert the full Chandra SN 1006 ejecta mesh")
    target.add_argument("--sn1006-shock", action="store_true", help="Convert the published SN 1006 shock sector")
    args = parser.parse_args()
    if args.sn1006_shock:
        source, output, color = SHOCK_SOURCE, SHOCK_OUTPUT, (.30, .67, 1.0)
    elif args.sn1006:
        source, output, color = SN1006_SOURCE, SN1006_OUTPUT, (.5, .67, 1.0)
    else:
        source, output, color = SOURCE, OUTPUT, (1.0, .64, .38)
    triangles = load_triangles(source)
    if args.sn1006_shock:
        # STL Z maps to scene Y. Remove the two flat closing faces made by
        # slicing the mesh for printing, retaining only supplied geometry.
        x_cut = np.all(np.isclose(triangles[..., 0], 0.0, atol=1e-4), axis=1)
        y_cut = np.all(np.isclose(triangles[..., 1], triangles[..., 1].max(), atol=1e-4), axis=1)
        if not np.any(x_cut) or not np.any(y_cut):
            raise ValueError("The SN 1006 STL no longer has the expected cut planes")
        triangles = triangles[~(x_cut | y_cut)]
    rgba = render_layers([triangles], [color], 1)
    _, axes = np.linalg.eigh(np.cov(triangles.reshape(-1, 3).T))
    np.savez_compressed(output, rgba=rgba, source=source, model_axis=axes[:, -1])
    print(f"{len(triangles):,} triangles; {np.count_nonzero(rgba[..., 3]):,} emitting cells")


if __name__ == "__main__":
    main()

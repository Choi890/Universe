"""Pack the USGS Cassini GTDR tensioned-spline elevation grid for the renderer.

Source: https://astrogeology.usgs.gov/search/map/titan_cassini_gtdr_data
Pass the downloaded gtdr-data.zip as the sole argument.
"""

import argparse
import gzip
from pathlib import Path
from zipfile import ZipFile

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()

    # The PDS labels give 8 pixels/degree and sample offsets of -.5 and
    # 1439.5 from 180 degrees west. Columns advance east, rows go south.
    with ZipFile(args.archive) as archive:
        halves = [
            np.frombuffer(gzip.decompress(archive.read(
                f"gtdr-data/GTIED00N{tile}_T077_V01.IMG.gz"
            )), dtype="<f4", offset=5760).reshape(1440, 1440)
            for tile in ("090", "270")
        ]
    elevation = np.concatenate(halves, axis=1)
    if not np.all(np.isfinite(elevation)) or np.max(np.abs(elevation)) >= 2575000:
        raise ValueError("Unexpected missing or invalid Titan elevation")
    output = Path(__file__).resolve().parents[1] / "assets/science/titan_cassini_elevation.npz"
    np.savez_compressed(output, elevation_m=elevation)


if __name__ == "__main__":
    main()

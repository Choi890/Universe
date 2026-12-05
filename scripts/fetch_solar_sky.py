"""Prepare NASA SVS's galactic-coordinate light map for the solar scene.

Requires OpenEXR only when regenerating the bundled PNG.
"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
import OpenEXR
from PIL import Image


SOURCE = "https://svs.gsfc.nasa.gov/vis/a000000/a004800/a004851/milkyway_2020_4k_gal.exr"
DESTINATION = Path(__file__).resolve().parents[1] / "assets" / "science" / "solar_sky_nasa_svs.png"


def convert(source):
    with OpenEXR.File(str(source)) as image:
        linear = image.channels()["RGB"].pixels.astype(np.float32)
    if linear.shape != (2048, 4096, 3):
        raise ValueError(f"Unexpected NASA SVS image dimensions: {linear.shape}")
    # An adjustable display exposure with an achromatic black point.
    display = np.power(np.maximum(linear - .009, 0.0), .81)
    Image.fromarray(np.rint(np.clip(display, 0, 1) * 255).astype(np.uint8)).save(DESTINATION)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exr", type=Path)
    args = parser.parse_args()
    if args.exr:
        convert(args.exr)
    else:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "galactic_light.exr"
            urlretrieve(SOURCE, source)
            convert(source)


if __name__ == "__main__":
    main()

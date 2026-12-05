"""Prepare the MESSENGER global elevation product for the Mercury globe."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
from PIL import Image

from fetch_nasa_surfaces import ASSET_DIR


PRODUCT_URL = "https://planetarymaps.usgs.gov/mosaic/Mercury_Messenger_USGS_DEM_Global_665m_v2.tif"


def read_contiguous_dem(source: Path, expected_size):
    Image.MAX_IMAGE_PIXELS = 300_000_000
    with Image.open(source) as image:
        width, height = image.size
        offsets = image.tag_v2[273]
        if ((width, height) != expected_size or image.tag_v2[259] != 1
                or image.tag_v2[258] != (16,) or image.tag_v2[339] != (2,)
                or len(offsets) != height or not np.all(np.diff(offsets) == width * 2)):
            raise ValueError("Unexpected elevation GeoTIFF layout")
    with source.open("rb") as stream:
        order = {b"II": "<", b"MM": ">"}[stream.read(2)]
    return np.memmap(source, mode="r", dtype=f"{order}i2", offset=offsets[0], shape=(height, width))


def build_radius_grid(source: Path):
    samples = read_contiguous_dem(source, (23040, 11520))
    height, width = samples.shape
    elevation = np.empty((height // 4, width // 4), dtype="<i2")
    for row in range(0, height, 64):
        block = samples[row:row + 64]
        if np.any(block == -32768):
            raise ValueError("Unexpected missing MESSENGER elevation samples")
        averaged = block.reshape(-1, 4, width // 4, 4).mean(axis=(1, 3))
        elevation[row // 4:row // 4 + len(averaged)] = np.rint(averaged).astype("<i2")
    # The GeoTIFF is centered on 180°E and the globe's UV map on 0°E.
    np.savez_compressed(ASSET_DIR / "science/mercury_mdis_elevation.npz",
                        elevation_m=np.roll(elevation, width // 8, axis=1))


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        source = Path(directory) / "mercury_dem.tif"
        urlretrieve(PRODUCT_URL, source)
        build_radius_grid(source)

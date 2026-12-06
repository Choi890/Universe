"""Prepare the New Horizons global elevation models for the Pluto and Charon globes.

USGS Astrogeology, Pluto and Charon New Horizons Global DEMs (300 m/pixel,
Schenk et al. 2018). The unobserved southern latitudes carry no samples; they
are filled at the reference radius with a smooth seam into measured terrain.
"""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
from PIL import Image

from fetch_nasa_surfaces import ASSET_DIR


PRODUCTS = {
    "pluto": ("https://planetarymaps.usgs.gov/mosaic/Pluto_NewHorizons_Global_DEM_300m_Jul2017_16bit.tif",
              (24888, 12444), (4096, 2048)),
    "charon": ("https://planetarymaps.usgs.gov/mosaic/Charon_NewHorizons_Global_DEM_300m_Jul2017_16bit.tif",
               (12693, 6347), (2048, 1024)),
}
MISSING = -32768


def read_contiguous_dem(source: Path, expected_size):
    Image.MAX_IMAGE_PIXELS = None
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


def block_mean(samples, size):
    """Average valid samples into a coarser grid, returning sums and counts."""
    height, width = samples.shape
    out_width, out_height = size
    columns = np.linspace(0, width, out_width + 1).astype(int)[:-1]
    rows = np.linspace(0, height, out_height + 1).astype(int)
    total = np.zeros((out_height, out_width))
    count = np.zeros((out_height, out_width))
    for index in range(out_height):
        block = np.asarray(samples[rows[index]:rows[index + 1]])
        valid = block != MISSING
        values = np.where(valid, block, 0).astype(np.float64)
        total[index] = np.add.reduceat(values.sum(axis=0), columns)
        count[index] = np.add.reduceat(valid.sum(axis=0), columns)
    return total, count


def box(grid, radius, axis):
    if axis == 1:  # longitude wraps
        padded = np.concatenate((grid[:, -radius:], grid, grid[:, :radius]), axis=1)
    else:  # latitude stops at the poles
        padded = np.pad(grid, ((radius, radius), (0, 0)), mode="edge")
    cumulative = np.insert(np.cumsum(padded, axis=axis), 0, 0.0, axis=axis)
    span = 2 * radius + 1
    upper = np.take(cumulative, np.arange(span, cumulative.shape[axis]), axis=axis)
    lower = np.take(cumulative, np.arange(0, cumulative.shape[axis] - span), axis=axis)
    return (upper - lower) / span


def blur(grid, radius):
    """Three box passes per axis, close to a Gaussian."""
    for _ in range(3):
        grid = box(box(grid, radius, 1), radius, 0)
    return grid


def fill_unobserved(total, count):
    observed = count > 0
    elevation = np.where(observed, total / np.maximum(count, 1), 0.0)
    # Normalized convolution carries measured terrain a short way into the gap,
    # then relaxes to the reference radius (zero elevation).
    radius = max(2, elevation.shape[1] // 256)
    weight = blur(observed.astype(float), radius)
    carried = blur(np.where(observed, elevation, 0.0), radius) / np.maximum(weight, 1e-6)
    blend = np.clip(weight * 2, 0, 1)
    return np.where(observed, elevation, carried * blend), observed


def build(key, source: Path):
    _, expected, size = PRODUCTS[key]
    total, count = block_mean(read_contiguous_dem(source, expected), size)
    elevation, observed = fill_unobserved(total, count)
    np.savez_compressed(ASSET_DIR / f"science/{key}_new_horizons_elevation.npz",
                        elevation_m=np.rint(elevation).astype("<i2"), observed=observed)
    print(f"{key}: {size[0]}x{size[1]}, observed {observed.mean():.0%}, "
          f"{elevation.min():.0f}..{elevation.max():.0f} m")


if __name__ == "__main__":
    local = dict(zip(PRODUCTS, (Path(arg) for arg in sys.argv[1:])))
    with TemporaryDirectory() as directory:
        for key, (url, _, _) in PRODUCTS.items():
            source = local.get(key)
            if source is None:
                source = Path(directory) / f"{key}_dem.tif"
                urlretrieve(url, source)
            build(key, source)

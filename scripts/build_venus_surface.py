"""Prepare the original-resolution Magellan altimetry grid for Venus."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np

from build_mercury_surface import read_contiguous_dem
from fetch_nasa_surfaces import ASSET_DIR


PRODUCT_URL = "https://planetarymaps.usgs.gov/mosaic/Venus_Magellan_Topography_Global_4641m_v02.tif"


def build_radius_grid(source: Path):
    elevation = read_contiguous_dem(source, (8192, 4096))
    # The projected domain runs from -180°E to 180°E and already matches UVs.
    np.savez_compressed(ASSET_DIR / "science/venus_magellan_elevation.npz", elevation_m=elevation)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        source = Path(directory) / "venus_dem.tif"
        urlretrieve(PRODUCT_URL, source)
        build_radius_grid(source)

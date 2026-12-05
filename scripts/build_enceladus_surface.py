"""Build a Cassini radius grid and map for the Enceladus globe."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
from PIL import Image
import spiceypy as spice

from fetch_nasa_surfaces import ASSET_DIR, download


DSK_PATH = "science/enceladus_park_256.bds"
DSK_URL = ("https://naif.jpl.nasa.gov/pub/naif/CASSINI/misc/enceladus_park2023/"
           "cas_enceladus_ssd_spc_0256icq_v2.bds")
MOSAIC_URL = "https://planetarymaps.usgs.gov/mosaic/Enceladus_Cassini_mosaic_global_110m.tif"


def build_radius_grid():
    download((DSK_PATH, DSK_URL))
    kernel = str(ASSET_DIR / DSK_PATH)
    spice.furnsh(kernel)
    width, height = 2048, 1024
    longitude = (np.arange(width) + .5) * (2 * np.pi / width) - np.pi
    latitude = np.pi / 2 - (np.arange(height) + .5) * (np.pi / height)
    radii = np.empty((height, width), dtype="<f4")
    try:
        for start in range(0, height, 32):
            lon, lat = np.meshgrid(longitude, latitude[start:start + 32])
            rays = np.stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)), axis=-1)
            rays = rays.reshape(-1, 3)
            points, found = spice.dskxv(False, "ENCELADUS", [20122], 0., "IAU_ENCELADUS", 400. * rays, -rays)
            if not np.all(found):
                raise ValueError("Cassini DSK did not cover every sample")
            radii[start:start + 32] = np.linalg.norm(points, axis=1).reshape(-1, width)
    finally:
        spice.unload(kernel)
    np.save(ASSET_DIR / "science/enceladus_radius_km.npy", radii, allow_pickle=False)


def build_mosaic(source):
    with Image.open(source) as image:
        if image.size != (14401, 7201) or image.mode != "L":
            raise ValueError(f"Unexpected Cassini mosaic format: {image.size} {image.mode}")
        # The source starts at 0°E. Drop the duplicated endpoint and put 0°E
        # at texture center to match the globe's IAU frame.
        west = image.crop((7200, 0, 14400, 7200))
        east = image.crop((0, 0, 7200, 7200))
        mosaic = Image.new("L", (14400, 7200))
        mosaic.paste(west, (0, 0))
        mosaic.paste(east, (7200, 0))
        mosaic.save(ASSET_DIR / "textures/enceladus_cassini.jpg", quality=95)


if __name__ == "__main__":
    build_radius_grid()
    with TemporaryDirectory() as directory:
        source = Path(directory) / "enceladus.tif"
        urlretrieve(MOSAIC_URL, source)
        build_mosaic(source)

"""Prepare Dawn shape kernels and registered surface maps for the renderer."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen, urlretrieve

import numpy as np
from PIL import Image
import spiceypy as spice

from fetch_nasa_surfaces import ASSET_DIR, URLS, download


CERES_MAP = "https://dawngis.dlr.de/data/Ceres/mosaics/HAMO/clear/Ceres_HAMO_mosaic_global.tif"
VESTA_TILES = ("https://trek.nasa.gov/tiles/Vesta/EQ/Vesta_Dawn_HAMO_TrueClr_DLR_global_74ppd_IAU/"
               "1.0.0/default/default028mm/3")


def build_radius_grid(key, surface_id):
    relative = f"science/{key}_dawn_256.bds"
    download((relative, URLS[relative]))
    path = str(ASSET_DIR / relative)
    spice.furnsh(path)
    width, height = 2048, 1024
    longitude = (np.arange(width) + .5) * (2 * np.pi / width) - np.pi
    latitude = np.pi / 2 - (np.arange(height) + .5) * (np.pi / height)
    radii = np.empty((height, width), dtype="<f4")
    try:
        for start in range(0, height, 32):
            lon, lat = np.meshgrid(longitude, latitude[start:start + 32])
            rays = np.stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)), axis=-1)
            rays = rays.reshape(-1, 3)
            points, found = spice.dskxv(False, key.upper(), [surface_id], 0., f"IAU_{key.upper()}",
                                        1000. * rays, -rays)
            if not np.all(found):
                raise ValueError(f"Incomplete Dawn shape coverage for {key}")
            radii[start:start + 32] = np.linalg.norm(points, axis=1).reshape(-1, width)
    finally:
        spice.unload(path)
    np.save(ASSET_DIR / f"science/{key}_dawn_radius_km.npy", radii, allow_pickle=False)


def build_ceres_map(source):
    Image.MAX_IMAGE_PIXELS = 300_000_000
    with Image.open(source) as image:
        if image.size != (21093, 10546):
            raise ValueError(f"Unexpected Dawn Ceres mosaic size: {image.size}")
        resized = image.resize((8192, 4096), Image.Resampling.LANCZOS)
    registered = Image.new("L", resized.size)
    registered.paste(resized.crop((4096, 0, 8192, 4096)), (0, 0))
    registered.paste(resized.crop((0, 0, 4096, 4096)), (4096, 0))
    registered.save(ASSET_DIR / "textures/ceres_dawn.jpg", quality=95)


def build_vesta_map():
    def fetch(tile):
        row, column = tile
        with urlopen(f"{VESTA_TILES}/{row}/{column}.jpg", timeout=25) as response:
            with Image.open(BytesIO(response.read())) as image:
                if image.size != (256, 256):
                    raise ValueError(f"Unexpected Dawn Vesta tile size: {image.size}")
                return tile, image.convert("RGB")

    mosaic = Image.new("RGB", (4096, 2048))
    with ThreadPoolExecutor(max_workers=8) as executor:
        for (row, column), image in executor.map(fetch, ((y, x) for y in range(8) for x in range(16))):
            mosaic.paste(image, (column * 256, row * 256))
    mosaic.save(ASSET_DIR / "textures/vesta_dawn.jpg", quality=95)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        source = Path(directory) / "ceres.tif"
        urlretrieve(CERES_MAP, source)
        build_ceres_map(source)
    build_vesta_map()
    build_radius_grid("ceres", 20109)
    build_radius_grid("vesta", 20102)

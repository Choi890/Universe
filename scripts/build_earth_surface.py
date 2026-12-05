"""Build a global land and ice elevation grid from NOAA ETOPO 2022."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
from netCDF4 import Dataset
from scipy.ndimage import label

from fetch_nasa_surfaces import ASSET_DIR


PRODUCT_URL = ("https://oceanwatch.pifsc.noaa.gov/erddap/griddap/"
               "ETOPO_2022_v1_60s.nc?z%5B1:4:10797%5D%5B1:4:21597%5D")


def flatten_open_ocean(elevation):
    regions, count = label(elevation <= 0)
    sizes = np.bincount(regions.ravel(), minlength=count + 1)
    sizes[0] = 0
    ocean = {int(sizes.argmax())}
    seam = np.unique(regions[:, [0, -1]], axis=0)
    seam = seam[(seam != 0).all(axis=1)]
    while True:
        connected = set(seam[np.isin(seam, tuple(ocean)).any(axis=1)].ravel()) | ocean
        if connected == ocean:
            break
        ocean = connected
    elevation[np.isin(regions, tuple(ocean))] = 0


def build_radius_grid(source: Path):
    with Dataset(source) as data:
        latitude = np.asarray(data["latitude"][:])
        longitude = np.asarray(data["longitude"][:])
        raw = data["z"][:]
        if np.ma.is_masked(raw) or raw.shape != (2700, 5400):
            raise ValueError("Unexpected ETOPO download")
        elevation = np.asarray(raw)
    flatten_open_ocean(elevation)
    # Regrid onto regularly spaced cell centers in [-180°, 180°).
    target_lon = (np.arange(elevation.shape[1]) + .5) / 15 - 180
    target_lat = 90 - (np.arange(elevation.shape[0]) + .5) / 15
    rows = np.array([np.interp(target_lon, longitude, row, period=360)
                     for row in elevation], dtype=np.float32)
    surface = np.array([np.interp(target_lat, latitude, column)
                        for column in rows.T]).T
    np.savez_compressed(ASSET_DIR / "science/earth_etopo_elevation.npz",
                        elevation_m=np.rint(surface).astype("<i2"))


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        source = Path(directory) / "earth_etopo.nc"
        urlretrieve(PRODUCT_URL, source)
        build_radius_grid(source)

"""Fetch a bounded sample of Gaia DR4 astrometry from the ESA Gaia Archive."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np


ARCHIVE = "https://gea.esac.esa.int/tap-server/tap/sync"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "science" / "gaia_dr4_nearby.npz"
FIELDS = "source_id,ref_epoch,ra,dec,parallax,parallax_error,phot_g_mean_mag,bp_rp,pmra,pmdec,radial_velocity"


def fetch_sky_sector(sector):
    # Gaia source IDs encode the nested HEALPix index in the high bits.
    lo, hi = sector << 59, (sector + 1) << 59
    query = f"""
    SELECT TOP 1250 {FIELDS} FROM gaiadr4.gaia_source
    WHERE source_id >= {lo} AND source_id < {hi}
    AND parallax BETWEEN 2 AND 7 AND phot_g_mean_mag BETWEEN 10 AND 11
    AND parallax_over_error > 25 AND ruwe < 1.4 AND bp_rp IS NOT NULL
    """
    params = urlencode(dict(REQUEST="doQuery", LANG="ADQL", FORMAT="csv", QUERY=query))
    with urlopen(f"{ARCHIVE}?{params}", timeout=60) as response:
        header, *rows = response.read().splitlines()
    if header.decode("ascii") != FIELDS:
        raise ValueError(f"Unexpected Gaia response for sector {sector}.")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Use an existing response to the archive query.")
    args = parser.parse_args()
    if args.csv is not None:
        table = np.genfromtxt(args.csv, delimiter=",", names=True, dtype=None, encoding="utf-8")
    else:
        with ThreadPoolExecutor(max_workers=3) as workers:
            rows = [row for sector in workers.map(fetch_sky_sector, range(12)) for row in sector]
        table = np.genfromtxt(BytesIO(b"\n".join([FIELDS.encode(), *rows])), delimiter=",",
                              names=True, dtype=None, encoding="utf-8")
    table = np.atleast_1d(table)
    fields = "ref_epoch ra dec parallax parallax_error phot_g_mean_mag bp_rp".split()
    if not len(table) or not all(np.isfinite(table[name]).all() for name in fields):
        raise ValueError("The Gaia archive response contains missing or invalid astrometry.")
    if len(np.unique(table["source_id"])) != len(table) or np.any(table["parallax"] <= 0):
        raise ValueError("Unexpected duplicate sources or nonpositive parallax.")
    if not np.all(table["ref_epoch"] == 2017.5):
        raise ValueError("Expected Gaia DR4 reference epoch 2017.5.")
    motion = {name: table[name].astype(float) for name in ("pmra", "pmdec", "radial_velocity")}
    np.savez_compressed(OUTPUT, source_id=table["source_id"], **{name: table[name] for name in fields}, **motion)
    print(f"Saved {len(table):,} Gaia DR4 sources to {OUTPUT}")


if __name__ == "__main__":
    main()

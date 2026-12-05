"""Fetch published Gaia DR3 / Hipparcos-2 identifiers for the bright-star overlay."""

from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree

import numpy as np


SCIENCE = Path(__file__).resolve().parents[1] / "assets" / "science"
QUERY = "SELECT source_id,original_ext_source_id,number_of_neighbours FROM gaiadr3.hipparcos2_best_neighbour"


def main(cache=None):
    if cache is None:
        params = urlencode(dict(QUERY=QUERY, REQUEST="doQuery", LANG="ADQL", FORMAT="votable", MAXREC=150000))
        with urlopen(f"https://gaia.aip.de/tap/sync?{params}", timeout=90) as response:
            raw = response.read()
    else:
        raw = cache.read_bytes()
    document = ElementTree.fromstring(raw)
    status = document.findall(".//{*}INFO[@name='QUERY_STATUS']")
    if not status or any(item.get("value") != "OK" for item in status):
        raise ValueError("Gaia TAP result was incomplete")
    rows = document.findall(".//{*}TABLEDATA/{*}TR")
    if len(rows) < 90_000:
        raise ValueError(f"Gaia TAP returned only {len(rows):,} crossmatches")
    pairs = np.array([[int(value.text) for value in row] for row in rows], dtype=np.int64)
    ids = np.loadtxt(SCIENCE / "hipparcos.tsv", usecols=0, dtype=np.int64)
    source, hip, neighbours = pairs.T
    unique_source, counts = np.unique(source, return_counts=True)
    unique_hip, hip_counts = np.unique(hip, return_counts=True)
    keep = ((neighbours == 1) & np.isin(source, unique_source[counts == 1])
            & np.isin(hip, unique_hip[hip_counts == 1]) & np.isin(hip, ids))
    temporary = SCIENCE / "hipparcos_gaia.part.npz"
    np.savez_compressed(temporary, hip_ids=hip[keep], gaia_ids=source[keep])
    temporary.replace(SCIENCE / "hipparcos_gaia.npz")
    print(f"{len(rows):,} source rows, {keep.sum():,} unambiguous bright-star crossmatches")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) == 2 else None)

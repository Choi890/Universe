"""Join published GCNS proper motions to the installed star catalogue by source ID."""

import argparse
import csv
import io
import math
from pathlib import Path
import time
from urllib.parse import urlencode, urljoin
from urllib.request import urlopen
from xml.etree import ElementTree

import numpy as np

from fetch_galaxy import DATA_FILE, vizier
from universe.stellar_motion import STELLAR_MOTION_FILE, galactic_velocity

GAIA_TAP = "https://gaia.aip.de/tap/async"
RADIAL_QUERY = (
    "SELECT TOP 400000 source_id, radial_velocity, radial_velocity_error FROM gaiadr3.gaia_source "
    "WHERE parallax > 8 AND radial_velocity IS NOT NULL"
)


def fetch_dr3_radial():
    params = urlencode(dict(QUERY=RADIAL_QUERY, LANG="ADQL", REQUEST="doQuery", RESPONSEFORMAT="csv",
                            PHASE="RUN")).encode()
    with urlopen(GAIA_TAP, params, timeout=40) as response:
        job = response.url.rstrip("/")
    print(f"Gaia DR3 crossmatch job: {job}", flush=True)
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        with urlopen(f"{job}/phase", timeout=30) as response:
            phase = response.read().decode().strip()
        if phase == "COMPLETED":
            with urlopen(f"{job}/results", timeout=30) as response:
                results = ElementTree.fromstring(response.read())
            link = next(value for node in results.iter() if node.get("id") == "csv"
                        for key, value in node.attrib.items() if key.endswith("}href"))
            with urlopen(urljoin(f"{job}/results", link), timeout=90) as response:
                return response.read()
        if phase in {"ERROR", "ABORTED"}:
            raise ValueError(f"Gaia DR3 crossmatch ended with {phase}: {job}")
        time.sleep(5)
    raise TimeoutError(f"Gaia DR3 crossmatch is still pending: {job}")


def dr3_radial_velocities(cache):
    cached_file = cache / "gcns-dr3-radial.csv" if cache is not None else None
    raw = cached_file.read_bytes() if cached_file and cached_file.is_file() else fetch_dr3_radial()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames != ["source_id", "radial_velocity", "radial_velocity_error"]:
        raise ValueError("The Gaia DR3 query did not return the expected fields")
    result = {}
    for row in reader:
        identifier = int(row["source_id"])
        speed = float(row["radial_velocity"])
        error = float(row["radial_velocity_error"] or "nan")
        if identifier in result:
            raise ValueError(f"Duplicate Gaia DR3 radial velocity for {identifier}")
        if math.isfinite(speed) and math.isfinite(error) and error > 0:
            result[identifier] = speed, error
    if len(result) < 80_000 or reader.line_num >= 400_001:
        raise ValueError(f"Incomplete Gaia DR3 radial velocities: {len(result):,}")
    return result


def main(cache=None, *, gcns_only=False):
    fields = "GaiaEDR3,RA_ICRS,DE_ICRS,pmRA,pmDE,RV,e_RV"
    with np.load(DATA_FILE, allow_pickle=False) as catalog:
        ids = catalog["star_ids"]
        distance = catalog["star_details"][:, 3]
    indices = {int(identifier): index for index, identifier in enumerate(ids)}
    measurements = np.full((len(ids), 6), np.nan)
    seen = set()
    for identifier, *columns in vizier("J/A+A/649/A6/table1c", fields, cache, "gcns-motion-with-error.tsv"):
        if not identifier.isdigit() or int(identifier) not in indices:
            continue
        index = indices[int(identifier)]
        if index in seen:
            raise ValueError(f"Duplicate GCNS astrometry for {identifier}")
        seen.add(index)
        measurements[index] = [float(value) if value else np.nan for value in columns]
    if len(seen) != len(ids) or not np.isfinite(measurements[:, :4]).all():
        raise ValueError(f"Incomplete GCNS astrometry: {len(seen):,} of {len(ids):,} entries")
    dr3 = np.zeros(len(ids), dtype=bool)
    if not gcns_only:
        for identifier, measurement in dr3_radial_velocities(cache).items():
            if identifier in indices:
                index = indices[identifier]
                measurements[index, 4:] = measurement
                dr3[index] = True
    velocities = galactic_velocity(distance, *measurements[:, :5].T).astype(np.float32)
    radial = np.isfinite(measurements[:, 4])
    temporary = STELLAR_MOTION_FILE.with_suffix(".part.npz")
    np.savez_compressed(temporary, star_ids=ids, velocities=velocities, radial_measured=radial,
                        radial_velocity=measurements[:, 4].astype(np.float32),
                        radial_error=measurements[:, 5].astype(np.float32), radial_dr3=dr3)
    temporary.replace(STELLAR_MOTION_FILE)
    print(f"{len(ids):,} proper motions, {radial.sum():,} radial velocities ({dr3.sum():,} from Gaia DR3)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", nargs="?", type=Path)
    parser.add_argument("--gcns-only", action="store_true", help="Use velocities and errors already adopted by GCNS")
    args = parser.parse_args()
    main(args.cache, gcns_only=args.gcns_only)

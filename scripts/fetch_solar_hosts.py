"""Fetch host-star visual magnitudes and sky coordinates from NASA Exoplanet Archive."""

import csv
import io
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


SOURCE = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
QUERY = (
    "select hostname,ra,dec,sy_dist,sy_vmag,sy_bmag from pscomppars "
    "where ra is not null and dec is not null and sy_dist>0 and sy_vmag is not null"
)
DESTINATION = Path(__file__).resolve().parents[1] / "assets" / "science" / "solar_hosts.csv"


def main():
    url = f"{SOURCE}?{urlencode({'query': QUERY, 'format': 'csv'})}"
    with urlopen(url, timeout=45) as response:
        rows = csv.DictReader(io.StringIO(response.read().decode("utf-8")))
        hosts = {}
        for row in rows:
            hosts.setdefault(row["hostname"], row)
    if len(hosts) < 3000:
        raise RuntimeError(f"Incomplete NASA Exoplanet Archive response: {len(hosts)} hosts.")
    with DESTINATION.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=("hostname", "ra", "dec", "sy_dist", "sy_vmag", "sy_bmag"))
        writer.writeheader()
        writer.writerows(hosts[name] for name in sorted(hosts))
    print(f"Saved {len(hosts):,} host stars to {DESTINATION}")


if __name__ == "__main__":
    main()

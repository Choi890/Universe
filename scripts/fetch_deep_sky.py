"""Download Cosmicflows-4 and published Virgo/Fornax member distances."""

import csv
import html
from pathlib import Path
import re
from urllib.request import Request, urlopen

import numpy as np


VIZIER = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
FORNAX = "https://iopscience.iop.org/article/10.1088/0004-637X/694/1/556"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "science" / "deep_sky.npz"


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "curl/8.13.0"}), timeout=45) as response:
        return response.read().decode("utf-8")


def vizier(source, parameters=""):
    url = f"{VIZIER}?-source={source}&-out.max=unlimited&{parameters}"
    lines = [line for line in fetch(url).splitlines() if line.strip() and not line.startswith("#")]
    if len(lines) < 4:
        raise RuntimeError(f"No rows for {source}")
    return list(csv.DictReader([lines[0], *lines[3:]], delimiter="\t"))


def distance_mpc(modulus):
    return 10 ** ((float(modulus) - 25) / 5)


def main():
    flows_rows = vizier("J/ApJ/944/94/groups", "-out=1PGC,Ngal,DMzp,RAJ2000,DEJ2000")
    flows = [(float(row["RAJ2000"]), float(row["DEJ2000"]), distance_mpc(row["DMzp"]),
              int(row["Ngal"])) for row in flows_rows
             if row["DMzp"].strip() and float(row["DMzp"]) > 0]
    virgo_rows = vizier("J/ApJ/655/144/table1", "-out.all&-out.add=_RAJ,_DEJ")
    virgo = [(float(row["_RA"]), float(row["_DE"]), distance_mpc(row["m-M"]))
             for row in virgo_rows if row["m-M"].strip() and row["_RA"].strip()
             and 30.5 < float(row["m-M"]) < 31.8]
    fcc = {int(row["FCC"]): (float(row["_RAJ2000"]), float(row["_DEJ2000"]))
           for row in vizier("VII/180/p2tbl2", "-out=FCC&-out.add=_RAJ,_DEJ")
           if row["_RAJ2000"].strip()}
    paper = fetch(FORNAX)
    table = next(part for part in re.findall(r"<table\b[^>]*>[\s\S]*?</table>", paper) if "FCC213" in part)
    fornax = []
    for row in re.findall(r"<tr\b[^>]*>[\s\S]*?</tr>", table):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", cell)).strip() for cell in
                 re.findall(r"<td\b[^>]*>([\s\S]*?)</td>", row)]
        if cells and (match := re.match(r"FCC\s*(\d+)", cells[0])):
            item = int(match[1])
            distance = re.match(r"[0-9.]+", cells[4])
            if item in fcc and distance:
                fornax.append((*fcc[item], float(distance[0])))
    if len(flows) < 35_000 or len(virgo) < 75 or len(fornax) < 30:
        raise RuntimeError("One of the source tables was incomplete")
    np.savez_compressed(OUTPUT, flows=np.array(flows, dtype=np.float32),
                        virgo=np.array(virgo, dtype=np.float32), fornax=np.array(fornax, dtype=np.float32))
    print(f"{len(flows):,} Cosmicflows entries, {len(virgo)} Virgo distances, {len(fornax)} Fornax distances")


if __name__ == "__main__":
    main()

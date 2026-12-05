"""Fetch the NASA Exoplanet Archive measurements used by the 3D system view."""

import csv
import io
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


ARCHIVE = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
QUERY = (
    "select hostname,pl_name,pl_orbsmax,pl_rade,pl_orbper,pl_orbeccen,pl_orbincl,pl_orbincllim,"
    "st_rad,st_radlim,st_teff,st_lum,st_lumlim,pl_bmasse,pl_bmasselim,pl_bmassprov,pl_radelim,"
    "st_mass,st_masslim,pl_orbperlim,pl_orbsmaxlim,pl_rade_reflink,pl_bmasse_reflink,"
    "discoverymethod,pl_orbeccenlim,ra,dec "
    "from pscomppars"
)
TIMING_QUERY = (
    "select pl_name,pl_orbper,pl_orbeccen,pl_orblper,pl_tranmid,pl_tsystemref,pl_orbincl,pl_orbincllim "
    "from ps where default_flag=1 and tran_flag=1 and ttv_flag=0 "
    "and pl_tranmid>2400000 and pl_orbper>0 and pl_orbeccen>=0 and pl_orbeccen<1"
)
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "science" / "planet_systems.json"
AU_METRES = 149_597_870_700.0
SOLAR_GM = 1.3271244e20
EARTH_GM = 3.986004e14


def fetch(query):
    url = f"{ARCHIVE}?{urlencode({'query': query, 'format': 'csv'})}"
    with urlopen(url, timeout=60) as response:
        rows = list(csv.DictReader(io.StringIO(response.read().decode("utf-8"))))
    if not rows:
        raise RuntimeError("NASA Exoplanet Archive returned no rows")
    return url, rows


def inclination(row):
    if row["pl_orbincl"] and row["pl_orbincllim"] == "0":
        value = float(row["pl_orbincl"])
        if 0 <= value <= 180:
            return value
    return None


def published_planet_value(row, column):
    reference = (row[column + "_reflink"] or "").lower()
    if row[column + "lim"] != "0" or not reference or "calculated value" in reference:
        return None
    value = float(row[column] or 0)
    return value if value > 0 else None


def unplaced_planet(row):
    direction = [float(row["ra"]), float(row["dec"])] if row["ra"] and row["dec"] else None
    return [row["hostname"], direction]


def main():
    url, rows = fetch(QUERY)
    timing_url, timing_rows = fetch(TIMING_QUERY)
    timings = {
        row["pl_name"]: row for row in timing_rows
        if row["pl_tsystemref"].upper() in {"BJD", "BJD-TDB", "BJD-UTC"}
        and (float(row["pl_orbeccen"]) == 0 or row["pl_orblper"])
    }
    systems = {}
    unavailable_orbits = {}
    matched = 0
    inclined = 0
    derived = 0
    for row in sorted(rows, key=lambda row: row["pl_name"]):
        mass = published_planet_value(row, "pl_bmasse") if row["pl_bmassprov"] == "Mass" else None
        # PSCompPars can store a projected separation in the semimajor-axis field.
        projected = row["discoverymethod"] in {"Imaging", "Microlensing"}
        axis = float(row["pl_orbsmax"] or 0) if not projected and row["pl_orbsmaxlim"] == "0" else 0
        period = float(row["pl_orbper"] or 0) if row["pl_orbperlim"] == "0" else 0
        calculated_element = None
        if not (axis > 0 and period > 0):
            stellar_mass = float(row["st_mass"] or 0) if row["st_masslim"] == "0" else 0
            if stellar_mass <= 0:
                unavailable_orbits[row["pl_name"]] = unplaced_planet(row)
                continue
            gm = stellar_mass * SOLAR_GM + (mass or 0) * EARTH_GM
            if period > 0:
                axis = (gm * (period * 86400 / math.tau) ** 2) ** (1 / 3) / AU_METRES
                calculated_element = "axis"
            elif axis > 0:
                period = math.tau * math.sqrt((axis * AU_METRES) ** 3 / gm) / 86400
                calculated_element = "period"
            else:
                unavailable_orbits[row["pl_name"]] = unplaced_planet(row)
                continue
            derived += 1
        host = systems.setdefault(row["hostname"], [None, float(row["st_teff"] or 0), [], None])
        if host[0] is None and row["st_rad"] and row["st_radlim"] == "0":
            stellar_radius = float(row["st_rad"])
            if stellar_radius > 0:
                host[0] = stellar_radius
        # The archive stores log10(L/Lsun). Ignore upper and lower limits.
        if host[3] is None and row["st_lum"] and row["st_lumlim"] == "0":
            host[3] = float(row["st_lum"])
        eccentricity = (float(row["pl_orbeccen"])
                        if row["pl_orbeccen"] and row["pl_orbeccenlim"] == "0" else None)
        if eccentricity is not None and not 0 <= eccentricity < 1:
            eccentricity = None
        radius = published_planet_value(row, "pl_rade")
        record = [row["pl_name"], axis, radius, period, eccentricity]
        orbit_inclination = inclination(row)
        transit, periastron = None, 0.0
        timing = timings.get(row["pl_name"])
        if timing and calculated_element is None:
            record[3:5] = [float(timing["pl_orbper"]), float(timing["pl_orbeccen"])]
            transit, periastron = float(timing["pl_tranmid"]), float(timing["pl_orblper"] or 0)
            if (timing_inclination := inclination(timing)) is not None:
                orbit_inclination = timing_inclination
            matched += 1
        record.extend([transit, periastron, orbit_inclination, mass, calculated_element])
        inclined += orbit_inclination is not None
        host[2].append(record)
    output = OUTPUT.with_suffix(".part")
    output.write_text(json.dumps({"source": url, "timing_source": timing_url, "systems": systems,
                                  "unavailable_orbits": unavailable_orbits},
                                 separators=(",", ":")) + "\n", encoding="utf-8")
    output.replace(OUTPUT)
    count = sum(len(host[2]) for host in systems.values())
    print(f"{len(systems):,} host stars, {count:,} planets, {matched:,} transit ephemerides, "
          f"{inclined:,} inclinations, {derived:,} calculated orbit elements, "
          f"{len(unavailable_orbits):,} confirmed planets without usable orbits")


if __name__ == "__main__":
    main()

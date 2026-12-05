"""Assemble the Milky Way map from published catalogues without synthesized objects."""

from collections import defaultdict
import csv
from decimal import Decimal
from html import unescape
import io
from pathlib import Path
import re
import sys
import tarfile
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from universe.galaxy import (
    CENTER, DATA_FILE, GLOBULAR, MASER, OPEN_CLUSTER, PLANET_SYSTEM, PULSAR, SUN,
    equatorial_to_galactic, spherical_cartesian,
)

VIZIER = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
GCNS_FIELDS = "GaiaEDR3,Gmag,BPmag,RPmag,Dist16,Dist50,Dist84,xcoord50,ycoord50,zcoord50"
CLUSTER_FIELDS = "Name,Type,CST,XmatchType,GLON,GLAT,dist16,dist50,dist84,N"
MASER_FIELDS = "Name,RAJ2000,DEJ2000,plx,e_plx,Arm"
GLOBULAR_URL = "https://people.smp.uq.edu.au/HolgerBaumgardt/globular/parameter.html"
EXOPLANET_TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
EXOPLANET_QUERY = (
    "select pl_name,hostname,ra,dec,sy_dist,sy_disterr1,sy_disterr2 from pscomppars "
    "where sy_dist is not null and ra is not null and dec is not null order by hostname,pl_name"
)
# Literature distances for archive entries with sky coordinates but no sy_dist.
EXOPLANET_DISTANCE_REFERENCES = (
    ("mu2 Sco", 253.0838724, -38.0176339, (163.0, 169.0, 175.0),
     "mu2 Sco b", "Squicciarini et al. (2022), DOI 10.1051/0004-6361/202243675"),
    ("V2376 Ori", 83.8398180, -5.3515552, (262.0, 304.0, 346.0),
     "V2376 Ori b", "Vila et al. (2025), DOI 10.1051/0004-6361/202557137"),
)
EHT_URL = "https://cdn.eso.org/images/screen/eso2208-eht-mwa.jpg"
ATNF_URL = "https://www.atnf.csiro.au/research/pulsar/psrcat/downloads/psrcat_pkg.tar.gz"


def fetch(url, cache, filename):
    if cache is not None and (cache / filename).is_file():
        return (cache / filename).read_bytes()
    with urlopen(url, timeout=120) as response:
        return response.read()


def vizier(table, columns, cache, filename, **filters):
    params = {"-source": table, "-out.max": "unlimited", "-out": columns, **filters}
    raw = fetch(f"{VIZIER}?{urlencode(params)}", cache, filename).decode("utf-8-sig")
    fields = columns.split(",")
    for row in csv.reader((row for row in io.StringIO(raw) if not row.startswith("#")), delimiter="\t"):
        values = [value.strip() for value in row]
        if len(values) == len(fields) and values[0] not in {"", fields[0]} and not values[0].startswith("--"):
            yield values


def sexagesimal(text, multiplier=1):
    fields = text.split()
    sign = -1 if fields[0].startswith("-") else 1
    degrees, minutes, seconds = map(float, fields)
    return sign * multiplier * (abs(degrees) + minutes / 60 + seconds / 3600)


def read_nearby_stars(cache):
    ids, xyz, columns = [], [], []
    rows = vizier("J/A+A/649/A6/table1c", GCNS_FIELDS, cache, "universe-gaia-nearby.tsv")
    for source, g, bp, rp, low, distance, high, x, y, z in rows:
        if not source.isdigit() or not all((low, distance, high, x, y, z)):
            continue
        ids.append(int(source))
        xyz.append((float(x), float(y), float(z)))
        color = float(bp) - float(rp) if bp and rp else np.nan
        columns.append((float(g) if g else np.nan, color, float(low) * 1000, float(distance) * 1000, float(high) * 1000))
    if len(ids) != 331_312 or len(set(ids)) != len(ids):
        raise ValueError(f"Incomplete GCNS source catalogue: {len(ids):,} entries")
    return np.array(xyz, dtype="f4"), np.array(ids, dtype="i8"), np.array(columns, dtype="f4")


def open_clusters(cache):
    rows = vizier("J/A+A/686/A42/clusters", CLUSTER_FIELDS, cache, "universe-gaia-clusters.tsv")
    for name, kind, significance, match, longitude, latitude, low, mid, high, count in rows:
        if kind == "o" and match.startswith("1:") and float(significance) >= 5:
            distances = list(map(float, (low, mid, high)))
            yield name, OPEN_CLUSTER, spherical_cartesian(float(longitude), float(latitude), distances[1]), distances, f"카탈로그 구성원 {int(count):,}개"


def globular_clusters(cache):
    raw = fetch(GLOBULAR_URL, cache, "universe-globular.html").decode("utf-8", errors="replace")
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw, re.S | re.I):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S | re.I)
        name = re.search(r"<a\b[^>]*>(.*?)</a>", cells[0], re.S) if len(cells) > 4 else None
        if name is None or "Baumgardt & Vasiliev (2021)" not in cells[3]:
            continue
        ra, dec, distance = [unescape(re.sub("<[^>]+>", "", value)).strip() for value in cells[1:4]]
        distances = distance.split("±")
        if len(distances) != 2:
            continue
        mid, error = (float(part) * 1000 for part in distances)
        xyz = equatorial_to_galactic(float(ra), float(dec), mid)
        yield name[1].strip(), GLOBULAR, xyz, (mid - error, mid, mid + error), ""


def maser_regions(cache):
    rows = vizier("J/ApJ/885/131/table1", MASER_FIELDS, cache, "universe-masers.tsv")
    for name, ra, dec, parallax, error, _ in rows:
        if not parallax or not error:
            continue
        measurement, sigma = float(parallax), float(error)
        if measurement <= 0 or not 0 < sigma <= measurement / 5:
            continue
        mid = 1000 / measurement
        distances = (1000 / (measurement + sigma), mid, 1000 / (measurement - sigma))
        xyz = equatorial_to_galactic(sexagesimal(ra, 15), sexagesimal(dec), mid)
        yield name, MASER, xyz, distances, f"전파 시차 {measurement:g} ± {sigma:g} mas"


def planet_systems(cache):
    params = urlencode({"query": EXOPLANET_QUERY, "format": "csv"})
    raw = fetch(f"{EXOPLANET_TAP}?{params}", cache, "universe-exoplanets.csv").decode("utf-8-sig")
    systems = defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw)):
        if float(row["sy_dist"]) > 0:
            systems[row["hostname"]].append(row)
    for name, planets in systems.items():
        row = planets[0]
        mid = float(row["sy_dist"])
        distances = (mid + float(row["sy_disterr2"] or "nan"), mid, mid + float(row["sy_disterr1"] or "nan"))
        xyz = equatorial_to_galactic(float(row["ra"]), float(row["dec"]), mid)
        names = list(dict.fromkeys(planet["pl_name"] for planet in planets))
        display_names = ", ".join(names[:8]) + (f" 외 {len(names) - 8}개" if len(names) > 8 else "")
        yield name, PLANET_SYSTEM, xyz, distances, f"확인된 행성 {len(names)}개 · {display_names}"
    for host, ra, dec, distances, planet, source in EXOPLANET_DISTANCE_REFERENCES:
        if host not in systems:
            yield (host, PLANET_SYSTEM, equatorial_to_galactic(ra, dec, distances[1]), distances,
                   f"{planet} · 문헌 거리 {distances[1]:g} ± {distances[2] - distances[1]:g} pc · {source}")


def pulsars(cache):
    raw = fetch(ATNF_URL, cache, "universe-psrcat.tar.gz")
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        data = archive.extractfile("psrcat_tar/psrcat.db").read().decode("ascii", errors="replace")
    if not data.startswith("#CATALOGUE "):
        raise ValueError("Invalid ATNF catalogue")
    print(data.splitlines()[0])
    for block in data.split("@-----------------------------------------------------------------"):
        row = {}
        for line in block.splitlines():
            fields = line.split()
            if len(fields) >= 2 and not fields[0].startswith("#"):
                row[fields[0]] = fields[1:]
        name = row.get("PSRJ", [""])[0]
        if not name.startswith("J") or "EXGAL" in row.get("TYPE", [""])[0]:
            continue
        (low, distance, high), source = pulsar_distance(row)
        parsecs = distance * 1000
        if not 0 < parsecs <= 30_000:
            continue
        if "RAJ" in row and "DECJ" in row:
            ra, dec = ((" ".join((row[field][0].split(":") + ["0", "0"])[:3])) for field in ("RAJ", "DECJ"))
            position = equatorial_to_galactic(sexagesimal(ra, 15), sexagesimal(dec), parsecs)
        elif "ELONG" in row and "ELAT" in row:
            x, y, z = spherical_cartesian(float(row["ELONG"][0]), float(row["ELAT"][0]), parsecs)
            tilt = np.radians(23.439291111)
            ey = y * np.cos(tilt) - z * np.sin(tilt)
            ez = y * np.sin(tilt) + z * np.cos(tilt)
            ra = np.degrees(np.arctan2(ey, x))
            dec = np.degrees(np.arcsin(ez / parsecs))
            position = equatorial_to_galactic(ra, dec, parsecs)
        else:
            continue
        details = [source]
        if "P0" in row or "F0" in row:
            period = float(row["P0"][0]) if "P0" in row else 1 / float(row["F0"][0])
            details.append(f"자전 주기 {period:.9g}초")
            if "P1" in row:
                derivative = float(row["P1"][0])
                details.append(f"주기 변화율 {derivative:+.3e} s/s")
            elif "F1" in row and "F0" in row:
                frequency = float(row["F0"][0])
                derivative = -float(row["F1"][0]) / frequency**2
                details.append(f"주기 변화율 {derivative:+.3e} s/s (주파수 환산)")
        if "DM" in row:
            details.append(f"분산량 {float(row['DM'][0]):g} pc/cm³")
        for first, second, frame in (("PMRA", "PMDEC", "적도"), ("PMELONG", "PMELAT", "황도")):
            if first in row and second in row:
                proper_motion = np.hypot(float(row[first][0]), float(row[second][0]))
                # mas/year at a distance in kpc corresponds to AU/year.
                transverse_km_s = 4.740470463 * distance * proper_motion
                details.append(f"총 고유운동 {proper_motion:.3g} mas/년 ({frame})")
                details.append(f"접선속도 추정 {transverse_km_s:.3g} km/s")
                break
        display_name = f"PSR {name}"
        if "PSRB" in row:
            display_name += f" / {row['PSRB'][0]}"
        yield display_name, PULSAR, position, (low * 1000, parsecs, high * 1000), " · ".join(details)


def catalogue_value_and_error(fields):
    value = Decimal(fields[0])
    error = Decimal(fields[1]).scaleb(value.as_tuple().exponent) if len(fields) > 1 and fields[1].isdigit() else 0
    return float(value), float(error)


def pulsar_distance(row):
    # PSRCAT defineParams.c derives DIST from these fields in this order.
    if "DIST_A" in row:
        value, error = catalogue_value_and_error(row["DIST_A"])
        if 0 < error < value:
            return (value - error, value, value + error), "ATNF 별도 거리 자료 · 문헌 오차 적용"
        return (np.nan, value, np.nan), "ATNF 별도 거리 자료"
    if "PX" in row:
        value, error = catalogue_value_and_error(row["PX"])
        if error > 0 and value > 3 * error:
            return (1 / (value + error), 1 / value, 1 / (value - error)), "시차 기반 거리 · 시차 오차 적용"
    model = float(row["DIST_DM"][0]) if "DIST_DM" in row else None
    if "DIST_AMN" in row and "DIST_AMX" in row:
        low, high = float(row["DIST_AMN"][0]), float(row["DIST_AMX"][0])
        if 0 < low <= high:
            distance = (low + high) / 2 if model is None else min(max(model, low), high)
            return (low, distance, high), "카탈로그 거리 한계 적용"
    if model is not None:
        return (np.nan, model, np.nan), "분산량 기반 YMW16 거리 추정"
    return (np.nan, 0, np.nan), ""


def white_dwarf_catalogue(star_ids, cache=None):
    indexes = {int(identifier): index for index, identifier in enumerate(star_ids)}
    probabilities = np.full(len(star_ids), np.nan, dtype=np.float32)
    hydrogen_fits = np.full((len(star_ids), 4), np.nan, dtype=np.float32)
    for identifier, probability, *fit in vizier(
        "J/MNRAS/508/3877/maincat", "GaiaEDR3,Pwd,TeffH,e_TeffH,MassH,e_MassH",
        cache, "universe-white-dwarf-fits.tsv", Pwd=">=0.75",
    ):
        if not identifier.isdigit() or (index := indexes.get(int(identifier))) is None:
            continue
        value = float(probability)
        if .75 <= value <= 1 and np.isnan(probabilities[index]):
            probabilities[index] = value
            values = np.array([float(field) if field else np.nan for field in fit])
            values[values <= 0] = np.nan
            hydrogen_fits[index] = values
        else:
            raise ValueError(f"Unexpected white-dwarf probability for {identifier}")
    count = int(np.isfinite(probabilities).sum())
    if count < 1000:
        raise ValueError(f"Incomplete white-dwarf match: {count}")
    print(f"White-dwarf candidates: {count:,}")
    return {"white_dwarf_probability": probabilities, "white_dwarf_hydrogen_fit": hydrogen_fits}


def main(cache=None):
    stars, ids, star_details = read_nearby_stars(cache)
    white_dwarfs = white_dwarf_catalogue(ids, cache)
    # GRAVITY measured 8277±9 pc; ICRS coordinates from the ESO EHT image metadata.
    center = equatorial_to_galactic(sexagesimal("17 45 40.04", 15), sexagesimal("-29 00 28.24"), 8277.0)
    rows = [("태양계", SUN, np.zeros(3), (0, 0, 0), ""),
            ("궁수자리 A*", CENTER, center, (8268, 8277, 8286), "블랙홀 질량 (429.7 ± 1.2)만 태양질량 · 통계 오차")]
    for loader, minimum in ((open_clusters, 1000), (globular_clusters, 100), (maser_regions, 100),
                            (planet_systems, 3000), (pulsars, 1000)):
        catalog = list(loader(cache))
        if len(catalog) < minimum:
            raise ValueError(f"Incomplete {loader.__name__}: {len(catalog)}")
        print(f"{loader.__name__}: {len(catalog):,}")
        rows.extend(catalog)
    names, kinds, objects, distances, notes = zip(*rows)
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = DATA_FILE.with_name("milky_way.part.npz")
    np.savez_compressed(temporary, stars=stars, star_ids=ids, star_details=star_details, **white_dwarfs,
                        names=names, kinds=np.array(kinds, dtype="u1"), objects=np.array(objects, dtype="f4"),
                        distances=np.array(distances, dtype="f4"), notes=notes)
    temporary.replace(DATA_FILE)
    photo = ROOT / "assets" / "textures" / "sgr_a_eht.jpg"
    if not photo.is_file():
        photo.write_bytes(fetch(EHT_URL, cache, "universe-eht.jpg"))
    print(f"GCNS: {len(stars):,}; saved {DATA_FILE}")


def refresh_map_layer(loader, kind, minimum):
    rows = list(loader(None))
    if len(rows) < minimum:
        raise ValueError(f"Incomplete {loader.__name__}: {len(rows)}")
    names, kinds, positions, distances, notes = zip(*rows)
    with np.load(DATA_FILE, allow_pickle=False) as catalogue:
        updated = dict(catalogue)
    keep = updated["kinds"] != kind
    for key, values in (("names", names), ("kinds", kinds), ("objects", positions),
                        ("distances", distances), ("notes", notes)):
        old = updated[key]
        new = np.asarray(values, dtype=old.dtype.kind if old.dtype.kind == "U" else old.dtype)
        updated[key] = np.concatenate((old[keep], new))
    temporary = DATA_FILE.with_suffix(".part.npz")
    np.savez_compressed(temporary, **updated)
    temporary.replace(DATA_FILE)
    print(f"{loader.__name__}: {len(rows):,}; refreshed {DATA_FILE}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--planet-systems"]:
        refresh_map_layer(planet_systems, PLANET_SYSTEM, 3000)
    elif sys.argv[1:] == ["--pulsars"]:
        refresh_map_layer(pulsars, PULSAR, 1000)
    elif sys.argv[1:] == ["--white-dwarfs"]:
        with np.load(DATA_FILE, allow_pickle=False) as catalogue:
            updated = dict(catalogue)
        updated.update(white_dwarf_catalogue(updated["star_ids"]))
        temporary = DATA_FILE.with_suffix(".part.npz")
        np.savez_compressed(temporary, **updated)
        temporary.replace(DATA_FILE)
    else:
        main(Path(sys.argv[1]) if len(sys.argv) == 2 else None)

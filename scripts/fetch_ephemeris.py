"""Fetch the local JPL SPICE kernels used by Universe."""

from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import spiceypy as spice

from fetch_nasa_surfaces import download


DESTINATION = Path(__file__).resolve().parents[1] / "assets" / "science" / "ephemeris"
NAIF = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels"
START, END = "2020-01-01", "2040-01-01"
SATELLITES = {
    "mars": ("mar099s.bsp", "401,402,499"),
    "jupiter": ("jup365.bsp", "501,502,503,504,599"),
    "saturn": ("sat441.bsp", "602,605,606,608,699"),
    "saturn-dione": ("sat441.bsp", "604"),
    "saturn-tethys": ("sat441.bsp", "603"),
    "saturn-mimas": ("sat441.bsp", "601"),
    "saturn-phoebe": ("sat441.bsp", "609"),
    "saturn-trojans": ("sat441.bsp", "612,613,614"),
    "saturn-hyperion": ("sat441.bsp", "607"),
    "saturn-janus-epimetheus": ("sat415.bsp", "610,611"),
    "saturn-prometheus-pandora": ("sat415.bsp", "616,617"),
    "saturn-pan-atlas": ("sat415.bsp", "615,618"),
    "uranus": ("a_old_versions/ura111.bsp", "703,704,705,799"),
    "uranus-ariel-umbriel": ("a_old_versions/ura111.bsp", "701,702"),
    "neptune": ("nep097.bsp", "801,899"),
    "neptune-inner": ("nep098_part-3.bsp", "807,808"),
    "pluto": ("plu060.bsp", "999"),
    "charon": ("plu060.bsp", "901"),
    "pluto-small-moons": ("plu060.bsp", "902,903,904,905"),
}
SMALL_BODIES = {"ceres": 1, "vesta": 4, "ida": 243, "mathilde": 253, "eros": 433, "gaspra": 951, "lutetia": 21, "itokawa": 25143, "ryugu": 162173, "steins": 2867, "kleopatra": 216, "toutatis": 4179, "psyche": 16, "betulia": 1580, "hw1": 8567, "da1950": 29075}
HORIZONS_API = "https://ssd.jpl.nasa.gov/api/horizons.api"


def fetch_satellite_excerpt(item: tuple[str, tuple[str, str]]) -> None:
    key, (filename, targets) = item
    output = DESTINATION / f"sat-{key}.bsp"
    expected = set(map(int, targets.split(",")))
    if output.is_file() and expected <= set(spice.spkobj(str(output))):
        return
    temporary = output.with_suffix(".part")
    subprocess.run(
        (sys.executable, "-m", "jplephem", "excerpt", "--targets", targets,
         START.replace("-", "/"), END.replace("-", "/"), f"{NAIF}/spk/satellites/{filename}", str(temporary)),
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    # CSPICE reads fixed 1024-byte DAF records, including the final data record.
    with temporary.open("ab") as stream:
        stream.write(bytes(-stream.tell() % 1024))
    missing = expected - set(spice.spkobj(str(temporary)))
    if missing:
        temporary.unlink()
        raise ValueError(f"{filename} excerpt is missing SPK target IDs {sorted(missing)}")
    temporary.replace(output)
    print(f"Prepared {output.name}", flush=True)


def fetch_small_bodies() -> None:
    commands = {key: f"{number};" for key, number in SMALL_BODIES.items()}
    radar_targets = {
        "geographos": "1620;", "bacchus": "2063;", "castalia": "4769;",
        "golevka": "6489;", "ky26": "DES=1998 KY26;", "ml14": "52760;",
        "rashalom": "2100;",
        "mithra": "4486;",
        "nereus": "4660;",
        "sk92": "10115;",
        "wt24": "33342;",
        "yorp": "54509;",
        "ev5": "341843;",
    }
    commands.update(radar_targets)
    commands["arrokoth"] = "486958;"
    comets = {"67p": "67P", "wild2": "81P", "hartley2": "103P", "tempel1": "9P"}
    commands.update({key: f"DES={number}; CAP; NOFRAG" for key, number in comets.items()})
    observation_start = {"arrokoth": "2018-12-28", "hw1": "2008-09-14", "betulia": "2002-05-31", "hartley2": "2010-11-01",
                         "wild2": "2003-12-31", "tempel1": "2011-02-14"}
    for key, command in commands.items():
        destination = DESTINATION / f"minor-{key}.bsp"
        if destination.is_file():
            continue
        params = urlencode({
            "format": "json", "COMMAND": f"'{command}'", "EPHEM_TYPE": "SPK",
            "OBJ_DATA": "NO", "START_TIME": observation_start.get(key, START), "STOP_TIME": END,
        })
        with urlopen(f"{HORIZONS_API}?{params}", timeout=100) as response:
            result = json.load(response)
        if not result.get("spk"):
            raise ValueError(f"Horizons returned no binary kernel for {key}: {result}")
        temporary = destination.with_suffix(".part")
        temporary.write_bytes(b64decode(result["spk"]))
        temporary.replace(destination)
        print(f"Prepared {destination.name}", flush=True)
    fetch_bennu()


def fetch_bennu() -> None:
    # Horizons serves Bennu as a precomputed object. Archive its state table as
    # a type 13 SPK, interpolating both position and velocity between samples.
    destination = DESTINATION / "minor-bennu.bsp"
    if destination.is_file():
        return
    params = urlencode({
        "format": "json", "COMMAND": "'2101955'", "EPHEM_TYPE": "VECTORS",
        "CENTER": "'500@10'", "START_TIME": START, "STOP_TIME": END,
        "STEP_SIZE": "'1 d'", "OUT_UNITS": "KM-S", "VEC_TABLE": "2",
        "VEC_CORR": "NONE", "CSV_FORMAT": "YES", "REF_PLANE": "FRAME", "OBJ_DATA": "NO",
    })
    with urlopen(f"{HORIZONS_API}?{params}", timeout=100) as response:
        result = json.load(response)["result"]
    data = result.split("$$SOE", 1)[1].split("$$EOE", 1)[0].strip().splitlines()
    states = np.array([[float(row[0]), *(float(value) for value in row[2:8])]
                       for row in (line.split(",") for line in data)])
    epochs = (states[:, 0] - 2451545.0) * 86400.0
    temporary = destination.with_suffix(".part")
    temporary.unlink(missing_ok=True)
    handle = spice.spkopn(str(temporary), "Horizons Bennu Vectors", 0)
    try:
        spice.spkw13(handle, 2101955, 10, "J2000", epochs[0], epochs[-1],
                     "Horizons ORX Bennu geometric states", 11, len(epochs), states[:, 1:].copy(), epochs)
    finally:
        spice.spkcls(handle)
    temporary.replace(destination)
    print(f"Prepared {destination.name}", flush=True)


if __name__ == "__main__":
    DESTINATION.mkdir(parents=True, exist_ok=True)
    core = {
        "sat-saturn-daphnis.bsp": f"{NAIF}/spk/satellites/sat393_daphnis.bsp",
        "de440s.bsp": f"{NAIF}/spk/planets/de440s.bsp",
        "naif0012.tls": f"{NAIF}/lsk/naif0012.tls",
        "gm_de440.tpc": f"{NAIF}/pck/gm_de440.tpc",
    }
    core["hera-didymos-2026.bsp"] = (
        "https://spiftp.esac.esa.int/data/SPICE/HERA/kernels/spk/"
        "didymos_crema_2_1_ECP_PDP_DCP_261120_270515_v01.bsp"
    )
    dart = "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/spice_kernels"
    for subdirectory, names in (
        ("fk", ("didymos_system_008.tf",)),
        ("pck", ("didymos_system_15.tpc",)),
        ("spk", ("didymos_system_s542_v01.bsp", "didymos_barycenter_s205_v01.bsp")),
    ):
        for name in names:
            core[name] = f"{dart}/{subdirectory}/{name}"
    core["nh_arrokoth_002.tpc"] = (
        "https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/"
        "nhsp_1000/data/pck/nh_arrokoth_002.tpc"
    )
    core["psyche_v01.tpc"] = (
        "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/psyche/psyche_spice/"
        "spice_kernels/pck/psyche_v01.tpc"
    )
    hayabusa = "https://naif.jpl.nasa.gov/pub/naif/pds/data/hay-a-spice-6-v1.0/haysp_1000/data"
    core["itokawa_fixed.tf"] = f"{hayabusa}/fk/itokawa_fixed.tf"
    core["itokawa_gaskell_n3.tpc"] = f"{hayabusa}/pck/itokawa_gaskell_n3.tpc"
    hayabusa2 = "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/hyb2/hyb2_spice/spice_kernels"
    core["hyb2_ryugu_v01.tf"] = f"{hayabusa2}/fk/hyb2_ryugu_v01.tf"
    core["ryugu_v10.tpc"] = f"{hayabusa2}/pck/ryugu_v10.tpc"
    core["di_hartley_2_shapeset_v02.tpc"] = (
        "https://naif.jpl.nasa.gov/pub/naif/DEEPIMPACT/kernels/pck/di_hartley_2_shapeset_v02.tpc"
    )
    stardust = "https://naif.jpl.nasa.gov/pub/naif/pds/data/sdu-c-spice-6-v1.0/sdsp_1000/data/pck"
    for name in ("sdu_wild2_v01.tpc", "sdu_tempel1_v01.tpc"):
        core[name] = f"{stardust}/{name}"
    rosetta = "https://naif.jpl.nasa.gov/pub/naif/ROSETTA/kernels"
    core.update({
        "rosetta-frames.tf": f"{rosetta}/fk/ROS_V38.TF",
        "rosetta-clock.tsc": f"{rosetta}/sclk/ROS_160929_STEP.TSC",
        "rosetta-cg-2014.bc": f"{rosetta}/ck/former_versions/CATT_DV_145_02_______00216.BC",
        "rosetta-cg-2015.bc": f"{rosetta}/ck/former_versions/CATT_DV_223_02_______00302.BC",
        "rosetta-cg-2016.bc": f"{rosetta}/ck/CATT_DV_257_03_______00344.BC",
        "rosetta-cg-mission.bsp": f"{rosetta}/spk/CORB_DV_257_03___T19_00345.BSP",
    })
    for name, url in core.items():
        download((f"science/ephemeris/{name}", url))
    with ThreadPoolExecutor(max_workers=4) as executor:
        minor_planets = executor.submit(fetch_small_bodies)
        for _ in executor.map(fetch_satellite_excerpt, SATELLITES.items()):
            pass
        minor_planets.result()

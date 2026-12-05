"""Download the NASA Hubble Skymap nebula releases and selected Webb observations."""

from concurrent.futures import ThreadPoolExecutor
from html import unescape
from io import BytesIO
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from universe.galaxy import ICRS_TO_GALACTIC, PARSEC_TO_LIGHT_YEARS, equatorial_to_galactic

SKYMAP = "https://science.nasa.gov/specials/apps/hubble-skymap/data/data.json"
GALLERY = "https://science.nasa.gov/gallery/hubbles-nebulae/"
MAST = "https://mast.stsci.edu/api/v0/invoke"
WEBB = "https://science.nasa.gov/asset/webb/"
DEST = ROOT / "assets" / "textures" / "nebulae"
CATALOGUE = ROOT / "assets" / "science" / "nebulae.json"
TYCHO_RELEASE = "https://www.chandra.harvard.edu/photo/2026/tycho/"
TYCHO_MODEL = "https://science.nasa.gov/3d-resources/tycho-supernova-remnant/"
TYCHO_ARCHIVE = ("https://chandra.harvard.edu/graphics/resources/illustrations/"
                 "3d_files/3d_tycho_print.zip")
IC443_RELEASE = "https://www.chandra.harvard.edu/photo/2015/ic443/"
IC443_VR = "https://chandra.harvard.edu/vr/ic443/"
CYGNUS_DISTANCE_SOURCE = "https://doi.org/10.1093/mnras/stab2066"
CYGNUS_DISTANCE_PC = (710.0, 725.0, 740.0)
CATS_EYE_2026_RELEASE = ("https://science.nasa.gov/missions/hubble/"
                         "two-observatories-one-cosmic-eye-hubble-and-euclid-view-cats-eye-nebula/")
CATS_EYE_IMAGE_ROOT = ("https://assets.science.nasa.gov/content/dam/science/missions/hubble/"
                       "nebulae/planetary/cats_eye_2026/")
OVERVIEW = "https://cdn.eso.org/images/publicationjpg/eso1339g.jpg"
WEBB_RELEASES = (
    ("M001", "Crab Nebula", "crab-nebula-nircam-and-miri-image"),
    ("M016", "Eagle Nebula", "pillars-of-creation-nircam-image"),
    ("M057", "Ring Nebula", "ring-nebula-nircam-image"),
    ("M057", "Ring Nebula", "ring-nebula-miri-image"),
    ("C074", "Southern Ring Nebula", "southern-ring-nebula-nircam-image"),
    ("C103", "Tarantula Nebula", "tarantula-nebula-nircam-image"),
    ("B1022", "Horsehead Nebula", "horsehead-nebula-nircam-image"),
    ("CAS-A", "Cassiopeia A", "cassiopeia-a-miri-image"),
    ("CAS-A", "Cassiopeia A", "cassiopeia-a-nircam-image"),
    ("NGC-3324", "NGC 3324", "cosmic-cliffs-in-the-carina-nebula-nircam-and-miri-composite-image"),
    ("NGC-6334", "Cat's Paw Nebula", "cats-paw-nebula-nircam-image"),
)
MODEL_URLS = {
    "M001": "https://science.nasa.gov/3d-resources/crab-nebula/",
}
EXTRA_RELEASES = (
    ("B0424", "Cygnus Loop Supernova Remnant", "https://science.nasa.gov/photojournal/cygnus-loop-nebula/", "GALEX ultraviolet"),
    ("B0424", "Cygnus Loop Supernova Remnant", "https://science.nasa.gov/photojournal/beyond-the-veil/", "WISE infrared"),
    ("M001", "Crab Nebula", "https://science.nasa.gov/asset/hubble/crab-nebula-1999/", "Hubble WFPC2 (1999)"),
    ("M001", "Crab Nebula", "https://science.nasa.gov/asset/hubble/crab-nebula-2024/", "Hubble WFC3 (2024)"),
    ("CAS-A", "Cassiopeia A", "https://science.nasa.gov/asset/hubble/supernova-remnant-cassiopeia-a-december-2004/", "Hubble ACS"),
    ("CAS-A", "Cassiopeia A", "https://science.nasa.gov/photojournal/cassiopeia-a-death-becomes-her/", "Chandra / Hubble / Spitzer"),
    ("NGC-2237", "Rosette Nebula", "https://science.nasa.gov/asset/hubble/rosette-nebula-context-image/", "Hubble / DSS"),
    ("NGC-2899", "NGC 2899", "https://science.nasa.gov/asset/hubble/planetary-nebula-ngc-2899-2/", "Hubble"),
    ("NGC-1499", "California Nebula", "https://science.nasa.gov/photojournal/menkhib-and-the-california-nebula/", "WISE"),
    ("C020", "North America Nebula", "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-caldwell-catalog/caldwell-20/", "Hubble"),
    ("NGC-2024", "Flame Nebula", "https://science.nasa.gov/missions/hubble/hubble-spots-swirls-of-dust-in-the-flame-nebula/", "Hubble"),
    ("CATS-HEAD", "Cat's Head Nebula", "https://science.nasa.gov/asset/hubble/cats-head-nebula-webb-nircam-image/", "Webb NIRCam"),
    ("CATS-HEAD", "Cat's Head Nebula", "https://science.nasa.gov/asset/hubble/cats-head-nebula-webb-miri-image/", "Webb MIRI"),
    ("SH2-284", "Sh2-284", "https://science.nasa.gov/asset/webb/stellar-jet-in-sh2-284-nircam-image/", "Webb NIRCam"),
    ("ETA-CAR", "Homunculus Nebula", "https://science.nasa.gov/image-article/apod-2014-july-17-3d-homunculus-nebula/", "NASA SVS"),
    ("SN-1006", "SN 1006", "https://science.nasa.gov/asset/hubble/sn-1006-supernova-remnant-hubble/", "Hubble"),
)
DISTANCE_REFERENCES = {
    "ETA-CAR": (7500, "https://science.nasa.gov/image-article/apod-2014-july-17-3d-homunculus-nebula/"),
    "SN-1006": (7000, "https://www.chandra.si.edu/deadstar/sn1006.html"),
    "B0121": (1350, "https://science.nasa.gov/image-detail/cosmic-keyhole-2/"),
    "B0213": (2000, "https://science.nasa.gov/asset/hubble/hubblesubaru-composite-image-of-star-forming-region-s106/"),
    "B0311": (10700, "https://science.nasa.gov/asset/hubble/southern-crab-nebula/"),
    "B0317": (2300, "https://esahubble.org/images/potw1007a/"),
    "B0325": (160000, "https://science.nasa.gov/asset/hubble/hubble-peers-inside-interstellar-bubble-n44f/"),
    "B0328": (168000, "https://science.nasa.gov/asset/hubble/the-ghost-head-nebula-ngc-2080/"),
    "B0427": (160000, "https://chandra.harvard.edu/photo/2010/n49/index.html"),
    "B0511": (2500, "https://science.nasa.gov/missions/hubble/cone-nebula/"),
    "B0630": (8000, "https://esahubble.org/images/heic0101a/"),
    "B0706": (1800, "https://science.nasa.gov/asset/hubble/planetary-nebula-ngc-5189/"),
    "B0919": (380, "https://science.nasa.gov/image-detail/37597023665-4b92781d06-o/"),
    "B0927": (1000, "https://science.nasa.gov/asset/hubble/egg-nebula/"),
    "B1015": (200000, "https://science.nasa.gov/photojournal/dusty-death-of-a-massive-star/"),
    "B1113": (160000, "https://science.nasa.gov/asset/hubble/gaseous-streamers-from-nebula-n44c-flutter-in-stellar-breeze/"),
    "B1127": (10400, "https://science.nasa.gov/asset/hubble/compass-and-scale-image-of-ngc-2818/"),
    "NGC-2237": (5200, "https://science.nasa.gov/asset/hubble/rosette-nebula-context-image/"),
    "NGC-2899": (6500, "https://science.nasa.gov/asset/hubble/planetary-nebula-ngc-2899/"),
    "NGC-1499": (1500, "https://science.nasa.gov/image-article/apod-2025-march-5-seven-sisters-versus-california/"),
    "NGC-2024": (1400, "https://science.nasa.gov/missions/hubble/hubble-spots-swirls-of-dust-in-the-flame-nebula/"),
    "ABELL-78": (5000, "https://esahubble.org/images/potw2111a/"),
    "CATS-HEAD": ((7500, 8000, 8500), "https://science.nasa.gov/asset/hubble/cats-head-nebula-webb-miri-image/"),
    "NGC-1977": (1500, "https://science.nasa.gov/image-article/apod-2026-february-2-orion-the-running-man-nebula/"),
    "NGC-2438": (3000, "https://science.nasa.gov/image-article/apod-2011-april-7-planetary-nebula-ngc-2438/"),
    "SH2-284": (15000, "https://science.nasa.gov/missions/hubble/hubble-unveils-a-glittering-view-of-sh2-284/"),
}
GAIA_PN_DISTANCES_PC = {
    "NGC-6891": (2254, 2424, 2593),
    "NGC-1535": (1206, 1292, 1379),
}
# Chornay & Walton (2021), Table A.1: 16th, 50th, and 84th percentiles.
# Cross-identified by NGC/Abell name; all matches have reliability > .99 and RUWE < 1.4.
GAIA_EDR3_PN_URL = "https://vizier.cfa.harvard.edu/viz-bin/VizieR-3?-source=J%2FA%2BA%2F656%2FA110%2Ftablea1"
GAIA_EDR3_PN_DISTANCES_PC = {
    "C002": (1723., 1775., 1830.),
    "C006": (1312., 1363., 1417.),
    "C015": (1245., 1303., 1367.),
    "C022": (1648., 1740., 1842.),
    "C039": (1666., 1795., 1942.),
    "C055": (1162., 1242., 1334.),
    "C059": (1246., 1324., 1412.),
    "C063": (197., 199., 200.),
    "C090": (2441., 2747., 3105.1),
    "C109": (2205., 2542., 2939.),
    "M027": (382., 388., 394.),
    "M057": (764., 790., 818.),
    "B0706": (1412., 1449., 1487.),
    "ABELL-78": (1639., 1717., 1802.),
}
GAIA_EDR3_IONIZING_STARS = {
    "C006": ("1633325248915154176", 269.63917830210, 66.63295728242, 11.237219),
    "C063": ("6628874205642084224", 337.41079031598, -20.83716688551, 13.458613),
    "M027": ("1827256624493300096", 299.90156395898, 22.72121423511, 14.037333),
    "M057": ("2090486618786534784", 283.39624524513, 33.02914523473, 15.649480),
}
POSITION_REFERENCES = {
    "ETA-CAR": ("10:45:03.5", "-59:41:04", "https://simbad.idia.ac.za/simbad/sim-ref?bibcode=2007MNRAS.378.1609K&simbo=on"),
    "SN-1006": ("15:02:50", "-41:56:00", "https://www.mrao.cam.ac.uk/surveys/snrs/snrs.G327.6%2B14.6.html"),
    "B0213": ("20:27:27.09", "+37:22:39.0", DISTANCE_REFERENCES["B0213"][1]),
    "B0311": ("14:11:52.09", "-51:26:24.39", DISTANCE_REFERENCES["B0311"][1]),
    "B0317": ("06:19:58.29", "-10:38:14.85", DISTANCE_REFERENCES["B0317"][1]),
    "B1113": ("05:22:12.55", "-67:58:31.8", DISTANCE_REFERENCES["B1113"][1]),
    "B1127": ("09:16:00.5", "-36:37:32", "https://doi.org/10.1093/mnras/stw646"),
    "ABELL-78": ("21:35:30.19", "+31:41:37.64", DISTANCE_REFERENCES["ABELL-78"][1]),
    "CATS-HEAD": ("10:45:59.76", "-60:06:23.76", DISTANCE_REFERENCES["CATS-HEAD"][1]),
    "CB-130-3": ("18:16:16.26", "-02:32:36.70", "https://esahubble.org/images/potw2246a/"),
    "W5": ("02:58:38.6", "+60:42:59", "https://esahubble.org/images/potw2251a/"),
    "J025157": ("02:51:57.5", "+60:06:06", "https://science.nasa.gov/image-detail/amf-eb3cfef9-1adc-4dd9-aa9b-977b34be8603/"),
    "J203441": ("20:34:41.7", "+40:52:16", "https://science.nasa.gov/image-detail/amf-37dbb069-7f58-45ca-84f4-f4c8266959c4/"),
}
IMAGE_REFERENCES = {
    "B0511": (DISTANCE_REFERENCES["B0511"][1], "Hubble"),
    "B1015": (DISTANCE_REFERENCES["B1015"][1], "Spitzer / Hubble / Chandra"),
}
# Each gallery card is associated with the named target in its published caption.
GALLERY_TARGETS = {
    "amf-ba9aaa5c-2e28-4c99-a028-ce5c980ab671": ("LH-95", "LH 95"),
    "amf-eeb82bd3-22dd-4764-9e4c-b27f645cd083": ("B0927", "Egg Nebula"),
    "clouded-vision-2": ("CB-130-3", "CB 130-3"),
    "hubble-ngc1333-stsci-01gyag6jy36rtbx7sxbmany6n5": ("NGC-1333", "NGC 1333"),
    "amf-e024de91-7b12-4b78-b2b9-4be8dfc87d53": ("SH2-284", "Sh2-284"),
    "leaving-on-a-jet": ("G35", "G35.2-0.7N"),
    "festive-and-free-floating": ("W5", "Westerhout 5"),
    "amf-f51bdf61-1396-4eb1-87a8-791f35a07a71": ("IRAS-05506", "IRAS 05506+2414"),
    "amf-f639c526-d414-4db0-a5f6-601ae5584b99": ("C103", "Tarantula Nebula"),
    "amf-5eb410e3-ab4f-4b27-898d-b444e7386624": ("CATS-HEAD", "Cat's Head Nebula"),
    "amf-ca89c9d8-59cf-4ae8-bba0-77388a348d34": ("M042", "Orion Nebula"),
    "hubble_carinanebula_mosaic_4_crop_cont_flatcrop3_cont_v25": ("C092", "Carina Nebula"),
    "cosmic-smokescreen": ("M008", "Lagoon Nebula"),
    "revisiting-a-celestial-fireworks-display-2": ("B0427", "DEM L 190"),
    "cosmic-keyhole-2": ("B0121", "NGC 1999"),
    "amf-0b54a872-f693-49dd-98f1-ce38ab632701": ("M042", "Orion Nebula"),
    "hubble_ngc1977_p2042b_wfc3_acs_display": ("NGC-1977", "NGC 1977"),
    "hh-45": ("NGC-1977", "NGC 1977"),
    "amf-3f259719-646d-49fc-9bd6-737581fb0b4a": ("G35", "G035.20-0.74"),
    "51636585444-c2b86a78c6-6k": ("LMC-N44", "LHA 120-N 44"),
    "amf-eb3cfef9-1adc-4dd9-aa9b-977b34be8603": ("J025157", "J025157.5+600606"),
    "amf-83f09f16-367b-4db2-8783-089d18958dd4": ("ABELL-78", "Abell 78"),
    "amf-c8df4e3a-809d-4734-819e-7fb7f7dac770": ("SH2-302", "Snowman Nebula"),
    "amf-bb9fb0df-9641-4e68-9c15-bc04026a42fa": ("IC-2631", "IC 2631"),
    "amf-a027473f-fccd-4695-bce2-b6be27553910": ("IC-4628", "Prawn Nebula"),
    "amf-3915ff47-0300-4553-89a7-59f81bca71c6": ("NGC-6891", "NGC 6891"),
    "amf-231cf630-f2a3-4083-96fe-188ff5d810ed": ("NGC-2438", "NGC 2438"),
    "amf-6f468931-5e62-4acd-8614-c3815c90d17b": ("LDN-1165", "LDN 1165"),
    "amf-abed90b8-737d-4d85-a9bf-593775b033a4": ("IC-2631", "IC 2631"),
    "amf-a4840c99-fece-4382-872a-790d0ce781d9": ("NGC-2024", "Flame Nebula"),
    "amf-3f49feb8-7a8b-49be-9908-0af3b448fce2": ("NGC-2024", "Flame Nebula"),
    "amf-37dbb069-7f58-45ca-84f4-f4c8266959c4": ("J203441", "J203441.7+405216"),
    "amf-9d077508-e326-43d5-9637-ef7ca17e2cb7": ("DEM-L249", "DEM L 249"),
    "amf-d9e71209-f8dc-45ec-857c-83d8d0ea0cf9": ("NGC-1535", "NGC 1535"),
    "amf-eccc003f-a08f-4750-9399-4173f3828a2b": ("NGC-2313", "NGC 2313"),
    "amf-3b88e2fc-3370-4f86-a593-393108a0ce26": ("AFGL-5180", "AFGL 5180"),
    "amf-dc4ee05c-465e-4d1c-82a2-5e4141346ce9": ("HH-111", "HH 111"),
    "amf-0794a615-06ad-4018-b457-f2161af7eebf": ("HBC-672", "HBC 672"),
    "amf-6c5ee0f6-92d2-4ba4-94c8-08a5d657649a": ("B1015", "1E 0102.2-7219"),
    "ag-carinae-2": ("AG-CAR", "AG Carinae"),
}
DISTANCE = r"(?P<mid>\d[\d,]*(?:\.\d+)?)(?:\s*(?:(?:±|\+/-)\s*(?P<error>\d[\d,.]*)|(?:to|–|-)\s*(?P<upper>\d[\d,.]*)))?\s*(?P<magnitude>million|billion|thousand)?\s*[- ]*light[- ]years"


def retrieve(url, data=None):
    for attempt in range(3):
        try:
            request = Request(url, data=data, headers={"User-Agent": "Universe-Observatory/1.0"})
            with urlopen(request, timeout=25) as response:
                return response.read(), response.url
        except OSError:
            if attempt == 2:
                raise


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def parse_distance(text, contextual=False):
    suffix = r"\b(?:\s+\w+){0,2}\s+(?:away|from (?:the )?Earth|distant)\b" if contextual else r"\b"
    match = re.search(r"\b" + DISTANCE + suffix, text, re.I)
    if not match:
        return None
    mid = float(match["mid"].replace(",", ""))
    factor = {None: 1, "thousand": 1e3, "million": 1e6, "billion": 1e9}[match["magnitude"]]
    if match["error"]:
        error = float(match["error"].replace(",", ""))
        return [(mid - error) * factor, mid * factor, (mid + error) * factor]
    if match["upper"]:
        upper = float(match["upper"].replace(",", ""))
        return [mid * factor, (mid + upper) / 2 * factor, upper * factor]
    return [None, mid * factor, None]


def sexagesimal(text, multiplier=1):
    first, minute, second = map(float, text.split(":"))
    return (-1 if text.startswith("-") else 1) * (abs(first) + minute / 60 + second / 3600) * multiplier


def apply_verified_references(entry):
    key = entry["id"]
    if key == "C011":
        entry["distance_pc"] = [2729.84082, 2829.4939, 2962.96045]
        entry["distance_url"] = "https://vizier.cfa.harvard.edu/viz-bin/VizieR-5?-source=I%2F352%2Fgedr3dis&Source=2014149897293278848"
        entry["distance_source"] = "Gaia EDR3 · BD +60°2522"
        entry["ionizing_star"] = {
            "name": "BD +60°2522",
            "radec_deg": [sexagesimal("23:20:44.5134945744", 15), sexagesimal("+61:11:40.530567984")],
            "apparent_mag": 8.65,
            "passband": "V",
            "source_url": "https://simbad.harvard.edu/simbad/sim-id?Ident=BD%2B60+2522",
        }
    if key in DISTANCE_REFERENCES:
        light_years, url = DISTANCE_REFERENCES[key]
        bounds = light_years if isinstance(light_years, tuple) else (None, light_years, None)
        entry["distance_pc"] = [value / PARSEC_TO_LIGHT_YEARS if value is not None else None for value in bounds]
        entry["distance_url"] = url
    if key in GAIA_PN_DISTANCES_PC:
        entry["distance_pc"] = list(GAIA_PN_DISTANCES_PC[key])
        entry["distance_url"] = "https://vizier.cfa.harvard.edu/viz-bin/VizieR-3?-source=J%2FA%2BA%2F656%2FA51%2Ftablea2"
    if key in GAIA_EDR3_PN_DISTANCES_PC:
        entry["distance_pc"] = list(GAIA_EDR3_PN_DISTANCES_PC[key])
        entry["distance_url"] = GAIA_EDR3_PN_URL
        entry["distance_source"] = "Gaia EDR3 · Chornay & Walton (2021)"
    if key in GAIA_EDR3_IONIZING_STARS:
        source_id, ra, dec, magnitude = GAIA_EDR3_IONIZING_STARS[key]
        entry["ionizing_star"] = {
            "name": f"Gaia EDR3 {source_id}",
            "radec_deg": [ra, dec],
            "apparent_mag": magnitude,
            "passband": "G",
            "source_url": GAIA_EDR3_PN_URL,
        }
    if key in POSITION_REFERENCES:
        ra, dec, url = POSITION_REFERENCES[key]
        entry["radec_deg"] = [sexagesimal(ra, 15), sexagesimal(dec)]
        entry["position_source"] = "Hubble 관측 자료"
        entry["position_url"] = url
    elif key == "G35":
        # The coordinates are encoded in the published Galactic identifier G035.20-0.74.
        lon, lat = map(math.radians, (35.20, -0.74))
        x, y, z = ICRS_TO_GALACTIC.T @ (math.cos(lon) * math.cos(lat), math.sin(lon) * math.cos(lat), math.sin(lat))
        entry["radec_deg"] = [math.degrees(math.atan2(y, x)) % 360, math.degrees(math.asin(z))]
        entry["position_source"] = "NASA 공개 은하 좌표"
        entry["position_url"] = "https://science.nasa.gov/image-detail/amf-3f259719-646d-49fc-9bd6-737581fb0b4a/"
    elif entry["radec_deg"] is not None:
        entry["position_url"] = MAST if entry["position_source"].startswith("MAST") else SKYMAP
    if key in {"B0424", "C033", "C034", "CYGNUS-RIM"}:
        entry["distance_pc"] = list(CYGNUS_DISTANCE_PC)
        entry["distance_url"] = CYGNUS_DISTANCE_SOURCE
        entry["distance_source"] = "Gaia EDR3 · Fesen et al. (2021)"
        if key != "B0424":
            entry["distance_reference_target"] = "백조자리 고리 중심"
            entry["parent_nebula"] = "B0424"
    if key == "B0424":
        entry["radec_deg"] = [sexagesimal("20:51:11.2", 15), sexagesimal("31:03:10")]
        entry["angular_diameter_deg"] = 2.88  # Main emission, excluding the southern blowout.
        entry["position_source"] = "Fesen et al. (2021) · main emission centre"
        entry["position_url"] = CYGNUS_DISTANCE_SOURCE
        entry["aliases"] = sorted(set(entry["aliases"]) | {"Cygnus Loop", "SNR G074.0-08.5"})
    return entry


def resolve(names, sky):
    for name in dict.fromkeys(names):
        request = {"service": "Mast.Name.Lookup", "params": {"input": name, "format": "json"}}
        data, _ = retrieve(MAST, urlencode({"request": json.dumps(request)}).encode())
        for match in json.loads(data).get("resolvedCoordinate") or ():
            ra, dec = match["ra"], match["decl"]
            if sky is not None:
                vector = equatorial_to_galactic(ra, dec, 1.0)
                lon, lat = map(math.radians, sky)
                expected = (math.cos(lon) * math.cos(lat), math.sin(lon) * math.cos(lat), math.sin(lat))
                if sum(x * y for x, y in zip(vector, expected)) < math.cos(math.radians(2)):
                    continue
            return [ra, dec], f"MAST · {match['resolver']}", match["canonicalName"].strip()
    if sky is None:
        return None, "", ""
    lon, lat = map(math.radians, sky)
    x, y, z = ICRS_TO_GALACTIC.T @ (math.cos(lon) * math.cos(lat), math.sin(lon) * math.cos(lat), math.sin(lat))
    return [math.degrees(math.atan2(y, x)) % 360, math.degrees(math.asin(z))], "NASA Hubble Skymap", ""


def get_photo(raw_html, key, mission, observation):
    match = re.search(r'<meta property="og:image" content="([^"]+)"', raw_html)
    if not match or not (url := unescape(match[1])).startswith("https://"):
        return None
    keep_size = observation in {"crab-nebula-1999", "crab-nebula-2024"}
    wide_field = key == "B0424" and observation in {"cygnus-loop-nebula", "beyond-the-veil"}
    if keep_size or wide_field or observation in {"ring-nebula-miri-image", "supernova-remnant-cassiopeia-a-december-2004"}:
        url = url.split("/jcr:content/", 1)[0]
    if wide_field:
        return save_photo(url, key, mission, observation, max_side=4096)
    return save_photo(url, key, mission, observation, max_side=None if keep_size else 1800)


def save_photo(url, key, mission, observation, *, max_side=1800):
    name = f"{key.lower()}-{observation}.jpg"
    path = DEST / name
    if not path.is_file():
        data, _ = retrieve(url)
        with Image.open(BytesIO(data)) as source:
            photo = source.convert("RGB")
            if max_side is not None:
                photo.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            photo.save(path, "JPEG", quality=95, subsampling=0)
    with Image.open(path) as photo:
        return {"texture": f"assets/textures/nebulae/{name}", "image_url": url,
                "mission": mission, "aspect": photo.width / photo.height}


def add_cats_eye_observations(entry):
    saved = {photo["image_url"] for photo in entry["images"]}
    for filename, mission, label in (
        ("Hubble_CatsEye_2026_FullsizeOriginal_potm2602b.tif", "Hubble", "hubble-core-2026"),
        ("Hubble_Euclid_CatsEye_2026_PubTiff_4K_potm2602c.tif", "Hubble / Euclid", "hubble-euclid-2026"),
    ):
        url = CATS_EYE_IMAGE_ROOT + filename
        if url not in saved:
            photo = save_photo(url, entry["id"], mission, label, max_side=None)
            photo["url"] = CATS_EYE_2026_RELEASE
            entry["images"].append(photo)


def add_cassiopeia_dust_observations(entry):
    root = "https://assets.science.nasa.gov/content/dam/science/missions/webb/science/2026/11/"
    saved = {photo["image_url"] for photo in entry["images"]}
    for filename, slug, mission, label in (
        ("STScI-01M6PRXJ9A7S81CH1C9SJP1MB0.jpg", "dust-in-cassiopeia-a-miri-image",
         "Webb MIRI · 2026", "webb-dust-2026"),
        ("STScI-01M6PT7EF5KH628JM4PR035F5T.jpg", "dust-in-cassiopeia-a-spitzer-and-webb",
         "Spitzer / Webb · 2026", "spitzer-webb-dust-2026"),
    ):
        url = root + filename
        if url not in saved:
            photo = save_photo(url, entry["id"], mission, label, max_side=None)
            photo["url"] = WEBB + slug + "/"
            entry["images"].append(photo)


def tycho_entry():
    images = [
        save_photo(TYCHO_RELEASE + file, "TYCHO", mission, observation)
        for file, mission, observation in (
            ("tycho_lg.jpg", "Chandra / Optical / VLA", "composite-2026"),
            ("tycho_xray.jpg", "Chandra ACIS", "xray-2026"),
        )
    ]
    for image in images:
        image["url"] = TYCHO_RELEASE
    return {
        "id": "TYCHO", "name": "Tycho's Supernova Remnant",
        "aliases": ["Tycho", "Tycho's Supernova Remnant", "SN 1572", "G120.1+01.4"],
        "radec_deg": [sexagesimal("00:25:17", 15), sexagesimal("64:08:37")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": TYCHO_RELEASE,
        "distance_pc": [value / PARSEC_TO_LIGHT_YEARS for value in (8280, 9200, 10120)],
        "distance_url": TYCHO_RELEASE, "images": images, "model": tycho_model(),
    }


def tycho_model(archive=None):
    path = ROOT / "assets/models/nebulae/tycho-chandra-cutaway.glb"
    if not path.is_file():
        import trimesh

        archive = BytesIO(retrieve(TYCHO_ARCHIVE)[0]) if archive is None else archive
        scene = trimesh.Scene()
        with ZipFile(archive) as source:
            for name, component, color, offset in (
                ("tycho_inner_left.stl", "Ejecta", (245, 146, 86, 255), -50),
                ("tycho_outer_left.stl", "Shock wave", (119, 180, 243, 255), 50),
            ):
                mesh = trimesh.load(BytesIO(source.read(name)), file_type="stl", force="mesh")
                if mesh.is_empty:
                    raise ValueError(f"Empty Tycho component: {name}")
                mesh.visual.vertex_colors = color
                # Display the published cutaway components side by side at one scale.
                mesh.apply_translation((offset + 37., -18., 0.))
                scene.add_geometry(mesh, node_name=component, geom_name=component)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(scene.export(file_type="glb"))
        temporary.replace(path)
    return {"file": path.relative_to(ROOT).as_posix(), "url": TYCHO_MODEL,
            "asset_url": TYCHO_ARCHIVE, "textured": False,
            "vertex_colors": True, "color": [1., 1., 1.]}


def sn1987a_entry():
    source = "https://chandra.harvard.edu/deadstar/sn1987a.html"
    mesh_url = "https://chandra.harvard.edu/deadstar/images/SN1987A_COMBINED_pareddown.stl"
    webb = "https://esawebb.org/images/SN1987a-1/"
    path = ROOT / "assets/models/nebulae/sn-1987a-chandra.glb"
    save_stl_model(mesh_url, path)
    photo = save_photo("https://esawebb.org/media/archives/images/original/SN1987a-1.tif",
                       "SN-1987A", "Webb NIRCam", "webb-2023")
    photo["url"] = webb
    return {
        "id": "SN-1987A", "name": "Supernova 1987A",
        "aliases": ["SN 1987A", "SN1987A", "Supernova 1987A"],
        "radec_deg": [sexagesimal("05:35:28.16", 15), sexagesimal("-69:16:15.67")],
        "position_source": "ESA/Webb 관측 영상 중심", "position_url": webb,
        "distance_pc": [None, 168000 / PARSEC_TO_LIGHT_YEARS, None],
        "distance_url": webb, "images": [photo],
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": mesh_url,
                  "textured": False, "color": [.90, .56, .38]},
    }


def save_stl_model(url, path):
    if path.is_file():
        return
    import trimesh  # Asset conversion only.

    mesh = trimesh.load(BytesIO(retrieve(url)[0]), file_type="stl", force="mesh")
    if mesh.is_empty:
        raise ValueError(f"Empty mesh at {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    # Store surface normals so the runtime importer can skip generating
    # them triangle by triangle when the camera arrives at a target.
    glb = mesh.export(file_type="glb", include_normals=True)
    if path.suffix == ".bam":
        import gltf
        from panda3d.core import Filename, NodePath

        with NamedTemporaryFile(suffix=".glb", delete=False) as source:
            source.write(glb)
            source_path = Path(source.name)
        try:
            model = NodePath(gltf.load_model(str(source_path)))
            if not model.writeBamFile(Filename.fromOsSpecific(str(temporary))):
                raise OSError(f"Could not write runtime mesh {temporary}")
        finally:
            source_path.unlink()
    else:
        temporary.write_bytes(glb)
    temporary.replace(path)


def save_draco_model(asset_url, path):
    if not path.is_file():
        import DracoPy
        import trimesh

        binary, _ = retrieve(asset_url)
        json_size = struct.unpack_from("<I", binary, 12)[0]
        document = json.loads(binary[20:20 + json_size])
        primitive, = document["meshes"][0]["primitives"]
        draco = primitive["extensions"]["KHR_draco_mesh_compression"]
        view = document["bufferViews"][draco["bufferView"]]
        start = json_size + 28 + view.get("byteOffset", 0)
        decoded = DracoPy.decode(binary[start:start + view["byteLength"]])
        attributes = {item["unique_id"]: item["data"] for item in decoded.attributes}
        mesh = trimesh.Trimesh(vertices=attributes[draco["attributes"]["POSITION"]],
                              vertex_normals=attributes[draco["attributes"]["NORMAL"]],
                              faces=decoded.faces, process=False)
        node, = (node for node in document["nodes"] if node.get("mesh") == 0)
        x, y, z, w = node["rotation"]
        scene = trimesh.Scene()
        scene.add_geometry(mesh, transform=trimesh.transformations.quaternion_matrix((w, x, y, z)))
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(scene.export(file_type="glb", include_normals=True))
        temporary.replace(path)


def cassiopeia_webb_model():
    source = "https://science.nasa.gov/3d-resources/cassiopeia-a-supernova-b-2023/"
    filename = "Cassiopeia%20A%20Supernova%20%28B%29%20%282023%29"
    asset = f"https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/{filename}/{filename}.glb"
    path = ROOT / "assets/models/nebulae/cas-a-webb-runtime.glb"
    save_draco_model(asset, path)
    return {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": asset,
            "textured": False, "double_sided": True, "color": [1., .23, .23]}


def cassiopeia_iron_model():
    source = "https://science.nasa.gov/3d-resources/cassiopeia-a-supernova-c-2025/"
    filename = "Cassiopeia%20A%20Supernova%20%28C%29%20%282025%29"
    asset = f"https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/{filename}/{filename}.glb"
    path = ROOT / "assets/models/nebulae/cas-a-iron-runtime.glb"
    save_draco_model(asset, path)
    return {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": asset,
            "textured": False, "double_sided": True, "color": [.8, .8, .8]}


def bp_tau_entry():
    observation = "https://www.chandra.si.edu/photo/2025/3dmodels/"
    source = "https://science.nasa.gov/3d-resources/bp-tauri/"
    asset_url = ("https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/"
                 "3D%20Models/BP%20Tauri/BP%20Tauri.glb")
    path = ROOT / "assets/models/nebulae/bp-tauri-runtime.glb"
    save_draco_model(asset_url, path)
    photo = save_photo(observation + "3dmodels_bptau_astro.jpg", "BP-TAU", "Chandra / Pan-STARRS", "composite-2025")
    photo["url"] = observation + "more.html#bptaua"
    return {
        "id": "BP-TAU", "name": "BP Tauri",
        "aliases": ["BP Tau", "BP Tauri"],
        "radec_deg": [sexagesimal("04:19:16", 15), sexagesimal("29:06:27")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": observation,
        "distance_pc": [None, 415 / PARSEC_TO_LIGHT_YEARS, None],
        "distance_url": observation, "images": [photo],
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": asset_url,
                  "textured": False, "double_sided": True, "color": [.8, .8, .8]},
    }


def dg_tau_entry():
    observation = "https://www.chandra.harvard.edu/photo/2008/dgtau/"
    source = "https://www.chandra.harvard.edu/deadstar/dgtau.html"
    mesh_url = "https://chandra.harvard.edu/deadstar/images/3d_files/DG_Tau.stl"
    path = ROOT / "assets/models/nebulae/dg-tau-chandra.glb"
    save_stl_model(mesh_url, path)
    photo = save_photo(observation + "dgtau_xray.jpg", "DG-TAU", "Chandra ACIS", "jets-2008")
    photo["url"] = observation
    return {
        "id": "DG-TAU", "name": "DG Tauri",
        "aliases": ["DG Tau", "DG Tauri", "DG Tau jets"],
        "radec_deg": [sexagesimal("04:27:04.70", 15), sexagesimal("26:06:16.30")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": observation,
        "distance_pc": [None, 456 / PARSEC_TO_LIGHT_YEARS, None],
        "distance_url": observation, "images": [photo],
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": mesh_url,
                  "textured": False, "color": [.65, .78, .95]},
    }


def g292_entry():
    observation = "https://chandra.harvard.edu/photo/2022/g292/"
    source = "https://chandra.harvard.edu/deadstar/g292.html"
    mesh_url = "https://chandra.harvard.edu/photo/2025/3dmodels/3dmodels_testprint_g292.stl"
    path = ROOT / "assets/models/nebulae/g292-chandra.glb"
    save_stl_model(mesh_url, path)
    photo = save_photo(observation + "g292_lg.jpg", "G292", "Chandra / DSS2", "composite-2022")
    photo["url"] = observation
    return {
        "id": "G292", "name": "G292.0+1.8",
        "aliases": ["G292", "G292.0+1.8", "SNR G292.0+1.8"],
        "radec_deg": [sexagesimal("11:24:36", 15), sexagesimal("-59:16:00")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": observation,
        "distance_pc": [None, 20000 / PARSEC_TO_LIGHT_YEARS, None],
        "distance_url": observation, "images": [photo],
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": mesh_url,
                  "textured": False, "color": [.80, .84, .90]},
    }


def bam_preview_extent(path):
    from panda3d.core import Filename, Loader, NodePath

    model = NodePath(Loader.getGlobalPtr().loadSync(Filename.fromOsSpecific(str(path))))
    low, high = model.getTightBounds()
    return max(high - low)


def v745_sco_entry():
    observation = "https://chandra.si.edu/photo/2017/v745/"
    mesh_url = observation + "V745_combined.stl"
    path = ROOT / "assets/models/nebulae/v745-sco-chandra.bam"
    save_stl_model(mesh_url, path)
    photo = save_photo(observation + "v745_optical.jpg", "V745-SCO", "S. O’Connor · 2014 optical", "optical-2014")
    photo["url"] = observation
    return {
        "id": "V745-SCO", "name": "V745 Scorpii",
        "aliases": ["V745 Sco", "V745 Scorpii", "Nova Scorpii 1937", "V745-SCO"],
        "radec_deg": [sexagesimal("17:55:22.2", 15), sexagesimal("-33:14:58.6")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": observation,
        "distance_pc": [None, 25000 / PARSEC_TO_LIGHT_YEARS, None],
        "distance_url": observation, "images": [photo],
        "model": {"file": path.relative_to(ROOT).as_posix(),
                  "url": "https://www.chandra.si.edu/deadstar/v745.html", "asset_url": mesh_url,
                  "preview_extent": bam_preview_extent(path),
                  "textured": False, "color": [.80, .84, .90]},
    }


def u_scorpii_entry():
    source = "https://www.chandra.si.edu/deadstar/uscorpii.html"
    position = "https://archive.aavso.org/aavso-special-notice-197/"
    mesh_url = "https://chandra.si.edu/deadstar/images/3d_files/USCORPII_monotone.stl"
    path = ROOT / "assets/models/nebulae/u-scorpii-chandra.bam"
    save_stl_model(mesh_url, path)
    preview = save_photo("https://www.chandra.si.edu/photo/2020/3dmodels/3dmodels_nova_outburst.jpg",
                         "U-SCO", "Chandra · 2010 outburst simulation", "simulation")
    preview["url"] = source
    return {
        "id": "U-SCO", "name": "U Scorpii",
        "aliases": ["U Sco", "U Scorpii", "U-SCO"],
        "radec_deg": [sexagesimal("16:22:30.78", 15), sexagesimal("-17:52:42.8")],
        "position_source": "AAVSO Special Notice #197 (J2000)", "position_url": position,
        "distance_pc": [None, 40000 / PARSEC_TO_LIGHT_YEARS, None], "distance_url": source,
        "images": [preview],
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": mesh_url,
                  "preview_extent": bam_preview_extent(path), "textured": False, "color": [.80, .84, .90]},
    }


def cygnus_rim_entry():
    observation = "https://science.nasa.gov/asset/hubble/cygnus-loop/"
    position = "https://chandra.harvard.edu/photo/2025/3dmodels/"
    source = "https://chandra.harvard.edu/deadstar/cygnus.html"
    url = "https://chandra.harvard.edu/photo/2025/3dmodels/3dmodels_testprint_cygnus.stl"
    path = ROOT / "assets/models/nebulae/cygnus-rim-chandra.glb"
    save_stl_model(url, path)
    html, canonical = retrieve(observation)
    photo = get_photo(html.decode("utf-8"), "CYGNUS-RIM", "Hubble", "northeast-rim")
    if photo is None:
        raise ValueError("Missing Hubble Cygnus Loop image")
    photo["url"] = canonical
    return {
        "id": "CYGNUS-RIM", "name": "Cygnus Loop Northeast Rim",
        "aliases": ["Cygnus Loop Northeast Rim", "Cygnus Loop NE Rim"],
        "radec_deg": [sexagesimal("20:56:04.2", 15), sexagesimal("31:56:25.9")],
        "position_source": "Chandra X-ray Center (J2000)", "position_url": position,
        "distance_pc": list(CYGNUS_DISTANCE_PC), "distance_url": CYGNUS_DISTANCE_SOURCE,
        "distance_source": "Gaia EDR3 · Fesen et al. (2021)",
        "distance_reference_target": "백조자리 고리 중심", "images": [photo],
        "parent_nebula": "B0424",
        "model": {"file": path.relative_to(ROOT).as_posix(), "url": source, "asset_url": url,
                  "textured": False, "color": [.78, .83, .91]},
    }


def ic443_entries():
    distance = [None, 5000 / PARSEC_TO_LIGHT_YEARS, None]
    wide = save_photo(IC443_RELEASE + "ic443_lg.jpg", "IC-443", "Chandra / Optical", "wide-field")
    close = save_photo(IC443_RELEASE + "ic443_inset_xray.jpg", "J0617", "Chandra ACIS", "xray")
    for image in (wide, close):
        image["url"] = IC443_RELEASE
    path = ROOT / "assets" / "models" / "nebulae" / "j0617-chandra.glb"
    url = IC443_VR + "gltf/ic443_nebula.glb"
    if not path.is_file():
        data, _ = retrieve(url)
        if not data.startswith(b"glTF") or struct.unpack_from("<I", data, 8)[0] != len(data):
            raise ValueError("Invalid Chandra J0617 GLB")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    emission_url = IC443_VR + "textures/ic443_nebula_v1.png"
    emission = DEST / "j0617-chandra-emission.png"
    if not emission.is_file():
        data, _ = retrieve(emission_url)
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG" or "A" not in image.getbands():
                raise ValueError("Expected Chandra RGBA emission texture")
            image.verify()
        emission.write_bytes(data)
    parts = []
    for part, order, opacity in (("torus", 10, .35), ("blastwave", 11, .60), ("ejecta", 12, .95),
                                 ("nebula", 13, 1.0)):
        part_path = path.with_name(f"ic443-{part}.glb") if part != "nebula" else path
        part_texture = DEST / f"ic443-{part}.png" if part != "nebula" else emission
        part_url = IC443_VR + f"gltf/ic443_{part}.glb"
        texture_url = IC443_VR + f"textures/ic443_{part}_v1.png"
        if not part_path.is_file():
            blob, _ = retrieve(part_url)
            if not blob.startswith(b"glTF") or struct.unpack_from("<I", blob, 8)[0] != len(blob):
                raise ValueError(f"Invalid IC 443 mesh: {part}")
            part_path.write_bytes(blob)
        if not part_texture.is_file():
            blob, _ = retrieve(texture_url)
            with Image.open(BytesIO(blob)) as image:
                if image.format != "PNG" or "A" not in image.getbands():
                    raise ValueError(f"Expected IC 443 RGBA emission texture: {part}")
                image.verify()
            part_texture.write_bytes(blob)
        parts.append({"file": part_path.relative_to(ROOT).as_posix(), "emission": part_texture.relative_to(ROOT).as_posix(),
                      "asset_url": part_url, "emission_url": texture_url, "order": order, "opacity": opacity})
    return (
        {
            "id": "IC-443", "name": "Jellyfish Nebula", "aliases": ["IC 443", "Sh 2-248", "Jellyfish Nebula"],
            "radec_deg": [sexagesimal("06:17:00", 15), sexagesimal("22:34:11.998901")],
            "position_source": "SIMBAD (ICRS)", "position_url": "https://simbad.cds.unistra.fr/simbad/sim-id?Ident=IC+443",
            "distance_pc": distance, "distance_url": IC443_RELEASE, "images": [wide, close],
            "model": {"url": IC443_VR, "layers": parts},
        },
        {
            "id": "J0617", "name": "IC 443 Pulsar Wind Nebula",
            "aliases": ["J0617", "CXOU J061705.3+222127", "IC 443 Pulsar Wind Nebula"],
            "radec_deg": [sexagesimal("06:17:05.3", 15), sexagesimal("22:21:27")],
            "position_source": "Chandra X-ray Center (J2000)", "position_url": IC443_RELEASE,
            "distance_pc": distance, "distance_url": IC443_RELEASE, "images": [close, wide],
            "model": {"file": path.relative_to(ROOT).as_posix(), "url": IC443_VR, "asset_url": url,
                      "emission": emission.relative_to(ROOT).as_posix(), "emission_url": emission_url},
        },
    )


def published_fields(html):
    fields = {}
    for label, value in re.findall(r'<h2 class="label [^"]+">([^<]+)</h2>\s*<p[^>]*>(.*?)</p>', html, re.S):
        fields[label.casefold()] = plain(value)
    for label in ("Distance", "R.A. Position", "Dec. Position", "Object Name"):
        match = re.search(rf'class="stma-tooltip-title">{re.escape(label)}</span>.*?</div>\s*</[^>]+>\s*(?:<[^>]+>\s*)*([^<>]+?)\s*</', html, re.S)
        if match:
            fields.setdefault(label.casefold(), plain(match[1]))
    return fields


def build_entry(key, name, url, mission, sky=None, description=""):
    page, canonical = retrieve(url)
    html = page.decode("utf-8")
    fields = published_fields(html)
    title = plain(re.search(r"<title>(.*?)</title>", html, re.S)[1])
    # Generic redirect or placeholder metadata must not become a nebula image.
    if "/404" in canonical or title in {"NASA Science", "Hubble - NASA Science"}:
        raise ValueError(f"No target release at {canonical}")
    article = plain(html[html.find("<main"):html.rfind("</main>")])
    distance = parse_distance(fields.get("distance", ""))
    if not description and "/image-detail/" in canonical:
        match = re.search(r'<meta name="description" content="([^"]+)"', html)
        if match:
            description = unescape(match[1])
    if distance is None:
        distance = parse_distance(description, True)
    if distance is None and (mission == "Webb" or key in {"B0206", "B0209", "B0227", "B0512", "B0702", "B0730", "B0810", "B0904", "B1018", "B1022", "B1031", "B1104", "B1115"}):
        distance = parse_distance(article, True)
    identifiers = re.findall(r"\b(?:NGC|IC)\s*\d{2,4}\b", fields.get("object name", "") + " " + description)
    if not identifiers and not key.startswith("M") and sky is not None:
        identifiers = re.findall(r"\b(?:NGC|IC)\s*\d{2,4}\b", article)[:2]
    query = [name, *identifiers] if not key.startswith("M") else [f"M {int(key[1:])}", name, *identifiers]
    if name.startswith("Nebula "):
        query = [name.removeprefix("Nebula "), *query]
    try:
        radec, position_source, primary = resolve(query[:4], sky)
    except OSError:
        radec, position_source, primary = resolve((), sky)
    observation = url.rstrip("/").rsplit("/", 1)[-1] if mission != "Hubble" or sky is None else "hubble"
    image = get_photo(html, key, mission, observation)
    if image is None:
        raise ValueError(f"No published image metadata for {canonical}")
    image["url"] = canonical
    distances = [value / PARSEC_TO_LIGHT_YEARS if value is not None else None for value in distance] if distance else None
    names = [name, *identifiers, primary]
    if key[:1] in {"C", "M"} and key[1:].isdigit():
        index = int(key[1:])
        names.extend((f"{key[0]}{index}", f"{'Messier' if key[0] == 'M' else 'Caldwell'} {index}"))
    return apply_verified_references({
        "id": key, "name": name, "aliases": sorted(set(filter(None, names))),
        "radec_deg": radec, "position_source": position_source,
        "distance_pc": distances, "distance_url": canonical if distances else None, "images": [image],
    })


def skymap_entry(item):
    key = item["cm_id"]
    name = re.sub(r" \([CM]\d+\)$", "", item["name"])
    sky = (-float(item["longitude"]) % 360, float(item["latitude"]))
    return build_entry(key, name, item["url"], "Hubble", sky, item["description"])


def download_models(entries):
    model_path = ROOT / "assets" / "models" / "nebulae"
    model_path.mkdir(parents=True, exist_ok=True)
    for key, source in MODEL_URLS.items():
        if key not in entries:
            continue
        file = model_path / f"{key.lower()}-runtime.glb"
        if not file.is_file():
            html, _ = retrieve(source)
            match = re.search(rb'<model-viewer\b[^>]*\bsrc="([^"]+\.glb)"', html)
            if not match:
                raise ValueError(f"Missing GLB on {source}")
            content, _ = retrieve(unescape(match[1].decode()))
            if not content.startswith(b"glTF"):
                raise ValueError(f"Invalid GLB from {source}")
            with TemporaryDirectory() as work:
                source_file = Path(work) / "nasa-original.glb"
                source_file.write_bytes(content)
                cli = "npx.cmd" if sys.platform == "win32" else "npx"
                subprocess.run((cli, "--yes", "@gltf-transform/cli@4.3.0", "copy", str(source_file), str(file)), check=True)
        replace_webp_textures(file)
        with file.open("rb") as stream:
            header = stream.read(20)
            gltf = json.loads(stream.read(struct.unpack_from("<I", header, 12)[0]))
        material = gltf["materials"][0]["pbrMetallicRoughness"]
        entries[key]["model"] = {
            "file": file.relative_to(ROOT).as_posix(), "url": source,
            "textured": "baseColorTexture" in material,
            "color": material.get("baseColorFactor", [1, 1, 1])[:3],
        }


def replace_webp_textures(file):
    blob = file.read_bytes()
    length = struct.unpack_from("<I", blob, 12)[0]
    document = json.loads(blob[20:20 + length])
    extension = "EXT_texture_webp"
    if extension not in document.get("extensionsUsed", []):
        return
    buffers = bytearray(blob[28 + length:])
    converted = set()
    for texture in document.get("textures", []):
        info = texture.get("extensions", {}).pop(extension, None)
        if info is None:
            continue
        texture["source"] = image_index = info["source"]
        if image_index in converted:
            continue
        image = document["images"][image_index]
        view = document["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        with Image.open(BytesIO(buffers[start:start + view["byteLength"]])) as webp:
            output = BytesIO()
            webp.save(output, format="PNG")
        png = output.getvalue()
        buffers.extend(bytes(-len(buffers) % 4))
        view.update(byteOffset=len(buffers), byteLength=len(png))
        image["mimeType"] = "image/png"
        buffers.extend(png)
        converted.add(image_index)
    for key in ("extensionsUsed", "extensionsRequired"):
        if extension in document.get(key, ()):
            document[key].remove(extension)
    buffers.extend(bytes(-len(buffers) % 4))
    document["buffers"][0]["byteLength"] = len(buffers)
    metadata = json.dumps(document, separators=(",", ":")).encode()
    metadata += b" " * (-len(metadata) % 4)
    temporary = file.with_suffix(".tmp")
    with temporary.open("wb") as stream:
        stream.write(struct.pack("<4sII", b"glTF", 2, 28 + len(metadata) + len(buffers)))
        stream.write(struct.pack("<I4s", len(metadata), b"JSON"))
        stream.write(metadata)
        stream.write(struct.pack("<I4s", len(buffers), b"BIN\0"))
        stream.write(buffers)
    temporary.replace(file)


def main(refine=False):
    DEST.mkdir(parents=True, exist_ok=True)
    overview = DEST.parent / "milky_way_eso1339g.jpg"
    if not overview.is_file():
        overview.write_bytes(retrieve(OVERVIEW)[0])
    if refine:
        previous = json.loads(CATALOGUE.read_text(encoding="utf-8"))
        entries = {entry["id"]: apply_verified_references(entry) for entry in previous["objects"]}
        nebulae = [None] * previous["hubble_count"]
        failures = previous["failed"]
    else:
        source = json.loads(retrieve(SKYMAP)[0])
        nebulae = [row for row in source if row["category"] == "N"]
        entries, failures = {}, []
    gallery_html, _ = retrieve(GALLERY)
    gallery_urls = list(dict.fromkeys(re.findall(
        r'<a\b[^>]*href="(https://science\.nasa\.gov/image-detail/[^"]+)"', gallery_html.decode("utf-8")
    )))
    stored_urls = {image["url"] for entry in entries.values() for image in entry["images"]}
    with ThreadPoolExecutor(max_workers=9) as pool:
        jobs = []
        if not refine:
            jobs += [(item["cm_id"], pool.submit(skymap_entry, item)) for item in nebulae]
            jobs += [(key, pool.submit(build_entry, key, name, f"{WEBB}{slug}/", "Webb"))
                     for key, name, slug in WEBB_RELEASES]
        jobs += [(key, pool.submit(build_entry, key, name, url, mission))
                 for key, name, url, mission in EXTRA_RELEASES if url not in stored_urls]
        for url in gallery_urls:
            slug = url.rstrip("/").rsplit("/", 1)[-1]
            if slug in GALLERY_TARGETS and url not in stored_urls:
                key, name = GALLERY_TARGETS[slug]
                jobs.append((key, pool.submit(build_entry, key, name, url, "Hubble")))
        for key, job in jobs:
            try:
                entry = job.result()
            except (OSError, ValueError, TypeError, KeyError) as error:
                failures.append((key, str(error)))
                print(f"{key}: {error}", flush=True)
                continue
            if key in entries:
                stored_images = {image["image_url"] for image in entries[key]["images"]}
                entries[key]["images"].extend(image for image in entry["images"] if image["image_url"] not in stored_images)
                if entries[key]["distance_pc"] is None and entry["distance_pc"] is not None:
                    entries[key]["distance_pc"] = entry["distance_pc"]
                    entries[key]["distance_url"] = entry["distance_url"]
                if entries[key]["radec_deg"] is None and entry["radec_deg"] is not None:
                    for field in ("radec_deg", "position_source", "position_url"):
                        entries[key][field] = entry[field]
            else:
                entries[key] = entry
            print(f"{key}: {entry['name']} | {entry['distance_pc']} | {entry['position_source']}", flush=True)
    for key, (url, mission) in IMAGE_REFERENCES.items():
        if key in entries:
            data, canonical = retrieve(url)
            photo = get_photo(data.decode("utf-8"), key, mission, "target")
            if photo:
                photo["url"] = canonical
                entries[key]["images"][0] = photo
    entries["TYCHO"] = tycho_entry()
    entries["DG-TAU"] = dg_tau_entry()
    entries["BP-TAU"] = bp_tau_entry()
    entries["SN-1987A"] = sn1987a_entry()
    entries["G292"] = g292_entry()
    entries["V745-SCO"] = v745_sco_entry()
    entries["U-SCO"] = u_scorpii_entry()
    entries["CYGNUS-RIM"] = cygnus_rim_entry()
    entries.update((entry["id"], entry) for entry in ic443_entries())
    if "C006" in entries:
        add_cats_eye_observations(entries["C006"])
    download_models(entries)
    if "CAS-A" in entries:
        add_cassiopeia_dust_observations(entries["CAS-A"])
        entries["CAS-A"]["model"] = cassiopeia_webb_model()
        entries["CAS-A"]["iron_model"] = cassiopeia_iron_model()
    output = {"skymap": SKYMAP, "hubble_count": len(nebulae), "gallery": GALLERY,
              "gallery_count": len(gallery_urls), "failed": failures, "objects": list(entries.values())}
    temporary = CATALOGUE.with_suffix(".tmp")
    temporary.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(CATALOGUE)
    print(f"Saved {len(entries)} targets with {sum(len(item['images']) for item in entries.values())} images")


if __name__ == "__main__":
    main(refine="--refine" in sys.argv)

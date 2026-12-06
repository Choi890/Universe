"""Fetch the S-star orbital elements around Sgr A* (Gillessen et al. 2017, ApJ 837, 30)."""

import json
from urllib.request import urlopen

from fetch_nasa_surfaces import ASSET_DIR


VIZIER = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
SOURCE = "J/ApJ/837/30/table3"
COLUMNS = ("Star", "a", "e", "i", "Omega", "w", "Tp", "Per", "SpT", "Kmag")


def fetch_rows():
    url = f"{VIZIER}?-source={SOURCE}&-out.max=unlimited&-out={','.join(COLUMNS)}"
    with urlopen(url, timeout=120) as response:
        lines = response.read().decode("utf-8").splitlines()
    rows = [line.split("\t") for line in lines if line and not line.startswith("#")]
    header = rows[0]
    return [dict(zip(header, (value.strip() for value in row))) for row in rows[3:] if len(row) == len(header)]


def main():
    stars = []
    for row in fetch_rows():
        if not row["Per"] or float(row["a"]) <= 0 or float(row["e"]) >= 1:
            continue  # S111 is unbound in the published fit.
        stars.append({
            "name": row["Star"], "a_arcsec": float(row["a"]), "e": float(row["e"]),
            "i_deg": float(row["i"]), "node_deg": float(row["Omega"]), "periapsis_deg": float(row["w"]),
            "tp_year": float(row["Tp"]), "period_year": float(row["Per"]),
            "type": {"e": "early", "l": "late"}.get(row["SpT"], ""), "k_mag": float(row["Kmag"]),
        })
    payload = {
        "source": "Gillessen et al. 2017, ApJ 837, 30 · VizieR J/ApJ/837/30",
        "distance_pc": 8320.0, "mass_msun": 4.28e6, "stars": stars,
    }
    path = ASSET_DIR / "science" / "s_stars.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(stars)} S-star orbits -> {path}")


def prepare_eht_ring():
    """Fade the EHT release image to black outside the ring.

    The image is drawn additively at its measured angular size. Without the
    fade, its faint square border would show around the shadow.
    """
    import numpy as np
    from PIL import Image

    source = ASSET_DIR / "textures" / "sgr_a_eht.jpg"
    image = np.asarray(Image.open(source).convert("RGB"), dtype=np.float32)
    height, width, _ = image.shape
    y, x = np.indices((height, width), dtype=np.float32)
    radius = np.hypot(x - (width - 1) / 2, y - (height - 1) / 2) / (width / 2)
    # The ring peaks at 0.353 of the half-width; keep its outer glow.
    fade = np.clip((0.86 - radius) / 0.24, 0.0, 1.0) ** 2
    floor = np.percentile(image[radius > 0.9], 90, axis=0)
    ring = np.clip(image - floor, 0, 255) * fade[..., None]
    Image.fromarray(ring.round().astype(np.uint8)).save(ASSET_DIR / "textures" / "sgr_a_eht_ring.png")


if __name__ == "__main__":
    main()
    prepare_eht_ring()

"""Fetch Johnson V <= 7.5 Hipparcos stars from CDS/VizieR."""

from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


SOURCE = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
DESTINATION = Path(__file__).resolve().parents[1] / "assets" / "science" / "hipparcos.tsv"
PARAMS = {
    "-source": "I/239/hip_main", "-out.max": 50000,
    "-out": "HIP,_RA.icrs,_DE.icrs,Vmag,B-V,Plx,e_Plx,pmRA,pmDE", "Vmag": "..7.5",
}


def fetch_rows(params):
    with urlopen(f"{SOURCE}?{urlencode(params)}", timeout=60) as response:
        catalog = response.read().decode("utf-8")
    rows = []
    for line in catalog.splitlines():
        columns = [column.strip() for column in line.split("\t")]
        if len(columns) == 9 and columns[0].isdigit() and all(columns[1:4]):
            rows.append("\t".join(value or "nan" for value in columns))
    return rows


def named_star_rows():
    params = {key: value for key, value in PARAMS.items() if key != "Vmag"}
    params["HIP"] = "32349,69673,70890,91262"
    rows = fetch_rows(params)
    if {row.split("\t", 1)[0] for row in rows} != set(params["HIP"].split(",")):
        raise ValueError("Incomplete named-star Hipparcos result")
    return rows


def main() -> None:
    rows = fetch_rows(PARAMS)
    if not 20_000 < len(rows) < PARAMS["-out.max"]:
        raise ValueError(f"Unexpected Hipparcos row count: {len(rows)}")
    by_hip = {int(row.split("\t", 1)[0]): row for row in (*rows, *named_star_rows())}
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    header = ("# ESA Hipparcos Catalogue, CDS I/239/hip_main, Vmag <= 7.5 plus named targets\n"
              "# HIP\tRA_ICRS_J2000_DEG\tDEC_ICRS_J2000_DEG\tVMAG\tB_V\tPARALLAX_MAS\tPARALLAX_ERROR_MAS\tPM_RA_MAS_YR\tPM_DEC_MAS_YR\n")
    temporary = DESTINATION.with_suffix(".tmp")
    temporary.write_text(header + "\n".join(by_hip[key] for key in sorted(by_hip)) + "\n", encoding="utf-8")
    temporary.replace(DESTINATION)
    print(f"Saved {len(by_hip):,} stars to {DESTINATION}")


if __name__ == "__main__":
    main()

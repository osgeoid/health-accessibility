"""Make sample-data/sumba_boundaries.gpkg: desa, kecamatan and kabupaten of Sumba, from Badan Informasi Geospasial.

  python sample-data/make_boundaries.py <bataswilayah_20260601_clean.gpkg>

Source: the administrative boundaries of BIG, release 2026-06-01 (layer metadata TASWIL1000020260612DESAKEL_AR),
from https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH , in the cleaned copy of the maintainer's
`idn-bnd` project (invalid rings repaired with no change of area, Z dropped, and the codes of BPS 2025_1 and
Kemendagri 2025 added to every row from the BPS relation table, sig.bps.go.id/kode-relasi).

Steps:
1. The desa of the four kabupaten of Sumba in Nusa Tenggara Timur. Left out: 12 rows of Sumba Barat named "Area
   Tidak Terdefinisi" (TIPADM 999, no codes, 0.03 km2 in all).
2. The desa are simplified as one coverage with shapely.coverage_simplify, tolerance 0.0001 degrees (about 11 m):
   each shared edge is simplified once for both neighbours, so no gaps or overlaps appear. The full detail made a
   20.6 MB file; the change of area is measured and printed.
3. Kecamatan and kabupaten are merged from the simplified desa, so the three layers nest exactly. Kecamatan are
   merged by the Kemendagri code, which BIG's boundaries follow. The BPS kecamatan code stays on the desa only: six
   desa that Kemendagri places in Kodi Bangedo (53.18.06) carry the BPS code of Kodi Balaghar (5317011). The script
   lists them.

EPSG:4326 is kept: choosing a projected CRS is part of Chapter 1. Both code systems are kept side by side, because
they differ: 5317 is Sumba Barat Daya for BPS and Sumba Tengah (53.17) for Kemendagri. Needs Python with geopandas
and shapely 2.1 or later.
"""
import hashlib
import sys
from pathlib import Path

import geopandas as gpd
import shapely

OUT = Path(__file__).resolve().parent / "sumba_boundaries.gpkg"
WHERE = "a1name = 'NUSA TENGGARA TIMUR' AND a2name LIKE 'KABUPATEN SUMBA%' AND TIPADM IN (1, 2)"
TOLERANCE = 0.0001                                    # degrees, about 11 m
DESA = {"a4bps": "desa_bps", "a4wapp": "desa_kemendagri", "a4name": "desa", "a4type": "tipe",
        "a3bps": "kec_bps", "a3wapp": "kec_kemendagri", "a3name": "kecamatan",
        "a2bps": "kab_bps", "a2wapp": "kab_kemendagri", "a2name": "kabupaten",
        "Status": "status_batas", "LUASWH": "luas_big_km2"}
KEC = ["kec_kemendagri", "kecamatan", "kab_bps", "kab_kemendagri", "kabupaten"]
KAB = ["kab_bps", "kab_kemendagri", "kabupaten"]


def km2(g):
    return g.to_crs("EPSG:6933").area / 1e6          # an equal-area CRS, for the printed checks only


def main() -> None:
    g = gpd.read_file(sys.argv[1], layer="desa", where=WHERE)
    g = g[list(DESA) + ["geometry"]].rename(columns=DESA)
    g["kabupaten"] = g["kabupaten"].str.replace("KABUPATEN ", "", regex=False).str.title()
    g = g.sort_values(["kab_bps", "kec_bps", "desa_bps"]).reset_index(drop=True)
    assert shapely.coverage_is_valid(g.geometry.values), "the source desa are not a clean coverage"
    before, n = km2(g), shapely.get_num_coordinates(g.geometry.values).sum()
    g["geometry"] = shapely.coverage_simplify(g.geometry.values, TOLERANCE, simplify_boundary=True)
    assert shapely.coverage_is_valid(g.geometry.values) and g.is_valid.all()
    after, m = km2(g), shapely.get_num_coordinates(g.geometry.values).sum()
    print(f"desa: {len(g)} rows; vertices {n:,} -> {m:,}; area {before.sum():,.2f} -> {after.sum():,.2f} km2, "
          f"largest change in one desa {(after - before).abs().max():.4f} km2")

    split = g.groupby("kec_kemendagri")["kec_bps"].nunique()
    for kec in split[split > 1].index:
        rows = g[g["kec_kemendagri"] == kec]
        for code, part in rows.groupby("kec_bps"):
            print(f"  {kec} {rows['kecamatan'].iloc[0]}: BPS kecamatan {code} for {len(part)} desa: {', '.join(part['desa'])}")
    OUT.unlink(missing_ok=True)
    g.to_file(OUT, layer="desa", driver="GPKG")
    for name, cols in (("kecamatan", KEC), ("kabupaten", KAB)):
        d = g.dissolve(by=cols, method="coverage", as_index=False)[cols + ["geometry"]]
        d.to_file(OUT, layer=name, driver="GPKG")
        print(f"{name}: {len(d)} rows; " + ", ".join(f"{r.kabupaten} {a:,.1f}" for r, a in zip(d.itertuples(), km2(d)))
              if name == "kabupaten" else f"{name}: {len(d)} rows")
    print(f"{OUT.name}: {OUT.stat().st_size / 1e6:.2f} MB, SHA-1 {hashlib.sha1(OUT.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()

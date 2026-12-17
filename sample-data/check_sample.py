"""Measure the files of sample-data/ for the ledger: counts, sizes, SHA-1, and checks against BPS.

  python sample-data/check_sample.py

Areas and lengths are geodesic, on the WGS 84 ellipsoid (pyproj.Geod), so they do not depend on a projection.
Needs Python with geopandas and rasterio.
"""
import csv
import hashlib
from collections import Counter
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio import features
from pyproj import Geod

HERE = Path(__file__).resolve().parent
GEOD = Geod(ellps="WGS84")


def sha1(p: Path) -> str:
    return f"{p.stat().st_size:,} bytes, SHA-1 {hashlib.sha1(p.read_bytes()).hexdigest()}"


def main() -> None:
    b = HERE / "sumba_boundaries.gpkg"
    print(f"== {b.name}: {sha1(b)}")
    for layer in ("kabupaten", "kecamatan", "desa"):
        g = gpd.read_file(b, layer=layer)
        print(f"{layer}: {len(g)} features, CRS {g.crs.to_string()}")
    kab = gpd.read_file(b, layer="kabupaten")
    desa = gpd.read_file(b, layer="desa")
    for r in kab.itertuples():
        area = abs(GEOD.geometry_area_perimeter(r.geometry)[0]) / 1e6
        n_kec = desa[desa.kab_bps == r.kab_bps].kec_kemendagri.nunique()
        n_desa = (desa.kab_bps == r.kab_bps).sum()
        print(f"  {r.kabupaten:17s} BPS {r.kab_bps} Kemendagri {r.kab_kemendagri}: {area:,.2f} km2, {n_kec} kecamatan, {n_desa} desa")
    print("  desa by tipe:", dict(Counter(desa.tipe)), "| by status_batas:", dict(Counter(desa.status_batas)))
    east = kab.clip((120.0, -11.0, 121.0, -9.0)).geometry.apply(lambda x: abs(GEOD.geometry_area_perimeter(x)[0])).sum()
    total = kab.geometry.apply(lambda x: abs(GEOD.geometry_area_perimeter(x)[0])).sum()
    print(f"  extent {[round(v, 4) for v in kab.total_bounds]}; east of 120 E: {100 * east / total:.1f}% of the area")

    o = HERE / "sumba_osm.gpkg"
    print(f"== {o.name}: {sha1(o)}")
    roads = gpd.read_file(o, layer="roads")
    km = roads.geometry.apply(lambda x: GEOD.geometry_length(x) / 1000)
    print(f"roads: {len(roads)} ways, {km.sum():,.1f} km")
    for h, v in km.groupby(roads.highway).sum().sort_values(ascending=False).items():
        tagged = km[(roads.highway == h) & roads.surface.notna()].sum()
        print(f"  {h:16s} {v:8.1f} km, surface tagged on {100 * tagged / v:5.1f}%")
    print(f"  ways tagged bridge (not 'no'): {(roads.bridge.notna() & (roads.bridge != 'no')).sum()}")
    water = gpd.read_file(o, layer="waterways")
    print("waterways:", dict(Counter(water.waterway)))
    health = gpd.read_file(o, layer="health")
    print(f"health: {len(health)} features;", dict(Counter(zip(health.amenity.fillna("-"), health.healthcare.fillna("-")))))
    print("places:", dict(Counter(gpd.read_file(o, layer="places").place)))

    p = HERE / "puskesmas_kmk_2024.csv"
    rows = list(csv.DictReader(p.open(encoding="utf-8")))
    print(f"== {p.name}: {sha1(p)}; {len(rows)} rows")
    print("  per kabupaten:", dict(Counter(r["kabupaten"] for r in rows)))
    print("  karakteristik wilayah:", dict(Counter(r["karakteristik_wilayah"] for r in rows)))
    print("  kemampuan pelayanan:", dict(Counter(r["kemampuan_pelayanan"] for r in rows)))
    kec = {r["kabupaten"]: set() for r in rows}
    for r in rows:
        kec[r["kabupaten"]].add(r["kecamatan"])
    print("  kecamatan named in the list:", {k: len(v) for k, v in kec.items()})

    h = HERE / "hospitals_sirs.csv"
    hos = gpd.read_file(h); hos = gpd.GeoDataFrame(hos, geometry=gpd.points_from_xy(hos.lon.astype(float), hos.lat.astype(float)), crs=4326)
    print(f"== {h.name}: {sha1(h)}; {len(hos)} rows")
    j = gpd.sjoin(hos, kab[["kabupaten", "geometry"]].rename(columns={"kabupaten": "kab_map"}), how="left", predicate="within")
    for r in j.itertuples():
        flag = "" if r.kab_map == r.kabupaten else f"  <- point lies in {r.kab_map if isinstance(r.kab_map, str) else 'no Sumba kabupaten'}"
        print(f"  {r.kode} {r.nama:38s} code says {r.kabupaten}{flag}")

    t = HERE / "bps_sumba.csv"
    bps = list(csv.DictReader(t.open(encoding="utf-8")))
    print(f"== {t.name}: {sha1(t)}; {len(bps)} rows from {len({r['url'] for r in bps})} tables")
    pend = {r["kab_bps"]: float(r["nilai"].replace(",", ".")) * 1000 for r in bps
            if r["variabel"] == "Jumlah Penduduk" and r["tahun"] == "2025"}

    # rasters: the population inside each kabupaten (cells whose centre lies inside), against BPS 2025
    with rasterio.open(HERE / "sumba_population_2025.tif") as src:
        pop = src.read(1); nodata = src.nodata
        zones = features.rasterize(((g, i + 1) for i, g in enumerate(kab.geometry)), out_shape=pop.shape,
                                   transform=src.transform, fill=0, dtype="uint8")
    print(f"== sumba_population_2025.tif: people per kabupaten (cell centres inside), against BPS 2025 (bps_sumba.csv)")
    total = 0.0
    for i, r in enumerate(kab.itertuples()):
        cells = (zones == i + 1) & (pop != nodata)
        s = float(pop[cells].sum()); total += s
        print(f"  {r.kabupaten:17s} {s:10,.0f}  BPS {pend[r.kab_bps]:9,.0f}  ratio {s / pend[r.kab_bps]:.3f}")
    print(f"  {'Sumba':17s} {total:10,.0f}  BPS {sum(pend.values()):9,.0f}  ratio {total / sum(pend.values()):.3f}")
    with rasterio.open(HERE / "sumba_ghsl_2025.tif") as src:
        gh = src.read(1); ghnd = src.nodata
        gzones = features.rasterize(((g, i + 1) for i, g in enumerate(kab.to_crs(src.crs).geometry)), out_shape=gh.shape,
                                    transform=src.transform, fill=0, dtype="uint8")
        print(f"== sumba_ghsl_2025.tif ({src.crs.to_string()}, {src.width} x {src.height}, cell {src.res[0]:g} m): "
              f"people per kabupaten (cell centres inside), against BPS 2025")
    total = 0.0
    for i, r in enumerate(kab.itertuples()):
        s = float(gh[(gzones == i + 1) & (gh != ghnd)].sum()); total += s
        print(f"  {r.kabupaten:17s} {s:10,.0f}  BPS {pend[r.kab_bps]:9,.0f}  ratio {s / pend[r.kab_bps]:.3f}")
    print(f"  {'Sumba':17s} {total:10,.0f}  BPS {sum(pend.values()):9,.0f}  ratio {total / sum(pend.values()):.3f}")
    land = zones > 0
    for name in ("sumba_dem.tif", "sumba_landcover.tif"):
        with rasterio.open(HERE / name) as src:
            a = src.read(1)
        u, c = np.unique(a[land], return_counts=True)
        print(f"  {name} inside Sumba: min {a[land].min():g}, max {a[land].max():g}"
              + ("; classes " + ", ".join(f"{int(k)}: {100 * n / land.sum():.1f}%" for k, n in zip(u, c)) if "land" in name else ""))


if __name__ == "__main__":
    main()

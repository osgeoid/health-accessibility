"""Measure what Chapter 4 says: run its steps with the same Processing tools, and count.

  python-qgis.bat qgis/check_ch04.py

Starts where Chapter 3 ends (qgis/check_ch03.py, which runs check_ch02.py first, in the same temporary GeoPackage),
then: the two population grids against BPS by kabupaten and against each other by desa, saved as
`desa_population`; the DEM and the land cover on one 100 m grid in EPSG:9490; land cover per kabupaten;
the places where roads cross rivers; and the check: the totals against BPS, the desa against the kabupaten, and the
two terrain rasters against each other.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch03 as c3  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
c2 = c3.c2
from qgis.core import QgsExpression, QgsFeatureRequest, QgsRasterLayer, QgsVectorLayer  # noqa: E402
import processing  # noqa: E402

DATA, P, WORK = c2.DATA, c2.P, c2.WORK
BPS_TOTAL = "to_real(replace(\"nilai\", ',', '.')) * 1000"
RIVER = "\"waterway\" = 'river'"
CLASSES = {10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland", 50: "Built-up",
           60: "Bare/sparse vegetation", 80: "Permanent water bodies", 90: "Herbaceous wetland", 95: "Mangroves"}


def raster_info(layer):
    p = layer.dataProvider()
    s = p.bandStatistics(1)
    return (f"{layer.width()} x {layer.height()}, cell {layer.rasterUnitsPerPixelX():.6g} x {layer.rasterUnitsPerPixelY():.6g}, "
            f"CRS {layer.crs().authid() or layer.crs().description()}, nodata {p.sourceNoDataValue(1)}, "
            f"min {s.minimumValue:g}, max {s.maximumValue:g}, sum {s.sum:,.1f}")


def main():
    c3.main()
    print("\n===== Chapter 4 =====")
    kab, desa = c2.load("kabupaten"), c2.load("desa")
    wp = QgsRasterLayer(str(DATA / "sumba_population_2025.tif"), "sumba_population_2025")
    gh = QgsRasterLayer(str(DATA / "sumba_ghsl_2025.tif"), "sumba_ghsl_2025")
    for r in (wp, gh):
        print(f"{r.name()}: {raster_info(r)}")
    for r, name in ((wp, "WorldPop"), (gh, "GHSL")):
        a = r.dataProvider().block(1, r.extent(), r.width(), r.height())
        nd = r.dataProvider().sourceNoDataValue(1)
        vals = [a.value(i, j) for i in range(r.height()) for j in range(r.width())]
        print(f"  {name}: cells with data {sum(v != nd for v in vals):,}, with people (> 0) {sum(v > 0 and v != nd for v in vals):,}")

    # 1. by kabupaten, against BPS
    z = c2.run("native:zonalstatisticsfb", INPUT=kab, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    z = c2.run("native:zonalstatisticsfb", INPUT=z, INPUT_RASTER=gh, RASTER_BAND=1, COLUMN_PREFIX="ghsl_", STATISTICS=[1])
    bps = QgsVectorLayer((DATA / "bps_sumba.csv").as_uri() + "?type=csv&detectTypes=no&geomType=none", "bps_sumba",
                         "delimitedtext")
    print(f"bps_sumba: {bps.featureCount()} rows, fields {bps.fields().names()}, types "
          f"{[f.typeName() for f in bps.fields()]}")
    pop = c2.run("native:extractbyexpression", INPUT=bps, EXPRESSION="\"variabel\" = 'Jumlah Penduduk' AND \"tahun\" = '2025'")
    print(f"  Jumlah Penduduk 2025: {pop.featureCount()} rows: {[(f['kabupaten'], f['nilai']) for f in pop.getFeatures()]}")
    # with the types detected, kab_bps of the CSV is an integer and the gpkg's is text: the join matches nothing
    bps_typed = QgsVectorLayer((DATA / "bps_sumba.csv").as_uri() + "?type=csv&detectTypes=yes&geomType=none", "t", "delimitedtext")
    print(f"  types detected: kab_bps {bps_typed.fields().field('kab_bps').typeName()}, tahun "
          f"{bps_typed.fields().field('tahun').typeName()}; kabupaten.kab_bps {kab.fields().field('kab_bps').typeName()}")
    pop_t = c2.run("native:extractbyexpression", INPUT=bps_typed, EXPRESSION="\"variabel\" = 'Jumlah Penduduk' AND \"tahun\" = 2025")
    jt = c2.run("native:joinattributestable", INPUT=z, FIELD="kab_bps", INPUT_2=pop_t, FIELD_2="kab_bps", FIELDS_TO_COPY=["nilai"],
                METHOD=1, DISCARD_NONMATCHING=False, PREFIX="bps_")
    print(f"  join with the types detected: bps_nilai {[f['bps_nilai'] for f in jt.getFeatures()]}")
    j = c2.run("native:joinattributestable", INPUT=z, FIELD="kab_bps", INPUT_2=pop, FIELD_2="kab_bps", FIELDS_TO_COPY=["nilai"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="bps_")
    rows, tw, tg, tb = [], 0, 0, 0
    for f in j.getFeatures():
        b = float(str(f["bps_nilai"]).replace(",", ".")) * 1000
        rows.append((f["kabupaten"], round(f["wp_sum"]), round(f["ghsl_sum"]), round(b), f["wp_sum"] / b, f["ghsl_sum"] / b))
        tw += f["wp_sum"]; tg += f["ghsl_sum"]; tb += b
    for r in rows:
        print(f"  {r[0]:18s} WorldPop {r[1]:8,d}  GHSL {r[2]:8,d}  BPS {r[3]:8,d}  WP/BPS {r[4]:.3f}  GHSL/BPS {r[5]:.3f}")
    print(f"  Sumba              WorldPop {tw:8,.0f}  GHSL {tg:8,.0f}  BPS {tb:8,.0f}  WP/BPS {tw / tb:.3f}  GHSL/BPS {tg / tb:.3f}")
    print(f"  largest gap from BPS: WorldPop {max(abs(r[4] - 1) for r in rows):.3f}, GHSL {max(abs(r[5] - 1) for r in rows):.3f}")
    e = QgsExpression(BPS_TOTAL)
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(pop))
    ctx.setFeature(next(pop.getFeatures()))
    print(f"  expression {BPS_TOTAL} on the first row: {e.evaluate(ctx)}")

    # 2. by desa, the two grids against each other
    zd = c2.run("native:zonalstatisticsfb", INPUT=desa, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    zd = c2.run("native:zonalstatisticsfb", INPUT=zd, INPUT_RASTER=gh, RASTER_BAND=1, COLUMN_PREFIX="ghsl_", STATISTICS=[1])
    ratio = sorted((f["ghsl_sum"] / f["wp_sum"], f["desa"], f["kecamatan"], round(f["wp_sum"]), round(f["ghsl_sum"]))
                   for f in zd.getFeatures() if f["wp_sum"])
    rs = [r[0] for r in ratio]
    print(f"desa: {zd.featureCount()}; GHSL / WorldPop median {rs[len(rs) // 2]:.3f}; below 0.5: {sum(r < 0.5 for r in rs)}, "
          f"0.5 to 0.8: {sum(0.5 <= r < 0.8 for r in rs)}, 0.8 to 1.25: {sum(0.8 <= r <= 1.25 for r in rs)}, "
          f"1.25 to 2: {sum(1.25 < r <= 2 for r in rs)}, above 2: {sum(r > 2 for r in rs)}; WorldPop 0 in "
          f"{sum(1 for f in zd.getFeatures() if not f['wp_sum'])}")
    print(f"  lowest {ratio[:3]}; highest {ratio[-3:]}")
    by_kab = defaultdict(list)
    for f in zd.getFeatures():
        by_kab[f["kabupaten"]].append(f["ghsl_sum"] / f["wp_sum"] if f["wp_sum"] else None)
    print("  median ratio by kabupaten:", {k: round(sorted(v)[len(v) // 2], 3) for k, v in by_kab.items()})
    wps = sorted(f["wp_sum"] for f in zd.getFeatures())
    print(f"  WorldPop per desa: median {wps[len(wps) // 2]:,.0f}, min {wps[0]:,.0f}, max {wps[-1]:,.0f}")

    # 3. save the desa with their population; the desa add up to the kabupaten
    dp = c2.save(zd, "desa_population")
    dw = sum(f["wp_sum"] for f in dp.getFeatures()); dg = sum(f["ghsl_sum"] for f in dp.getFeatures())
    print(f"desa_population: {dp.featureCount()} desa, fields {dp.fields().names()}; sum WorldPop {dw:,.1f} (kabupaten {tw:,.1f}), "
          f"GHSL {dg:,.1f} (kabupaten {tg:,.1f})")
    st = c2.run("qgis:statisticsbycategories", INPUT=dp, VALUES_FIELD_NAME="wp_sum", CATEGORIES_FIELD_NAME=["kabupaten"])
    kz = {f["kabupaten"]: f["wp_sum"] for f in j.getFeatures()}
    sk = {f["kabupaten"]: f["sum"] for f in st.getFeatures()}
    print(f"  Statistics by categories, wp_sum by kabupaten: fields {st.fields().names()}; "
          + "; ".join(f"{k} {v:,.1f} (kabupaten {kz[k]:,.1f}, diff {v - kz[k]:+.1f})" for k, v in sk.items()))
    print(f"  gpkg size: {c2.GPKG.stat().st_size / 1e6:.1f} MB")

    # 4. terrain and land cover on one grid
    e9 = kab.extent()
    ext = f"{e9.xMinimum()},{e9.xMaximum()},{e9.yMinimum()},{e9.yMaximum()} [EPSG:9490]"
    out = {}
    for name, src, res in (("dem_9490", "sumba_dem.tif", 1), ("landcover_9490", "sumba_landcover.tif", 0)):
        path = str(WORK / f"{name}.tif")
        processing.run("gdal:warpreproject", {"INPUT": str(DATA / src), "TARGET_CRS": "EPSG:9490", "RESAMPLING": res,
                                              "TARGET_RESOLUTION": 100, "TARGET_EXTENT": ext, "OUTPUT": path})
        out[name] = QgsRasterLayer(path, name)
        print(f"{name}: {raster_info(out[name])}; extent {out[name].extent().toString(2)}")
    d, l = out["dem_9490"], out["landcover_9490"]
    print(f"  same grid: extent {d.extent() == l.extent()}, size {(d.width(), d.height()) == (l.width(), l.height())}")
    zt = c2.run("native:zonalstatisticsfb", INPUT=kab, INPUT_RASTER=d, RASTER_BAND=1, COLUMN_PREFIX="dem_",
                STATISTICS=[0, 2, 5, 6])
    print("  DEM by kabupaten (count, mean, min, max):",
          {f["kabupaten"]: (int(f["dem_count"]), round(f["dem_mean"]), round(f["dem_min"], 1), round(f["dem_max"], 1)) for f in zt.getFeatures()})
    h = c2.run("native:zonalhistogram", INPUT_RASTER=l, RASTER_BAND=1, INPUT_VECTOR=kab, COLUMN_PREFIX="lc_")
    names = [n for n in h.fields().names() if n.startswith("lc_")]
    print(f"  Zonal histogram fields {names}")
    tot = Counter()
    for f in h.getFeatures():
        row = {n: int(f[n]) for n in names}
        tot.update(row)
        print(f"   {f['kabupaten']:18s} {row}")
    n = sum(v for k, v in tot.items() if k != "lc_NODATA")
    print("  island:", {CLASSES.get(int(k[3:]), k) if k[3:].isdigit() else k: f"{v:,} cells, {v / 100:,.0f} km2, {100 * v / n:.1f}%"
                        for k, v in tot.most_common()})
    rep = processing.run("native:rasterlayeruniquevaluesreport", {"INPUT": l, "BAND": 1, "OUTPUT_TABLE": "TEMPORARY_OUTPUT"})
    print(f"  Raster layer unique values report: {rep['OUTPUT_TABLE'].fields().names()}; "
          f"{[(f['value'], f['count'], round(f['m2'] / 1e6, 1)) for f in rep['OUTPUT_TABLE'].getFeatures()]}")

    # 5. roads across rivers
    ww = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    print(f"waterways: {ww.featureCount()}, by waterway {dict(Counter(f['waterway'] for f in ww.getFeatures()))}; "
          f"intermittent yes {c2.count(ww, '\"intermittent\" = ' + chr(39) + 'yes' + chr(39))}")
    rivers = c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION=RIVER)
    print(f"  rivers: {rivers.featureCount()} ways, {c3.km(rivers):.1f} km")
    roads = c2.load("roads")
    x = c2.run("native:lineintersections", INPUT=roads, INTERSECT=rivers,
               INPUT_FIELDS=["osm_id", "highway", "name", "bridge", "ford", "tunnel", "comp"],
               INTERSECT_FIELDS=["osm_id", "name", "intermittent"], INTERSECT_FIELDS_PREFIX="river_")
    print(f"Line intersections: {x.featureCount()} points, CRS {x.crs().authid()}, fields {x.fields().names()}")
    where = Counter((round(f.geometry().asPoint().x(), 3), round(f.geometry().asPoint().y(), 3)) for f in x.getFeatures())
    print(f"  distinct places {len(where)}; places with two or more points {sum(1 for v in where.values() if v > 1)}")
    crossing = ("CASE WHEN \"bridge\" IS NOT NULL THEN 'bridge' WHEN \"ford\" IS NOT NULL THEN 'ford' "
                "ELSE 'no tag' END")
    c2.add_field(x := c2.save(x, "river_crossings"), "crossing", crossing, "text")
    kinds = Counter(f["crossing"] for f in x.getFeatures())
    print(f"  river_crossings by crossing: {dict(kinds)}; bridge values {dict(Counter(f['bridge'] for f in x.getFeatures()))}; "
          f"ford values {dict(Counter(f['ford'] for f in x.getFeatures()))}; tunnel {dict(Counter(f['tunnel'] for f in x.getFeatures()))}")
    nt = [f for f in x.getFeatures() if f["crossing"] == "no tag"]
    print(f"  no tag by highway {Counter(f['highway'] for f in nt).most_common()}; on the largest piece "
          f"{sum(1 for f in x.getFeatures() if f['comp'] == 1)} of {x.featureCount()}; no tag on intermittent rivers "
          f"{sum(1 for f in nt if f['river_intermittent'] == 'yes')}")
    allk = Counter(f["highway"] for f in x.getFeatures())
    print(f"  all crossings by highway {allk.most_common()}")
    byclass = defaultdict(Counter)
    for f in x.getFeatures():
        byclass[f["highway"]][f["crossing"]] += 1
    print("  by class and crossing:", {k: dict(v) for k, v in byclass.items()})
    named = Counter(f["river_name"] for f in nt if f["river_name"])
    print(f"  no-tag crossings on named rivers {sum(named.values())}; most {named.most_common(3)}")

    # 6. the check
    print(f"CHECK WorldPop / BPS: Sumba {tw / tb:.3f}; by kabupaten {[round(r[4], 3) for r in rows]}")
    print(f"CHECK desa add up to the kabupaten: {max(abs(sk[k] - kz[k]) for k in kz):.2f} people at most")
    print(f"CHECK DEM and land cover on one grid: {d.extent() == l.extent() and d.width() == l.width() and d.height() == l.height()}")
    print("work folder:", WORK)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

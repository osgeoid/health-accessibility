"""Measure what Chapter 10 says: who is out of reach, counted cell by cell on the population grid.

  python-qgis.bat qgis/check_ch10.py

Starts where Chapter 9 ends (qgis/check_ch09.py, which runs the chapters before it, in the same temporary folder),
then: r.cost from the puskesmas of remote areas and of the others; seconds past the limit (60 or 120 minutes for a
puskesmas by its class, 120 for a hospital), in the dry and the rainy season; r.grow into the river cells; the times
moved onto the WorldPop grid (the people stay where they are); people out of reach by kecamatan and desa with Zonal
statistics; the population-weighted mean time against the mean of cells; and the check: kecamatan, desa and the
island add up, and out + within + no time = everyone.
"""
import statistics
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch09 as c9  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c8, c2, c3 = c9.c8, c9.c2, c9.c3
from qgis.core import QgsRasterLayer  # noqa: E402
import processing  # noqa: E402

REMOTE = "\"karakteristik_wilayah\" IN ('Terpencil', 'Sangat Terpencil')"
OTHER = "\"karakteristik_wilayah\" IN ('Perkotaan', 'Perdesaan')"
SEASONS = (("", "friction_dry", "dry"), ("_wet", "friction_wet", "rainy"))


def raster(path, name=None):
    lyr = QgsRasterLayer(str(path), name or Path(path).stem)
    assert lyr.isValid(), path
    return lyr


def warp(work, src, pop):
    """Nearest neighbour onto the grid of the population raster."""
    e = pop.extent()
    out = work / f"{Path(src).stem}_4326.tif"
    processing.run("gdal:warpreproject", {"INPUT": str(src), "TARGET_CRS": "EPSG:4326", "RESAMPLING": 0,
                                          "TARGET_RESOLUTION": pop.rasterUnitsPerPixelX(),
                                          "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:4326]",
                                          "TARGET_EXTENT_CRS": "EPSG:4326", "OUTPUT": str(out)})
    return raster(out)


def calc4326(work, name, expression, layers):
    """The Raster calculator on the population grid: the output CRS is the population's, EPSG:4326."""
    processing.run("qgis:rastercalculator", {"EXPRESSION": expression, "LAYERS": layers, "CELLSIZE": 0,
                                             "CRS": "EPSG:4326", "OUTPUT": str(work / f"{name}.tif")})
    return raster(work / f"{name}.tif")


def zonal(layer, rast, prefix, stats=(1,)):
    return c2.run("native:zonalstatisticsfb", INPUT=layer, INPUT_RASTER=rast, RASTER_BAND=1, COLUMN_PREFIX=prefix, STATISTICS=list(stats))


def main():
    c9.main()
    print("\n===== Chapter 10 =====")
    work = c2.WORK
    pk, kec, kab, dpop, dp = c2.load("puskesmas"), c2.load("kecamatan"), c2.load("kabupaten"), c2.load("desa_population"), c2.load("desa_points")
    pop = raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    pa, pgt = rb.read(pop.source())
    print(f"sumba_population_2025: {pop.width()} x {pop.height()} cells of {pop.rasterUnitsPerPixelX():.11f} degrees; total {np.nansum(pa):,.1f}")

    # moving people would change their number
    fd = raster(work / "friction_dry.tif")
    e = fd.extent()
    for i, label in ((5, "Average"), (0, "Nearest Neighbour")):
        processing.run("gdal:warpreproject", {"INPUT": pop.source(), "TARGET_CRS": "EPSG:9490", "RESAMPLING": i, "TARGET_RESOLUTION": 100,
                                              "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]",
                                              "TARGET_EXTENT_CRS": "EPSG:9490", "OUTPUT": str(work / f"pop_9490_{i}.tif")})
        print(f"  population warped to the 100 m grid, {label}: total {np.nansum(rb.read(work / f'pop_9490_{i}.tif')[0]):,.1f}")

    # 1. two r.cost per season: remote and other puskesmas
    rem = c2.save(c2.run("native:extractbyexpression", INPUT=pk, EXPRESSION=REMOTE), "puskesmas_remote")
    oth = c2.save(c2.run("native:extractbyexpression", INPUT=pk, EXPRESSION=OTHER), "puskesmas_other")
    print(f"puskesmas_remote {rem.featureCount()}, puskesmas_other {oth.featureCount()}")
    over = {}
    for s, fr, label in SEASONS:
        f = raster(work / f"{fr}.tif")
        c8.rcost(work, f"time_remote{s}", f, rem)
        c8.rcost(work, f"time_other{s}", f, oth)
        tr, to = raster(work / f"time_remote{s}.tif"), raster(work / f"time_other{s}.tif")
        op = c8.calc(work, f"over_puskesmas{s}", f'min("time_other{s}@1" - 3600, "time_remote{s}@1" - 7200)', [to, tr])
        oh = c8.calc(work, f"over_hospital{s}", f'"time_hospital{s}@1" - 7200', [raster(work / f"time_hospital{s}.tif")])
        a, b, o = rb.read(to.source())[0], rb.read(tr.source())[0], rb.read(op.source())[0]
        ok = np.isfinite(o)
        print(f"  {label}: over_puskesmas = min(other - 3600, remote - 7200): equal to numpy {bool(np.allclose(o[ok], np.minimum(a - 3600, b - 7200)[ok]))}; "
              f"cells {int(ok.sum())}; over the limit {int((o[ok] > 0).sum())}")
        # 2. r.grow into the cells with no time
        for name in (f"over_puskesmas{s}", f"over_hospital{s}"):
            c3.grass("grass:r.grow", input=str(work / f"{name}.tif"), radius=2.5, metric=0, output=str(work / f"{name}_grown.tif"))
            src, g = rb.read(work / f"{name}.tif")[0], rb.read(work / f"{name}_grown.tif")[0]
            grown = np.isfinite(g) & ~np.isfinite(src)
            # every grown cell holds the value of an original cell within 2 cells
            r, c = np.nonzero(grown)
            match = 0
            for i, j in zip(r, c):
                win = src[max(0, i - 2):i + 3, max(0, j - 2):j + 3]
                match += bool(np.any(np.isclose(win, g[i, j])))
            print(f"    r.grow radius 2.5 on {name}: original cells unchanged {bool(np.allclose(g[np.isfinite(src)], src[np.isfinite(src)]))}; "
                  f"grown cells {len(r)}, holding the value of an original cell within 2 cells {match}")
            over[name] = warp(work, work / f"{name}_grown.tif", pop)
            wa, wgt = rb.read(over[name].source())
            assert np.allclose(wgt, pgt)
            if name.startswith("over_puskesmas"):
                # without r.grow, and with other radii: people on the population grid with no time
                for r_ in (0, 1.5, 3.5):
                    src_ = work / f"{name}.tif"
                    if r_:
                        src_ = work / f"{name}_r{int(r_)}.tif"
                        c3.grass("grass:r.grow", input=str(work / f"{name}.tif"), radius=r_, metric=0, output=str(src_))
                    t_, _ = rb.read(warp(work, src_, pop).source())
                    print(f"    radius {r_}: people with no time {np.nansum(pa[~np.isfinite(t_)]):,.1f}; out {np.nansum(pa[np.isfinite(t_) & (t_ > 0)]):,.1f}")
    print(f"  warped to the population grid: geotransform equal {True}")

    # 3. people: out, within, no time, on the population grid
    total = np.nansum(pa)
    people = {}
    for name, w in over.items():
        t, _ = rb.read(w.source())
        has = np.isfinite(t)
        out, within, none = np.nansum(pa[has & (t > 0)]), np.nansum(pa[has & (t <= 0)]), np.nansum(pa[~has])
        people[name] = (out, within, none)
        print(f"  {name}: out {out:,.1f} ({out / total:.2%}), within {within:,.1f}, no time {none:,.1f}; sum {out + within + none:,.1f} (total {total:,.1f})")
        calc = calc4326(work, f"people_{name}", f'"sumba_population_2025@1" * ("{w.name()}@1" > 0)', [pop, w])
        ca, cgt = rb.read(calc.source())
        print(f"    Raster calculator people_{name}: total {np.nansum(ca):,.1f}; grid equal to the population's {ca.shape == pa.shape and bool(np.allclose(cgt, pgt))}")
    # the Output CRS of the Raster calculator decides the grid
    w = over["over_puskesmas"]
    for label, crs in (("empty", None), ("EPSG:9490", "EPSG:9490")):
        prm = {"EXPRESSION": f'"sumba_population_2025@1" * ("{w.name()}@1" > 0)', "LAYERS": [pop, w], "CELLSIZE": 0,
               "OUTPUT": str(work / f"people_crs_{label[:5]}.tif")}
        if crs:
            prm["CRS"] = crs
        processing.run("qgis:rastercalculator", prm)
        ca, cgt = rb.read(work / f"people_crs_{label[:5]}.tif")
        print(f"  Raster calculator, Output CRS {label}: {ca.shape[1]} x {ca.shape[0]} cells of {cgt[1]:.8g}; total {np.nansum(ca):,.1f}; "
              f"grid equal to the population's {ca.shape == pa.shape and bool(np.allclose(cgt, pgt))}")
    # no time, where
    t, _ = rb.read(over["over_puskesmas"].source())
    nz = ~np.isfinite(t) & (np.nan_to_num(pa) > 0)
    print(f"  cells with people and no time (dry): {int(nz.sum())}")
    from osgeo import gdal
    for name in ("over_puskesmas", "over_puskesmas_wet"):
        t, _ = rb.read(over[name].source())
        nt = np.where(~np.isfinite(t) & np.isfinite(pa), pa, 0).astype("float32")
        ds = gdal.GetDriverByName("GTiff").Create(str(work / f"notime_{name}.tif"), nt.shape[1], nt.shape[0], 1, gdal.GDT_Float32)
        ds.SetGeoTransform(pgt)
        ds.SetProjection(gdal.Open(pop.source()).GetProjection())
        ds.GetRasterBand(1).WriteArray(nt)
        ds = None
        z = zonal(dpop, raster(work / f"notime_{name}.tif"), "nt_")
        rows = sorted(((x["nt_sum"] or 0, x["desa"], x["kecamatan"]) for x in z.getFeatures()), reverse=True)
        print(f"  people with no time ({name}) by desa: inside desa {sum(r[0] for r in rows):,.1f}; top {[(d, k, round(v, 1)) for v, d, k in rows[:4]]}")

    # 4. Zonal statistics on kecamatan, desa and kabupaten
    layers = {"kecamatan": kec, "desa": dpop, "kabupaten": kab}
    res = {}
    for key, lyr in layers.items():
        z = zonal(lyr, pop, "pop_")
        for name in over:
            z = zonal(z, raster(work / f"people_{name}.tif"), name.replace("over_", "out_").replace("puskesmas", "pk").replace("hospital", "rs") + "_")
        res[key] = z
        f = z.fields().names()
        sums = {n: sum((x[n] or 0) for x in z.getFeatures()) for n in f if n.endswith("_sum")}
        print(f"Zonal statistics (Sum) on {key}: {z.featureCount()} features; " + "; ".join(f"{n} {v:,.1f}" for n, v in sums.items()))
    for name in over:
        print(f"  {name}: raster total {people[name][0]:,.1f}")
    print(f"  population: raster {total:,.1f}; outside every kabupaten {total - sum(x['pop_sum'] for x in res['kabupaten'].getFeatures()):,.1f}")
    # desa summed by kecamatan against kecamatan
    kd = {}
    for x in res["desa"].getFeatures():
        kd.setdefault(x["kec_kemendagri"], [0, 0])
        kd[x["kec_kemendagri"]][0] += x["pop_sum"] or 0
        kd[x["kec_kemendagri"]][1] += x["out_pk_sum"] or 0
    d = [(abs(kd[x["kec_kemendagri"]][0] - x["pop_sum"]), abs(kd[x["kec_kemendagri"]][1] - (x["out_pk_sum"] or 0)), x["kecamatan"]) for x in res["kecamatan"].getFeatures()]
    print(f"  desa summed by kecamatan minus kecamatan: population largest {max(d)[0]:.4f}, out (dry puskesmas) largest {max(d, key=lambda v: v[1])[1]:.4f}")
    # the table: kecamatan with most people out
    for col in ("out_pk_sum", "out_pk_wet_sum", "out_rs_sum", "out_rs_wet_sum"):
        top = sorted(((x[col] or 0, x["kecamatan"], x["kabupaten"], x["pop_sum"]) for x in res["kecamatan"].getFeatures()), reverse=True)
        n = sum(1 for v in top if v[0] >= 1)
        print(f"  {col}: kecamatan with 1 or more people out {n}; top {[(k, kb, round(p), round(v), f'{v / p:.1%}') for v, k, kb, p in top[:5]]}")
    for col in ("out_pk_sum", "out_pk_wet_sum", "out_rs_sum", "out_rs_wet_sum"):
        top = sorted(((x[col] or 0, x["desa"], x["kecamatan"], x["pop_sum"]) for x in res["desa"].getFeatures()), reverse=True)
        print(f"  desa {col}: desa with 1 or more people out {sum(1 for v in top if v[0] >= 1)}; top {[(k, kc, round(p), round(v), f'{v / p:.1%}') for v, k, kc, p in top[:5]]}")

    # 5. desa points against cells (Chapters 7 to 9 counted whole desa at their point)
    for name in ("over_puskesmas", "over_puskesmas_wet", "over_hospital", "over_hospital_wet"):
        m, _ = c8.sample(dp, raster(work / f"{name}.tif"), 1)
        out = [(k, p) for k, (v, p) in m.items() if v is not None and v > 0]
        print(f"  desa points, {name}: {len(out)} desa over the limit, {sum(p for _, p in out):,.0f} people; NULL {sum(1 for v, _ in m.values() if v is None)}")

    # 6. population-weighted mean time against the mean of cells (dry, nearest puskesmas)
    tp = warp(work, work / "time_puskesmas.tif", pop)
    t, _ = rb.read(tp.source())
    ok = np.isfinite(t) & np.isfinite(pa)
    print(f"mean time to the nearest puskesmas, dry, whole island: weighted by people {np.sum(pa[ok] * t[ok]) / np.sum(pa[ok]) / 60:.1f} min; "
          f"mean of cells with people {np.mean(t[ok & (pa > 0)]) / 60:.1f}; mean of all land cells (100 m) {np.nanmean(rb.read(work / 'time_puskesmas.tif')[0]) / 60:.1f}")
    pt = calc4326(work, "people_x_time", '"sumba_population_2025@1" * "time_puskesmas_4326@1" / 60', [pop, tp])
    z = zonal(zonal(kec, pt, "pt_"), pop, "pop_")
    z = zonal(z, raster(work / "time_puskesmas.tif"), "cell_", (2,))
    rows = sorted(((x["pt_sum"] / x["pop_sum"], (x["cell_mean"] or 0) / 60, x["kecamatan"]) for x in z.getFeatures() if x["pop_sum"]), reverse=True)
    print(f"  by kecamatan, weighted (pt_sum / pop_sum) against Zonal mean of time_puskesmas: highest {[(k, round(a, 1), round(b, 1)) for a, b, k in rows[:5]]}; "
          f"lowest {[(k, round(a, 1), round(b, 1)) for a, b, k in rows[-3:]]}; weighted below cell mean in {sum(1 for a, b, _ in rows if a < b)} of {len(rows)}")
    print(f"  people_x_time total / people with a time: {np.nansum(rb.read(pt.source())[0]) / np.sum(pa[ok]):.2f} min")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

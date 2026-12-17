"""Measure what Chapter 8 says: walking off the road, with the same Processing tools, and count.

  python-qgis.bat qgis/check_ch08.py

Starts where Chapter 7 ends (qgis/check_ch07.py, which runs the chapters before it, in the same temporary folder),
then: slope from dem_9490; Tobler's walking speed off paths, with water as no data; friction in seconds per cell;
r.cost from the puskesmas with and without the knight's move, and with friction in seconds per metre (the mistake);
Tobler on paths against r.walk, from and to the puskesmas; and the checks: r.cost on a flat raster against
distance / speed, r.walk on a test slope against its formula, and qgis/rcost_by_hand.py against r.cost on a clip.
"""
import math
import statistics
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch07 as c7  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c2, c3 = c7.c2, c7.c3
from qgis.core import QgsRasterLayer  # noqa: E402
import processing  # noqa: E402

E, PI = "2.718281828459045", "3.141592653589793"
TOBLER = f'6 * {E} ^ (-3.5 * abs(tan("slope@1" * {PI} / 180) + 0.05))'
SPEED = f'0.6 * {TOBLER} / ("landcover_9490@1" != 80)'
KANANGGAR = (868484.35, 8887750.75)


def calc(work, name, expression, layers):
    processing.run("qgis:rastercalculator", {"EXPRESSION": expression, "LAYERS": layers, "CELLSIZE": 0,
                                             "CRS": "EPSG:9490", "OUTPUT": str(work / f"{name}.tif")})
    lyr = QgsRasterLayer(str(work / f"{name}.tif"), name)
    assert lyr.isValid(), name
    return lyr


def stats(path):
    a, _ = rb.read(path)
    v = a[np.isfinite(a)]
    return v.size, v.min(), float(np.median(v)), v.max()


def rcost(work, name, friction, points, knight=True, **kw):
    c3.grass("grass:r.cost", input=friction, start_points=points, **{"-k": knight, "-n": True},
             output=str(work / f"{name}.tif"), **kw)
    return QgsRasterLayer(str(work / f"{name}.tif"), name)


def rwalk(work, name, elevation, friction, points):
    c3.grass("grass:r.walk.points", elevation=elevation, friction=friction, start_points=points,
             **{"-k": True, "-n": True}, output=str(work / f"{name}.tif"), outdir=str(work / f"{name}_dir.tif"))
    return QgsRasterLayer(str(work / f"{name}.tif"), name)


NAMES = {}  # desa_kemendagri -> desa: 470 desa have 463 names (Praibakul three times), so results are keyed by code


def name(k):
    return NAMES.get(k, k)


def sample(layer, raster, scale=60):
    s = c2.run("native:rastersampling", INPUT=layer, RASTERCOPY=raster, COLUMN_PREFIX="v_")
    f = s.fields().names()[-1]
    NAMES.update({x["desa_kemendagri"]: x["desa"] for x in s.getFeatures()})
    return {x["desa_kemendagri"]: (None if x[f] is None else x[f] / scale, x["wp_sum"]) for x in s.getFeatures()}, f


def report(label, m, total):
    ok = sorted(v for v, _ in m.values() if v is not None)
    print(f"  {label}: {len(m)} desa; NULL {[name(k) for k, (v, _) in m.items() if v is None]}; minutes median {statistics.median(ok):.1f}, "
          f"max {ok[-1]:.1f} ({name(max((v, k) for k, (v, _) in m.items() if v is not None)[1])})")
    for lim in (30, 60, 120, 240):
        n = [(k, p) for k, (v, p) in m.items() if v is not None and v > lim]
        pp = sum(p for _, p in n)
        print(f"    over {lim} min: {len(n)} desa, {pp:,.0f} people ({pp / total:.1%})")


def diff(a, b, label):
    d = sorted((a[k][0] - b[k][0], k) for k in a if a[k][0] is not None and b[k][0] is not None)
    v = [x for x, _ in d]
    print(f"  {label}: min {v[0]:.2f} ({name(d[0][1])}), median {statistics.median(v):.2f}, max {v[-1]:.2f} ({name(d[-1][1])}); "
          f"|d| > 10 min {sum(1 for x in v if abs(x) > 10)}")


def main():
    c7.main()
    print("\n===== Chapter 8 =====")
    work = c2.WORK
    dem = QgsRasterLayer(str(work / "dem_9490.tif"), "dem_9490")
    lc = QgsRasterLayer(str(work / "landcover_9490.tif"), "landcover_9490")
    assert dem.isValid() and lc.isValid()
    pk, rs, dp = c2.load("puskesmas"), c2.load("hospitals"), c2.load("desa_points")
    total = sum(f["wp_sum"] for f in dp.getFeatures())

    # 1. slope and speed
    processing.run("native:slope", {"INPUT": dem, "Z_FACTOR": 1, "OUTPUT": str(work / "slope.tif")})
    slope = QgsRasterLayer(str(work / "slope.tif"), "slope")
    n, lo, med, hi = stats(work / "slope.tif")
    print(f"Slope: {n} cells with a value, {lo:.3f} to {hi:.2f} degrees, median {med:.2f}; size {slope.width()} x {slope.height()}")
    on_land = calc(work, "land", '("landcover_9490@1" != 80) * ("landcover_9490@1" > 0)', [lc])
    la, _ = rb.read(work / "land.tif")
    sa, _ = rb.read(work / "slope.tif")
    print(f"  slope over land cells (not 0, not 80): median {np.nanmedian(sa[la == 1]):.2f}, 90th percentile "
          f"{np.nanpercentile(sa[la == 1], 90):.2f}, max {np.nanmax(sa[la == 1]):.2f}; land cells {(la == 1).sum()}")
    for deg in (0, 2.86, 5, 10, 20, 30):
        s = math.tan(math.radians(deg))
        print(f"  Tobler at {deg} degrees: uphill {6 * math.exp(-3.5 * abs(s + 0.05)):.3f} km/h, downhill "
              f"{6 * math.exp(-3.5 * abs(-s + 0.05)):.3f}; off path x0.6 uphill {0.6 * 6 * math.exp(-3.5 * abs(s + 0.05)):.3f}")
    speed = calc(work, "walk_speed", SPEED, [slope, lc])
    n, lo, med, hi = stats(work / "walk_speed.tif")
    print(f"walk_speed: {n} cells, {lo:.3f} to {hi:.4f} km/h, median {med:.3f}")
    fr = calc(work, "friction_walk", '360 / "walk_speed@1"', [speed])
    n, lo, med, hi = stats(work / "friction_walk.tif")
    print(f"friction_walk (s per 100 m cell): {n} cells, {lo:.2f} to {hi:.1f}, median {med:.1f}")
    for name, layer in (("puskesmas", pk), ("hospitals", rs), ("desa_points", dp)):
        m, _ = sample(layer, fr, 1) if name == "desa_points" else (None, None)
        s = c2.run("native:rastersampling", INPUT=layer, RASTERCOPY=fr, COLUMN_PREFIX="f_")
        f = s.fields().names()[-1]
        print(f"  friction under {name}: NULL at {[x['nama'] if 'nama' in x.fields().names() else x['desa'] for x in s.getFeatures() if x[f] is None]}")

    # 2. r.cost from the puskesmas
    w = rcost(work, "walk_puskesmas", fr, pk, nearest=str(work / "walk_nearest.tif"))
    n, lo, med, hi = stats(work / "walk_puskesmas.tif")
    print(f"r.cost -k, friction_walk, from puskesmas: {n} cells, max {hi / 3600:.2f} h; size {w.width()} x {w.height()}")
    m16, f = sample(dp, w)
    print(f"  Sample raster values: field {f}")
    report("walking to the nearest puskesmas, off paths", m16, total)
    wr = rcost(work, "walk_hospital", fr, rs)
    report("walking to the nearest hospital, off paths", sample(dp, wr)[0], total)
    m8 = sample(dp, rcost(work, "walk_8", fr, pk, knight=False))[0]
    diff(m8, m16, "8 neighbours minus 16, minutes")
    wrong = calc(work, "friction_s_per_m", '3.6 / "walk_speed@1"', [speed])
    mw = sample(dp, rcost(work, "walk_wrong", wrong, pk))[0]
    r = [m16[k][0] / mw[k][0] for k in m16 if m16[k][0] and mw[k][0]]
    report("friction in seconds per metre (the mistake)", mw, total)
    print(f"  right / wrong: {min(r):.6f} to {max(r):.6f}")

    # 3. Tobler on paths against r.walk
    foot = calc(work, "friction_path", f'360 / ({TOBLER}) / ("landcover_9490@1" != 80)', [slope, lc])
    mf = sample(dp, rcost(work, "walk_path", foot, pk))[0]
    report("Tobler on paths, r.cost", mf, total)
    zero = calc(work, "friction_zero", '0 / ("landcover_9490@1" != 80)', [lc])
    neg = calc(work, "dem_negative", '-1 * "dem_9490@1"', [dem])
    m_from = sample(dp, rwalk(work, "rwalk_from", dem, zero, pk))[0]
    m_to = sample(dp, rwalk(work, "rwalk_to", neg, zero, pk))[0]
    report("r.walk, from the puskesmas", m_from, total)
    report("r.walk on the negative DEM: to the puskesmas", m_to, total)
    diff(m_from, mf, "r.walk from minus Tobler on paths")
    diff(m_to, mf, "r.walk to minus Tobler on paths")
    diff(m_to, m_from, "r.walk to minus from")

    # 4. checks
    print("CHECK 1: r.cost on a flat raster, 72 s per 100 m cell (5 km/h), from Kananggar")
    e = dem.extent()
    ext = f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"
    processing.run("native:createconstantrasterlayer", {"EXTENT": ext, "TARGET_CRS": "EPSG:9490", "PIXEL_SIZE": 100,
                                                        "NUMBER": 72, "OUTPUT": str(work / "flat.tif")})
    flat = QgsRasterLayer(str(work / "flat.tif"), "flat")
    print(f"  Create constant raster layer: {flat.width()} x {flat.height()}, extent {flat.extent().toString(2)}")
    for k in (False, True):
        out = work / f"flat_{int(k)}.tif"
        c3.grass("grass:r.cost", input=flat, start_coordinates=f"{KANANGGAR[0]},{KANANGGAR[1]} [EPSG:9490]",
                 **{"-k": k, "-n": True}, output=str(out))
        g, gt = rb.read(out)
        r0, c0 = rb.cell_of(gt, *KANANGGAR)
        rr, cc = np.indices(g.shape)
        dist = np.hypot(rr - r0, cc - c0) * 100
        true = dist / (5 / 3.6)
        mask = (dist > 2000) & (dist <= 30000)
        rel = (g[mask] - true[mask]) / true[mask]
        pts = {"east 10 km": (0, 100), "north-east": (-100, 100), "2 across 1 up": (-50, 100), "22.5 degrees": (-41, 100)}
        print(f"  -k {k}: start cell {g[r0, c0]}; 2 to 30 km: error {rel.min():+.4%} to {rel.max():+.4%}; " + "; ".join(
            f"{lab} {g[r0 + dr, c0 + dc] / 60:.2f} min (true {math.hypot(dr, dc) * 100 / (5 / 3.6) / 60:.2f})"
            for lab, (dr, dc) in pts.items()))

    print("CHECK 2: r.walk on a test slope of 10% rising to the east, friction 0, from one cell")
    ramp = work / "ramp.tif"
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(ramp), 201, 201, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((800000, 100, 0, 8900000, 0, -100))
    ds.SetProjection(gdal.Open(str(work / "dem_9490.tif")).GetProjection())
    ds.GetRasterBand(1).WriteArray(np.tile(np.arange(201, dtype=np.float32) * 10, (201, 1)))
    ds = None
    for name, expr in (("ramp_zero", '0 * "ramp@1"'), ("ramp_negative", '-1 * "ramp@1"')):
        calc(work, name, expr, [QgsRasterLayer(str(ramp), "ramp")])
    start = (800000 + 100 * 100 + 50, 8900000 - 100 * 100 - 50)
    for name, el in (("from", ramp), ("to", work / "ramp_negative.tif")):
        out = work / f"ramp_walk_{name}.tif"
        c3.grass("grass:r.walk.coords", elevation=str(el), friction=str(work / "ramp_zero.tif"),
                 start_coordinates=f"{start[0]},{start[1]}", **{"-k": True, "-n": True}, output=str(out),
                 outdir=str(work / f"ramp_dir_{name}.tif"))
        g, gt = rb.read(out)
        r0, c0 = rb.cell_of(gt, *start)
        print(f"  {name}: start {g[r0, c0]:.1f}; 1 km east (100 m higher) {g[r0, c0 + 10]:.2f} s, 1 km west (100 m lower) "
              f"{g[r0, c0 - 10]:.2f} s, 1 km north (level) {g[r0 - 10, c0]:.2f} s")
    print("  formula: level 0.72 x 1000 = 720 s; up 720 + 6.0 x 100 = 1320 s; moderate down 720 - 1.9998 x 100 = 520.02 s")

    print("CHECK 3: qgis/rcost_by_hand.py against r.cost on a 30 km clip of friction_walk around Kananggar")
    k = KANANGGAR
    processing.run("gdal:cliprasterbyextent", {"INPUT": fr, "PROJWIN": f"{k[0] - 15000},{k[0] + 15000},{k[1] - 15000},{k[1] + 15000} [EPSG:9490]",
                                               "OUTPUT": str(work / "friction_clip.tif")})
    clip = QgsRasterLayer(str(work / "friction_clip.tif"), "friction_clip")
    print(f"  Clip raster by extent: {clip.width()} x {clip.height()}")
    for knight in (True, False):
        out = work / f"walk_clip_{int(knight)}.tif"
        c3.grass("grass:r.cost", input=clip, start_coordinates=f"{k[0]},{k[1]} [EPSG:9490]",
                 **{"-k": knight, "-n": True}, output=str(out))
        cost, gt = rb.read(work / "friction_clip.tif")
        mine = rb.cumulative_cost(cost, [rb.cell_of(gt, *k)], knight=knight)
        grass, _ = rb.read(out)
        both = np.isfinite(mine) & np.isfinite(grass)
        d = np.abs(mine - grass)[both]
        print(f"  -k {knight}: cells compared {both.sum()}, only in r.cost {int((np.isfinite(grass) & ~np.isfinite(mine)).sum())}, "
              f"only in the script {int((~np.isfinite(grass) & np.isfinite(mine)).sum())}; largest difference {d.max():.6f} s; "
              f"largest time {np.nanmax(grass) / 60:.1f} min")
    print("work folder:", work)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

"""Measure what Chapter 9 says: roads burned into the walking friction, the rainy season, and the checks.

  python-qgis.bat qgis/check_ch09.py

Starts where Chapter 8 ends (qgis/check_ch08.py, which runs the chapters before it, in the same temporary folder),
then: seconds per cell on each road; the roads written into a copy of friction_walk, slowest first so the fastest
road in a cell wins (and what a field called fid does to that order); r.cost from the puskesmas and the hospitals;
the rainy season as a stated scenario (minor roads at half speed, rivers closed except on a road with a bridge tag);
and the checks: desa on a road against Chapter 7, river lines of no-data cells on a test raster, and every river
crossing on Sumba, open or closed, on a window of the rainy friction.
"""
import math
import statistics
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal, osr
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch08 as c8  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c7, c2, c3 = c8.c7, c8.c2, c8.c3
from qgis.core import QgsPointXY, QgsRasterLayer, QgsVectorLayer  # noqa: E402
import processing  # noqa: E402

MAIN = ("trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link")
WET = ("CASE WHEN \"highway\" IN ('trunk', 'trunk_link', 'primary', 'primary_link', 'secondary', 'secondary_link') "
       "THEN 360 / \"speed\" ELSE 360 / (0.5 * \"speed\") END")
RIVER = "\"waterway\" = 'river'"
CLOSED = "\"crossing\" <> 'bridge'"


def grid(raster):
    e = raster.extent()
    return f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"


def sorted_roads(roads, field, drop_fid=True):
    """Slowest first, so that the fastest road in a cell is written last and wins."""
    src = c2.run("native:deletecolumn", INPUT=roads, COLUMN=["fid"]) if drop_fid else roads
    return c2.run("native:orderbyexpression", INPUT=src, EXPRESSION=f'"{field}"', ASCENDING=False)


def burn_roads(work, name, base, layer, field):
    processing.run("gdal:translate", {"INPUT": base, "OUTPUT": str(work / f"{name}.tif")})
    processing.run("gdal:rasterize_over", {"INPUT": layer, "INPUT_RASTER": str(work / f"{name}.tif"), "FIELD": field, "ADD": False})
    lyr = QgsRasterLayer(str(work / f"{name}.tif"), name)
    assert lyr.isValid(), name
    return lyr


def chapter7(work, label):
    d = QgsVectorLayer(str(work / f"distance_{label}.gpkg"), label, "ogr")
    assert d.isValid(), label
    return {f["cat"]: (f["dist"] / 60, f["tcat"]) for f in d.getFeatures() if f["cat"] is not None}


def against_ch7(label, dp, to, ch7, times, road, gt, road_only=None):
    """Desa on a road cell whose Chapter 7 facility is on a road cell: raster minus network."""
    cell = {f.id(): rb.cell_of(gt, f.geometry().asPoint().x(), f.geometry().asPoint().y()) for f in to.getFeatures()}
    tname = {f.id(): f["nama"] for f in to.getFeatures()}
    groups = {"desa and facility on a road cell": [], "desa on a road cell, facility not": [], "desa not on a road cell": []}
    for f in dp.getFeatures():
        if f.id() not in ch7:
            continue
        rc = rb.cell_of(gt, f.geometry().asPoint().x(), f.geometry().asPoint().y())
        m, tc = ch7[f.id()]
        key = ("desa and facility on a road cell" if road[rc] and road[cell[tc]] else
               "desa on a road cell, facility not" if road[rc] else "desa not on a road cell")
        groups[key].append((f["desa"], m, times[rc] / 60, None if road_only is None else road_only[rc] / 60, tname[tc]))
    print(f"CHECK 1 ({label}): raster time minus Chapter 7 (v.net.distance, points moved onto the network)")
    for key, rows in groups.items():
        d = sorted((r[2] - r[1], r[0], round(r[1], 1), round(r[2], 1), r[4]) for r in rows if np.isfinite(r[2]))
        v = [x[0] for x in d]
        print(f"  {key}: {len(rows)} desa; minutes min {v[0]:.2f}, median {statistics.median(v):.2f}, max {v[-1]:.2f}; "
              f"|d| <= 1 min {sum(1 for x in v if abs(x) <= 1)}, <= 5 min {sum(1 for x in v if abs(x) <= 5)}; "
              f"lowest {d[:3]}; highest {d[-3:]}")
        if road_only is not None and key == "desa and facility on a road cell":
            w = sorted(r[3] - r[1] for r in rows if np.isfinite(r[3]))
            print(f"    on road cells only (walking taken out): minus Chapter 7 min {w[0]:.2f}, median {statistics.median(w):.2f}, "
                  f"max {w[-1]:.2f}; equal to road + foot in {sum(1 for r in rows if np.isfinite(r[3]) and abs(r[3] - r[2]) < 1e-6)} of {len(rows)}")


def test_raster(path, barrier):
    a = np.full((60, 60), 72.0)
    for r, c in barrier:
        a[r, c] = -9999
    d = gdal.GetDriverByName("GTiff").Create(str(path), 60, 60, 1, gdal.GDT_Float32)
    d.SetGeoTransform((800000, 100, 0, 8900000, 0, -100))
    s = osr.SpatialReference()
    s.ImportFromEPSG(9490)
    d.SetProjection(s.ExportToWkt())
    d.GetRasterBand(1).SetNoDataValue(-9999)
    d.GetRasterBand(1).WriteArray(a)
    d = None


def main():
    c8.main()
    print("\n===== Chapter 9 =====")
    work = c2.WORK
    fw = QgsRasterLayer(str(work / "friction_walk.tif"), "friction_walk")
    assert fw.isValid()
    roads, pk, rs, dp = c2.load("roads"), c2.load("puskesmas"), c2.load("hospitals"), c2.load("desa_points")
    total = sum(f["wp_sum"] for f in dp.getFeatures())
    walk, gt = rb.read(work / "friction_walk.tif")

    # 1. seconds per cell on a road
    c2.add_field(roads, "road_s", '360 / "speed"', "double")
    roads = c2.load("roads")
    by = {}
    for f in roads.getFeatures():
        by.setdefault((f["speed"], round(f["road_s"], 3)), set()).add(f["highway"])
    print("road_s = 360 / speed (s per 100 m cell): " + "; ".join(f"{sp} km/h {s} s {sorted(h)}" for (sp, s), h in sorted(by.items())))

    # 2. the roads written into a copy of friction_walk
    for drop in (False, True):
        o = sorted_roads(roads, "road_s", drop)
        first = [f["road_s"] for f in o.getFeatures()][:2]
        lyr = burn_roads(work, f"order_test_{int(drop)}", fw, o, "road_s")
        a, _ = rb.read(lyr.source())
        print(f"  Order by expression road_s descending, fid {'dropped' if drop else 'kept'} (first {[round(x, 2) for x in first]}): "
              f"cells with the trunk value {int(np.isclose(a, 360 / 70).sum())}")
    trunk = c2.run("native:extractbyexpression", INPUT=roads, EXPRESSION="\"highway\" = 'trunk'")
    tr = burn_roads(work, "trunk_only", fw, trunk, "road_s")
    a, _ = rb.read(tr.source())
    print(f"  trunk alone: {int(np.isclose(a, 360 / 70).sum())} cells")
    dry = burn_roads(work, "friction_dry", fw, sorted_roads(roads, "road_s"), "road_s")
    fd, gt2 = rb.read(work / "friction_dry.tif")
    assert gt2 == gt
    road = (fd != walk) & np.isfinite(fd)
    vals, cnt = np.unique(np.round(fd[road], 3), return_counts=True)
    lab, n = ndimage.label(road, structure=np.ones((3, 3)))
    sizes = np.bincount(lab.ravel())[1:]
    print(f"friction_dry: road cells {int(road.sum())} (x 100 m = {road.sum() / 10:.1f} km; roads {c3.km(roads):.1f} km); "
          f"on cells that were water {int((np.isnan(walk) & np.isfinite(fd)).sum())}; values {list(zip(vals.tolist(), cnt.tolist()))}")
    print(f"  road cells in 8-connected pieces: {n}, the largest {sizes.max()} ({sizes.max() / road.sum():.2%})")

    # 3. r.cost from the puskesmas and the hospitals
    tp = c8.rcost(work, "time_puskesmas", dry, pk)
    th = c8.rcost(work, "time_hospital", dry, rs)
    mp, mh = c8.sample(dp, tp)[0], c8.sample(dp, th)[0]
    c8.report("road and foot to the nearest puskesmas, dry", mp, total)
    c8.report("road and foot to the nearest hospital, dry", mh, total)
    walk_pk = c8.sample(dp, QgsRasterLayer(str(work / "walk_puskesmas.tif"), "walk_puskesmas"))[0]
    c8.diff(walk_pk, mp, "walking only minus road and foot, puskesmas")
    for name, layer in (("puskesmas", pk), ("hospitals", rs)):
        on = sum(1 for f in layer.getFeatures() if road[rb.cell_of(gt, f.geometry().asPoint().x(), f.geometry().asPoint().y())])
        print(f"  {name} on a road cell: {on} of {layer.featureCount()}")
    print(f"  desa points on a road cell: {sum(1 for f in dp.getFeatures() if road[rb.cell_of(gt, f.geometry().asPoint().x(), f.geometry().asPoint().y())])} of {dp.featureCount()}")

    # CHECK 1: against Chapter 7
    only = np.where(road, fd, np.nan)
    src = gdal.Open(str(work / "friction_dry.tif"))
    d = gdal.GetDriverByName("GTiff").CreateCopy(str(work / "friction_roadonly.tif"), src)
    b = d.GetRasterBand(1)
    b.WriteArray(np.where(np.isfinite(only), only, b.GetNoDataValue()))
    d = src = None
    ro = c8.rcost(work, "time_roadonly", str(work / "friction_roadonly.tif"), pk)
    a_p, _ = rb.read(work / "time_puskesmas.tif")
    a_ro, _ = rb.read(ro.source())
    against_ch7("puskesmas", dp, pk, chapter7(work, "puskesmas"), a_p, road, gt, a_ro)
    a_h, _ = rb.read(work / "time_hospital.tif")
    a_rh, _ = rb.read(c8.rcost(work, "time_roadonly_hospital", str(work / "friction_roadonly.tif"), rs).source())
    against_ch7("hospital", dp, rs, chapter7(work, "hospital"), a_h, road, gt, a_rh)

    # 4. the rainy season
    c2.add_field(roads, "wet_s", WET, "double")
    roads = c2.load("roads")
    print(f"wet_s: {c2.count(roads, chr(34) + 'highway' + chr(34) + ' IN (' + ', '.join(chr(39) + h + chr(39) for h in MAIN) + ')')} "
          f"road features keep their speed, {c2.count(roads, chr(34) + 'highway' + chr(34) + ' NOT IN (' + ', '.join(chr(39) + h + chr(39) for h in MAIN) + ')')} go at half")
    wetroads = burn_roads(work, "friction_wetroads", fw, sorted_roads(roads, "wet_s"), "wet_s")
    ww = QgsVectorLayer(f"{c2.DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    rivers = c2.save(c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION=RIVER), "rivers")
    print(f"rivers: {rivers.featureCount()} ways, {c3.km(rivers):.1f} km, saved in {rivers.crs().authid()}")
    base = {"INPUT": rivers, "BURN": 1, "UNITS": 1, "WIDTH": 100, "HEIGHT": 100, "EXTENT": grid(fw), "INIT": 0, "DATA_TYPE": 0}
    processing.run("gdal:rasterize", dict(base, OUTPUT=str(work / "barrier_nodata0.tif")))
    ds = gdal.Open(str(work / "barrier_nodata0.tif"))
    print(f"  Rasterize, NoData left as it is: NoData value {ds.GetRasterBand(1).GetNoDataValue()}")
    ds = None
    bad = c8.calc(work, "friction_wet_nodata0", '"friction_wetroads@1" / ("barrier_nodata0@1" = 0)',
                  [wetroads, QgsRasterLayer(str(work / "barrier_nodata0.tif"), "barrier_nodata0")])
    print(f"    the Raster calculator with it: cells with a value {int(np.isfinite(rb.read(bad.source())[0]).sum())}")
    processing.run("gdal:rasterize", dict(base, NODATA=255, OUTPUT=str(work / "barrier_thin.tif")))
    processing.run("gdal:rasterize", dict(base, NODATA=255, EXTRA="-at", OUTPUT=str(work / "barrier.tif")))
    thin, _ = rb.read(work / "barrier_thin.tif")
    bar, gt3 = rb.read(work / "barrier.tif")
    assert gt3 == gt
    print(f"  river cells: centre line {int((thin == 1).sum())}, all touched (-at) {int((bar == 1).sum())}")
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": roads, "INPUT_RASTER": str(work / "barrier.tif"), "BURN": 0, "ADD": False})
    bar, _ = rb.read(work / "barrier.tif")
    print(f"  roads written as 0: river cells {int((bar == 1).sum())}")
    xr = c2.load("river_crossings")
    closed = c2.run("native:extractbyexpression", INPUT=xr, EXPRESSION=CLOSED)
    from collections import Counter
    print(f"  river_crossings {xr.featureCount()}: {dict(Counter(f['crossing'] for f in xr.getFeatures()))}; closed {closed.featureCount()}")
    buf = c2.save(c2.run("native:buffer", INPUT=closed, DISTANCE=150, SEGMENTS=8, END_CAP_STYLE=0, JOIN_STYLE=0,
                         MITER_LIMIT=2, DISSOLVE=False), "closed_crossings")
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": buf, "INPUT_RASTER": str(work / "barrier.tif"), "BURN": 1, "ADD": False, "EXTRA": "-at"})
    bar, _ = rb.read(work / "barrier.tif")
    barrier = QgsRasterLayer(str(work / "barrier.tif"), "barrier")
    print(f"  closed crossings (buffer 150 m, -at) written as 1: barrier cells {int((bar == 1).sum())}")
    wet = c8.calc(work, "friction_wet", '"friction_wetroads@1" / ("barrier@1" = 0)', [wetroads, barrier])
    fwet, _ = rb.read(wet.source())
    print(f"friction_wet: cells with a value {int(np.isfinite(fwet).sum())} (friction_dry {int(np.isfinite(fd).sum())})")
    rivers_only = c8.calc(work, "friction_rivers", '"friction_dry@1" / ("barrier@1" = 0)', [dry, barrier])
    tpw = c8.rcost(work, "time_puskesmas_wet", wet, pk)
    thw = c8.rcost(work, "time_hospital_wet", wet, rs)
    mpw, mhw = c8.sample(dp, tpw)[0], c8.sample(dp, thw)[0]
    c8.report("road and foot to the nearest puskesmas, rainy", mpw, total)
    c8.report("road and foot to the nearest hospital, rainy", mhw, total)
    c8.report("rainy roads only (rivers open), puskesmas", c8.sample(dp, c8.rcost(work, "time_wetroads", wetroads, pk))[0], total)
    c8.report("rivers only (dry roads), puskesmas", c8.sample(dp, c8.rcost(work, "time_rivers", rivers_only, pk))[0], total)
    c8.diff(mpw, mp, "rainy minus dry, puskesmas")
    d = [mpw[k][0] - mp[k][0] for k in mp if mp[k][0] is not None and mpw[k][0] is not None]
    print(f"    rainy minus dry over 30 min: {sum(1 for x in d if x > 30)} desa; over 60 min {sum(1 for x in d if x > 60)}")
    c8.diff(mhw, mh, "rainy minus dry, hospital")
    on = [f["desa"] for f in dp.getFeatures() if bar[rb.cell_of(gt, f.geometry().asPoint().x(), f.geometry().asPoint().y())] == 1]
    print(f"  desa points on a barrier cell: {on}")

    # CHECK 2: a river of no-data cells on a test raster
    print("CHECK 2: r.cost on a test raster of 72 s per cell with a line of no-data cells, from one cell")
    for name, bar_cells, probe in (("straight", [(r, 30) for r in range(50)], (20, 35)),
                                   ("diagonal, centre line", [(r, 10 + r) for r in range(45)], (20, 35)),
                                   ("diagonal, all touched", [(r, 10 + r) for r in range(45)] + [(r, 11 + r) for r in range(44)], (20, 35))):
        path = work / f"line_{name.split(',')[0]}_{len(bar_cells)}.tif"
        test_raster(path, bar_cells)
        for k in (False, True):
            out = work / f"{path.stem}_{int(k)}.tif"
            c3.grass("grass:r.cost", input=str(path), start_coordinates="802550,8897950 [EPSG:9490]", **{"-k": k, "-n": True}, output=str(out))
            g, _ = rb.read(out)
            cost, _ = rb.read(path)
            mine = rb.cumulative_cost(cost, [(20, 25)], knight=k)
            print(f"  {name}, -k {k}: 10 cells east of the start, across the line: r.cost {g[probe] / 60:.1f} min, "
                  f"straight across {math.hypot(probe[0] - 20, probe[1] - 25) * 1.2:.1f}; rcost_by_hand largest difference "
                  f"{np.nanmax(np.abs(g - mine)):.6f} s, cells with a value in one only {int((np.isnan(g) != np.isnan(mine)).sum())}")

    # CHECK 3: every crossing on Sumba, on a window of friction_wet
    print("CHECK 3: each road-river crossing; points 300 m either side of the river, across it; rcost_by_hand on a 4 km window")
    wr, _ = rb.read(wetroads.source())
    riv = {f["osm_id"]: f.geometry() for f in rivers.getFeatures()}
    res = {"bridge": [], "closed": []}
    skipped = 0
    for f in xr.getFeatures():
        x = f.geometry().asPoint()
        g = riv[f["river_osm_id"]]
        _, _, after, _ = g.closestSegmentWithContext(QgsPointXY(x))
        p0, p1 = g.vertexAt(after - 1), g.vertexAt(after)
        L = math.hypot(p1.x() - p0.x(), p1.y() - p0.y())
        nx, ny = -(p1.y() - p0.y()) / L, (p1.x() - p0.x()) / L
        r0, c0 = rb.cell_of(gt, x.x(), x.y())
        if not (20 <= r0 < fwet.shape[0] - 20 and 20 <= c0 < fwet.shape[1] - 20):
            skipped += 1
            continue
        win = (slice(r0 - 20, r0 + 21), slice(c0 - 20, c0 + 21))
        a = rb.cell_of(gt, x.x() + 300 * nx, x.y() + 300 * ny)
        b = rb.cell_of(gt, x.x() - 300 * nx, x.y() - 300 * ny)
        a, b = (a[0] - r0 + 20, a[1] - c0 + 20), (b[0] - r0 + 20, b[1] - c0 + 20)
        fw_w, fr_w = fwet[win], wr[win]
        if not (np.isfinite(fw_w[a]) and np.isfinite(fw_w[b])):
            skipped += 1
            continue
        t_wet = rb.cumulative_cost(fw_w, [a])[b]
        t_open = rb.cumulative_cost(fr_w, [a])[b]
        res["bridge" if f["crossing"] == "bridge" else "closed"].append((f["crossing"], t_wet / t_open if np.isfinite(t_wet) else np.inf, f["river_name"]))
    print(f"  skipped (a point on no data: sea, lake or another river): {skipped}")
    for k, v in res.items():
        r = sorted(x[1] for x in v)
        fin = [x for x in r if np.isfinite(x)]
        print(f"  {k}: {len(v)} crossings; no way across inside the window {sum(1 for x in r if not np.isfinite(x))}; time with the "
              f"river closed / open: under 1.05 {sum(1 for x in r if x < 1.05)}, 1.05 to 2 {sum(1 for x in r if 1.05 <= x < 2)}, "
              f"2 or more {sum(1 for x in r if 2 <= x)}; median of those with a way {statistics.median(fin) if fin else float('nan'):.2f}")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

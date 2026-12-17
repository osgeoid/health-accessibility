"""Measure what Chapter 12 says: our travel times against the published maps of Weiss et al. (2020).

  python-qgis.bat qgis/check_ch12.py

Starts where Chapter 11 ends (qgis/check_ch11.py, which runs the chapters before it, in the same temporary folder),
then, in the dry season: the time to the nearest of our 71 facilities against the motorized map of Weiss et al.
(2020), both on the population grid; the difference, weighted by people; the cells of 0 minutes in their map turned
into points and set against our facilities; r.cost on our friction from their facility cells, which splits the
difference into a part from the facility list and a part from the rest of the model; the walking-only map against
Chapter 8; and the parts by kecamatan.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch11 as c11  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c10, c9, c8, c2, c3 = c11.c10, c11.c9, c11.c8, c11.c2, c11.c3
import processing  # noqa: E402


def weighted(pa, t, ok=None):
    """Mean of t weighted by people, over the cells where both have a value (and ok)."""
    m = np.isfinite(t) & np.isfinite(pa)
    if ok is not None:
        m &= ok
    return float(np.sum(pa[m] * t[m]) / np.sum(pa[m]))


def people(pa, cond):
    return float(np.nansum(pa[cond]))


def compare(label, pa, t):
    has = np.isfinite(t)
    print(f"  {label}: mean {weighted(pa, t):.2f} min weighted by people; over 60 min {people(pa, has & (t > 60)):,.1f} "
          f"({people(pa, has & (t > 60)) / np.nansum(pa):.2%}); over 120 min {people(pa, has & (t > 120)):,.1f} "
          f"({people(pa, has & (t > 120)) / np.nansum(pa):.2%}); no value {people(pa, ~has):,.1f}; "
          f"median of cells with people {np.median(t[has & (pa > 0)]):.1f}")


def write_like(path, a, like):
    """A numpy array written as a GeoTIFF on the grid of another raster (for zonal sums of a mask)."""
    from osgeo import gdal
    src = gdal.Open(str(like))
    out = gdal.GetDriverByName("GTiff").Create(str(path), src.RasterXSize, src.RasterYSize, 1, gdal.GDT_Float32)
    out.SetGeoTransform(src.GetGeoTransform())
    out.SetProjection(src.GetProjection())
    b = out.GetRasterBand(1)
    b.SetNoDataValue(-9999)
    b.WriteArray(np.where(np.isfinite(a), a, -9999).astype(np.float32))
    out = None
    return path


def minutes_on_pop(work, name, expression, layers, pop):
    """Raster calculator in minutes on the 100 m grid, then onto the population grid as in Chapter 10."""
    r = c8.calc(work, name, expression, layers)
    return r, c10.warp(work, work / f"{name}.tif", pop)


def main():
    c11.main()
    print("\n===== Chapter 12 =====")
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    pa, pgt = rb.read(pop.source())
    total = np.nansum(pa)
    kab, kec = c2.load("kabupaten"), c2.load("kecamatan")
    pk, rs = c2.load("puskesmas"), c2.load("hospitals")

    # 1. the published maps
    wm = c10.raster(c2.DATA / "weiss2020_motorized.tif", "weiss2020_motorized")
    ww = c10.raster(c2.DATA / "weiss2020_walking.tif", "weiss2020_walking")
    for w in (wm, ww):
        a, gt = rb.read(w.source())
        v = a[np.isfinite(a)]
        print(f"{w.name()}: {w.width()} x {w.height()} cells of {w.rasterUnitsPerPixelX():.10f} degrees, CRS {w.crs().authid()}, "
              f"nodata {w.dataProvider().sourceNoDataValue(1)}, origin {gt[0]:.6f}, {gt[3]:.6f}; cells with a value {v.size}, "
              f"0 to {v.max():.1f} min; cells of 0: {(v == 0).sum()}; integers only: {bool(np.all(v == np.round(v)))}")
    print(f"  ratio of cell sizes, Weiss / population: {wm.rasterUnitsPerPixelX() / pop.rasterUnitsPerPixelX():.6f}")

    # 2. both on the population grid
    tp, th = c10.raster(work / "time_puskesmas.tif"), c10.raster(work / "time_hospital.tif")
    tn, tn4 = minutes_on_pop(work, "time_nearest", 'min("time_puskesmas@1", "time_hospital@1") / 60', [tp, th], pop)
    wm4, ww4 = c10.warp(work, wm.source(), pop), c10.warp(work, ww.source(), pop)
    ours, theirs = rb.read(tn4.source())[0], rb.read(wm4.source())[0]
    # every population cell takes the Weiss cell its centre lies in
    wa, wgt = rb.read(wm.source())
    rows, cols = np.indices(pa.shape)
    x = pgt[0] + (cols + 0.5) * pgt[1]
    y = pgt[3] + (rows + 0.5) * pgt[5]
    wc = np.floor((x - wgt[0]) / wgt[1]).astype(int)
    wr = np.floor((y - wgt[3]) / wgt[5]).astype(int)
    inside = (wc >= 0) & (wc < wa.shape[1]) & (wr >= 0) & (wr < wa.shape[0])
    expect = np.full(pa.shape, np.nan)
    expect[inside] = wa[wr[inside], wc[inside]]
    same = (np.isnan(expect) & np.isnan(theirs)) | (expect == theirs)
    print(f"weiss2020_motorized_4326: {theirs.shape[1]} x {theirs.shape[0]}; cells equal to the Weiss cell around their centre "
          f"{int(same.sum())} of {same.size}; columns past the Weiss extent {int((~inside).any(axis=0).sum())}")
    print("Dry season, nearest facility, on the population grid (total {:,.1f}):".format(total))
    compare("ours, 71 facilities (time_nearest)", pa, ours)
    compare("Weiss et al. 2020, motorized", pa, theirs)
    both = np.isfinite(ours) & np.isfinite(theirs)
    print(f"  people where only ours has a value {people(pa, np.isfinite(ours) & ~np.isfinite(theirs)):,.1f}, only theirs "
          f"{people(pa, ~np.isfinite(ours) & np.isfinite(theirs)):,.1f}, both {people(pa, both):,.1f}")
    print(f"  weighted means over the people with both: ours {weighted(pa, ours, both):.2f}, theirs {weighted(pa, theirs, both):.2f}")
    # where their map has no value: Weiss cells without a value joined to the open sea around the island?
    from scipy import ndimage
    lab, _ = ndimage.label(~np.isfinite(wa))
    sea = lab == lab[0, 0]
    nv = np.isfinite(ours) & ~np.isfinite(theirs)
    on_sea = np.zeros(pa.shape, bool)
    on_sea[inside] = sea[wr[inside], wc[inside]]
    print(f"  people in cells where only ours has a value: {people(pa, nv):,.1f}; in Weiss cells joined to the open sea "
          f"{people(pa, nv & on_sea):,.1f}; Weiss cells without a value inside the island, not joined to the sea: "
          f"{int(((~np.isfinite(wa)) & ~sea).sum())}")
    zs = c10.zonal(kec, c10.raster(write_like(work / "people_no_weiss.tif", np.where(nv, pa, np.nan), pop.source())), "nw_")
    top = sorted(((f["nw_sum"] or 0, f["kecamatan"]) for f in zs.getFeatures()), reverse=True)[:6]
    print("  by kecamatan: " + "; ".join(f"{k} {v:,.0f}" for v, k in top))

    # 3. the difference
    d4 = c10.calc4326(work, "diff_weiss", '"time_nearest_4326@1" - "weiss2020_motorized_4326@1"', [tn4, wm4])
    diff = rb.read(d4.source())[0]
    print(f"diff_weiss = ours - theirs: cells {int(np.isfinite(diff).sum())}; weighted mean {weighted(pa, diff):.2f} min; "
          f"largest difference from ours - theirs in numpy {np.nanmax(np.abs(diff - (ours - theirs))):.6f}")
    hd = np.isfinite(diff)
    for lo, hi, lab in ((-np.inf, -30, "ours shorter by more than 30"), (-30, -10, "shorter by 10 to 30"), (-10, 10, "within 10"),
                        (10, 30, "longer by 10 to 30"), (30, np.inf, "longer by more than 30")):
        c = hd & (diff > lo) & (diff <= hi) if lo != -np.inf else hd & (diff <= hi)
        print(f"  {lab}: {people(pa, c):,.1f} people ({people(pa, c) / people(pa, hd):.1%})")
    q = np.quantile(diff[hd & (pa > 0)], [0.05, 0.5, 0.95])
    print(f"  cells with people: 5%, median, 95% of the difference {q[0]:.1f}, {q[1]:.1f}, {q[2]:.1f} min")
    # the reader's route: Raster calculator, then Raster layer statistics (Sum)
    pd_ = c10.calc4326(work, "people_diff", '"sumba_population_2025@1" * "diff_weiss@1"', [pop, d4])
    pw = c10.calc4326(work, "people_with_diff", '"sumba_population_2025@1" * ("diff_weiss@1" = "diff_weiss@1")', [pop, d4])
    s1 = processing.run("native:rasterlayerstatistics", {"INPUT": pd_, "BAND": 1})["SUM"]
    s2 = processing.run("native:rasterlayerstatistics", {"INPUT": pw, "BAND": 1})["SUM"]
    print(f"  Raster layer statistics: Sum of people_diff {s1:,.1f} / Sum of people_with_diff {s2:,.1f} = {s1 / s2:.2f} min")

    # 4. their facility cells
    processing.run("qgis:rastercalculator", {"EXPRESSION": '1 / ("weiss2020_motorized@1" = 0)', "LAYERS": [wm], "CELLSIZE": 0,
                                             "CRS": "EPSG:4326", "OUTPUT": str(work / "weiss_facility_cells.tif")})
    fcl = c10.raster(work / "weiss_facility_cells.tif")
    fa, fgt = rb.read(fcl.source())
    print(f"weiss_facility_cells: {fcl.width()} x {fcl.height()}, geotransform equal to Weiss {np.allclose(fgt, wgt)}; "
          f"cells of 1: {int(np.nansum(fa))}; same cells as 0 in the walking map: "
          f"{bool(np.array_equal(np.isfinite(fa), rb.read(ww.source())[0] == 0))}")
    pts = c2.run("native:pixelstopoints", INPUT_RASTER=fcl, RASTER_BAND=1, FIELD_NAME="VALUE")
    print(f"  Raster pixels to points: {pts.featureCount()} points")
    wf = c2.save(pts, "weiss_facilities")
    wfk = c2.run("native:extractbylocation", INPUT=wf, PREDICATE=[6], INTERSECT=kab)  # are within
    print(f"  weiss_facilities within the kabupaten: {wfk.featureCount()} of {wf.featureCount()}")
    # our facilities in their cells
    ours_pts = c2.run("native:mergevectorlayers", LAYERS=[pk, rs], CRS="EPSG:9490")  # temporary: both fid columns start at 1
    smp = c2.run("native:rastersampling", INPUT=ours_pts, RASTERCOPY=wm, COLUMN_PREFIX="weiss_")
    vals = [(f["layer"], f["weiss_1"]) for f in smp.getFeatures()]
    print(f"facilities (Merge vector layers): {ours_pts.featureCount()}; Sample raster values weiss_1 = 0: puskesmas "
          f"{sum(1 for l, v in vals if l.startswith('puskesmas') and v == 0)} of {sum(1 for l, v in vals if l.startswith('puskesmas'))}, "
          f"hospitals {sum(1 for l, v in vals if l.startswith('hospitals') and v == 0)} of {sum(1 for l, v in vals if l.startswith('hospitals'))}; "
          f"NULL {sum(1 for l, v in vals if v is None)}; layer values {sorted(set(l for l, v in vals))}")
    nz = sorted(v for l, v in vals if v)
    print(f"  the others: median {np.median(nz):.1f} min, max {max(nz):.1f}")
    # by distance: each Weiss facility to our nearest facility, and each of ours to their nearest
    jn = c2.run("native:joinbynearest", INPUT=wf, INPUT_2=ours_pts, FIELDS_TO_COPY=["kode"], NEIGHBORS=1, PREFIX="our_")
    dist = np.array([f["distance"] for f in jn.getFeatures()])
    print(f"  Join attributes by nearest, weiss_facilities to facilities: distance median {np.median(dist):.0f} m; within 500 m "
          f"{(dist <= 500).sum()}, 500 m to 2 km {((dist > 500) & (dist <= 2000)).sum()}, over 2 km {(dist > 2000).sum()}, "
          f"over 5 km {(dist > 5000).sum()}; max {dist.max():.0f} m")
    jo = c2.run("native:joinbynearest", INPUT=ours_pts, INPUT_2=wf, FIELDS_TO_COPY=["VALUE"], NEIGHBORS=1, PREFIX="w_")
    do = {f["kode"]: (f["layer"], f["distance"], f["nama"], f["source"], f["kecamatan"]) for f in jo.getFeatures()}
    d_all = np.array([v[1] for v in do.values()])
    print(f"  facilities to weiss_facilities: median {np.median(d_all):.0f} m; within 500 m {(d_all <= 500).sum()}, over 2 km "
          f"{(d_all > 2000).sum()}, max {d_all.max():.0f} m")
    for kode, (l, dd, nm, src, kc) in sorted(do.items(), key=lambda kv: -kv[1][1])[:6]:
        print(f"    farthest: {l} {kode} {nm} ({kc}, source {src}) {dd:.0f} m")
    print("  NULL in their map (no value): " + "; ".join(f"{f['layer']} {f['nama']}" for f in smp.getFeatures() if f["weiss_1"] is None))
    fdry = c10.raster(work / "friction_dry.tif", "friction_dry")
    # one r.cost from the merged layer gives the minimum of the two r.cost of Chapter 9
    t71 = c8.rcost(work, "time_facilities", fdry, ours_pts)
    a71 = rb.read(t71.source())[0] / 60
    an = rb.read(tn.source())[0]
    print(f"  r.cost from the merged facilities against min(time_puskesmas, time_hospital) / 60: largest difference "
          f"{np.nanmax(np.abs(a71 - an)):.6f} min; cells with a value {int(np.isfinite(a71).sum())} / {int(np.isfinite(an).sum())}")
    # saving the merged layer into the GeoPackage, before and after dropping fid
    try:
        c2.save(ours_pts, "facilities")
        print("  facilities saved with fid: ok")
    except AssertionError as err:
        print(f"  facilities saved with fid: fails, {str(err).splitlines()[-1][:120]}")
    dropped = c2.save(c2.run("native:deletecolumn", INPUT=ours_pts, COLUMN=["fid"]), "facilities")
    print(f"  after Drop field(s) fid: saved {dropped.featureCount()} features")
    sf =c2.run("native:rastersampling", INPUT=wf, RASTERCOPY=fdry, COLUMN_PREFIX="f_")
    print(f"  friction_dry at the weiss_facilities: NULL at {sum(1 for f in sf.getFeatures() if f['f_1'] is None)}")

    # 5. their facilities, our model
    tw = c8.rcost(work, "time_weissfac", fdry, wf)
    twm, tw4 = minutes_on_pop(work, "time_weissfac_min", '"time_weissfac@1" / 60', [tw], pop)
    mid = rb.read(tw4.source())[0]
    compare("our model, their facility cells (time_weissfac)", pa, mid)
    okm = both & np.isfinite(mid)
    print(f"    against theirs (people with both, {people(pa, okm):,.1f}): mean difference {weighted(pa, mid - theirs, okm):.2f}; within 10 min "
          f"{people(pa, okm & (np.abs(mid - theirs) <= 10)) / people(pa, okm):.1%}; ours (71 facilities) within 10 min "
          f"{people(pa, okm & (np.abs(ours - theirs) <= 10)) / people(pa, okm):.1%}")
    fac = ours - mid
    rest = mid - theirs
    ok3 = np.isfinite(ours) & np.isfinite(mid) & np.isfinite(theirs)
    print(f"Split of the difference, people with all three ({people(pa, ok3):,.1f}): total {weighted(pa, diff, ok3):.2f} = "
          f"facility list {weighted(pa, fac, ok3):.2f} + the rest {weighted(pa, rest, ok3):.2f}; "
          f"largest per-cell |total - parts| {np.nanmax(np.abs(diff - fac - rest)[ok3]):.6f}")
    for lab, a in (("total", diff), ("facility list", fac), ("the rest", rest)):
        print(f"  {lab}: mean of |difference| weighted {weighted(pa, np.abs(a), ok3):.2f}; people with |difference| over 30 min "
              f"{people(pa, ok3 & (np.abs(a) > 30)):,.1f}; over 60 {people(pa, ok3 & (np.abs(a) > 60)):,.1f}")
    print(f"  facility part >= 0 for {people(pa, ok3 & (fac >= -1e-6)) / people(pa, ok3):.2%} of the people; min {np.nanmin(fac[ok3]):.2f}")

    # 5b. the cell size: our friction on 1 km cells, each crossed at the speed of its fastest 100 m cell
    e = fdry.extent()
    for i, lab in ((8, "Minimum"), (5, "Average")):
        processing.run("gdal:warpreproject", {"INPUT": fdry.source(), "TARGET_CRS": "EPSG:9490", "RESAMPLING": i, "TARGET_RESOLUTION": 1000,
                                              "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]",
                                              "TARGET_EXTENT_CRS": "EPSG:9490", "OUTPUT": str(work / f"friction_1km_{lab.lower()}_100.tif")})
        f1 = c10.raster(work / f"friction_1km_{lab.lower()}_100.tif", f"friction_1km_{lab.lower()}_100")
        f1 = c8.calc(work, f"friction_1km_{lab.lower()}", f'"{f1.name()}@1" * 10', [f1])
        a1 = rb.read(f1.source())[0]
        print(f"friction_1km_{lab.lower()} (Warp, {lab}, 1000 m, x 10): {f1.width()} x {f1.height()}, cells with a value {int(np.isfinite(a1).sum())}, "
              f"median {np.nanmedian(a1):.0f} s per cell")
        for tag, pts_ in (("ours", ours_pts), ("weissfac", wf)):
            nm = f"time_1km_{lab.lower()}_{tag}"
            t1 = c8.rcost(work, nm + "_s", f1, pts_)
            _, t4 = minutes_on_pop(work, nm, f'"{nm}_s@1" / 60', [t1], pop)
            ta = rb.read(t4.source())[0]
            compare(f"{lab}, 1 km, {'our 71 facilities' if tag == 'ours' else 'their facility cells'}", pa, ta)
            ok4 = both & np.isfinite(ta)
            dd = ta - theirs
            print(f"    against theirs (people with both, {people(pa, ok4):,.1f}): mean difference {weighted(pa, dd, ok4):.2f}; "
                  f"within 10 min {people(pa, ok4 & (np.abs(dd) <= 10)) / people(pa, ok4):.1%}; |difference| over 30 min "
                  f"{people(pa, ok4 & (np.abs(dd) > 30)):,.1f}")

    # 6. walking only
    wp_, wh_ = c10.raster(work / "walk_puskesmas.tif"), c10.raster(work / "walk_hospital.tif")
    _, wn4 = minutes_on_pop(work, "walk_nearest", 'min("walk_puskesmas@1", "walk_hospital@1") / 60', [wp_, wh_], pop)
    print("Walking only:")
    compare("ours, Chapter 8 friction_walk (off paths), 71 facilities", pa, rb.read(wn4.source())[0])
    fpath = c10.raster(work / "friction_path.tif", "friction_path")
    wpf = c8.rcost(work, "path_weissfac", fpath, wf)
    _, wpf4 = minutes_on_pop(work, "path_weissfac_min", '"path_weissfac@1" / 60', [wpf], pop)
    compare("ours, Chapter 8 friction_path (Tobler on paths everywhere), their facility cells", pa, rb.read(wpf4.source())[0])
    e = fpath.extent()
    processing.run("gdal:warpreproject", {"INPUT": fpath.source(), "TARGET_CRS": "EPSG:9490", "RESAMPLING": 8, "TARGET_RESOLUTION": 1000,
                                          "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]",
                                          "TARGET_EXTENT_CRS": "EPSG:9490", "OUTPUT": str(work / "friction_path_1km_100.tif")})
    fp1 = c8.calc(work, "friction_path_1km", '"friction_path_1km_100@1" * 10', [c10.raster(work / "friction_path_1km_100.tif")])
    pp1 = c8.rcost(work, "path_1km_weissfac", fp1, wf)
    _, pp4 = minutes_on_pop(work, "path_1km_weissfac_min", '"path_1km_weissfac@1" / 60', [pp1], pop)
    compare("ours, friction_path on 1 km (Minimum), their facility cells", pa, rb.read(pp4.source())[0])
    wwa = rb.read(ww4.source())[0]
    compare("Weiss et al. 2020, walking only", pa, wwa)
    for lab, a in (("friction_path 100 m", rb.read(wpf4.source())[0]), ("friction_path 1 km", rb.read(pp4.source())[0])):
        ok5 = np.isfinite(a) & np.isfinite(wwa)
        dd = a - wwa
        print(f"    {lab} against their walking map: mean difference {weighted(pa, dd, ok5):.2f}; within 10 min "
              f"{people(pa, ok5 & (np.abs(dd) <= 10)) / people(pa, ok5):.1%}; within 30 min {people(pa, ok5 & (np.abs(dd) <= 30)) / people(pa, ok5):.1%}")

    # 7. by kecamatan: the difference before and after the two changes, weighted by people
    t1k = c10.raster(work / "time_1km_minimum_weissfac_4326.tif")
    lay = {"diff": d4, "left": c10.calc4326(work, "diff_weiss_left", '"time_1km_minimum_weissfac_4326@1" - "weiss2020_motorized_4326@1"', [t1k, wm4])}
    z = c10.zonal(kec, pop, "pop_")
    for k, r in lay.items():
        pr = c10.calc4326(work, f"people_{k}", f'"sumba_population_2025@1" * "{r.name()}@1"', [pop, r])
        pw_ = c10.calc4326(work, f"people_with_{k}", f'"sumba_population_2025@1" * ("{r.name()}@1" = "{r.name()}@1")', [pop, r])
        z = c10.zonal(z, pr, f"{k}_")
        z = c10.zonal(z, pw_, f"{k}w_")
    z = c2.save(z, "kecamatan_weiss")
    c2.add_field(z, "diff_mean", '"diff_sum" / "diffw_sum"', "double")
    c2.add_field(z, "left_mean", '"left_sum" / "leftw_sum"', "double")
    z = c2.load("kecamatan_weiss")
    rows_ = [(f["kecamatan"], f["kabupaten"], f["pop_sum"], f["diff_mean"], f["left_mean"]) for f in z.getFeatures()]
    print("By kecamatan, mean difference weighted by people, ours - theirs: 100 m with our facilities / 1 km (Minimum) with theirs:")
    for r in sorted(rows_, key=lambda r: -(r[3] or 0))[:6]:
        print(f"  {r[0]} ({r[1]}): people {r[2]:,.0f}; {r[3]:.1f} / {r[4]:.1f}")
    for r in sorted(rows_, key=lambda r: (r[3] or 0))[:3]:
        print(f"  lowest: {r[0]} ({r[1]}): people {r[2]:,.0f}; {r[3]:.1f} / {r[4]:.1f}")
    for r in sorted(rows_, key=lambda r: -abs(r[4] or 0))[:4]:
        print(f"  largest left: {r[0]} ({r[1]}): people {r[2]:,.0f}; {r[3]:.1f} / {r[4]:.1f}")
    nn = [r for r in rows_ if r[3] is not None]
    print(f"  kecamatan {len(nn)}; ours longer (diff_mean > 0) {sum(r[3] > 0 for r in nn)}; |diff_mean| over 5 min {sum(abs(r[3]) > 5 for r in nn)}, "
          f"|left_mean| over 5 min {sum(abs(r[4]) > 5 for r in nn)}; |left_mean| smaller than |diff_mean| in {sum(abs(r[4]) < abs(r[3]) for r in nn)}")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

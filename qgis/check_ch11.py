"""Measure what Chapter 11 says: how much the counts of Chapter 10 move when the inputs move, and the same totals
by kabupaten three ways.

  python-qgis.bat qgis/check_ch11.py

Starts where Chapter 10 ends (qgis/check_ch10.py, which runs the chapters before it, in the same temporary folder),
then, in the dry season: road speeds 25% lower and higher, walking 25% slower and faster, every facility on its road
node (Chapter 7), the 21 puskesmas whose point came from a desa or kecamatan left out, and GHSL in place of WorldPop;
each counted as in Chapter 10. Then the people beyond 2 hours of a hospital in the rainy season, by kabupaten: Zonal
statistics, aggregate(), overlay_contains() and a virtual layer.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch10 as c10  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c9, c8, c2, c3 = c10.c9, c10.c8, c10.c2, c10.c3
from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsRasterLayer, QgsVectorLayer  # noqa: E402
import processing  # noqa: E402

STRONG = "\"source\" IN ('osm', 'place')"


def people_beyond(work, tag, friction, rem, oth, rs, pop):
    """Chapter 10 in one go: seconds past the limit, r.grow, onto the population grid, people. Returns two sums."""
    out = {}
    tr = c8.rcost(work, f"time_remote_{tag}", friction, rem)
    to = c8.rcost(work, f"time_other_{tag}", friction, oth)
    jobs = [(f"over_puskesmas_{tag}", f'min("time_other_{tag}@1" - 3600, "time_remote_{tag}@1" - 7200)', [to, tr])]
    if rs is not None:
        th = c8.rcost(work, f"time_hospital_{tag}", friction, rs)
        jobs.append((f"over_hospital_{tag}", f'"time_hospital_{tag}@1" - 7200', [th]))
    pa, _ = rb.read(pop.source())
    # mean minutes to the nearest puskesmas of either class, and to the nearest hospital, weighted by people
    t = np.fmin(rb.read(c10.warp(work, work / f"time_remote_{tag}.tif", pop).source())[0],
                rb.read(c10.warp(work, work / f"time_other_{tag}.tif", pop).source())[0])
    ok = np.isfinite(t) & np.isfinite(pa)
    out["mean_pk"] = float(np.sum(pa[ok] * t[ok]) / np.sum(pa[ok]) / 60)
    if rs is not None:
        t = rb.read(c10.warp(work, work / f"time_hospital_{tag}.tif", pop).source())[0]
        ok = np.isfinite(t) & np.isfinite(pa)
        out["mean_rs"] = float(np.sum(pa[ok] * t[ok]) / np.sum(pa[ok]) / 60)
    for name, expr, lyrs in jobs:
        c8.calc(work, name, expr, lyrs)
        c3.grass("grass:r.grow", input=str(work / f"{name}.tif"), radius=2.5, metric=0, output=str(work / f"{name}_grown.tif"))
        w = c10.warp(work, work / f"{name}_grown.tif", pop)
        p = c10.calc4326(work, f"people_{name}", f'"{pop.name()}@1" * ("{w.name()}@1" > 0)', [pop, w])
        t, _ = rb.read(w.source())
        out[name.split("_")[1]] = (float(np.nansum(rb.read(p.source())[0])), float(np.nansum(pa[~np.isfinite(t)])))
    return out


def report(label, r, base=None):
    pk, rs = r["puskesmas"][0], r.get("hospital", (None,))[0]
    s = f"  {label}: beyond the puskesmas limit {pk:,.1f}"
    if base:
        s += f" ({pk / base['puskesmas'][0]:.2f} x base)"
    if rs is not None:
        s += f"; beyond 2 hours of a hospital {rs:,.1f}"
        if base:
            s += f" ({rs / base['hospital'][0]:.2f} x base)"
    s += f"; no time {r['puskesmas'][1]:,.1f}; mean minutes weighted by people, puskesmas {r['mean_pk']:.2f}"
    if "mean_rs" in r:
        s += f", hospital {r['mean_rs']:.2f}"
    print(s)


def evaluate(layer, expression):
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    e = QgsExpression(expression)
    out = {}
    for f in layer.getFeatures():
        ctx.setFeature(f)
        out[f["kabupaten"]] = e.evaluate(ctx)
        assert not e.hasEvalError(), e.evalErrorString()
    return out


def main():
    c10.main()
    print("\n===== Chapter 11 =====")
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    pk, rs, roads = c2.load("puskesmas"), c2.load("hospitals"), c2.load("roads")
    rem, oth = c2.load("puskesmas_remote"), c2.load("puskesmas_other")
    fw = c10.raster(work / "friction_walk.tif", "friction_walk")
    fd = c10.raster(work / "friction_dry.tif", "friction_dry")

    # 1. the frictions: roads 25% slower and faster, walking 25% slower and faster
    c2.add_field(roads, "road_s_slow", '360 / (0.75 * "speed")', "double")
    c2.add_field(roads, "road_s_fast", '360 / (1.25 * "speed")', "double")
    roads = c2.load("roads")
    srt = c9.sorted_roads(roads, "road_s")
    order = [f["road_s"] for f in srt.getFeatures()]
    print(f"roads_sorted by road_s: {len(order)} roads; road_s_slow and road_s_fast in the same order: "
          f"{[f['road_s_slow'] for f in srt.getFeatures()] == sorted([f['road_s_slow'] for f in srt.getFeatures()], reverse=True)}, "
          f"{[f['road_s_fast'] for f in srt.getFeatures()] == sorted([f['road_s_fast'] for f in srt.getFeatures()], reverse=True)}")
    fr = {"base": fd}
    fr["road_slow"] = c9.burn_roads(work, "friction_road_slow", fw, srt, "road_s_slow")
    fr["road_fast"] = c9.burn_roads(work, "friction_road_fast", fw, srt, "road_s_fast")
    ws = c8.calc(work, "friction_walk_slow", '"friction_walk@1" / 0.75', [fw])
    wf = c8.calc(work, "friction_walk_fast", '"friction_walk@1" / 1.25', [fw])
    fr["walk_slow"] = c9.burn_roads(work, "friction_dry_walk_slow", ws, srt, "road_s")
    fr["walk_fast"] = c9.burn_roads(work, "friction_dry_walk_fast", wf, srt, "road_s")
    d, _ = rb.read(fd.source())
    w, _ = rb.read(fw.source())
    road = np.isfinite(d) & (np.abs(d - w) > 1e-6)
    for k in ("road_slow", "road_fast", "walk_slow", "walk_fast"):
        a, _ = rb.read(fr[k].source())
        ok = np.isfinite(d)
        ratio_road, ratio_off = a[road] / d[road], a[ok & ~road] / d[ok & ~road]
        print(f"  friction_{k}: cells with a value {int(np.isfinite(a).sum())} (base {int(ok.sum())}); against friction_dry, "
              f"road cells x {np.median(ratio_road):.4f} (min {ratio_road.min():.4f}, max {ratio_road.max():.4f}), "
              f"other cells x {np.median(ratio_off):.4f} (min {ratio_off.min():.4f}, max {ratio_off.max():.4f})")

    # 2. the scenarios
    res = {}
    print("Dry season, people on the population grid:")
    for k in ("base", "road_slow", "road_fast", "walk_slow", "walk_fast"):
        res[k] = people_beyond(work, k, fr[k], rem, oth, rs, pop)
        report(k, res[k], res.get("base"))
    # every facility on its road node
    pn, rn = c2.load("puskesmas_net"), c2.load("hospitals_net")
    moved = [pk_.geometry().distance(pn_.geometry()) for pk_, pn_ in zip(sorted(pk.getFeatures(), key=lambda f: f["kode"]),
                                                                       sorted(pn.getFeatures(), key=lambda f: f["kode"]))]
    movedh = [a.geometry().distance(b.geometry()) for a, b in zip(sorted(rs.getFeatures(), key=lambda f: f["kode"]),
                                                                    sorted(rn.getFeatures(), key=lambda f: f["kode"]))]
    print(f"  puskesmas_net against puskesmas: moved median {np.median(moved):.0f} m, max {max(moved):.0f} m, over 500 m {sum(m > 500 for m in moved)}; "
          f"hospitals_net: median {np.median(movedh):.0f} m, max {max(movedh):.0f} m")
    remn = c2.save(c2.run("native:extractbyexpression", INPUT=pn, EXPRESSION=c10.REMOTE), "puskesmas_net_remote")
    othn = c2.save(c2.run("native:extractbyexpression", INPUT=pn, EXPRESSION=c10.OTHER), "puskesmas_net_other")
    res["on_road"] = people_beyond(work, "on_road", fd, remn, othn, rn, pop)
    report(f"on the road node (puskesmas_net {remn.featureCount()} + {othn.featureCount()}, hospitals_net {rn.featureCount()})", res["on_road"], res["base"])
    # the 21 puskesmas placed from a desa or kecamatan left out
    rems = c2.save(c2.run("native:extractbyexpression", INPUT=rem, EXPRESSION=STRONG), "puskesmas_remote_strong")
    oths = c2.save(c2.run("native:extractbyexpression", INPUT=oth, EXPRESSION=STRONG), "puskesmas_other_strong")
    res["strong"] = people_beyond(work, "strong", fd, rems, oths, None, pop)
    report(f"without the desa and kecamatan points (remote {rems.featureCount()}, other {oths.featureCount()})", res["strong"], res["base"])

    # 3. GHSL in place of WorldPop, base scenario
    gh = c10.raster(c2.DATA / "sumba_ghsl_2025.tif", "sumba_ghsl_2025")
    ga, ggt = rb.read(gh.source())
    kab = c2.load("kabupaten")
    zk = c10.zonal(kab, gh, "gh_")
    print(f"GHSL: {gh.width()} x {gh.height()} cells, CRS {gh.crs().authid() or gh.crs().description()}; grid total {np.nansum(ga):,.1f}; "
          f"inside the kabupaten {sum(f['gh_sum'] for f in zk.getFeatures()):,.1f}")
    e = gh.extent()
    for name in ("over_puskesmas_base_grown", "over_hospital_base_grown"):
        out = work / f"{name}_ghsl.tif"
        processing.run("gdal:warpreproject", {"INPUT": str(work / f"{name}.tif"), "TARGET_CRS": gh.crs(), "RESAMPLING": 0,
                                              "TARGET_RESOLUTION": gh.rasterUnitsPerPixelX(),
                                              "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()}",
                                              "TARGET_EXTENT_CRS": gh.crs(), "OUTPUT": str(out)})
        t, tgt = rb.read(out)
        assert t.shape == ga.shape and np.allclose(tgt, ggt), (t.shape, tgt, ggt)
        has = np.isfinite(t)
        print(f"  GHSL, {name}: beyond {np.nansum(ga[has & (t > 0)]):,.1f} ({np.nansum(ga[has & (t > 0)]) / np.nansum(ga):.2%}); no time {np.nansum(ga[~has]):,.1f}")

    # 4. the same totals three ways: people beyond 2 hours of a hospital, rainy season, by kabupaten
    dpop = c2.load("desa_population")
    z = dpop
    for key, prefix in (("over_puskesmas", "out_pk_"), ("over_puskesmas_wet", "out_pk_wet_"), ("over_hospital", "out_rs_"),
                        ("over_hospital_wet", "out_rs_wet_")):
        z = c10.zonal(z, c10.raster(work / f"people_{key}.tif"), prefix)
    dr = c2.save(z, "desa_reach")
    c2.P.addMapLayer(dr)
    kab = c2.load("kabupaten")
    c2.P.addMapLayer(kab)
    zk = c10.zonal(kab, c10.raster(work / "people_over_hospital_wet.tif"), "out_rs_wet_")
    zonal = {f["kabupaten"]: f["out_rs_wet_sum"] for f in zk.getFeatures()}
    agg = evaluate(kab, "aggregate('desa_reach', 'sum', \"out_rs_wet_sum\", filter:=\"kab_kemendagri\" = attribute(@parent, 'kab_kemendagri'))")
    cnt = evaluate(kab, "aggregate('desa_reach', 'count', \"fid\", filter:=\"kab_kemendagri\" = attribute(@parent, 'kab_kemendagri'))")
    ovc = evaluate(kab, "array_sum(overlay_contains('desa_reach', \"out_rs_wet_sum\"))")
    ovcn = evaluate(kab, "array_length(overlay_contains('desa_reach', \"fid\"))")
    ovi = evaluate(kab, "array_sum(overlay_intersects('desa_reach', \"out_rs_wet_sum\"))")
    ovin = evaluate(kab, "array_length(overlay_intersects('desa_reach', \"fid\"))")
    q = ("SELECT k.kabupaten, sum(d.out_rs_wet_sum) AS out_rs_wet, count(*) AS n FROM kabupaten k "
         "JOIN desa_reach d ON d.kab_kemendagri = k.kab_kemendagri GROUP BY k.kabupaten")
    vl = QgsVectorLayer(f"?query={q}", "virtual_layer", "virtual")
    assert vl.isValid(), vl.dataProvider().error().message()
    virt = {f["kabupaten"]: (f["out_rs_wet"], f["n"]) for f in vl.getFeatures()}
    q2 = ("SELECT k.kabupaten, sum(d.out_rs_wet_sum) AS out_rs_wet, count(*) AS n FROM kabupaten k "
          "JOIN desa_reach d ON ST_Contains(k.geometry, ST_PointOnSurface(d.geometry)) GROUP BY k.kabupaten")
    vl2 = QgsVectorLayer(f"?query={q2}", "virtual_layer_2", "virtual")
    assert vl2.isValid(), vl2.dataProvider().error().message()
    virt2 = {f["kabupaten"]: (f["out_rs_wet"], f["n"]) for f in vl2.getFeatures()}
    print("People beyond 2 hours of a hospital, rainy season, by kabupaten: zonal / aggregate (desa) / overlay_contains (desa) / "
          "overlay_intersects (desa) / virtual by code (desa) / virtual by point on surface (desa)")
    for k in sorted(zonal):
        print(f"  {k}: {zonal[k]:,.2f} / {agg[k]:,.2f} ({cnt[k]}) / {ovc[k]:,.2f} ({ovcn[k]}) / {ovi[k]:,.2f} ({ovin[k]}) / "
              f"{virt[k][0]:,.2f} ({virt[k][1]}) / {virt2[k][0]:,.2f} ({virt2[k][1]})")
    tot = lambda m, i=None: sum((v[i] if i is not None else v) for v in m.values())  # noqa: E731
    print(f"  Sumba: {tot(zonal):,.2f} / {tot(agg):,.2f} ({tot(cnt)}) / {tot(ovc):,.2f} ({tot(ovcn)}) / {tot(ovi):,.2f} ({tot(ovin)}) / "
          f"{tot(virt, 0):,.2f} ({tot(virt, 1)}) / {tot(virt2, 0):,.2f} ({tot(virt2, 1)})")
    print(f"  largest difference from zonal, by kabupaten: aggregate {max(abs(agg[k] - zonal[k]) for k in zonal):.6f}; "
          f"overlay_contains {max(abs(ovc[k] - zonal[k]) for k in zonal):.6f}; virtual {max(abs(virt[k][0] - zonal[k]) for k in zonal):.6f}; "
          f"virtual by point {max(abs(virt2[k][0] - zonal[k]) for k in zonal):.6f}")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

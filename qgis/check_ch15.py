"""Measure what Chapter 15 says: what is lost when one puskesmas, or one bridge, is lost.

  python-qgis.bat qgis/check_ch15.py

Starts where Chapter 14 ends (qgis/check_ch14.py, which runs the chapters before it, in the same temporary folder).
1. The loss model (qgis/model_ch15.py) for every puskesmas, with Iterate over this layer, dry and rainy season; the
   people beyond the limit after each loss, and (from each run's output raster) the people with no time at all.
2. Checks: the model with a lost point that is no puskesmas gives Chapter 10's counts and raster; the worst loss by
   hand (Extract by expression, r.cost, Raster calculator, as Chapter 10) gives the model's count; with and without
   Fill NoData cells.
3. The worst loss of each season in full: r.cost from all puskesmas, then from all but it, with the Cost allocation
   map; who must switch, where they go, their trip before and after, the people-weighted trip of the island, people
   cut off from every puskesmas, and the people of each puskesmas against 1:30,000 (Permenkes 19/2024 Pasal 10(3));
   Raster layer zonal statistics against numpy, and the people per puskesmas adding up to the island.
4. Rainy season: each bridge on a trunk, primary or secondary road closed in turn (Chapter 9's barrier, a 150 m
   circle written as 1), Chapter 10 run again; the people beyond the limit and with no time. The worst bridge in
   full, as the worst puskesmas: r.cost from all 60 puskesmas with the Cost allocation map, who switches, minutes
   added, where they go.
5. A normal day against a disrupted one, as the chapter compares them: by kecamatan, the trip weighted by people and
   the people beyond the limit (Raster calculator, Zonal statistics, Field calculator, as Chapter 10 section 7), before
   and after each loss; the people of each puskesmas before and after joined by `kode`, and Bar plot (Processing >
   Plots, plotly) of both.
"""
import shutil
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch14 as c14  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c13, c10, c9, c8, c2, c3 = c14.c13, c14.c10, c14.c9, c14.c8, c14.c2, c14.c3
from qgis.core import (QgsProcessingContext, QgsProcessingFeedback,  # noqa: E402
                       QgsProcessingOutputLayerDefinition)
import processing  # noqa: E402
from model_ch15 import OVER, RESULT, build_model  # noqa: E402

RATIO = 30000            # Permenkes 19/2024 Pasal 10(3), ledger L17
MAIN_ROADS = "\"crossing\" = 'bridge' AND \"highway\" IN ('trunk', 'primary', 'secondary')"


def grown_4326(work, name, src, pop):
    """r.grow 2.5 cells and Warp onto the population grid (Chapter 10, sections 3 and 4), as an array."""
    c3.grass("grass:r.grow", input=str(src), radius=2.5, metric=0, output=str(work / f"{name}_grown.tif"))
    c10.warp(work, work / f"{name}_grown.tif", pop)
    return rb.read(work / f"{name}_grown_4326.tif")[0]


def counts(P, W):
    """People beyond the limit, within, with no time, on the population grid."""
    return P[W > 0].sum(), P[W <= 0].sum(), P[np.isnan(W)].sum()


def iterate_loss(work, m, friction, t_remote, t_other, pop, tag):
    from processing.gui.AlgorithmExecutor import executeIterating
    files = []
    for grp, same, t_o, lim, lim_o in (("remote", "puskesmas_remote", t_other, 7200, 3600),
                                        ("other", "puskesmas_other", t_remote, 3600, 7200)):
        lyr = c2.load(same)
        params = {"lost_puskesmas": lyr, "puskesmas_of_its_class": lyr, "friction": friction, "limit_of_its_class_seconds": lim, "time_to_the_other_class": t_o, "limit_of_the_other_class_seconds": lim_o,
                  "population": pop, OVER: QgsProcessingOutputLayerDefinition(str(work / f"over_{tag}_{grp}.tif")),
                  RESULT: QgsProcessingOutputLayerDefinition(str(work / f"result_{tag}_{grp}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(c2.P)
        assert executeIterating(m, params, "lost_puskesmas", ctx, QgsProcessingFeedback())
        got = sorted(work.glob(f"result_{tag}_{grp}_*.gpkg"))
        assert len(got) == lyr.featureCount(), (len(got), lyr.featureCount())
        files += got
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in files], CRS="EPSG:9490")
    return c2.save(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), tag)


def by_hand(work, name, friction, kode, cls, t_remote, t_other):
    """One loss as Chapter 10, section 2: the class without it, r.cost, the Raster calculator."""
    same = c2.load("puskesmas_remote" if cls == "remote" else "puskesmas_other")
    left = c2.run("native:extractbyexpression", INPUT=same, EXPRESSION=f'"kode" <> {kode!r}')
    t_left = c8.rcost(work, f"time_left_{name}", friction, left)
    if cls == "remote":
        expr, lyrs = f'min("{t_other.name()}@1" - 3600, "time_left_{name}@1" - 7200)', [t_other, t_left]
    else:
        expr, lyrs = f'min("time_left_{name}@1" - 3600, "{t_remote.name()}@1" - 7200)', [t_left, t_remote]
    c8.calc(work, f"over_hand_{name}", expr, lyrs)
    return work / f"over_hand_{name}.tif", left.featureCount()


def allocation(work, name, friction, points, pop):
    """r.cost with its Cost allocation map; both grown and warped onto the population grid."""
    c3.grass("grass:r.cost", input=friction, start_points=points, **{"-k": True, "-n": True},
             output=str(work / f"time_{name}.tif"), nearest=str(work / f"alloc_{name}.tif"))
    T = grown_4326(work, f"time_{name}", work / f"time_{name}.tif", pop)
    A = grown_4326(work, f"alloc_{name}", work / f"alloc_{name}.tif", pop)
    return T, A


def sample_alloc(alloc_path, layer):
    """The value of the allocation map under each puskesmas, by kode; and how many equal the layer's fid."""
    a9, gt = rb.read(alloc_path)
    got = {}
    for f in layer.getFeatures():
        p = f.geometry().asPoint()
        got[f["kode"]] = int(a9[rb.cell_of(gt, p.x(), p.y())])
    same = sum(1 for f in layer.getFeatures() if got[f["kode"]] == f["fid"])
    return got, same


def write_like(path, array, template):
    """An array on the population grid as a GeoTIFF: what the Raster calculator writes in the chapter."""
    from osgeo import gdal
    t = gdal.Open(str(template))
    ds = gdal.GetDriverByName("GTiff").Create(str(path), array.shape[1], array.shape[0], 1, gdal.GDT_Float32)
    ds.SetGeoTransform(t.GetGeoTransform())
    ds.SetProjection(t.GetProjection())
    ds.GetRasterBand(1).WriteArray(array.astype("float32"))
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds = None
    return c10.raster(path)


def by_kecamatan(work, pop, P, name, states):
    """By kecamatan, for each state (label -> (time in seconds, over) on the population grid): the trip weighted by
    people (people x minutes summed, over the people, as Chapter 10 section 7) and the people beyond the limit."""
    z = c10.zonal(c2.load("kecamatan"), pop, "pop_")
    for lbl, (T, W) in states.items():
        z = c10.zonal(z, write_like(work / f"px_{name}_{lbl}.tif", np.where(np.isnan(T), 0, P * T / 60), pop.source()), f"pt{lbl}_")
        z = c10.zonal(z, write_like(work / f"pb_{name}_{lbl}.tif", np.where(W > 0, P, 0), pop.source()), f"pb{lbl}_")
    rows = {}
    for f in z.getFeatures():
        p = f["pop_sum"] or 0
        rows[f["kec_kemendagri"]] = (f["kecamatan"], f["kabupaten"], p,
                                     {lbl: ((f[f"pt{lbl}_sum"] or 0) / p if p else 0.0, f[f"pb{lbl}_sum"] or 0.0) for lbl in states})
    return rows


def compare(rows, label, a="0", b="1"):
    """The kecamatan that change between two states, and how many do not."""
    ch = []
    for k, (kec, kab, p, st) in rows.items():
        (t0, b0), (t1, b1) = st[a], st[b]
        if abs(t1 - t0) >= 0.05 or abs(b1 - b0) >= 0.05:
            ch.append((b1 - b0, t1 - t0, kec, kab, p, t0, t1, b0, b1))
    ch.sort(key=lambda r: (-r[0], -r[1]))
    print(f"  by kecamatan, {label}: {len(ch)} of {len(rows)} change (trip by 0.05 min or more, or people beyond by 0.05 or "
          f"more); beyond summed {sum(r[3][a][1] for r in rows.values()):,.1f} -> {sum(r[3][b][1] for r in rows.values()):,.1f}")
    for r in ch:
        print(f"    {r[2]} ({r[3]}; {r[4]:,.0f} people): trip {r[5]:.1f} -> {r[6]:.1f} min; beyond {r[7]:,.1f} -> {r[8]:,.1f}")
    return ch


def bar_plot(work, layer, field, name):
    """Processing > Plots > Bar plot of `field` by a unique label (`nama` is TANARARA twice, ledger L49, and plotly
    stacks bars of one name), after Order by expression on it, largest first."""
    lab = c2.run("native:fieldcalculator", INPUT=layer, FIELD_NAME="label", FIELD_TYPE=2, FIELD_LENGTH=60, FIELD_PRECISION=0,
                 FORMULA='"nama" || \' (\' || "kabupaten" || \')\'')
    srt = c2.run("native:orderbyexpression", INPUT=lab, EXPRESSION=f'"{field}"', ASCENDING=False, NULLS_FIRST=False)
    out = work / f"{name}.html"
    processing.run("qgis:barplot", {"INPUT": srt, "NAME_FIELD": "label", "VALUE_FIELD": field, "TITLE": "",
                                    "XAXIS_TITLE": "Puskesmas", "YAXIS_TITLE": "People", "OUTPUT": str(out)})
    labels = [f["label"] for f in srt.getFeatures()]
    first = [(f["label"], round(f[field] or 0, 1)) for f in srt.getFeatures()][:4]
    print(f"  Bar plot {out.name}: {srt.featureCount()} bars, labels unique {len(set(labels))} (nama unique "
          f"{len({f['nama'] for f in srt.getFeatures()})}), {out.stat().st_size / 1e6:.1f} MB (plotly inline), first {first}")
    return out


def people_table(work, pts, alloc_name, name):
    """The chapter's route: Sample raster values, Raster layer zonal statistics, zone as an integer, Join by field."""
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    tab = processing.run("native:rasterlayerzonalstats", {"INPUT": pop, "BAND": 1, "ZONES": c10.raster(work / f"{alloc_name}_grown_4326.tif"),
                         "ZONES_BAND": 1, "REF_LAYER": 0, "OUTPUT_TABLE": "TEMPORARY_OUTPUT"})["OUTPUT_TABLE"]
    sm = c2.run("native:rastersampling", INPUT=pts, RASTERCOPY=c10.raster(work / f"{alloc_name}.tif"), COLUMN_PREFIX="zone_")
    tab2 = c2.run("native:fieldcalculator", INPUT=tab, FIELD_NAME="zone_id", FIELD_TYPE=1, FIELD_LENGTH=4, FIELD_PRECISION=0, FORMULA='"zone"')
    jn = c2.run("native:joinattributestable", INPUT=sm, FIELD="zone_1", INPUT_2=tab2, FIELD_2="zone_id",
                FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    return c2.save(jn, name)


def gain_table(before, after, name):
    """Join the people after a loss to the people before, by kode; gain = after - before (0 for the one lost)."""
    jn = c2.run("native:joinattributestable", INPUT=before, FIELD="kode", INPUT_2=after, FIELD_2="kode",
                FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="after_")
    g = c2.run("native:fieldcalculator", INPUT=jn, FIELD_NAME="gain", FIELD_TYPE=0, FIELD_LENGTH=12, FIELD_PRECISION=1,
               FORMULA='coalesce("after_sum", 0) - coalesce("sum", 0)')
    return c2.save(g, name)


def changed_area(after, before, label):
    """On the 100 m grid: the cells with a time whose trip gets longer by more than 0.05 min (3 s), the cells that get
    shorter, as a share of all the cells with a time before."""
    t1, t0 = rb.read(after)[0], rb.read(before)[0]
    land = ~np.isnan(t0)
    d = (t1 - t0) / 60
    ch = land & ~np.isnan(t1) & (d > 0.05)
    print(f"  {label}: trip longer in {int(ch.sum())} of {int(land.sum())} cells with a time ({ch.sum() / 100:,.1f} of "
          f"{land.sum() / 100:,.1f} km2, {100 * ch.sum() / land.sum():.2f}%); shorter in {int((land & (d < -0.01)).sum())}; "
          f"elsewhere exactly the same in {int((land & (t1 == t0)).sum())}, within 3 s in "
          f"{int((land & ~ch & (t1 != t0) & ~np.isnan(t1)).sum())}, no time after in {int((land & np.isnan(t1)).sum())}")


def zone_change(before, cat0, after, cat1, label):
    """On the 100 m Cost allocation maps: the cells whose nearest puskesmas changes, and whose zones change at all.
    cat0 and cat1 give the value of each map at each puskesmas, by kode (sample_alloc)."""
    a0, a1 = rb.read(before)[0], rb.read(after)[0]
    names = sorted(cat0)
    def by_kode(a, cat):
        out = np.full(a.shape, -1, dtype="int32")
        for i, k in enumerate(names):
            if k in cat:
                out[a == cat[k]] = i
        return out
    k0, k1 = by_kode(a0, cat0), by_kode(a1, cat1)
    land = ~np.isnan(a0)
    ch = land & (k0 != k1)
    touched = sorted({names[i] for i in np.unique(np.concatenate([k0[ch], k1[ch]])) if i >= 0})
    print(f"  {label}: nearest puskesmas changes in {int(ch.sum())} cells ({ch.sum() / 100:,.1f} km2); zones that change "
          f"{len(touched)} {touched}; the other {len(names) - len(touched)} the same cell for cell")


def zones(P, A):
    cats = np.unique(A[~np.isnan(A)]).astype(int)
    return {int(c): float(P[A == c].sum()) for c in cats}, float(P[np.isnan(A)].sum())


def weighted(P, T, mask=None):
    ok = ~np.isnan(T) if mask is None else (~np.isnan(T) & mask)
    return float((P[ok] * T[ok]).sum() / P[ok].sum() / 60), float(P[ok].sum())


def in_full(work, season, spec, kode, info, pk, pop, P, done, over_after=None):
    """One loss in full: r.cost from all puskesmas, then from all but it, each with its Cost allocation map."""
    fname, sfx, base = spec
    fr = c10.raster(work / f"{fname}.tif", fname)
    name = info[kode][0]

    sample = sample_alloc
    tag = f"{season}_{kode}"
    print(f"\n{season}: {name} (kode {kode}; {info[kode][3]}) lost, in full")
    if season not in done:
        T0, A0 = allocation(work, f"all_{season}", fr, pk, pop)
        # which value of the allocation map is which puskesmas: sampled at each puskesmas
        cat, same = sample(work / f"alloc_all_{season}.tif", pk)
        print(f"  allocation value at each puskesmas = its fid in {same} of {len(cat)}; values {min(cat.values())} to {max(cat.values())}")
        z0, nz0 = zones(P, A0)
        t0_10 = rb.read(work / f"time_puskesmas{sfx}.tif")[0]
        t0_15 = rb.read(work / f"time_all_{season}.tif")[0]
        print(f"  time from all puskesmas equal to Chapter 9's time_puskesmas{sfx} in "
              f"{int(((t0_10 == t0_15) | (np.isnan(t0_10) & np.isnan(t0_15))).sum())} of {t0_10.size} cells")
        # Raster layer zonal statistics, as the chapter does it
        tab = processing.run("native:rasterlayerzonalstats", {"INPUT": pop, "BAND": 1, "ZONES": c10.raster(work / f"alloc_all_{season}_grown_4326.tif"),
                             "ZONES_BAND": 1, "REF_LAYER": 0, "OUTPUT_TABLE": "TEMPORARY_OUTPUT"})["OUTPUT_TABLE"]
        zt = {int(f["zone"]): f["sum"] for f in tab.getFeatures()}
        # the chapter's route: Sample raster values, the zone as an integer, Join attributes by field value
        sm = c2.run("native:rastersampling", INPUT=pk, RASTERCOPY=c10.raster(work / f"alloc_all_{season}.tif"), COLUMN_PREFIX="zone_")
        direct = c2.run("native:joinattributestable", INPUT=sm, FIELD="zone_1", INPUT_2=tab, FIELD_2="zone",
                        FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
        tab2 = c2.run("native:fieldcalculator", INPUT=tab, FIELD_NAME="zone_id", FIELD_TYPE=1, FIELD_LENGTH=4, FIELD_PRECISION=0, FORMULA='"zone"')
        jn = c2.run("native:joinattributestable", INPUT=sm, FIELD="zone_1", INPUT_2=tab2, FIELD_2="zone_id",
                    FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
        def matched(lyr):
            return sum(1 for f in lyr.getFeatures() if f["sum"] not in (None, "") and str(f["sum"]) != "NULL")
        print(f"  join on zone (types {tab.fields().field('zone').typeName()} / {sm.fields().field('zone_1').typeName()}): "
              f"{matched(direct)} of {direct.featureCount()} matched; on zone_id (integer): {matched(jn)}; total "
              f"{sum(f['sum'] for f in jn.getFeatures() if f['sum']):,.1f}")
        print(f"  Raster layer zonal statistics: {len(zt)} zones, fields {tab.fields().names()}; largest difference to numpy "
              f"{max(abs(zt[k] - z0[k]) for k in z0):.4f}; people with no puskesmas {nz0:,.1f}; zones + none {sum(z0.values()) + nz0:,.1f} "
              f"(grid {P.sum():,.1f})")
        name_of = {int(v): f"{info[k][0]} ({info[k][2]})" for k, v in cat.items()}
        ranked = sorted(((v, name_of[k], k) for k, v in z0.items()), reverse=True)
        print(f"  people per puskesmas: most {[(n, round(v)) for v, n, _ in ranked[:6]]}; fewest {[(n, round(v)) for v, n, _ in ranked[-3:]]}; "
              f"median {np.median(list(z0.values())):,.0f}; above {RATIO:,}: {sum(1 for v in z0.values() if v > RATIO)}")
        wm, wp = weighted(P, T0)
        print(f"  island, trip to the nearest puskesmas weighted by people: {wm:.2f} min ({wp:,.1f} people with a time)")
        # a normal day: the people of each puskesmas as a layer, its Bar plot, and the kecamatan
        before = c2.save(jn, f"puskesmas_people_{season}")
        bar_plot(work, before, "sum", f"people_{season}")
        W0 = rb.read(work / f"over_base_{season}_grown_4326.tif")[0]
        rows = by_kecamatan(work, pop, P, f"normal_{season}", {"0": (T0, W0)})
        tr = sorted(((st["0"][0], kec, p) for kec, kab, p, st in rows.values()), reverse=True)
        bb = sorted(((st["0"][1], kec, p) for kec, kab, p, st in rows.values()), reverse=True)
        print(f"  normal day by kecamatan: longest trip {[(k, round(t, 1)) for t, k, _ in tr[:4]]}; shortest {[(k, round(t, 1)) for t, k, _ in tr[-2:]]}; "
              f"most beyond {[(k, round(b, 1)) for b, k, _ in bb[:4]]}; kecamatan with no one beyond {sum(1 for b, *_ in bb if b < 0.05)}")
        done[season] = (T0, A0, z0, nz0, cat, name_of, before, W0)
    T0, A0, z0, nz0, cat, name_of, before, W0 = done[season]
    # the puskesmas left, saved as their own layer (as the chapter does): its fid numbers them 1 to 59
    left = c2.save(c2.run("native:extractbyexpression", INPUT=pk, EXPRESSION=f'"kode" <> {kode!r}'), f"puskesmas_left_{tag}")
    T1, A1 = allocation(work, f"left_{tag}", fr, left, pop)
    cat1, same1 = sample(work / f"alloc_left_{tag}.tif", left)
    print(f"  after: allocation value at each puskesmas left = its fid in puskesmas_left in {same1} of {len(cat1)}")
    zone_change(work / f"alloc_all_{season}.tif", cat, work / f"alloc_left_{tag}.tif", cat1, f"{name} lost ({season})")
    lost = int(cat[kode])
    z1raw, nz1 = zones(P, A1)
    z1 = {int(cat[k]): z1raw.get(v, 0.0) for k, v in cat1.items()}       # renumbered as before the loss
    print(f"  people per puskesmas add up after: {sum(z1.values()) + nz1:,.1f}; no puskesmas before {nz0:,.1f}, after {nz1:,.1f}")
    sw = z0[lost]
    mask = A0 == lost
    mb, _ = weighted(P, T0, mask)
    ma, pa = weighted(P, T1, mask)
    cut = float(P[mask & np.isnan(T1)].sum())
    print(f"  must switch: {sw:,.1f} people (its zone); their trip weighted by people {mb:.1f} min before, {ma:.1f} after "
          f"({pa:,.1f} of them with a time; cut off from every puskesmas {cut:,.1f})")
    for lbl, lo in (("30", 1800), ("60", 3600), ("120", 7200)):
        print(f"    of them past {lbl} min: before {P[mask & (T0 > lo)].sum():,.1f}, after {P[mask & (T1 > lo)].sum():,.1f}")
    wm, wp = weighted(P, T1)
    print(f"  island, trip weighted by people after: {wm:.2f} min ({wp:,.1f} people with a time)")
    changed_area(work / f"time_left_{tag}.tif", work / f"time_all_{season}.tif", f"{name} lost ({season})")
    gain = sorted(((z1.get(k, 0) - z0.get(k, 0), name_of.get(k, k), z0.get(k, 0), z1.get(k, 0)) for k in z0 if k != lost), reverse=True)
    print(f"  where they go: {[(n, round(g, 1), round(b), round(a)) for g, n, b, a in gain if g > 0.05]}; gains add up to "
          f"{sum(g for g, *_ in gain):,.1f}")
    over1 = sorted(((v, name_of[k]) for k, v in z1.items() if v > RATIO), reverse=True)
    print(f"  above {RATIO:,} after: {len(over1)} {[(n, round(v)) for v, n in over1[:6]]}")
    # the chapter's tables after the loss: people of each puskesmas left, joined to before by kode, and the gain
    after = people_table(work, left, f"alloc_left_{tag}", f"puskesmas_people_{tag}")
    g = gain_table(before, after, f"puskesmas_gain_{tag}")
    gq = {f["kode"]: f["gain"] for f in g.getFeatures()}
    gn = {k: (z1.get(int(cat[k]), 0) - z0[int(cat[k])]) for k in cat}
    print(f"  gain table: {g.featureCount()} rows; largest difference to numpy {max(abs(gq[k] - gn[k]) for k in cat):.2f}; "
          f"gains > 0.05: {sum(1 for v in gq.values() if v > 0.05)}; gain of the lost one {gq[kode]:,.1f}")
    bar_plot(work, c2.run("native:extractbyexpression", INPUT=g, EXPRESSION='abs("gain") >= 0.5'), "gain", f"gain_{tag}")
    W1 = rb.read(over_after)[0] if over_after else W0
    compare(by_kecamatan(work, pop, P, tag, {"0": (T0, W0), "1": (T1, W1)}), f"{name} lost ({season})")


def bridges(work, P, pop, part=0, parts=1):
    """Rainy season: each bridge on a main road closed in turn; Chapter 10 again on each friction."""
    print("\nrainy: one bridge lost at a time")
    t1 = time.time()
    xr = c2.load("river_crossings")
    bridges = c2.run("native:extractbyexpression", INPUT=xr, EXPRESSION=MAIN_ROADS)
    print(f"  bridges on trunk, primary, secondary roads: {bridges.featureCount()}")
    wetroads = c10.raster(work / "friction_wetroads.tif", "friction_wetroads")
    pr, po = c2.load("puskesmas_remote"), c2.load("puskesmas_other")
    base = counts(P, grown_4326(work, "over_bridge_base", work / "over_puskesmas_wet.tif", pop))
    out = []
    for i, f in enumerate(bridges.getFeatures()):
        if i % parts != part:
            continue
        one = c2.run("native:extractbyexpression", INPUT=bridges, EXPRESSION=f'"fid" = {f["fid"]}')
        buf = c2.run("native:buffer", INPUT=one, DISTANCE=150, SEGMENTS=8, END_CAP_STYLE=0, JOIN_STYLE=0, MITER_LIMIT=2, DISSOLVE=False)
        shutil.copy(work / "barrier.tif", work / "barrier_bridge.tif")
        processing.run("gdal:rasterize_over_fixed_value", {"INPUT": buf, "INPUT_RASTER": str(work / "barrier_bridge.tif"),
                                                           "BURN": 1, "ADD": False, "EXTRA": "-at"})
        bb = c10.raster(work / "barrier_bridge.tif", "barrier_bridge")
        fb = c8.calc(work, "friction_bridge", '"friction_wetroads@1" / ("barrier_bridge@1" = 0)', [wetroads, bb])
        tr = c8.rcost(work, "time_remote_bridge", fb, pr)
        to = c8.rcost(work, "time_other_bridge", fb, po)
        c8.calc(work, "over_bridge", 'min("time_other_bridge@1" - 3600, "time_remote_bridge@1" - 7200)', [to, tr])
        W = grown_4326(work, "over_bridge", work / "over_bridge.tif", pop)
        b, w, n = counts(P, W)
        out.append((b - base[0], n - base[2], f["fid"], f["highway"], f["name"], f["river_name"], f["osm_id"]))
        print(f"    BRIDGE fid {f['fid']}: beyond +{b - base[0]:,.1f}, no time +{n - base[2]:,.1f} ({f['highway']}, "
              f"{f['name']!r}, river {f['river_name']!r})", flush=True)
    out.sort(key=lambda r: -(r[0] + r[1]))
    print(f"  {len(out)} bridges in {time.time() - t1:.0f} s; base beyond {base[0]:,.1f}, no time {base[2]:,.1f}; "
          f"bridges that change either by more than 0.05: {sum(1 for r in out if r[0] > 0.05 or r[1] > 0.05)}")
    for r in out[:8]:
        print(f"    beyond +{r[0]:,.1f}, no time +{r[1]:,.1f}: fid {r[2]} {r[3]} {r[4]!r} over {r[5]!r} (osm way {r[6]})")
    if parts == 1 and out:
        bridge_detail(work, P, pop, out[0][2])
    return out


def bridge_detail(work, P, pop, fid):
    """The worst bridge again, by hand as the chapter does it, and where its people are."""
    xr = c2.load("river_crossings")
    one = c2.run("native:extractbyexpression", INPUT=xr, EXPRESSION=f'"fid" = {fid}')
    f = next(one.getFeatures())
    buf = c2.run("native:buffer", INPUT=one, DISTANCE=150, SEGMENTS=8, END_CAP_STYLE=0, JOIN_STYLE=0, MITER_LIMIT=2, DISSOLVE=False)
    shutil.copy(work / "barrier.tif", work / "barrier_bridge.tif")
    before, _ = rb.read(work / "barrier_bridge.tif")
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": buf, "INPUT_RASTER": str(work / "barrier_bridge.tif"),
                                                       "BURN": 1, "ADD": False, "EXTRA": "-at"})
    after, _ = rb.read(work / "barrier_bridge.tif")
    print(f"\n  bridge fid {fid} ({f['highway']} {f['name']!r} over {f['river_name']!r}, osm way {f['osm_id']}): barrier cells "
          f"{int((before == 1).sum())} -> {int((after == 1).sum())}")
    wetroads = c10.raster(work / "friction_wetroads.tif", "friction_wetroads")
    fb = c8.calc(work, "friction_bridge", '"friction_wetroads@1" / ("barrier_bridge@1" = 0)',
                 [wetroads, c10.raster(work / "barrier_bridge.tif", "barrier_bridge")])
    tr = c8.rcost(work, "time_remote_bridge", fb, c2.load("puskesmas_remote"))
    to = c8.rcost(work, "time_other_bridge", fb, c2.load("puskesmas_other"))
    c8.calc(work, "over_bridge", 'min("time_other_bridge@1" - 3600, "time_remote_bridge@1" - 7200)', [to, tr])
    W1 = grown_4326(work, "over_bridge", work / "over_bridge.tif", pop)
    W0 = grown_4326(work, "over_bridge_base", work / "over_puskesmas_wet.tif", pop)
    b1, _, n1 = counts(P, W1)
    b0, _, n0 = counts(P, W0)
    print(f"  people beyond {b0:,.1f} -> {b1:,.1f} (+{b1 - b0:,.1f}); no time {n0:,.1f} -> {n1:,.1f}")
    # the people newly beyond, by kecamatan (Zonal statistics, as Chapter 10)
    newly = np.where((W1 > 0) & ~(W0 > 0), P, 0).astype("float32")
    path = work / "newly_beyond_bridge.tif"
    processing.run("gdal:translate", {"INPUT": str(work / "over_bridge_grown_4326.tif"), "OUTPUT": str(path)})
    from osgeo import gdal
    ds = gdal.Open(str(path), gdal.GA_Update)
    ds.GetRasterBand(1).WriteArray(newly)
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds = None
    z = c10.zonal(c2.load("kecamatan"), c10.raster(path, "newly"), "nb_")
    rows = sorted(((g["nb_sum"] or 0, g["kecamatan"], g["kabupaten"]) for g in z.getFeatures()), reverse=True)
    print(f"  newly beyond by kecamatan: {[(k, round(v, 1)) for v, k, _ in rows[:6] if v > 0.05]}; sum {sum(r[0] for r in rows):,.1f} "
          f"(grid {newly.sum():,.1f})")


def bridge_full(work, P, pop, pk, fid, done):
    """The worst bridge lost, in full (after bridge_detail, which leaves friction_bridge.tif): r.cost from all 60
    puskesmas with the Cost allocation map, against the rainy season's normal day."""
    T0, A0, z0, nz0, cat, name_of, before, W0 = done["rainy"]
    print(f"\nrainy: bridge fid {fid} lost, in full")
    fb = c10.raster(work / "friction_bridge.tif", "friction_bridge")
    T1, A1 = allocation(work, "bridge", fb, pk, pop)
    cat1, _ = sample_alloc(work / "alloc_bridge.tif", pk)
    print(f"  allocation value at each puskesmas the same as before the loss: {sum(1 for k in cat if cat1[k] == cat[k])} of {len(cat)}")
    zone_change(work / "alloc_all_rainy.tif", cat, work / "alloc_bridge.tif", cat1, f"bridge fid {fid} lost (rainy)")
    z1, nz1 = zones(P, A1)
    moved = ~np.isnan(A0) & ~np.isnan(A1) & (A0 != A1)
    mb, _ = weighted(P, T0, moved)
    ma, _ = weighted(P, T1, moved)
    print(f"  people whose nearest puskesmas changes: {P[moved].sum():,.1f}; their trip {mb:.1f} -> {ma:.1f} min; no puskesmas "
          f"{nz0:,.1f} -> {nz1:,.1f}; people per puskesmas add up after {sum(z1.values()) + nz1:,.1f}")
    longer = ~np.isnan(T0) & ~np.isnan(T1) & (T1 > T0 + 0.5)
    for lo in (0, 5, 15, 30, 60):
        print(f"    people whose trip gets longer by more than {lo} min: {P[longer & (T1 - T0 > lo * 60)].sum():,.1f}")
    wm0, _ = weighted(P, T0)
    wm1, _ = weighted(P, T1)
    print(f"  island, trip weighted by people: {wm0:.2f} -> {wm1:.2f} min")
    lose = sorted(((z1.get(k, 0) - v, name_of[k], v, z1.get(k, 0)) for k, v in z0.items() if abs(z1.get(k, 0) - v) > 0.05))
    print(f"  people per puskesmas that change (gain, name, before, after): {[(n, round(g, 1), round(b), round(a)) for g, n, b, a in lose]}")
    # the minutes added, as the chapter makes them (Raster calculator on the 100 m grid)
    c8.calc(work, "minutes_added_bridge", '("time_bridge@1" - "time_all_rainy@1") / 60',
            [c10.raster(work / "time_bridge.tif", "time_bridge"), c10.raster(work / "time_all_rainy.tif", "time_all_rainy")])
    m100 = rb.read(work / "minutes_added_bridge.tif")[0]
    changed_area(work / "time_bridge.tif", work / "time_all_rainy.tif", f"bridge fid {fid} lost (rainy)")
    print(f"  minutes_added_bridge: cells more than 0.5 min {int((m100 > 0.5).sum())}, largest {np.nanmax(m100):.1f} min; "
          f"cells less than -0.01 {int((m100 < -0.01).sum())}")
    after = people_table(work, pk, "alloc_bridge", "puskesmas_people_bridge")
    g = gain_table(before, after, "puskesmas_gain_bridge")
    bar_plot(work, c2.run("native:extractbyexpression", INPUT=g, EXPRESSION='abs("gain") >= 0.5'), "gain", "gain_bridge")
    W1 = rb.read(work / "over_bridge_grown_4326.tif")[0]
    compare(by_kecamatan(work, pop, P, "bridge", {"0": (T0, W0), "1": (T1, W1)}), f"bridge fid {fid} lost (rainy)")


def main():
    c14.main()
    print("\n===== Chapter 15 =====")
    t0 = time.time()
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    P = np.nan_to_num(rb.read(c2.DATA / "sumba_population_2025.tif")[0])
    print(f"people on the population grid {P.sum():,.1f}")
    m = build_model()
    m.toFile(str(work / "puskesmas_loss.model3"))
    print(f"model: {len(m.childAlgorithms())} steps {sorted(m.childAlgorithms())}; inputs "
          f"{[p.name() for p in m.parameterDefinitions() if not p.isDestination()]}; outputs "
          f"{[p.name() for p in m.parameterDefinitions() if p.isDestination()]}")
    pk = c2.load("puskesmas")
    info = {f["kode"]: (f["nama"], f["kecamatan"], f["kabupaten"], f["karakteristik_wilayah"], f.id()) for f in pk.getFeatures()}
    seasons = {"dry": ("friction_dry", "", 807.5), "rainy": ("friction_wet", "_wet", 4871.8)}
    worst = {}
    for season, (fname, sfx, base) in seasons.items():
        fr = c10.raster(work / f"{fname}.tif", fname)
        t_r = c10.raster(work / f"time_remote{sfx}.tif", f"time_remote{sfx}")
        t_o = c10.raster(work / f"time_other{sfx}.tif", f"time_other{sfx}")
        b0, w0, n0 = counts(P, grown_4326(work, f"over_base_{season}", work / f"over_puskesmas{sfx}.tif", pop))
        print(f"\n{season}: Chapter 10's over_puskesmas{sfx}: beyond {b0:,.1f}, within {w0:,.1f}, no time {n0:,.1f}")

        # CHECK: a lost point that is no puskesmas (the first pustu) leaves every puskesmas: Chapter 10 again
        one = c2.run("native:extractbyexpression", INPUT=c2.load("pustu_limit"), EXPRESSION='"osm_id" = 2264514255')
        same = c2.load("puskesmas_remote")
        for fill in (True, False):
            res, _ = c13.run_model(build_model(fill=fill), {
                "lost_puskesmas": one, "puskesmas_of_its_class": same, "friction": fr, "limit_of_its_class_seconds": 7200, "time_to_the_other_class": t_o, "limit_of_the_other_class_seconds": 3600,
                "population": pop, OVER: str(work / f"over_none_{season}_{fill}.tif"), RESULT: "TEMPORARY_OUTPUT"})
            a, _ = rb.read(work / f"over_none_{season}_{fill}.tif")
            b, _ = rb.read(work / f"over_puskesmas{sfx}.tif")
            same_cells = int(((a == b) | (np.isnan(a) & np.isnan(b))).sum())
            print(f"  CHECK nothing lost (Pustu Kawatu as the lost point), Fill NoData {fill}: beyond "
                  f"{res['CHILD_RESULTS']['stats']['SUM']:,.4f} (Chapter 10 {base:,.1f}); raster equal to over_puskesmas{sfx} "
                  f"in {same_cells} of {a.size} cells; value here, none there {int((~np.isnan(a) & np.isnan(b)).sum())}, "
                  f"none here, value there {int((np.isnan(a) & ~np.isnan(b)).sum())}")

        # every puskesmas lost in turn
        t1 = time.time()
        lay = iterate_loss(work, m, fr, t_r, t_o, pop, f"loss_{season}")
        rows = []
        for f in lay.getFeatures():
            W = grown_4326(work, f"loss_{season}_{f['layer']}", work / (f["layer"].replace("result_", "over_") + ".tif"), pop)
            b, w, n = counts(P, W)
            rows.append((f["beyond"], f["kode"], f["nama"], f["karakteristik_wilayah"], f["kecamatan"], f["kabupaten"],
                         f["layer"], round(b, 1), round(n, 1)))
        rows.sort(key=lambda r: -r[0])
        print(f"  loss model over {len(rows)} puskesmas in {time.time() - t1:.0f} s; changes the count (more than 0.05): "
              f"{sum(1 for r in rows if r[0] > base + 0.05)}; fewer than before: {sum(1 for r in rows if r[0] < base - 0.05)}")
        print(f"  no time after a loss (Chapter 10: {n0:,.1f}): different in {sum(1 for r in rows if abs(r[8] - n0) > 0.05)}; "
              f"model beyond against numpy: largest difference {max(abs(r[0] - r[7]) for r in rows):.2f}")
        for r in rows[:10]:
            print(f"    {r[0]:,.1f} (+{r[0] - base:,.1f})  {r[2]} ({r[3]}; {r[4]}, {r[5]}) kode {r[1]}  {r[6]}; no time {r[8]:,.1f}")
        print(f"  least: {[(r[2], r[0]) for r in rows[-3:]]}")
        worst[season] = rows[0]
        if season == "rainy":
            print(f"  the dry season's worst ({worst['dry'][2]}) in the rainy season: "
                  f"{[(i + 1, r[0]) for i, r in enumerate(rows) if r[1] == worst['dry'][1]]}")

        # CHECK: the worst loss by hand
        r = rows[0]
        cls = "remote" if r[3] in ("Terpencil", "Sangat Terpencil") else "other"
        path, nleft = by_hand(work, f"{season}", fr, r[1], cls, t_r, t_o)
        b, w, n = counts(P, grown_4326(work, f"over_hand_{season}", path, pop))
        print(f"  CHECK by hand, {r[2]} lost: puskesmas left in its class {nleft}; beyond {b:,.4f} against the model "
              f"{r[0]:,.1f}; no time {n:,.1f}")
        res, _ = c13.run_model(build_model(fill=False), {
            "lost_puskesmas": c2.run("native:extractbyexpression", INPUT=pk, EXPRESSION=f'"kode" = {r[1]!r}'),
            "puskesmas_of_its_class": c2.load(f"puskesmas_{cls}"), "friction": fr, "limit_of_its_class_seconds": 7200 if cls == "remote" else 3600,
            "time_to_the_other_class": t_o if cls == "remote" else t_r, "limit_of_the_other_class_seconds": 3600 if cls == "remote" else 7200,
            "population": pop, OVER: "TEMPORARY_OUTPUT", RESULT: "TEMPORARY_OUTPUT"})
        print(f"  the same without Fill NoData cells: {res['CHILD_RESULTS']['stats']['SUM']:,.4f}")

    # the worst loss of each season in full, and in the dry season the puskesmas with the most people
    alloc_done = {}
    for season, r in worst.items():
        in_full(work, season, seasons[season], r[1], info, pk, pop, P, alloc_done,
                over_after=work / f"over_hand_{season}_grown_4326.tif")
    z0 = alloc_done["dry"][2]
    cat = alloc_done["dry"][4]
    most = max(info, key=lambda k: z0[int(cat[k])])
    print(f"\ndry: the puskesmas with the most people: {info[most][0]} ({z0[int(cat[most])]:,.0f})")
    in_full(work, "dry", seasons["dry"], most, info, pk, pop, P, alloc_done)

    out = bridges(work, P, pop)
    bridge_full(work, P, pop, pk, out[0][2], alloc_done)
    print(f"Chapter 15: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

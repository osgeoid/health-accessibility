"""Measure what Chapter 13 says: the chain of Chapter 10 as one Model Designer model, run for every pustu.

  python-qgis.bat qgis/check_ch13.py

Starts where Chapter 12 ends (qgis/check_ch12.py, which runs the chapters before it, in the same temporary folder),
then: the pustu from the OSM health layer, each given the limit of its nearest puskesmas; the model built as the
chapter builds it in the Model Designer (r.cost from the candidate, the seconds past the limit with the candidate as
one more puskesmas, r.grow, Warp onto the population grid, people beyond, Raster layer statistics, the sum written
into the candidate) and saved as pustu_upgrade.model3; the model run with Iterate over this layer, as the dialog
runs it, for the pustu of each limit; the results merged; and the checks: an existing puskesmas as the candidate
gives the count of Chapter 10, and the best pustu by hand, tool by tool, gives the model's number.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch12 as c12  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c10, c9, c8, c2, c3 = c12.c10, c12.c9, c12.c8, c12.c2, c12.c3
from qgis.core import (QgsProcessingContext, QgsProcessingFeedback, QgsProcessingModelAlgorithm,  # noqa: E402
                       QgsProcessingOutputLayerDefinition, QgsVectorLayer)
import processing  # noqa: E402

PUSTU = "regexp_match(lower(\"name\"), 'pustu|pembantu')"
from model_ch13 import OVER, POP_RES, RESULT, build_model  # noqa: E402


def run_model(m, params):
    ctx = QgsProcessingContext()
    ctx.setProject(c2.P)
    fb = QgsProcessingFeedback()
    res, ok = m.run(params, ctx, fb)
    assert ok, fb.textLog()[-2000:]
    return res, ctx


def beyond_of(path):
    lyr = QgsVectorLayer(str(path), "r", "ogr")
    assert lyr.isValid(), path
    return [(f.attributes(), f["beyond"]) for f in lyr.getFeatures()]


def main():
    c12.main()
    print("\n===== Chapter 13 =====")
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    pe = pop.extent()
    print(f"sumba_population_2025 extent {pe.xMinimum():.9f}, {pe.xMaximum():.9f}, {pe.yMinimum():.9f}, {pe.yMaximum():.9f}; "
          f"cell {pop.rasterUnitsPerPixelX():.11f}; the model warps to {POP_RES} on the extent of its Population input")
    fd = c10.raster(work / "friction_dry.tif", "friction_dry")
    over = c10.raster(work / "over_puskesmas.tif", "over_puskesmas")
    pk = c2.load("puskesmas")

    # 1. the candidates
    health = QgsVectorLayer(f"{c2.DATA / 'sumba_osm.gpkg'}|layername=health", "health", "ogr")
    assert health.isValid()
    pu = c2.save(c2.run("native:extractbyexpression", INPUT=health, EXPRESSION=PUSTU), "pustu")
    names = sorted((f["name"] or "") for f in pu.getFeatures())
    print(f"health {health.featureCount()} features; pustu ({PUSTU}): {pu.featureCount()}; names {names}")
    j = c2.save(c2.run("native:joinbynearest", INPUT=pu, INPUT_2=pk, FIELDS_TO_COPY=["nama", "karakteristik_wilayah"],
                       NEIGHBORS=1, PREFIX="pk_"), "pustu_limit")
    d = np.array([f["distance"] for f in j.getFeatures()])
    print(f"pustu to the nearest puskesmas: median {np.median(d):.0f} m, min {d.min():.0f}, max {d.max():.0f}; under 200 m {(d < 200).sum()}")
    for f in sorted(j.getFeatures(), key=lambda f: f["distance"])[:4]:
        print(f"    nearest: {f['name']} - {f['pk_nama']} {f['distance']:.0f} m")
    rem = c2.save(c2.run("native:extractbyexpression", INPUT=j, EXPRESSION=c10.REMOTE.replace('"karakteristik', '"pk_karakteristik')), "pustu_remote")
    oth = c2.save(c2.run("native:extractbyexpression", INPUT=j, EXPRESSION=c10.OTHER.replace('"karakteristik', '"pk_karakteristik')), "pustu_other")
    xy = [(round(f.geometry().asPoint().x()), round(f.geometry().asPoint().y())) for f in j.getFeatures()]
    print(f"  distinct points {len(set(xy))} of {len(xy)}; same name twice: "
          f"{sorted(n for n in set(names) if names.count(n) > 1)}")
    self_ = c2.run("native:joinbynearest", INPUT=pu, INPUT_2=pu, FIELDS_TO_COPY=["osm_id", "name"], NEIGHBORS=1,
                   MAX_DISTANCE=50, PREFIX="near_")
    pairs = sorted((f["name"], f["osm_type"], f["osm_id"], f["near_name"], f["near_osm_id"], round(f["distance"], 1))
                   for f in self_.getFeatures() if f["distance"] is not None)
    print(f"  Join attributes by nearest, pustu to itself (it skips the feature itself), within 50 m: {self_.featureCount()} rows, "
          f"{len(pairs)} with a neighbour: {pairs}")
    print(f"pustu_remote {rem.featureCount()}, pustu_other {oth.featureCount()}")
    sf = c2.run("native:rastersampling", INPUT=j, RASTERCOPY=fd, COLUMN_PREFIX="f_")
    print(f"  friction_dry NULL at {sum(1 for f in sf.getFeatures() if f['f_1'] is None)} pustu")

    # 2. the model
    m = build_model()
    path = work / "pustu_upgrade.model3"
    assert m.toFile(str(path))
    m2 = QgsProcessingModelAlgorithm()
    assert m2.fromFile(str(path))
    print(f"model: {len(m2.childAlgorithms())} steps {sorted(m2.childAlgorithms())}; inputs "
          f"{[p.name() for p in m2.parameterDefinitions() if not p.isDestination()]}; outputs "
          f"{[p.name() for p in m2.destinationParameterDefinitions()]}; saved {path.stat().st_size} bytes")

    # 3. check first: an existing puskesmas as the candidate changes nothing
    first = next(c2.load("puskesmas_remote").getFeatures())
    kr = c2.run("native:extractbyexpression", INPUT=c2.load("puskesmas_remote"), EXPRESSION=f'"kode" = {first["kode"]!r}')
    assert kr.featureCount() == 1
    params = {"candidate": kr, "friction": fd, "seconds_past_the_limit_now": over, "limit_for_the_candidate_seconds": 7200, "population": pop,
              OVER: str(work / "over_check.tif"), RESULT: str(work / "result_check.gpkg")}
    res, ctx = run_model(m2, params)
    b = beyond_of(work / "result_check.gpkg")[0][1]
    a0, _ = rb.read(over.source())
    a1, _ = rb.read(work / "over_check.tif")
    same = (np.isnan(a0) & np.isnan(a1)) | (a0 == a1)
    print(f"CHECK 1: candidate = puskesmas {first['nama']} (remote, limit 7200): beyond {b:,.1f} (Chapter 10: 807.5); "
          f"over_new equal to over_puskesmas in {int(same.sum())} of {same.size} cells")

    params.update({"candidate": kr, OVER: "TEMPORARY_OUTPUT", RESULT: str(work / "result_value.gpkg")})
    run_model(build_model(formula_as_value=True), params)
    print(f"  the same with the Formula as a plain Value: beyond {beyond_of(work / 'result_value.gpkg')[0][1]}; "
          f"model variables seen by the last step: {sorted(k for k in m2.variablesForChildAlgorithm('result', QgsProcessingContext()) if k.endswith('_SUM'))}")

    # the Fill NoData cells step: no change in the dry season; without it, a pustu cut off by a closed river in the
    # rainy season (Chapter 9) leaves no value wherever it cannot reach, and those people drop out of the count
    fw = c10.raster(work / "friction_wet.tif", "friction_wet")
    ow = c10.raster(work / "over_puskesmas_wet.tif", "over_puskesmas_wet")
    for label, fr_, ov_, expr in (("dry, Pustu Kawatu", fd, over, '"osm_id" = 2264514255'),
                                  ("rainy, Puskesmas Pembantu way 217607940", fw, ow, '"osm_id" = 217607940')):
        one = c2.run("native:extractbyexpression", INPUT=j, EXPRESSION=expr)
        got = []
        for fill in (True, False):
            r, _ = run_model(build_model(fill=fill), {"candidate": one, "friction": fr_, "seconds_past_the_limit_now": ov_, "limit_for_the_candidate_seconds": 7200,
                                                      "population": pop, OVER: "TEMPORARY_OUTPUT", RESULT: "TEMPORARY_OUTPUT"})
            got.append(r["CHILD_RESULTS"]["stats"]["SUM"])
        print(f"  Fill NoData cells, {label}: with {got[0]:,.4f}, without {got[1]:,.4f}")

    # 4. iterate over the pustu, as the dialog's Iterate button does
    from processing.gui.AlgorithmExecutor import executeIterating
    results = []
    import time
    for lyr, limit, tag in ((rem, 7200, "remote"), (oth, 3600, "other")):
        params = {"candidate": lyr, "friction": fd, "seconds_past_the_limit_now": over, "limit_for_the_candidate_seconds": limit, "population": pop,
                  OVER: QgsProcessingOutputLayerDefinition(str(work / f"over_{tag}.tif")),
                  RESULT: QgsProcessingOutputLayerDefinition(str(work / f"result_{tag}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(c2.P)
        t = time.time()
        ok = executeIterating(m2, params, "candidate", ctx, QgsProcessingFeedback())
        files = sorted(work.glob(f"result_{tag}*.gpkg"))
        print(f"Iterate over pustu_{tag} ({lyr.featureCount()}), limit {limit}: ok {ok}, {time.time() - t:.0f} s; "
              f"result files {len(files)}: {[f.name for f in files[:3]]} ... ; over files {len(list(work.glob(f'over_{tag}*.tif')))}")
        results += files
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in results], CRS="EPSG:9490")
    merged = c2.save(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), "pustu_results")  # Chapter 12: fid repeats
    rows = sorted(((f["beyond"], f["name"], f["pk_karakteristik_wilayah"], f["layer"]) for f in merged.getFeatures()), key=lambda r: r[0])
    print(f"pustu_results (Merge vector layers): {merged.featureCount()} features; fields {merged.fields().names()[-5:]}")
    print("  fewest people beyond the limit, dry season (Chapter 10: 807.5):")
    for r in rows[:8]:
        print(f"    {r[0]:,.1f}  {r[1]} ({r[2]}) from {r[3]}")
    kec = c2.load("kecamatan")
    jk = c2.run("native:joinattributesbylocation", INPUT=merged, JOIN=kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan", "kabupaten"],
                METHOD=2, PREFIX="kec_")
    for f in sorted(jk.getFeatures(), key=lambda f: f["beyond"])[:12]:
        print(f"    {f['beyond']:,.1f}  {f['name']} ({f['osm_type']} {f['osm_id']}): kecamatan {f['kec_kecamatan']}, {f['kec_kabupaten']}; "
              f"nearest puskesmas {f['pk_nama']} ({f['pk_karakteristik_wilayah']}) {f['distance']:,.0f} m")
    by_id = {f["osm_id"]: f["beyond"] for f in merged.getFeatures()}
    print(f"  the pairs within 50 m: {[(a, by_id[ia], b, by_id[ib]) for a, _, ia, b, ib, _ in pairs if ia < ib]}")
    print(f"  most: {rows[-1][0]:,.1f} {rows[-1][1]}; unchanged (807.5) {sum(1 for r in rows if abs(r[0] - 807.5) < 0.05)}; "
          f"above 807.5 {sum(1 for r in rows if r[0] > 807.55)}")

    # 5. check: the best pustu by hand, tool by tool
    best = rows[0]
    one = c2.run("native:extractbyexpression", INPUT=j, EXPRESSION=f"\"name\" = '{best[1]}'")
    assert one.featureCount() == 1, one.featureCount()
    lim = 7200 if best[2] in ("Terpencil", "Sangat Terpencil") else 3600
    t = c8.rcost(work, "time_best", fd, one)
    o = c8.calc(work, "over_best", f'min("over_puskesmas@1", "time_best@1" - {lim})', [over, t])
    c3.grass("grass:r.grow", input=str(work / "over_best.tif"), radius=2.5, metric=0, output=str(work / "over_best_grown.tif"))
    w = c10.warp(work, work / "over_best_grown.tif", pop)
    p = c10.calc4326(work, "people_best", f'"sumba_population_2025@1" * ("{w.name()}@1" > 0)', [pop, w])
    s = processing.run("native:rasterlayerstatistics", {"INPUT": p, "BAND": 1})["SUM"]
    print(f"CHECK 2: {best[1]} by hand (r.cost, Raster calculator, r.grow, Warp, Raster calculator, Raster layer statistics): "
          f"{s:,.4f}; the model's field {best[0]} (Field calculator, precision 1); equal to one decimal: {round(s, 1) == round(best[0], 1)}")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()

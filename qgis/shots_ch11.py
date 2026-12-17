"""Screenshots of Chapter 11: a batch of r.cost runs, the people beyond 2 hours of a hospital under other speeds and
facility points (the reader's path: time, r.grow, Warp, Raster calculator, Raster layer statistics as a batch), and
the same totals by kabupaten with Zonal statistics, aggregate(), overlay_contains() and a virtual layer.
Run with: SHOT_TIMEOUT=3000 python qgis/shoot.py ch11

The project starts where Chapter 10 ends: shots_ch10.state() builds it again without pictures. The scenario also
writes figures/raw/ch11-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch11.py measures the same steps.
"""
import os
import sys
import time

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import QgsApplication, QgsVectorLayer  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch10 as c10  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch11)

c9, c8 = c10.c9, c10.c8
c4, c2, c3 = c10.c4, c10.c2, c10.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
SCEN = ["road_slow", "road_fast", "walk_slow", "walk_fast", "on_road"]


def begin():
    c10.state()
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten", "kecamatan"):
            c4.hide(lyr)
    notes.append(f"chapter 10 state done; layers {sorted(l.name() for l in P.mapLayers().values())}")


def frictions():
    srt = c9.s.sorted
    c2.add_field(srt, "road_s_slow", '360 / (0.75 * "speed")', "double")
    c2.add_field(srt, "road_s_fast", '360 / (1.25 * "speed")', "double")
    v = [(round(f["road_s"], 3), round(f["road_s_slow"], 3), round(f["road_s_fast"], 3)) for f in srt.getFeatures()]
    notes.append(f"roads_sorted: first {v[0]}, last {v[-1]}; slow and fast in the same order "
                 f"{[x[1] for x in v] == sorted([x[1] for x in v], reverse=True)} {[x[2] for x in v] == sorted([x[2] for x in v], reverse=True)}")
    fw = c9.layer("friction_walk")
    s.walk = {"walk_slow": c8.calc("friction_walk_slow", '"friction_walk@1" / 0.75', [fw]),
              "walk_fast": c8.calc("friction_walk_fast", '"friction_walk@1" / 1.25', [fw])}
    for lyr in s.walk.values():
        c4.hide(lyr)
    jobs = [("friction_road_slow", fw, "road_s_slow"), ("friction_road_fast", fw, "road_s_fast"),
            ("friction_dry_walk_slow", s.walk["walk_slow"], "road_s"), ("friction_dry_walk_fast", s.walk["walk_fast"], "road_s")]
    s.fr = {}
    for name, base, field in jobs:
        processing.run("gdal:translate", {"INPUT": base, "OUTPUT": str(DATA / f"{name}.tif")})
        processing.run("gdal:rasterize_over", {"INPUT": srt, "INPUT_RASTER": str(DATA / f"{name}.tif"), "FIELD": field, "ADD": False})
        lyr = c8.add(DATA / f"{name}.tif", name)
        c4.hide(lyr)
        s.fr[name] = lyr
    s.rows = [(s.fr["friction_road_slow"], c9.s.rs, "road_slow"), (s.fr["friction_road_fast"], c9.s.rs, "road_fast"),
              (s.fr["friction_dry_walk_slow"], c9.s.rs, "walk_slow"), (s.fr["friction_dry_walk_fast"], c9.s.rs, "walk_fast"),
              (c9.s.dry, c9.layer("hospitals_net") if P.mapLayersByName("hospitals_net") else c2.load("hospitals_net"), "on_road")]


def batch_dialog(alg_id, rows, name, size, outputs="output"):
    """A batch dialog with rows filled in: rows are dicts of parameter name to value, outputs a dict for the files."""
    from processing.gui.BatchAlgorithmDialog import BatchAlgorithmDialog
    from processing.tools import dataobjects
    alg = QgsApplication.processingRegistry().createAlgorithmById(alg_id)
    d = BatchAlgorithmDialog(alg, iface.mainWindow())
    panel = d.mainWidget()
    if len(rows) > 1:
        panel.addRow(len(rows) - 1)
    ctx = dataobjects.createContext()
    for r, row in enumerate(rows):
        for k, v in row.items():
            col = panel.parameter_to_column[k]
            if alg.parameterDefinition(k).isDestination():
                panel.tblParameters.cellWidget(r + 1, col).setValue(v)
            else:
                panel.wrappers[r][col].setParameterValue(v, ctx)
    panel.checkLoadLayersOnCompletion.setChecked(True)
    d.show()
    c2.settle(10, 0.1)
    d.setMinimumSize(*size)
    d.resize(*size)
    c2.settle(10, 0.1)
    panel.tblParameters.resizeColumnsToContents()
    c2.settle(10, 0.1)
    heads = [panel.tblParameters.horizontalHeaderItem(c).text() for c in range(panel.tblParameters.columnCount())
             if not panel.tblParameters.isColumnHidden(c) and panel.tblParameters.horizontalHeaderItem(c)]
    params = [panel.parametersForRow(row=r, context=ctx, warnOnInvalid=False)[0] for r in range(panel.batchRowCount())]
    notes.append(f"{name}: '{d.windowTitle()}', {panel.batchRowCount()} rows; visible columns {heads}; "
                 f"row 1 {dict((k, str(v)[:80]) for k, v in params[0].items())}")
    return d, panel


def dialog_batch():
    rows = [{"input": f.id(), "start_points": pts.id(), "-k": True, "-n": True, "output": str(DATA / f"time_hospital_{tag}.tif")}
            for f, pts, tag in s.rows]
    d, panel = batch_dialog("grass:r.cost", rows, "11-batch", (1700, 400))
    # the columns this chapter fills are wide, the others narrow: the reader can drag a column edge the same way
    wide = {"input": 260, "-k": 120, "-n": 120, "start_points": 220, "output": 560}
    for name, col in panel.parameter_to_column.items():
        if not panel.tblParameters.isColumnHidden(col):
            panel.tblParameters.setColumnWidth(col, wide.get(name, 40))
    c2.settle(10, 0.1)
    d.grab().save(str(s.OUT / "11-batch.png"))
    d.close()


def scenarios():
    pop = c9.layer("sumba_population_2025")
    s.ph = {}
    for f, pts, tag in s.rows:
        t = c9.rcost(f, pts, f"time_hospital_{tag}")
        processing.run("grass:r.grow", {"input": str(DATA / f"time_hospital_{tag}.tif"), "radius": 2.5, "metric": 0,
                                        "output": str(DATA / f"time_hospital_{tag}_grown.tif")})
        processing.run("gdal:warpreproject", dict(c10.warp_params(str(DATA / f"time_hospital_{tag}_grown.tif")),
                                                  OUTPUT=str(DATA / f"time_hospital_{tag}_grown_4326.tif")))
        w = c8.add(DATA / f"time_hospital_{tag}_grown_4326.tif", f"time_hospital_{tag}_grown_4326")
        c4.hide(t, w)
        s.ph[tag] = c10.calc4326(f"people_hospital_{tag}", f'"sumba_population_2025@1" * ("{w.name()}@1" > 7200)', [pop, w])
        notes.append(f"people_hospital_{tag}: sum {s.ph[tag].dataProvider().bandStatistics(1).sum:,.1f}")


def stats_batch():
    """Raster layer statistics as a batch, run from the dialog: the summary goes to the Results Viewer."""
    from processing.core.ProcessingResults import resultsList
    lyrs = [c10.s.people["over_hospital"]] + [s.ph[t] for t in SCEN]
    rows = [{"INPUT": l.id(), "BAND": 1} for l in lyrs]
    d, panel = batch_dialog("native:rasterlayerstatistics", rows, "11-stats", (1000, 420))
    before = len(resultsList.getResults())
    d.runAlgorithm()
    t0 = time.time()
    while len(resultsList.getResults()) == before or not any("summary" in r.name for r in resultsList.getResults()[before:]):
        c2.settle(5, 0.2)
        if time.time() - t0 > 300:
            break
    new = resultsList.getResults()[before:]
    notes.append(f"11-stats: results added {[r.name for r in new]}")
    for r in new:
        if "summary" in r.name:
            html = open(r.filename, encoding="utf-8").read()
            import re
            sums = re.findall(r"<th>Sum</th><td>([^<]*)</td>", html)
            notes.append(f"11-stats summary {r.filename}: Sum values {sums}; headers {sorted(set(re.findall(r'<th>([^<]*)</th>', html)))}")
    d.grab().save(str(s.OUT / "11-stats.png"))
    d.close()


def routes():
    kab = c9.layer("kabupaten")
    z = c10.zonal(kab, c10.s.people["over_hospital_wet"], "out_rs_wet_")
    c2.write(z, "kabupaten_routes")
    s.kr = c2.load("kabupaten_routes")
    c4.hide(s.kr)
    c2.add_field(s.kr, "by_aggregate", "aggregate('desa_reach', 'sum', \"out_rs_wet_sum\", "
                 "filter:=\"kab_kemendagri\" = attribute(@parent, 'kab_kemendagri'))", "double")
    c2.add_field(s.kr, "by_overlay", "array_sum(overlay_contains('desa_reach', \"out_rs_wet_sum\"))", "double")
    c2.add_field(s.kr, "by_intersects", "array_sum(overlay_intersects('desa_reach', \"out_rs_wet_sum\"))", "double")
    rows = [(f["kabupaten"], round(f["out_rs_wet_sum"], 2), round(f["by_aggregate"], 2), round(f["by_overlay"], 2), round(f["by_intersects"], 2))
            for f in s.kr.getFeatures()]
    notes.append(f"kabupaten_routes: {rows}")


def virtual():
    q = ("SELECT k.kabupaten, sum(d.out_rs_wet_sum) AS out_rs_wet, count(*) AS desa\n"
         "FROM kabupaten_routes k JOIN desa_reach d ON d.kab_kemendagri = k.kab_kemendagri\n"
         "GROUP BY k.kabupaten")
    from qgis.core import QgsVirtualLayerDefinition
    df = QgsVirtualLayerDefinition()
    df.setQuery(q)
    vl = QgsVectorLayer(df.toString(), "virtual_layer", "virtual")
    notes.append(f"virtual_layer valid {vl.isValid()}; rows {[(f['kabupaten'], round(f['out_rs_wet'], 2), f['desa']) for f in vl.getFeatures()]}")
    P.addMapLayer(vl)
    s.vl = vl


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch11-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch11") == "ch11":
    s.run("ch11", [s.light, c3.question_dog, begin, write_notes, frictions, dialog_batch, write_notes, scenarios, write_notes,
                   stats_batch, write_notes, routes,
                   c2.table("11-routes", "kr", None, (1150, 260), ("fid", "kab_bps", "kab_kemendagri")),
                   virtual,
                   c2.table("11-virtual", "vl", None, (700, 220)),
                   write_notes])

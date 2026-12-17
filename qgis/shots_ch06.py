"""Screenshots of Chapter 6: the speed field, the Shortest path dialog, the fastest route from Meurumba to Puskesmas
Kananggar, the desa that point to layer cannot reach, the batch of three service areas and its map, and the check.
Run with: SHOT_TIMEOUT=2400 python qgis/shoot.py ch06

The project starts where Chapter 5 ends: shots_ch05.state() builds it again without pictures. The scenario also
writes figures/raw/ch06-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch06.py measures the same steps.
"""
import os
import sys
import traceback

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsApplication, QgsExpression, QgsFeature, QgsFeatureRequest, QgsGeometry,  # noqa: E402
                       QgsLineSymbol, QgsMarkerSymbol, QgsProcessingContext, QgsSingleSymbolRenderer, QgsVectorLayer)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch05 as c5  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch06)

c4 = c5.c4
c2, c3 = c4.c2, c4.c3
P, notes = c2.P, c2.notes
SPEED = """CASE
  WHEN "highway" = 'trunk' THEN 70
  WHEN "highway" = 'primary' THEN 60
  WHEN "highway" = 'primary_link' THEN 72
  WHEN "highway" = 'secondary' THEN 50
  WHEN "highway" = 'tertiary' THEN 40
  WHEN "highway" = 'unclassified' THEN 40
  WHEN "highway" = 'residential' THEN 24.14
  WHEN "highway" = 'service' THEN 20
  WHEN "highway" = 'track' THEN 9.66
  ELSE 40
END"""
NET = dict(SPEED_FIELD="speed", DEFAULT_SPEED=50, TOLERANCE=0, DEFAULT_DIRECTION=2)
FACILITY, FAR = "KANANGGAR", "Meurumba"
TIMES = [(120, "#fdd49e", "1.6"), (60, "#fc8d59", "1.2"), (30, "#b30000", "0.9")]
NULLS = "\"cost\" IS NULL"


def xy(point):
    return f"{point.x()},{point.y()} [EPSG:9490]"


def one(layer, expression):
    return next(layer.getFeatures(QgsFeatureRequest(QgsExpression(expression))))


def style(layer, symbol):
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def line(layer, colour, width, dash=False):
    props = {"line_color": colour, "line_width": width, "capstyle": "round"}
    if dash:
        props["line_style"] = "dash"
    style(layer, QgsLineSymbol.createSimple(props))


def begin():
    c5.state()
    s.roads = c3.s.roads
    s.pk = c5.s.pk
    s.dpts = c5.s.dpts
    for layer in P.mapLayers().values():
        if layer.name() in ("voronoi_puskesmas", "desa_population"):
            c4.hide(layer)
    s.fac = one(s.pk, f"\"nama\" = '{FACILITY}'")
    s.far = one(s.dpts, f"\"desa\" = '{FAR}'")
    notes.append(f"chapter 5 state done; project CRS {P.crs().authid()}, ellipsoid {P.ellipsoid()}; {FACILITY} kode "
                 f"{s.fac['kode']} {s.fac['karakteristik_wilayah']}")


def speed():
    c2.add_field(s.roads, "speed", SPEED, "double")
    notes.append(f"speed: NULL {sum(1 for _ in s.roads.getFeatures(QgsFeatureRequest(QgsExpression('\"speed\" IS NULL'))))}, "
                 f"fields {s.roads.fields().names()}")


def dialog_route():
    c2.processing_dialog("06-route-dialog", "native:shortestpathpointtopoint",
                         {"INPUT": s.roads.id(), "STRATEGY": 1, "SPEED_FIELD": "speed", "DEFAULT_SPEED": 50,
                          "TOLERANCE": 0, "START_POINT": xy(s.far.geometry().asPoint()),
                          "END_POINT": xy(s.fac.geometry().asPoint())})()


def route():
    out = c2.run("native:shortestpathpointtopoint", INPUT=s.roads, STRATEGY=1, START_POINT=xy(s.far.geometry().asPoint()),
                 END_POINT=xy(s.fac.geometry().asPoint()), **NET)
    out.setName("Shortest path")
    P.addMapLayer(out)
    s.route = out
    f = next(out.getFeatures())
    notes.append(f"Shortest path (Fastest): fields {out.fields().names()}; cost {f['cost']:.6f} h = {f['cost'] * 60:.2f} min")
    straight = QgsVectorLayer("LineString?crs=EPSG:9490", "straight line", "memory")
    g = QgsFeature()
    g.setGeometry(QgsGeometry.fromPolylineXY([s.far.geometry().asPoint(), s.fac.geometry().asPoint()]))
    straight.dataProvider().addFeatures([g])
    P.addMapLayer(straight)
    s.straight = straight
    line(straight, "#4d4d4d", "0.6", dash=True)
    line(out, "#d7191c", "1.2")
    c4.show(s.roads)
    line(s.roads, "#9e9e9e", "0.35")
    c5.on_top(s.dpts)
    c2.marker(s.dpts, "#2166ac", 2.4)
    c5.on_top(s.pk)
    iface.setActiveLayer(out)
    b = out.extent()
    b.combineExtentWith(s.straight.extent())
    c4.look_at(b.buffered(max(b.width(), b.height()) * 0.15))
    s.snap("06-route")


def to_every_desa():
    res = processing.run("native:shortestpathpointtolayer", dict(
        INPUT=s.roads, STRATEGY=1, START_POINT=xy(s.fac.geometry().asPoint()), END_POINTS=s.dpts,
        OUTPUT="TEMPORARY_OUTPUT", OUTPUT_NON_ROUTABLE="TEMPORARY_OUTPUT", **NET))
    c2.write(res["OUTPUT"], "routes_kananggar")
    s.tl = c2.load("routes_kananggar")
    c4.hide(s.tl)
    nulls = [f["desa"] for f in s.tl.getFeatures(QgsFeatureRequest(QgsExpression(NULLS)))]
    notes.append(f"routes_kananggar: {s.tl.featureCount()} lines, non-routable {res['OUTPUT_NON_ROUTABLE'].featureCount()}, "
                 f"cost NULL {nulls}; fields {s.tl.fields().names()}")
    for m in (30, 60, 120):
        n = sum(1 for _ in s.tl.getFeatures(QgsFeatureRequest(QgsExpression(f'"cost" * 60 <= {m}'))))
        notes.append(f"  within {m} min: {n} desa")


def dialog_batch():
    """The batch dialog of Service area (from point) with three rows, as section 5 fills it in."""
    from processing.gui.BatchAlgorithmDialog import BatchAlgorithmDialog
    alg = QgsApplication.processingRegistry().createAlgorithmById("native:serviceareafrompoint")
    d = BatchAlgorithmDialog(alg, iface.mainWindow())
    d.show()
    c2.settle(10, 0.1)
    try:
        panel = d.mainWidget()
        while len(panel.wrappers) < 3:
            panel.addRow()
        while len(panel.wrappers) > 3:
            panel.removeRows([len(panel.wrappers) - 1]) if hasattr(panel, "removeRows") else panel.tblParameters.removeRow(len(panel.wrappers) - 1)
        context = QgsProcessingContext()
        values = {"INPUT": s.roads, "STRATEGY": 1, "SPEED_FIELD": "speed", "DEFAULT_SPEED": 50, "TOLERANCE": 0,
                  "START_POINT": xy(s.fac.geometry().asPoint())}
        seen = []
        for row, minutes in zip(panel.wrappers, (30, 60, 120)):
            for w in row:
                if w is None:
                    continue
                name = w.parameterDefinition().name()
                seen.append(name)
                v = minutes / 60 if name == "TRAVEL_COST2" else values.get(name)
                if v is not None:
                    w.setParameterValue(v, context) if hasattr(w, "setParameterValue") else w.setValue(v)
        notes.append(f"06-batch: rows {len(panel.wrappers)}, columns {sorted(set(seen))}")
    except Exception:
        notes.append("06-batch: " + traceback.format_exc().replace("\n", " | "))
    try:
        d.mainWidget().checkLoadLayersOnCompletion.setChecked(True)
    except Exception:
        notes.append("06-batch: no Load layers on completion box")
    d.setMinimumSize(1300, 430)
    d.resize(1300, 430)
    c2.settle(20, 0.1)
    notes.append(f"06-batch: dialog size {d.width()} x {d.height()}")
    d.grab().save(str(s.OUT / "06-batch.png"))
    d.close()


def service():
    for m, colour, width in TIMES:
        sa = processing.run("native:serviceareafrompoint", dict(
            INPUT=s.roads, STRATEGY=1, START_POINT=xy(s.fac.geometry().asPoint()), TRAVEL_COST2=m / 60,
            OUTPUT_LINES="TEMPORARY_OUTPUT", **NET))["OUTPUT_LINES"]
        sa.setName(f"Service area {m} min")
        P.addMapLayer(sa)
        line(sa, colour, width)
        setattr(s, f"sa{m}", sa)
        notes.append(f"Service area {m} min: {sa.featureCount()} feature, fields {sa.fields().names()}")
    for lyr in (s.route, s.straight, s.dpts):
        c4.hide(lyr)
    c5.on_top(s.sa30)
    c5.on_top(s.pk)
    iface.setActiveLayer(s.sa120)
    b = s.sa120.extent()
    c4.look_at(b.buffered(max(b.width(), b.height()) * 0.08))
    s.snap("06-service")


def check():
    inter = c2.run("native:intersection", INPUT=s.roads, OVERLAY=s.route, INPUT_FIELDS=["highway", "speed"], OVERLAY_FIELDS=[])
    inter = c2.run("native:fieldcalculator", INPUT=inter, FIELD_NAME="minutes", FIELD_TYPE=0, FIELD_LENGTH=0,
                   FIELD_PRECISION=0, FORMULA='$length / 1000 / "speed" * 60')
    stats = c2.run("native:statisticsbycategories", INPUT=inter, VALUES_FIELD_NAME="minutes", CATEGORIES_FIELD_NAME=["highway"])
    stats.setName("Statistics by category")
    P.addMapLayer(stats)
    c4.hide(stats)
    s.stats = stats
    total = sum(f["sum"] for f in stats.getFeatures())
    notes.append(f"check: Intersection {inter.featureCount()} pieces; by class "
                 f"{[(f['highway'], f['count'], round(f['sum'], 2)) for f in stats.getFeatures()]}; sum {total:.4f} min; "
                 f"route cost {next(s.route.getFeatures())['cost'] * 60:.4f} min")


def state():
    """What Chapter 6 saves, without its pictures: where Chapter 7 starts (shots_ch07.py calls this)."""
    begin()
    speed()
    to_every_desa()
    notes.append(f"chapter 6 state: layers {sorted(l.name() for l in P.mapLayers().values())}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch06-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


ROUTE_HIDE = ("fid", "desa_bps", "desa_kemendagri", "tipe", "kec_bps", "kec_kemendagri", "kab_bps", "kab_kemendagri",
              "status_batas", "luas_big_km2", "ghsl_sum")
STAT_HIDE = ("unique", "min", "max", "range", "mean", "median", "stddev", "minority", "majority", "q1", "q3", "iqr")
if os.environ.get("SHOT_NAME", "ch06") == "ch06":
    s.run("ch06", [s.light, c3.question_dog, begin, write_notes,
                   c2.calculator("06-speed", "roads", SPEED, field="speed", ftype="Decimal"), speed,
                   dialog_route, route, write_notes, to_every_desa,
                   c2.table("06-null", "tl", filter_text=NULLS, size=(1100, 250), hide=ROUTE_HIDE),
                   c2.close_tables, write_notes, dialog_batch, service, check, write_notes,
                   c2.table("06-check", "stats", size=(700, 250), hide=STAT_HIDE),
                   c2.close_tables, write_notes])

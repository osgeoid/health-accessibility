"""Screenshots of Chapter 3: the road classes and their length, the network in pieces as OpenStreetMap draws it, the
GRASS dialogs that cut the ways and count the pieces, the network that results, a gap, and the check (a native Service
area from one hospital that reaches as far as the largest piece). Run with: SHOT_TIMEOUT=1500 python qgis/shoot.py ch03

The project starts where Chapter 2 ends: shots_ch02.state() builds it again without pictures. The scenario also writes
figures/raw/ch03-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch03.py measures the same steps.
"""
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, os.environ["SHOT_LIB"])
# GRASS: qgis-bin.exe started directly does not know where GRASS is; the OSGeo4W start script would say it
_osgeo = Path(os.environ.get("OSGEO4W_ROOT", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "OSGeo4W"))
for _g in sorted((_osgeo / "apps" / "grass").glob("grass8*")):
    os.environ.setdefault("GISBASE", str(_g))

import processing  # noqa: E402
from qgis.core import (QgsCategorizedSymbolRenderer, QgsDistanceArea, QgsExpression, QgsFeatureRequest, QgsField,  # noqa: E402
                       QgsLineSymbol, QgsMarkerSymbol, QgsProcessingFeedback, QgsRectangle, QgsRendererCategory,
                       QgsVectorLayer)
from qgis.gui import QgsCodeEditorExpression  # noqa: E402
from qgis.PyQt import sip  # noqa: E402
from qgis.PyQt.QtCore import QMetaType  # noqa: E402
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.PyQt.QtWidgets import QComboBox, QLabel, QLineEdit  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch02 as c2  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch03)

P, DATA, GPKG, CRS, notes = c2.P, c2.DATA, c2.GPKG, c2.CRS, c2.notes
notes.clear()
VEHICLE = ("\"highway\" IN ('trunk', 'trunk_link', 'primary', 'primary_link', 'secondary', 'secondary_link',\n"
           "  'tertiary', 'tertiary_link', 'unclassified', 'residential', 'living_street', 'service', 'track')")
START_KODE = 5302023                     # RS Umum Daerah Waingapu: the start of the check


class Log(QgsProcessingFeedback):
    def reportError(self, text, fatal=False):
        notes.append(f"   GRASS error: {text.strip()[:200]}")

    def pushCommandInfo(self, text):
        if text.startswith(("v.clean", "v.net")):
            notes.append(f"   command: {text.strip()[:300]}")


def km_by(layer, field):
    d = QgsDistanceArea(); d.setSourceCrs(layer.crs(), P.transformContext()); d.setEllipsoid(P.ellipsoid())
    total = defaultdict(float)
    for f in layer.getFeatures():
        total[f[field]] += d.measureLength(f.geometry()) / 1000
    return sorted(total.items(), key=lambda kv: -kv[1])


def line_style(layer, colour, width=0.3):
    layer.setRenderer(QgsCategorizedSymbolRenderer())          # drop any old renderer first
    from qgis.core import QgsSingleSymbolRenderer
    layer.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"line_color": colour, "line_width": str(width)})))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def hide(*layers):
    for layer in layers:
        P.layerTreeRoot().findLayer(layer.id()).setItemVisibilityChecked(False)


def show(*layers):
    for layer in layers:
        P.layerTreeRoot().findLayer(layer.id()).setItemVisibilityChecked(True)


def look_at(rect):
    iface.mapCanvas().setExtent(rect)
    iface.mapCanvas().refresh()
    c2.settle(25, 0.2)


def start():
    c2.state()
    hide(c2.s.posm, c2.s.places, c2.s.desa)
    notes.append(f"chapter 2 state: layers {[l.name() for l in P.mapLayers().values()]}; project ellipsoid '{P.ellipsoid()}', "
                 f"distance units {P.distanceUnits().name}")


def roads_layer():
    layer = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=roads", "sumba_osm \u2014 roads", "ogr")
    P.addMapLayer(layer, False)
    P.layerTreeRoot().insertLayer(0, layer)
    layer.setName("osm_roads")
    s.osm_roads = layer
    layer.addExpressionField("$length / 1000", QgsField("km", QMetaType.Type.Double))
    t = c2.run("qgis:statisticsbycategories", INPUT=layer, VALUES_FIELD_NAME="km", CATEGORIES_FIELD_NAME=["highway"])
    t.setName("Statistics by category")
    P.addMapLayer(t)
    s.classes = t
    rows = sorted(((f["highway"], f["count"], f["sum"]) for f in t.getFeatures()), key=lambda r: -r[2])
    notes.append(f"statistics by highway: fields {t.fields().names()}; " + "; ".join(f"{h} {n} {v:.1f}" for h, n, v in rows))
    notes.append(f"osm_roads: {layer.featureCount()} ways, total {sum(r[2] for r in rows):.1f} km")


def vehicles():
    veh = c2.run("native:extractbyexpression", INPUT=s.osm_roads, EXPRESSION=VEHICLE)
    c2.write(veh, "roads_osm", drop=("km",))
    s.roads_osm = c2.load("roads_osm")
    line_style(s.roads_osm, "#555555", 0.26)
    hide(s.osm_roads)
    notes.append(f"roads_osm: {s.roads_osm.featureCount()} ways, CRS {s.roads_osm.crs().authid()}, fields {s.roads_osm.fields().names()}")


def dialog_run(name, alg, params, picture=None):
    """Open the dialog, click Run as a reader does, wait, and note what it loaded and what its Log says."""
    from qgis.PyQt.QtWidgets import QTextEdit
    before = set(P.mapLayers())
    d = processing.createAlgorithmDialog(alg, params)
    d.show()
    c2.settle(10, 0.1)
    d.runAlgorithm()
    c2.settle(30, 0.2)
    new = [P.mapLayer(i) for i in set(P.mapLayers()) - before]
    log = "\n".join(t.toPlainText() for t in d.findChildren(QTextEdit) if t.toPlainText())
    lines = [ln for ln in log.splitlines() if any(k in ln for k in ("ERROR", "rror", "not correctly", "Results", "completed", "Execution"))]
    notes.append(f"{name}: dialog run loaded {[(l.name(), l.featureCount(), l.isValid()) for l in new]}; log lines {lines[:12]}")
    if picture:
        d.grab().save(str(s.OUT / f"{picture}.png"))
    d.close()
    return {l.name(): l for l in new}


def question_dog():
    """A message box that waits for an answer: take its picture and its words, then close it."""
    from qgis.PyQt.QtCore import QTimer
    from qgis.PyQt.QtWidgets import QApplication, QMessageBox
    seen = [0]

    def look():
        top = QApplication.activeModalWidget()
        if top is not None and top.metaObject().className() == "QMessageBox":
            seen[0] += 1
            top.grab().save(str(s.OUT / f"ch03-question-{seen[0]}.png"))
            notes.append(f"QUESTION '{top.windowTitle()}': {[w.text() for w in top.findChildren(QLabel) if w.text()]}")
            sip.cast(top, QMessageBox).accept()
    s.qdog = QTimer()
    s.qdog.timeout.connect(look)
    s.qdog.start(3000)


def raw_components():
    out = dialog_run("v.net.components on roads_osm", "grass:v.net.components", {"input": s.roads_osm, "method": 0},
                     picture="03-components-log")
    s.raw = out["Network_Components_Line"]
    for name, v in out.items():
        if v is not s.raw:
            P.removeMapLayer(v.id())
    pieces = km_by(s.raw, "comp")
    notes.append(f"raw components: {len(pieces)}; largest {pieces[0][1]:.1f} km of {sum(v for _, v in pieces):.1f}")
    random.seed(3)
    cats = [QgsRendererCategory(c, QgsLineSymbol.createSimple({"line_color": "#%06x" % random.randint(0x202020, 0xd0d0d0),
                                                              "line_width": "0.6"}), str(c)) for c, _ in pieces]
    s.raw.setRenderer(QgsCategorizedSymbolRenderer("comp", cats))
    s.raw.triggerRepaint()
    hide(s.roads_osm, c2.s.pusk, c2.s.hosp)
    P.layerTreeRoot().findLayer(s.raw.id()).setExpanded(False)
    iface.setActiveLayer(s.raw)
    # Waingapu: around the hospital where the check starts
    h = next(c2.s.hosp.getFeatures(QgsFeatureRequest(QgsExpression(f'"kode" = {START_KODE}')))).geometry().asPoint()
    look_at(QgsRectangle(h.x() - 3000, h.y() - 1900, h.x() + 3000, h.y() + 1900))
    in_view = {f["comp"] for f in s.raw.getFeatures(QgsFeatureRequest(iface.mapCanvas().extent()))}
    notes.append(f"03-pieces: {len(in_view)} components drawn in the view around {START_KODE}")
    s.snap("03-pieces")


def cut():
    processing.run("native:splitwithlines", {"INPUT": s.roads_osm, "LINES": s.roads_osm,
                                             "OUTPUT": f"ogr:dbname='{GPKG}' table=\"roads_split\" (geom)"})
    s.split = sp = c2.load("roads_split")
    hide(sp)
    notes.append(f"Split with lines: {sp.featureCount()} lines")


def dialog_clean():
    c2.processing_dialog("03-clean", "grass:v.clean", {"input": s.split, "type": [1], "tool": [0, 6], "threshold": "0,0"})()


def clean():
    out = dialog_run("v.clean break,rmdupl", "grass:v.clean", {"input": s.split, "type": [1], "tool": [0, 6], "threshold": "0,0"})
    s.cleaned = out["Cleaned"]
    for v in out.values():
        if v is not s.cleaned:
            P.removeMapLayer(v.id())
    notes.append(f"Cleaned: {s.cleaned.featureCount()} lines, source {s.cleaned.source()[-40:]}, fields {s.cleaned.fields().names()}")
    hide(s.cleaned)


def dialog_components():
    c2.processing_dialog("03-components", "grass:v.net.components", {"input": s.cleaned, "method": 0})()


def components():
    out = dialog_run("v.net.components on Cleaned", "grass:v.net.components", {"input": s.cleaned, "method": 0})
    s.comp = out["Network_Components_Line"]
    for v in out.values():
        if v is not s.comp:
            P.removeMapLayer(v.id())


def join_pieces():
    pieces = km_by(s.comp, "comp")
    s.main_comp = pieces[0][0]
    notes.append(f"components: {len(pieces)}; largest comp {pieces[0][0]} {pieces[0][1]:.1f} km; next "
                 f"{[round(v, 1) for _, v in pieces[1:6]]}; cat distinct {len({f['cat'] for f in s.comp.getFeatures()})}")
    joined = c2.run("native:joinattributesbylocation", INPUT=s.cleaned, JOIN=s.comp, PREDICATE=[2], JOIN_FIELDS=["comp"],
                    METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    c2.write(joined, "roads")
    P.removeMapLayer(s.comp.id())
    if getattr(s, "raw", None) is not None:
        P.removeMapLayer(s.raw.id())
    P.removeMapLayer(s.cleaned.id())
    s.roads = c2.load("roads")
    r = QgsCategorizedSymbolRenderer("if(\"comp\" = %d, 'largest', 'other')" % s.main_comp, [
        QgsRendererCategory("largest", QgsLineSymbol.createSimple({"line_color": "#7a7a7a", "line_width": "0.26"}), "largest"),
        QgsRendererCategory("other", QgsLineSymbol.createSimple({"line_color": "#d7191c", "line_width": "0.9"}), "other")])
    s.roads.setRenderer(r)
    s.roads.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.roads.id())
    s.roads.addExpressionField("$length / 1000", QgsField("km", QMetaType.Type.Double))
    t = c2.run("qgis:statisticsbycategories", INPUT=s.roads, VALUES_FIELD_NAME="km", CATEGORIES_FIELD_NAME=["comp"])
    t.setName("Statistics by category")
    for old in P.mapLayersByName("Statistics by category"):
        P.removeMapLayer(old.id())
    P.addMapLayer(t)
    s.comp_stats = t
    rows = sorted(((f["comp"], f["count"], f["sum"]) for f in t.getFeatures()), key=lambda r: -r[2])
    notes.append(f"roads: {s.roads.featureCount()} lines, fields {s.roads.fields().names()}; per comp " +
                 "; ".join(f"{c} {n} {v:.2f}" for c, n, v in rows))


def network_map():
    show(c2.s.pusk, c2.s.hosp)
    iface.setActiveLayer(s.roads)
    look_at(c2.s.kab.extent().buffered(4000))
    s.snap("03-network")


def gap():
    v = processing.run("native:validatenetwork", {"INPUT": s.roads, "TOLERANCE_NODE_SEGMENT": 20, "ENDPOINTS_ONLY": True,
                                                  "OUTPUT_INVALID_NETWORK": "TEMPORARY_OUTPUT",
                                                  "OUTPUT_INVALID_NODES": "TEMPORARY_OUTPUT"})
    nodes = v["OUTPUT_INVALID_NODES"]
    nodes.setName("Invalid network nodes")
    P.addMapLayer(nodes)
    s.nodes = nodes
    sym = QgsLineSymbol.createSimple({"line_color": "#2c7bb6", "line_width": "1.2"})
    nodes.renderer().setSymbol(sym)
    nodes.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(nodes.id())
    errs = [f["error"] for f in nodes.getFeatures()]
    notes.append(f"Validate network 20 m end points only: {v['COUNT_INVALID_NODES']} nodes, geometry "
                 f"{nodes.geometryType().name}, fields {nodes.fields().names()}; first {errs[:3]}")
    import gapkind
    k = gapkind.kinds(nodes, s.roads)
    notes.append(f"kinds: {dict(Counter(kind for _, kind in k))}")
    gaps = sorted((f for f, kind in k if kind == "gap"), key=lambda f: f.geometry().length())
    target = gaps[len(gaps) // 2]                       # a gap of middle length, seen from close
    c = target.geometry().centroid().asPoint()
    look_at(QgsRectangle(c.x() - 120, c.y() - 75, c.x() + 120, c.y() + 75))
    notes.append(f"03-gap: '{target['error']}' at {c.x():.0f} {c.y():.0f}")
    hide(c2.s.pusk, c2.s.hosp)
    s.snap("03-gap")


def check():
    h = next(c2.s.hosp.getFeatures(QgsFeatureRequest(QgsExpression(f'"kode" = {START_KODE}'))))
    pt = h.geometry().asPoint()
    sa = processing.run(
        "native:serviceareafrompoint", {"INPUT": s.roads, "STRATEGY": 0, "DEFAULT_DIRECTION": 2, "TOLERANCE": 0,
                                        "START_POINT": f"{pt.x()},{pt.y()} [EPSG:9490]", "TRAVEL_COST2": 1000000,
                                        "INCLUDE_BOUNDS": False, "OUTPUT_LINES": "TEMPORARY_OUTPUT"})["OUTPUT_LINES"]
    notes.append(f"service area from {h['nama']}: '{sa.name()}' {sa.featureCount()} features, fields {sa.fields().names()}")
    dis = c2.run("native:dissolve", INPUT=sa)
    dis.setName("Dissolved")
    P.addMapLayer(dis)
    s.dis = dis
    line_style(dis, "#2c7bb6", 0.4)
    notes.append(f"dissolved: {dis.featureCount()} feature")
    hide(s.nodes)
    expression = "round($length / 1000, 1)"

    def look(dialog):
        dialog.resize(1000, 640)
        dialog.findChild(QLineEdit, "mOutputFieldNameLineEdit").setText("km")
        editor = sip.cast(c2.find(dialog, "QgsCodeEditorExpression")[0], QgsCodeEditorExpression)
        editor.setText(expression)
        c2.settle(20)
        preview = [lb.text() for p in c2.find(dialog, "QgsExpressionPreviewWidget") for lb in p.findChildren(QLabel) if lb.text()]
        notes.append(f"03-check: '{dialog.windowTitle()}' preview {preview}")
    iface.setActiveLayer(dis)
    s.snap_dialog("03-check", lambda: iface.actionOpenFieldCalculator().trigger(), look)


def ui_labels():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtWidgets import QCheckBox
    for alg in ("grass:v.clean", "grass:v.net.components", "native:splitwithlines", "native:validatenetwork",
                "native:serviceareafrompoint", "native:dissolve", "qgis:statisticsbycategories"):
        a_ = QgsApplication.processingRegistry().algorithmById(alg)
        d = processing.createAlgorithmDialog(alg, {})
        d.show()
        c2.settle(5)
        notes.append(f"{alg}: name '{a_.displayName()}', group '{a_.group()}'; labels "
                     + str([x.text() for x in d.findChildren(QLabel) if x.isVisible() and x.text() and len(x.text()) < 90])
                     + " checks " + str([x.text() for x in d.findChildren(QCheckBox) if x.isVisible()])
                     + " params " + str([(q.name(), q.description(), q.defaultValue()) for q in a_.parameterDefinitions()]))
        for name in ("tool", "method", "type", "STRATEGY", "DEFAULT_DIRECTION"):
            q = a_.parameterDefinition(name)
            if q is not None and hasattr(q, "options"):
                notes.append(f"   {name} options {q.options()}")
        d.close()


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch03-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


def state():
    """Everything Chapter 3 builds, without its pictures: where Chapter 4 starts (shots_ch04.py calls this)."""
    start()
    roads_layer()
    vehicles()
    cut()
    clean()
    components()
    join_pieces()
    for name in ("osm_roads", "roads_osm", "roads_split", "Statistics by category"):
        for layer in P.mapLayersByName(name):
            P.removeMapLayer(layer.id())


STAT_HIDE = ("fid", "unique", "min", "max", "range", "mean", "median", "stddev", "minority", "majority", "q1", "q3", "iqr")
if os.environ.get("SHOT_NAME", "ch03") == "ch03":
  s.run("ch03", [s.light, question_dog, start, write_notes, roads_layer,
                 c2.table("03-classes", "classes", size=(430, 650), sort="\"sum\" DESC", hide=STAT_HIDE),
                 c2.close_tables, vehicles, write_notes, raw_components, write_notes, cut, dialog_clean, clean,
                 dialog_components, components, write_notes, join_pieces, write_notes,
                 network_map, gap, write_notes, check, ui_labels, write_notes])

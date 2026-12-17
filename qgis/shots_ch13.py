"""Screenshots of Chapter 13: the pustu from the OSM health layer, the model in the Model Designer, the model's dialog
with Iterate over this layer, and the people still beyond the limit with each pustu upgraded.
Run with: SHOT_TIMEOUT=4800 python qgis/shoot.py ch13 (SHOT_ONLY=designer retakes only the Model Designer picture)

The project starts where Chapter 10 ends: shots_ch10.state() builds it again without pictures (Chapters 11 and 12 add
nothing this chapter needs). The model is built by qgis/model_ch13.py, the same code qgis/check_ch13.py runs. The
scenario also writes figures/raw/ch13-checks.txt: what the dialogs say and what QGIS did.
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsFillSymbol, QgsGraduatedSymbolRenderer, QgsMarkerSymbol, QgsPalLayerSettings,  # noqa: E402
                       QgsProcessingContext, QgsProcessingFeedback, QgsProcessingOutputLayerDefinition,
                       QgsRendererRange, QgsSingleSymbolRenderer, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch10 as c10  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch13)

import model_ch13 as mc  # noqa: E402  (in SHOT_LIB, the qgis folder)

c9, c8, c7 = c10.c9, c10.c8, c10.c7
c5, c4, c2, c3 = c10.c5, c10.c4, c10.c2, c10.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
PUSTU = "regexp_match(lower(\"name\"), 'pustu|pembantu')"
BEYOND = [(0, 770, "#1a9850", "under 770"), (770, 790, "#91cf60", "770 to 790"), (790, 807.4, "#fee08b", "790 to 807"),
          (807.4, 100000, "#bdbdbd", "807.5: no change")]


def begin():
    c10.state()
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten",):
            c4.hide(lyr)
    s.over13 = c9.layer("over_puskesmas")
    notes.append(f"chapter 10 state done; over_puskesmas {s.over13.width()} x {s.over13.height()}, {s.over13.crs().authid()}")


def pustu():
    health = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=health", "health", "ogr")
    assert health.isValid()
    c2.write(c2.run("native:extractbyexpression", INPUT=health, EXPRESSION=PUSTU), "pustu")
    s.pustu = c2.load("pustu")
    c2.write(c2.run("native:joinbynearest", INPUT=s.pustu, INPUT_2=s.pk, FIELDS_TO_COPY=["nama", "karakteristik_wilayah"],
                    NEIGHBORS=1, PREFIX="pk_"), "pustu_limit")
    s.pustu_limit = c2.load("pustu_limit")
    for name, expr in (("pustu_remote", c10.REMOTE), ("pustu_other", c10.OTHER)):
        c2.write(c2.run("native:extractbyexpression", INPUT=s.pustu_limit,
                        EXPRESSION=expr.replace('"karakteristik', '"pk_karakteristik')), name)
        setattr(s, name, c2.load(name))
    for lyr in (s.pustu, s.pustu_limit, s.pustu_remote, s.pustu_other):
        c4.hide(lyr)
    notes.append(f"pustu {s.pustu.featureCount()}; pustu_limit fields {s.pustu_limit.fields().names()}; "
                 f"pustu_remote {s.pustu_remote.featureCount()}, pustu_other {s.pustu_other.featureCount()}")


def pustu_map():
    s.kab.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.4"})))
    c2.marker(s.pk, "#2b83ba", 3.0)
    c2.marker(s.pustu, "#d7191c", 3.0, "triangle")
    c4.show(s.kab, s.pk, s.pustu)
    c5.on_top(s.pk)
    c5.on_top(s.pustu)
    iface.setActiveLayer(s.pustu)
    c5.island_view()
    s.snap("13-pustu")


def designer():
    from qgis.gui import QgsModelDesignerDialog
    from qgis.PyQt.QtWidgets import QGraphicsView
    m = mc.build_model()
    c2.HOME.mkdir(parents=True, exist_ok=True)
    s.model_path = c2.HOME / "pustu_upgrade.model3"
    assert m.toFile(str(s.model_path))
    d = QgsModelDesignerDialog(iface.mainWindow())
    d.setModel(m)
    d.resize(1500, 1000)
    d.show()
    c2.settle(20, 0.1)
    from qgis.gui import QgsMessageBar
    for bar in d.findChildren(QgsMessageBar):     # "created in an older QGIS version": a model built in code has no version
        notes.append(f"13-model: message bar with {len(bar.items())} message(s) cleared")
        bar.clearWidgets()
    c2.settle(10, 0.1)
    view = d.findChild(QGraphicsView)          # QgsModelGraphicsView is not in the Python API
    scene = view.scene()
    from qgis.PyQt.QtCore import Qt
    view.fitInView(scene.itemsBoundingRect().adjusted(-30, -30, 30, 30), Qt.AspectRatioMode.KeepAspectRatio)
    c2.settle(20, 0.1)
    d.grab().save(str(s.OUT / "13-model.png"))
    notes.append(f"13-model: '{d.windowTitle()}', {len(scene.items())} scene items; steps {sorted(m.childAlgorithms())}; "
                 f"saved {s.model_path.name} {s.model_path.stat().st_size} bytes")
    d.hide()                                       # close() could ask whether to save the model
    d.deleteLater()


def dialog_run():
    from qgis.PyQt.QtWidgets import QComboBox, QLabel, QToolButton
    m = mc.build_model()
    d = processing.createAlgorithmDialog(m, {"candidate": s.pustu_remote.id(), "friction": c9.s.dry.id(),
                                             "seconds_past_the_limit_now": s.over13.id(), "limit_for_the_candidate_seconds": 7200, "population": s.pop.id()})
    d.setMinimumSize(1000, 760)
    d.resize(1000, 760)
    d.show()
    c2.settle(20, 0.1)
    for b in d.findChildren(QToolButton):
        if b.isCheckable() and "Iterate" in b.toolTip():
            b.setChecked(True)                     # what the reader switches on
    c2.settle(10, 0.1)
    labels = [w.text() for w in d.findChildren(QLabel) if w.isVisible() and w.text() and len(w.text()) < 100]
    combos = [c.currentText() for c in d.findChildren(QComboBox) if c.isVisible()]
    tips = [(b.toolTip(), b.isChecked()) for b in d.findChildren(QToolButton) if b.isVisible() and b.isCheckable()]
    notes.append(f"13-run: '{d.windowTitle()}' labels {labels}; combos {combos}; checkable tool buttons {tips}")
    d.grab().save(str(s.OUT / "13-run.png"))
    d.close()


def iterate():
    """What the dialog does with Iterate over this layer switched on."""
    from processing.gui.AlgorithmExecutor import executeIterating
    m = mc.build_model()
    files = []
    for lyr, limit, tag in ((s.pustu_remote, 7200, "remote"), (s.pustu_other, 3600, "other")):
        params = {"candidate": lyr.id(), "friction": c9.s.dry.id(), "seconds_past_the_limit_now": s.over13.id(), "limit_for_the_candidate_seconds": limit,
                  "population": s.pop.id(),
                  mc.OVER: QgsProcessingOutputLayerDefinition(str(DATA / f"over_{tag}.tif")),
                  mc.RESULT: QgsProcessingOutputLayerDefinition(str(DATA / f"result_{tag}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(P)
        ok = executeIterating(m, params, "candidate", ctx, QgsProcessingFeedback())
        got = sorted(DATA.glob(f"result_{tag}*.gpkg"))
        notes.append(f"iterate pustu_{tag} limit {limit}: ok {ok}; {len(got)} files {[f.name for f in got[:3]]}")
        files += got
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in files], CRS="EPSG:9490")
    c2.write(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), "pustu_results")   # Chapter 12: fid repeats
    s.results = c2.load("pustu_results")
    rows = sorted((f["beyond"], f["name"]) for f in s.results.getFeatures())
    notes.append(f"pustu_results {s.results.featureCount()}: fewest {rows[:5]}; most {rows[-1]}")


def results_map():
    ranges = []
    for lo, hi, colour, label in BEYOND:
        sym = QgsMarkerSymbol.createSimple({"name": "triangle", "color": colour, "outline_color": "#000000", "size": "4"})
        ranges.append(QgsRendererRange(lo, hi, sym, label))
    s.results.setRenderer(QgsGraduatedSymbolRenderer("beyond", ranges))
    lab = QgsPalLayerSettings()
    lab.fieldName = 'if("beyond" < 790, "name", \'\')'
    lab.isExpression = True
    fmt = QgsTextFormat()
    fmt.setSize(9)
    buf = fmt.buffer()
    buf.setEnabled(True)
    buf.setSize(1)
    fmt.setBuffer(buf)
    lab.setFormat(fmt)
    s.results.setLabeling(QgsVectorLayerSimpleLabeling(lab))
    s.results.setLabelsEnabled(True)
    s.results.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.results.id())
    c4.hide(s.pustu)
    c4.show(s.results, s.pk, s.kab)
    c5.on_top(s.results)
    iface.setActiveLayer(s.results)
    c5.island_view()
    s.snap("13-results")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch13-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


def write_designer_notes():
    (s.OUT / "ch13-designer-checks.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch13") == "ch13" and os.environ.get("SHOT_ONLY") == "designer":
    # SHOT_ONLY=designer: only the picture of the Model Designer, which needs no layers (log ch13-designer.log)
    s.run("ch13-designer", [s.light, designer, write_designer_notes])
elif os.environ.get("SHOT_NAME", "ch13") == "ch13":
    s.run("ch13", [s.light, c3.question_dog, begin, write_notes, pustu, pustu_map, write_notes, designer, dialog_run,
                   write_notes, iterate, write_notes, results_map,
                   c2.table("13-table", "results", None, (1250, 560),
                            ("fid", "osm_type", "amenity", "healthcare", "operator", "n", "distance", "feature_x",
                             "feature_y", "nearest_x", "nearest_y", "path"), "beyond"),
                   write_notes])

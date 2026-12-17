"""Screenshots of Chapter 2: the SIRS hospitals on the map (one far away), Geometry by expression that moves it, the
hospitals with their kabupaten, the puskesmas of OpenStreetMap, the name match in the field calculator, the source of
every puskesmas, the map of all facilities, and the check. Run with: python qgis/shoot.py ch02

The project starts where Chapter 1 ends (sumba.gpkg in EPSG:9490 with the boundaries and the puskesmas list, the
project variables). The scenario also writes figures/raw/ch02-checks.txt: what the dialogs say and what QGIS did.
"""
import os
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform,  # noqa: E402
                       QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest, QgsField,
                       QgsMarkerSymbol, QgsProject, QgsRendererCategory, QgsVectorFileWriter, QgsVectorLayer)
from qgis.gui import QgsAttributeTableFilterModel, QgsCodeEditorExpression, QgsDualView  # noqa: E402
from qgis.PyQt import sip  # noqa: E402
from qgis.PyQt.QtCore import QMetaType, Qt, QTimer  # noqa: E402
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.PyQt.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QWidget  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402

SAMPLE = Path(os.environ["SHOT_LIB"]).parent / "sample-data"
HOME = s.WORK / "sumba"
DATA = HOME / "data"
GPKG = DATA / "sumba.gpkg"
CRS = QgsCoordinateReferenceSystem("EPSG:9490")
P = QgsProject.instance()

# the expressions of the chapter; qgis/check_ch02.py runs the same ones
FIX_HOSPITAL = "if(\"kode\" = 5317002, geometry(get_feature('osm_places', 'name', 'Tambolaka')), $geometry)"
PUSKESMAS_OSM = ("regexp_match(lower(\"name\"), '^(puskesmas|puskemas|pkm)\\\\b')\n"
                 "AND NOT regexp_match(lower(\"name\"), 'pembantu')")
KEY_OSM = "regexp_replace(regexp_replace(lower(\"name\"), '^(puskesmas|puskemas|pkm)', ''), '[^a-z]', '')"
KEY_PLACE = "regexp_replace(lower(\"name\"), '[^a-z]', '')"
KEY_KMK = "regexp_replace(lower(\"nama\"), '[^a-z]', '')"
TARGET = ("regexp_replace(lower(coalesce(\n"
          "  nullif(regexp_substr(\"alamat\", '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)'), ''),\n"
          "  \"nama\")), '[^a-z]', '')")
BY_NAME = ("array_first(aggregate('puskesmas_osm', 'array_agg', \"osm_id\",\n"
           "  filter:= \"kabupaten\" = attribute(@parent, 'kabupaten')\n"
           "           AND levenshtein(\"key\", attribute(@parent, 'key')) <= 2,\n"
           "  order_by:= levenshtein(\"key\", attribute(@parent, 'key'))))")
ALONE = ("if(aggregate(@layer, 'count', \"kode\",\n"
         "      filter:= \"kecamatan\" = attribute(@parent, 'kecamatan')) = 1,\n"
         "   array_first(aggregate('puskesmas_osm', 'array_agg', \"osm_id\",\n"
         "      filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan')))),\n"
         "   NULL)")
OSM_MATCH = f"coalesce({BY_NAME},\n{ALONE})"
PLACE = ("array_first(aggregate('places', 'array_agg', \"osm_id\",\n"
         "  filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan'))\n"
         "           AND (levenshtein(\"key\", attribute(@parent, 'target')) <= 2\n"
         "                OR levenshtein(\"key\", attribute(@parent, 'key')) <= 2)))")
DESA = ("array_first(aggregate('desa', 'array_agg', \"desa_kemendagri\",\n"
        "  filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan'))\n"
        "           AND levenshtein(regexp_replace(lower(\"desa\"), '[^a-z]', ''),\n"
        "                           attribute(@parent, 'target')) <= 2))")
SOURCE = ("CASE\n  WHEN \"osm_match\" IS NOT NULL THEN 'osm'\n  WHEN \"place_match\" IS NOT NULL THEN 'place'\n"
          "  WHEN \"desa_match\" IS NOT NULL THEN 'desa'\n  ELSE 'kecamatan'\nEND")
POINT = ("CASE\n"
         "  WHEN \"source\" = 'osm' THEN geometry(get_feature('puskesmas_osm', 'osm_id', \"osm_match\"))\n"
         "  WHEN \"source\" = 'place' THEN geometry(get_feature('places', 'osm_id', \"place_match\"))\n"
         "  WHEN \"source\" = 'desa' THEN point_on_surface(geometry(get_feature('desa', 'desa_kemendagri', \"desa_match\")))\n"
         "  ELSE point_on_surface(geometry(get_feature('kecamatan', 'kecamatan', upper(\"kecamatan\"))))\n"
         "END")
LIMIT = ("if(\"karakteristik_wilayah\" IN ('Terpencil', 'Sangat Terpencil'),\n   @max_puskesmas_remote_min,\n"
         "   @max_puskesmas_min)")
OUTSIDE = "upper(\"kecamatan\") <> \"in_kecamatan\""
COLOURS = {"osm": "#1b7837", "place": "#2166ac", "desa": "#e08214", "kecamatan": "#b2182b"}
notes = []
s.tables = []


def find(parent, cls):
    return [w for w in parent.findChildren(QWidget) if w.metaObject().className() == cls]


def settle(n=10, pause=0.1):
    for _ in range(n):
        QApplication.processEvents()
        time.sleep(pause)


def write(layer, name, crs=CRS, drop=()):
    o = QgsVectorFileWriter.SaveVectorOptions()
    o.attributes = [i for i, f in enumerate(layer.fields()) if f.name() not in drop]
    o.driverName = "GPKG"
    o.layerName = name
    o.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer if GPKG.exists()
                              else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile)
    if crs is not None and layer.crs().isValid():
        o.ct = QgsCoordinateTransform(layer.crs(), crs, P)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(GPKG), P.transformContext(), o)
    assert err[0] == QgsVectorFileWriter.WriterError.NoError, err


def load(name):
    for old in P.mapLayersByName(name):
        P.removeMapLayer(old.id())
    layer = QgsVectorLayer(f"{GPKG}|layername={name}", name, "ogr")
    assert layer.isValid(), name
    P.addMapLayer(layer)
    return layer


def run(alg, **params):
    params.setdefault("OUTPUT", "TEMPORARY_OUTPUT")
    return processing.run(alg, params)["OUTPUT"]


def add_field(layer, name, expression, ftype):
    """What the field calculator does with Create a new field on a GeoPackage layer, then Save Layer Edits."""
    t = {"text": QMetaType.Type.QString, "int64": QMetaType.Type.LongLong, "double": QMetaType.Type.Double}[ftype]
    layer.startEditing()
    layer.addAttribute(QgsField(name, t))
    layer.updateFields()
    idx = layer.fields().indexOf(name)
    e = QgsExpression(expression)
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    e.prepare(ctx)
    for f in layer.getFeatures():
        ctx.setFeature(f)
        layer.changeAttributeValue(f.id(), idx, e.evaluate(ctx))
    assert layer.commitChanges(), layer.commitErrors()


def watchdog():
    """If a dialog is waiting, save its picture and its texts every 10 seconds."""
    def look():
        top = QApplication.activeModalWidget()
        if top is not None and top.metaObject().className() == "QMessageBox":
            top.grab().save(str(s.OUT / "ch02-question.png"))
            texts = [w.text() for w in top.findChildren(QLabel) if w.text()]
            notes.append(f"QUESTION '{top.windowTitle()}': {texts}")
    s.dog = QTimer()
    s.dog.timeout.connect(look)
    s.dog.start(10000)


def chapter1():
    """The end of Chapter 1: sumba.gpkg in EPSG:9490 and the project with its variables."""
    DATA.mkdir(parents=True)
    for f in SAMPLE.iterdir():
        if f.suffix != ".py" and f.is_file():
            shutil.copy(f, DATA)
    iface.messageBar().clearWidgets()
    iface.newProject()
    P.setCrs(CRS)
    for name in ("kabupaten", "kecamatan", "desa"):
        write(QgsVectorLayer(f"{DATA / 'sumba_boundaries.gpkg'}|layername={name}", name, "ogr"), name)
    write(QgsVectorLayer((DATA / "puskesmas_kmk_2024.csv").as_uri() + "?type=csv&detectTypes=yes&geomType=none", "k",
                         "delimitedtext"), "puskesmas_kmk", crs=None)
    s.desa, s.kec, s.kab = load("desa"), load("kecamatan"), load("kabupaten")
    s.kmk = load("puskesmas_kmk")
    s.kmk.addExpressionField(LIMIT, QgsField("limit_min", QMetaType.Type.Int))
    QgsExpressionContextUtils.setProjectVariables(P, {"max_puskesmas_min": 60, "max_puskesmas_remote_min": 120,
                                                      "max_hospital_min": 120})
    meta = P.metadata()
    meta.setAuthor("")                                  # the author comes from the computer's user name: keep it out
    P.setMetadata(meta)
    for layer, fill, line in ((s.kab, None, "#4d4d4d"), (s.kec, "#efe9d8", "#a89f88"), (s.desa, None, None)):
        sym = layer.renderer().symbol()
        if fill:
            sym.setColor(QColor(fill))
        else:
            sym.setColor(QColor(0, 0, 0, 0))
        if line:
            sym.symbolLayer(0).setStrokeColor(QColor(line))
        layer.triggerRepaint()
        iface.layerTreeView().refreshLayerSymbology(layer.id())
    root = P.layerTreeRoot()
    root.findLayer(s.desa.id()).setItemVisibilityChecked(False)
    P.write(str(HOME / "sumba.qgz"))
    notes.append(f"chapter 1 state: project CRS {P.crs().authid()}, layers {[l.name() for l in P.mapLayers().values()]}")


def marker(layer, colour, size=3.2, shape="circle"):
    sym = QgsMarkerSymbol.createSimple({"name": shape, "color": colour, "outline_color": "#ffffff", "size": str(size)})
    layer.renderer().setSymbol(sym)
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def load_sirs():
    uri = (DATA / "hospitals_sirs.csv").as_uri() + "?type=csv&detectTypes=yes&xField=lon&yField=lat&crs=EPSG:4326&geomType=point"
    s.sirs = QgsVectorLayer(uri, "hospitals_sirs", "delimitedtext")
    P.addMapLayer(s.sirs)
    marker(s.sirs, "#000000", 3.0, "square")
    iface.setActiveLayer(s.sirs)
    iface.zoomToActiveLayer()
    settle(15, 0.2)
    e = iface.mapCanvas().extent()
    notes.append(f"hospitals_sirs: {s.sirs.featureCount()} points, CRS {s.sirs.crs().authid()}, fields {s.sirs.fields().names()}; "
                 f"canvas after Zoom to Layer {e.xMinimum():.0f} {e.yMinimum():.0f} {e.xMaximum():.0f} {e.yMaximum():.0f}")
    s.snap("02-sirs")


def load_osm():
    for name in ("places", "health"):
        layer = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername={name}", f"sumba_osm \u2014 {name}", "ogr")
        P.addMapLayer(layer, False)
        P.layerTreeRoot().insertLayer(0, layer)
        layer.setName(f"osm_{name}")
        setattr(s, f"osm_{name}", layer)
        P.layerTreeRoot().findLayer(layer.id()).setItemVisibilityChecked(False)
    notes.append(f"osm layers: places {s.osm_places.featureCount()}, health {s.osm_health.featureCount()}")


def processing_dialog(name, alg, params):
    """Open the dialog of a Processing tool with its parameters filled in, take its picture, and close it."""
    def step():
        dialog = processing.createAlgorithmDialog(alg, params)
        dialog.show()
        settle(10, 0.1)
        dialog.resize(1000, 600)
        for edit in dialog.findChildren(QLineEdit):
            edit.setCursorPosition(0)
        settle(10, 0.1)
        labels = [w.text() for w in dialog.findChildren(QLabel) if w.isVisible() and w.text() and len(w.text()) < 100]
        edits = [w.text() for w in dialog.findChildren(QLineEdit) if w.isVisible() and w.text()]
        combos = [c.currentText() for c in dialog.findChildren(QComboBox) if c.isVisible()]
        notes.append(f"{name}: '{dialog.windowTitle()}' labels {labels}; edits {edits}; combos {combos}")
        dialog.grab().save(str(s.OUT / f"{name}.png"))
        dialog.close()
    step.__name__ = "dialog_" + name.replace("-", "_")
    return step


def hospitals():
    fixed = run("native:geometrybyexpression", INPUT=s.sirs, OUTPUT_GEOMETRY=2, WITH_Z=False, WITH_M=False,
                EXPRESSION=FIX_HOSPITAL)
    notes.append(f"Geometry by expression output: name '{fixed.name()}', CRS {fixed.crs().authid()}, extent {fixed.extent().toString(4)}")
    joined = run("native:joinattributesbylocation", INPUT=fixed, JOIN=s.kab, PREDICATE=[5], JOIN_FIELDS=["kabupaten"],
                 METHOD=1, DISCARD_NONMATCHING=False, PREFIX="in_")
    notes.append(f"Join attributes by location output: name '{joined.name()}', fields {joined.fields().names()}")
    write(joined, "hospitals")
    P.removeMapLayer(s.sirs.id())
    s.hosp = load("hospitals")
    add_field(s.hosp, "source", "if(\"kode\" = 5317002, 'capital', 'sirs')", "text")
    marker(s.hosp, "#000000", 3.0, "square")
    notes.append("hospitals: " + " | ".join(f"{f['nama']}: {f['kabupaten']} / {f['in_kabupaten']} / {f['source']}"
                                             for f in s.hosp.getFeatures()))
    notes.append(f"filter \"kabupaten\" <> \"in_kabupaten\" keeps {sum(1 for _ in s.hosp.getFeatures(QgsFeatureRequest(QgsExpression('\"kabupaten\" <> \"in_kabupaten\"'))))}")


def dual(dialog):
    return sip.cast(find(dialog, "QgsDualView")[0], QgsDualView)


def table(name, layer_attr, filter_text=None, size=(1250, 520), hide=(), sort=None):
    def step():
        for d in s.tables:
            d.close()
        layer = getattr(s, layer_attr)
        if hide:
            config = layer.attributeTableConfig()
            cols = config.columns()
            for c in cols:
                c.hidden = c.name in hide
            config.setColumns(cols)
            layer.setAttributeTableConfig(config)
        dialog = iface.showAttributeTable(layer)
        s.tables = [dialog]
        view = dual(dialog)
        if filter_text:
            ids = [f.id() for f in layer.getFeatures(QgsFeatureRequest(QgsExpression(filter_text)))]
            view.setFilteredFeatures(ids)
            view.setFilterMode(QgsAttributeTableFilterModel.FilterMode.ShowFilteredList)
        if sort:
            if sort.endswith(" DESC"):                  # biggest first
                view.setSortExpression(sort[:-5], Qt.SortOrder.DescendingOrder)
            else:
                view.setSortExpression(sort)
        settle()
        dialog.window().resize(*size)              # a new profile restores a small size after the first show
        dialog.resize(*size)
        settle()
        view.tableView().resizeColumnsToContents()
        settle(5)
        dialog.grab().save(str(s.OUT / f"{name}.png"))
        model = view.tableView().model()
        heads = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        rows = [" | ".join(str(model.index(r, c).data()) for c in range(model.columnCount())) for r in range(min(5, model.rowCount()))]
        notes.append(f"{name}: title '{dialog.windowTitle()}', {model.rowCount()} rows; columns {heads}; rows: {rows}")
    step.__name__ = "table_" + name.replace("-", "_")
    return step


def close_tables():
    for d in s.tables:
        d.close()
    s.tables = []


def osm_puskesmas():
    cand = run("native:extractbyexpression", INPUT=s.osm_health, EXPRESSION=PUSKESMAS_OSM)
    notes.append(f"Extract by expression output '{cand.name()}': {cand.featureCount()}")
    cand = run("native:joinattributesbylocation", INPUT=cand, JOIN=s.kec, PREDICATE=[5],
               JOIN_FIELDS=["kecamatan", "kabupaten"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    write(cand, "puskesmas_osm")
    s.posm = load("puskesmas_osm")
    add_field(s.posm, "key", KEY_OSM, "text")
    marker(s.posm, "#1b7837", 2.4)
    keys = Counter(f["key"] for f in s.posm.getFeatures())
    notes.append(f"puskesmas_osm: {s.posm.featureCount()}, fields {s.posm.fields().names()}; keys more than once {dict((k, v) for k, v in keys.items() if v > 1)}")
    pl = run("native:joinattributesbylocation", INPUT=s.osm_places, JOIN=s.kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan"],
             METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    write(pl, "places")
    s.places = load("places")
    add_field(s.places, "key", KEY_PLACE, "text")
    P.layerTreeRoot().findLayer(s.places.id()).setItemVisibilityChecked(False)
    notes.append(f"places: {s.places.featureCount()}, fields {s.places.fields().names()}")


def kmk_fields():
    for name, expr, t in (("key", KEY_KMK, "text"), ("target", TARGET, "text")):
        add_field(s.kmk, name, expr, t)
    notes.append("targets: " + ", ".join(f"{f['nama']}={f['target']}" for f in s.kmk.getFeatures()))


def calculator(name, layer_attr, expression, feature=None, field=None, ftype=None):
    """Open the field calculator on a layer, fill in a new field and its expression, pick a feature, read the preview."""
    def step():
        layer = getattr(s, layer_attr)
        iface.setActiveLayer(layer)

        def look(dialog):
            dialog.resize(1100, 720)
            if field:
                dialog.findChild(QLineEdit, "mOutputFieldNameLineEdit").setText(field)
            combo = dialog.findChild(QComboBox, "mOutputFieldTypeComboBox")
            offered = [combo.itemText(i) for i in range(combo.count())]
            notes.append(f"{name}: types offered {offered}")
            if ftype:
                combo.setCurrentIndex(next(i for i, t in enumerate(offered) if ftype in t))
            editor = sip.cast(find(dialog, "QgsCodeEditorExpression")[0], QgsCodeEditorExpression)
            editor.setText(expression)
            if feature is not None:
                from qgis.gui import QgsFeaturePickerWidget
                fid = next(f.id() for f in layer.getFeatures(QgsFeatureRequest(QgsExpression(feature))))
                picker = sip.cast(find(dialog, "QgsFeaturePickerWidget")[0], QgsFeaturePickerWidget)
                picker.setFeature(fid)
            settle(20)
            preview = [lb.text() for p in find(dialog, "QgsExpressionPreviewWidget") for lb in p.findChildren(QLabel) if lb.text()]
            boxes = [(b.text(), b.isChecked()) for b in dialog.findChildren(QAbstractButton) if b.isVisible() and b.text() and b.isCheckable()]
            notes.append(f"{name}: '{dialog.windowTitle()}' preview {preview}; type {combo.currentText()}; offered {offered}; checkable {boxes}")
        s.snap_dialog(name, lambda: iface.actionOpenFieldCalculator().trigger(), look)
    step.__name__ = "calc_" + name.replace("-", "_")
    return step


def kmk_match():
    add_field(s.kmk, "osm_match", OSM_MATCH, "int64")
    add_field(s.kmk, "place_match", f"if(\"osm_match\" IS NULL, {PLACE}, NULL)", "int64")
    add_field(s.kmk, "desa_match", f"if(\"osm_match\" IS NULL AND \"place_match\" IS NULL, {DESA}, NULL)", "text")
    add_field(s.kmk, "source", SOURCE, "text")
    notes.append(f"source: {dict(Counter(f['source'] for f in s.kmk.getFeatures()))}")


def points():
    pts = run("native:geometrybyexpression", INPUT=s.kmk, OUTPUT_GEOMETRY=2, WITH_Z=False, WITH_M=False, EXPRESSION=POINT)
    notes.append(f"points: '{pts.name()}' {pts.featureCount()} features, CRS '{pts.crs().authid()}', valid {pts.crs().isValid()}")
    pts = run("native:assignprojection", INPUT=pts, CRS=CRS)
    pts = run("native:joinattributesbylocation", INPUT=pts, JOIN=s.kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan", "kabupaten"],
              METHOD=1, DISCARD_NONMATCHING=False, PREFIX="in_")
    notes.append(f"joined points fields {pts.fields().names()}")
    write(pts, "puskesmas", drop=("limit_min",))
    s.pusk = load("puskesmas")
    s.pusk.addExpressionField(LIMIT, QgsField("limit_min", QMetaType.Type.Int))
    notes.append(f"limit_min on puskesmas: {dict(Counter(f['limit_min'] for f in s.pusk.getFeatures()))}")
    cats = [QgsRendererCategory(v, QgsMarkerSymbol.createSimple({"name": "circle", "color": c, "outline_color": "#ffffff",
                                                                "size": "3.0"}), v) for v, c in COLOURS.items()]
    s.pusk.setRenderer(QgsCategorizedSymbolRenderer("source", cats))
    s.pusk.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.pusk.id())
    root = P.layerTreeRoot()
    root.findLayer(s.posm.id()).setItemVisibilityChecked(False)
    # hospitals on top
    node = root.findLayer(s.hosp.id())
    clone = node.clone()
    root.insertChildNode(0, clone)
    node.parent().removeChildNode(node)
    notes.append(f"puskesmas per source {dict(Counter(f['source'] for f in s.pusk.getFeatures()))}; outside {sum(1 for _ in s.pusk.getFeatures(QgsFeatureRequest(QgsExpression(OUTSIDE))))}")


def facility_map():
    iface.setActiveLayer(s.pusk)
    iface.mapCanvas().setExtent(s.kab.extent().buffered(4000))
    iface.mapCanvas().refresh()
    settle(20, 0.2)
    e = iface.mapCanvas().extent()
    notes.append(f"02-map canvas extent {e.toString(0)}")
    s.snap("02-map")


def statistics():
    t = run("qgis:statisticsbycategories", INPUT=s.pusk, VALUES_FIELD_NAME=None, CATEGORIES_FIELD_NAME=["in_kabupaten"])
    t.setName("Statistics by category")
    P.addMapLayer(t)
    s.stats = t
    notes.append(f"statistics: '{t.name()}' fields {t.fields().names()}: " + "; ".join(f"{f['in_kabupaten']} {f['count']}" for f in t.getFeatures()))
    h = run("qgis:statisticsbycategories", INPUT=s.hosp, VALUES_FIELD_NAME=None, CATEGORIES_FIELD_NAME=["in_kabupaten"])
    notes.append("hospital statistics: " + "; ".join(f"{f['in_kabupaten']} {f['count']}" for f in h.getFeatures()))


def ui_labels():
    """The words of the dialogs the chapter names, for the text (no pictures)."""
    from qgis.gui import QgsGui
    from qgis.PyQt.QtWidgets import QCheckBox, QRadioButton
    w = QgsGui.sourceSelectProviderRegistry().providerByName("delimitedtext").createDataSourceWidget()
    w.show()
    settle(5)
    notes.append("delimited text: labels " + str([x.text() for x in w.findChildren(QLabel) if x.text() and len(x.text()) < 60])
                 + " radios " + str([x.text() for x in w.findChildren(QRadioButton)])
                 + " checks " + str([x.text() for x in w.findChildren(QCheckBox)]))
    w.close()
    for alg in ("native:joinattributesbylocation", "native:extractbyexpression", "native:assignprojection",
                "qgis:statisticsbycategories", "native:geometrybyexpression"):
        d = processing.createAlgorithmDialog(alg, {})
        d.show()
        settle(5)
        a_ = processing.core.Processing.QgsApplication.processingRegistry().algorithmById(alg)
        notes.append(f"{alg}: name '{a_.displayName()}', group '{a_.group()}'; labels "
                     + str([x.text() for x in d.findChildren(QLabel) if x.isVisible() and x.text() and len(x.text()) < 80])
                     + " checks " + str([x.text() for x in d.findChildren(QCheckBox) if x.isVisible()])
                     + " params " + str([(q.name(), q.description()) for q in a_.parameterDefinitions()]))
        if alg == "native:joinattributesbylocation":
            pred = a_.parameterDefinition("PREDICATE")
            meth = a_.parameterDefinition("METHOD")
            notes.append(f"  predicates {pred.options()}; methods {meth.options()}")
        d.close()


def write_notes():
    close_tables()
    P.write(str(HOME / "sumba.qgz"))
    (s.OUT / "ch02-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


def state():
    """Everything Chapter 2 builds, without its pictures: where Chapter 3 starts (shots_ch03.py calls this)."""
    chapter1()
    uri = (DATA / "hospitals_sirs.csv").as_uri() + "?type=csv&detectTypes=yes&xField=lon&yField=lat&crs=EPSG:4326&geomType=point"
    s.sirs = QgsVectorLayer(uri, "hospitals_sirs", "delimitedtext")
    P.addMapLayer(s.sirs)
    load_osm()
    hospitals()
    osm_puskesmas()
    kmk_fields()
    kmk_match()
    points()
    close_tables()


KMK_HIDE = ("fid", "kode", "alamat", "provinsi", "kemampuan_pelayanan", "karakteristik_wilayah", "limit_min")
if os.environ.get("SHOT_NAME", "ch02") == "ch02":
  s.run("ch02", [s.light, watchdog, chapter1, load_sirs, load_osm,
                 processing_dialog("02-fix-hospital", "native:geometrybyexpression",
                                   {"INPUT": "hospitals_sirs", "OUTPUT_GEOMETRY": 2, "EXPRESSION": FIX_HOSPITAL}),
                 hospitals,
                 table("02-hospitals", "hosp", size=(1250, 420), hide=("fid", "alamat", "lat", "lon", "kabupaten_kode")),
                 close_tables, write_notes,
                 osm_puskesmas,
                 table("02-osm-puskesmas", "posm", size=(1150, 900), hide=("fid", "operator", "amenity", "healthcare"), sort="\"key\""),
                 close_tables, kmk_fields,
                 calculator("02-match", "kmk", OSM_MATCH, feature="\"nama\" = 'WALANDIMU'", field="osm_match", ftype="64"),
                 kmk_match,
                 table("02-sources", "kmk", size=(1250, 760), hide=KMK_HIDE),
                 close_tables, write_notes,
                 points, facility_map, statistics,
                 table("02-check", "pusk", filter_text=OUTSIDE, size=(1250, 260), hide=KMK_HIDE + ("key", "target", "place_match", "desa_match")),
                 table("02-stats", "stats", size=(520, 250)),
                 ui_labels, write_notes])

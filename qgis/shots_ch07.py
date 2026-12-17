"""Screenshots of Chapter 7: the v.net dialog that puts the points into the roads, the v.net.distance dialog, the time
from every desa to its nearest puskesmas and to its nearest hospital, the catchments by road of v.net.alloc, and the
check against Chapter 6.
Run with: SHOT_TIMEOUT=2400 python qgis/shoot.py ch07

The project starts where Chapter 6 ends: shots_ch06.state() builds it again without pictures. The scenario also
writes figures/raw/ch07-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch07.py measures the same steps.
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsCategorizedSymbolRenderer, QgsExpression, QgsFeatureRequest, QgsGraduatedSymbolRenderer,  # noqa: E402
                       QgsLineSymbol, QgsMarkerSymbol, QgsRandomColorRamp, QgsRendererCategory, QgsRendererRange,
                       QgsVectorLayer)
from qgis.PyQt.QtWidgets import QLineEdit  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch06 as c6  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch07)

c5 = c6.c5
c4 = c5.c4
c2, c3 = c4.c2, c4.c3
P, notes = c2.P, c2.notes
SECONDS = '$length / 1000 / "speed" * 3600'
WORK = c2.HOME / "grass"
BANDS_PK = [(0, 15, "#fef0d9", "up to 15"), (15, 30, "#fdcc8a", "15 to 30"), (30, 60, "#fc8d59", "30 to 60"),
            (60, 999, "#b30000", "over 60")]
BANDS_RS = [(0, 30, "#fef0d9", "up to 30"), (30, 60, "#fdcc8a", "30 to 60"), (60, 90, "#fc8d59", "60 to 90"),
            (90, 999, "#b30000", "over 90")]


def count(layer, expression):
    return sum(1 for _ in layer.getFeatures(QgsFeatureRequest(QgsExpression(expression))))


def grass(alg, out, **params):
    WORK.mkdir(exist_ok=True)
    path = WORK / f"{out}.gpkg"
    res = processing.run(alg, dict(params, output=str(path)))
    lyr = QgsVectorLayer(res["output"], out, "ogr")
    assert lyr.isValid(), res
    return lyr


def dialog(name, alg, params, size=(1000, 820), scroll_to=None):
    """Like c2.processing_dialog, with the Advanced Parameters group open."""
    def step():
        from qgis.gui import QgsCollapsibleGroupBox
        from qgis.PyQt.QtWidgets import QScrollArea
        d = processing.createAlgorithmDialog(alg, params)
        d.show()
        c2.settle(10, 0.1)
        from qgis.PyQt import sip
        from qgis.PyQt.QtWidgets import QWidget
        from qgis.gui import QgsCollapsibleGroupBoxBasic
        groups = [w for w in d.findChildren(QWidget) if "Collapsible" in w.metaObject().className()]
        for g in groups:
            sip.cast(g, QgsCollapsibleGroupBoxBasic).setCollapsed(False)
        c2.settle(10, 0.1)
        notes.append(f"{name}: collapsible {[(g.metaObject().className(), sip.cast(g, QgsCollapsibleGroupBoxBasic).title()) for g in groups]}; "
                     f"of class QgsCollapsibleGroupBox {len(d.findChildren(QgsCollapsibleGroupBox))}")
        d.setMinimumSize(*size)
        d.resize(*size)
        for edit in d.findChildren(QLineEdit):
            edit.setCursorPosition(0)
        c2.settle(10, 0.1)
        from qgis.PyQt.QtWidgets import QAbstractButton as _B, QLabel as _L
        for a in d.findChildren(QScrollArea):
            a.verticalScrollBar().setValue(0)
            if scroll_to:
                target = [w for w in d.findChildren(_B) + d.findChildren(_L) if scroll_to in (w.text() or "")]
                notes.append(f"{name}: scroll to {[w.text()[:40] for w in target]}")
                if target:
                    a.ensureWidgetVisible(target[0], 0, 40)
        c2.settle(5, 0.1)
        notes.append(f"{name}: dialog size {d.width()} x {d.height()}")
        from qgis.PyQt.QtWidgets import QAbstractButton, QComboBox, QLabel
        labels = [w.text() for w in d.findChildren(QLabel) if w.isVisible() and w.text() and len(w.text()) < 100]
        combos = [c.currentText() for c in d.findChildren(QComboBox) if c.isVisible()]
        boxes = [(b.text(), b.isChecked()) for b in d.findChildren(QAbstractButton) if b.isVisible() and b.isCheckable() and b.text()]
        notes.append(f"{name}: '{d.windowTitle()}' labels {labels}; combos {combos}; checkable {boxes}")
        d.grab().save(str(s.OUT / f"{name}.png"))
        d.close()
    step.__name__ = "dialog_" + name.replace("-", "_")
    return step


def graduated(layer, expression, bands, size=2.6):
    def sym(colour):
        return QgsMarkerSymbol.createSimple({"name": "circle", "color": colour, "outline_color": "#4d4d4d",
                                             "outline_width": "0.2", "size": str(size)})
    layer.setRenderer(QgsGraduatedSymbolRenderer(expression, [QgsRendererRange(lo, hi, sym(c), lab) for lo, hi, c, lab in bands]))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def begin():
    c6.state()
    s.roads, s.pk, s.dpts, s.tl = c6.s.roads, c6.s.pk, c6.s.dpts, c6.s.tl
    s.rs = c2.load("hospitals")
    for layer in list(P.mapLayers().values()):
        if layer.name() in ("voronoi_puskesmas", "desa_population", "routes_kananggar", "hospitals"):
            c4.hide(layer)
    notes.append(f"chapter 6 state done; layers {sorted(l.name() for l in P.mapLayers().values())}")


def merge():
    pts = c2.run("native:mergevectorlayers", LAYERS=[s.dpts, s.pk, s.rs], CRS="EPSG:9490")
    pts.setName("Merged")
    P.addMapLayer(pts)
    c4.hide(pts)
    s.merged = pts
    notes.append(f"Merged: {pts.featureCount()} points, fields {pts.fields().names()[-2:]}")


def dialog_vnet():
    dialog("07-vnet", "grass:v.net", {"input": s.roads.id(), "points": s.merged.id(), "operation": 1, "threshold": 5000,
                                      "arc_type": [0], "-s": True})()


def dialog_distance():
    dialog("07-distance", "grass:v.net.distance", {"input": s.net.id(), "flayer": s.desa_net.id(), "tlayer": s.puskesmas_net.id(),
                                                   "threshold": 1, "arc_column": "seconds", "-l": True},
           scroll_to="Write each output path")()


def network():
    pts = s.merged
    raw = grass("grass:v.net", "Network", input=s.roads, points=pts, operation=1, threshold=5000, arc_type=[0],
                **{"-s": True, "-c": False})
    notes.append(f"v.net Network: {raw.featureCount()} lines, fields {raw.fields().names()}")
    c2.write(raw, "network")
    s.net = c2.load("network")
    c2.add_field(s.net, "seconds", SECONDS, "double")
    c4.hide(s.net)
    notes.append(f"network: {s.net.featureCount()} lines, seconds NULL {count(s.net, '\"seconds\" IS NULL')}, fields {s.net.fields().names()}")


def snap():
    for name, layer in (("desa_net", s.dpts), ("puskesmas_net", s.pk), ("hospitals_net", s.rs)):
        c2.write(c2.run("native:snapgeometries", INPUT=layer, REFERENCE_LAYER=s.net, TOLERANCE=5000, BEHAVIOR=2), name)
        setattr(s, name.split("_")[0] + "_net", c2.load(name))
        c4.hide(getattr(s, name.split("_")[0] + "_net"))
    notes.append(f"snapped: {s.desa_net.featureCount()}, {s.puskesmas_net.featureCount()}, {s.hospitals_net.featureCount()}; "
                 f"fid first {[f['fid'] for f in s.desa_net.getFeatures()][:3]}")


def join(target, table, field, field2, fields, prefix):
    return c2.run("native:joinattributestable", INPUT=target, FIELD=field, INPUT_2=table, FIELD_2=field2,
                  FIELDS_TO_COPY=fields, METHOD=1, DISCARD_NONMATCHING=False, PREFIX=prefix)


def distances():
    s.dist_pk = grass("grass:v.net.distance", "Network_Distance", input=s.net, flayer=s.desa_net, tlayer=s.puskesmas_net,
                      threshold=1, arc_column="seconds", **{"-l": True, "-g": False})
    P.addMapLayer(s.dist_pk)
    c4.hide(s.dist_pk)
    feats = list(s.dist_pk.getFeatures())
    notes.append(f"Network_Distance (puskesmas): {len(feats)} features, fields {s.dist_pk.fields().names()}, cat NULL "
                 f"{sum(1 for f in feats if f['cat'] is None)}; geometry types {sorted({f.geometry().wkbType() for f in feats})}; "
                 f"layer geometry {s.dist_pk.geometryType()}")
    s.dist_rs = grass("grass:v.net.distance", "Network_Distance_rs", input=s.net, flayer=s.desa_net, tlayer=s.hospitals_net,
                      threshold=1, arc_column="seconds", **{"-l": True, "-g": False})
    j = join(s.desa_net, s.dist_pk, "fid", "cat", ["tcat", "dist"], "pk_")
    j = join(j, s.puskesmas_net, "pk_tcat", "fid", ["nama"], "pk_")
    j = join(j, s.dist_rs, "fid", "cat", ["tcat", "dist"], "rs_")
    j = join(j, s.hospitals_net, "rs_tcat", "fid", ["nama"], "rs_")
    c2.write(j, "desa_access")
    s.acc = c2.load("desa_access")
    c2.add_field(s.acc, "pk_min", '"pk_dist" / 60', "double")
    c2.add_field(s.acc, "rs_min", '"rs_dist" / 60', "double")
    notes.append(f"desa_access: {s.acc.featureCount()} rows, fields {s.acc.fields().names()[-8:]}; pk_min NULL "
                 f"{count(s.acc, '\"pk_min\" IS NULL')}, rs_min NULL {count(s.acc, '\"rs_min\" IS NULL')}")
    for e in ('"pk_min" > 30', '"pk_min" > 60', '"rs_min" > 60', '"rs_min" > 90', '"rs_min" > 120'):
        notes.append(f"  {e}: {count(s.acc, e)} desa")


def map_pk():
    c4.show(s.roads)
    c6.line(s.roads, "#c8c8c8", "0.25")
    c5.on_top(s.acc)
    graduated(s.acc, '"pk_min"', BANDS_PK)
    c5.on_top(s.pk)
    c2.marker(s.pk, "#000000", 3.0, "triangle")
    iface.setActiveLayer(s.acc)
    c5.island_view()
    s.snap("07-nearest-puskesmas")


def map_rs():
    graduated(s.acc, '"rs_min"', BANDS_RS)
    c4.hide(s.pk)
    c5.on_top(s.rs)
    c2.marker(s.rs, "#000000", 3.4, "square")
    iface.setActiveLayer(s.acc)
    c5.island_view()
    s.snap("07-nearest-hospital")


def alloc():
    s.alloc = grass("grass:v.net.alloc", "Network_Alloction", input=s.net, points=s.puskesmas_net, threshold=1,
                    center_cats="1-100000", arc_column="seconds", method=0, arc_type=[0])
    P.addMapLayer(s.alloc)
    cats = sorted({f["cat"] for f in s.alloc.getFeatures()})
    ramp = QgsRandomColorRamp()
    ramp.setTotalColorCount(len(cats))
    rcats = []
    for i, c in enumerate(cats):
        sym = QgsLineSymbol.createSimple({"line_color": ramp.color(i / max(1, len(cats) - 1)).name(), "line_width": "0.6"})
        rcats.append(QgsRendererCategory(c, sym, str(c)))
    s.alloc.setRenderer(QgsCategorizedSymbolRenderer("cat", rcats))
    s.alloc.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.alloc.id())
    for lyr in (s.acc, s.rs, s.roads):
        c4.hide(lyr)
    c5.on_top(s.alloc)
    c5.on_top(s.pk)
    c2.marker(s.pk, "#000000", 2.6)
    iface.setActiveLayer(s.alloc)
    c5.island_view()
    s.snap("07-alloc")
    notes.append(f"Network_Alloction: {s.alloc.featureCount()} lines, fields {s.alloc.fields().names()}, distinct cat {len(cats)}")


def check():
    kan = c2.run("native:extractbyattribute", INPUT=s.puskesmas_net, FIELD="nama", OPERATOR=0, VALUE=c6.FACILITY)
    d = grass("grass:v.net.distance", "Network_Distance_kananggar", input=s.net, flayer=s.desa_net, tlayer=kan,
              threshold=1, arc_column="seconds", **{"-l": True, "-g": False})
    j = join(s.tl, d, "fid", "cat", ["dist"], "")
    j = c2.run("native:fieldcalculator", INPUT=j, FIELD_NAME="diff", FIELD_TYPE=0, FIELD_LENGTH=0, FIELD_PRECISION=0,
               FORMULA='"dist" - "cost" * 3600')
    j.setName("Joined layer")
    P.addMapLayer(j)
    c4.hide(j)
    s.chk = j
    v = sorted(f["diff"] for f in j.getFeatures() if f["diff"] is not None)
    notes.append(f"check: {j.featureCount()} rows, diff NULL {count(j, '\"diff\" IS NULL')}, min {v[0]:.3f}, max {v[-1]:.3f}, "
                 f"abs >= 1 s {count(j, 'abs(\"diff\") >= 1')}")


def state():
    """What Chapter 7 saves, without its pictures: where Chapter 8 starts (shots_ch08.py calls this)."""
    begin()
    merge()
    network()
    snap()
    distances()
    for lyr in (s.acc, s.merged, s.dist_pk):
        c4.hide(lyr)
    notes.append(f"chapter 7 state: layers {sorted(l.name() for l in P.mapLayers().values())}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch07-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


CHECK_HIDE = ("fid", "desa_bps", "desa_kemendagri", "tipe", "kec_bps", "kec_kemendagri", "kab_bps", "kab_kemendagri",
              "kabupaten", "status_batas", "luas_big_km2", "ghsl_sum", "wp_sum", "start", "end")
if os.environ.get("SHOT_NAME", "ch07") == "ch07":
    s.run("ch07", [s.light, c3.question_dog, begin, write_notes,
                   merge, dialog_vnet, network, snap, write_notes, dialog_distance, distances, write_notes, map_pk, map_rs, alloc, write_notes, check,
                   c2.table("07-check", "chk", filter_text='"diff" IS NOT NULL', size=(800, 300), hide=CHECK_HIDE, sort='"diff"'),
                   c2.close_tables, write_notes])

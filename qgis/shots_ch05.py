"""Screenshots of Chapter 5: a desa whose centroid lies outside it, the Distance to nearest hub dialog, the straight
lines from every desa to its nearest puskesmas, the hexagons by distance, the Voronoi dialog and its cells, a line
over the sea, and the check.
Run with: SHOT_TIMEOUT=2400 python qgis/shoot.py ch05

The project starts where Chapter 4 ends: shots_ch04.state() builds it again without pictures. The scenario also
writes figures/raw/ch05-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch05.py measures the same steps.
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.environ["SHOT_LIB"])
from qgis.core import (QgsExpression, QgsFeatureRequest, QgsFillSymbol, QgsGraduatedSymbolRenderer,  # noqa: E402
                       QgsLineSymbol, QgsMarkerSymbol, QgsRasterLayer, QgsRectangle, QgsRendererRange,
                       QgsSingleSymbolRenderer, QgsCategorizedSymbolRenderer, QgsRendererCategory)
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch04 as c4  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch05)

c2, c3 = c4.c2, c4.c3
P, DATA, notes = c2.P, c2.DATA, c2.notes
KM = 3
BANDS = [(0, 5, "#1a9641", "0 to 5 km"), (5, 10, "#fdae61", "5 to 10 km"), (10, 100, "#d7191c", "over 10 km")]
CHECK = "\"HubName\" <> \"voronoi_kode\""


def hide(*layers):
    c4.hide(*layers)


def show(*layers):
    c4.show(*layers)


def look_at(rect):
    c4.look_at(rect)


def island_view():
    look_at(c2.s.kab.extent().buffered(4000))


def graduated(layer, field, symbol):
    ranges = [QgsRendererRange(lo, hi, symbol(col), lab) for lo, hi, col, lab in BANDS]
    layer.setRenderer(QgsGraduatedSymbolRenderer(field, ranges))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def on_top(layer):
    """Show the layer and draw it above all others."""
    root = P.layerTreeRoot()
    node = root.findLayer(layer.id())
    clone = node.clone()
    clone.setItemVisibilityChecked(True)
    root.insertChildNode(0, clone)
    node.parent().removeChildNode(node)


def begin():
    c4.state()
    for layer in P.mapLayers().values():
        if isinstance(layer, QgsRasterLayer) or layer.name() in ("bps_sumba", "river_crossings", "roads", "hospitals"):
            hide(layer)
    s.pk = c2.s.pusk
    s.pk.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(   # Chapter 2 left it categorized
        {"name": "circle", "color": "#000000", "outline_color": "#ffffff", "size": "2.6"})))
    s.pk.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.pk.id())
    s.kecl = c2.s.kec
    notes.append(f"chapter 4 state done; project CRS {P.crs().authid()}")


def points():
    cen = c2.run("native:centroids", INPUT=s.dpop)
    cen.setName("Centroids")
    pos = c2.run("native:pointonsurface", INPUT=s.dpop)
    c2.write(pos, "desa_points")
    s.dpts = c2.load("desa_points")
    geo = {f["desa_kemendagri"]: f.geometry() for f in s.dpop.getFeatures()}
    out = [f for f in cen.getFeatures() if not geo[f["desa_kemendagri"]].contains(f.geometry())]
    notes.append(f"Centroids outside their desa: {len(out)} {[f['desa'] for f in out]}")
    P.addMapLayer(cen)
    cen.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(    # a cross takes the outline colour
        {"name": "cross2", "color": "#d7191c", "outline_color": "#d7191c", "outline_width": "0.8", "size": "4.5"})))
    c2.marker(s.dpts, "#2166ac", 2.6)
    # the desa outline, for the close-up
    one = c2.run("native:extractbyexpression", INPUT=s.dpop, EXPRESSION="\"desa\" = 'Kambaniru'")
    one.setName("Kambaniru")
    P.addMapLayer(one)
    one.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "255,255,255,0", "outline_color": "#4d4d4d", "outline_width": "0.6"})))
    show(c2.s.desa)
    g = one.getFeature(next(one.getFeatures()).id()).geometry().boundingBox()
    look_at(g.buffered(max(g.width(), g.height()) * 0.15))
    s.snap("05-centroid")
    P.removeMapLayer(cen.id())
    P.removeMapLayer(one.id())
    hide(c2.s.desa)


def dialog_hub():
    c2.processing_dialog("05-hub", "qgis:distancetonearesthublinetohub",
                         {"INPUT": s.dpts.id(), "HUBS": s.pk.id(), "FIELD": "kode", "UNIT": KM})()


def lines():
    h = c2.run("qgis:distancetonearesthublinetohub", INPUT=s.dpts, HUBS=s.pk, FIELD="kode", UNIT=KM)
    h.setName("Hub distance")
    P.addMapLayer(h)
    s.lines = h
    graduated(h, "HubDist", lambda col: QgsLineSymbol.createSimple({"line_color": col, "line_width": "0.5"}))
    notes.append(f"Hub distance: {h.featureCount()} lines, fields {h.fields().names()[-2:]}; by band "
                 f"{dict(Counter(next(lab for lo, hi, _, lab in BANDS if lo <= f['HubDist'] < hi) for f in h.getFeatures()))}")
    c2.marker(s.dpts, "#4d4d4d", 1.4)
    on_top(s.pk)
    iface.setActiveLayer(h)
    island_view()
    s.snap("05-lines")


def hexagons():
    e = c2.s.kab.extent()
    g = c2.run("native:creategrid", TYPE=4, EXTENT=f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]",
               HSPACING=2000, VSPACING=2000, CRS="EPSG:9490")
    on = c2.run("native:extractbylocation", INPUT=g, PREDICATE=[0], INTERSECT=c2.s.kab)
    wp = QgsRasterLayer(str(DATA / "sumba_population_2025.tif"), "sumba_population_2025")
    z = c2.run("native:zonalstatisticsfb", INPUT=on, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    hc = c2.run("native:centroids", INPUT=z)
    hh = c2.run("qgis:distancetonearesthubpoints", INPUT=hc, HUBS=s.pk, FIELD="kode", UNIT=KM)
    dist = {f["id"]: f["HubDist"] for f in hh.getFeatures()}
    j = c2.run("native:joinattributestable", INPUT=z, FIELD="id", INPUT_2=hh, FIELD_2="id", FIELDS_TO_COPY=["HubDist"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    people = c2.run("native:extractbyexpression", INPUT=j, EXPRESSION="\"wp_sum\" > 0")
    people.setName("hexagons with people")
    P.addMapLayer(people)
    s.hex = people
    graduated(people, "HubDist", lambda col: QgsFillSymbol.createSimple(
        {"color": col, "outline_color": "#ffffff", "outline_width": "0.05"}))
    notes.append(f"hexagons: {g.featureCount()} in extent, {on.featureCount()} touching, {people.featureCount()} with people; "
                 f"distances {len(dist)}")
    hide(s.lines, s.dpts)
    on_top(s.pk)
    iface.setActiveLayer(people)
    island_view()
    s.snap("05-hexagons")
    hide(people)


def dialog_voronoi():
    c2.processing_dialog("05-voronoi-dialog", "native:voronoipolygons",
                         {"INPUT": s.pk.id(), "BUFFER": 20, "TOLERANCE": 0, "COPY_ATTRIBUTES": True})()


def voronoi():
    v = c2.run("native:voronoipolygons", INPUT=s.pk, BUFFER=20, TOLERANCE=0, COPY_ATTRIBUTES=True)
    vc = c2.run("native:clip", INPUT=v, OVERLAY=c2.s.kab)
    c2.write(vc, "voronoi_puskesmas")
    s.vor = c2.load("voronoi_puskesmas")
    s.vor.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "255,255,255,0", "outline_color": "#b2182b", "outline_width": "0.5"})))
    s.vor.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.vor.id())
    show(s.kecl)
    notes.append(f"voronoi_puskesmas: {s.vor.featureCount()} cells, area {sum(f.geometry().area() for f in s.vor.getFeatures()) / 1e6:.1f} km2")
    on_top(s.pk)
    iface.setActiveLayer(s.vor)
    island_view()
    s.snap("05-voronoi")


def sea():
    f = next(s.lines.getFeatures(QgsFeatureRequest(QgsExpression("\"desa\" = 'Praisalura'"))))
    notes.append(f"05-sea: Praisalura to kode {f['HubName']}, {f['HubDist']:.2f} km")
    show(s.lines, s.dpts, c2.s.desa)
    hide(s.vor)
    b = f.geometry().boundingBox()
    look_at(b.buffered(max(b.width(), b.height()) * 0.25))
    s.snap("05-sea")


def check():
    hp = c2.run("qgis:distancetonearesthubpoints", INPUT=s.dpts, HUBS=s.pk, FIELD="kode", UNIT=KM)
    j = c2.run("native:joinattributesbylocation", INPUT=hp, JOIN=s.vor, PREDICATE=[5], JOIN_FIELDS=["kode", "nama"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="voronoi_")
    j.setName("Joined layer")
    P.addMapLayer(j)
    hide(j)
    s.joined = j
    n = sum(1 for _ in j.getFeatures(QgsFeatureRequest(QgsExpression(CHECK))))
    notes.append(f"check: {j.featureCount()} desa, {CHECK} in {n}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch05-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


def state():
    """What Chapter 5 saves, without its pictures: where Chapter 6 starts (shots_ch06.py calls this)."""
    begin()
    c2.write(c2.run("native:pointonsurface", INPUT=s.dpop), "desa_points")
    s.dpts = c2.load("desa_points")
    v = c2.run("native:voronoipolygons", INPUT=s.pk, BUFFER=20, TOLERANCE=0, COPY_ATTRIBUTES=True)
    c2.write(c2.run("native:clip", INPUT=v, OVERLAY=c2.s.kab), "voronoi_puskesmas")
    s.vor = c2.load("voronoi_puskesmas")
    hide(s.dpts, s.vor)
    notes.append(f"chapter 5 state: layers {sorted(l.name() for l in P.mapLayers().values())}; project CRS {P.crs().authid()}")


HIDE = ("fid", "desa_bps", "desa_kemendagri", "tipe", "kec_bps", "kec_kemendagri", "kab_bps", "kab_kemendagri",
        "status_batas", "luas_big_km2", "ghsl_sum")
if os.environ.get("SHOT_NAME", "ch05") == "ch05":
    s.run("ch05", [s.light, c3.question_dog, begin, write_notes, points, dialog_hub, lines, write_notes, hexagons,
                   write_notes, dialog_voronoi, voronoi, sea, check, write_notes,
                   c2.table("05-check", "joined", filter_text=CHECK, size=(1000, 260), hide=HIDE),
                   c2.close_tables, write_notes])

"""Screenshots of Chapter 4: the two population grids over the same place, their totals against BPS, their ratio by
desa, the reprojection dialog, the land cover on the new grid, the roads that cross rivers, and the check.
Run with: SHOT_TIMEOUT=2400 python qgis/shoot.py ch04

The project starts where Chapter 3 ends: shots_ch03.state() builds it again without pictures. The scenario also
writes figures/raw/ch04-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch04.py measures the same steps.
"""
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsCategorizedSymbolRenderer, QgsClassificationRange, QgsColorRampShader, QgsExpression,  # noqa: E402
                       QgsFeatureRequest, QgsField, QgsGraduatedSymbolRenderer, QgsLineSymbol, QgsMarkerSymbol,
                       QgsPalettedRasterRenderer, QgsRasterLayer, QgsRasterShader, QgsRectangle, QgsRendererCategory,
                       QgsRendererRange, QgsSingleBandPseudoColorRenderer, QgsSingleSymbolRenderer, QgsFillSymbol,
                       QgsVectorLayer)
from qgis.PyQt.QtCore import QMetaType  # noqa: E402
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch03 as c3  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch04)

c2 = c3.c2
P, DATA, GPKG, notes = c2.P, c2.DATA, c2.GPKG, c2.notes
RIVER = "\"waterway\" = 'river'"
CROSSING = ("CASE WHEN \"bridge\" IS NOT NULL THEN 'bridge' WHEN \"ford\" IS NOT NULL THEN 'ford' "
            "ELSE 'no tag' END")
BPS_TOTAL = "to_real(replace(\"bps_nilai\", ',', '.')) * 1000"
WORLDCOVER = [(10, "#006400", "Tree cover"), (20, "#ffbb22", "Shrubland"), (30, "#ffff4c", "Grassland"),
              (40, "#f096ff", "Cropland"), (50, "#fa0000", "Built-up"), (60, "#b4b4b4", "Bare/sparse vegetation"),
              (80, "#0064c8", "Permanent water bodies"), (90, "#0096a0", "Herbaceous wetland"), (95, "#00cf75", "Mangroves")]
WAIBAKUL = 5316003                       # RSUD Waibakul, Sumba Tengah: the centre of the population pictures


def hide(*layers):
    for layer in layers:
        node = P.layerTreeRoot().findLayer(layer.id())
        if node:
            node.setItemVisibilityChecked(False)


def show(*layers):
    for layer in layers:
        P.layerTreeRoot().findLayer(layer.id()).setItemVisibilityChecked(True)


def look_at(rect):
    iface.mapCanvas().setExtent(rect)
    iface.mapCanvas().refresh()
    c2.settle(25, 0.2)


def begin():
    c3.state()
    hide(c3.s.roads, c2.s.pusk, c2.s.hosp)
    for layer in P.mapLayers().values():
        if layer.name() in ("puskesmas_osm", "places", "osm_places", "osm_health", "puskesmas_kmk"):
            P.removeMapLayer(layer.id())
    notes.append(f"chapter 3 state: layers {sorted(l.name() for l in P.mapLayers().values())}; project CRS {P.crs().authid()}")
    if P.crs().authid() != "EPSG:9490":                # seen once after the rebuild: put it back, and say so
        P.setCrs(c2.CRS)
        notes.append(f"project CRS set back to {P.crs().authid()}")


def pseudo(layer, top):
    shader = QgsRasterShader()
    ramp = QgsColorRampShader(0, top)
    ramp.setColorRampType(QgsColorRampShader.Type.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(0, QColor(255, 255, 255, 0), "0"),
                               QgsColorRampShader.ColorRampItem(0.5, QColor("#fee5d9"), "0.5"),
                               QgsColorRampShader.ColorRampItem(top / 2, QColor("#fb6a4a"), str(top / 2)),
                               QgsColorRampShader.ColorRampItem(top, QColor("#67000d"), str(top))])
    ramp.setClip(False)
    shader.setRasterShaderFunction(ramp)
    r = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    r.setClassificationMin(0); r.setClassificationMax(top)
    layer.setRenderer(r)
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def grids():
    s.wp = QgsRasterLayer(str(DATA / "sumba_population_2025.tif"), "sumba_population_2025")
    s.gh = QgsRasterLayer(str(DATA / "sumba_ghsl_2025.tif"), "sumba_ghsl_2025")
    for r in (s.wp, s.gh):
        P.addMapLayer(r)
        pseudo(r, 40)
        notes.append(f"{r.name()}: CRS '{r.crs().description()}' {r.crs().authid()}, {r.width()} x {r.height()}, "
                     f"cell {r.rasterUnitsPerPixelX():.6g}")
        notes.append(f"  project CRS after adding it: {P.crs().authid()}")
    if P.crs().authid() != "EPSG:9490":
        notes.append(f"project CRS became {P.crs().authid()} while adding the grids: set back")
        P.setCrs(c2.CRS)
    h = next(c2.s.hosp.getFeatures(QgsFeatureRequest(QgsExpression(f'"kode" = {WAIBAKUL}'))))
    notes.append(f"population pictures around {h['nama']}")
    c = h.geometry().asPoint()
    s.view = QgsRectangle(c.x() - 7000, c.y() - 4300, c.x() + 7000, c.y() + 4300)
    show(c2.s.kec)


def picture_grid(name, show_layer, hide_layer):
    def step():
        hide(getattr(s, hide_layer))
        show(getattr(s, show_layer))
        iface.setActiveLayer(getattr(s, show_layer))
        look_at(s.view)
        s.snap(name)
    step.__name__ = "grid_" + name.replace("-", "_")
    return step


def kabupaten_table():
    z = c2.run("native:zonalstatisticsfb", INPUT=c2.s.kab, INPUT_RASTER=s.wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    z = c2.run("native:zonalstatisticsfb", INPUT=z, INPUT_RASTER=s.gh, RASTER_BAND=1, COLUMN_PREFIX="ghsl_", STATISTICS=[1])
    bps = QgsVectorLayer((DATA / "bps_sumba.csv").as_uri() + "?type=csv&detectTypes=no&geomType=none", "bps_sumba",
                         "delimitedtext")
    P.addMapLayer(bps)
    notes.append(f"bps_sumba: {bps.featureCount()} rows, fields {bps.fields().names()}, types {[f.typeName() for f in bps.fields()]}")
    pop = c2.run("native:extractbyexpression", INPUT=bps, EXPRESSION="\"variabel\" = 'Jumlah Penduduk' AND \"tahun\" = '2025'")
    j = c2.run("native:joinattributestable", INPUT=z, FIELD="kab_bps", INPUT_2=pop, FIELD_2="kab_bps", FIELDS_TO_COPY=["nilai"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="bps_")
    j.setName("Joined layer")
    P.addMapLayer(j)
    for name, expr in (("bps", BPS_TOTAL), ("wp_ratio", "round(\"wp_sum\" / \"bps\", 3)"),
                       ("ghsl_ratio", "round(\"ghsl_sum\" / \"bps\", 3)")):
        j.addExpressionField(expr, QgsField(name, QMetaType.Type.Double))
    s.kabtab = j
    notes.append("kabupaten table: " + "; ".join(f"{f['kabupaten']} wp {f['wp_sum']:.0f} ghsl {f['ghsl_sum']:.0f} bps {f['bps']} "
                                                 f"{f['wp_ratio']} {f['ghsl_ratio']}" for f in j.getFeatures()))
    hide(j)


RATIO = "\"ghsl_sum\" / \"wp_sum\""


def desa_map():
    z = c2.run("native:zonalstatisticsfb", INPUT=c2.s.desa, INPUT_RASTER=s.wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    z = c2.run("native:zonalstatisticsfb", INPUT=z, INPUT_RASTER=s.gh, RASTER_BAND=1, COLUMN_PREFIX="ghsl_", STATISTICS=[1])
    c2.write(z, "desa_population")
    s.dpop = c2.load("desa_population")
    z = s.dpop
    edges = [(0, 0.5, "#b2182b", "below 0.5"), (0.5, 0.8, "#ef8a62", "0.5 to 0.8"), (0.8, 1.25, "#f7f7f7", "0.8 to 1.25"),
             (1.25, 2, "#67a9cf", "1.25 to 2"), (2, 1000, "#2166ac", "above 2")]
    ranges = [QgsRendererRange(lo, hi, QgsFillSymbol.createSimple(
        {"color": col, "outline_color": "#7a7a7a", "outline_width": "0.1"}), lab) for lo, hi, col, lab in edges]
    z.setRenderer(QgsGraduatedSymbolRenderer(RATIO, ranges))
    z.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(z.id())
    hide(s.wp, s.gh, c2.s.kec)
    iface.setActiveLayer(z)
    look_at(c2.s.kab.extent().buffered(4000))
    e = QgsExpression(RATIO)
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(z))
    vals = []
    for f in z.getFeatures():
        ctx.setFeature(f); vals.append(e.evaluate(ctx))
    counts = Counter(next((lab for lo, hi, _, lab in edges if lo <= v < hi), None) for v in vals)
    notes.append(f"desa_population: {z.featureCount()} desa, fields {z.fields().names()}; ratio classes {dict(counts)}")
    s.snap("04-desa")
    t = c2.run("qgis:statisticsbycategories", INPUT=z, VALUES_FIELD_NAME="wp_sum", CATEGORIES_FIELD_NAME=["kabupaten"])
    t.setName("Statistics by category")
    P.addMapLayer(t)
    s.pstats = t
    notes.append("wp_sum by kabupaten: " + "; ".join(f"{f['kabupaten']} {f['count']} desa {f['sum']:.1f}" for f in t.getFeatures()))
    hide(z)


def extent_text():
    e = c2.s.kab.extent()
    return f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"


def dialog_warp():
    c2.processing_dialog("04-warp", "gdal:warpreproject", {"INPUT": str(DATA / "sumba_dem.tif"), "TARGET_CRS": "EPSG:9490",
                                                         "RESAMPLING": 1, "TARGET_RESOLUTION": 100,
                                                         "TARGET_EXTENT": extent_text()})()


def terrain():
    out = {}
    for name, src, res in (("dem_9490", "sumba_dem.tif", 1), ("landcover_9490", "sumba_landcover.tif", 0)):
        path = str(DATA / f"{name}.tif")
        processing.run("gdal:warpreproject", {"INPUT": str(DATA / src), "TARGET_CRS": "EPSG:9490", "RESAMPLING": res,
                                              "TARGET_RESOLUTION": 100, "TARGET_EXTENT": extent_text(), "OUTPUT": path})
        out[name] = QgsRasterLayer(path, name)
        P.addMapLayer(out[name])
        notes.append(f"{name}: {out[name].width()} x {out[name].height()}, extent {out[name].extent().toString(2)}, "
                     f"CRS {out[name].crs().authid()}")
    s.dem, s.lc = out["dem_9490"], out["landcover_9490"]
    classes = [QgsPalettedRasterRenderer.Class(v, QColor(c), lab) for v, c, lab in WORLDCOVER]
    s.lc.setRenderer(QgsPalettedRasterRenderer(s.lc.dataProvider(), 1, classes))
    s.lc.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.lc.id())
    hide(s.dem)
    show(c2.s.kab)
    iface.setActiveLayer(s.lc)
    look_at(c2.s.kab.extent().buffered(4000))
    s.snap("04-landcover")


def crossings():
    ww = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    rivers = c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION=RIVER)
    rivers.setName("rivers")
    P.addMapLayer(rivers)
    rivers.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"line_color": "#2c7bb6", "line_width": "0.5"})))
    x = c2.run("native:lineintersections", INPUT=c3.s.roads, INTERSECT=rivers,
               INPUT_FIELDS=["osm_id", "highway", "name", "bridge", "ford", "tunnel", "comp"],
               INTERSECT_FIELDS=["osm_id", "name", "intermittent"], INTERSECT_FIELDS_PREFIX="river_")
    notes.append(f"Line intersections: '{x.name()}' {x.featureCount()} points, fields {x.fields().names()}")
    c2.write(x, "river_crossings")
    s.cross = c2.load("river_crossings")
    c2.add_field(s.cross, "crossing", CROSSING, "text")
    cols = {"bridge": "#1a9641", "ford": "#fdae61", "no tag": "#d7191c"}
    s.cross.setRenderer(QgsCategorizedSymbolRenderer("crossing", [
        QgsRendererCategory(k, QgsMarkerSymbol.createSimple({"name": "circle", "color": c, "outline_color": "#ffffff",
                                                             "size": "2.6"}), k) for k, c in cols.items()]))
    s.cross.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.cross.id())
    notes.append(f"river_crossings by crossing: {dict(Counter(f['crossing'] for f in s.cross.getFeatures()))}")
    hide(s.lc)
    show(c3.s.roads)
    c3.line_style(c3.s.roads, "#7a7a7a", 0.26)
    iface.setActiveLayer(s.cross)
    look_at(c2.s.kab.extent().buffered(4000))
    s.snap("04-crossings")
    # one crossing with no tag on a tertiary or secondary road, seen from close
    f = next(s.cross.getFeatures(QgsFeatureRequest(QgsExpression(
        "\"crossing\" = 'no tag' AND \"highway\" IN ('secondary', 'tertiary')"))))
    c = f.geometry().asPoint()
    notes.append(f"04-crossing: {f['highway']} '{f['name']}' over river '{f['river_name']}' at {c.x():.0f} {c.y():.0f}")
    look_at(QgsRectangle(c.x() - 250, c.y() - 155, c.x() + 250, c.y() + 155))
    s.snap("04-crossing")


def write_notes():
    notes.append(f"[project CRS {P.crs().authid()}, canvas CRS {iface.mapCanvas().mapSettings().destinationCrs().authid()}]")
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch04-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


def state():
    """Everything Chapter 4 builds, without its pictures: where Chapter 5 starts (shots_ch05.py calls this)."""
    begin()
    grids()
    z = c2.run("native:zonalstatisticsfb", INPUT=c2.s.desa, INPUT_RASTER=s.wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    z = c2.run("native:zonalstatisticsfb", INPUT=z, INPUT_RASTER=s.gh, RASTER_BAND=1, COLUMN_PREFIX="ghsl_", STATISTICS=[1])
    c2.write(z, "desa_population")
    s.dpop = c2.load("desa_population")
    for name, src, res in (("dem_9490", "sumba_dem.tif", 1), ("landcover_9490", "sumba_landcover.tif", 0)):
        processing.run("gdal:warpreproject", {"INPUT": str(DATA / src), "TARGET_CRS": "EPSG:9490", "RESAMPLING": res,
                                              "TARGET_RESOLUTION": 100, "TARGET_EXTENT": extent_text(),
                                              "OUTPUT": str(DATA / f"{name}.tif")})
    ww = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    rivers = c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION=RIVER)
    x = c2.run("native:lineintersections", INPUT=c3.s.roads, INTERSECT=rivers,
               INPUT_FIELDS=["osm_id", "highway", "name", "bridge", "ford", "tunnel", "comp"],
               INTERSECT_FIELDS=["osm_id", "name", "intermittent"], INTERSECT_FIELDS_PREFIX="river_")
    c2.write(x, "river_crossings")
    s.cross = c2.load("river_crossings")
    c2.add_field(s.cross, "crossing", CROSSING, "text")
    hide(s.wp, s.gh, s.dpop, s.cross, c2.s.desa)
    notes.append(f"chapter 4 state: layers {sorted(l.name() for l in P.mapLayers().values())}; project CRS {P.crs().authid()}")


KAB_HIDE = ("fid", "kab_kemendagri")
if os.environ.get("SHOT_NAME", "ch04") == "ch04":
    s.run("ch04", [s.light, c3.question_dog, begin, write_notes, grids,
                   picture_grid("04-worldpop", "wp", "gh"), picture_grid("04-ghsl", "gh", "wp"),
                   kabupaten_table,
                   c2.table("04-bps", "kabtab", size=(1100, 230), hide=KAB_HIDE),
                   c2.close_tables, write_notes, desa_map, write_notes, dialog_warp, terrain, write_notes,
                   crossings, write_notes,
                   c2.table("04-check", "pstats", size=(420, 230), hide=("fid", "unique", "min", "max", "range", "mean",
                                                                       "median", "stddev", "minority", "majority",
                                                                       "q1", "q3", "iqr")),
                   write_notes])

"""Screenshots of Chapter 15: a normal day (the time to the nearest puskesmas, the Cost allocation map, the people of
each puskesmas as a table and as a Bar plot), the loss model in the Model Designer and its dialog, the losses ranked,
and a disrupted day: the minutes added and the people each puskesmas gains when the worst one is lost, and the
minutes added when the worst bridge is lost in the rainy season. The Bar plot pages are photographed by headless
Microsoft Edge (SHOT_EDGE).
Run with: SHOT_TIMEOUT=7200 python qgis/shoot.py ch15

The project starts where Chapter 10 ends: shots_ch10.state() builds it again without pictures (Chapters 11 to 14 add
nothing this chapter needs). The model is built by qgis/model_ch15.py, the same code qgis/check_ch15.py runs. The
scenario also writes figures/raw/ch15-checks.txt: what the dialogs say and what QGIS did.
"""
import os
import shutil
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsFillSymbol, QgsMarkerSymbol, QgsPalettedRasterRenderer, QgsPalLayerSettings,  # noqa: E402
                       QgsProcessingContext, QgsProcessingFeedback, QgsProcessingOutputLayerDefinition,
                       QgsRasterLayer, QgsSingleSymbolRenderer, QgsTextFormat, QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch10 as c10  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch15)
import model_ch15 as mc  # noqa: E402  (in SHOT_LIB, the qgis folder)

c9, c8, c7 = c10.c9, c10.c8, c10.c7
c5, c4, c2, c3 = c10.c5, c10.c4, c10.c2, c10.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
LOST = os.environ.get("SHOT_LOST", "KATAKA")              # the worst loss of the dry season (qgis/check_ch15.py)
# 12 colours that tell neighbours apart; the allocation map repeats them
ZONE_COLOURS = ["#8dd3c7", "#ffffb3", "#bebada", "#fb8072", "#80b1d3", "#fdb462", "#b3de69", "#fccde5", "#d9d9d9",
                "#bc80bd", "#ccebc5", "#ffed6f"]
# QColor reads 8 hex digits as #AARRGGBB: #00ffffff is fully transparent
ADDED = [(0.05, "#00ffffff", "no change"), (5, "#fee8c8", "up to 5 minutes"), (10, "#fdbb84", "5 to 10"),
         (20, "#e34a33", "10 to 20"), (60, "#b30000", "20 to 60"), (100000, "#4d0000", "more than 60")]
EDGE = os.environ.get("SHOT_EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def begin():
    c10.state()
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten",):
            c4.hide(lyr)
    s.pr, s.po = c10.s.puskesmas_remote, c10.s.puskesmas_other
    notes.append(f"chapter 10 state done; puskesmas_remote {s.pr.featureCount()}, puskesmas_other {s.po.featureCount()}")


def label(layer, expr, size=9):
    lab = QgsPalLayerSettings()
    lab.fieldName = expr
    lab.isExpression = True
    fmt = QgsTextFormat()
    fmt.setSize(size)
    buf = fmt.buffer()
    buf.setEnabled(True)
    buf.setSize(1)
    fmt.setBuffer(buf)
    lab.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(lab))
    layer.setLabelsEnabled(True)


def allocation():
    """r.cost from every puskesmas with its Cost allocation map: the time of a normal day, then the zones."""
    processing.run("grass:r.cost", {"input": c9.s.dry.source(), "start_points": c10.s.pk, "-k": True, "-n": True,
                                    "output": str(DATA / "time_all.tif"), "nearest": str(DATA / "alloc_all.tif")})
    s.pk = c10.s.pk
    s.pk.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#000000", "outline_color": "#ffffff", "size": "2.2"})))
    c10.s.kab.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.4"})))
    s.time15 = c8.add(DATA / "time_all.tif", "time_all")
    c8.discrete(s.time15, c9.MINUTES)
    c4.show(s.time15, s.pk, c10.s.kab)
    c5.on_top(s.time15)
    c5.on_top(c10.s.kab)
    c5.on_top(s.pk)
    iface.setActiveLayer(s.time15)
    c5.island_view()
    s.snap("15-time")
    st = s.time15.dataProvider().bandStatistics(1)
    notes.append(f"time_all: max {st.maximumValue / 60:.1f} min")
    c4.hide(s.time15)
    s.zones15 = c8.add(DATA / "alloc_all.tif", "alloc_all")
    vals = sorted({int(v) for v in range(1, 61)})
    classes = [QgsPalettedRasterRenderer.Class(v, QColor(ZONE_COLOURS[i % len(ZONE_COLOURS)]), str(v)) for i, v in enumerate(vals)]
    s.zones15.setRenderer(QgsPalettedRasterRenderer(s.zones15.dataProvider(), 1, classes))
    s.zones15.triggerRepaint()
    processing.run("grass:r.grow", {"input": str(DATA / "alloc_all.tif"), "radius": 2.5, "metric": 0,
                                    "output": str(DATA / "alloc_all_grown.tif")})
    processing.run("gdal:warpreproject", dict(c10.warp_params(c8.add(DATA / "alloc_all_grown.tif", "alloc_all_grown")),
                                              OUTPUT=str(DATA / "alloc_all_4326.tif")))
    s.zones4326 = c8.add(DATA / "alloc_all_4326.tif", "alloc_all_4326")
    c4.hide(c9.layer("alloc_all_grown"), s.zones4326)
    c4.show(s.zones15, s.pk, c10.s.kab)
    c5.on_top(s.zones15)
    c5.on_top(c10.s.kab)
    c5.on_top(s.pk)
    iface.setActiveLayer(s.zones15)
    c5.island_view()
    s.snap("15-alloc")
    st = s.zones15.dataProvider().bandStatistics(1)
    notes.append(f"alloc_all: min {st.minimumValue}, max {st.maximumValue}")


def dialog_zonal():
    c7.dialog("15-zonal", "native:rasterlayerzonalstats",
              {"INPUT": c10.s.pop.id(), "BAND": 1, "ZONES": s.zones4326.id(), "ZONES_BAND": 1, "REF_LAYER": 0},
              size=(900, 620))()


def zonal():
    tab = processing.run("native:rasterlayerzonalstats", {"INPUT": c10.s.pop, "BAND": 1, "ZONES": s.zones4326, "ZONES_BAND": 1,
                                                       "REF_LAYER": 0, "OUTPUT_TABLE": "TEMPORARY_OUTPUT"})["OUTPUT_TABLE"]
    # the value of the allocation map under each puskesmas is its zone (not always its fid: see the chapter)
    sampled = c2.run("native:rastersampling", INPUT=s.pk, RASTERCOPY=s.zones15, COLUMN_PREFIX="zone_")
    # zone is a decimal, zone_1 an integer: Join attributes by field value matches none until both are integers
    tab = c2.run("native:fieldcalculator", INPUT=tab, FIELD_NAME="zone_id", FIELD_TYPE=1, FIELD_LENGTH=4, FIELD_PRECISION=0,
                 FORMULA='"zone"')
    joined = c2.run("native:joinattributestable", INPUT=sampled, FIELD="zone_1", INPUT_2=tab, FIELD_2="zone_id",
                    FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    notes.append(f"Sample raster values fields {sampled.fields().names()[-2:]}; zone = fid in "
                 f"{sum(1 for f in sampled.getFeatures() if f['zone_1'] == f['fid'])} of {sampled.featureCount()}")
    c2.write(joined, "puskesmas_people")
    s.people15 = c2.load("puskesmas_people")
    c4.hide(s.people15)
    rows = sorted(((f["sum"] or 0, f["nama"]) for f in s.people15.getFeatures()), reverse=True)
    notes.append(f"puskesmas_people {s.people15.featureCount()}: most {rows[:5]}; total {sum(r[0] for r in rows):,.1f}")


def bar_html(layer, field, name):
    """Section 1, steps 7 to 9: a unique label (TANARARA is two puskesmas), Order by expression, Bar plot."""
    lab = c2.run("native:fieldcalculator", INPUT=layer, FIELD_NAME="label", FIELD_TYPE=2, FIELD_LENGTH=60, FIELD_PRECISION=0,
                 FORMULA='"nama" || \' (\' || "kabupaten" || \')\'')
    srt = c2.run("native:orderbyexpression", INPUT=lab, EXPRESSION=f'"{field}"', ASCENDING=False, NULLS_FIRST=False)
    out = c2.HOME / f"{name}.html"
    processing.run("qgis:barplot", {"INPUT": srt, "NAME_FIELD": "label", "VALUE_FIELD": field, "TITLE": "",
                                    "XAXIS_TITLE": "Puskesmas", "YAXIS_TITLE": "People", "OUTPUT": str(out)})
    rows = [(f["label"], round(f[field] or 0, 1)) for f in srt.getFeatures()]
    notes.append(f"{name}.html: {len(rows)} bars, {len({r[0] for r in rows})} labels; first {rows[:5]}; last {rows[-2:]}")
    return out


def page_png(html, name, size=(1400, 820)):
    """The Bar plot page as the reader sees it in a browser: headless Edge, its own empty profile."""
    import subprocess
    import tempfile
    png = s.OUT / f"{name}.png"
    prof = tempfile.mkdtemp(prefix="edge-")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                    "--virtual-time-budget=8000", f"--window-size={size[0]},{size[1]}", f"--screenshot={png}",
                    html.as_uri()], timeout=180, check=False)
    import time
    for _ in range(60):                       # the launcher can return before the browser has written the file
        if png.exists() and png.stat().st_size > 0:
            break
        time.sleep(0.5)
    shutil.rmtree(prof, ignore_errors=True)
    notes.append(f"{name}: {png.stat().st_size if png.exists() else 'MISSING'} bytes")


def chart():
    page_png(bar_html(s.people15, "sum", "people_dry"), "15-chart")


def designer():
    from qgis.gui import QgsMessageBar, QgsModelDesignerDialog
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtWidgets import QGraphicsView
    m = mc.build_model()
    c2.HOME.mkdir(parents=True, exist_ok=True)
    path = c2.HOME / "puskesmas_loss.model3"
    assert m.toFile(str(path))
    d = QgsModelDesignerDialog(iface.mainWindow())
    d.setModel(m)
    d.resize(1500, 1000)
    d.show()
    c2.settle(20, 0.1)
    for bar in d.findChildren(QgsMessageBar):
        notes.append(f"15-model: message bar with {len(bar.items())} message(s) cleared")
        bar.clearWidgets()
    c2.settle(10, 0.1)
    view = d.findChild(QGraphicsView)
    scene = view.scene()
    view.fitInView(scene.itemsBoundingRect().adjusted(-30, -30, 30, 30), Qt.AspectRatioMode.KeepAspectRatio)
    c2.settle(20, 0.1)
    d.grab().save(str(s.OUT / "15-model.png"))
    notes.append(f"15-model: '{d.windowTitle()}', {len(scene.items())} scene items; steps {sorted(m.childAlgorithms())}; "
                 f"saved {path.name} {path.stat().st_size} bytes")
    d.hide()
    d.deleteLater()


def dialog_run():
    from qgis.PyQt.QtWidgets import QComboBox, QToolButton
    d = processing.createAlgorithmDialog(mc.build_model(), {
        "lost_puskesmas": s.pr.id(), "puskesmas_of_its_class": s.pr.id(), "friction": c9.s.dry.id(), "limit_of_its_class_seconds": 7200,
        "time_to_the_other_class": c9.layer("time_other").id(), "limit_of_the_other_class_seconds": 3600, "population": c10.s.pop.id()})
    d.setMinimumSize(1000, 860)
    d.resize(1000, 860)
    d.show()
    c2.settle(20, 0.1)
    for b in d.findChildren(QToolButton):
        if b.isCheckable() and "Iterate" in b.toolTip() and b.parent() is not None:
            combos = b.parent().findChildren(QComboBox)
            if combos and "puskesmas_remote" in combos[0].currentText():
                b.setChecked(True)
                break
    c2.settle(10, 0.1)
    notes.append(f"15-run: combos {[c.currentText() for c in d.findChildren(QComboBox) if c.isVisible()]}; iterate "
                 f"{[(b.toolTip()[:20], b.isChecked()) for b in d.findChildren(QToolButton) if b.isCheckable() and b.isVisible()]}")
    d.grab().save(str(s.OUT / "15-run.png"))
    d.close()


def iterate():
    from processing.gui.AlgorithmExecutor import executeIterating
    m = mc.build_model()
    files = []
    for lyr, t_o, lim, lim_o, tag in ((s.pr, "time_other", 7200, 3600, "remote"), (s.po, "time_remote", 3600, 7200, "other")):
        params = {"lost_puskesmas": lyr.id(), "puskesmas_of_its_class": lyr.id(), "friction": c9.s.dry.id(), "limit_of_its_class_seconds": lim, "time_to_the_other_class": c9.layer(t_o).id(),
                  "limit_of_the_other_class_seconds": lim_o, "population": c10.s.pop.id(),
                  mc.OVER: QgsProcessingOutputLayerDefinition(str(DATA / f"over_loss_{tag}.tif")),
                  mc.RESULT: QgsProcessingOutputLayerDefinition(str(DATA / f"loss_{tag}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(P)
        ok = executeIterating(m, params, "lost_puskesmas", ctx, QgsProcessingFeedback())
        got = sorted(DATA.glob(f"loss_{tag}_*.gpkg"))
        notes.append(f"iterate puskesmas_{tag}: ok {ok}; {len(got)} files")
        files += got
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in files], CRS="EPSG:9490")
    c2.write(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), "loss_dry")
    s.loss = c2.load("loss_dry")
    c4.hide(s.loss)
    rows = sorted(((f["beyond"], f["nama"], f["layer"]) for f in s.loss.getFeatures()), reverse=True)
    s.worst = rows[0]
    notes.append(f"loss_dry {s.loss.featureCount()}: most {rows[:5]}; least {rows[-1]}")


def added_map():
    """Minutes added to the nearest puskesmas when the worst one is lost."""
    kode = [f["kode"] for f in s.pk.getFeatures() if f["nama"] == LOST][0]
    left = c2.run("native:extractbyexpression", INPUT=s.pk, EXPRESSION=f'"kode" <> {kode!r}')
    left.setName("puskesmas_left")
    processing.run("grass:r.cost", {"input": c9.s.dry.source(), "start_points": left, "-k": True, "-n": True,
                                    "output": str(DATA / "time_left.tif"), "nearest": str(DATA / "alloc_left.tif")})
    t1 = c8.add(DATA / "time_left.tif", "time_left")
    t0 = c8.add(DATA / "time_all.tif", "time_all")
    added = c8.calc("minutes_added", '("time_left@1" - "time_all@1") / 60', [t1, t0])
    c4.hide(t1, t0, s.zones15)
    c8.discrete(added, ADDED, scale=1)
    lost = c2.run("native:extractbyexpression", INPUT=s.pk, EXPRESSION=f'"kode" = {kode!r}')
    lost.setName("lost")
    P.addMapLayer(lost)
    lost.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "cross2", "color": "#000000", "outline_color": "#000000", "outline_width": "0.8", "size": "5"})))
    label(lost, "\"nama\" || ' (lost)'", 10)
    label(s.pk, "\"nama\"", 8)
    c4.show(added, s.pk, c10.s.kab, lost)
    c5.on_top(added)
    c5.on_top(c10.s.kab)
    c5.on_top(s.pk)
    c5.on_top(lost)
    iface.setActiveLayer(added)
    c4.look_at(lost.extent().buffered(30000))
    s.snap("15-added")
    st = added.dataProvider().bandStatistics(1)
    notes.append(f"minutes_added ({LOST}, kode {kode}): max {st.maximumValue:.1f}, min {st.minimumValue:.1f}")
    s.pk.setLabelsEnabled(False)
    s.left15 = left


def gain_chart():
    """Section 5, steps 4 to 7: the people of each puskesmas left, joined to before by kode, the gain, its Bar plot."""
    processing.run("grass:r.grow", {"input": str(DATA / "alloc_left.tif"), "radius": 2.5, "metric": 0,
                                    "output": str(DATA / "alloc_left_grown.tif")})
    g = c8.add(DATA / "alloc_left_grown.tif", "alloc_left_grown")
    processing.run("gdal:warpreproject", dict(c10.warp_params(g), OUTPUT=str(DATA / "alloc_left_4326.tif")))
    z = c8.add(DATA / "alloc_left_4326.tif", "alloc_left_4326")
    c4.hide(g, z)
    tab = processing.run("native:rasterlayerzonalstats", {"INPUT": c10.s.pop, "BAND": 1, "ZONES": z, "ZONES_BAND": 1,
                                                       "REF_LAYER": 0, "OUTPUT_TABLE": "TEMPORARY_OUTPUT"})["OUTPUT_TABLE"]
    al = c8.add(DATA / "alloc_left.tif", "alloc_left")
    c4.hide(al)
    sampled = c2.run("native:rastersampling", INPUT=s.left15, RASTERCOPY=al, COLUMN_PREFIX="zone_")
    tab = c2.run("native:fieldcalculator", INPUT=tab, FIELD_NAME="zone_id", FIELD_TYPE=1, FIELD_LENGTH=4, FIELD_PRECISION=0,
                 FORMULA='"zone"')
    after = c2.run("native:joinattributestable", INPUT=sampled, FIELD="zone_1", INPUT_2=tab, FIELD_2="zone_id",
                   FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    jn = c2.run("native:joinattributestable", INPUT=s.people15, FIELD="kode", INPUT_2=after, FIELD_2="kode",
                FIELDS_TO_COPY=["sum"], METHOD=1, DISCARD_NONMATCHING=False, PREFIX="after_")
    gain = c2.run("native:fieldcalculator", INPUT=jn, FIELD_NAME="gain", FIELD_TYPE=0, FIELD_LENGTH=12, FIELD_PRECISION=1,
                  FORMULA='coalesce("after_sum", 0) - coalesce("sum", 0)')
    changed = c2.run("native:extractbyexpression", INPUT=gain, EXPRESSION='abs("gain") >= 0.5')
    notes.append(f"gain ({LOST}): {[(f['nama'], round(f['gain'], 1)) for f in changed.getFeatures()]}")
    page_png(bar_html(changed, "gain", "gain_kataka"), "15-gain", size=(1000, 760))


BRIDGE = int(os.environ.get("SHOT_BRIDGE", "41"))      # the worst bridge in the rainy season (qgis/check_ch15.py)


def bridge_map():
    xr = c9.layer("river_crossings")
    one = c2.run("native:extractbyexpression", INPUT=xr, EXPRESSION=f'"fid" = {BRIDGE}')
    f = next(one.getFeatures())
    buf = c2.run("native:buffer", INPUT=one, DISTANCE=150, SEGMENTS=8, END_CAP_STYLE=0, JOIN_STYLE=0, MITER_LIMIT=2, DISSOLVE=False)
    c2.write(buf, "bridge_lost")
    bl = c2.load("bridge_lost")
    c2.write(one, "bridge_point")
    bp = c2.load("bridge_point")
    bp.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "cross2", "color": "#000000", "outline_color": "#000000", "outline_width": "0.8", "size": "5"})))
    shutil.copy(DATA / "barrier.tif", DATA / "barrier_bridge.tif")
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": bl, "INPUT_RASTER": str(DATA / "barrier_bridge.tif"),
                                                       "BURN": 1, "ADD": False, "EXTRA": "-at"})
    bb = c8.add(DATA / "barrier_bridge.tif", "barrier_bridge")
    fb = c8.calc("friction_bridge", '"friction_wetroads@1" / ("barrier_bridge@1" = 0)', [c9.layer("friction_wetroads"), bb])
    processing.run("grass:r.cost", {"input": c9.s.wet.source(), "start_points": s.pk, "-k": True, "-n": True,
                                    "output": str(DATA / "time_all_wet.tif"), "nearest": str(DATA / "alloc_all_wet.tif")})
    processing.run("grass:r.cost", {"input": fb.source(), "start_points": s.pk, "-k": True, "-n": True,
                                    "output": str(DATA / "time_bridge.tif"), "nearest": str(DATA / "alloc_bridge.tif")})
    tw = c8.add(DATA / "time_all_wet.tif", "time_all_wet")
    tb = c8.add(DATA / "time_bridge.tif", "time_bridge")
    added = c8.calc("minutes_added_bridge", '("time_bridge@1" - "time_all_wet@1") / 60', [tb, tw])
    c4.hide(bb, fb, tw, tb)
    c8.discrete(added, ADDED, scale=1)
    bl.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.8"})))
    label(s.pk, "\"nama\"", 8)
    s.pk.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#000000", "outline_color": "#ffffff", "size": "2.2"})))
    rivers = c9.layer("rivers")
    for lyr in list(P.mapLayers().values()):
        c4.hide(lyr)
    c4.show(added, rivers, s.pk, bl, bp, c10.s.kab)
    c5.on_top(added)
    c5.on_top(rivers)
    c5.on_top(c10.s.kab)
    c5.on_top(s.pk)
    c5.on_top(bl)
    c5.on_top(bp)
    iface.setActiveLayer(added)
    c4.look_at(bl.extent().buffered(16000))
    s.snap("15-bridge")
    st = added.dataProvider().bandStatistics(1)
    notes.append(f"15-bridge: fid {BRIDGE} {f['highway']} {f['name']!r} over {f['river_name']!r}; minutes_added_bridge "
                 f"max {st.maximumValue:.1f}, min {st.minimumValue:.2f}")


def zones_outline(alloc, name):
    """Raster > Conversion > Polygonize of a Cost allocation map: the service areas as polygons, outline only."""
    processing.run("gdal:polygonize", {"INPUT": str(DATA / alloc), "BAND": 1, "FIELD": "DN", "EIGHT_CONNECTEDNESS": False,
                                       "OUTPUT": str(DATA / f"{name}.gpkg")})
    from qgis.core import QgsVectorLayer
    z = QgsVectorLayer(str(DATA / f"{name}.gpkg"), name, "ogr")
    P.addMapLayer(z)
    z.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#4d4d4d", "outline_width": "0.3"})))
    notes.append(f"{name}: {z.featureCount()} polygons, {len({f['DN'] for f in z.getFeatures()})} zones")
    return z


def changed_outline(added, name):
    """Where the trip changes at all: Raster calculator > 0.05 min, Polygonize, keep the value 1, Dissolve."""
    one = c8.calc(f"{name}_cells", f'"{added.name()}@1" > 0.05', [added])
    processing.run("gdal:polygonize", {"INPUT": one.source(), "BAND": 1, "FIELD": "DN", "EIGHT_CONNECTEDNESS": False,
                                       "OUTPUT": str(DATA / f"{name}_all.gpkg")})
    from qgis.core import QgsVectorLayer
    allp = QgsVectorLayer(str(DATA / f"{name}_all.gpkg"), f"{name}_all", "ogr")
    kept = c2.run("native:extractbyexpression", INPUT=allp, EXPRESSION='"DN" = 1')
    # the river cells closed in the rainy season are holes in it: Delete holes, so the line follows the edge only
    c2.write(c2.run("native:deleteholes", INPUT=c2.run("native:dissolve", INPUT=kept, FIELD=[], SEPARATE_DISJOINT=False),
                    MIN_AREA=0), name)
    ch = c2.load(name)
    ch.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "1.1", "outline_style": "dash"})))
    c4.hide(one)
    notes.append(f"{name}: area {sum(f.geometry().area() for f in ch.getFeatures()) / 1e6:,.1f} km2")
    return ch


def island_pair(tag, before, zones_before, after, zones_after, changed, marks_before, marks_after):
    """The whole island twice at the same extent, the map canvas only: the normal day, then the day of the loss."""
    for lyr in list(P.mapLayers().values()):
        c4.hide(lyr)
    for t in (before, after):
        c8.discrete(t, c9.MINUTES)
    for name, t, z, marks in (("before", before, zones_before, marks_before), ("after", after, zones_after, marks_after)):
        for lyr in list(P.mapLayers().values()):
            c4.hide(lyr)
        c4.show(t, z, changed, *marks)
        c5.on_top(t)
        c5.on_top(z)
        c5.on_top(changed)
        for m in marks:
            c5.on_top(m)
        c5.island_view()
        s.snap(f"15-{tag}-{name}", iface.mapCanvas())
    notes.append(f"15-{tag}: before {before.name()} + {zones_before.name()}, after {after.name()} + {zones_after.name()}")


def island_kataka():
    """Section 5: the normal dry day and the day Kataka is lost, the whole island."""
    za = zones_outline("alloc_all.tif", "zones_all")
    zl = zones_outline("alloc_left.tif", "zones_left")
    ch = changed_outline(c9.layer("minutes_added"), "changed_kataka")
    tl = c9.layer("time_left")
    s.pk.setLabelsEnabled(False)
    s.left15.setRenderer(s.pk.renderer().clone())
    if not P.mapLayersByName("puskesmas_left"):
        P.addMapLayer(s.left15)
    lost = P.mapLayersByName("lost")[0]
    lost.setLabelsEnabled(False)
    island_pair("kataka", s.time15, za, tl, zl, ch, [s.pk], [s.left15, lost])


def island_bridge():
    """Section 7: the normal rainy day and the day the bridge is lost, the whole island."""
    za = zones_outline("alloc_all_wet.tif", "zones_all_wet")
    zb = zones_outline("alloc_bridge.tif", "zones_bridge")
    ch = changed_outline(c9.layer("minutes_added_bridge"), "changed_bridge")
    s.pk.setLabelsEnabled(False)
    bp = P.mapLayersByName("bridge_point")[0]
    island_pair("bridge", c9.layer("time_all_wet"), za, c9.layer("time_bridge"), zb, ch, [s.pk], [s.pk, bp])


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / (f"ch15-{os.environ['SHOT_ONLY']}-checks.txt" if os.environ.get("SHOT_ONLY") else "ch15-checks.txt")).write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch15") == "ch15" and os.environ.get("SHOT_ONLY") == "new":
    # the pictures of the normal and disrupted days only (the model, its dialog and the losses table unchanged)
    s.run("ch15-new", [s.light, begin, allocation, zonal, chart, write_notes, added_map, gain_chart, write_notes,
                       bridge_map, write_notes])
elif os.environ.get("SHOT_NAME", "ch15") == "ch15" and os.environ.get("SHOT_ONLY") == "island":
    # the whole-island pairs of sections 5 and 7 only
    s.run("ch15-island", [s.light, begin, allocation, added_map, island_kataka, write_notes, bridge_map, island_bridge,
                          write_notes])
elif os.environ.get("SHOT_NAME", "ch15") == "ch15":
    s.run("ch15", [s.light, c3.question_dog, begin, write_notes, allocation, dialog_zonal, zonal,
                   c2.table("15-people", "people15", None, (1250, 560),
                            ("fid", "alamat", "provinsi", "kemampuan_pelayanan", "key", "target", "osm_match", "place_match",
                             "desa_match", "source", "in_kecamatan", "in_kabupaten"), "sum DESC"),
                   chart, write_notes, designer, dialog_run, iterate,
                   c2.table("15-losses", "loss", None, (1250, 560),
                            ("fid", "alamat", "provinsi", "kemampuan_pelayanan", "key", "target", "osm_match", "place_match",
                             "desa_match", "source", "in_kecamatan", "in_kabupaten", "path"), "beyond DESC"),
                   write_notes, added_map, gain_chart, island_kataka, write_notes, bridge_map, island_bridge, write_notes])

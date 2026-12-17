"""Screenshots of Chapter 12: the difference between our time to the nearest facility and the motorized map of
Weiss et al. (2020), their facility cells against our facilities, Warp with the Minimum resampling, and the mean
difference by kecamatan before and after the two changes.
Run with: SHOT_TIMEOUT=3000 python qgis/shoot.py ch12

The project starts where Chapter 10 ends: shots_ch10.state() builds it again without pictures (Chapter 11 adds
nothing this chapter needs). The scenario also writes figures/raw/ch12-checks.txt: what the dialogs say and what QGIS
did. qgis/check_ch12.py measures the same steps.
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsExpression, QgsFeatureRequest, QgsFillSymbol, QgsGraduatedSymbolRenderer,  # noqa: E402
                       QgsRendererRange, QgsSingleSymbolRenderer)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch10 as c10  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch12)

c9, c8, c7 = c10.c9, c10.c8, c10.c7
c5, c4, c2, c3 = c10.c5, c10.c4, c10.c2, c10.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
DIFF = [(-30, "#2166ac", "ours shorter by more than 30 min"), (-10, "#92c5de", "shorter by 10 to 30"),
        (10, "#f7f7f7", "within 10 minutes"), (30, "#f4a582", "longer by 10 to 30"),
        (100000, "#b2182b", "longer by more than 30")]
MEAN = [(-10, -5, "#4393c3", "-10 to -5"), (-5, 5, "#f7f7f7", "-5 to 5"), (5, 10, "#fddbc7", "5 to 10"),
        (10, 20, "#f4a582", "10 to 20"), (20, 30, "#d6604d", "20 to 30")]


def begin():
    c10.state()
    s.w = c8.add(DATA / "weiss2020_motorized.tif", "weiss2020_motorized")
    c4.hide(s.w)
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten", "kecamatan"):
            c4.hide(lyr)
    notes.append(f"chapter 10 state done; weiss2020_motorized {s.w.width()} x {s.w.height()}, "
                 f"{s.w.rasterUnitsPerPixelX():.10f} degrees, CRS {s.w.crs().authid()}, nodata {s.w.dataProvider().sourceNoDataValue(1)}")


def both_on_pop():
    tp, th = c9.layer("time_puskesmas"), c9.layer("time_hospital")
    s.tn = c8.calc("time_nearest", 'min("time_puskesmas@1", "time_hospital@1") / 60', [tp, th])
    c4.hide(s.tn)
    s.lyr4 = {}
    for name, src in (("time_nearest", s.tn), ("weiss2020_motorized", s.w)):
        processing.run("gdal:warpreproject", dict(c10.warp_params(src), OUTPUT=str(DATA / f"{name}_4326.tif")))
        s.lyr4[name] = c8.add(DATA / f"{name}_4326.tif", f"{name}_4326")
        c4.hide(s.lyr4[name])
    s.diff = c10.calc4326("diff_weiss", '"time_nearest_4326@1" - "weiss2020_motorized_4326@1"', [s.lyr4["time_nearest"], s.lyr4["weiss2020_motorized"]])
    pd_ = c10.calc4326("people_diff", '"sumba_population_2025@1" * "diff_weiss@1"', [s.pop, s.diff])
    pw = c10.calc4326("people_with_diff", '"sumba_population_2025@1" * ("diff_weiss@1" = "diff_weiss@1")', [s.pop, s.diff])
    a = processing.run("native:rasterlayerstatistics", {"INPUT": pd_, "BAND": 1})["SUM"]
    b = processing.run("native:rasterlayerstatistics", {"INPUT": pw, "BAND": 1})["SUM"]
    notes.append(f"diff_weiss: Sum people_diff {a:,.1f} / people_with_diff {b:,.1f} = {a / b:.2f} min")


def diff_map():
    diverging(s.diff, DIFF)
    s.kab.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.4"})))
    s.kab.triggerRepaint()
    c4.show(s.diff, s.kab)
    c4.hide(s.kec)
    c5.on_top(s.diff)
    c5.on_top(s.kab)
    iface.setActiveLayer(s.diff)
    c5.island_view()
    s.snap("12-diff")
    c4.hide(s.diff)


def facility_cells():
    processing.run("qgis:rastercalculator", {"EXPRESSION": '1 / ("weiss2020_motorized@1" = 0)', "LAYERS": [s.w], "CELLSIZE": 0,
                                             "CRS": "EPSG:4326", "OUTPUT": str(DATA / "weiss_facility_cells.tif")})
    s.fc = c8.add(DATA / "weiss_facility_cells.tif", "weiss_facility_cells")
    c4.hide(s.fc)
    st = s.fc.dataProvider().bandStatistics(1)
    pts = c2.run("native:pixelstopoints", INPUT_RASTER=s.fc, RASTER_BAND=1, FIELD_NAME="VALUE")
    c2.write(pts, "weiss_facilities")
    s.wf = c2.load("weiss_facilities")
    c4.hide(s.wf)
    s.fac = c2.run("native:mergevectorlayers", LAYERS=[s.pk, s.rs], CRS="EPSG:9490")
    s.fac.setName("facilities")
    P.addMapLayer(s.fac)
    c4.hide(s.fac)
    smp = c2.run("native:rastersampling", INPUT=s.fac, RASTERCOPY=s.w, COLUMN_PREFIX="weiss_")
    v = [f["weiss_1"] for f in smp.getFeatures()]
    jn = c2.run("native:joinbynearest", INPUT=s.wf, INPUT_2=s.fac, FIELDS_TO_COPY=["kode"], NEIGHBORS=1, PREFIX="our_")
    dist = sorted(f["distance"] for f in jn.getFeatures())
    notes.append(f"weiss_facility_cells: {s.fc.width()} x {s.fc.height()}, sum {st.sum}; weiss_facilities {s.wf.featureCount()} points, "
                 f"fields {s.wf.fields().names()}, CRS {s.wf.crs().authid()}; facilities {s.fac.featureCount()} fields "
                 f"{s.fac.fields().names()[-3:]}; weiss_1 = 0 at {sum(1 for x in v if x == 0)}, NULL {sum(1 for x in v if x is None)}; "
                 f"distance to our nearest: median {dist[len(dist) // 2]:.0f} m, over 2 km {sum(d > 2000 for d in dist)}")


def cells_map():
    k = next(s.kab.getFeatures(QgsFeatureRequest(QgsExpression("\"kabupaten\" = 'Sumba Timur'"))))
    c8.discrete(s.w, [(0.5, "#000000", "0 minutes"), (15, "#d9d9d9", "under 15 minutes"), (60, "#a6a6a6", "15 to 60"),
                      (100000, "#737373", "over 60")], scale=1)
    c2.marker(s.wf, "#e66101", 2.4, "square")
    c2.marker(s.pk, "#1a9641", 3.0, "circle")
    c2.marker(s.rs, "#08519c", 3.4, "cross")
    c4.show(s.w, s.wf, s.pk, s.rs, s.kab)
    c5.on_top(s.kab)
    c5.on_top(s.wf)
    c5.on_top(s.pk)
    c5.on_top(s.rs)
    iface.setActiveLayer(s.wf)
    c4.look_at(k.geometry().boundingBox().buffered(2000))
    s.snap("12-cells")
    c4.hide(s.w, s.wf, s.pk, s.rs)


def warp_params_1km():
    e = c9.s.dry.extent()
    return {"INPUT": c9.s.dry, "TARGET_CRS": "EPSG:9490", "RESAMPLING": 8, "TARGET_RESOLUTION": 1000,
            "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]",
            "TARGET_EXTENT_CRS": "EPSG:9490"}


def dialog_warp():
    c7.dialog("12-warp", "gdal:warpreproject", warp_params_1km(), size=(1000, 900), scroll_to="Output file resolution")()


def diverging(layer, items):
    """Classes by upper bound on a raster in minutes, below zero as well."""
    from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    from qgis.PyQt.QtGui import QColor
    ramp = QgsColorRampShader(-1000, items[-1][0])
    ramp.setColorRampType(QgsColorRampShader.Type.Discrete)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(c), lab) for v, c, lab in items])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(ramp)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def one_km():
    processing.run("gdal:warpreproject", dict(warp_params_1km(), OUTPUT=str(DATA / "friction_1km_100.tif")))
    f100 = c8.add(DATA / "friction_1km_100.tif", "friction_1km_100")
    s.f1 = c8.calc("friction_1km", '"friction_1km_100@1" * 10', [f100])
    c4.hide(f100, s.f1)
    t = c9.rcost(s.f1, s.wf, "time_1km_weiss")
    s.t1 = c8.calc("time_1km_weiss_min", '"time_1km_weiss@1" / 60', [t])
    c4.hide(t, s.t1)
    processing.run("gdal:warpreproject", dict(c10.warp_params(s.t1), OUTPUT=str(DATA / "time_1km_weiss_min_4326.tif")))
    s.t14 = c8.add(DATA / "time_1km_weiss_min_4326.tif", "time_1km_weiss_min_4326")
    c4.hide(s.t14)
    s.left = c10.calc4326("diff_weiss_left", '"time_1km_weiss_min_4326@1" - "weiss2020_motorized_4326@1"', [s.t14, s.lyr4["weiss2020_motorized"]])
    notes.append(f"friction_1km: {s.f1.width()} x {s.f1.height()}; time_1km_weiss_min_4326 {s.t14.width()} x {s.t14.height()}")


def kecamatan_table():
    z = c10.zonal(s.kec, s.pop, "pop_")
    for key, r in (("diff", s.diff), ("left", s.left)):
        pr = c10.calc4326(f"people_{key}", f'"sumba_population_2025@1" * "{r.name()}@1"', [s.pop, r])
        pw = c10.calc4326(f"people_with_{key}", f'"sumba_population_2025@1" * ("{r.name()}@1" = "{r.name()}@1")', [s.pop, r])
        z = c10.zonal(z, pr, f"{key}_")
        z = c10.zonal(z, pw, f"{key}w_")
    c2.write(z, "kecamatan_weiss")
    s.kw = c2.load("kecamatan_weiss")
    c4.hide(s.kw)
    c2.add_field(s.kw, "diff_mean", '"diff_sum" / "diffw_sum"', "double")
    c2.add_field(s.kw, "left_mean", '"left_sum" / "leftw_sum"', "double")
    rows = sorted(((round(f["diff_mean"], 1), round(f["left_mean"], 1), f["kecamatan"]) for f in s.kw.getFeatures()), reverse=True)
    notes.append(f"kecamatan_weiss: {rows[:6]} ... {rows[-3:]}; |left_mean| over 5: {sum(abs(r[1]) > 5 for r in rows)}")


def kecamatan_map(field, name):
    def step():
        ranges = [QgsRendererRange(lo, hi, QgsFillSymbol.createSimple({"color": c, "outline_color": "#636363", "outline_width": "0.2"}), lab)
                  for lo, hi, c, lab in MEAN]
        s.kw.setRenderer(QgsGraduatedSymbolRenderer(f'"{field}"', ranges))
        s.kw.triggerRepaint()
        iface.layerTreeView().refreshLayerSymbology(s.kw.id())
        c4.show(s.kw)
        c5.on_top(s.kw)
        iface.setActiveLayer(s.kw)
        c5.island_view()
        s.snap(name)
        c4.hide(s.kw)
    step.__name__ = "map_" + name.replace("-", "_")
    return step


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch12-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch12") == "ch12":
    s.run("ch12", [s.light, c3.question_dog, begin, write_notes, both_on_pop, diff_map, write_notes, facility_cells, cells_map,
                   write_notes, dialog_warp,
                   one_km, kecamatan_table, write_notes, kecamatan_map("diff_mean", "12-kecamatan"),
                   kecamatan_map("left_mean", "12-kecamatan-left"), write_notes])

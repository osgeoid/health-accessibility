"""Screenshots of Chapter 9: the roads written into the walking friction, the time to the nearest puskesmas by road
and foot, the river barrier and its settings, a river line drawn thin against all touched, a closed crossing, and
what the rainy season adds.
Run with: SHOT_TIMEOUT=3000 python qgis/shoot.py ch09

The project starts where Chapter 8 ends: shots_ch08.state() builds it again without pictures. The scenario also
writes figures/raw/ch09-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch09.py measures the same steps.
"""
import math
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsExpression, QgsFeatureRequest, QgsFillSymbol, QgsPointXY, QgsRectangle,  # noqa: E402
                       QgsSingleSymbolRenderer, QgsVectorLayer)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch08 as c8  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch09)

c7 = c8.c7
c5, c4 = c7.c6.c5, c7.c6.c5.c4
c2, c3 = c4.c2, c4.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
WET = ("CASE WHEN \"highway\" IN ('trunk', 'trunk_link', 'primary', 'primary_link', 'secondary', 'secondary_link') "
       "THEN 360 / \"speed\" ELSE 360 / (0.5 * \"speed\") END")
FRICTION = [(6, "#08306b", "roads at 60 km/h or more"), (10, "#2171b5", "roads at 40 to 50 km/h"),
            (40, "#6baed6", "roads at 9.66 to 24.14 km/h"), (200, "#fff7ec", "walking, under 200 s"),
            (500, "#fdbb84", "walking, 200 to 500 s"), (100000, "#b30000", "walking, over 500 s")]
MINUTES = [(30, "#ffffcc", "up to 30 min"), (60, "#a1dab4", "30 to 60"), (120, "#41b6c4", "60 to 120"),
           (100000, "#225ea8", "over 120")]
MORE = [(1, "#00000000", "less than 1 min more"), (10, "#fee5d9", "1 to 10 min more"), (30, "#fcae91", "10 to 30"),
        (60, "#fb6a4a", "30 to 60"), (100000, "#a50f15", "over 60")]
BAR = [(0.5, "#00000000", "open"), (1.5, "#6baed6", "closed")]
THIN = [(0.5, "#00000000", "open"), (1.5, "#08306b", "centre line only")]


def layer(name):
    return P.mapLayersByName(name)[0]


def readd(lyr):
    """A raster that a GDAL tool wrote into: drop it and add it again, so QGIS reads the new values."""
    path, name = lyr.source(), lyr.name()
    P.removeMapLayer(lyr.id())
    return c8.add(path, name)


def grid():
    e = s.fw.extent()
    return f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"


def sort(field, name):
    nofid = c2.run("native:deletecolumn", INPUT=s.roads, COLUMN=["fid"])
    o = c2.run("native:orderbyexpression", INPUT=nofid, EXPRESSION=f'"{field}"', ASCENDING=False)
    c2.write(o, name)
    lyr = c2.load(name)
    c4.hide(lyr)
    notes.append(f"{name}: first {[round(f[field], 2) for f in lyr.getFeatures()][:2]}, last {[round(f[field], 2) for f in lyr.getFeatures()][-2:]}")
    return lyr


def copy(name):
    processing.run("gdal:translate", {"INPUT": s.fw, "OUTPUT": str(DATA / f"{name}.tif")})
    lyr = c8.add(DATA / f"{name}.tif", name)
    c4.hide(lyr)
    return lyr


def burn(target, roads, field):
    processing.run("gdal:rasterize_over", {"INPUT": roads, "INPUT_RASTER": target.source(), "FIELD": field, "ADD": False})
    lyr = readd(target)
    c4.hide(lyr)
    return lyr


def rcost(friction, points, name):
    processing.run("grass:r.cost", {"input": friction, "start_points": points, "-k": True, "-n": True,
                                    "output": str(DATA / f"{name}.tif")})
    lyr = c8.add(DATA / f"{name}.tif", name)
    c4.hide(lyr)
    return lyr


def begin():
    c8.state()
    s.fw = c8.s.fr
    s.pk, s.dpts = c8.s.pk, c8.s.dpts
    s.roads, s.rs, s.cross = layer("roads"), layer("hospitals"), layer("river_crossings")
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten", "kecamatan"):
            c4.hide(lyr)
    notes.append(f"chapter 8 state done; layers {sorted(l.name() for l in P.mapLayers().values())}")


def fields():
    c2.add_field(s.roads, "road_s", '360 / "speed"', "double")
    c2.add_field(s.roads, "wet_s", WET, "double")
    s.roads = layer("roads")
    s.sorted = sort("road_s", "roads_sorted")
    s.dry = copy("friction_dry")


def dialog_rasterize():
    c2.processing_dialog("09-rasterize", "gdal:rasterize_over",
                         {"INPUT": s.sorted.id(), "INPUT_RASTER": s.dry.id(), "FIELD": "road_s", "ADD": False})()


def dry():
    s.dry = burn(s.dry, s.sorted, "road_s")
    c8.discrete(s.dry, FRICTION, scale=1)
    c4.show(s.dry)
    iface.setActiveLayer(s.dry)
    w = next(s.rs.getFeatures(QgsFeatureRequest(QgsExpression("\"nama\" LIKE '%Waingapu%'")))).geometry().asPoint()
    notes.append(f"09-friction: centred on {w.x():.0f} {w.y():.0f}")
    c4.look_at(QgsRectangle(w.x() - 14000, w.y() - 9000, w.x() + 10000, w.y() + 6000))
    s.snap("09-friction")


def times():
    c4.hide(s.dry)
    s.tp = rcost(s.dry, s.pk, "time_puskesmas")
    s.th = rcost(s.dry, s.rs, "time_hospital")
    c8.discrete(s.tp, MINUTES)
    c4.show(s.tp)
    c5.on_top(s.pk)
    c2.marker(s.pk, "#d7191c", 2.6, "triangle")
    iface.setActiveLayer(s.tp)
    c5.island_view()
    s.snap("09-time")
    st = s.tp.dataProvider().bandStatistics(1)
    notes.append(f"time_puskesmas: max {st.maximumValue / 60:.1f} min")


def rivers():
    c4.hide(s.tp, s.pk)
    ww = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    c2.write(c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION="\"waterway\" = 'river'"), "rivers")
    s.rivers = c2.load("rivers")
    c3.line_style(s.rivers, "#2c7bb6", 0.4)
    c4.hide(s.rivers)
    s.wetsorted = sort("wet_s", "roads_wet_sorted")
    s.wetroads = burn(copy("friction_wetroads"), s.wetsorted, "wet_s")


def barrier_params(extra):
    return {"INPUT": s.rivers.id(), "BURN": 1, "UNITS": 1, "WIDTH": 100, "HEIGHT": 100, "EXTENT": grid(), "NODATA": 255,
            "INIT": 0, "DATA_TYPE": 0, "EXTRA": extra}


def dialog_barrier():
    c7.dialog("09-barrier", "gdal:rasterize", barrier_params("-at"), size=(1000, 900), scroll_to="Additional command")()


def barrier():
    for name, extra in (("barrier_thin", None), ("barrier", "-at")):
        p = dict(barrier_params(extra), INPUT=s.rivers, OUTPUT=str(DATA / f"{name}.tif"))
        if extra is None:
            p.pop("EXTRA")
        processing.run("gdal:rasterize", p)
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": s.roads, "INPUT_RASTER": str(DATA / "barrier.tif"), "BURN": 0, "ADD": False})
    closed = c2.run("native:extractbyexpression", INPUT=s.cross, EXPRESSION="\"crossing\" <> 'bridge'")
    c2.write(c2.run("native:buffer", INPUT=closed, DISTANCE=150, SEGMENTS=8, END_CAP_STYLE=0, JOIN_STYLE=0, MITER_LIMIT=2,
                    DISSOLVE=False), "closed_crossings")
    s.closed = c2.load("closed_crossings")
    s.closed.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#d7191c", "outline_width": "0.5"})))
    c4.hide(s.closed)
    processing.run("gdal:rasterize_over_fixed_value", {"INPUT": s.closed, "INPUT_RASTER": str(DATA / "barrier.tif"), "BURN": 1,
                                                       "ADD": False, "EXTRA": "-at"})
    s.thin = c8.add(DATA / "barrier_thin.tif", "barrier_thin")
    s.bar = c8.add(DATA / "barrier.tif", "barrier")
    c8.discrete(s.bar, BAR, scale=1)
    c8.discrete(s.thin, THIN, scale=1)
    c4.hide(s.thin, s.bar)


def thin_picture():
    """The longest stretch of river that runs close to 45 degrees, from close: all touched against centre line."""
    best = None
    for f in s.rivers.getFeatures():
        pts = [QgsPointXY(v) for v in f.geometry().vertices()]
        for p0, p1 in zip(pts, pts[1:]):
            L = math.hypot(p1.x() - p0.x(), p1.y() - p0.y())
            ang = math.degrees(math.atan2(p1.y() - p0.y(), p1.x() - p0.x())) % 90
            if 38 <= ang <= 52 and (best is None or L > best[0]):
                best = (L, (p0.x() + p1.x()) / 2, (p0.y() + p1.y()) / 2, f["name"])
    L, x, y, nm = best
    notes.append(f"09-thin: segment {L:.0f} m of river '{nm}' at {x:.0f} {y:.0f}")
    c4.show(s.bar, s.thin, s.rivers)
    c5.on_top(s.thin)
    c5.on_top(s.rivers)
    iface.setActiveLayer(s.bar)
    c4.look_at(QgsRectangle(x - 900, y - 560, x + 900, y + 560))
    s.snap("09-thin")
    c4.hide(s.thin)


def closed_picture():
    """The closed crossing nearest to Lailunggi, the desa the rainy season moves furthest from its puskesmas."""
    d = next(s.dpts.getFeatures(QgsFeatureRequest(QgsExpression("\"desa\" = 'Lailunggi'")))).geometry()
    f = min(s.cross.getFeatures(QgsFeatureRequest(QgsExpression("\"crossing\" <> 'bridge'"))), key=lambda f: f.geometry().distance(d))
    x = f.geometry().asPoint()
    notes.append(f"09-closed: {f['crossing']} crossing of {f['highway']} '{f['name']}' over '{f['river_name']}' at {x.x():.0f} {x.y():.0f}, "
                 f"{f.geometry().distance(d) / 1000:.1f} km from the Lailunggi point")
    c4.show(s.bar, s.roads, s.cross, s.closed, s.rivers)
    c3.line_style(s.roads, "#7a7a7a", 0.3)
    c5.on_top(s.closed)
    c5.on_top(s.cross)
    iface.setActiveLayer(s.cross)
    c4.look_at(QgsRectangle(x.x() - 2400, x.y() - 1500, x.x() + 2400, x.y() + 1500))
    s.snap("09-closed")
    c4.hide(s.bar, s.roads, s.cross, s.closed, s.rivers)


def wet():
    s.wet = c8.calc("friction_wet", '"friction_wetroads@1" / ("barrier@1" = 0)', [s.wetroads, s.bar])
    c4.hide(s.wet)
    s.tpw = rcost(s.wet, s.pk, "time_puskesmas_wet")
    s.thw = rcost(s.wet, s.rs, "time_hospital_wet")


def wet_picture():
    s.more = c8.calc("wet_minus_dry", '("time_puskesmas_wet@1" - "time_puskesmas@1") / 60', [s.tpw, s.tp])
    c8.discrete(s.more, MORE, scale=1)
    c4.show(s.more)
    c5.on_top(s.pk)
    iface.setActiveLayer(s.more)
    c5.island_view()
    s.snap("09-wet")
    st = s.more.dataProvider().bandStatistics(1)
    notes.append(f"wet_minus_dry: {st.minimumValue:.2f} to {st.maximumValue:.1f} min")


def state():
    """What Chapter 9 saves, without its pictures: where Chapter 10 starts (shots_ch10.py calls this)."""
    begin()
    fields()
    s.dry = burn(s.dry, s.sorted, "road_s")
    s.tp = rcost(s.dry, s.pk, "time_puskesmas")
    s.th = rcost(s.dry, s.rs, "time_hospital")
    rivers()
    barrier()
    wet()
    notes.append(f"chapter 9 state: layers {sorted(l.name() for l in P.mapLayers().values())}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch09-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch09") == "ch09":
    s.run("ch09", [s.light, c3.question_dog, begin, write_notes, fields, dialog_rasterize, dry, times, write_notes, rivers,
                   dialog_barrier, barrier, thin_picture, closed_picture, wet, wet_picture, write_notes])

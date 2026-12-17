"""Screenshots of Chapter 8: the Raster calculator with Tobler's function, the walking speed, the r.cost dialog, the
walking time to the nearest puskesmas, and r.cost on a flat raster with 8 and 16 neighbours.
Run with: SHOT_TIMEOUT=3000 python qgis/shoot.py ch08

The project starts where Chapter 7 ends: shots_ch07.state() builds it again without pictures. The scenario also
writes figures/raw/ch08-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch08.py measures the same steps.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsColorRampShader, QgsRasterLayer, QgsRasterShader, QgsRectangle,  # noqa: E402
                       QgsSingleBandPseudoColorRenderer)
from qgis.PyQt.QtGui import QColor  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch07 as c7  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch08)
import rcost_by_hand as rb  # noqa: E402

c6 = c7.c6
c5 = c6.c5
c4 = c5.c4
c2, c3 = c4.c2, c4.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
E, PI = "2.718281828459045", "3.141592653589793"
TOBLER = f'6 * {E} ^ (-3.5 * abs(tan("slope@1" * {PI} / 180) + 0.05))'
SPEED = f'0.6 * {TOBLER} / ("landcover_9490@1" != 80)'
KANANGGAR = (868484.35, 8887750.75)
MINUTES = [(30, "#ffffcc", "up to 30 min"), (60, "#a1dab4", "30 to 60"), (120, "#41b6c4", "60 to 120"),
           (240, "#2c7fb8", "120 to 240"), (100000, "#253494", "over 240")]
RINGS = [(m, "#f0f0f0" if (m // 30) % 2 else "#969696", f"{m - 30} to {m} min") for m in range(30, 330, 30)]


def add(path, name):
    lyr = QgsRasterLayer(str(path), name)
    assert lyr.isValid(), path
    P.addMapLayer(lyr)
    return lyr


def discrete(layer, items, scale=60):
    """Classes by upper bound, in minutes, on a raster in seconds."""
    ramp = QgsColorRampShader(0, items[-1][0] * scale)
    ramp.setColorRampType(QgsColorRampShader.Type.Discrete)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v * scale, QColor(c), lab) for v, c, lab in items])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(ramp)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader))
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())


def calc(name, expression, layers):
    processing.run("qgis:rastercalculator", {"EXPRESSION": expression, "LAYERS": layers, "CELLSIZE": 0,
                                             "CRS": "EPSG:9490", "OUTPUT": str(DATA / f"{name}.tif")})
    return add(DATA / f"{name}.tif", name)


def begin():
    c7.state()
    s.pk, s.dpts = c7.s.pk, c7.s.dpts
    s.dem = add(DATA / "dem_9490.tif", "dem_9490")
    s.lc = add(DATA / "landcover_9490.tif", "landcover_9490")
    c4.hide(s.dem, s.lc)
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("puskesmas", "kabupaten", "kecamatan"):
            c4.hide(lyr)
    notes.append(f"chapter 7 state done; layers {sorted(l.name() for l in P.mapLayers().values())}")


def slope():
    processing.run("native:slope", {"INPUT": s.dem, "Z_FACTOR": 1, "OUTPUT": str(DATA / "slope.tif")})
    s.slope = add(DATA / "slope.tif", "slope")
    c4.hide(s.slope)


def dialog_calc():
    c2.processing_dialog("08-calc", "qgis:rastercalculator",
                         {"EXPRESSION": SPEED, "LAYERS": [s.slope.id(), s.lc.id()], "CELLSIZE": 0, "CRS": "EPSG:9490"})()


def speed():
    s.speed = calc("walk_speed", SPEED, [s.slope, s.lc])
    ramp = QgsColorRampShader(0, 3.1)
    ramp.setColorRampType(QgsColorRampShader.Type.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(0.5, QColor("#7f0000"), "0.5 km/h"),
                               QgsColorRampShader.ColorRampItem(1.5, QColor("#ef6548"), "1.5"),
                               QgsColorRampShader.ColorRampItem(2.5, QColor("#fdd49e"), "2.5"),
                               QgsColorRampShader.ColorRampItem(3.02, QColor("#fff7ec"), "3.02")])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(ramp)
    s.speed.setRenderer(QgsSingleBandPseudoColorRenderer(s.speed.dataProvider(), 1, shader))
    s.speed.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(s.speed.id())
    c4.hide(s.pk)
    iface.setActiveLayer(s.speed)
    c5.island_view()
    s.snap("08-speed")
    st = s.speed.dataProvider().bandStatistics(1)
    notes.append(f"walk_speed: {st.minimumValue:.3f} to {st.maximumValue:.4f} km/h")


def friction():
    s.fr = calc("friction_walk", '360 / "walk_speed@1"', [s.speed])
    c4.hide(s.fr, s.speed)


def dialog_rcost():
    c7.dialog("08-rcost", "grass:r.cost", {"input": s.fr.id(), "start_points": s.pk.id(), "-k": True, "-n": True},
              size=(1000, 820))()


def rcost():
    processing.run("grass:r.cost", {"input": s.fr, "start_points": s.pk, "-k": True, "-n": True,
                                    "output": str(DATA / "walk_puskesmas.tif")})
    s.walk = add(DATA / "walk_puskesmas.tif", "walk_puskesmas")
    discrete(s.walk, MINUTES)
    c5.on_top(s.pk)
    c2.marker(s.pk, "#d7191c", 2.6, "triangle")
    iface.setActiveLayer(s.walk)
    c5.island_view()
    s.snap("08-walk")
    st = s.walk.dataProvider().bandStatistics(1)
    notes.append(f"walk_puskesmas: max {st.maximumValue / 3600:.2f} h")


def flat():
    e = s.dem.extent()
    ext = f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"
    processing.run("native:createconstantrasterlayer", {"EXTENT": ext, "TARGET_CRS": "EPSG:9490", "PIXEL_SIZE": 100,
                                                        "NUMBER": 72, "OUTPUT": str(DATA / "flat.tif")})
    s.flat = add(DATA / "flat.tif", "flat")
    c4.hide(s.flat, s.walk, s.pk)
    for k in (False, True):
        out = DATA / f"flat_cost_{'k' if k else '8'}.tif"
        processing.run("grass:r.cost", {"input": s.flat, "start_coordinates": f"{KANANGGAR[0]},{KANANGGAR[1]} [EPSG:9490]",
                                        "-k": k, "-n": True, "output": str(out)})
        setattr(s, f"flat{int(k)}", add(out, out.stem))
        discrete(getattr(s, f"flat{int(k)}"), RINGS)
        c4.hide(getattr(s, f"flat{int(k)}"))


def flat_picture(k):
    def step():
        lyr = getattr(s, f"flat{int(k)}")
        c4.hide(s.flat0, s.flat1)
        c4.show(lyr)
        iface.setActiveLayer(lyr)
        c4.look_at(QgsRectangle(KANANGGAR[0] - 32000, KANANGGAR[1] - 22000, KANANGGAR[0] + 32000, KANANGGAR[1] + 22000))
        s.snap(f"08-flat{'16' if k else '8'}")
    step.__name__ = f"flat_picture_{int(k)}"
    return step


def by_hand():
    """What the reader runs in the Python console: rcost_by_hand.py on a clip, against r.cost on the same clip."""
    k = KANANGGAR
    processing.run("gdal:cliprasterbyextent", {"INPUT": s.fr, "PROJWIN": f"{k[0] - 15000},{k[0] + 15000},{k[1] - 15000},{k[1] + 15000} [EPSG:9490]",
                                               "OUTPUT": str(DATA / "friction_clip.tif")})
    processing.run("grass:r.cost", {"input": str(DATA / "friction_clip.tif"), "start_coordinates": f"{k[0]},{k[1]} [EPSG:9490]",
                                    "-k": True, "-n": True, "output": str(DATA / "walk_clip.tif")})
    cost, gt = rb.read(DATA / "friction_clip.tif")
    mine = rb.cumulative_cost(cost, [rb.cell_of(gt, *k)])
    grass, _ = rb.read(DATA / "walk_clip.tif")
    both = np.isfinite(mine) & np.isfinite(grass)
    notes.append(f"by hand: cells compared {both.sum()}; largest difference {np.abs(mine - grass)[both].max():.4f} s; "
                 f"largest time {np.nanmax(grass) / 60:.1f} min")


def state():
    """What Chapter 8 saves, without its pictures: where Chapter 9 starts (shots_ch09.py calls this)."""
    begin()
    slope()
    s.speed = calc("walk_speed", SPEED, [s.slope, s.lc])
    friction()
    notes.append(f"chapter 8 state: layers {sorted(l.name() for l in P.mapLayers().values())}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch08-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch08") == "ch08":
    s.run("ch08", [s.light, c3.question_dog, begin, write_notes, slope, dialog_calc, speed, friction, write_notes,
                   dialog_rcost, rcost, write_notes, flat, flat_picture(False), flat_picture(True), by_hand, write_notes])

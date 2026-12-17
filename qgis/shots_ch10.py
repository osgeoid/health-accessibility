"""Screenshots of Chapter 10: Warp onto the population grid, people beyond the limit cell by cell, the kecamatan
table, and the share of people beyond 2 hours of a hospital in the rainy season by kecamatan.
Run with: SHOT_TIMEOUT=3000 python qgis/shoot.py ch10

The project starts where Chapter 9 ends: shots_ch09.state() builds it again without pictures. The scenario also
writes figures/raw/ch10-checks.txt: what the dialogs say and what QGIS did. qgis/check_ch10.py measures the same steps.
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsExpression, QgsFeatureRequest, QgsFillSymbol, QgsGraduatedSymbolRenderer,  # noqa: E402
                       QgsRendererRange, QgsSingleSymbolRenderer)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch09 as c9  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch10)

c8, c7 = c9.c8, c9.c7
c5, c4 = c7.c6.c5, c7.c6.c5.c4
c2, c3 = c4.c2, c4.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
REMOTE = "\"karakteristik_wilayah\" IN ('Terpencil', 'Sangat Terpencil')"
OTHER = "\"karakteristik_wilayah\" IN ('Perkotaan', 'Perdesaan')"
SHARE = [(0, 1, "#fef0d9", "under 1%"), (1, 5, "#fdcc8a", "1 to 5%"), (5, 20, "#fc8d59", "5 to 20%"),
         (20, 50, "#e34a33", "20 to 50%"), (50, 100.01, "#b30000", "over 50%")]


def calc4326(name, expression, layers):
    processing.run("qgis:rastercalculator", {"EXPRESSION": expression, "LAYERS": layers, "CELLSIZE": 0,
                                             "CRS": "EPSG:4326", "OUTPUT": str(DATA / f"{name}.tif")})
    lyr = c8.add(DATA / f"{name}.tif", name)
    c4.hide(lyr)
    return lyr


def warp_params(src):
    e = s.pop.extent()
    return {"INPUT": src, "TARGET_CRS": "EPSG:4326", "RESAMPLING": 0, "TARGET_RESOLUTION": s.pop.rasterUnitsPerPixelX(),
            "TARGET_EXTENT": f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:4326]",
            "TARGET_EXTENT_CRS": "EPSG:4326"}


def begin():
    c9.state()
    s.pop = c9.layer("sumba_population_2025")
    s.kec, s.kab, s.dpop = c9.layer("kecamatan"), c9.layer("kabupaten"), c9.layer("desa_population")
    s.pk, s.rs, s.roads = c9.s.pk, c9.s.rs, c9.s.roads
    for lyr in list(P.mapLayers().values()):
        if lyr.name() not in ("kabupaten", "kecamatan"):
            c4.hide(lyr)
    notes.append(f"chapter 9 state done; layers {sorted(l.name() for l in P.mapLayers().values())}")


def limits():
    for name, expr in (("puskesmas_remote", REMOTE), ("puskesmas_other", OTHER)):
        c2.write(c2.run("native:extractbyexpression", INPUT=s.pk, EXPRESSION=expr), name)
        setattr(s, name, c2.load(name))
        c4.hide(getattr(s, name))
    notes.append(f"puskesmas_remote {s.puskesmas_remote.featureCount()}, puskesmas_other {s.puskesmas_other.featureCount()}")
    s.over = {}
    for sfx, fr in (("", c9.s.dry), ("_wet", c9.s.wet)):
        tr = c9.rcost(fr, s.puskesmas_remote, f"time_remote{sfx}")
        to = c9.rcost(fr, s.puskesmas_other, f"time_other{sfx}")
        th = c9.layer(f"time_hospital{sfx}")
        for name, expr, lyrs in ((f"over_puskesmas{sfx}", f'min("time_other{sfx}@1" - 3600, "time_remote{sfx}@1" - 7200)', [to, tr]),
                                 (f"over_hospital{sfx}", f'"time_hospital{sfx}@1" - 7200', [th])):
            c4.hide(c8.calc(name, expr, lyrs))
            processing.run("grass:r.grow", {"input": str(DATA / f"{name}.tif"), "radius": 2.5, "metric": 0,
                                            "output": str(DATA / f"{name}_grown.tif")})
            g = c8.add(DATA / f"{name}_grown.tif", f"{name}_grown")
            c4.hide(g)
            s.over[name] = g


def dialog_warp():
    c7.dialog("10-warp", "gdal:warpreproject", warp_params(s.over["over_puskesmas"]), size=(1000, 900),
              scroll_to="Output file resolution")()


def people():
    s.people = {}
    for name, g in s.over.items():
        processing.run("gdal:warpreproject", dict(warp_params(g), OUTPUT=str(DATA / f"{name}_4326.tif")))
        w = c8.add(DATA / f"{name}_4326.tif", f"{name}_4326")
        c4.hide(w)
        s.people[name] = calc4326(f"people_{name}", f'"sumba_population_2025@1" * ("{name}_4326@1" > 0)', [s.pop, w])
        st = s.people[name].dataProvider().bandStatistics(1)
        notes.append(f"people_{name}: sum {st.sum:,.1f}")


def zonal(layer, rast, prefix):
    return c2.run("native:zonalstatisticsfb", INPUT=layer, INPUT_RASTER=rast, RASTER_BAND=1, COLUMN_PREFIX=prefix, STATISTICS=[1])


def tables():
    for src, name in ((s.kec, "kecamatan_reach"), (s.dpop, "desa_reach")):
        z = zonal(src, s.pop, "pop_") if name == "kecamatan_reach" else src
        for key, prefix in (("over_puskesmas", "out_pk_"), ("over_puskesmas_wet", "out_pk_wet_"), ("over_hospital", "out_rs_"),
                            ("over_hospital_wet", "out_rs_wet_")):
            z = zonal(z, s.people[key], prefix)
        c2.write(z, name)
        setattr(s, name, c2.load(name))
        c4.hide(getattr(s, name))
    for lyr in (s.kecamatan_reach, s.desa_reach):
        f = lyr.fields().names()
        notes.append(f"{lyr.name()}: {lyr.featureCount()} features; fields {f}; "
                     + "; ".join(f"{n} {sum((x[n] or 0) for x in lyr.getFeatures()):,.1f}" for n in f if n.endswith("_sum")))


def kecamatan_map():
    lyr = s.kecamatan_reach
    ranges = [QgsRendererRange(lo, hi, QgsFillSymbol.createSimple({"color": c, "outline_color": "#636363", "outline_width": "0.2"}), lab)
              for lo, hi, c, lab in SHARE]
    lyr.setRenderer(QgsGraduatedSymbolRenderer('100 * "out_rs_wet_sum" / "pop_sum"', ranges))
    lyr.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(lyr.id())
    c4.show(lyr)
    c5.on_top(s.rs)
    c2.marker(s.rs, "#08519c", 3.2, "cross")
    iface.setActiveLayer(lyr)
    c5.island_view()
    s.snap("10-kecamatan")
    c4.hide(lyr, s.rs)


def cells_map():
    k = next(s.kec.getFeatures(QgsFeatureRequest(QgsExpression("\"kecamatan\" = 'PINU PAHAR'"))))
    c8.discrete(s.pop, [(0, "#00000000", "no one"), (1000000, "#9e9e9e", "people")], scale=1)
    lyr = s.people["over_hospital_wet"]
    c8.discrete(lyr, [(0, "#00000000", "within 2 hours"), (1000000, "#d7191c", "beyond 2 hours of a hospital")], scale=1)
    rivers = c9.layer("rivers")
    c3.line_style(s.roads, "#5a5a5a", 0.3)
    c3.line_style(rivers, "#2c7bb6", 0.4)
    s.kec.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.5"})))
    s.kec.triggerRepaint()
    c4.show(s.pop, lyr, s.roads, rivers, s.kec)
    c5.on_top(lyr)
    c5.on_top(rivers)
    c5.on_top(s.roads)
    c5.on_top(s.kec)
    iface.setActiveLayer(lyr)
    c4.look_at(k.geometry().boundingBox().buffered(1500))
    notes.append(f"10-cells: Pinu Pahar extent {k.geometry().boundingBox().toString(0)}")
    s.snap("10-cells")
    c4.hide(s.pop, lyr, s.roads, rivers)


def state():
    """What Chapter 10 saves, without its pictures: where Chapter 11 starts (shots_ch11.py calls this)."""
    begin()
    limits()
    people()
    tables()
    notes.append(f"chapter 10 state: layers {sorted(l.name() for l in P.mapLayers().values())}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch10-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch10") == "ch10":
    s.run("ch10", [s.light, c3.question_dog, begin, write_notes, limits, dialog_warp, people, write_notes, tables,
                   c2.table("10-table", "kecamatan_reach", None, (1250, 560), ("fid", "kec_kemendagri", "kab_bps", "kab_kemendagri"),
                            "out_rs_wet_sum DESC"),
                   write_notes, kecamatan_map, cells_map, write_notes])

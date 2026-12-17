"""Screenshots of Chapter 14: the pustu for the next round picked with Extract by expression, the model's dialog for
round 2 with the chosen pustu's output as its input, the rainy-season round 1 table, and the map of the people
brought within reach by three rounds in the rainy season.
Run with: SHOT_TIMEOUT=7200 python qgis/shoot.py ch14

The project starts where Chapter 13 ends: shots_ch13 builds it again (Chapter 10's state, the pustu, the model run for
every pustu) without its pictures. The rounds are the same as in qgis/check_ch14.py. The scenario also writes
figures/raw/ch14-checks.txt: what the dialogs say and what QGIS did.
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (QgsFillSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsProcessingContext,  # noqa: E402
                       QgsProcessingFeedback, QgsProcessingOutputLayerDefinition, QgsRasterLayer, QgsSingleSymbolRenderer,
                       QgsTextFormat, QgsVectorLayerSimpleLabeling)
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch13 as c13  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch14)
import model_ch13 as mc  # noqa: E402  (in SHOT_LIB, the qgis folder)

c10, c9, c8, c7 = c13.c10, c13.c9, c13.c8, c13.c7
c5, c4, c2, c3 = c13.c5, c13.c4, c13.c2, c13.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
REMOTE_P = c10.REMOTE.replace('"karakteristik', '"pk_karakteristik')
OTHER_P = c10.OTHER.replace('"karakteristik', '"pk_karakteristik')
START = {"dry": 807.5, "rainy": 4871.8}             # Chapter 10, ledger L92
REACH = [(0.5, "#00000000", "within reach before"), (1.5, "#1a9850", "brought within reach"),
         (2.5, "#b2182b", "still beyond the limit")]


def begin():
    c13.begin()
    c13.pustu()
    c13.iterate()                                   # Chapter 13: round 1 of the dry season, s.results
    for lyr in list(P.mapLayers().values()):
        if lyr.name() != "kabupaten":
            c4.hide(lyr)
    s.fwet = c9.layer("friction_wet")
    s.over_wet = c9.layer("over_puskesmas_wet")
    notes.append(f"chapter 13 state done; pustu_results {s.results.featureCount()}")


def first_best():
    f = min(s.results.getFeatures(), key=lambda f: (f["beyond"], f["name"] or ""))
    s.best1 = (f["name"], f["osm_id"], f["beyond"], f["layer"])
    notes.append(f"dry round 1 best: {s.best1}")


def dialog_next():
    c7.dialog("14-next", "native:extractbyexpression",
              {"INPUT": s.results.id(), "EXPRESSION": f'"beyond" < 807.5 AND "osm_id" <> {s.best1[1]}'}, size=(900, 620))()


def next_round():
    nxt = c2.run("native:extractbyexpression", INPUT=s.results, EXPRESSION=f'"beyond" < 807.5 AND "osm_id" <> {s.best1[1]}')
    c2.write(c2.run("native:deletecolumn", INPUT=nxt, COLUMN=["beyond", "layer", "path"]), "round_dry_2_pustu")
    s.r2 = c2.load("round_dry_2_pustu")
    s.over1 = c8.add(DATA / (s.best1[3].replace("result_", "over_") + ".tif"), s.best1[3].replace("result_", "over_"))
    c4.hide(s.r2, s.over1)
    notes.append(f"round_dry_2_pustu {s.r2.featureCount()}; fields {s.r2.fields().names()}; over {s.over1.name()}")


def dialog_round2():
    from qgis.PyQt.QtWidgets import QComboBox, QToolButton
    r2r = c2.run("native:extractbyexpression", INPUT=s.r2, EXPRESSION=REMOTE_P)
    r2r.setName("round_dry_2_remote")
    P.addMapLayer(r2r)
    c4.hide(r2r)
    d = processing.createAlgorithmDialog(mc.build_model(), {"candidate": r2r.id(), "friction": c9.s.dry.id(),
                                                            "seconds_past_the_limit_now": s.over1.id(), "limit_for_the_candidate_seconds": 7200, "population": s.pop.id()})
    d.setMinimumSize(1000, 760)
    d.resize(1000, 760)
    d.show()
    c2.settle(20, 0.1)
    for b in d.findChildren(QToolButton):
        if b.isCheckable() and "Iterate" in b.toolTip():
            b.setChecked(True)
    c2.settle(10, 0.1)
    notes.append(f"14-round2: {r2r.featureCount()} remote of {s.r2.featureCount()}; combos "
                 f"{[c.currentText() for c in d.findChildren(QComboBox) if c.isVisible()]}")
    d.grab().save(str(s.OUT / "14-round2.png"))
    d.close()


def iterate(cands, friction, over, tag):
    from processing.gui.AlgorithmExecutor import executeIterating
    m = mc.build_model()
    files = []
    for expr, limit, grp in ((REMOTE_P, 7200, "remote"), (OTHER_P, 3600, "other")):
        lyr = c2.run("native:extractbyexpression", INPUT=cands, EXPRESSION=expr)
        if lyr.featureCount() == 0:
            continue
        P.addMapLayer(lyr)
        params = {"candidate": lyr.id(), "friction": friction.id(), "seconds_past_the_limit_now": over.id(), "limit_for_the_candidate_seconds": limit, "population": s.pop.id(),
                  mc.OVER: QgsProcessingOutputLayerDefinition(str(DATA / f"over_{tag}_{grp}.tif")),
                  mc.RESULT: QgsProcessingOutputLayerDefinition(str(DATA / f"result_{tag}_{grp}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(P)
        assert executeIterating(m, params, "candidate", ctx, QgsProcessingFeedback())
        files += sorted(DATA.glob(f"result_{tag}_{grp}_*.gpkg"))
        P.removeMapLayer(lyr.id())
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in files], CRS="EPSG:9490")
    c2.write(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), tag)
    lyr = c2.load(tag)
    c4.hide(lyr)
    return lyr


def rainy_rounds():
    count, cands, over = START["rainy"], s.pustu_limit, s.over_wet
    s.chosen = []
    for k in (1, 2, 3):
        lyr = iterate(cands, s.fwet, over, f"round_rainy_{k}")
        if k == 1:
            s.rainy1 = lyr
        best = min(lyr.getFeatures(), key=lambda f: (f["beyond"], f["name"] or ""))
        notes.append(f"rainy round {k}: {lyr.featureCount()} run; best {best['name']} ({best['osm_id']}) {count} -> {best['beyond']}")
        s.chosen.append((k, best["name"], best["osm_id"], best["beyond"]))
        expr = f'"beyond" < {count:.1f} AND "osm_id" <> {best["osm_id"]}'
        count = best["beyond"]
        over = c8.add(DATA / (best["layer"].replace("result_", "over_") + ".tif"), f"over_after_rainy_{k}")
        c4.hide(over)
        cands = c2.run("native:deletecolumn", INPUT=c2.run("native:extractbyexpression", INPUT=lyr, EXPRESSION=expr),
                       COLUMN=["beyond", "layer", "path"])
    s.over_final = over
    notes.append(f"rainy chosen {s.chosen}")


def after_map():
    processing.run("grass:r.grow", {"input": s.over_final.source(), "radius": 2.5, "metric": 0,
                                    "output": str(DATA / "over_after_rainy_grown.tif")})
    after = c8.add(DATA / "over_after_rainy_grown.tif", "over_after_rainy_grown")
    before = c9.layer("over_puskesmas_wet_grown")
    reach = c8.calc("reach_rainy", f'("over_puskesmas_wet_grown@1" > 0) + ("over_after_rainy_grown@1" > 0)', [before, after])
    c4.hide(after)
    c8.discrete(reach, REACH, scale=1)
    st = processing.run("native:rasterlayeruniquevaluesreport", {"INPUT": reach, "BAND": 1})
    notes.append(f"reach_rainy cells: {st.get('TOTAL_PIXEL_COUNT')} with a value; values report {st.get('OUTPUT_HTML_FILE') is not None}")
    ids = ", ".join(str(c[2]) for c in s.chosen)
    pts = c2.run("native:extractbyexpression", INPUT=s.pustu_limit, EXPRESSION=f'"osm_id" IN ({ids})')
    pts = c2.run("native:fieldcalculator", INPUT=pts, FIELD_NAME="round", FIELD_TYPE=1, FIELD_LENGTH=2, FIELD_PRECISION=0,
                 FORMULA="CASE " + " ".join(f'WHEN "osm_id" = {c[2]} THEN {c[0]}' for c in s.chosen) + " END")
    c2.write(pts, "upgrades_rainy")
    s.up = c2.load("upgrades_rainy")
    s.up.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "triangle", "color": "#ffffff", "outline_color": "#000000", "size": "4.5"})))
    lab = QgsPalLayerSettings()
    lab.fieldName = "'Round ' || \"round\" || ': ' || coalesce(\"name\", '')"
    lab.isExpression = True
    fmt = QgsTextFormat()
    fmt.setSize(10)
    buf = fmt.buffer()
    buf.setEnabled(True)
    buf.setSize(1)
    fmt.setBuffer(buf)
    lab.setFormat(fmt)
    s.up.setLabeling(QgsVectorLayerSimpleLabeling(lab))
    s.up.setLabelsEnabled(True)
    s.kab.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.4"})))
    c4.show(reach, s.kab, s.up)
    c5.on_top(reach)
    c5.on_top(s.kab)
    c5.on_top(s.up)
    iface.setActiveLayer(reach)
    c5.island_view()
    s.snap("14-after")
    notes.append(f"upgrades_rainy {s.up.featureCount()}: {[(f['round'], f['name']) for f in s.up.getFeatures()]}")


def write_notes():
    c2.close_tables()
    P.write(str(c2.HOME / "sumba.qgz"))
    (s.OUT / "ch14-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch14") == "ch14":
    s.run("ch14", [s.light, c3.question_dog, begin, write_notes, first_best, dialog_next, next_round, dialog_round2,
                   write_notes, rainy_rounds, write_notes,
                   c2.table("14-rainy", "rainy1", None, (1250, 560),
                            ("fid", "osm_type", "amenity", "healthcare", "operator", "n", "distance", "feature_x",
                             "feature_y", "nearest_x", "nearest_y", "path"), "beyond"),
                   after_map, write_notes])

"""Measure what Chapter 16 says: the bivariate map, the atlas of kecamatan, and a package that others can run again.

  python-qgis.bat qgis/check_ch16.py

Starts where Chapter 15 ends (qgis/check_ch15.py, which runs the chapters before it, in the same temporary folder).
1. kecamatan_reach and desa_reach as Chapter 10 makes them (Zonal statistics of the population and of the people
   beyond each limit).
2. The package: Package layers (with styles) into package/sumba_results.gpkg, the rasters and the two models copied
   beside it; a new project built from the package only, saved with relative paths.
3. The bivariate map: the two shares, three classes each, nine colours; the legend as a 3 x 3 grid (Create grid);
   the class counts.
4. The atlas: one page per kecamatan, the numbers as dynamic text, a bar chart of the desa of each page; exported to
   PDF; the pages add up to the island; the desa of each page add up to the kecamatan.
5. The package moved to another folder: every layer valid, both layouts there, and both models run from it give the
   numbers of Chapters 13 and 15.
"""
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch15 as c15  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
c14, c13, c10, c9, c8, c2, c3 = c15.c14, c15.c13, c15.c10, c15.c9, c15.c8, c15.c2, c15.c3
from qgis.core import (QgsProcessing, Qgis, QgsApplication, QgsExpression, QgsExpressionContext, QgsExpressionContextUtils,  # noqa: E402
                       QgsLayoutExporter, QgsProcessingModelAlgorithm, QgsProject, QgsRasterLayer, QgsVectorLayer)
import processing  # noqa: E402
import layout_ch16 as L  # noqa: E402
import model_ch13  # noqa: E402
import model_ch15  # noqa: E402

PACKAGE_LAYERS = ["kecamatan_reach", "desa_reach", "kecamatan", "kabupaten", "puskesmas", "puskesmas_remote",
                  "puskesmas_other", "hospitals", "pustu_limit", "rivers"]
RASTERS = ["friction_dry.tif", "friction_wet.tif", "over_puskesmas.tif", "over_puskesmas_wet.tif",
           "over_puskesmas_wet_grown.tif", "time_remote.tif", "time_other.tif"]
GRID = 10000            # metres: one legend cell
GRID_X0, GRID_Y0 = 0, 8800000   # in the sea, far from Sumba (EPSG:9490): the legend map shows only the grid


def reach_layers(work, pop):
    """kecamatan_reach and desa_reach, as Chapter 10, section 6."""
    names = {"over_puskesmas": "out_pk_", "over_puskesmas_wet": "out_pk_wet_", "over_hospital": "out_rs_",
             "over_hospital_wet": "out_rs_wet_"}
    k = c10.zonal(c2.load("kecamatan"), pop, "pop_")
    d = c2.load("desa_population")
    for n, prefix in names.items():
        k = c10.zonal(k, c10.raster(work / f"people_{n}.tif"), prefix)
        d = c10.zonal(d, c10.raster(work / f"people_{n}.tif"), prefix)
    return c2.save(k, "kecamatan_reach"), c2.save(d, "desa_reach")


def evaluate(layer, expression, feature):
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    ctx.setFeature(feature)
    e = QgsExpression(expression)
    v = e.evaluate(ctx)
    assert not e.hasEvalError(), e.evalErrorString()
    return v


def field(layer, name, expression, ftype):
    c2.add_field(layer, name, expression, ftype)


def open_package(folder, project):
    """Every layer of the package gpkg and the rasters, into `project`: what the reader drags in."""
    gpkg = folder / "sumba_results.gpkg"
    out = {}
    for name in PACKAGE_LAYERS + ["bivar_legend", "desa_points_reach"]:
        lyr = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
        if lyr.isValid():
            project.addMapLayer(lyr)
            out[name] = lyr
    for r in RASTERS + ["sumba_population_2025.tif"]:
        lyr = QgsRasterLayer(str(folder / "rasters" / r), Path(r).stem)
        assert lyr.isValid(), r
        project.addMapLayer(lyr)
        out[Path(r).stem] = lyr
    return out


def main():
    c15.main()
    print("\n===== Chapter 16 =====")
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    P = np.nan_to_num(c15.rb.read(c2.DATA / "sumba_population_2025.tif")[0])

    # 1. the reach layers of Chapter 10
    kr, dr = reach_layers(work, pop)
    tk = sum(f["pop_sum"] for f in kr.getFeatures())
    print(f"kecamatan_reach {kr.featureCount()}, desa_reach {dr.featureCount()}; people in kecamatan {tk:,.1f}, "
          f"grid {P.sum():,.1f}, outside every kecamatan {P.sum() - tk:,.1f}")
    for col in ("out_pk_wet_sum", "out_rs_wet_sum"):
        print(f"  {col}: kecamatan {sum((f[col] or 0) for f in kr.getFeatures()):,.1f}, "
              f"desa {sum((f[col] or 0) for f in dr.getFeatures()):,.1f}")

    # 2. the package
    c3.grass("grass:r.grow", input=str(work / "over_puskesmas_wet.tif"), radius=2.5, metric=0,
             output=str(work / "over_puskesmas_wet_grown.tif"))
    pkg = work / "package"
    if pkg.exists():
        shutil.rmtree(pkg)
    (pkg / "rasters").mkdir(parents=True)
    (pkg / "models").mkdir()
    alg = QgsApplication.processingRegistry().algorithmById("native:package")
    print(f"Package layers parameters: {[(p.name(), p.description()) for p in alg.parameterDefinitions()]}")
    lt = alg.parameterDefinition("LAYERS").layerType()
    print(f"  Input layers take: {lt!r} (vector layers only: {lt == QgsProcessing.SourceType.TypeVector})")
    styled = [c2.load(n) for n in PACKAGE_LAYERS]
    res = processing.run("native:package", {"LAYERS": styled, "OUTPUT": str(pkg / "sumba_results.gpkg"),
                                            "OVERWRITE": True, "SAVE_STYLES": True, "SAVE_METADATA": True,
                                            "SELECTED_FEATURES_ONLY": False, "EXPORT_RELATED_LAYERS": False})
    print(f"Package layers: {res}")
    for r in RASTERS:
        shutil.copy(work / r, pkg / "rasters" / r)
    shutil.copy(c2.DATA / "sumba_population_2025.tif", pkg / "rasters" / "sumba_population_2025.tif")
    assert model_ch13.build_model().toFile(str(pkg / "models" / "pustu_upgrade.model3"))
    assert model_ch15.build_model().toFile(str(pkg / "models" / "puskesmas_loss.model3"))
    import sqlite3
    con = sqlite3.connect(pkg / "sumba_results.gpkg")
    styles = con.execute("select f_table_name, stylename, useasdefault from layer_styles").fetchall()
    con.close()
    print(f"  styles in the package: {len(styles)} {sorted(s[0] for s in styles)}")
    print(f"  package files: {sorted((str(p.relative_to(pkg)), p.stat().st_size) for p in pkg.rglob('*') if p.is_file())}")
    print(f"  package size {sum(p.stat().st_size for p in pkg.rglob('*') if p.is_file()) / 1e6:.1f} MB")

    # a new project from the package only
    proj = QgsProject()
    proj.setCrs(c2.CRS)
    lay = open_package(pkg, proj)
    k = lay["kecamatan_reach"]
    print(f"  renderer of kecamatan_reach from the package: {k.renderer().type()}; puskesmas: {lay['puskesmas'].renderer().type()}")

    # 3. the bivariate map
    field(k, "share_pk", L.SHARE_PK, "double")
    field(k, "share_rs", L.SHARE_RS, "double")
    field(k, "class_pk", L.CLASS.format(f='"share_pk"'), "int")
    field(k, "class_rs", L.CLASS.format(f='"share_rs"'), "int")
    field(k, "bivar", L.BIVAR, "text")
    cells = {}
    for f in k.getFeatures():
        cells.setdefault(f["bivar"], []).append((round(f["share_pk"], 1), round(f["share_rs"], 1), f["kecamatan"]))
    for key in sorted(cells):
        print(f"  class {key}: {len(cells[key])} kecamatan {sorted(cells[key], reverse=True)[:8]}")
    grid = processing.run("native:creategrid", {"TYPE": 2, "EXTENT": f"{GRID_X0},{GRID_X0 + 3 * GRID},{GRID_Y0},{GRID_Y0 + 3 * GRID} [EPSG:9490]",
                                                "HSPACING": GRID, "VSPACING": GRID, "HOVERLAY": 0, "VOVERLAY": 0,
                                                "CRS": "EPSG:9490", "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    old_gpkg = c2.GPKG
    c2.GPKG = pkg / "sumba_results.gpkg"
    legend = c2.save(grid, "bivar_legend")
    c2.GPKG = old_gpkg
    field(legend, "class_pk", f"1 + floor((x(centroid(@geometry)) - {GRID_X0}) / {GRID})", "int")
    field(legend, "class_rs", f"1 + floor((y(centroid(@geometry)) - {GRID_Y0}) / {GRID})", "int")
    field(legend, "bivar", L.BIVAR, "text")
    zeros = {c: sum(1 for f in k.getFeatures() if not f[c]) for c in ("out_pk_sum", "out_pk_wet_sum", "out_rs_sum", "out_rs_wet_sum")}
    print(f"  kecamatan with no one beyond (of {k.featureCount()}): {zeros}; so a tercile limit would be 0")
    print(f"  bivar_legend: {legend.featureCount()} cells, {sorted(f['bivar'] for f in legend.getFeatures())}")
    proj.addMapLayer(legend)
    L.bivariate_style(k)
    L.bivariate_style(legend, outline="#ffffff")
    kab = lay["kabupaten"]
    kab.setRenderer(__import__("qgis.core", fromlist=["QgsSingleSymbolRenderer"]).QgsSingleSymbolRenderer(
        __import__("qgis.core", fromlist=["QgsFillSymbol"]).QgsFillSymbol.createSimple(
            {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.5"})))
    bl = L.bivariate_layout(proj, k, legend, [kab], kab.extent())
    out = work / "out16"
    out.mkdir(exist_ok=True)
    ex = QgsLayoutExporter(bl)
    s = QgsLayoutExporter.ImageExportSettings()
    s.dpi = 150
    print(f"  bivariate export PNG: {ex.exportToImage(str(out / 'bivariate.png'), s)}, PDF: "
          f"{ex.exportToPdf(str(out / 'bivariate.pdf'), QgsLayoutExporter.PdfExportSettings())}")

    # 4. the atlas
    # the chart's layer: a point inside each desa, with its two shares under names of its own
    pts = processing.run("native:pointonsurface", {"INPUT": lay["desa_reach"], "ALL_PARTS": False,
                                                   "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    old_gpkg, c2.GPKG = c2.GPKG, pkg / "sumba_results.gpkg"
    dp = c2.save(pts, "desa_points_reach")
    c2.GPKG = old_gpkg
    field(dp, "desa_share_pk", L.DESA_SHARE_PK, "double")
    field(dp, "desa_share_rs", L.DESA_SHARE_RS, "double")
    proj.addMapLayer(dp)
    frame = QgsVectorLayer(f"{pkg / 'sumba_results.gpkg'}|layername=kecamatan", "kecamatan_frame", "ogr")
    proj.addMapLayer(frame)
    L.frame_style(frame)
    L.points_style(lay["puskesmas"], lay["hospitals"])
    L.beyond_style(lay["over_puskesmas_wet_grown"])
    al = L.atlas_layout(proj, k, dp, [lay["puskesmas"], lay["hospitals"], frame, lay["over_puskesmas_wet_grown"]])
    atlas = al.atlas()
    print(f"  atlas: {atlas.updateFeatures()} pages")
    pages, total, worst, wrong = [], 0.0, 0.0, []
    for i in range(atlas.count()):
        atlas.seekTo(i)
        f = atlas.layout().reportContext().feature()
        total += f["pop_sum"]
        desa = [g for g in lay["desa_reach"].getFeatures() if g["kec_kemendagri"] == f["kec_kemendagri"]]
        for col in ("wp_sum", "out_pk_wet_sum", "out_rs_wet_sum"):
            kv = f[col.replace("wp_", "pop_")] or 0
            dv = sum((g[col] or 0) for g in desa)
            worst = max(worst, abs(kv - dv))
        # what the chart takes: the points that intersect the page's kecamatan
        geom = f.geometry()
        inside = [g for g in dp.getFeatures() if g.geometry().intersects(geom)]
        if sorted(g["desa_kemendagri"] for g in inside) != sorted(g["desa_kemendagri"] for g in desa):
            wrong.append(atlas.nameForPage(i))
        touching = sum(1 for g in lay["desa_reach"].getFeatures() if g.geometry().intersects(geom))
        pages.append((atlas.nameForPage(i), f["kabupaten"], len(desa), touching))
    print(f"  pages in order: {[p[:2] for p in pages[:3]]} ... {[p[:2] for p in pages[-2:]]}; desa per page {min(p[2] for p in pages)} to "
          f"{max(p[2] for p in pages)}")
    print(f"  CHECK pages add up: people {total:,.1f} (kecamatan_reach {tk:,.1f}); desa of a page minus the page, largest {worst:.4f}")
    print(f"  chart: points intersecting the page = desa of the page on {atlas.count() - len(wrong)} of {atlas.count()} pages {wrong}; "
          f"desa polygons intersecting the page: {sum(p[3] for p in pages)} for {sum(p[2] for p in pages)} desa "
          f"(Pinu Pahar {next(p for p in pages if p[0] == 'PINU PAHAR')[2:]})")
    pk = next(f for f in k.getFeatures() if f["kecamatan"] == "PINU PAHAR")
    print("  page numbers for PINU PAHAR:")
    for expr in ('format_number("pop_sum", 0)', 'format_number(100 * "out_pk_wet_sum" / "pop_sum", 1)',
                 'format_number(100 * "out_rs_wet_sum" / "pop_sum", 1)', 'format_number("out_rs_wet_sum", 0)'):
        print(f"    {expr}: {evaluate(k, expr, pk)}")
    print(f"    desa: {sorted((g['desa'], round(g['desa_share_pk'], 1), round(g['desa_share_rs'], 1)) for g in dp.getFeatures() if g['kec_kemendagri'] == pk['kec_kemendagri'])}")
    nobody = [f["kecamatan"] for f in k.getFeatures() if (f["out_pk_wet_sum"] or 0) + (f["out_rs_wet_sum"] or 0) < 0.5]
    print(f"  pages with the 'no one beyond' note: {len(nobody)}")
    r = QgsLayoutExporter.exportToPdf(atlas, str(out / "kecamatan_atlas.pdf"), QgsLayoutExporter.PdfExportSettings())
    print(f"  atlas PDF: {r}; {(out / 'kecamatan_atlas.pdf').stat().st_size / 1e6:.1f} MB")
    # two pages as pictures, through the atlas export (as the Layout Designer does): the chart shows each page's desa
    s = QgsLayoutExporter.ImageExportSettings()
    s.dpi = 120
    atlas.setFilenameExpression("'atlas_' || replace(\"kecamatan\", ' ', '_')")
    atlas.setFilterFeatures(True)
    atlas.setFilterExpression("\"kecamatan\" IN ('PINU PAHAR', 'KOTA TAMBOLAKA')")
    atlas.updateFeatures()
    print(f"  two pages as PNG: {QgsLayoutExporter.exportToImage(atlas, str(out / 'x'), 'png', s)}")
    # the same chart with the kecamatan's field names: count the hospital-coloured pixels of the chart on the page
    from qgis.PyQt.QtGui import QImage, QColor
    chart = next(it for it in al.items() if it.__class__.__name__ == "QgsLayoutItemChart")
    atlas.setFilterExpression("\"kecamatan\" = 'PINU PAHAR'")
    atlas.updateFeatures()
    counts = {}
    for tag, src, ys in (("own names", dp, ('"desa_share_pk"', '"desa_share_rs"')),
                         ("kecamatan names", dp, (L.DESA_SHARE_PK, L.DESA_SHARE_RS))):
        series = chart.seriesList()
        for sd, y in zip(series, ys):
            sd.setYExpression(y)
        chart.setSeriesList(series)
        atlas.setFilenameExpression(f"'shade_{tag.split()[0]}'")
        QgsLayoutExporter.exportToImage(atlas, str(out / "x"), "png", s)
        img = QImage(str(out / f"shade_{tag.split()[0]}.png"))
        target = QColor(L.COLOURS["1-3"])
        y0 = int(img.height() * 190 / 297)
        n = sum(1 for yy in range(y0, img.height(), 2) for xx in range(0, img.width(), 2)
                if QColor(img.pixel(xx, yy)).rgb() == target.rgb())
        counts[tag] = n
    print(f"  chart, hospital bars on the page of Pinu Pahar, pixels (every 2nd): {counts}")
    series = chart.seriesList()
    for sd, y in zip(series, ('"desa_share_pk"', '"desa_share_rs"')):
        sd.setYExpression(y)
    chart.setSeriesList(series)
    atlas.setFilterFeatures(False)
    atlas.setFilenameExpression("'kecamatan_' || \"kec_kemendagri\"")
    atlas.updateFeatures()
    proj.setFilePathStorage(Qgis.FilePathType.Relative)
    assert proj.write(str(pkg / "sumba_results.qgz"))
    print(f"  project saved: {(pkg / 'sumba_results.qgz').stat().st_size} bytes, relative paths")

    # 5. the package moved: the final check
    moved = work / "elsewhere" / "sumba_package"
    if moved.parent.exists():
        shutil.rmtree(moved.parent)
    shutil.copytree(pkg, moved)
    other = QgsProject()
    assert other.read(str(moved / "sumba_results.qgz"))
    bad = [lyr.name() for lyr in other.mapLayers().values() if not lyr.isValid()]
    srcs = sorted({Path(lyr.source().split("|")[0]).parent.name for lyr in other.mapLayers().values()})
    lays = [lo.name() for lo in other.layoutManager().layouts()]
    al2 = other.layoutManager().layoutByName("kecamatan")
    print(f"CHECK moved package: {len(other.mapLayers())} layers, not valid {bad}; source folders {srcs}; layouts {lays}; "
          f"atlas pages {al2.atlas().updateFeatures()}")
    ml = {lyr.name(): lyr for lyr in other.mapLayers().values()}
    m13 = QgsProcessingModelAlgorithm()
    assert m13.fromFile(str(moved / "models" / "pustu_upgrade.model3"))
    one = processing.run("native:extractbyexpression", {"INPUT": ml["pustu_limit"], "EXPRESSION": '"osm_id" = 2264514255',
                                                        "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    r13, _ = c13.run_model(m13, {"candidate": one, "friction": ml["friction_dry"], "seconds_past_the_limit_now": ml["over_puskesmas"],
                                 "limit_for_the_candidate_seconds": 7200, "population": ml["sumba_population_2025"],
                                 model_ch13.OVER: "TEMPORARY_OUTPUT", model_ch13.RESULT: "TEMPORARY_OUTPUT"})
    m15 = QgsProcessingModelAlgorithm()
    assert m15.fromFile(str(moved / "models" / "puskesmas_loss.model3"))
    lost = processing.run("native:extractbyexpression", {"INPUT": ml["puskesmas_remote"], "EXPRESSION": "\"nama\" = 'KATAKA'",
                                                         "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    r15, _ = c13.run_model(m15, {"lost_puskesmas": lost, "puskesmas_of_its_class": ml["puskesmas_remote"], "friction": ml["friction_dry"],
                                 "limit_of_its_class_seconds": 7200, "time_to_the_other_class": ml["time_other"],
                                 "limit_of_the_other_class_seconds": 3600, "population": ml["sumba_population_2025"],
                                 model_ch15.OVER: "TEMPORARY_OUTPUT", model_ch15.RESULT: "TEMPORARY_OUTPUT"})
    print(f"CHECK models from the moved package: Pustu Kawatu {r13['CHILD_RESULTS']['stats']['SUM']:,.4f} (Chapter 13: 760.2); "
          f"Kataka lost {r15['CHILD_RESULTS']['stats']['SUM']:,.4f} (Chapter 15: 878.8)")


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

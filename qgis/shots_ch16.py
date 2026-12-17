"""Screenshots of Chapter 16: the package, the bivariate classes, the two layouts in the Layout Designer (with the
Chart item and the atlas), and two of the pages they export.
Run with: SHOT_TIMEOUT=7200 python qgis/shoot.py ch16

The project starts where Chapter 10 ends: shots_ch10.state() builds it again without pictures, and shots_ch13.pustu()
adds `pustu_limit` (Chapter 13). Then, as the chapter does: Package layers into sumba/package, the rasters and the
models copied beside it, a new project from the package only, the bivariate map, the two layouts (qgis/layout_ch16.py,
the same code qgis/check_ch16.py runs), the exports, and the project saved with relative paths. Writes
figures/raw/ch16-checks.txt: what the dialogs say and what QGIS did.
"""
import os
import shutil
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
import processing  # noqa: E402
from qgis.core import (Qgis, QgsFillSymbol, QgsLayoutExporter, QgsProject, QgsRasterLayer,  # noqa: E402
                       QgsSingleSymbolRenderer, QgsVectorLayer)
from qgis.PyQt.QtWidgets import QDockWidget  # noqa: E402
from qgis.utils import iface  # noqa: E402

import shotlib as s  # noqa: E402
import shots_ch10 as c10  # noqa: E402  (does not take its own pictures: SHOT_NAME is ch16)
import shots_ch13 as c13s  # noqa: E402
import layout_ch16 as L  # noqa: E402
import model_ch13  # noqa: E402
import model_ch15  # noqa: E402

c9, c8, c7 = c10.c9, c10.c8, c10.c7
c5, c4, c2, c3 = c10.c5, c10.c4, c10.c2, c10.c3
P, notes = c2.P, c2.notes
DATA = c2.DATA
PKG = c2.HOME / "package"
PACKAGE_LAYERS = ["kecamatan_reach", "desa_reach", "kecamatan", "kabupaten", "puskesmas", "puskesmas_remote",
                  "puskesmas_other", "hospitals", "pustu_limit", "rivers"]
RASTERS = ["friction_dry.tif", "friction_wet.tif", "over_puskesmas.tif", "over_puskesmas_wet.tif",
           "over_puskesmas_wet_grown.tif", "time_remote.tif", "time_other.tif"]
GRID = 10000
GRID_X0, GRID_Y0 = 0, 8800000
PAGE = os.environ.get("SHOT_PAGE", "PINU PAHAR")


def begin():
    c10.state()
    c13s.pustu()
    notes.append(f"chapter 10 state and pustu_limit: layers {sorted(l.name() for l in P.mapLayers().values())}")


def layer(name):
    return P.mapLayersByName(name)[0]


def dialog_package():
    c7.dialog("16-package", "native:package", {"LAYERS": [layer(n).id() for n in PACKAGE_LAYERS],
                                                "OUTPUT": str(PKG / "sumba_results.gpkg"), "OVERWRITE": True,
                                                "SAVE_STYLES": True, "SAVE_METADATA": True}, size=(1000, 860))()


def package():
    if PKG.exists():
        shutil.rmtree(PKG)
    (PKG / "rasters").mkdir(parents=True)
    (PKG / "models").mkdir()
    res = processing.run("native:package", {"LAYERS": [layer(n) for n in PACKAGE_LAYERS],
                                            "OUTPUT": str(PKG / "sumba_results.gpkg"), "OVERWRITE": True,
                                            "SAVE_STYLES": True, "SAVE_METADATA": True})
    for r in RASTERS:
        shutil.copy(DATA / r, PKG / "rasters" / r)
    shutil.copy(DATA / "sumba_population_2025.tif", PKG / "rasters" / "sumba_population_2025.tif")
    assert model_ch13.build_model().toFile(str(PKG / "models" / "pustu_upgrade.model3"))
    assert model_ch15.build_model().toFile(str(PKG / "models" / "puskesmas_loss.model3"))
    files = sorted((str(p.relative_to(PKG)), p.stat().st_size) for p in PKG.rglob("*") if p.is_file())
    notes.append(f"Package layers: {len(res['OUTPUT_LAYERS'])} layers; files {files}; "
                 f"{sum(p.stat().st_size for p in PKG.rglob('*') if p.is_file()) / 1e6:.1f} MB")


def new_project():
    """Project > New, then the layers of the package only: what the chapter's readers drag in."""
    iface.newProject(False)
    c2.settle(10, 0.1)
    P.setCrs(c2.CRS)
    old = c2.GPKG
    c2.GPKG = PKG / "sumba_results.gpkg"
    for n in PACKAGE_LAYERS:
        setattr(s, f"p_{n}", c2.load(n))
    c2.GPKG = old
    for r in RASTERS + ["sumba_population_2025.tif"]:
        lyr = c8.add(PKG / "rasters" / r, r[:-4])
        c4.hide(lyr)
    for n in PACKAGE_LAYERS:
        if n not in ("kecamatan_reach", "kabupaten"):
            c4.hide(getattr(s, f"p_{n}"))
    P.setCrs(c2.CRS)                                   # the first layer added may have set another
    root = P.layerTreeRoot()
    for node in root.findLayers():
        node.setExpanded(False)
    for n in ("kabupaten", "kecamatan_reach"):         # the two layers of the map on top of the panel
        node = root.findLayer(getattr(s, f"p_{n}").id())
        clone = node.clone()
        root.insertChildNode(0, clone)
        root.removeChildNode(node)
    notes.append(f"new project from the package: {sorted(l.name() for l in P.mapLayers().values())}; "
                 f"renderers {[(n, getattr(s, 'p_' + n).renderer().type()) for n in PACKAGE_LAYERS]}")


def classes():
    k = s.p_kecamatan_reach
    c2.add_field(k, "share_pk", L.SHARE_PK, "double")
    c2.add_field(k, "share_rs", L.SHARE_RS, "double")
    c2.add_field(k, "class_pk", L.CLASS.format(f='"share_pk"'), "int64")
    c2.add_field(k, "class_rs", L.CLASS.format(f='"share_rs"'), "int64")
    c2.add_field(k, "bivar", L.BIVAR, "text")
    grid = processing.run("native:creategrid", {"TYPE": 2, "EXTENT": f"{GRID_X0},{GRID_X0 + 3 * GRID},{GRID_Y0},{GRID_Y0 + 3 * GRID} [EPSG:9490]",
                                                "HSPACING": GRID, "VSPACING": GRID, "HOVERLAY": 0, "VOVERLAY": 0,
                                                "CRS": "EPSG:9490", "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    old = c2.GPKG
    c2.GPKG = PKG / "sumba_results.gpkg"
    c2.write(grid, "bivar_legend")
    s.legend = c2.load("bivar_legend")
    c2.GPKG = old
    c2.add_field(s.legend, "class_pk", f"1 + floor((x(centroid(@geometry)) - {GRID_X0}) / {GRID})", "int64")
    c2.add_field(s.legend, "class_rs", f"1 + floor((y(centroid(@geometry)) - {GRID_Y0}) / {GRID})", "int64")
    c2.add_field(s.legend, "bivar", L.BIVAR, "text")
    L.bivariate_style(k)
    L.bivariate_style(s.legend)
    s.p_kabupaten.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "#00000000", "outline_color": "#000000", "outline_width": "0.5"})))
    c4.hide(s.legend)
    iface.setActiveLayer(s.p_kabupaten)
    iface.zoomToActiveLayer()
    s.kr = k
    counts = {}
    for f in k.getFeatures():
        counts[f["bivar"]] = counts.get(f["bivar"], 0) + 1
    notes.append(f"classes: {dict(sorted(counts.items()))}; legend {sorted(f['bivar'] for f in s.legend.getFeatures())}")


def bivariate_map():
    s.snap("16-map")


def layouts():
    k = s.kr
    s.bl = L.bivariate_layout(P, k, s.legend, [s.p_kabupaten], s.p_kabupaten.extent())
    pts = processing.run("native:pointonsurface", {"INPUT": s.p_desa_reach, "ALL_PARTS": False, "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    old = c2.GPKG
    c2.GPKG = PKG / "sumba_results.gpkg"
    c2.write(pts, "desa_points_reach")
    s.dp = c2.load("desa_points_reach")
    c2.GPKG = old
    c2.add_field(s.dp, "desa_share_pk", L.DESA_SHARE_PK, "double")
    c2.add_field(s.dp, "desa_share_rs", L.DESA_SHARE_RS, "double")
    c4.hide(s.dp)
    frame = QgsVectorLayer(f"{PKG / 'sumba_results.gpkg'}|layername=kecamatan", "kecamatan_frame", "ogr")
    P.addMapLayer(frame)
    c4.hide(frame)
    L.frame_style(frame)
    L.points_style(s.p_puskesmas, s.p_hospitals)
    grown = layer("over_puskesmas_wet_grown")
    L.beyond_style(grown)
    s.al = L.atlas_layout(P, k, s.dp, [s.p_puskesmas, s.p_hospitals, frame, grown])
    notes.append(f"layouts {[lo.name() for lo in P.layoutManager().layouts()]}; atlas pages {s.al.atlas().updateFeatures()}")


def designer(get_layout, name, select=None, atlas=False, dock=None):
    def step():
        d = iface.openLayoutDesigner(get_layout())
        w = d.window()
        w.showNormal()
        w.resize(*s.SIZE)
        c2.settle(10, 0.2)
        if atlas:
            d.setAtlasPreviewEnabled(True)
            f = next(x for x in s.kr.getFeatures() if x["kecamatan"] == PAGE)
            d.setAtlasFeature(f)
        if select is not None:
            item = select()
            d.selectItems([item])
        for dw in w.findChildren(QDockWidget):
            if dock and dw.objectName() == dock:
                dw.show()
                dw.raise_()
        c2.settle(10, 0.2)
        d.view().zoomFull()
        for it in get_layout().items():                  # map items draw in the background: give them time
            if hasattr(it, "invalidateCache"):
                it.invalidateCache()
        c2.settle(60, 0.25)
        assert w.grab().save(str(s.OUT / f"{name}.png")), name
        notes.append(f"{name}: docks {[(dw.objectName(), dw.isVisible()) for dw in w.findChildren(QDockWidget)]}")
        w.close()
        c2.settle(5, 0.1)
    step.__name__ = "designer_" + name.replace("-", "_")
    return step


def chart_item():
    return next(it for it in s.al.items() if it.__class__.__name__ == "QgsLayoutItemChart")


def exports():
    out = PKG / "exports"
    out.mkdir(exist_ok=True)
    st = QgsLayoutExporter.ImageExportSettings()
    st.dpi = 150
    r = QgsLayoutExporter(s.bl).exportToImage(str(s.OUT / "16-bivariate.png"), st)
    QgsLayoutExporter(s.bl).exportToPdf(str(out / "bivariate.pdf"), QgsLayoutExporter.PdfExportSettings())
    atlas = s.al.atlas()
    pdf = QgsLayoutExporter.exportToPdf(atlas, str(out / "kecamatan_atlas.pdf"), QgsLayoutExporter.PdfExportSettings())
    st.dpi = 110
    # every page, as the Layout Designer's Export Atlas as Images does; then the one of PAGE (a filtered atlas
    # would number it "1 of 1")
    pages = out / "pages"
    pages.mkdir(exist_ok=True)
    atlas.setFilenameExpression("'page_' || @atlas_featurenumber")
    pg = QgsLayoutExporter.exportToImage(atlas, str(pages / "x"), "png", st)
    atlas.setFilenameExpression("'kecamatan_' || \"kec_kemendagri\"")
    atlas.updateFeatures()
    number = next(i + 1 for i in range(atlas.count()) if atlas.nameForPage(i) == PAGE)
    shutil.copy(pages / f"page_{number}.png", s.OUT / "16-page.png")
    notes.append(f"exports: bivariate png {r}; atlas pdf {pdf}, {(out / 'kecamatan_atlas.pdf').stat().st_size / 1e6:.1f} MB; "
                 f"pages png {pg}; {PAGE} is page {number}")


def save_package():
    P.setFilePathStorage(Qgis.FilePathType.Relative)
    assert P.write(str(PKG / "sumba_results.qgz"))
    moved = s.WORK / "elsewhere" / "sumba_package"
    if moved.parent.exists():
        shutil.rmtree(moved.parent)
    shutil.copytree(PKG, moved, ignore=shutil.ignore_patterns("exports"))
    other = QgsProject()
    assert other.read(str(moved / "sumba_results.qgz"))
    bad = [lyr.name() for lyr in other.mapLayers().values() if not lyr.isValid()]
    notes.append(f"package project saved, relative; moved copy: {len(other.mapLayers())} layers, not valid {bad}; "
                 f"layouts {[lo.name() for lo in other.layoutManager().layouts()]}")


def write_notes():
    c2.close_tables()
    (s.OUT / "ch16-checks.txt").write_text("\n".join(notes).replace("\u2014", "-") + "\n", encoding="utf-8")


if os.environ.get("SHOT_NAME", "ch16") == "ch16":
    s.run("ch16", [s.light, c3.question_dog, begin, write_notes, dialog_package, package, new_project, classes,
                   c2.table("16-classes", "kr", None, (1250, 560),
                            ("fid", "kec_kemendagri", "kab_bps", "kab_kemendagri", "out_pk_sum", "out_rs_sum"),
                            "share_pk DESC"),
                   bivariate_map, write_notes, layouts,
                   designer(lambda: s.bl, "16-layout"),
                   designer(lambda: s.al, "16-atlas", atlas=True, dock="AtlasDock"),
                   designer(lambda: s.al, "16-chart", select=chart_item, atlas=True, dock="ItemDock"),
                   write_notes, exports, save_package, write_notes])

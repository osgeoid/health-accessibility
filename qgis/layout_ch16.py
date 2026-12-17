"""The two print layouts of Chapter 16, built the way the chapter builds them in the Layout Designer.

Used by qgis/check_ch16.py (which exports them and measures the pages) and qgis/shots_ch16.py (which shows them).

- bivariate_style(layer) and legend_style(layer): the nine classes of the bivariate map, by the field "bivar".
- bivariate_layout(project, ...): A4 landscape, the island map, the legend grid as a second map, axis text, a scale
  bar, the sources.
- atlas_layout(project, ...): A4 portrait, one page per kecamatan of `kecamatan_reach`: the map, the numbers as
  dynamic text, and a bar chart of the desa of the page (the Chart item, QGIS 4.4 core). The chart reads
  `desa_points_reach` (Point on surface of `desa_reach`) with "Only show features which intersect the atlas feature",
  so a desa that only touches the kecamatan stays out; its fields `desa_share_pk` and `desa_share_rs` have names the
  kecamatan layer does not have (with a shared name, the bars did not show the desa's values: qgis/check_ch16.py).
"""
from qgis.core import (Qgis, QgsBarChartPlot, QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsFillSymbol,
                       QgsLayoutItemChart, QgsMarkerSymbol, QgsRasterShader, QgsSingleBandPseudoColorRenderer,
                       QgsSingleSymbolRenderer,
                       QgsLayoutItemLabel, QgsLayoutItemMap, QgsLayoutItemPage, QgsLayoutItemScaleBar, QgsLayoutMeasurement,
                       QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsRendererCategory, QgsRuleBasedRenderer,
                       QgsUnitTypes)
from qgis.PyQt.QtGui import QColor, QFont

# Columns: the share beyond the puskesmas limit (1 low to 3 high); rows: the share beyond the hospital limit.
# Grey to teal and grey to magenta, mixed by multiplying (each channel x * y / 232): computed, not copied.
COLOURS = {"1-1": "#e8e8e8", "2-1": "#a5d6dc", "3-1": "#4dacbe",
           "1-2": "#dea5c8", "2-2": "#9e98be", "3-2": "#4a7aa4",
           "1-3": "#c05096", "2-3": "#894a8e", "3-3": "#403b7b"}
NAMES = {1: "under 1%", 2: "1 to 5%", 3: "5% or more"}
CLASS = "CASE WHEN {f} < 1 THEN 1 WHEN {f} < 5 THEN 2 ELSE 3 END"
SHARE_PK = '100 * "out_pk_wet_sum" / "pop_sum"'
SHARE_RS = '100 * "out_rs_wet_sum" / "pop_sum"'
BIVAR = "to_string(\"class_pk\") || '-' || to_string(\"class_rs\")"
THIS_KECAMATAN = "\"kec_kemendagri\" = attribute(@atlas_feature, 'kec_kemendagri')"
DESA_SHARE_PK = '100 * "out_pk_wet_sum" / "wp_sum"'
DESA_SHARE_RS = '100 * "out_rs_wet_sum" / "wp_sum"'
SOURCES = ("People: WorldPop 2025 (100 m). Puskesmas: KMK 1690/2024; hospitals: SIRS; roads and rivers: OpenStreetMap. "
           "Travel time: this tutorial, Chapters 9 and 10. The rainy season is a scenario (Chapter 9).")
NUMBERS = ("People (WorldPop 2025): [% format_number(\"pop_sum\", 0) %]\n"
           "Beyond the puskesmas limit, dry season: [% format_number(\"out_pk_sum\", 0) %] "
           "([% format_number(100 * \"out_pk_sum\" / \"pop_sum\", 1) %]%)\n"
           "Beyond the puskesmas limit, rainy season: [% format_number(\"out_pk_wet_sum\", 0) %] "
           "([% format_number(100 * \"out_pk_wet_sum\" / \"pop_sum\", 1) %]%)\n"
           "Beyond 2 hours of a hospital, dry season: [% format_number(\"out_rs_sum\", 0) %] "
           "([% format_number(100 * \"out_rs_sum\" / \"pop_sum\", 1) %]%)\n"
           "Beyond 2 hours of a hospital, rainy season: [% format_number(\"out_rs_wet_sum\", 0) %] "
           "([% format_number(100 * \"out_rs_wet_sum\" / \"pop_sum\", 1) %]%)")
NOBODY = ("[% if(\"out_pk_wet_sum\" + \"out_rs_wet_sum\" < 0.5, "
          "'No one in this kecamatan lives beyond either limit, even in the rainy season.', '') %]")


def mm(v):
    return QgsLayoutMeasurement(v, QgsUnitTypes.LayoutUnit.LayoutMillimeters)


def place(item, x, y, w, h):
    item.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutUnit.LayoutMillimeters))
    item.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutUnit.LayoutMillimeters))


def label(layout, text, x, y, w, h, size=10, bold=False):
    lab = QgsLayoutItemLabel(layout)
    lab.setText(text)
    f = lab.textFormat()
    font = QFont(f.font())
    font.setBold(bold)
    f.setFont(font)
    f.setSize(size)
    lab.setTextFormat(f)
    layout.addLayoutItem(lab)
    place(lab, x, y, w, h)
    return lab


def bivariate_style(layer, outline="#ffffff"):
    cats = []
    for key, col in COLOURS.items():
        x, y = (int(v) for v in key.split("-"))
        sym = QgsFillSymbol.createSimple({"color": col, "outline_color": outline, "outline_width": "0.2"})
        cats.append(QgsRendererCategory(key, sym, f"puskesmas {NAMES[x]}, hospital {NAMES[y]}"))
    layer.setRenderer(QgsCategorizedSymbolRenderer("bivar", cats))
    layer.triggerRepaint()


def page(project, name, landscape):
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    p = layout.pageCollection().page(0)
    p.setPageSize("A4", QgsLayoutItemPage.Orientation.Landscape if landscape else QgsLayoutItemPage.Orientation.Portrait)
    for old in project.layoutManager().layouts():
        if old.name() == name:
            project.layoutManager().removeLayout(old)
    project.layoutManager().addLayout(layout)
    return layout


def bivariate_layout(project, reach, legend, frame_layers, extent):
    """A4 landscape: the island by the two shares, rainy season."""
    layout = page(project, "bivariate", True)
    m = QgsLayoutItemMap(layout)
    m.setLayers([reach] + frame_layers)
    m.setKeepLayerSet(True)
    layout.addLayoutItem(m)
    place(m, 8, 22, 210, 150)
    m.setCrs(reach.crs())               # not the project's CRS: the extent is in the layer's
    m.zoomToExtent(extent)
    m.setFrameEnabled(True)
    label(layout, "Where both the puskesmas and the hospital are out of reach in the rainy season", 8, 6, 280, 10, 16, True)
    label(layout, "Share of the people of each kecamatan beyond the limit: 60 or 120 minutes for a puskesmas, "
                  "2 hours for a hospital (Permenkes 19/2024)", 8, 14, 280, 7, 9)
    g = QgsLayoutItemMap(layout)
    g.setLayers([legend])
    g.setKeepLayerSet(True)
    layout.addLayoutItem(g)
    place(g, 242, 46, 36, 36)
    g.setCrs(legend.crs())
    g.zoomToExtent(legend.extent())
    g.setBackgroundEnabled(False)
    label(layout, "Hospital: beyond 2 hours", 230, 34, 60, 5, 8, True)
    label(layout, "\u2191", 236, 40, 5, 5, 9)
    for i, t in enumerate(("5% or more", "1 to 5%", "under 1%")):
        label(layout, t, 222, 50 + 12 * i, 19, 5, 6)
    for i, t in enumerate(("under 1%", "1 to 5%", "5% or\nmore")):
        label(layout, t, 242 + 12 * i, 83, 12, 7, 6)
    label(layout, "Puskesmas: beyond the limit \u2192", 230, 91, 62, 5, 8, True)
    sb = QgsLayoutItemScaleBar(layout)
    sb.setStyle("Single Box")
    sb.setLinkedMap(m)
    sb.setUnits(Qgis.DistanceUnit.Kilometers)
    sb.setUnitLabel("km")
    sb.setUnitsPerSegment(20)
    sb.setNumberOfSegments(3)
    sb.setNumberOfSegmentsLeft(0)
    layout.addLayoutItem(sb)
    small(sb)
    sb.attemptMove(QgsLayoutPoint(12, 160, QgsUnitTypes.LayoutUnit.LayoutMillimeters))
    label(layout, SOURCES, 8, 176, 210, 12, 7)
    label(layout, "The share of the people of each kecamatan who live beyond the limit, in three classes for each. "
                  "Grey: under 1% for both. Dark blue: 5% or more for both.", 225, 102, 64, 24, 7)
    return layout


def frame_style(layer):
    """Kecamatan outlines; the kecamatan of the page drawn thick, the others greyed out."""
    root = QgsRuleBasedRenderer.Rule(None)
    on = QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple({"color": "#00000000", "outline_color": "#000000",
                                                              "outline_width": "0.8"}), filterExp=THIS_KECAMATAN,
                                   label="this kecamatan")
    off = QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple({"color": "#b3ffffff", "outline_color": "#808080",
                                                               "outline_width": "0.2"}), elseRule=True,
                                    label="other kecamatan")
    root.appendChild(on)
    root.appendChild(off)
    layer.setRenderer(QgsRuleBasedRenderer(root))
    layer.triggerRepaint()


def small(scalebar, size=8):
    f = scalebar.textFormat()
    f.setSize(size)
    scalebar.setTextFormat(f)


def points_style(puskesmas, hospitals):
    puskesmas.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#000000", "outline_color": "#ffffff", "size": "2.4"})))
    hospitals.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "cross2", "color": "#000000", "outline_color": "#000000", "outline_width": "0.6", "size": "4"})))


def beyond_style(raster):
    """Seconds past the limit: red where above 0, nothing elsewhere (Singleband pseudocolor, Discrete)."""
    ramp = QgsColorRampShader(-1e9, 1e9)
    ramp.setColorRampType(QgsColorRampShader.Type.Discrete)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(0, QColor(0, 0, 0, 0), "within the limit"),
                               QgsColorRampShader.ColorRampItem(float("inf"), QColor("#d7301f"), "beyond the limit")])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(ramp)
    raster.setRenderer(QgsSingleBandPseudoColorRenderer(raster.dataProvider(), 1, shader))
    raster.triggerRepaint()


def atlas_layout(project, reach, desa, map_layers):
    """A4 portrait, one page per kecamatan of `reach`."""
    layout = page(project, "kecamatan", False)
    atlas = layout.atlas()
    atlas.setCoverageLayer(reach)
    atlas.setEnabled(True)
    atlas.setHideCoverage(False)
    atlas.setPageNameExpression('"kecamatan"')
    atlas.setSortFeatures(True)
    atlas.setSortExpression("\"kabupaten\" || ' ' || \"kecamatan\"")
    atlas.setFilenameExpression("'kecamatan_' || \"kec_kemendagri\"")
    label(layout, 'Kecamatan [% title("kecamatan") %], Kabupaten [% "kabupaten" %]', 10, 8, 190, 10, 16, True)
    label(layout, "Page [% @atlas_featurenumber %] of [% @atlas_totalfeatures %]", 160, 286, 40, 5, 7)
    m = QgsLayoutItemMap(layout)
    m.setLayers(map_layers)
    m.setKeepLayerSet(True)
    layout.addLayoutItem(m)
    place(m, 10, 20, 190, 125)
    m.setCrs(reach.crs())
    m.zoomToExtent(reach.extent())     # a map item with no extent yet takes the shape of the first page's extent
    m.setAtlasDriven(True)
    m.setAtlasScalingMode(QgsLayoutItemMap.AtlasScalingMode.Auto)
    m.setAtlasMargin(0.15)
    m.setFrameEnabled(True)
    place(m, 10, 20, 190, 125)
    sb = QgsLayoutItemScaleBar(layout)
    sb.setStyle("Single Box")
    sb.setLinkedMap(m)
    sb.setUnits(Qgis.DistanceUnit.Kilometers)
    sb.setUnitLabel("km")
    # each page has its own scale: let the segments fit a width instead of a fixed number of km
    sb.setSegmentSizeMode(Qgis.ScaleBarSegmentSizeMode.FitWidth)
    sb.setMinimumBarWidth(15)
    sb.setMaximumBarWidth(30)
    sb.setNumberOfSegments(2)
    sb.setNumberOfSegmentsLeft(0)
    small(sb)
    layout.addLayoutItem(sb)
    sb.attemptMove(QgsLayoutPoint(13, 136, QgsUnitTypes.LayoutUnit.LayoutMillimeters))
    label(layout, "Red: cells beyond the puskesmas limit in the rainy season. Black dots: puskesmas; crosses: "
                  "hospitals.", 10, 146, 190, 5, 7)
    label(layout, NUMBERS, 10, 153, 190, 28, 9)
    label(layout, "Share of the people of each desa beyond the limit in the rainy season, %", 10, 183, 190, 6, 9, True)
    chart = QgsLayoutItemChart(layout)
    plot = QgsBarChartPlot()
    plot.setFlipAxes(True)
    plot.xAxis().setType(Qgis.PlotAxisType.Categorical)
    plot.setYMinimum(0)
    plot.setYMaximum(100)
    plot.yAxis().setGridIntervalMajor(20)
    plot.yAxis().setGridIntervalMinor(5)
    plot.yAxis().setLabelInterval(20)
    plot.setFillSymbolAt(0, QgsFillSymbol.createSimple({"color": COLOURS["3-1"], "outline_style": "no"}))
    plot.setFillSymbolAt(1, QgsFillSymbol.createSimple({"color": COLOURS["1-3"], "outline_style": "no"}))
    chart.setPlot(plot)
    chart.setSourceLayer(desa)
    chart.setFilterToAtlasFeature(True)
    series = []
    for name, y in (("puskesmas", '"desa_share_pk"'), ("hospital", '"desa_share_rs"')):
        s = QgsLayoutItemChart.SeriesDetails(name)
        s.setXExpression('"desa"')
        s.setYExpression(y)
        series.append(s)
    chart.setSeriesList(series)
    chart.setSortFeatures(True)
    chart.setSortExpression('"desa"')
    chart.setSortAscending(False)
    layout.addLayoutItem(chart)
    place(chart, 10, 190, 190, 90)
    label(layout, "Teal: puskesmas (60 or 120 minutes). Magenta: hospital (2 hours).", 10, 280, 140, 5, 7)
    label(layout, NOBODY, 10, 176, 190, 6, 9)
    label(layout, SOURCES, 10, 286, 145, 8, 6)
    return layout

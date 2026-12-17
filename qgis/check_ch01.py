"""Measure what Chapter 1 says: the UTM zones of Sumba, its area in each, the thresholds per puskesmas.

  python-qgis.bat qgis/check_ch01.py

Loads the sample data the way the chapter does, and evaluates the chapter's expressions with QGIS itself, so the
numbers are those a reader sees in the preview. The numbers are in the ledger.
"""
from pathlib import Path

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsDistanceArea,
                       QgsExpression, QgsExpressionContext, QgsExpressionContextScope, QgsExpressionContextUtils,
                       QgsFeatureRequest, QgsProject, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "sample-data"
app = QgsApplication([], False)
app.initQgis()


def crs_line(code):
    c = QgsCoordinateReferenceSystem(code)
    b = c.bounds()
    return f"{code}: {c.description()}, units {c.mapUnits().name}, area of use {b.xMinimum():.2f} to {b.xMaximum():.2f} E, {b.yMinimum():.2f} to {b.yMaximum():.2f}"


def evaluate(layer, text, feature=None, variables=None):
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    if variables:
        scope = QgsExpressionContextScope()            # a new scope every time: the context takes ownership
        for k, v in variables.items():
            scope.setVariable(k, v)
        context.appendScope(scope)
    if feature is not None:
        context.setFeature(feature)
    e = QgsExpression(text)
    da = QgsDistanceArea(); da.setSourceCrs(layer.crs(), QgsProject.instance().transformContext()); da.setEllipsoid("EPSG:7030")
    e.setGeomCalculator(da); e.setDistanceUnits(QgsProject.instance().distanceUnits()); e.setAreaUnits(QgsProject.instance().areaUnits())
    value = e.evaluate(context)
    assert not e.hasEvalError(), (text, e.evalErrorString())
    return value


def main():
    for code in ("EPSG:4326", "EPSG:9490", "EPSG:9491", "EPSG:32750", "EPSG:32751"):
        print(crs_line(code))
    found = [c for c in ("EPSG:%d" % n for n in range(9476, 9500)) if "SRGI2013 / UTM zone 5" in QgsCoordinateReferenceSystem(c).description()]
    print("SRGI2013 UTM 5x codes:", {c: QgsCoordinateReferenceSystem(c).description() for c in found})

    gpkg = DATA / "sumba_boundaries.gpkg"
    kab = QgsVectorLayer(f"{gpkg}|layername=kabupaten", "kabupaten", "ogr")
    print(f"kabupaten: {kab.featureCount()} features, CRS {kab.crs().authid()}, extent {kab.extent().toString(4)}")
    print("  island: x_min", round(evaluate(kab, "aggregate(@layer, 'min', x_min($geometry))"), 4),
          "x_max", round(evaluate(kab, "aggregate(@layer, 'max', x_max($geometry))"), 4))
    zone = "floor((%s + 180) / 6) + 1"
    total = {k: 0.0 for k in ("ell", "50", "51")}
    bps = {"5301": 755.84, "5302": 6975.20, "5316": 1786.44, "5317": 1381.94}   # bps_sumba.csv, Luas Wilayah 2025
    for f in kab.getFeatures():
        west, east = evaluate(kab, zone % "x_min($geometry)", f), evaluate(kab, zone % "x_max($geometry)", f)
        ell = evaluate(kab, "$area / 1000000", f)
        z50 = evaluate(kab, "area(transform($geometry, 'EPSG:4326', 'EPSG:9490')) / 1000000", f)
        z51 = evaluate(kab, "area(transform($geometry, 'EPSG:4326', 'EPSG:9491')) / 1000000", f)
        east_share = evaluate(kab, "area(intersection($geometry, geom_from_wkt('POLYGON((120 -11, 121 -11, 121 -9, 120 -9, 120 -11))'))) / area($geometry) * 100", f)
        total["ell"] += ell; total["50"] += z50; total["51"] += z51
        print(f"  {f['kabupaten']:17s} x {evaluate(kab, 'x_min($geometry)', f):.4f} to {evaluate(kab, 'x_max($geometry)', f):.4f}, "
              f"zones {west} to {east}, east of 120 E {east_share:5.1f}% (planar degrees); $area {ell:9.2f}; UTM 50S {z50:9.2f} "
              f"({100 * (z50 / ell - 1):+.3f}%); UTM 51S {z51:9.2f} ({100 * (z51 / ell - 1):+.3f}%); BPS {bps[f['kab_bps']]:9.2f}")
    z48 = sum(evaluate(kab, "area(transform($geometry, 'EPSG:4326', 'EPSG:9488')) / 1000000", f) for f in kab.getFeatures())
    deg = sum(evaluate(kab, "area($geometry)", f) for f in kab.getFeatures())
    gap = max(abs(evaluate(kab, "$area / 1000000", f) - bps[f["kab_bps"]]) for f in kab.getFeatures())
    print(f"  Sumba in zone 48S (EPSG:9488, the wrong zone): {z48:.2f} km2; in square degrees: {deg:.4f}; "
          f"largest gap $area to BPS in one kabupaten {gap:.2f} km2")
    # the size of one cell of the population grid (0.000833 deg) in the middle of Sumba, on the ellipsoid
    da = QgsDistanceArea(); da.setSourceCrs(kab.crs(), QgsProject.instance().transformContext()); da.setEllipsoid("EPSG:7030")
    from qgis.core import QgsPointXY
    c = QgsPointXY(119.9, -9.7); d = 3 / 3600
    print(f"  one cell of {d:.6f} deg at 119.9 E, 9.7 S: {da.measureLine(c, QgsPointXY(c.x(), c.y() + d)):.1f} m north-south, "
          f"{da.measureLine(c, QgsPointXY(c.x() + d, c.y())):.1f} m west-east")
    b = sum(bps.values())
    print(f"  Sumba: $area {total['ell']:.2f}; UTM 50S {total['50']:.2f} ({100 * (total['50'] / total['ell'] - 1):+.3f}%); "
          f"UTM 51S {total['51']:.2f} ({100 * (total['51'] / total['ell'] - 1):+.3f}%); BPS {b:.2f}; "
          f"UTM 50S / BPS {total['50'] / b:.4f}; $area / BPS {total['ell'] / b:.4f}")

    # a distance: the main towns, from the places layer of OpenStreetMap
    places = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=places", "places", "ogr")
    towns = {f["name"]: f for f in places.getFeatures(QgsFeatureRequest(QgsExpression("\"place\" IN ('town', 'city')")))}
    print("towns and cities:", {n: (round(f.geometry().asPoint().x(), 4), round(f.geometry().asPoint().y(), 4), f["place"]) for n, f in towns.items()})
    if "Waikabubak" in towns and "Waingapu" in towns:
        a, w = towns["Waikabubak"].geometry().asPoint(), towns["Waingapu"].geometry().asPoint()
        line = f"make_line(make_point({a.x()}, {a.y()}), make_point({w.x()}, {w.y()}))"
        da = QgsDistanceArea(); da.setSourceCrs(places.crs(), QgsProject.instance().transformContext()); da.setEllipsoid("EPSG:7030")
        ell = da.measureLine(a, w)
        z50 = evaluate(places, f"length(transform({line}, 'EPSG:4326', 'EPSG:9490'))")
        z51 = evaluate(places, f"length(transform({line}, 'EPSG:4326', 'EPSG:9491'))")
        print(f"Waikabubak to Waingapu, straight line: ellipsoid {ell / 1000:.3f} km; UTM 50S {z50 / 1000:.3f} km "
              f"({100 * (z50 / ell - 1):+.3f}%); UTM 51S {z51 / 1000:.3f} km ({100 * (z51 / ell - 1):+.3f}%)")

    # the puskesmas list: a table without geometry, and the threshold of each puskesmas from project variables
    uri = (DATA / "puskesmas_kmk_2024.csv").as_uri() + "?type=csv&detectTypes=yes&geomType=none"
    pk = QgsVectorLayer(uri, "puskesmas_kmk_2024", "delimitedtext")
    print(f"puskesmas: {pk.featureCount()} rows; fields " + " | ".join(f"{f.name()} {f.typeName()}" for f in pk.fields()))
    variables = {"max_puskesmas_min": 60, "max_puskesmas_remote_min": 120, "max_hospital_min": 120}
    expr = "if(\"karakteristik_wilayah\" IN ('Terpencil', 'Sangat Terpencil'), @max_puskesmas_remote_min, @max_puskesmas_min)"
    counts = {}
    for f in pk.getFeatures():
        t = evaluate(pk, expr, f, variables)
        counts[t] = counts.get(t, 0) + 1
    print("threshold per puskesmas:", counts)
    for text in ("\"karakteristik_wilayah\" IN ('Terpencil', 'Sangat Terpencil')", "\"karakteristik_wilayah\" = 'Terpencil'",
                 "\"karakteristik_wilayah\" = 'terpencil'", "\"kemampuan_pelayanan\" = 'Rawat Inap'"):
        print(f"filter {text:60s} keeps {sum(1 for _ in pk.getFeatures(QgsFeatureRequest(QgsExpression(text))))}")
    print("people per puskesmas, BPS 2025 / 60:", round(850300 / 60))

    uri = (DATA / "hospitals_sirs.csv").as_uri() + "?type=csv&detectTypes=yes&xField=lon&yField=lat&crs=EPSG:4326&geomType=point"
    rs = QgsVectorLayer(uri, "hospitals_sirs", "delimitedtext")
    kinds = {}
    for f in rs.getFeatures():
        kinds[(f["jenis"], f["kelas"])] = kinds.get((f["jenis"], f["kelas"]), 0) + 1
    print(f"hospitals: {rs.featureCount()} rows; fields {[f.name() for f in rs.fields()]}; type and class {kinds}")


main()
app.exitQgis()

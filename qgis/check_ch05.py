"""Measure what Chapter 5 says: run its steps with the same Processing tools, and count.

  python-qgis.bat qgis/check_ch05.py

Starts where Chapter 4 ends (qgis/check_ch04.py, which runs the chapters before it, in the same temporary GeoPackage),
then: one point per desa; the straight line from each to its nearest puskesmas and hospital; the people beyond 5 and
10 km counted three ways (desa points, hexagons, the WorldPop cells inside buffers); Voronoi catchments, with and
without a buffer region; what the straight lines cross (sea, rivers, kecamatan); and the check: the nearest puskesmas
by Distance to nearest hub and by Voronoi polygons is the same for every desa.
"""
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch04 as c4  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
c2, c3 = c4.c2, c4.c3
from qgis.core import (QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest,  # noqa: E402
                       QgsGeometry, QgsRasterLayer, QgsSpatialIndex, QgsVectorLayer)

DATA, P = c2.DATA, c2.P
KM = 3                                   # Measurement unit: Kilometers
HEX = 2000                               # hexagon width, m


def evaluate(layer, expression):
    """An expression as the Field Calculator preview shows it on the first feature of the layer."""
    e = QgsExpression(expression)
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    ctx.setFeature(next(layer.getFeatures()))
    v = e.evaluate(ctx)
    assert not e.hasEvalError(), e.evalErrorString()
    return v


def extent(layer):
    e = layer.extent()
    return f"{e.xMinimum()},{e.xMaximum()},{e.yMinimum()},{e.yMaximum()} [EPSG:9490]"


def far_people(layer, km, field="HubDist"):
    return evaluate(layer, f'sum("wp_sum", filter:="{field}" > {km})')


def main():
    c4.main()
    print("\n===== Chapter 5 =====")
    desa, kab, kec = c2.load("desa_population"), c2.load("kabupaten"), c2.load("kecamatan")
    pk, rs = c2.load("puskesmas"), c2.load("hospitals")
    wp = QgsRasterLayer(str(DATA / "sumba_population_2025.tif"), "sumba_population_2025")
    total = evaluate(desa, 'sum("wp_sum")')
    print(f"desa_population: {desa.featureCount()} desa, {total:,.1f} people")

    # 1. one point per desa
    geo = {f["desa_kemendagri"]: f.geometry() for f in desa.getFeatures()}
    cen = c2.run("native:centroids", INPUT=desa)
    out = [f["desa"] for f in cen.getFeatures() if not geo[f["desa_kemendagri"]].contains(f.geometry())]
    print(f"Centroids: {cen.featureCount()} points, {len(out)} outside their own desa: {out}")
    pos = c2.save(c2.run("native:pointonsurface", INPUT=desa), "desa_points")
    print(f"Point on surface, saved as desa_points: {pos.featureCount()} points, outside their desa "
          f"{sum(1 for f in pos.getFeatures() if not geo[f['desa_kemendagri']].contains(f.geometry()))}; fields {pos.fields().names()}")
    parts = sum(1 for g in geo.values() if g.isMultipart() and len(g.asMultiPolygon()) > 1)
    print(f"  desa in more than one part: {parts}")

    # 2. straight lines to the nearest puskesmas and hospital
    names = Counter(f["nama"] for f in pk.getFeatures())
    print(f"puskesmas: nama more than once {dict((k, v) for k, v in names.items() if v > 1)}; kode distinct "
          f"{len({f['kode'] for f in pk.getFeatures()})} of {pk.featureCount()}; kode type {pk.fields().field('kode').typeName()}")
    lines = {}
    for name, hubs, field in (("puskesmas", pk, "kode"), ("hospitals", rs, "kode")):
        h = c2.run("qgis:distancetonearesthublinetohub", INPUT=pos, HUBS=hubs, FIELD=field, UNIT=KM)
        lines[name] = h
        d = sorted(f["HubDist"] for f in h.getFeatures())
        far = max(h.getFeatures(), key=lambda f: f["HubDist"])
        hub = {str(f["kode"]): f for f in hubs.getFeatures()}
        print(f"Distance to nearest hub (line to hub), {name}: {h.featureCount()} lines, fields {h.fields().names()[-2:]}, "
              f"HubName type {h.fields().field('HubName').typeName()}, HubDist type {h.fields().field('HubDist').typeName()}")
        print(f"  km: median {statistics.median(d):.2f}, mean {statistics.mean(d):.2f}, max {d[-1]:.2f} "
              f"({far['desa']}, Kecamatan {far['kecamatan']}, to {hub[str(far['HubName'])]['nama']}); "
              f"largest |length - HubDist| {max(abs(f.geometry().length() / 1000 - f['HubDist']) for f in h.getFeatures()):.6f} km")
        print(f"  project ellipsoid {P.ellipsoid()!r}; maximum(abs($length / 1000 - HubDist)) "
              f"{evaluate(h, 'maximum(abs($length / 1000 - \"HubDist\"))'):.6f} km; against the planar length "
              f"maximum {evaluate(h, 'maximum(abs(length($geometry) / 1000 - \"HubDist\"))'):.6f} km, "
              f"sum of HubDist {evaluate(h, 'sum(\"HubDist\")'):.3f}, of planar lengths {evaluate(h, 'sum(length($geometry))') / 1000:.3f}")
        for km in (2, 5, 10, 15, 20, 30):
            n = c2.count(h, f'"HubDist" > {km}')
            p = far_people(h, km)
            print(f"  over {km} km: {n} desa, {p:,.0f} people ({100 * p / total:.1f}%)")
        counts = Counter(str(f["HubName"]) for f in h.getFeatures())
        print(f"  {name} that are the nearest of at least one desa: {len(counts)} of {hubs.featureCount()}; most desa "
              f"{[(hub[k]['nama'], v) for k, v in counts.most_common(3)]}")

    # 3. people beyond 5 and 10 km, three ways
    h = lines["puskesmas"]
    hexes = c2.run("native:creategrid", TYPE=4, EXTENT=extent(kab), HSPACING=HEX, VSPACING=HEX, CRS="EPSG:9490")
    on = c2.run("native:extractbylocation", INPUT=hexes, PREDICATE=[0], INTERSECT=kab)
    zh = c2.run("native:zonalstatisticsfb", INPUT=on, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
    hc = c2.run("native:centroids", INPUT=zh)
    hh = c2.run("qgis:distancetonearesthubpoints", INPUT=hc, HUBS=pk, FIELD="kode", UNIT=KM)
    a = next(zh.getFeatures()).geometry().area() / 1e6
    hsum = evaluate(hh, 'sum("wp_sum")')
    print(f"Create grid, hexagon {HEX} m: {hexes.featureCount()} hexagons in the extent of kabupaten, {on.featureCount()} "
          f"touching it, {a:.3f} km2 each; with people {c2.count(zh, '\"wp_sum\" > 0')}; people {hsum:,.1f}; NULL wp_sum "
          f"{c2.count(zh, '\"wp_sum\" IS NULL')}")
    rows = []
    for km in (5, 10):
        b = c2.run("native:buffer", INPUT=pk, DISTANCE=km * 1000, SEGMENTS=5, DISSOLVE=True)
        zb = c2.run("native:zonalstatisticsfb", INPUT=b, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
        inside = evaluate(zb, 'sum("wp_sum")')
        b16 = c2.run("native:buffer", INPUT=pk, DISTANCE=km * 1000, SEGMENTS=16, DISSOLVE=True)
        z16 = c2.run("native:zonalstatisticsfb", INPUT=b16, INPUT_RASTER=wp, RASTER_BAND=1, COLUMN_PREFIX="wp_", STATISTICS=[1])
        in16 = evaluate(z16, 'sum("wp_sum")')
        rows.append((km, far_people(h, km), far_people(hh, km), total - inside))
        print(f"  over {km} km: desa points {far_people(h, km):,.0f} ({100 * far_people(h, km) / total:.1f}%); hexagons "
              f"{far_people(hh, km):,.0f} ({100 * far_people(hh, km) / hsum:.1f}% of the hexagons' people); cells outside "
              f"the dissolved buffer {total - inside:,.0f} ({100 * (total - inside) / total:.1f}%); with 16 segments "
              f"{total - in16:,.0f}; buffer features {zb.featureCount()}")

    # 4. Voronoi catchments
    island = c2.run("native:dissolve", INPUT=kab)
    land = next(island.getFeatures()).geometry()
    for buf in (0, 10, 20):
        v = c2.run("native:voronoipolygons", INPUT=pk, BUFFER=buf, TOLERANCE=0, COPY_ATTRIBUTES=True)
        vc = c2.run("native:clip", INPUT=v, OVERLAY=kab)
        cover = sum(f.geometry().area() for f in vc.getFeatures()) / 1e6
        j = c2.run("native:joinattributesbylocation", INPUT=pos, JOIN=vc, PREDICATE=[5], JOIN_FIELDS=["kode"], METHOD=1,
                   DISCARD_NONMATCHING=False, PREFIX="voronoi_")
        print(f"Voronoi polygons, buffer {buf}%: {v.featureCount()} cells, clipped to kabupaten {cover:,.1f} km2 of "
              f"{land.area() / 1e6:,.1f}; desa points in no cell {c2.count(j, '\"voronoi_kode\" IS NULL')}")
    vor = c2.save(vc, "voronoi_puskesmas")
    print(f"  saved voronoi_puskesmas: {vor.featureCount()} cells, fields {vor.fields().names()[:5]}...")
    many = 0
    for f in vor.getFeatures():
        req = QgsFeatureRequest().setFilterRect(f.geometry().boundingBox())
        k = {x["kecamatan"] for x in kec.getFeatures(req) if x.geometry().intersection(f.geometry()).area() > 1e4}
        many += len(k) > 1
    print(f"  cells with more than 1 ha in two or more kecamatan: {many} of {vor.featureCount()}")
    areas = sorted(f.geometry().area() / 1e6 for f in vor.getFeatures())
    print(f"  cell area km2: smallest {areas[0]:.1f}, median {statistics.median(areas):.1f}, largest {areas[-1]:.1f}")

    # 5. what the straight lines cross
    hub = {str(f["kode"]): f for f in pk.getFeatures()}
    other_kec = [f for f in h.getFeatures() if hub[str(f["HubName"])]["in_kecamatan"] != f["kecamatan"]]
    other_kab = [f for f in h.getFeatures() if hub[str(f["HubName"])]["in_kabupaten"] != f["kabupaten"]]
    print(f"nearest puskesmas in another kecamatan: {len(other_kec)} desa, {sum(f['wp_sum'] for f in other_kec):,.0f} people; "
          f"in another kabupaten: {len(other_kab)} desa, {sum(f['wp_sum'] for f in other_kab):,.0f} people")
    no_pk = sorted({f["kecamatan"] for f in kec.getFeatures()} - {f["in_kecamatan"] for f in pk.getFeatures()})
    print(f"  kecamatan with no puskesmas point inside: {no_pk}")
    parts = c2.run("native:dissolve", INPUT=kab, SEPARATE_DISJOINT=True)
    big = sorted(parts.getFeatures(), key=lambda f: -f.geometry().area())
    print(f"island in parts: {parts.featureCount()}; largest km2 {[round(f.geometry().area() / 1e6, 2) for f in big[:3]]}")
    main_land = big[0].geometry()
    print("  desa points off the largest part:", [(f["desa"], f["kecamatan"], round(f["wp_sum"])) for f in pos.getFeatures()
                                                  if not main_land.contains(f.geometry())])
    for name in ("puskesmas", "hospitals"):
        hubs = pk if name == "puskesmas" else rs
        hn = {str(f["kode"]): f["nama"] for f in hubs.getFeatures()}
        sea = sorted(((f["desa"], hn[str(f["HubName"])], (f.geometry().length() - f.geometry().intersection(land).length()) / 1000)
                      for f in lines[name].getFeatures()), key=lambda x: -x[2])
        sea = [s for s in sea if s[2] > 0.05]
        print(f"  {name}: lines with more than 50 m over the sea: {len(sea)}: {[(a, b, round(c, 2)) for a, b, c in sea]}")
    ww = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=waterways", "osm_waterways", "ogr")
    rivers = c2.run("native:reprojectlayer", INPUT=c2.run("native:extractbyexpression", INPUT=ww, EXPRESSION=c4.RIVER),
                    TARGET_CRS="EPSG:9490")
    idx = QgsSpatialIndex(rivers.getFeatures())
    rg = {f.id(): f.geometry() for f in rivers.getFeatures()}
    cross = [f for f in h.getFeatures() if any(rg[i].intersects(f.geometry()) for i in idx.intersects(f.geometry().boundingBox()))]
    print(f"  puskesmas lines that cross a river: {len(cross)} of {h.featureCount()}")
    short = [(f["desa"], hub[str(f["HubName"])]["nama"], round(f["HubDist"] * 1000, 1), f.geometry().isGeosValid())
             for f in h.getFeatures() if f["HubDist"] < 0.2]
    print(f"  lines shorter than 200 m (desa, puskesmas, m, valid): {short}")

    # 6. the check: the same nearest puskesmas by both tools
    print(f"  lines with HubDist 0: {c2.count(h, '\"HubDist\" = 0')}; puskesmas by source "
          f"{dict(Counter(f['source'] for f in pk.getFeatures()))}; HubDist 0 by source of the puskesmas "
          f"{dict(Counter(hub[str(f['HubName'])]['source'] for f in h.getFeatures() if f['HubDist'] == 0))}")
    hp = c2.run("qgis:distancetonearesthubpoints", INPUT=pos, HUBS=pk, FIELD="kode", UNIT=KM)
    jj = c2.run("native:joinattributesbylocation", INPUT=hp, JOIN=vor, PREDICATE=[5], JOIN_FIELDS=["kode", "nama"],
                METHOD=1, DISCARD_NONMATCHING=False, PREFIX="voronoi_")
    same = c2.count(jj, '"HubName" = "voronoi_kode"')
    print(f"CHECK nearest puskesmas, Distance to nearest hub (points) against Voronoi (join by location, are within): "
          f"{jj.featureCount()} desa, fields {jj.fields().names()[-4:]}; \"HubName\" = \"voronoi_kode\" in {same}; "
          f"\"HubName\" <> \"voronoi_kode\" in {c2.count(jj, '\"HubName\" <> \"voronoi_kode\"')}; voronoi_kode NULL "
          f"{c2.count(jj, '\"voronoi_kode\" IS NULL')}; the points and the lines give the same HubName: "
          f"{sorted((f['desa_kemendagri'], f['HubName']) for f in hp.getFeatures()) == sorted((f['desa_kemendagri'], f['HubName']) for f in h.getFeatures())}")
    print("work folder:", c2.WORK)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

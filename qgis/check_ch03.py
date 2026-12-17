"""Measure what Chapter 3 says: run its steps with the same Processing tools (native and GRASS), and count.

  python-qgis.bat qgis/check_ch03.py

Starts where Chapter 2 ends (qgis/check_ch02.py is run first, in the same temporary GeoPackage), then: the road
classes and their length; the classes kept for vehicles; GRASS v.net.components on the ways as OpenStreetMap has
them; v.clean break alone; native Split with lines then v.clean break; the components again; the gaps that Validate network finds; the facilities and the network;
and the check, a native Service area over the whole island against the largest GRASS component.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch02 as c2  # noqa: E402  (sets GISBASE, starts QGIS and Processing)
from qgis.core import (QgsDistanceArea, QgsExpression, QgsExpressionContext, QgsExpressionContextUtils,  # noqa: E402
                       QgsFeatureRequest, QgsGeometry, QgsProcessingFeedback, QgsSpatialIndex, QgsVectorLayer)
import processing  # noqa: E402

DATA, GPKG, P, CRS = c2.DATA, c2.GPKG, c2.P, c2.CRS
VEHICLE = ("\"highway\" IN ('trunk', 'trunk_link', 'primary', 'primary_link', 'secondary', 'secondary_link',\n"
           "  'tertiary', 'tertiary_link', 'unclassified', 'residential', 'living_street', 'service', 'track')")


class Log(QgsProcessingFeedback):
    """GRASS writes its errors to the log; print them, as the Log tab of the dialog shows them. The dialog always passes
    `threshold` (default 50); the wrapper drops it when no points are given, and fails if a script leaves it out."""
    def reportError(self, text, fatal=False):
        print("   GRASS:", text.strip()[:200])

    def pushCommandInfo(self, text):
        if text.startswith(("v.clean", "v.net")):
            print("   command:", text.strip()[:300])


def grass(alg, **params):
    return processing.run(alg, params, feedback=Log())


def km(layer, expression="$length"):
    """Sum of $length (ellipsoid, as the field calculator gives it) in km."""
    e = QgsExpression(f"sum({expression}) / 1000")
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    ctx.setFeature(next(layer.getFeatures()))
    return e.evaluate(ctx)


def touching(layer, main_comp):
    """How many of the other components share at least one point with the largest one."""
    big = QgsGeometry.unaryUnion([f.geometry() for f in layer.getFeatures(QgsFeatureRequest(QgsExpression(f'"comp" = {main_comp}')))])
    eng = QgsGeometry.createGeometryEngine(big.constGet()); eng.prepareGeometry()
    parts = defaultdict(list)
    for f in layer.getFeatures(QgsFeatureRequest(QgsExpression(f'"comp" <> {main_comp}'))):
        parts[f["comp"]].append(f.geometry())
    return sum(any(eng.intersects(g.constGet()) for g in gs) for gs in parts.values())


def by_component(layer):
    total = defaultdict(float)
    d = QgsDistanceArea(); d.setSourceCrs(layer.crs(), P.transformContext()); d.setEllipsoid("EPSG:7030")
    for f in layer.getFeatures():
        total[f["comp"]] += d.measureLength(f.geometry())
    return sorted(total.items(), key=lambda kv: -kv[1])


def main():
    c2.main()
    P.setEllipsoid("EPSG:7030")
    print("\n===== Chapter 3 =====")
    osm_roads = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=roads", "osm_roads", "ogr")
    P.addMapLayer(osm_roads)
    print(f"osm_roads: {osm_roads.featureCount()} ways, fields {osm_roads.fields().names()}, {km(osm_roads):.1f} km on the ellipsoid")
    per = defaultdict(lambda: [0, 0.0])
    d = QgsDistanceArea(); d.setSourceCrs(osm_roads.crs(), P.transformContext()); d.setEllipsoid("EPSG:7030")
    for f in osm_roads.getFeatures():
        per[f["highway"]][0] += 1
        per[f["highway"]][1] += d.measureLength(f.geometry()) / 1000
    for k, (n, l) in sorted(per.items(), key=lambda kv: -kv[1][1]):
        print(f"  {k:24s} {n:6d} {l:8.1f} km")

    # the classes for vehicles, saved into sumba.gpkg in EPSG:9490
    veh = c2.run("native:extractbyexpression", INPUT=osm_roads, EXPRESSION=VEHICLE)
    roads_osm = c2.save(veh, "roads_osm")
    left = c2.run("native:extractbyexpression", INPUT=osm_roads, EXPRESSION=f"NOT ({VEHICLE})")
    print(f"roads_osm (vehicle classes): {roads_osm.featureCount()} ways, {km(roads_osm):.1f} km; left out "
          f"{left.featureCount()} ways, {km(left):.1f} km: {dict(Counter(f['highway'] for f in left.getFeatures()))}")
    print(f"  oneway = 'yes' in roads_osm: {c2.count(roads_osm, '\"oneway\" = ' + chr(39) + 'yes' + chr(39))} ways, "
          f"{km(roads_osm, 'if(\"oneway\" = ' + chr(39) + 'yes' + chr(39) + ', $length, 0)'):.1f} km; "
          f"bridge = 'yes': {c2.count(roads_osm, '\"bridge\" = ' + chr(39) + 'yes' + chr(39))}; "
          f"tunnel not NULL: {c2.count(roads_osm, '\"tunnel\" IS NOT NULL')}")

    # 1. components of the ways as they are
    work = c2.WORK
    raw = grass("grass:v.net.components", input=roads_osm, method=0, threshold=50, **{"-a": False},
                output=str(work / "components_raw.gpkg"), output_point=str(work / "components_raw_points.gpkg"))
    raw = QgsVectorLayer(raw["output"], "raw", "ogr")
    comps = by_component(raw)
    total = sum(v for _, v in comps)
    print(f"components of roads_osm: {len(comps)}; largest {comps[0][1] / 1000:.1f} km = {comps[0][1] / total:.4f}; fields {raw.fields().names()}")

    # 2. v.clean break alone, as the GRASS manual suggests: it misses junctions (kept here to show what the check finds)
    cl = grass("grass:v.clean", input=roads_osm, type=[1], tool=[0], threshold="0",
               output=str(work / "break_only.gpkg"), error=str(work / "break_only_errors.gpkg"))
    bo = grass("grass:v.net.components", input=cl["output"], method=0, threshold=50, **{"-a": False},
               output=str(work / "components_break_only.gpkg"), output_point=str(work / "components_break_only_points.gpkg"))
    bo = QgsVectorLayer(bo["output"], "bo", "ogr")
    bc = by_component(bo)
    print(f"break only: {bo.featureCount()} lines, {len(bc)} components, largest {bc[0][1] / 1000:.1f} km; "
          f"small pieces touching the largest: {touching(bo, bc[0][0])}")

    # 3. native Split with lines, the layer against itself, then v.clean break,rmdupl
    tmp = c2.run("native:splitwithlines", INPUT=roads_osm, LINES=roads_osm)
    fids = Counter(f["fid"] for f in tmp.getFeatures())
    print(f"Split with lines (temporary layer): {tmp.featureCount()} lines, fid distinct {len(fids)}, fid field type "
          f"{tmp.fields().field('fid').typeName()}")
    try:
        t = grass("grass:v.clean", input=tmp, type=[1], tool=[0, 6], threshold="0,0",
                  output=str(work / "from_temporary.gpkg"), error=str(work / "from_temporary_errors.gpkg"))
        print(f"  v.clean on the temporary layer: output valid {QgsVectorLayer(t['output'], 'x', 'ogr').isValid()}")
    except Exception as e:  # noqa: BLE001
        print("  v.clean on the temporary layer failed:", str(e)[:200])
    processing.run("native:splitwithlines", {"INPUT": roads_osm, "LINES": roads_osm,
                                             "OUTPUT": f"ogr:dbname='{GPKG}' table=\"roads_split\" (geom)"})
    sp = c2.load("roads_split")
    print(f"Split with lines, saved as roads_split: {sp.featureCount()} lines (from {roads_osm.featureCount()}), {km(sp):.1f} km, "
          f"fid distinct {len({f.id() for f in sp.getFeatures()})}")
    spc = grass("grass:v.net.components", input=sp, method=0, threshold=50, **{"-a": False},
                output=str(work / "components_split_only.gpkg"), output_point=str(work / "components_split_only_points.gpkg"))
    spc = QgsVectorLayer(spc["output"], "spc", "ogr")
    sc = by_component(spc)
    print(f"  split only: {len(sc)} components, largest {sc[0][1] / 1000:.1f} km; small pieces touching the largest: "
          f"{touching(spc, sc[0][0])}")
    for tools, label in (([0], "break"), ([0, 6], "break,rmdupl")):
        cl = grass("grass:v.clean", input=sp, type=[1], tool=tools, threshold=",".join("0" for _ in tools),
                   output=str(work / f"roads_clean_{len(tools)}.gpkg"), error=str(work / f"roads_clean_errors_{len(tools)}.gpkg"))
        clean = QgsVectorLayer(cl["output"], "Cleaned", "ogr")
        print(f"v.clean {label} after the split: {clean.featureCount()} lines, {km(clean):.1f} km, CRS {clean.crs().authid()}, "
              f"fields {clean.fields().names()}; error layer valid {QgsVectorLayer(cl['error'], 'e', 'ogr').isValid()}")
    cats = Counter(f["cat"] for f in clean.getFeatures())
    print(f"  distinct cat {len(cats)}; most pieces of one cat {cats.most_common(1)}")
    comp = grass("grass:v.net.components", input=clean, method=0, threshold=50, **{"-a": False},
                 output=str(work / "components.gpkg"), output_point=str(work / "components_points.gpkg"))
    comp = QgsVectorLayer(comp["output"], "Network_Components_Line", "ogr")
    comps = by_component(comp)
    total = sum(v for _, v in comps)
    print(f"components after split and break: {len(comps)}; largest comp {comps[0][0]} {comps[0][1] / 1000:.1f} km = "
          f"{comps[0][1] / total:.4f} of {total / 1000:.1f} km; next {[round(v / 1000, 1) for _, v in comps[1:6]]}; "
          f"the others together {sum(v for _, v in comps[1:]) / 1000:.1f} km; touching the largest {touching(comp, comps[0][0])}")
    print(f"  cat in the components output: {len({f['cat'] for f in comp.getFeatures()})} distinct for {comp.featureCount()} lines "
          f"(in Cleaned: {len(cats)}): numbered again, so a join by cat would be wrong")
    sizes = Counter(f["comp"] for f in comp.getFeatures())
    print(f"  lines per component: {sorted(sizes.values(), reverse=True)}")
    joined = c2.run("native:joinattributesbylocation", INPUT=clean, JOIN=comp, PREDICATE=[2], JOIN_FIELDS=["comp"],
                    METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    roads = c2.save(joined, "roads")
    print(f"roads: {roads.featureCount()} lines, fields {roads.fields().names()}, comp NULL {c2.count(roads, '\"comp\" IS NULL')}")
    main_comp = comps[0][0]
    small = c2.run("native:extractbyexpression", INPUT=roads, EXPRESSION=f"\"comp\" <> {main_comp}")
    print(f"  main network: {km(c2.run('native:extractbyexpression', INPUT=roads, EXPRESSION=f'\"comp\" = {main_comp}')):.1f} km")
    print(f"  small pieces: {small.featureCount()} lines, {km(small):.1f} km; by class "
          f"{dict(Counter(f['highway'] for f in small.getFeatures()).most_common(6))}")
    big = QgsGeometry.unaryUnion([f.geometry() for f in roads.getFeatures(QgsFeatureRequest(QgsExpression(f'"comp" = {main_comp}')))])
    parts = defaultdict(list)
    for f in small.getFeatures():
        parts[f["comp"]].append(f.geometry())
    gaps = sorted(round(QgsGeometry.unaryUnion(g).distance(big), 1) for g in parts.values())
    print(f"  distance of each small piece to the largest, m: {gaps}")
    stat = processing.run("qgis:statisticsbycategories", {"INPUT": roads, "VALUES_FIELD_NAME": "", "CATEGORIES_FIELD_NAME": ["comp"],
                                                          "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    print(f"  Statistics by categories on comp (no value field): {stat.featureCount()} rows, fields {stat.fields().names()}")

    # what snapping would do: v.clean snap 5 m before break, on the same split layer
    sn = grass("grass:v.clean", input=sp, type=[1], tool=[1, 0, 6], threshold="5,0,0",
               output=str(work / "snap5.gpkg"), error=str(work / "snap5_errors.gpkg"))
    snl = QgsVectorLayer(sn["output"], "snap", "ogr")
    sne = QgsVectorLayer(sn["error"], "snap errors", "ogr")
    snc = grass("grass:v.net.components", input=snl, method=0, threshold=50, **{"-a": False},
                output=str(work / "components_snap5.gpkg"), output_point=str(work / "components_snap5_points.gpkg"))
    snc = by_component(QgsVectorLayer(snc["output"], "snc", "ogr"))
    print(f"snap 5 m, break, rmdupl: {snl.featureCount()} lines, {km(snl):.2f} km (unsnapped {km(clean):.2f}); "
          f"error features {sne.featureCount() if sne.isValid() else 'none'}; {len(snc)} components, largest {snc[0][1] / 1000:.1f} km")

    # 4. gaps
    for tol in (10, 20, 50):
        v = processing.run("native:validatenetwork", {"INPUT": roads, "TOLERANCE_NODE_SEGMENT": tol, "ENDPOINTS_ONLY": True,
                                                      "OUTPUT_INVALID_NETWORK": "TEMPORARY_OUTPUT", "OUTPUT_INVALID_NODES": "TEMPORARY_OUTPUT"})
        print(f"Validate network, node to segment {tol} m, end points only: {v['COUNT_INVALID_NODES']} nodes; "
              f"invalid features {v['COUNT_INVALID_NETWORK_FEATURES']}")
        if tol == 20:
            nodes = v["OUTPUT_INVALID_NODES"]
            print(f"  geometry {nodes.geometryType().name}; fields {nodes.fields().names()}; first {[f['error'] for f in list(nodes.getFeatures())[:3]]}")
            idx = QgsSpatialIndex(roads.getFeatures())
            near_small = 0
            byid = {f.id(): f for f in roads.getFeatures()}
            for n in nodes.getFeatures():
                ids = idx.nearestNeighbor(QgsGeometry.fromPointXY(n.geometry().asPolyline()[-1]), 1)
                near_small += byid[ids[0]]["comp"] != main_comp
            print(f"  of these, nearest line in a small piece: {near_small}")
            import gapkind
            k = gapkind.kinds(nodes, roads)
            gaps = sorted(f.geometry().length() for f, kind in k if kind == "gap")
            over = sorted(f.geometry().length() for f, kind in k if kind == "overshoot")
            print(f"  kinds: gap {len(gaps)} (median {gaps[len(gaps) // 2]:.1f} m), overshoot {len(over)} (median {over[len(over) // 2]:.1f} m)")
    ends = processing.run("native:extractnetworkendpoints", {"INPUT": roads, "ENDPOINT_DEFINITION": 1, "TOLERANCE": 0,
                                                              "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
    print(f"Extract network end points (single edge): {ends.featureCount()}")
    v = processing.run("native:validatenetwork", {"INPUT": roads, "TOLERANCE_NODE_NODE": 1,
                                                  "OUTPUT_INVALID_NETWORK": "TEMPORARY_OUTPUT", "OUTPUT_INVALID_NODES": "TEMPORARY_OUTPUT"})
    print(f"Validate network, node to node 1 m: {v['COUNT_INVALID_NODES']}")

    # 5. the facilities and the network
    mainnet = c2.run("native:extractbyexpression", INPUT=roads, EXPRESSION=f"\"comp\" = {main_comp}")
    for name in ("puskesmas", "hospitals"):
        lyr = c2.load(name)
        near_any = c2.run("native:joinbynearest", INPUT=lyr, INPUT_2=roads, FIELDS_TO_COPY=["comp", "highway"],
                          DISCARD_NONMATCHING=False, PREFIX="road_", NEIGHBORS=1)
        near_main = c2.run("native:joinbynearest", INPUT=lyr, INPUT_2=mainnet, FIELDS_TO_COPY=["comp"],
                           DISCARD_NONMATCHING=False, PREFIX="main_", NEIGHBORS=1)
        dist = {f["kode"]: f["distance"] for f in near_any.getFeatures()}
        dmain = {f["kode"]: f["distance"] for f in near_main.getFeatures()}
        off = [(f["nama"], f["road_comp"], round(f["distance"]), round(dmain[f["kode"]])) for f in near_any.getFeatures()
               if f["road_comp"] != main_comp]
        ds = sorted(dist.values())
        print(f"{name}: distance to the nearest road: median {ds[len(ds) // 2]:.0f} m, max {ds[-1]:.0f} m; "
              f"over 50 m {sum(x > 50 for x in ds)}, over 500 m {sum(x > 500 for x in ds)}; "
              f"nearest road in a small piece: {off}")
        by_src = defaultdict(list)
        for f in near_any.getFeatures():
            by_src[f["source"]].append(f["distance"])
        print("  over 50 m by source:", {k: f"{sum(x > 50 for x in v)}/{len(v)}" for k, v in by_src.items()})

    # 6. the check: a native Service area from one hospital over the whole network
    start = next(c2.load("hospitals").getFeatures(QgsFeatureRequest(QgsExpression("\"kode\" = 5302023"))))
    pt = start.geometry().asPoint()
    sa = processing.run("native:serviceareafrompoint", {"INPUT": roads, "STRATEGY": 0, "DEFAULT_DIRECTION": 2,
                                                         "TOLERANCE": 0, "START_POINT": f"{pt.x()},{pt.y()} [EPSG:9490]",
                                                         "TRAVEL_COST2": 1000000, "INCLUDE_BOUNDS": False,
                                                         "OUTPUT_LINES": "TEMPORARY_OUTPUT"})["OUTPUT_LINES"]
    d9 = QgsDistanceArea(); d9.setSourceCrs(sa.crs(), P.transformContext()); d9.setEllipsoid("EPSG:7030")
    reach = sum(d9.measureLength(f.geometry()) for f in sa.getFeatures())
    print(f"CHECK Service area from {start['nama']} (cost 1,000 km, shortest): {sa.featureCount()} features, {km(sa):.1f} km "
          f"($length sum); fields {sa.fields().names()}")
    dis = c2.run("native:dissolve", INPUT=sa)
    print(f"  after Dissolve: {km(dis):.1f} km; largest GRASS component {comps[0][1] / 1000:.1f} km; "
          f"difference {km(dis) - comps[0][1] / 1000:.2f} km")
    sa_raw = processing.run("native:serviceareafrompoint", {"INPUT": roads_osm, "STRATEGY": 0, "DEFAULT_DIRECTION": 2,
                                                             "TOLERANCE": 0, "START_POINT": f"{pt.x()},{pt.y()} [EPSG:9490]",
                                                             "TRAVEL_COST2": 1000000, "INCLUDE_BOUNDS": False,
                                                             "OUTPUT_LINES": "TEMPORARY_OUTPUT"})["OUTPUT_LINES"]
    print(f"  the same on the uncut roads_osm: {km(sa_raw):.1f} km, dissolved {km(c2.run('native:dissolve', INPUT=sa_raw)):.1f} km")
    print(f"  roads total {km(roads):.1f} km; roads_osm total {km(roads_osm):.1f} km")
    print("work folder:", work)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

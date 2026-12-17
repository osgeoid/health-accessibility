"""Measure what Chapter 6 says: run its steps with the same Processing tools, and count.

  python-qgis.bat qgis/check_ch06.py

Starts where Chapter 5 ends (qgis/check_ch05.py, which runs the chapters before it, in the same temporary GeoPackage),
then: a speed for each road class (Weiss et al. 2020, Supplementary Table 1, Indonesia); the fastest and the shortest
route from the farthest desa of Puskesmas Kananggar to it; the time from Kananggar to every desa (Shortest path, point
to layer); its service area within 30, 60 and 120 minutes; and the check: the route's time added up road piece by road
piece, length / speed, equals the time the tool reports.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch05 as c5  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
c2 = c5.c2
from qgis.core import QgsFeatureRequest, QgsGeometry, QgsSpatialIndex  # noqa: E402

P = c2.P
evaluate = c5.evaluate
FACILITY = "KANANGGAR"
# Weiss et al. 2020, Supplementary Table 1, rows for Indonesia (IDN), km/h; "other" for every class not listed
SPEED = """CASE
  WHEN "highway" = 'trunk' THEN 70
  WHEN "highway" = 'primary' THEN 60
  WHEN "highway" = 'primary_link' THEN 72
  WHEN "highway" = 'secondary' THEN 50
  WHEN "highway" = 'tertiary' THEN 40
  WHEN "highway" = 'unclassified' THEN 40
  WHEN "highway" = 'residential' THEN 24.14
  WHEN "highway" = 'service' THEN 20
  WHEN "highway" = 'track' THEN 9.66
  ELSE 40
END"""
NET = dict(SPEED_FIELD="speed", DEFAULT_SPEED=50, TOLERANCE=0, DEFAULT_DIRECTION=2)


def xy(point):
    return f"{point.x()},{point.y()} [EPSG:9490]"


def one(layer, expression):
    return next(layer.getFeatures(QgsFeatureRequest().setFilterExpression(expression)))


def c6_point(dp, f):
    return one(dp, f"\"desa_kemendagri\" = '{f['desa_kemendagri']}'").geometry().asPoint()


def main():
    c5.main()
    print("\n===== Chapter 6 =====")
    print(f"project ellipsoid {P.ellipsoid()!r}")
    roads, pk, dp = c2.load("roads"), c2.load("puskesmas"), c2.load("desa_points")

    # 1. speeds
    from qgis.core import QgsExpression
    for label, text in (("CASE \"highway\" WHEN 'trunk' THEN 70 ELSE 40 END", None), ("the chapter's CASE", SPEED)):
        e = QgsExpression(text or label)
        print(f"expression {label}: parser error {e.hasParserError()} {e.parserErrorString()!r}")
    c2.add_field(roads, "speed", SPEED, "double")
    roads = c2.load("roads")
    print(f"roads: {roads.featureCount()} lines, speed NULL {c2.count(roads, '\"speed\" IS NULL')}, fields {roads.fields().names()}")
    rows = {}
    for f in roads.getFeatures():
        r = rows.setdefault(f["highway"], [0, 0.0, f["speed"]])
        r[0] += 1
    for h in rows:
        rows[h][1] = evaluate(roads, f"sum($length, filter:=\"highway\" = '{h}')") / 1000
    total = sum(r[1] for r in rows.values())
    for h, (n, km, sp) in sorted(rows.items(), key=lambda kv: -kv[1][1]):
        print(f"  {h:15} {n:6} lines {km:8.1f} km ({km / total:5.1%})  speed {sp}  hours {km / sp:7.2f}")
    other = [h for h in rows if f"'{h}'" not in SPEED]
    print(f"  classes that get ELSE 40: {other}, {sum(rows[h][1] for h in other):.1f} km")
    print(f"  total {total:.1f} km; hours to drive all once {evaluate(roads, 'sum($length / 1000 / \"speed\")'):.1f}; "
          f"length-weighted mean speed {total / evaluate(roads, 'sum($length / 1000 / \"speed\")'):.2f} km/h")

    # 2. the facility, its farthest desa by the straight line (Chapter 5), and the route between them
    fac = one(pk, f"\"nama\" = '{FACILITY}'")
    print(f"{FACILITY}: kode {fac['kode']}, {fac['kecamatan']}, {fac['kabupaten']}, {fac['karakteristik_wilayah']}, "
          f"source {fac['source']}; nama count {c2.count(pk, f'\"nama\" = ' + chr(39) + FACILITY + chr(39))}")
    hub = c2.run("qgis:distancetonearesthubpoints", INPUT=dp, HUBS=pk, FIELD="kode", UNIT=3)
    mine = sorted((f for f in hub.getFeatures() if str(f["HubName"]) == str(fac["kode"])), key=lambda f: -f["HubDist"])
    print(f"  desa whose nearest puskesmas in a straight line is {FACILITY}: {len(mine)}, "
          f"{sum(f['wp_sum'] for f in mine):,.0f} people: {[(f['desa'], round(f['HubDist'], 2)) for f in mine]}")
    far = one(dp, f"\"desa\" = '{mine[0]['desa']}'")
    idx = QgsSpatialIndex(roads.getFeatures(), flags=QgsSpatialIndex.Flag.FlagStoreFeatureGeometries)
    geoms = {f.id(): f for f in roads.getFeatures()}

    def to_road(point):
        f = geoms[idx.nearestNeighbor(point, 1)[0]]
        return f["highway"], f.geometry().distance(QgsGeometry.fromPointXY(point))
    for name, p in ((far["desa"], far.geometry().asPoint()), (FACILITY, fac.geometry().asPoint())):
        print(f"  {name}: nearest road {to_road(p)[0]}, {to_road(p)[1]:.1f} m")
    a, b = far.geometry().asPoint(), fac.geometry().asPoint()
    routes = {}
    for strat, label in ((0, "Shortest"), (1, "Fastest")):
        out = c2.run("native:shortestpathpointtopoint", INPUT=roads, STRATEGY=strat, START_POINT=xy(a), END_POINT=xy(b), **NET)
        f = next(out.getFeatures())
        inter = c2.run("native:intersection", INPUT=roads, OVERLAY=out, INPUT_FIELDS=["highway", "speed"], OVERLAY_FIELDS=[])
        hours = evaluate(inter, 'sum($length / 1000 / "speed")')
        km = evaluate(out, "$length") / 1000
        routes[label] = (out, inter)
        g = f.geometry()
        print(f"Shortest path (point to point), {label}: fields {out.fields().names()}, cost {f['cost']:.6f}; "
              f"length {km:.3f} km ($length), planar {g.length() / 1000:.3f}; time by length / speed {hours:.6f} h = "
              f"{hours * 60:.1f} min; start vertex {g.vertexAt(0).x():.1f},{g.vertexAt(0).y():.1f}")
    print(f"  straight line {far['desa']} to {FACILITY}: {c2.dd_m(far, fac) / 1000:.2f} km")

    # 3. the check, by class
    out, inter = routes["Fastest"]
    cost = next(out.getFeatures())["cost"]
    stats = c2.run("native:statisticsbycategories", INPUT=inter, VALUES_FIELD_NAME="speed", CATEGORIES_FIELD_NAME=["highway"])
    print(f"CHECK Intersection of roads with the Fastest route: {inter.featureCount()} pieces, "
          f"{evaluate(inter, 'sum($length)') / 1000:.3f} km; route {evaluate(out, '$length') / 1000:.3f} km")
    tot = 0
    for h in sorted({f["highway"] for f in inter.getFeatures()}):
        km = evaluate(inter, f"sum($length, filter:=\"highway\" = '{h}')") / 1000
        sp = one(inter, f"\"highway\" = '{h}'")["speed"]
        tot += km / sp
        print(f"  {h:13} {c2.count(inter, f'\"highway\" = ' + chr(39) + h + chr(39)):4} pieces {km:8.3f} km at {sp} km/h "
              f"= {km / sp * 60:6.2f} min")
    print(f"  sum {tot * 60:.4f} min; cost x 60 = {cost * 60:.4f} min; difference {abs(tot - cost) * 3600:.6f} s; "
          f"Statistics by categories fields {stats.fields().names()}")
    g = next(out.getFeatures()).geometry()
    cover = QgsGeometry.unaryUnion([f.geometry() for f in inter.getFeatures()]).buffer(0.01, 4)
    miss = g.difference(cover)
    parts = miss.asMultiPolyline() if miss.isMultipart() else [miss.asPolyline()]
    extra = 0
    for part in parts:
        pg = QgsGeometry.fromPolylineXY(part)
        road = min(roads.getFeatures(QgsFeatureRequest().setFilterRect(pg.boundingBox().buffered(1))),
                   key=lambda f: f.geometry().distance(pg))
        extra += pg.length() / 1000 / road["speed"]
        print(f"  not in the Intersection: {pg.length():.2f} m (planar) at {'the start' if abs(part[0].x() - g.vertexAt(0).x()) < 0.01 and abs(part[0].y() - g.vertexAt(0).y()) < 0.01 else 'the end'}, "
              f"on {road['highway']} at {road['speed']} km/h = {pg.length() / 1000 / road['speed'] * 3600:.3f} s")
    print(f"  pieces + the two ends {(tot + extra) * 3600:.3f} s against cost {cost * 3600:.3f} s")
    s_out, s_inter = routes["Shortest"]
    print(f"  Shortest route time {evaluate(s_inter, 'sum($length / 1000 / \"speed\")') * 60:.1f} min")
    for h in sorted({f["highway"] for f in s_inter.getFeatures()}):
        print(f"    shortest: {h} {evaluate(s_inter, f'sum($length, filter:=\"highway\" = ' + chr(39) + h + chr(39) + ')') / 1000:.3f} km")

    # 4. from the facility to every desa
    import processing
    res = processing.run("native:shortestpathpointtolayer", dict(
        INPUT=roads, STRATEGY=1, START_POINT=xy(b), END_POINTS=dp, OUTPUT="TEMPORARY_OUTPUT",
        OUTPUT_NON_ROUTABLE="TEMPORARY_OUTPUT", **NET))
    tl, nr = res["OUTPUT"], res["OUTPUT_NON_ROUTABLE"]
    print(f"Shortest path (point to layer), Fastest, from {FACILITY}: {tl.featureCount()} lines, non-routable "
          f"{nr.featureCount()} {[f['desa'] for f in nr.getFeatures()]}; fields {tl.fields().names()[-5:]}")
    nulls = [f for f in tl.getFeatures() if f["cost"] is None]
    main_comp = max({f["comp"] for f in roads.getFeatures()}, key=lambda c: c2.count(roads, f'"comp" = {c}'))
    print(f"  cost NULL: {len(nulls)} desa, {sum(f['wp_sum'] for f in nulls):,.0f} people, empty geometry "
          f"{sum(1 for f in nulls if f.geometry().isEmpty())}; main comp {main_comp}")
    for f in nulls:
        r = geoms[idx.nearestNeighbor(c6_point(dp, f), 1)[0]]
        print(f"    {f['desa']} ({f['kecamatan']}, {f['wp_sum']:,.0f}): nearest road {r['highway']} in comp {r['comp']}, "
              f"{r.geometry().distance(QgsGeometry.fromPointXY(c6_point(dp, f))):.0f} m")
    costs = sorted(f["cost"] for f in tl.getFeatures() if f["cost"] is not None)
    print(f"  cost hours: min {costs[0]:.3f}, median {statistics.median(costs):.3f}, max {costs[-1]:.3f} "
          f"({max((f for f in tl.getFeatures() if f['cost'] is not None), key=lambda f: f['cost'])['desa']})")
    for m in (30, 60, 120):
        n = c2.count(tl, f'"cost" * 60 <= {m}')
        print(f"  within {m} min: {n} desa, {evaluate(tl, f'sum(\"wp_sum\", filter:=\"cost\" * 60 <= {m})') or 0:,.0f} people; "
              f"of its own {len(mine)} straight-line desa {sum(1 for f in tl.getFeatures() if f['cost'] is not None and f['cost'] * 60 <= m and f['desa_kemendagri'] in {g['desa_kemendagri'] for g in mine})}")
    own = {g["desa_kemendagri"] for g in mine}
    print("  its own desa, minutes:", [(f["desa"], f["cost"] and round(f["cost"] * 60, 1)) for f in tl.getFeatures() if f["desa_kemendagri"] in own])
    far_t = one(tl, f"\"desa\" = '{far['desa']}'")["cost"]
    print(f"  {far['desa']} by point to layer {far_t:.6f} h, by point to point {cost:.6f}")
    saved = c2.save(tl, "routes_kananggar")
    print(f"  saved routes_kananggar: {saved.featureCount()} lines")
    # desa points far from any road: the tools join them to the network for free
    snap = sorted(((to_road(f.geometry().asPoint())[1], f["desa"]) for f in dp.getFeatures()), reverse=True)
    print(f"  desa point to nearest road, m: median {statistics.median(d for d, _ in snap):.0f}, over 1 km "
          f"{sum(1 for d, _ in snap if d > 1000)}, over 2 km {sum(1 for d, _ in snap if d > 2000)}, max {snap[0]}")
    pr = one(dp, "\"desa\" = 'Praisalura'")
    print(f"  Praisalura: nearest road {to_road(pr.geometry().asPoint())}, time from {FACILITY} "
          f"{one(tl, chr(34) + 'desa' + chr(34) + ' = ' + chr(39) + 'Praisalura' + chr(39))['cost']}")
    lim = processing.run("native:shortestpathpointtolayer", dict(
        INPUT=roads, STRATEGY=1, START_POINT=xy(b), END_POINTS=dp, POINT_TOLERANCE=1000, OUTPUT="TEMPORARY_OUTPUT",
        OUTPUT_NON_ROUTABLE="TEMPORARY_OUTPUT", **NET))
    print(f"  with Maximum point distance from network 1000 m: {lim['OUTPUT'].featureCount()} routed, "
          f"{lim['OUTPUT_NON_ROUTABLE'].featureCount()} non-routable")

    # 5. service area, 30, 60 and 120 minutes, as a batch
    for m in (30, 60, 120):
        sa = processing.run("native:serviceareafrompoint", dict(
            INPUT=roads, STRATEGY=1, START_POINT=xy(b), TRAVEL_COST2=m / 60, OUTPUT_LINES="TEMPORARY_OUTPUT", **NET))
        lines = sa["OUTPUT_LINES"]
        dis = c2.run("native:dissolve", INPUT=lines)
        print(f"Service area (from point), Fastest, {m} min (travel cost {m / 60:g}): {lines.featureCount()} feature, "
              f"{evaluate(lines, 'sum($length)') / 1000:.1f} km; dissolved {evaluate(dis, 'sum($length)') / 1000:.1f} km; "
              f"fields {lines.fields().names()}")
    sa = processing.run("native:serviceareafrompoint", dict(
        INPUT=roads, STRATEGY=1, START_POINT=xy(b), TRAVEL_COST2=60, OUTPUT_LINES="TEMPORARY_OUTPUT", **NET))
    print(f"  travel cost 60 (minutes typed by mistake): {evaluate(c2.run('native:dissolve', INPUT=sa['OUTPUT_LINES']), 'sum($length)') / 1000:.1f} km")
    print("work folder:", c2.WORK)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

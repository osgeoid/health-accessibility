"""Measure what Chapter 7 says: run its steps with the same Processing tools (GRASS and native), and count.

  python-qgis.bat qgis/check_ch07.py

Starts where Chapter 6 ends (qgis/check_ch06.py, which runs the chapters before it, in the same temporary GeoPackage),
then: the points snapped into the roads with GRASS v.net (connect, -s); a cost in seconds for each piece; the points
moved exactly onto the nodes with Snap geometries to layer; GRASS v.net.distance from every desa to its nearest
puskesmas and hospital; v.net.alloc for the catchments by road; and the check: for Puskesmas Kananggar, the GRASS times
against Shortest path (point to layer) of Chapter 6, with what goes wrong when a step is left out.
"""
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch06 as c6  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
c5, c2 = c6.c5, c6.c2
c3 = c5.c4.c3
from qgis.core import QgsFeatureRequest, QgsGeometry, QgsVectorLayer  # noqa: E402
import processing  # noqa: E402

P, evaluate, one = c2.P, c6.evaluate, c6.one
SECONDS = '$length / 1000 / "speed" * 3600'


def gpkg(path, name):
    lyr = QgsVectorLayer(str(path), name, "ogr")
    assert lyr.isValid(), path
    return lyr


def ends_of(layer):
    out = set()
    for f in layer.getFeatures():
        g = f.geometry()
        for part in (g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]):
            out.add((part[0].x(), part[0].y()))
            out.add((part[-1].x(), part[-1].y()))
    return out


def distance(work, name, net, frm, to, column, threshold, line=True):
    r = c3.grass("grass:v.net.distance", input=net, flayer=frm, tlayer=to, threshold=threshold, arc_column=column,
                 **{"-l": line, "-g": False}, output=str(work / f"{name}.gpkg"))
    out = gpkg(r["output"], name)
    paths = [f for f in out.getFeatures() if f["cat"] is not None]
    return out, paths


def compare(paths, frm_ids, native, scale):
    """GRASS dist (scale: 60 for minutes, 3600 for seconds) against Chapter 6's cost in hours, by desa."""
    d = sorted(((f["dist"] / scale - native[frm_ids[f["cat"]]]) * 3600, frm_ids[f["cat"]]) for f in paths
               if native.get(frm_ids[f["cat"]]) is not None)
    return d


def report(label, d):
    v = [x for x, _ in d]
    print(f"  {label}: {len(v)} desa; GRASS minus Chapter 6, seconds: min {v[0]:.3f}, median {statistics.median(v):.3f}, "
          f"max {v[-1]:.3f}; |difference| under 1 s {sum(1 for x in v if abs(x) < 1)}, over 60 s {sum(1 for x in v if abs(x) > 60)}; "
          f"largest {[(k, round(x, 1)) for x, k in d[-2:]]}")


def main():
    c6.main()
    print("\n===== Chapter 7 =====")
    work = c2.WORK
    roads, pk, rs, dp = c2.load("roads"), c2.load("puskesmas"), c2.load("hospitals"), c2.load("desa_points")
    tl = c2.load("routes_kananggar")
    native = {f["desa_kemendagri"]: f["cost"] for f in tl.getFeatures()}

    # 1. the points into the roads
    pts = c2.run("native:mergevectorlayers", LAYERS=[dp, pk, rs], CRS="EPSG:9490")
    print(f"Merge vector layers: {pts.featureCount()} points; last fields {pts.fields().names()[-2:]}")
    r = c3.grass("grass:v.net", input=roads, points=pts, operation=1, threshold=5000, arc_type=[0],
                 **{"-s": True, "-c": False}, output=str(work / "network_raw.gpkg"))
    raw = gpkg(r["output"], "Network")
    print(f"v.net connect -s, threshold 5000: {raw.featureCount()} lines (roads {roads.featureCount()}), "
          f"{c3.km(raw):.3f} km (roads {c3.km(roads):.3f}); fields {raw.fields().names()}; zero length "
          f"{sum(1 for f in raw.getFeatures() if f.geometry().length() == 0)}; distinct cat {len({f['cat'] for f in raw.getFeatures()})}")
    net = c2.save(raw, "network")
    c2.add_field(net, "seconds", SECONDS, "double")
    net = c2.load("network")
    print(f"network: {net.featureCount()} lines; seconds NULL {c2.count(net, '\"seconds\" IS NULL')}; sum {evaluate(net, 'sum(\"seconds\")') / 3600:.2f} h "
          f"(roads at the same speeds {evaluate(roads, 'sum($length / 1000 / \"speed\")'):.2f} h)")
    ends = ends_of(net)

    snapped = {}
    for name, layer in (("desa_points", dp), ("puskesmas", pk), ("hospitals", rs)):
        s = c2.run("native:snapgeometries", INPUT=layer, REFERENCE_LAYER=net, TOLERANCE=5000, BEHAVIOR=2)
        moved = [g.geometry().distance(f.geometry()) for f, g in zip(layer.getFeatures(), s.getFeatures())]
        on = sum(1 for f in s.getFeatures() if (f.geometry().asPoint().x(), f.geometry().asPoint().y()) in ends)
        saved = c2.save(s, f"{name.split('_')[0]}_net")
        snapped[name] = saved
        print(f"Snap geometries to layer, {name}: {s.featureCount()} points, exactly on a line end {on}; moved median "
              f"{statistics.median(moved):.1f} m, max {max(moved):.1f} m; saved {saved.name()}; fid first {[f['fid'] for f in saved.getFeatures()][:3]}")
    dn, pn, hn = snapped["desa_points"], snapped["puskesmas"], snapped["hospitals"]
    fid_desa = {f["fid"]: f["desa_kemendagri"] for f in dn.getFeatures()}
    geo_desa = {f["fid"]: f.geometry().asPoint() for f in dn.getFeatures()}

    # 2. every desa to its nearest puskesmas and hospital
    results = {}
    for label, to, layer in (("puskesmas", pn, pk), ("hospital", hn, rs)):
        out, paths = distance(work, f"distance_{label}", net, dn, to, "seconds", 1)
        tf = {f["fid"]: f for f in to.getFeatures()}
        starts_ok = sum(1 for f in paths if min(f.geometry().vertexAt(0).distance(geo_desa[f["cat"]].x(), geo_desa[f["cat"]].y()),
                                                  f.geometry().vertexAt(f.geometry().constGet().nCoordinates() - 1).distance(
                                                      geo_desa[f["cat"]].x(), geo_desa[f["cat"]].y())) < 0.01)
        print(f"v.net.distance desa -> {label}, seconds, threshold 1, -l: {out.featureCount()} features, {len(paths)} with cat; "
              f"fields {out.fields().names()}; a path end on the desa point of fid = cat: {starts_ok}; tcat range "
              f"{min(f['tcat'] for f in paths)}-{max(f['tcat'] for f in paths)}")
        zero = [f for f in paths if f["dist"] == 0]
        print(f"  dist 0: {len(zero)} desa {[fid_desa[f['cat']] for f in zero][:12]}; their geometry empty "
              f"{sum(1 for f in zero if f.geometry().isEmpty() or f.geometry().length() == 0)}")
        missing = sorted(fid_desa[i] for i in fid_desa if i not in {f["cat"] for f in paths})
        print(f"  desa without a path: {len(missing)} {[one(dp, chr(34) + 'desa_kemendagri' + chr(34) + ' = ' + chr(39) + k + chr(39))['desa'] for k in missing]}")
        mins = {fid_desa[f["cat"]]: (f["dist"] / 60, tf[f["tcat"]]) for f in paths}
        results[label] = mins
        people = {f["desa_kemendagri"]: f["wp_sum"] for f in dp.getFeatures()}
        total = sum(people.values())
        v = sorted(m for m, _ in mins.values())
        far = max(mins.items(), key=lambda kv: kv[1][0])
        print(f"  minutes: median {statistics.median(v):.1f}, mean {statistics.mean(v):.1f}, max {v[-1]:.1f} "
              f"({one(dp, chr(34) + 'desa_kemendagri' + chr(34) + ' = ' + chr(39) + far[0] + chr(39))['desa']} to {far[1][1]['nama']})")
        for lim in (30, 60, 90, 120, 180, 240):
            n = [k for k, (m, _) in mins.items() if m > lim]
            pp = sum(people[k] for k in n)
            print(f"  over {lim} min: {len(n)} desa, {pp:,.0f} people ({pp / total:.1%})")
        nope = sum(people[k] for k in missing)
        print(f"  no path: {nope:,.0f} people; total {total:,.1f}")
        by = Counter(f["nama"] for _, f in mins.values())
        print(f"  facilities that are the nearest by road of at least one desa: {len(by)} of {layer.featureCount()}; most {by.most_common(3)}")
        # nearest by road against nearest in a straight line (Chapter 5)
        hub = c2.run("qgis:distancetonearesthubpoints", INPUT=dp, HUBS=layer, FIELD="kode", UNIT=3)
        straight = {f["desa_kemendagri"]: str(f["HubName"]) for f in hub.getFeatures()}
        diff = [k for k, (_, f) in mins.items() if str(f["kode"]) != straight[k]]
        print(f"  nearest by road differs from nearest in a straight line: {len(diff)} desa, {sum(people[k] for k in diff):,.0f} people")
        if label == "puskesmas":
            kk = [k for k, (_, f) in mins.items() if f["nama"] == c6.FACILITY]
            print(f"  desa whose nearest puskesmas by road is {c6.FACILITY}: {len(kk)}, "
                  f"{[(one(dp, chr(34) + 'desa_kemendagri' + chr(34) + ' = ' + chr(39) + k + chr(39))['desa'], round(mins[k][0], 1)) for k in kk]}")

    # the table the chapter builds: joins by fid = cat and fid = tcat
    dpk = gpkg(work / "distance_puskesmas.gpkg", "Network_Distance")
    j = c2.run("native:joinattributestable", INPUT=dp, FIELD="fid", INPUT_2=dpk, FIELD_2="cat", FIELDS_TO_COPY=["tcat", "dist"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="pk_")
    print(f"Join attributes by field value (fid = cat): {j.featureCount()} desa, fields {j.fields().names()[-2:]}, pk_dist NULL "
          f"{c2.count(j, '\"pk_dist\" IS NULL')}")
    j = c2.run("native:fieldcalculator", INPUT=j, FIELD_NAME="pk_nama", FIELD_TYPE=2, FIELD_LENGTH=0, FIELD_PRECISION=0,
               FORMULA="attribute(get_feature_by_id('puskesmas', \"pk_tcat\"), 'nama')")
    ok = sum(1 for f in j.getFeatures() if f["pk_dist"] is not None and
             results["puskesmas"][f["desa_kemendagri"]][1]["nama"] == f["pk_nama"])
    print(f"  pk_nama by get_feature_by_id('puskesmas', \"pk_tcat\") equals the name by fid: {ok} desa; first "
          f"{[(f['desa'], f['pk_nama'], f['pk_dist']) for f in j.getFeatures()][:2]}")

    # 3. catchments by road
    r = c3.grass("grass:v.net.alloc", input=net, points=pn, threshold=1, center_cats="1-100000", arc_column="seconds",
                 method=0, arc_type=[0], output=str(work / "alloc.gpkg"))
    al = gpkg(r["output"], "Network Alloction")
    cats = Counter(f["cat"] for f in al.getFeatures())
    print(f"v.net.alloc: {al.featureCount()} lines, fields {al.fields().names()}, distinct cat {len(cats)} "
          f"(NULL {cats.get(None, 0)}), km {c3.km(al):.1f} (network {c3.km(net):.1f})")
    by_km = {}
    for f in al.getFeatures():
        by_km[f["cat"]] = by_km.get(f["cat"], 0) + f.geometry().length() / 1000
    pf = {f["fid"]: f["nama"] for f in pn.getFeatures()}
    top = sorted(((v, pf.get(k, k)) for k, v in by_km.items() if k is not None), reverse=True)
    print(f"  planar km by puskesmas: largest {[(n, round(v, 1)) for v, n in top[:3]]}, smallest {[(n, round(v, 1)) for v, n in top[-3:]]}")
    print(f"  cat 0 or out of range: {sum(v for k, v in cats.items() if k is None or k not in pf)} lines")

    # 4. the check: Kananggar, GRASS against Chapter 6
    kan = c2.run("native:extractbyexpression", INPUT=pn, EXPRESSION=f"\"nama\" = '{c6.FACILITY}'")
    print("CHECK v.net.distance from every desa to Kananggar only, against routes_kananggar (Chapter 6)")
    same = [f["desa_kemendagri"] for f in tl.getFeatures()] == [f["desa_kemendagri"] for f in dp.getFeatures()]
    print(f"  routes_kananggar in the order of desa_points: {same}; fid equal {[f['fid'] for f in tl.getFeatures()] == [f['fid'] for f in dp.getFeatures()]}")
    _, paths = distance(work, "check_seconds", net, dn, kan, "seconds", 1)
    d = compare(paths, fid_desa, native, 3600)
    report("network, snapped points, seconds", d)
    chk = gpkg(work / "check_seconds.gpkg", "Network_Distance")
    jj = c2.run("native:joinattributestable", INPUT=tl, FIELD="fid", INPUT_2=chk, FIELD_2="cat", FIELDS_TO_COPY=["dist"],
                METHOD=1, DISCARD_NONMATCHING=False, PREFIX="k_")
    jj = c2.run("native:fieldcalculator", INPUT=jj, FIELD_NAME="diff_s", FIELD_TYPE=0, FIELD_LENGTH=0, FIELD_PRECISION=0,
                FORMULA='"k_dist" - "cost" * 3600')
    print(f"  the chapter's table (routes_kananggar joined fid = cat): {jj.featureCount()} rows; diff_s NULL "
          f"{c2.count(jj, '\"diff_s\" IS NULL')}; abs(diff_s) >= 1: {c2.count(jj, 'abs(\"diff_s\") >= 1')}; "
          f"min {evaluate(jj, 'minimum(\"diff_s\")'):.3f}, max {evaluate(jj, 'maximum(\"diff_s\")'):.3f}")
    c2.add_field(net, "minutes", '$length / 1000 / "speed" * 60', "double")
    net = c2.load("network")
    _, paths = distance(work, "check_minutes", net, dn, kan, "minutes", 1)
    report("the same in minutes", compare(paths, fid_desa, native, 60))
    trunc = sum(math.floor(f["minutes"] * 1000) / 1000 for f in net.getFeatures())
    print(f"  sum of minutes over the network {evaluate(net, 'sum(\"minutes\")'):.3f}, each cut to 0.001: {trunc:.3f}")
    _, paths = distance(work, "check_unsnapped", net, dp, kan, "seconds", 5000)
    report("network, desa_points not moved onto the nodes, threshold 5000", compare(paths, {f.id(): f["desa_kemendagri"] for f in dp.getFeatures()}, native, 3600))
    kan_raw = c2.run("native:extractbyexpression", INPUT=pk, EXPRESSION=f"\"nama\" = '{c6.FACILITY}'")
    c2.add_field(roads, "seconds", SECONDS, "double")
    roads = c2.load("roads")
    ids = {f.id(): f["desa_kemendagri"] for f in dp.getFeatures()}
    for thr in (5000, 50):
        _, paths = distance(work, f"check_roads_{thr}", roads, dp, kan_raw, "seconds", thr)
        report(f"roads not split, desa_points, threshold {thr}", compare(paths, ids, native, 3600))
    print("work folder:", work)


if __name__ == "__main__":
    main()
    c2.app.exitQgis()

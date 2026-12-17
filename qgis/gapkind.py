"""Sort the lines of Validate network (node to segment) into two kinds, for Chapter 3.

Each line runs from a road end N to a point S on a road segment nearby. If the road that ends at N also meets the
road that holds S within 50 m of N, the end has run a little past a junction: an overshoot. Otherwise the end stops
short of a road it does not meet nearby: a gap. Used by check_ch03.py and shots_ch03.py.
"""
from qgis.core import QgsFeatureRequest, QgsGeometry, QgsSpatialIndex

EPS = 1e-6
NEAR = 50                                # metres from the end to where the two roads meet


def kinds(nodes, roads):
    """[(feature of nodes, 'overshoot' or 'gap')]"""
    idx = QgsSpatialIndex(roads.getFeatures())
    geom = {f.id(): f.geometry() for f in roads.getFeatures()}

    def touching(point):
        g = QgsGeometry.fromPointXY(point)
        return [i for i in idx.intersects(g.buffer(0.01, 4).boundingBox()) if geom[i].distance(g) < EPS]

    def is_end(i, point):
        line = geom[i].asPolyline() if not geom[i].isMultipart() else [p for part in geom[i].asMultiPolyline() for p in part]
        return any(line[k].distance(point) < EPS for k in (0, -1))

    out = []
    for f in nodes.getFeatures():
        line = f.geometry().asPolyline() if not f.geometry().isMultipart() else f.geometry().asMultiPolyline()[0]
        p, q = line[0], line[-1]
        at_p, at_q = touching(p), touching(q)
        if any(is_end(i, p) for i in at_p):
            n, s, rn, rs = p, q, at_p, at_q
        else:
            n, s, rn, rs = q, p, at_q, at_p
        rn = [i for i in rn if is_end(i, n)]
        ng = QgsGeometry.fromPointXY(n)
        meet = any(geom[a].intersects(geom[b]) and geom[a].intersection(geom[b]).distance(ng) <= NEAR
                   for a in rn for b in rs if a != b)
        out.append((f, "overshoot" if meet else "gap"))
    return out

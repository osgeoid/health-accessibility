"""Make sample-data/sumba_osm.gpkg: roads, waterways, health features and places of Sumba from OpenStreetMap.

  python sample-data/make_osm.py <overpass.json>

The input is the answer of sample-data/fetch_overpass.py (box 118.90 to 120.90 E, 10.40 to 9.20 S). The file used
here was fetched on 2026-12-16 without a date and holds the map as of 2026-12-16T03:24:10Z; to ask Overpass for that
same moment, run fetch_overpass.py with the date 2026-12-16T03:24:10Z (not tested: the server was at capacity).

Layers, EPSG:4326, kept when they touch Sumba (the BIG kabupaten of sumba_boundaries.gpkg, 1 km around the coast):
  roads      every way tagged highway, with highway, name, ref, surface, bridge, ford, tunnel, oneway, access
  waterways  waterway = river, stream or canal, with waterway, name, intermittent, seasonal
  health     amenity = hospital, clinic, doctors, pharmacy, or any healthcare tag, as points (a way at the centre
             of its outline, a relation at the centre of its box), with amenity, healthcare, name, operator
  places     nodes tagged place, with place and name
Every row keeps osm_type and osm_id, so it can be looked up on openstreetmap.org. Tags are kept as they are:
cleaning them is part of the chapters. Needs Python with geopandas.
Data (c) OpenStreetMap contributors, Open Database License 1.0.
"""
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon

HERE = Path(__file__).resolve().parent
OUT = HERE / "sumba_osm.gpkg"
TAGS = {
    "roads": ["highway", "name", "ref", "surface", "bridge", "ford", "tunnel", "oneway", "access"],
    "waterways": ["waterway", "name", "intermittent", "seasonal"],
    "health": ["amenity", "healthcare", "name", "operator"],
    "places": ["place", "name"],
}


def layer_of(e: dict) -> str | None:
    t = e.get("tags", {})
    if e["type"] == "way" and "highway" in t:
        return "roads"
    if e["type"] == "way" and t.get("waterway") in ("river", "stream", "canal"):
        return "waterways"
    if t.get("amenity") in ("hospital", "clinic", "doctors", "pharmacy") or "healthcare" in t:
        return "health"
    if e["type"] == "node" and "place" in t:
        return "places"
    return None


def geometry(e: dict, layer: str):
    if e["type"] == "node":
        return Point(e["lon"], e["lat"])
    if e["type"] == "way":
        pts = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
        if layer == "health":                                  # a building or area: its centre
            return (Polygon(pts) if len(pts) > 3 and pts[0] == pts[-1] else LineString(pts)).centroid
        return LineString(pts) if len(pts) > 1 else None
    b = e.get("bounds")
    return Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2) if b else None


def main() -> None:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print("data as of", data["osm3s"]["timestamp_osm_base"], "|", len(data["elements"]), "elements")
    sumba = gpd.read_file(HERE / "sumba_boundaries.gpkg", layer="kabupaten").to_crs("EPSG:32750").buffer(1000).to_crs(4326).union_all()
    rows = {k: [] for k in TAGS}
    for e in data["elements"]:
        layer = layer_of(e)
        if layer and (g := geometry(e, layer)) is not None:
            t = e.get("tags", {})
            rows[layer].append({"osm_type": e["type"], "osm_id": e["id"], **{k: t.get(k) for k in TAGS[layer]}, "geometry": g})
    OUT.unlink(missing_ok=True)
    for layer, r in rows.items():
        g = gpd.GeoDataFrame(r, crs=4326)
        n = len(g)
        g = g[g.intersects(sumba)].sort_values(["osm_type", "osm_id"]).reset_index(drop=True)
        g.to_file(OUT, layer=layer, driver="GPKG")
        extra = f", {g.to_crs('EPSG:32750').length.sum() / 1000:,.0f} km (UTM 50S)" if layer in ("roads", "waterways") else ""
        print(f"{layer}: {len(g)} features ({n - len(g)} outside Sumba left out){extra}")
    print(f"{OUT.name}: {OUT.stat().st_size / 1e6:.2f} MB, SHA-1 {hashlib.sha1(OUT.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()

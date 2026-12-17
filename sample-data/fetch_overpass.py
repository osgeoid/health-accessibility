"""Fetch the OpenStreetMap features of make_osm.py for Sumba: one Overpass request, JSON with geometry.

  python sample-data/fetch_overpass.py <out.json> [<date>]

Give a <date> such as 2026-12-16T00:00:00Z and Overpass returns the map as it was at that moment, so the same
file can be made again (as basic-atlas sample-data/fetch_overpass.py). Without it, the map of today.
Overpass is run by volunteers: one request, no loops. Data (c) OpenStreetMap contributors, ODbL 1.0.
First run 2026-12-16 (no date): 42.1 MB in 51 s, data as of 2026-12-16T03:24:10Z."""
import os, sys, time, urllib.parse, urllib.request
URL = "https://overpass-api.de/api/interpreter"
S, W, N, E = -10.40, 118.90, -9.20, 120.90
DATE = f'[date:"{sys.argv[2]}"]' if len(sys.argv) > 2 else ""
Q = f"""[out:json][timeout:300][bbox:{S},{W},{N},{E}]{DATE};
(
  way["highway"];
  way["waterway"~"^(river|stream|canal)$"];
  nwr["amenity"~"^(hospital|clinic|doctors|pharmacy)$"];
  nwr["healthcare"];
  node["place"];
  way["route"="ferry"];
);
out tags geom;
"""
req = urllib.request.Request(URL, data=urllib.parse.urlencode({"data": Q}).encode(),
                             headers={"User-Agent": "health-accessibility-tutorial/0.1"})
t = time.time()
with urllib.request.urlopen(req, timeout=600) as r, open(sys.argv[1], "wb") as f:
    while c := r.read(1 << 20):
        f.write(c)
print(f"{sys.argv[1]}: {os.path.getsize(sys.argv[1]) / 1e6:.1f} MB in {time.time() - t:.0f} s")

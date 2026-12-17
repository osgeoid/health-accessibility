"""How GRASS rounds a cost: run after qgis/check_ch07.py, on its work folder.

  python-qgis.bat qgis/check_ch07_cut.py C:/TEMP/ch02-xxxxxxxx

For every path of the check in minutes (check_minutes.gpkg, desa to Kananggar), find the lines of `network` that the
path runs along, and compare GRASS `dist` with the exact sum of their `minutes` and with the sum of each cut to 0.001.
"""
import math
import sys

from qgis.core import QgsApplication, QgsFeatureRequest, QgsVectorLayer

app = QgsApplication([], False)
app.initQgis()
work = sys.argv[1]
net = QgsVectorLayer(f"{work}/sumba.gpkg|layername=network", "network", "ogr")
paths = QgsVectorLayer(f"{work}/check_minutes.gpkg", "paths", "ogr")
assert net.isValid() and paths.isValid()
exact_off, cut_off, n_lines = [], [], []
for f in paths.getFeatures():
    if f["cat"] is None or f.geometry().isEmpty() or f["dist"] == 0:
        continue
    buf = f.geometry().buffer(0.01, 2)
    on = [g for g in net.getFeatures(QgsFeatureRequest().setFilterRect(buf.boundingBox())) if buf.contains(g.geometry())]
    exact = sum(g["minutes"] for g in on)
    cut = sum(math.floor(g["minutes"] * 1000) / 1000 for g in on)
    exact_off.append(f["dist"] - exact)
    cut_off.append(f["dist"] - cut)
    n_lines.append(len(on))
print(f"paths {len(cut_off)}; lines per path median {sorted(n_lines)[len(n_lines) // 2]}, max {max(n_lines)}")
print(f"dist minus exact sum (min): {min(exact_off):.4f} to {max(exact_off):.4f}")
print(f"dist minus sum cut to 0.001 (min): {min(cut_off):.6f} to {max(cut_off):.6f}; |difference| under 0.0005: "
      f"{sum(1 for d in cut_off if abs(d) < 0.0005)}")
app.exitQgis()

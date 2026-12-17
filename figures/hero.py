"""Hero image of the two home pages (en/index.qmd, id/index.qmd): the people of Sumba, the roads they travel on, the
rivers that cut those roads in the rainy season, and the hospitals they travel to.

The population of `sumba_population_2025.tif` (WorldPop 2025, 100 m cells) in shades of one colour, people per cell
on a log scale; the roads of `sumba_osm.gpkg` from trunk to residential and track, wider for the larger classes; the
rivers (`"waterway" = 'river'`, as Chapter 9 takes them); and the 11 hospitals of `hospitals_sirs.csv`, the one of
SIRS code 5317002 moved to the OSM place Tambolaka as Chapter 2 does. North is up, and distances keep their scale
(longitude times the cosine of the island's middle latitude). The island is 210 by 117 km and the banner 3.5 times as
wide as it is high: turning the island would make it at most 2.3 times as wide as high (at about 31 degrees), so it
stays north-up, whole, with sea on both sides.

Reads sample-data/ only. Writes assets/hero/hero.webp, 1800 x 517 px like the hero of the other OSGeo Indonesia
tutorials, and prints the numbers the caption uses. Run from the repository root: python figures/hero.py
"""
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from shapely import affinity

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402
from matplotlib.transforms import Affine2D  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "sample-data"
OUT = ROOT / "assets" / "hero" / "hero.webp"
W, H = 1800, 517
SCALE = 2                                   # drawn at twice the size, then reduced
SEA, LAND, COAST = "#eef2f5", "#ece8dc", "#b9b4a6"
ROAD, RIVER, HOSPITAL = "#3b3b3b", "#4f8fc0", "#c0392b"
PEOPLE = LinearSegmentedColormap.from_list("people", ["#f1c27d", "#e07b39", "#b8342f", "#5e1035"])
ROAD_WIDTH = {"trunk": 1.3, "primary": 1.2, "secondary": 1.0, "tertiary": 0.7, "unclassified": 0.35,
              "residential": 0.2, "track": 0.2, "service": 0.15}
MAJOR = ("trunk", "primary", "secondary", "tertiary")   # dark; the rest light grey
MINOR_ROAD = "#9a968c"
MARGIN = 0.05                               # of the height, above and below

kab = gpd.read_file(DATA / "sumba_boundaries.gpkg", layer="kabupaten")
lat0 = float(kab.union_all().centroid.y)
k = np.cos(np.radians(lat0))                # one degree of longitude, in degrees of latitude


def flat(geoms):
    """Longitude times cos(lat0): the same scale in both directions."""
    return geoms.apply(lambda g: affinity.scale(g, xfact=k, yfact=1, origin=(0, 0)))


island = flat(kab.geometry)
angle = 0.0                                 # north up


def turn(geoms):
    return geoms.apply(lambda g: affinity.rotate(g, angle, origin=(0, 0)))


island_t = turn(island)
x0, y0, x1, y1 = island_t.total_bounds
height = (y1 - y0) * (1 + 2 * MARGIN)
width = height * W / H
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
print(f"island {(x1 - x0) * 111.32:.0f} km across and {(y1 - y0) * 111.32:.0f} km from north to south; "
      f"the banner shows {width * 111.32:.0f} by {height * 111.32:.0f} km")

roads = gpd.read_file(DATA / "sumba_osm.gpkg", layer="roads")
roads = roads[roads["highway"].isin(list(ROAD_WIDTH))]
rivers = gpd.read_file(DATA / "sumba_osm.gpkg", layer="waterways")
rivers = rivers[rivers["waterway"] == "river"]
places = gpd.read_file(DATA / "sumba_osm.gpkg", layer="places")
hosp = pd.read_csv(DATA / "hospitals_sirs.csv")
hosp = gpd.GeoDataFrame(hosp, geometry=gpd.points_from_xy(hosp["lon"], hosp["lat"]), crs="EPSG:4326")
tambolaka = places[places["name"] == "Tambolaka"].geometry
assert len(tambolaka) == 1, "Chapter 2 places one hospital at the OSM place Tambolaka"
hosp.loc[hosp["kode"] == 5317002, "geometry"] = tambolaka.iloc[0]
print(f"roads drawn {len(roads)} of the classes {list(ROAD_WIDTH)}, {roads.to_crs(9490).length.sum() / 1000:,.0f} km; "
      f"rivers {len(rivers)}; hospitals {len(hosp)}")

with rasterio.open(DATA / "sumba_population_2025.tif") as src:
    pop = src.read(1, masked=True).astype("float64")
    t = src.transform
print(f"people on the grid {pop.sum():,.1f}; cells with people {int((pop > 0).sum()):,}; "
      f"largest cell {pop.max():,.1f}")
pop = np.ma.masked_less(pop, 0.5)          # less than half a person: drawn as land

dpi = 100
fig = plt.figure(figsize=(W * SCALE / dpi, H * SCALE / dpi), dpi=dpi)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(cx - width / 2, cx + width / 2)
ax.set_ylim(cy - height / 2, cy + height / 2)
ax.set_aspect("equal")
ax.axis("off")
fig.patch.set_facecolor(SEA)
gpd.GeoSeries(island_t).plot(ax=ax, color=LAND, edgecolor=COAST, linewidth=0.5 * SCALE, zorder=1)
# the population grid in degrees: scaled and turned with the same transform as the vectors
left, top = t.c, t.f
right, bottom = left + t.a * pop.shape[1], top + t.e * pop.shape[0]
grid_turn = Affine2D().scale(k, 1).rotate_deg(angle) + ax.transData
ax.imshow(pop, cmap=PEOPLE, norm=LogNorm(vmin=0.5, vmax=float(pop.max())), extent=(left, right, bottom, top),
          interpolation="nearest", transform=grid_turn, zorder=3.5)
gpd.GeoSeries(turn(flat(rivers.geometry))).plot(ax=ax, color=RIVER, linewidth=0.35 * SCALE, alpha=0.9, zorder=3)
for cls, w in sorted(ROAD_WIDTH.items(), key=lambda kv: kv[1]):
    part = roads[roads["highway"] == cls]
    gpd.GeoSeries(turn(flat(part.geometry))).plot(ax=ax, color=ROAD if cls in MAJOR else MINOR_ROAD,
                                                  linewidth=w * SCALE, alpha=0.85 if cls in MAJOR else 0.6,
                                                  zorder=4 if cls in MAJOR else 2.5)
pts = turn(flat(hosp.geometry))
ax.scatter([p.x for p in pts], [p.y for p in pts], s=(9 * SCALE) ** 2 / 2, c=HOSPITAL, marker="P",
           edgecolors="#ffffff", linewidths=0.8 * SCALE, zorder=6)
ax.set_xlim(cx - width / 2, cx + width / 2)
ax.set_ylim(cy - height / 2, cy + height / 2)

tmp = OUT.with_suffix(".png")
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(tmp, dpi=dpi, facecolor=SEA)
plt.close(fig)
img = Image.open(tmp).convert("RGB").resize((W, H), Image.LANCZOS)
img.save(OUT, "webp", quality=88, method=6)
tmp.unlink()
print(f"wrote {OUT.relative_to(ROOT)}: {img.size[0]} x {img.size[1]} px, {OUT.stat().st_size / 1024:.0f} kB")

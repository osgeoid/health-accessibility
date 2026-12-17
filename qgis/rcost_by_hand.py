"""r.cost by hand: the cumulative cost from start cells over a friction raster, as GRASS r.cost adds it up.

Chapter 8 runs this in the QGIS Python console (open it with Show Editor, then Run Script) on a small clip, and
compares its answer with r.cost. It needs only numpy, scipy and GDAL, which come with QGIS.

How r.cost adds up a step (GRASS source raster/r.cost/main.c, read 2026-12-16):
  - to a neighbour left, right, up or down: (cost here + cost there) / 2 x 1
  - to a diagonal neighbour: (cost here + cost there) / 2 x sqrt(2)
  - with the knight's move (-k), to a cell two along and one across: the mean of four cells, here, there and the two
    cells the move passes between, x sqrt(5)
The costs are per cell: the step length is counted in cells, not in metres. (Square cells: true here.)
"""
import math

import numpy as np
from osgeo import gdal
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

STEPS = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]
KNIGHT = [(-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (1, -2), (-1, 2), (1, 2)]


def read(path):
    """The raster as a float array with NaN for no data, and its geotransform."""
    ds = gdal.Open(str(path))
    band = ds.GetRasterBand(1)
    a = band.ReadAsArray().astype(float)
    nodata = band.GetNoDataValue()
    if nodata is not None:
        a[a == nodata] = np.nan
    return a, ds.GetGeoTransform()


def cell_of(gt, x, y):
    """Row and column of the cell that holds the point x, y."""
    return int((y - gt[3]) // gt[5]), int((x - gt[0]) // gt[1])


def cumulative_cost(cost, starts, knight=True):
    """Lowest total cost from any start cell (row, col) to every cell; NaN where the cost is NaN or unreachable."""
    rows, cols = cost.shape
    ok = np.isfinite(cost)
    idx = np.arange(rows * cols).reshape(rows, cols)
    src, dst, w = [], [], []

    def add(dr, dc, value):
        r0, r1 = max(0, -dr), min(rows, rows - dr)
        c0, c1 = max(0, -dc), min(cols, cols - dc)
        here = (slice(r0, r1), slice(c0, c1))
        there = (slice(r0 + dr, r1 + dr), slice(c0 + dc, c1 + dc))
        v = value(here, there, (r0, r1, c0, c1))
        good = ok[here] & ok[there] & np.isfinite(v)
        src.append(idx[here][good])
        dst.append(idx[there][good])
        w.append(v[good])

    for dr, dc in STEPS:
        length = math.hypot(dr, dc)
        add(dr, dc, lambda a, b, _, L=length: (cost[a] + cost[b]) / 2 * L)
    if knight:
        for dr, dc in KNIGHT:
            # the two cells the move passes between: half way along the long side, and beside it
            m1 = (dr // 2, 0) if abs(dr) == 2 else (0, dc // 2)
            m2 = (dr // 2, dc) if abs(dr) == 2 else (dr, dc // 2)

            def value(a, b, box, m1=m1, m2=m2):
                r0, r1, c0, c1 = box
                p = cost[r0 + m1[0]:r1 + m1[0], c0 + m1[1]:c1 + m1[1]]
                q = cost[r0 + m2[0]:r1 + m2[0], c0 + m2[1]:c1 + m2[1]]
                return (cost[a] + cost[b] + p + q) / 4 * math.sqrt(5)
            add(dr, dc, value)
    graph = csr_matrix((np.concatenate(w), (np.concatenate(src), np.concatenate(dst))), shape=(rows * cols, rows * cols))
    start = [idx[r, c] for r, c in starts if ok[r, c]]
    total = dijkstra(graph, indices=start, min_only=True)
    total = total.reshape(rows, cols)
    total[~np.isfinite(total) | ~ok] = np.nan
    return total


if __name__ == "__console__" or __name__ == "__main__":
    # In the QGIS Python console: set these three, then Run Script.
    FRICTION = "friction_clip.tif"      # the clip of friction_walk.tif, seconds per cell
    RCOST = "walk_clip.tif"             # r.cost on that clip from the start point, with -k
    START = (868484.35, 8887750.75)     # Puskesmas Kananggar, EPSG:9490
    cost, gt = read(FRICTION)
    mine = cumulative_cost(cost, [cell_of(gt, *START)])
    grass, _ = read(RCOST)
    both = np.isfinite(mine) & np.isfinite(grass)
    diff = np.abs(mine - grass)[both]
    print(f"cells compared: {both.sum()}; largest difference {diff.max():.4f} s; "
          f"largest time {np.nanmax(grass) / 60:.1f} min")

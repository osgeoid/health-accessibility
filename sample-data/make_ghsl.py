"""Make sample-data/sumba_ghsl_2025.tif: the GHSL population grid for 2025, cut to Sumba, on its own grid.

  python-qgis.bat sample-data/make_ghsl.py <folder with the downloads>     (the Python of QGIS, for GDAL)

The downloads (2026-12-16, no account needed): two tiles of GHS-POP R2023A, epoch 2025, 100 m, Mollweide (ESRI:54009),
  https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/GHS_POP_E2025_GLOBE_R2023A_54009_100/V1-0/tiles/
  GHS_POP_E2025_GLOBE_R2023A_54009_100_V1_0_R11_C30.zip (6,883,743 bytes) and ..._R11_C31.zip (5,498,710 bytes).
  Sumba lies across the border of the two (x = 11,959,000 m). Each zip holds one GeoTIFF; the script reads it in place.

Result: sumba_ghsl_2025.tif, people per cell of 100 m, in ESRI:54009 as published, values unchanged: the cells are the
cells of GHSL (the grid is aligned to multiples of 100 m, as the tiles are), cut to the box of the other rasters
(118.90 to 120.90 E, 10.40 to 9.20 S, the box transformed to Mollweide). It is not put on the WorldPop grid on
purpose: Chapter 4 compares the two grids as they are. Compressed with DEFLATE.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()
HERE = Path(__file__).resolve().parent
TILES = ["R11_C30", "R11_C31"]
NAME = "GHS_POP_E2025_GLOBE_R2023A_54009_100_V1_0_{}"


def box_in_mollweide():
    """The lon/lat box, with points along its edges, as x/y in ESRI:54009: min x, min y, max x, max y."""
    src = osr.SpatialReference(); src.ImportFromEPSG(4326); src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference(); dst.SetFromUserInput("ESRI:54009")
    ct = osr.CoordinateTransformation(src, dst)
    pts = [(lon, lat) for lon in np.linspace(118.9, 120.9, 41) for lat in (-9.2, -10.4)]
    pts += [(lon, lat) for lat in np.linspace(-10.4, -9.2, 25) for lon in (118.9, 120.9)]
    xy = [ct.TransformPoint(lon, lat)[:2] for lon, lat in pts]
    xs, ys = [p[0] for p in xy], [p[1] for p in xy]
    return min(xs), min(ys), max(xs), max(ys)


def main() -> None:
    src = Path(sys.argv[1])
    inputs = [f"/vsizip/{src / (t + '.zip')}/{NAME.format(t)}.tif" for t in TILES]
    for i in inputs:
        ds = gdal.Open(i); b = ds.GetRasterBand(1)
        print(f"{Path(i).name}: {ds.RasterXSize} x {ds.RasterYSize}, origin {ds.GetGeoTransform()[:1] + ds.GetGeoTransform()[3:4]}, "
              f"cell {ds.GetGeoTransform()[1]}, {gdal.GetDataTypeName(b.DataType)}, nodata {b.GetNoDataValue()}")
    out = HERE / "sumba_ghsl_2025.tif"
    gdal.Warp(str(out), inputs, outputBounds=box_in_mollweide(), xRes=100, yRes=100, targetAlignedPixels=True,
              resampleAlg="near", creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"])
    ds = gdal.Open(str(out)); b = ds.GetRasterBand(1); a = b.ReadAsArray().astype("float64"); nd = b.GetNoDataValue()
    v = a[a != nd] if nd is not None else a.ravel()
    gt = ds.GetGeoTransform()
    # the values are the tiles' values: the same sum as the tiles over the same window
    print(f"{out.name}: {ds.RasterXSize} x {ds.RasterYSize}, cell {gt[1]} m, origin {gt[0]:.0f} {gt[3]:.0f}, "
          f"{gdal.GetDataTypeName(b.DataType)}, nodata {nd}, min {v.min():g}, max {v.max():g}, sum {v.sum():,.1f}, "
          f"cells over 0: {(v > 0).sum():,}; {out.stat().st_size / 1e6:.2f} MB, SHA-1 {hashlib.sha1(out.read_bytes()).hexdigest()}")
    print("origin on the 100 m grid:", gt[0] % 100 == 0 and gt[3] % 100 == 0)


if __name__ == "__main__":
    main()

"""Make the rasters of sample-data/: population, terrain, land cover on one grid, and the published travel times.

  python-qgis.bat sample-data/make_rasters.py <folder with the downloads>     (the Python of QGIS, for GDAL)

The downloads (2026-12-16, no account needed), under the names this script expects:
  worldpop_idn_2025.tif   WorldPop R2025A v1, Indonesia 2025, constrained, 100 m (3 arc seconds), people per cell,
      https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IDN/v1/100m/constrained/idn_pop_2025_CN_100m_R2025A_v1.tif
      (169,339,409 bytes; the copy used was downloaded on 2026-12-14 for basic-atlas, same address)
  Copernicus_DSM_COG_10_S10_00_E118_00_DEM.tif and the tiles S10 E119, S10 E120, S11 E119, S11 E120
      https://copernicus-dem-30m.s3.amazonaws.com/<name>/<name>.tif       (Copernicus DEM GLO-30; S11 E118 is sea)
  ESA_WorldCover_10m_2021_v200_S12E117_Map.tif and ..._S12E120_Map.tif
      https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/<name>.tif
  Motorized_Travel_Time_to_Healthcare.tif and Walking_Only_Travel_Time_To_Healthcare.tif, clipped by WCS from the
      Malaria Atlas Project (Weiss et al. 2020): https://data.malariaatlas.org/geoserver/Accessibility/wcs ,
      coverages Accessibility__202001_Global_Motorized_Travel_Time_to_Healthcare and
      Accessibility__202001_Global_Walking_Only_Travel_Time_To_Healthcare, subset Long(118.9,120.9) Lat(-10.4,-9.2)

Results, all EPSG:4326:
  sumba_population_2025.tif  WorldPop cut to the box 118.90 to 120.90 E, 10.40 to 9.20 S, values unchanged; its
                             grid (3 arc seconds) is the grid of the next two files
  sumba_dem.tif              Copernicus DEM, the mean of the 3 x 3 cells of 1 arc second in each cell of the grid
  sumba_landcover.tif        ESA WorldCover 2021, the most common class of the 30 x 30 cells of 10 m in each cell
  weiss2020_motorized.tif, weiss2020_walking.tif   the WCS clips as served (30 arc seconds, minutes, nodata -9999)
Inside Sumba every cell has a value. At sea the DEM is 0 (Copernicus gives 0 there, and the sea tile S11 E118 does
not exist), and the land cover is 0, no data, where WorldCover maps no open sea.
The DEM and land cover are put on the population grid so the three line up cell for cell; reprojecting to metres
is part of the chapters. Compressed with DEFLATE.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()
HERE = Path(__file__).resolve().parent
BOX = [118.90, -9.20, 120.90, -10.40]                             # ulx, uly, lrx, lry
DEM = ["S10_00_E118_00", "S10_00_E119_00", "S10_00_E120_00", "S11_00_E119_00", "S11_00_E120_00"]
WC = ["S12E117", "S12E120"]


def report(path: Path) -> None:
    ds = gdal.Open(str(path)); b = ds.GetRasterBand(1); a = b.ReadAsArray().astype("float64"); nd = b.GetNoDataValue()
    v = a[a != nd] if nd is not None else a.ravel()
    gt = ds.GetGeoTransform()
    print(f"{path.name}: {ds.RasterXSize} x {ds.RasterYSize}, cell {gt[1]:.10f} deg, origin {gt[0]:.6f} {gt[3]:.6f}, "
          f"{gdal.GetDataTypeName(b.DataType)}, nodata {nd}, min {v.min():g}, max {v.max():g}, sum {v.sum():,.1f}; "
          f"{path.stat().st_size / 1e6:.2f} MB, SHA-1 {hashlib.sha1(path.read_bytes()).hexdigest()}")


def main() -> None:
    src = Path(sys.argv[1])
    co = ["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"]
    pop = HERE / "sumba_population_2025.tif"
    gdal.Translate(str(pop), str(src / "worldpop_idn_2025.tif"), projWin=BOX, creationOptions=co)
    ref = gdal.Open(str(pop)); gt = ref.GetGeoTransform()
    bounds = [gt[0], gt[3] + gt[5] * ref.RasterYSize, gt[0] + gt[1] * ref.RasterXSize, gt[3]]
    grid = dict(outputBounds=bounds, width=ref.RasterXSize, height=ref.RasterYSize, dstSRS="EPSG:4326")

    tiles = [str(src / f"Copernicus_DSM_COG_10_{t}_DEM.tif") for t in DEM]
    gdal.Warp(str(HERE / "sumba_dem.tif"), tiles, resampleAlg="average", outputType=gdal.GDT_Float32,
              creationOptions=co, **grid)
    tiles = [str(src / f"ESA_WorldCover_10m_2021_v200_{t}_Map.tif") for t in WC]
    gdal.Warp(str(HERE / "sumba_landcover.tif"), tiles, resampleAlg="mode", outputType=gdal.GDT_Byte,
              creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES"], **grid)
    for name, out in (("Motorized_Travel_Time_to_Healthcare", "weiss2020_motorized.tif"),
                      ("Walking_Only_Travel_Time_To_Healthcare", "weiss2020_walking.tif")):
        gdal.Translate(str(HERE / out), str(src / f"{name}.tif"), creationOptions=co)

    for name in ("sumba_population_2025.tif", "sumba_dem.tif", "sumba_landcover.tif", "weiss2020_motorized.tif",
                 "weiss2020_walking.tif"):
        report(HERE / name)
    lc = gdal.Open(str(HERE / "sumba_landcover.tif")).ReadAsArray()
    classes, counts = np.unique(lc, return_counts=True)
    print("land cover classes (code: share of cells):", {int(c): f"{100 * n / lc.size:.1f}%" for c, n in zip(classes, counts)})


if __name__ == "__main__":
    main()

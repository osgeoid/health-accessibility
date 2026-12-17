# Licence of the tutorial text and figures

The code in this repository (the code cells of the chapters, `tools/`, `assets/*.lua` and the other
scripts) is under the Mozilla Public License 2.0 in [`LICENSE`](LICENSE).

The text of the chapters and pages, and the figures they contain, are under the
**Creative Commons Attribution 4.0 International licence (CC BY 4.0)**: you may share and adapt them for
any purpose, provided you give appropriate credit, link to the licence and say whether you made changes.

- Summary: <https://creativecommons.org/licenses/by/4.0/>
- Full legal text: <https://creativecommons.org/licenses/by/4.0/legalcode>

Suggested credit: "From *QGIS Intermediate: Health Accessibility* by Benny Istanto,
https://osgeo.id/health-accessibility/, CC BY 4.0."

The OSGeo Indonesia logo and emblem in `assets/brand/` and the fonts in `assets/fonts/` are not covered
by either licence: the fonts keep their own licences (the `OFL-*.txt` files next to them), and the logo
belongs to OSGeo Indonesia.

## Data in `sample-data/`

The data files keep the terms of their sources and are not covered by the two licences above.

`sumba_boundaries.gpkg` is made from the administrative boundaries of Badan Informasi Geospasial (BIG), release
2026-06-01, simplified to about 11 m as one coverage (ledger L1). It may be used for **non-commercial purposes
only**, with credit to BIG; this is the maintainer's understanding of BIG's terms, because the files carry no
written licence (ledger L2). The CC BY 4.0 licence of the text, which also allows commercial use, does not extend
to this file. Boundaries with the status "Batas Indikatif" are not a legal reference. For any other use, get the
data from BIG and ask BIG.

`sumba_osm.gpkg` is cut from OpenStreetMap as it was on 16 December 2026, fetched through the Overpass API
(ledger L8). © OpenStreetMap contributors; the data is under the Open Database License 1.0,
<https://www.openstreetmap.org/copyright> (ledger L9).

`puskesmas_kmk_2024.csv` is read from the list of registered puskesmas of Keputusan Menteri Kesehatan
HK.01.07/MENKES/1690/2024 (ledger L5), and `hospitals_sirs.csv` from the public hospital list of SIRS, Kementerian
Kesehatan (ledger L6). `bps_sumba.csv` copies figures from tables of BPS Provinsi Nusa Tenggara Timur (ledger L12).
No terms of use were found for these three sources (ledger L16); they are used here with credit, for teaching, and
are not covered by the CC BY 4.0 of this tutorial.

`sumba_dem.tif` is resampled from the Copernicus DEM GLO-30 (ledger L10, L11): produced using Copernicus WorldDEM-30
© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union
and ESA; all rights reserved.

`sumba_landcover.tif` is resampled from ESA WorldCover 2021 v200 (ledger L10, L11), CC BY 4.0: © ESA WorldCover
project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.

`sumba_population_2025.tif` is cut from WorldPop, Indonesia 2025, release R2025A (ledger L10, L11), CC BY 4.0,
DOI 10.5258/SOTON/WP00839.

`sumba_ghsl_2025.tif` is cut from GHS-POP R2023A, epoch 2025, 100 m (ledger L38, L39), values unchanged. © European
Union, 2023; reuse is authorised provided the source is acknowledged. Source: Schiavina, M., Freire, S., Carioli, A.,
MacManus, K. (2023): GHS-POP R2023A - GHS population grid multitemporal (1975-2030). European Commission, Joint
Research Centre (JRC), doi:10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE.

`weiss2020_motorized.tif` and `weiss2020_walking.tif` are cut from the travel time to health care of Weiss et al.
(2020), Malaria Atlas Project (ledger L14), under CC BY 4.0 as given in the Google Earth Engine catalogue (ledger
L15). Credit: Weiss, D.J. et al. (2020), Global maps of travel time to healthcare facilities, Nature Medicine 26,
1835-1838, doi:10.1038/s41591-020-1059-1.

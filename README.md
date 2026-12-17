# QGIS Intermediate: Health Accessibility

A tutorial by [OSGeo Indonesia](https://osgeo.id/): an intermediate course in QGIS, end to end, on one real question.
**Who on Sumba lives too far from a puskesmas or a hospital, in the dry season and in the rainy season, and where
would one more puskesmas help most?** The reader measures travel time on roads, on foot and both together, counts
the people beyond the limit, checks the result against an independent source, models where one more puskesmas helps
most and which loss hurts most, and ends with maps, an atlas and a package for decision makers. No plugins: only
what QGIS installs, including its GRASS tools.
Bahasa Indonesia: [README.id.md](README.id.md).

**Read it at [osgeo.id/health-accessibility](https://osgeo.id/health-accessibility/)**, in English or Bahasa
Indonesia.

**Both editions are complete**: 16 chapters in six parts, 45 minutes to 2.5 hours each, about 21 hours in all. The
Indonesian edition is translated from the English and is being reviewed. Each chapter starts where the one before ends:

| Part | | Chapter | Bahasa Indonesia |
|---|---|---|---|
| I. The question and the data | 1 | [The question and the project](en/01-question-and-project.qmd) | Pertanyaan dan proyeknya |
|  | 2 | [Health facilities](en/02-health-facilities.qmd) | Fasilitas kesehatan |
|  | 3 | [A road network that works](en/03-road-network.qmd) | Jaringan jalan yang bisa dipakai |
|  | 4 | [People, terrain and rivers](en/04-people-terrain-rivers.qmd) | Penduduk, medan, dan sungai |
| II. Distance and travel time | 5 | [Straight-line distance and catchments](en/05-straight-line-distance.qmd) | Jarak garis lurus dan wilayah layanan |
|  | 6 | [Travel on roads](en/06-travel-on-roads.qmd) | Perjalanan lewat jalan |
|  | 7 | [Every village to its nearest facility](en/07-nearest-facility.qmd) | Setiap desa ke fasilitas terdekatnya |
|  | 8 | [Walking off the road](en/08-walking-off-road.qmd) | Berjalan kaki di luar jalan |
|  | 9 | [Road and foot together, and the rainy season](en/09-road-and-foot.qmd) | Kendaraan dan jalan kaki sekaligus, serta musim hujan |
| III. Who is out of reach | 10 | [Who is out of reach](en/10-out-of-reach.qmd) | Siapa yang tidak terjangkau |
|  | 11 | [How sure are we](en/11-how-sure.qmd) | Seberapa yakin kita |
|  | 12 | [Checking against an independent source](en/12-independent-check.qmd) | Memeriksa dengan sumber independen |
| IV. Where to add one | 13 | [The chain as one model](en/13-model.qmd) | Rangkaian sebagai satu model |
|  | 14 | [Where one more puskesmas helps most](en/14-where-one-more.qmd) | Di mana satu puskesmas tambahan paling membantu |
| V. When one is lost | 15 | [When a facility is lost](en/15-facility-lost.qmd) | Ketika satu fasilitas hilang |
| VI. Telling it | 16 | [Maps and reports for decision makers](en/16-maps-and-reports.qmd) | Peta dan laporan untuk pengambil keputusan |

The tutorial is written in English first; the Indonesian edition is translated from it, with the names of the QGIS
interface left in English as they appear in the pictures.

## Who it is for

Anyone who knows the basics of QGIS and wants to answer a real question with it: staff of district health offices
(Dinas Kesehatan) and planning offices (Bappeda), students, analysts. New to QGIS? Start with
[QGIS Basics: Mapping a Kabupaten](https://osgeo.id/basic-atlas/).

## What it is, and is not

- **A course, not a health service plan.** The maps teach a method on open data; they are not an official
  assessment of health services on Sumba, and the rainy season and the losses of Part V are scenarios.
- **One question, one product.** Every chapter works on the same island and builds on the chapter before it.
- **Every chapter ends with a check**: a number the reader should get.
- **Every number has a source.** Every number in the text was measured by a script in QGIS 4.4.0 or cited to a
  primary source, and every picture was taken by a script in a fresh QGIS profile.
- **No plugins.** Only what QGIS installs, including its GRASS tools.

## Following the chapters

1. **Install [QGIS](https://qgis.org/) 4.4.** The chapters were made with QGIS 4.4.0 on Windows 11.
2. **Download this repository** (on GitHub: **Code > Download ZIP**). The data of the chapters is in `sample-data/`.
3. **Open the chapter pages** on the website, or the `.qmd` files in `en/`, and follow them in QGIS, in order: each
   chapter starts from the project `sumba.qgz` as the chapter before it saved it.
4. **Check each chapter's Checkpoint** before going on. If a number differs, the Troubleshooting table of the chapter
   lists the usual causes; otherwise, please open an issue.

## Where the numbers come from

Every number and fact in the chapters comes from a row of [`ledger.md`](ledger.md), published as the sources page of
the website. Each row says how a fact was measured, with which script and when, or where and when it was read.

## Repository layout

| Path | What it holds |
|---|---|
| `en/`, `id/` | the chapters and the home pages, in English and Bahasa Indonesia |
| `tutorial.yml` | chapter titles, summaries, parts and order in both languages; menus and chapter tables are built from it |
| `ledger.md` | the source ledger |
| `sample-data/` | the data of the chapters and the scripts that made and measured them (`fetch_overpass.py`, `make_*.py`, `check_sample.py`) |
| `qgis/` | the scripts behind the numbers and pictures: `check_chNN.py` measures what a chapter states (run with the Python of QGIS); `shoot.py` starts QGIS with a clean profile and runs `shots_chNN.py` in it to take the screenshots; `model_ch13.py` and `model_ch15.py` build the two models; `layout_ch16.py` builds the two print layouts; `rcost_by_hand.py` is the check of Chapter 8 |
| `figures/` | `hero.py`, which draws the image at the top of the home pages from `sample-data/`; `annotate.py`, which puts numbered marks on some of the screenshots that `qgis/shoot.py` writes to `figures/raw/` and writes them to `en/images/` and `id/images/`; the notes of each screenshot run, `figures/raw/chNN-checks.txt` |
| `tools/` | the site tools (`site.py`, `prepare.py`, `check_site.py`, `check_size.py`), and `translations.py` |
| `.github/workflows/` | `publish.yml`, which renders the chapters and publishes the site |
| `_quarto.yml`, `index.qmd`, `assets/` | the website, in the structure and style of [osgeo.id](https://osgeo.id/) |

To build the website yourself: `python tools/site.py render` (Quarto 1.11 or later and Python with `pyyaml`; add
`--outside <folder>` when the repository sits in a cloud-synced folder), or `python tools/site.py preview` while
writing. It must end with `check_site: ok`.

## Contributing

Corrections and translations are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Questions and corrections:
[issues](https://github.com/osgeoid/health-accessibility/issues).

## Licence and citation

Code under the [Mozilla Public License 2.0](LICENSE); text and figures under [CC BY 4.0](LICENSE-CONTENT.md). The
data keep their own terms, listed on the home page and the sources page. To cite the tutorial, use
[CITATION.cff](CITATION.cff) ("Cite this repository" on GitHub).

Maintained by Benny Istanto for OSGeo Indonesia.

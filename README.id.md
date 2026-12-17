# QGIS Menengah: Aksesibilitas Kesehatan

Tutorial dari [OSGeo Indonesia](https://osgeo.id/): kursus QGIS tingkat menengah, dari awal sampai akhir, tentang
satu pertanyaan nyata. **Siapa di Sumba yang tinggal terlalu jauh dari puskesmas atau rumah sakit, pada musim
kemarau dan musim hujan, dan di mana satu puskesmas tambahan paling membantu?** Pembaca mengukur waktu tempuh lewat
jalan, dengan berjalan kaki, dan gabungan keduanya, menghitung penduduk yang berada di luar batas waktu, memeriksa
hasilnya dengan sumber independen, memodelkan di mana satu puskesmas tambahan paling membantu dan kehilangan mana yang
paling merugikan, dan mengakhirinya dengan peta, atlas, dan paket untuk pengambil keputusan. Tanpa plugin: hanya yang
dipasang oleh QGIS, termasuk tool GRASS-nya.
English: [README.md](README.md).

**Baca di [osgeo.id/health-accessibility](https://osgeo.id/health-accessibility/)**, dalam bahasa Inggris atau
bahasa Indonesia.

**Kedua edisi sudah lengkap**: 16 bab dalam enam bagian, 45 menit sampai 2,5 jam per bab, sekitar 21 jam seluruhnya.
Edisi bahasa Indonesia diterjemahkan dari edisi bahasa Inggris dan sedang ditinjau. Setiap bab dimulai dari tempat bab
sebelumnya berakhir:

| Bagian | | Bab | English |
|---|---|---|---|
| I. Pertanyaan dan data | 1 | Pertanyaan dan proyeknya | [The question and the project](en/01-question-and-project.qmd) |
|  | 2 | Fasilitas kesehatan | [Health facilities](en/02-health-facilities.qmd) |
|  | 3 | Jaringan jalan yang bisa dipakai | [A road network that works](en/03-road-network.qmd) |
|  | 4 | Penduduk, medan, dan sungai | [People, terrain and rivers](en/04-people-terrain-rivers.qmd) |
| II. Jarak dan waktu tempuh | 5 | Jarak garis lurus dan wilayah layanan | [Straight-line distance and catchments](en/05-straight-line-distance.qmd) |
|  | 6 | Perjalanan lewat jalan | [Travel on roads](en/06-travel-on-roads.qmd) |
|  | 7 | Setiap desa ke fasilitas terdekatnya | [Every village to its nearest facility](en/07-nearest-facility.qmd) |
|  | 8 | Berjalan kaki di luar jalan | [Walking off the road](en/08-walking-off-road.qmd) |
|  | 9 | Kendaraan dan jalan kaki sekaligus, serta musim hujan | [Road and foot together, and the rainy season](en/09-road-and-foot.qmd) |
| III. Siapa yang tidak terjangkau | 10 | Siapa yang tidak terjangkau | [Who is out of reach](en/10-out-of-reach.qmd) |
|  | 11 | Seberapa yakin kita | [How sure are we](en/11-how-sure.qmd) |
|  | 12 | Memeriksa dengan sumber independen | [Checking against an independent source](en/12-independent-check.qmd) |
| IV. Di mana menambah satu | 13 | Rangkaian sebagai satu model | [The chain as one model](en/13-model.qmd) |
|  | 14 | Di mana satu puskesmas tambahan paling membantu | [Where one more puskesmas helps most](en/14-where-one-more.qmd) |
| V. Ketika satu hilang | 15 | Ketika satu fasilitas hilang | [When a facility is lost](en/15-facility-lost.qmd) |
| VI. Menyampaikannya | 16 | Peta dan laporan untuk pengambil keputusan | [Maps and reports for decision makers](en/16-maps-and-reports.qmd) |

Tutorial ini ditulis dalam bahasa Inggris lebih dahulu; edisi bahasa Indonesia diterjemahkan darinya, dengan nama
antarmuka QGIS tetap dalam bahasa Inggris seperti yang tampak di gambar.

## Untuk siapa

Siapa saja yang sudah mengenal dasar-dasar QGIS dan ingin menjawab pertanyaan nyata dengannya: staf Dinas Kesehatan
dan Bappeda kabupaten, mahasiswa, analis. Baru mengenal QGIS? Mulailah dengan
[Dasar QGIS: Memetakan Kabupaten](https://osgeo.id/basic-atlas/id/).

## Cakupan dan batasan

- **Kursus, bukan rencana layanan kesehatan.** Peta-petanya mengajarkan sebuah metode dengan data terbuka; peta itu
  bukan kajian resmi layanan kesehatan di Sumba, dan musim hujan serta kehilangan fasilitas di Bagian V adalah
  skenario.
- **Satu pertanyaan, satu produk.** Setiap bab mengerjakan pulau yang sama dan dibangun di atas bab sebelumnya.
- **Setiap bab diakhiri pemeriksaan**: sebuah angka yang seharusnya didapat pembaca.
- **Setiap angka ada sumbernya.** Setiap angka dalam teks diukur dengan skrip di QGIS 4.4.0 atau dikutip dari sumber
  primer, dan setiap gambar diambil oleh skrip di profil QGIS yang baru.
- **Tanpa plugin.** Hanya yang dipasang oleh QGIS, termasuk tool GRASS-nya.

## Mengikuti bab-babnya

1. **Pasang [QGIS](https://qgis.org/) 4.4.** Bab-bab ini dibuat dengan QGIS 4.4.0 di Windows 11.
2. **Unduh repositori ini** (di GitHub: **Code > Download ZIP**). Data bab-babnya ada di `sample-data/`.
3. **Buka halaman bab** di situs web, atau file `.qmd` di `id/` atau `en/`, dan ikuti di QGIS secara berurutan: setiap bab
   dimulai dari proyek `sumba.qgz` seperti yang disimpan bab sebelumnya.
4. **Periksa Checkpoint setiap bab** sebelum lanjut. Jika sebuah angka berbeda, tabel Pemecahan masalah di bab itu
   memuat penyebab yang biasa; jika tidak membantu, silakan buka issue.

## Asal angka

Setiap angka dan fakta dalam bab berasal dari satu baris di [`ledger.md`](ledger.md), yang diterbitkan sebagai
halaman sumber di situs web. Setiap baris menjelaskan bagaimana sebuah fakta diukur, dengan skrip apa dan kapan, atau
di mana dan kapan sumbernya dibaca.

## Isi repositori

| Lokasi | Isinya |
|---|---|
| `en/`, `id/` | bab-bab dan halaman beranda, dalam bahasa Inggris dan bahasa Indonesia |
| `tutorial.yml` | judul, ringkasan, bagian, dan urutan bab dalam kedua bahasa; menu dan tabel bab dibangun darinya |
| `ledger.md` | ledger sumber |
| `sample-data/` | data bab-bab ini dan skrip yang membuat dan mengukurnya (`fetch_overpass.py`, `make_*.py`, `check_sample.py`) |
| `qgis/` | skrip di balik angka dan gambar: `check_chNN.py` mengukur apa yang dinyatakan sebuah bab (dijalankan dengan Python dari QGIS); `shoot.py` menjalankan QGIS dengan profil bersih dan menjalankan `shots_chNN.py` di dalamnya untuk mengambil tangkapan layar; `model_ch13.py` dan `model_ch15.py` membangun kedua model; `layout_ch16.py` membangun kedua layout cetak; `rcost_by_hand.py` adalah pemeriksaan Bab 8 |
| `figures/` | `hero.py`, yang menggambar citra di bagian atas halaman beranda dari `sample-data/`; `annotate.py`, yang memberi tanda bernomor pada sebagian tangkapan layar yang ditulis `qgis/shoot.py` ke `figures/raw/` dan menulisnya ke `en/images/` dan `id/images/`; catatan setiap pengambilan tangkapan layar, `figures/raw/chNN-checks.txt` |
| `tools/` | skrip situs (`site.py`, `prepare.py`, `check_site.py`, `check_size.py`), dan `translations.py` |
| `.github/workflows/` | `publish.yml`, yang merender bab-bab dan menerbitkan situs |
| `_quarto.yml`, `index.qmd`, `assets/` | situs web, dengan struktur dan gaya [osgeo.id](https://osgeo.id/) |

Untuk membangun situs sendiri: `python tools/site.py render` (Quarto 1.11 atau lebih baru dan Python dengan `pyyaml`;
tambahkan `--outside <folder>` jika repositori berada di folder yang disinkronkan ke cloud), atau
`python tools/site.py preview` selama menulis. Hasilnya harus diakhiri dengan `check_site: ok`.

## Berkontribusi

Koreksi dan terjemahan sangat diterima: lihat [CONTRIBUTING.id.md](CONTRIBUTING.id.md). Pertanyaan dan koreksi:
[issues](https://github.com/osgeoid/health-accessibility/issues).

## Lisensi dan sitasi

Kode berlisensi [Mozilla Public License 2.0](LICENSE); teks dan gambar berlisensi [CC BY 4.0](LICENSE-CONTENT.md).
Data mengikuti ketentuannya masing-masing, yang tercantum di halaman beranda dan halaman sumber. Untuk mengutip
tutorial ini, gunakan [CITATION.cff](CITATION.cff) ("Cite this repository" di GitHub).

Dikelola oleh Benny Istanto untuk OSGeo Indonesia.

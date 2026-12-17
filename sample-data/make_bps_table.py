"""Make sample-data/bps_sumba.csv: BPS figures for the four Sumba kabupaten, for the checks of the chapters.

  python sample-data/make_bps_table.py <folder with the saved table pages>

The pages are tables of BPS Provinsi Nusa Tenggara Timur, saved from the browser or with curl on 2026-12-16 under
the names below. The numbers sit inside each page as data for the table; this script reads them from there, so no
number is typed by hand. One row per kabupaten and variable, values as BPS gives them, as text with its decimal comma ("-" where BPS shows no value).

  pend_2025.html   population, growth, density, sex ratio, 2025
      https://ntt.bps.go.id/id/statistics-table/3/V1ZSbFRUY3lTbFpEYTNsVWNGcDZjek53YkhsNFFUMDkjMw==/x.html?year=2025
  luas_2025.html   area and islands, 2025
      https://ntt.bps.go.id/id/statistics-table/3/VUZwV01tSlpPVlpsWlRKbmMxcFhhSGhEVjFoUFFUMDkjMw==/x.html?year=2025
  kec_2025.html    number of kecamatan, 2025
      https://ntt.bps.go.id/id/statistics-table/3/S3pkSVdHdG1iVU50TXlzdlNYY3pZVzFVV1haVlFUMDkjMw==/x.html?year=2025
  desa_2025.html   number of desa and kelurahan, 2025
      https://ntt.bps.go.id/id/statistics-table/3/YkVWWFUyNTJTVTloVGpCeFdFVTNaMk5wUzFaUFFUMDkjMw==/x.html?year=2025
  hf_2025.html     hospitals, puskesmas, clinics, posyandu, 2025 (Dinas Kesehatan NTT)
      https://ntt.bps.go.id/id/statistics-table/3/YmlzemNGUkNVblZLVVhOblREWnZXbkEzWld0eVVUMDkjMw==/x.html?year=2025
  sarkes_2024.html desa and kelurahan that have each kind of health facility, 2024 (Podes)
      https://ntt.bps.go.id/id/statistics-table/3/TXpoNlpEWjNWWGczYnpSdFVVVnRSa1pPWlVwWmR6MDkjMw==/x.html?year=2024
  umur_2023.html   population by age group, 2023 (projection)
      https://ntt.bps.go.id/id/statistics-table/2/OTI3IzI=/jumlah-penduduk-menurut-kelompok-umur-dan-kabupaten-kota-jiwa.html
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "bps_sumba.csv"
KAB = {"Sumba Barat": "5301", "Sumba Timur": "5302", "Sumba Tengah": "5316", "Sumba Barat Daya": "5317"}
PAGES = {
    "pend_2025.html": "https://ntt.bps.go.id/id/statistics-table/3/V1ZSbFRUY3lTbFpEYTNsVWNGcDZjek53YkhsNFFUMDkjMw==/x.html?year=2025",
    "luas_2025.html": "https://ntt.bps.go.id/id/statistics-table/3/VUZwV01tSlpPVlpsWlRKbmMxcFhhSGhEVjFoUFFUMDkjMw==/x.html?year=2025",
    "kec_2025.html": "https://ntt.bps.go.id/id/statistics-table/3/S3pkSVdHdG1iVU50TXlzdlNYY3pZVzFVV1haVlFUMDkjMw==/x.html?year=2025",
    "desa_2025.html": "https://ntt.bps.go.id/id/statistics-table/3/YkVWWFUyNTJTVTloVGpCeFdFVTNaMk5wUzFaUFFUMDkjMw==/x.html?year=2025",
    "hf_2025.html": "https://ntt.bps.go.id/id/statistics-table/3/YmlzemNGUkNVblZLVVhOblREWnZXbkEzWld0eVVUMDkjMw==/x.html?year=2025",
    "sarkes_2024.html": "https://ntt.bps.go.id/id/statistics-table/3/TXpoNlpEWjNWWGczYnpSdFVVVnRSa1pPWlVwWmR6MDkjMw==/x.html?year=2024",
    "umur_2023.html": "https://ntt.bps.go.id/id/statistics-table/2/OTI3IzI=/jumlah-penduduk-menurut-kelompok-umur-dan-kabupaten-kota-jiwa.html",
}


def text(page: Path) -> str:
    return page.read_text(encoding="utf-8", errors="ignore").replace('\\"', '"').replace("\\\\", "\\")


def dynamic(u: str):
    """Tables of the form statistics-table/3: rows with label, kode_wilayah and variables."""
    title = re.search(r'"judul_tabel":"([^"]+)"', u).group(1)
    title = re.sub(r"\\u0026lt;/?sup\\u0026gt;\d?", "", title)
    year = re.search(r"(\d{4})\s*$", title).group(1)
    names = dict(re.findall(r'"([a-z0-9]{8,24})":\{"nama_variabel":"([^"]+)"', u))
    for m in re.finditer(r'\{"label":"([^"]+)","label_raw":"[^"]*","satuan":[^,]*,"kode_wilayah":(\d+),"variables":(\{.*?\}\}\})', u):
        if m.group(1) in KAB:
            for key, v in json.loads(m.group(3)[:-1]).items():          # the last brace closes the row
                yield title, year, m.group(1), names.get(key, key), v.get("value_raw") or "-"


def static(u: str):
    """Tables of the form statistics-table/2: lists of rows, columns, years and a datacontent map."""
    get = lambda k: json.loads(re.search(r'"%s":(\[.*?\])' % k, u).group(1))
    var, rows, cols, years, sub = get("var")[0], get("vervar"), get("turvar"), get("tahun"), get("turtahun")
    data = json.loads(re.search(r'"datacontent":(\{.*?\})', u).group(1))
    for r in rows:
        if r["label"] in KAB:
            for c in cols:
                for y in years:
                    key = f"{r['val']}{var['val']}{c['val']}{y['val']}{sub[0]['val']}"
                    yield (f"{var['label']} ({var['unit']}; {var['note']})", y["label"], r["label"],
                           f"Kelompok umur {c['label']}", str(data.get(key, "")))


def main() -> None:
    folder = Path(sys.argv[1]); out = []
    for name, url in PAGES.items():
        u = text(folder / name)
        rows = list(static(u) if "/statistics-table/2/" in url else dynamic(u))
        print(f"{name}: {len(rows)} values")
        out += [{"tabel": t, "tahun": y, "kab_bps": KAB[k], "kabupaten": k, "variabel": v, "nilai": x, "url": url}
                for t, y, k, v, x in rows]
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"{OUT.name}: {len(out)} rows, {OUT.stat().st_size} bytes, SHA-1 {hashlib.sha1(OUT.read_bytes()).hexdigest()}")
    for r in out:
        if re.search(r"Jumlah Penduduk$|Luas Wilayah$|Kecamatan|Jumlah Desa|Puskesmas|Rumah Sakit Umum$|umur 0-4|umur TOTAL", r["variabel"]):
            print(f"  {r['kabupaten']:17s} {r['tahun']} {r['variabel'][:60]:60s} {r['nilai']}")


if __name__ == "__main__":
    main()

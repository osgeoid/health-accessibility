"""Make sample-data/puskesmas_kmk_2024.csv: the 60 puskesmas of the four Sumba kabupaten, from the Kemenkes decree.

  python sample-data/make_puskesmas.py <kmk1690_2024.pdf>

Source: Keputusan Menteri Kesehatan HK.01.07/MENKES/1690/2024 tentang Puskesmas Teregistrasi Semester I Tahun 2024,
page https://kemkes.go.id/id/data-puskesmas-teregistrasi-semester-i-tahun-2024 , PDF
https://kemkes.go.id/app_asset/file_content_download/1732157570673ea0828311d8.00594061.pdf (3.3 MB, no login,
downloaded 2026-12-16). The list has no coordinates.

The rows are read from the PDF's table with pdfplumber. Kemenkes puskesmas codes use the Kemendagri numbering of
kabupaten (5311 Sumba Timur, 5312 Sumba Barat, 5317 Sumba Tengah, 5318 Sumba Barat Daya), not the BPS codes. The
PDF carries a watermark whose letters land in some cells ("A\nSumba Timur"); a lone capital letter on its own line
is removed. Text is otherwise kept as printed.
"""
import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

import pdfplumber

OUT = Path(__file__).resolve().parent / "puskesmas_kmk_2024.csv"
COLUMNS = ["kode", "nama", "alamat", "kecamatan", "kabupaten", "provinsi", "kemampuan_pelayanan", "karakteristik_wilayah"]
CODE = re.compile(r"^53(11|12|17|18)0200\d{3}$")


def clean(cell: str | None) -> str:
    lines = [x.strip() for x in (cell or "").split("\n")]
    lines = [x for x in lines if not re.fullmatch(r"[A-Z]", x)]          # watermark letters
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def main() -> None:
    rows = []
    with pdfplumber.open(sys.argv[1]) as pdf:
        for page in pdf.pages:
            if not re.search(r"53(11|12|17|18)0200\d{3}", page.extract_text() or ""):
                continue
            for table in page.extract_tables():
                for r in table:
                    r = [clean(c) for c in r]
                    if len(r) >= 9 and CODE.match(r[1]):
                        rows.append(dict(zip(COLUMNS, r[1:9])))
    rows.sort(key=lambda r: r["kode"])
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"{OUT.name}: {len(rows)} rows, {OUT.stat().st_size} bytes, SHA-1 {hashlib.sha1(OUT.read_bytes()).hexdigest()}")
    print("per kabupaten:", dict(Counter(r["kabupaten"] for r in rows)))
    print("kemampuan:", dict(Counter((r["kabupaten"], r["kemampuan_pelayanan"]) for r in rows)))
    print("karakteristik:", dict(Counter(r["karakteristik_wilayah"] for r in rows)))
    print("distinct kecamatan per kabupaten:",
          {k: len({r["kecamatan"] for r in rows if r["kabupaten"] == k}) for k in sorted({r["kabupaten"] for r in rows})})


if __name__ == "__main__":
    main()

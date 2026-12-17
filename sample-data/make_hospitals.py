"""Make sample-data/hospitals_sirs.csv: the hospitals of the four Sumba kabupaten in the Kemenkes hospital registry.

  python sample-data/make_hospitals.py <rs_all.json>

Source: SIRS (Sistem Informasi Rumah Sakit) of Kemenkes, front office, the list of all hospitals with coordinates:
  https://sirs.kemkes.go.id/fo/home/list_prop_noncovid?id=0      (JSON, no login; saved 2026-12-16)
The JSON has `provinsi` (counts per province) and `rs`, one record per hospital with nama, alamat, telepon, kelas,
jenis, koordinat [lat, lon] and kode. The first four digits of kode are the BPS kabupaten code (5301
Sumba Barat, 5302 Sumba Timur, 5316 Sumba Tengah, 5317 Sumba Barat Daya). The telephone is left out. Coordinates
are kept exactly as SIRS gives them, mistakes included: checking them is part of Chapter 2.
"""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent / "hospitals_sirs.csv"
KAB = {"5301": "Sumba Barat", "5302": "Sumba Timur", "5316": "Sumba Tengah", "5317": "Sumba Barat Daya"}


def main() -> None:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(f"SIRS: {len(data['rs'])} hospital records; province counts sum to {sum(int(p['jumlah']) for p in data['provinsi'])}")
    rows = [{"kode": r["kode"], "nama": r["nama"].strip(), "alamat": " ".join(r["alamat"].split()), "kelas": r["kelas"],
             "jenis": r["jenis"], "kabupaten_kode": r["kode"][:4], "kabupaten": KAB[r["kode"][:4]],
             "lat": r["koordinat"][0], "lon": r["koordinat"][1]}
            for r in data["rs"] if r["kode"][:4] in KAB]
    rows.sort(key=lambda r: r["kode"])
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{OUT.name}: {len(rows)} rows, {OUT.stat().st_size} bytes, SHA-1 {hashlib.sha1(OUT.read_bytes()).hexdigest()}")
    print("per kabupaten:", dict(Counter(r["kabupaten"] for r in rows)))
    for r in rows:
        print(f"  {r['kode']} {r['nama']:40s} {r['kelas']:10s} {r['lat']:.5f} {r['lon']:.5f}")


if __name__ == "__main__":
    main()

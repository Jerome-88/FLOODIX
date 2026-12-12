"""Isi peta dengan laporan contoh (untuk demo), atau hapus semuanya.

Foto: frame uji dataset banjir Parepare (contoh/demo/, tidak dipakai saat training model fold 2) yang
dianalisis dengan model yang sama seperti /api/predict, jadi persentase dan overlay adalah hasil model
sungguhan. Lokasinya titik rawan genangan di Jakarta (koordinat dari indeks OpenStreetMap proyek ini);
fotonya bukan dari lokasi tersebut. Semua laporan contoh ditandai is_demo dan tampil berlabel "Contoh".

Pakai (dari folder backend, server boleh sedang jalan):
    .venv\\Scripts\\python.exe seed_demo.py          # hapus contoh lama lalu isi ulang (waktu laporan disegarkan)
    .venv\\Scripts\\python.exe seed_demo.py --hapus  # hapus semua laporan contoh
"""
import argparse
import shutil
import sqlite3
import time
import uuid
from contextlib import closing

import cv2

from app import DB_PATH, HERE, MEDIA_DIR, MODEL_NAME, SPECS, encode_photo_jpg, init_db, make_overlay_png
from predict import FloodPredictor

DEMO_DIR = HERE / "contoh" / "demo"

# (foto, nama lokasi, lintang, bujur, berapa jam lalu)
DEMO = [
    ("2022111801_287.jpg", "Kampung Melayu, Jatinegara", -6.22464, 106.86691, 0.4),
    ("2023033001_107.jpg", "Bidara Cina, Jatinegara", -6.22976, 106.86723, 1.1),
    ("2022111806_086.jpg", "Jalan Kemang Raya, Mampang", -6.25550, 106.81315, 1.8),
    ("2022111801_090.jpg", "Jalan Kyai Tapa, Grogol", -6.16657, 106.79417, 2.6),
    ("2023020102_064.jpg", "Cipinang Melayu, Makasar", -6.24834, 106.90377, 3.3),
    ("2022111802_003.jpg", "Jalan Panjang, Kebon Jeruk", -6.21829, 106.77128, 4.2),
    ("2022111802_048.jpg", "Jalan Kebon Jeruk Raya", -6.19789, 106.77641, 5.0),
    ("2023020106_150.jpg", "Jalan Tomang Raya, Grogol Petamburan", -6.17611, 106.80157, 6.5),
    ("2023033003_091.jpg", "Jalan Pluit Barat, Penjaringan", -6.12517, 106.78638, 8.0),
    ("2022111806_176.jpg", "Jalan Palmerah Barat, Palmerah", -6.20793, 106.78824, 10.0),
    ("2023033001_034.jpg", "Jalan Kemanggisan, Palmerah", -6.18594, 106.78852, 12.5),
]


def remove_demo(db):
    ids = [r[0] for r in db.execute("SELECT id FROM reports WHERE is_demo = 1")]
    with db:
        db.execute("DELETE FROM reports WHERE is_demo = 1")
    for rid in ids:
        shutil.rmtree(MEDIA_DIR / rid, ignore_errors=True)
    return len(ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hapus", action="store_true", help="hapus semua laporan contoh saja")
    args = ap.parse_args()

    init_db()
    with closing(sqlite3.connect(DB_PATH)) as db:
        print(f"{remove_demo(db)} laporan contoh lama dihapus")
        if args.hapus:
            return

        fp = FloodPredictor(HERE / SPECS[MODEL_NAME])
        now = time.time()
        for name, place, lat, lon, hours_ago in DEMO:
            bgr = cv2.imread(str(DEMO_DIR / name), cv2.IMREAD_COLOR)
            if bgr is None:
                print(f"lewati {name}: file tidak ada")
                continue
            img = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            out = fp.predict(img, with_attention=False)
            pct = round(out["flood_percent"], 2)
            if pct <= 0:
                print(f"lewati {name}: tidak ada genangan terdeteksi")
                continue
            rid = uuid.uuid4().hex
            (MEDIA_DIR / rid).mkdir(parents=True)
            (MEDIA_DIR / rid / "photo.jpg").write_bytes(encode_photo_jpg(img))
            (MEDIA_DIR / rid / "overlay.png").write_bytes(make_overlay_png(img, out["mask"]))
            with db:
                db.execute("INSERT INTO reports (id, analysis_id, latitude, longitude, flood_percentage, created_at, "
                           "place_name, is_demo) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                           (rid, f"demo-{rid}", lat, lon, pct, now - hours_ago * 3600, place))
            print(f"{place:40s} {pct:5.1f}%  ({name})")
    print("selesai")


if __name__ == "__main__":
    main()

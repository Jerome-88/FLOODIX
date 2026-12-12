# Floodix Backend API

Floodix memakai **FastAPI dan PyTorch** untuk menjalankan segmentasi genangan dengan checkpoint **DINOv2 M4**. Detail model dan preprocessing ada di [README_model.md](README_model.md).

## Jalankan backend lokal

Dari folder `backend`, pasang dependensi dan cek hasil checkpoint terhadap foto referensi.

```cmd
python -m pip install -r requirements.txt
python predict.py --model m4 --cek
```

Setelah pengecekan menampilkan `SEMUA OK`, jalankan API.

```cmd
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000/health` untuk cek apakah model sudah dimuat, atau `http://127.0.0.1:8000/docs` untuk mencoba API lewat browser.

## Endpoint analisis

`POST /api/predict` menerima satu file di field `photo` melalui `multipart/form-data`. Batas unggahan adalah **10 MiB**.

| Field respons | Isi |
| --- | --- |
| `overlay_data_url` | Foto dengan area genangan disorot, sebagai PNG data URL. |
| `flood_percentage` | Persentase area foto yang diprediksi tergenang, dari 0 sampai 100. |
| `is_low_light` | Boolean yang menandai kondisi foto gelap. |

Respons juga berisi metadata model, tingkat keyakinan, kecerahan, peringatan, dan waktu inferensi. File yang gagal didekode menghasilkan `400`. File yang melebihi batas menghasilkan `413`.

### Tes API lokal

Biarkan Uvicorn berjalan. Buka CMD lain di folder `backend`, lalu jalankan:

```cmd
python -m pip install requests
python cek_api.py
```

Skrip mengirim foto referensi ke API, membandingkan persentase genangan dengan toleransi **0,5 poin persentase**, dan memeriksa status kondisi gelap. Pastikan ringkasannya menampilkan `SEMUA OK`.

## Sambungkan frontend lokal

Biarkan API berjalan di port `8000`, lalu dari folder utama repo jalankan `npm run dev`. Vite meneruskan request `/api` ke `http://127.0.0.1:8000`. Frontend memakai backend secara default; mode simulasi hanya aktif dengan `VITE_USE_DEMO=true`.

## Endpoint laporan

- `POST /api/predict` juga mengembalikan `analysis_id`. Foto dan overlay disimpan sementara selama 1 jam.
- `POST /api/reports` menerima `analysis_id`, `latitude`, `longitude`, dan `place_name` (opsional, maksimal 120 karakter). Laporan ditolak kalau koordinat tidak valid (`400`), tidak ada genangan terdeteksi (`400`), atau analisis tidak ditemukan atau kedaluwarsa (`404`). Pengiriman ulang dengan `analysis_id` yang sama mengembalikan laporan yang sudah ada.
- `GET /api/reports` mengembalikan maksimal 500 laporan terbaru, dengan `Cache-Control: no-store`.
- `GET /api/media/{id}/photo.jpg` dan `overlay.png` menyajikan foto laporan. Foto disimpan ulang sebagai JPEG sehingga metadata EXIF, termasuk lokasi GPS, terbuang.

Contoh objek laporan:

```json
{
  "id": "9f3c...",
  "latitude": -6.20201,
  "longitude": 106.78113,
  "flood_percentage": 35.2,
  "photo_url": "/api/media/9f3c.../photo.jpg",
  "overlay_url": "/api/media/9f3c.../overlay.png",
  "created_at": 1797066890.2,
  "place_name": "Jalan Kebon Jeruk Raya, Kebon Jeruk",
  "is_demo": false
}
```

Laporan dan media tersimpan di `backend/data/` (SQLite `floodix.db` dan folder `media/`). Kolom `place_name` dan `is_demo` ditambahkan otomatis ke database lama saat server mulai.

## Data contoh

`seed_demo.py` mengisi 11 laporan contoh (`is_demo: true`) dari foto di `contoh/demo/`, dianalisis dengan model yang sama seperti `/api/predict`. Jalankan ulang untuk menyegarkan waktunya, atau pakai `--hapus` untuk menghapus semuanya. Server boleh sedang berjalan.

## Pencarian lokasi

Frontend memakai [indeks OpenStreetMap lokal](../src/data/README.md) untuk mencari wilayah, jalan, dan tempat di Jakarta. Pengguna bisa mengetuk peta untuk menentukan titik kejadian yang lebih spesifik.

Jika perlu cakupan lebih luas, backend bisa menambahkan `GET /api/geocode` sebagai proxy ke penyedia yang kompatibel dengan [Photon](https://github.com/komoot/photon/blob/master/docs/api-v1.md). Teruskan parameter `q`, `lat`, `lon`, `countrycode`, dan `limit`. Batasi `q` hingga 160 karakter dan hasil hingga enam. Kembalikan GeoJSON `FeatureCollection` dengan koordinat `[longitude, latitude]`. Jika penyedia gagal, kembalikan `503` agar frontend bisa memakai indeks lokal. Aktifkan proxy dari frontend dengan `VITE_GEOCODER_URL=/api/geocode`.

## CORS untuk deployment

Secara default, API mengizinkan origin `http://localhost:5173`. Jika frontend dan backend dihosting terpisah, isi `CORS_ORIGINS` di backend dengan origin frontend, misalnya `https://nama-aplikasi.vercel.app`. Gunakan origin tanpa path.

Di server, arahkan `FLOODIX_DATA_DIR` ke penyimpanan yang tidak terhapus saat deploy ulang. Di sana laporan dan fotonya disimpan.
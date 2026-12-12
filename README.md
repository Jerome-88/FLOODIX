# Floodix

Floodix adalah aplikasi web untuk mendeteksi area genangan pada foto. Unggah foto JPEG, PNG, atau WebP hingga 10 MB, lalu pilih lokasi kejadian di peta atau cari nama lokasi di Jakarta. Analisis berjalan otomatis setelah foto dan lokasi dipilih. Hasilnya berupa foto dengan area genangan disorot dan persentase area foto yang tergenang. Hasil itu bisa ditandai sebagai laporan, lalu tampil di **Peta genangan** untuk semua pengguna.

Antarmuka memakai React dan Vite. Peta memakai React Leaflet dan OpenStreetMap. Backend memakai FastAPI dan PyTorch dengan model DINOv2 M4.

## Jalankan di Windows

Siapkan Node.js 22.12 atau lebih baru dan Python 3.13. Kalau belum punya salinan kode, jalankan dari CMD:

```cmd
git clone https://github.com/Vinn673/Floodix.git
cd Floodix
```

Dari folder proyek, jalankan backend di CMD pertama:

```cmd
cd backend
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Cek `http://127.0.0.1:8000/health`. Model siap saat respons menampilkan `"loaded": true`.

Buka CMD kedua dari folder utama proyek dan jalankan frontend:

```cmd
npm ci
npm run dev
```

Buka alamat yang ditampilkan Vite, biasanya `http://localhost:5173`. Klik **Pilih foto** atau tarik foto ke area unggah, lalu pilih lokasi. Vite meneruskan permintaan analisis ke backend di port `8000`.

Halaman peta bisa dibuka langsung lewat `http://localhost:5173/#peta`.

## Laporan dan peta genangan

Setelah analisis, tombol **Tandai genangan** menyimpan foto, overlay, lokasi, dan nama tempat di backend. Peta memperbarui laporan setiap 5 detik, jadi laporan dari HP langsung terlihat di laptop. Warna titik menunjukkan luas genangan di foto: kecil (di bawah 5%), sedang (5 sampai 25%), dan luas (25% ke atas). Angka ini adalah luas area foto yang tergenang, bukan kedalaman air.

Titik yang dipilih dengan mengetuk peta otomatis diberi nama jalan dan daerah terdekat dari indeks OpenStreetMap Jakarta.

### Data contoh untuk demo

Supaya peta tidak kosong saat presentasi, isi 11 laporan contoh dari folder `backend`:

```cmd
.venv\Scripts\python.exe seed_demo.py
```

Fotonya adalah frame uji dataset banjir Parepare (`backend/contoh/demo/`) yang dianalisis dengan model yang sama seperti aplikasi, lalu ditempatkan di titik rawan genangan Jakarta. Semua laporan contoh berlabel **Contoh** di aplikasi. Menjalankan ulang perintah di atas menyegarkan waktu laporannya. Untuk menghapus semua laporan contoh:

```cmd
.venv\Scripts\python.exe seed_demo.py --hapus
```

### Mode simulasi

Frontend memakai backend dan model asli secara default. Untuk mencoba tampilan tanpa backend, jalankan dengan `set "VITE_USE_DEMO=true"` sebelum `npm run dev`. Dalam mode ini overlay hanya ilustrasi dan laporan tidak disimpan.

- [Panduan dan kontrak API backend](backend/README.md)
- [Sumber data pencarian lokasi](src/data/README.md)

## Versi Streamlit (Streamlit Community Cloud)

`demo_streamlit/streamlit_app.py` adalah Floodix dalam satu aplikasi Streamlit: analisis foto dan peta laporan,
memakai model dan kode backend yang sama (persentase genangan identik dengan API). Laporan disimpan di memori
server, jadi hilang saat aplikasi restart; 11 laporan contoh dibuat ulang otomatis.

Deploy di share.streamlit.io: pilih repo ini, main file `demo_streamlit/streamlit_app.py`, dan Python 3.13
di Advanced settings. Dependensinya dari `demo_streamlit/requirements.txt` (torch versi CPU).

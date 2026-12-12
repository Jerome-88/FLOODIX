# Model segmentasi genangan banjir: paket untuk backend

Folder ini berisi semua yang dibutuhkan aplikasi untuk menjalankan model. Dataset, checkpoint run lain, dan log
training sengaja tidak ikut.

## Isi folder

| Path | Isi |
|---|---|
| `predict.py` | Satu file berisi model, preprocessing, dan fungsi `predict()`. Tidak bergantung ke repo training. |
| `model/dinov2-s_frozen_f2_p100_s42_neg_best.pt` | Model utama M4 (DINOv2 ViT-S/14 beku + decoder "sedang"), 100% label, fold 2, dilatih ulang dengan tambahan 500 foto jalan kering (lihat bagian *Foto jalan kering* di bawah). |
| `model/dinov2_small_config.json` | Config arsitektur DINOv2-small. Bobotnya sudah ada di checkpoint, jadi server tidak perlu download dari Hugging Face. |
| `model_cadangan/dinov2-s_frozen_f2_p100_s42_best.pt` | M4 versi awal tanpa foto jalan kering (val IoU 0,931). Tidak ikut di git; untuk kembali ke model ini, ganti `checkpoint` di `app_spec.json`. |
| `model_cadangan/unet-r18_imagenet_f2_p100_s42_best.pt` | Cadangan M2 (U-Net ResNet-18 ImageNet), 100% label, fold 2 (val IoU 0,895). Dipakai kalau M4 terlalu lambat di server. |
| `app_spec.json`, `app_spec_m2.json` | Spesifikasi input/output masing-masing model: ambang 0,5, ambang kecerahan malam, IoU uji siang/malam untuk teks peringatan. |
| `contoh/input/` | 5 gambar uji asli (2 siang, 3 malam) dari video yang tidak pernah dipakai training model fold 2. |
| `contoh/expected_m4/`, `contoh/expected_m2/` | Mask PNG dan `expected.json` (persentase genangan, keyakinan, kecerahan, status gelap) hasil laptop training. |
| `requirements.txt` | Versi library yang dipakai. |
| `kode_asli/` | Salinan `models.py`, `data.py`, `config.py`, `app_infer.py` dari repo training, untuk referensi saja. `predict.py` sudah berisi semua yang dibutuhkan. |
| `env/` | Catatan environment training (pip freeze, versi CUDA, GPU). |

## Cara pakai

```
pip install -r requirements.txt
python predict.py --cek                 # cek model utama terhadap contoh
python predict.py --cek --model m2      # cek model cadangan
python predict.py foto.jpg --mask mask.png
```

Dari kode:

```python
from predict import FloodPredictor, read_rgb

fp = FloodPredictor()                       # model utama; FloodPredictor("app_spec_m2.json") untuk cadangan
out = fp.predict(read_rgb("foto.jpg"))      # input array RGB uint8 (H, W, 3)
out["flood_percent"], out["confidence"], out["is_dark"], out["warning"]
```

`read_rgb` membaca dengan OpenCV lalu mengubah BGR ke RGB. Kalau gambar dibaca dengan PIL, cukup
`np.array(Image.open(f).convert("RGB"))`.

## Urutan inferensi

1. Resize sisi panjang ke 320 piksel (`cv2.INTER_AREA`), rasio dipertahankan.
2. Letterbox ke 320×320: gambar ditaruh di tengah, sisanya diisi 0. Posisi area asli dicatat.
3. Normalisasi ImageNet: bagi 255, kurangi mean (0,485, 0,456, 0,406), bagi std (0,229, 0,224, 0,225). Format CHW.
4. Model menghasilkan logit 320×320, lalu sigmoid jadi probabilitas.
5. Potong padding, hanya area asli yang dipakai.
6. Mask = probabilitas ≥ 0,5.
7. Hitung output di ukuran 320 (sebelum resize balik):
   - `flood_percent` = piksel genangan / piksel valid × 100
   - `confidence` = rata-rata max(p, 1 − p). Tampilkan sebagai "keyakinan model", bukan akurasi.
   - `brightness` = rata-rata kanal V (HSV) gambar hasil langkah 1. Kalau di bawah `dark_threshold` (103,3),
     `is_dark` = True dan `warning` berisi peringatan malam.
8. Mask, peta probabilitas, dan peta ketidakpastian di-resize balik ke ukuran asli untuk overlay
   (mask pakai nearest, lainnya bilinear).

Output lain: `probability`, `uncertainty_map` (entropi biner), dan `attention_map` (khusus M4, opsional, butuh satu
forward pass tambahan; matikan dengan `predict(img, with_attention=False)` kalau tidak dipakai).

## Cara cek setelah dipasang

Jalankan `python predict.py --cek`. Untuk tiap gambar contoh, skrip membandingkan persentase genangan dengan
`expected.json` dan menghitung berapa persen piksel mask yang sama. Di laptop training hasilnya selisih 0,00 poin
dan mask 100% sama, baik di GPU maupun CPU. Kalau selisih di server lebih dari sekitar 0,5 poin, hampir pasti ada
langkah preprocessing yang berbeda (urutan kanal RGB/BGR, metode resize, atau normalisasi).

## Performa

| | M4 (utama) | M2 (cadangan) |
|---|---|---|
| IoU uji Parepare (rata-rata 3 fold, 100% label) | 0,806 | 0,751 |
| IoU siang / malam | 0,853 / 0,777 | 0,797 / 0,731 |
| Inferensi per gambar, GPU RTX 5050 | 16,9 ms | 6,4 ms |
| Inferensi per gambar, CPU i7-13650HX | sekitar 135 ms | sekitar 79 ms |
| Ukuran file | 92 MB | 57 MB |

Model diuji di video banjir Parepare. Di dataset eksternal (Kaggle, foto banjir dari sumber lain) IoU M4 turun ke
sekitar 0,58, jadi hasil di foto yang sangat berbeda dari video amatir jalanan perlu dibaca dengan hati-hati.

## Foto jalan kering (hard negative)

M4 versi awal menandai jalan kering sebagai genangan: di foto jalan Jakarta yang kering, 78% aspal ditandai tergenang. Penyebabnya dataset Parepare: hampir semua frame berisi banjir (median 45% area tergenang, hanya 2 dari 924 frame tanpa genangan), jadi model belajar "permukaan jalan = genangan". Uji dengan foto grayscale, warna digeser, dan foto diburamkan memberi hasil yang sama, jadi model tidak bergantung pada warna atau tekstur, melainkan pada letak permukaan jalan di foto.

Model sekarang dilatih ulang dengan pengaturan yang sama (hyperparameter, seed 42, fold 2), ditambah 500 foto jalan kering dari Mapillary Vistas v1.2 (validation) bermask kosong. Foto dipilih yang tidak berisi air atau salju dan minimal 15% berisi permukaan jalan atau trotoar. Checkpoint terbaik dipilih dari rata-rata val IoU Parepare dan (1 − persen area salah tandai) di 80 foto kering validasi. Hasil di data uji yang tidak dipakai training:

| | M4 awal | M4 + jalan kering |
|---|---|---|
| IoU uji Parepare fold 2 | 0,769 | 0,786 |
| IoU siang / malam, fold 2 | 0,854 / 0,705 | 0,849 / 0,739 |
| IoU Kaggle290 | 0,594 | 0,555 |
| Area salah tandai di 300 foto kering (rata-rata) | 28,9% | 0,02% |
| Foto kering dengan alarm palsu (≥ 5% area) | 100% | 0% |

Model baru hampir tidak pernah menandai jalan kering, dan IoU di Parepare tidak turun. Biayanya, di Kaggle290 model sedikit lebih hati-hati (IoU turun 0,04). Hasil ini dari satu seed dan satu fold: penurunan alarm palsu jelas, tetapi selisih IoU sekecil 0,01 sampai 0,02 bisa saja kebetulan. Foto jalan kering malam hari belum ada di data training, dan di foto seperti itu model kadang masih menandai 1 sampai 2% area.

Angka di `app_spec.json` (`iou_test_mean`, `iou_day`, `iou_night`) sekarang dari fold 2 saja, bukan rata-rata 3 fold seperti tabel *Performa* di atas.

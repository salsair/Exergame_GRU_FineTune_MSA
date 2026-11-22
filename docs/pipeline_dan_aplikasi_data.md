# Pipeline data, fine tuning, dan Aplikasi Data (v0.7)

## 1. Cara pakai (tanpa command prompt)

1. Ekstrak isi zip ke folder proyek (folder yang berisi `code/`, `data/`, `model/`).
2. Klik dua kali **`Buka Aplikasi Data.bat`**. Browser terbuka otomatis di `http://127.0.0.1:8765/`.
   Biarkan jendela hitam terbuka; tutup jendela itu untuk keluar.
   File .bat memakai `venv\Scripts\python.exe` atau `.venv\Scripts\python.exe` bila ada, selain itu `python`.
3. Alur di aplikasi:
   - **Tahap 1**: cek sesi, percobaan diterima/diulang, rasio deteksi; klik percobaan untuk melihat bentuk tangan
     dan frame yang terpilih sampling 5 FPS.
   - **Dataset & Split**: *Bangun / perbarui dataset* -> cek tabel QC -> *Acak* (seed tercatat) atau pindahkan pasien
     manual -> *Simpan pembagian*.
   - **Model**: isi pengaturan -> *Mulai fine tuning* (log tampil langsung) -> *Evaluasi pada data test*.
   - **Tahap 2**: hasil per level, filter pasien/kondisi tangan, grafik paretik vs nonparetik.
   - **Ekspor**: setiap tabel sebagai CSV atau Excel, atau satu file Excel berisi semua tabel.

Server hanya bisa dibuka dari komputer itu sendiri (127.0.0.1). Tidak ada data yang dikirim ke internet.
`kunci_identitas.csv` tidak pernah dibaca; semua tabel hanya berisi kode partisipan.
Tidak ada dependensi baru: cukup Python + numpy + TensorFlow yang sudah dipakai game.

## 2. File baru

| File | Isi |
|---|---|
| `code/dataset_builder.py` | Tahap 1 -> dataset: percobaan diterima, sampling 5 FPS, QC, 76 fitur, patient-wise split |
| `code/finetune_gru.py` | Fine tuning: bekukan GRU 128 dan 64, augmentasi train saja, checkpoint dari val |
| `code/evaluate_models.py` | Evaluasi pretrained vs fine tuning pada data test yang sama |
| `code/model_metrics.py` | Confusion matrix, accuracy, precision/recall/F1 per kelas dan weighted (Pers. 2.17-2.21) |
| `code/data_app.py`, `code/data_app_web/index.html` | Aplikasi Data |
| `Buka Aplikasi Data.bat` | Peluncur klik dua kali |
| `tests/synthetic_data.py` | Pembuat data SINTETIS untuk tes (memakai writer asli Tahap 1 dan logger Tahap 2) |
| `tests/test_dataset_builder.py`, `test_finetune_eval.py`, `test_data_app.py` | 31 tes baru |

Keluaran: `data/dataset/` (records.csv, qc_trials.csv, qc_summary.csv, dataset_info.json, split.json) dan
`model/finetune/FT_<tanggal>_<jam>/` (gru_ft.keras, history.csv, run_config.json, evaluation/).

## 3. Kesesuaian dengan proposal

| Proposal | Implementasi |
|---|---|
| 3.3.2: 4 gestur x 5 pengulangan, pose 2 s, 30 FPS, sampling 5 FPS | Hanya percobaan `accepted`. Untuk t = 0; 0,2; ...; 1,8 s dipilih frame dengan waktu terdekat (10 frame/percobaan). Berbasis waktu agar tetap benar bila kamera tidak tepat 30 FPS. |
| 3.3.3a: frame tanpa landmark lengkap dikeluarkan | Dikeluarkan bila tidak terdeteksi, nilai kosong/tidak hingga, atau tangan degeneratif. Tidak diganti frame lain. Jumlah per alasan dicatat di qc_trials.csv. |
| 3.3.3b-c: normalisasi + 76 fitur | `gesture_pipeline.engineer_features`, fungsi yang sama dengan game (diuji identik). |
| 3.3.4: patient-wise split 60:20:20 (9/3/3) | Acak dengan seed yang dicatat, atau manual. Satu pasien hanya di satu kelompok (divalidasi; split tidak valid ditolak disimpan). Peringatan bila proporsi bukan 60:20:20. |
| 2.6.3: augmentasi jitter 0,005, scaling 0,15, rotasi 15°, train saja, sebelum normalisasi | Pada landmark mentah train: scaling U(0,85; 1,15) dan rotasi U(-15°, 15°) pada bidang x-y terhadap wrist, lalu jitter N(0; 0,005). Fitur dihitung ulang. Val dan test tidak disentuh. |
| 3.3.5: freeze GRU 128 dan 64; GRU 32 + Dense dilatih; model terbaik = val accuracy terbaik | Lapisan GRU dibekukan sesuai urutan dan diverifikasi (tes). Arsitektur aktual 311025_GRU_3: GRU 128 -> 64 -> 32 -> Dense 64 -> Dense 32 -> Dense 4, dengan Dropout. ModelCheckpoint `val_accuracy`. |
| 3.3.6: test tidak dipakai memilih model; metrik weighted; per pasien | `finetune_gru.py` tidak pernah memuat data test (diuji). Evaluasi memakai split **saat training** (dari run_config.json) meskipun split.json diubah kemudian, dan menolak bila ada pasien test di train/val. |

Label kelas diambil dari **nama** gestur di data Tahap 1, bukan kolom `gesture_index` lama
(urutan label sempat dikoreksi 28-10-2026). Kode P99 dikecualikan secara default.

## 4. Keputusan implementasi (tidak diatur proposal; cantumkan di Bab IV)

- Mode augmentasi **replace** (setiap record train diganti satu versi teraugmentasi, mengikuti Sulistio, 2025).
  Alternatif di aplikasi: *append* (asli + salinan) atau tanpa augmentasi.
- Adam learning rate 1e-4, batch 32, maksimum 100 epoch, early stopping patience 20 pada val_accuracy
  (bobot terbaik dikembalikan), seed 42. Semua tercatat di run_config.json.
- Rotasi dilakukan pada koordinat ternormalisasi citra MediaPipe (x, y), sama seperti augmentasi berbasis landmark umumnya.

## 5. Temuan metodologis

**Scaling tidak berpengaruh setelah normalisasi.** Pers. 2.1-2.3 menjadikan koordinat relatif terhadap wrist lalu
membaginya dengan jarak maksimum. Scaling seragam terhadap wrist hilang sepenuhnya oleh pembagian itu (diuji:
fitur identik sampai 1e-9). Jadi pada pipeline ini, variasi efektif berasal dari rotasi dan jitter. Ini tidak salah,
tetapi sebaiknya disebutkan di skripsi. Penguji bisa menanyakan kenapa scaling tetap dipakai: alasannya untuk
mengikuti prosedur model sumber (Ulfa, 2026).

## 6. Status pengujian

| Bagian | Status |
|---|---|
| Sampling, QC, fitur, split, augmentasi, metrik (dibanding sklearn), penulisan hasil evaluasi | Diuji otomatis dengan data sintetis |
| Alur `train()`: pembekuan lapisan, data test tidak dimuat, run_config | Diuji dengan Keras **tiruan** |
| Pelatihan TensorFlow sungguhan | **Belum diuji** (TensorFlow tidak bisa dipasang di lingkungan pengembangan). Jalankan di laptop/PC lab. |
| Aplikasi: API, keamanan dasar, privasi nama, ekspor CSV/Excel | Diuji otomatis; Excel diverifikasi dengan openpyxl dan LibreOffice, **belum dibuka di Microsoft Excel** |
| Tampilan aplikasi | Dicek di Chromium (lebar 1360 px dan 420 px) |

Angka di tes hanya dari data sintetis dan bukan hasil penelitian.

## 7. Belum termasuk

- Motion Stability Analysis (LDLJ, Pose Consistency, Dwell Stability, Control Interruptions): skrip berikutnya.
  Hasilnya akan masuk ke menu Tahap 2 di aplikasi.
- Input dan rekap skor SUS.

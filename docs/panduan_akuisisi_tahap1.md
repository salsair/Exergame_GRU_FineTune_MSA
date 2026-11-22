# Panduan Akuisisi Data Tahap 1

Alat ini merekam gestur tangan **paretik** untuk fine tuning GRU:
4 gestur × 5 pengulangan × 2 detik (proposal 3.3.2, Tabel 3.5–3.6; Lembar Pengumpul Data 1).

Sisi yang direkam selalu sisi **paretik** pasien sesuai pemeriksaan dokter (bisa kiri atau kanan).

## Sebelum hari pengambilan data

```bat
cd /d "D:\!scros\kode\Exergame_GRU_FineTune_MSA"
venv\Scripts\activate
git status
python code\collect_stage1.py --cek-kamera
python code\collect_stage1.py --uji --sisi kanan
```

1. `git status` harus bersih (semua perubahan sudah di-commit) agar setiap sesi tercatat dengan versi kode yang tepat.
2. `--cek-kamera` memeriksa kamera indeks 0 sampai 3. Untuk setiap kamera ditampilkan resolusi, format (MJPG/YUY2),
   dan laju baca, lalu pratinjau 4 detik agar terlihat kamera mana yang webcam eksternal (tidak ada frame yang disimpan).
   Pilih indeks webcam eksternal yang berstatus OK (1280x720, mendekati 30 FPS), lalu tulis di `code/settings.py`:
   `CAMERA_INDEX = <indeks>`. Nilai ini menjadi indeks awal di formulir Tahap 1 dan di formulir game, sehingga
   Tahap 1 dan Tahap 2 memakai kamera yang sama. Jika FPS rendah: ruangan lebih terang (webcam memperpanjang
   waktu pencahayaan di ruangan gelap sehingga FPS turun), port USB lain, atau tutup aplikasi lain yang memakai kamera.
3. Uji coba lengkap dengan tangan peneliti (kode P99) memakai webcam yang akan dipakai. Di `session.json` sesi itu,
   pastikan `camera_actual` = 1280x720 dan `camera_measured_fps` mendekati 30. Data P99 tidak perlu dihapus karena
   otomatis dikecualikan dari dataset dan MSA.
4. Saat sesi, kamera yang tidak mencapai target memunculkan peringatan kuning di layar perekaman, dan nilai FPS
   tiap percobaan berwarna kuning bila di bawah 25 FPS.

## Saat sesi pasien

```bat
python code\collect_stage1.py
```

1. **Formulir (Lembar 1 bagian I–II).** Isi kode partisipan (P01–P15), nama/inisial, tanggal, usia, jenis kelamin,
   tangan dominan sebelum sakit, sisi paretik, kriteria inklusi/eksklusi, informed consent, dan nama dokter pemeriksa.
   Tombol **Mulai perekaman** hanya berhasil bila pasien memenuhi syarat dan consent sudah ditandatangani.
   Nama hanya disimpan di `data\stage1\kunci_identitas.csv` dan lembar cetak, **tidak** di data olahan.
   No. RM ditulis tangan di lembar bila perlu.
2. **Perekaman.** Kamera ±50 cm dari tangan. Urutan: palm → fist → grabbing → thumb_index, masing-masing 5 kali.

| Tombol | Fungsi |
| --- | --- |
| SPASI | Mulai rekam 2 detik, tekan saat gestur pasien sudah terbentuk |
| ENTER | Terima, bentuk gestur **penuh** |
| P | Terima, bentuk gestur **sebagian** |
| R | Ulangi percobaan (data lama tetap disimpan, ditandai ditolak) |
| S | Lewati: gestur **tidak terbentuk** / pasien tidak mampu |
| N | Tulis catatan untuk percobaan ini (ENTER simpan, ESC batal) |
| Q / ESC dua kali | Keluar; data yang sudah ada tetap tersimpan |

Jika deteksi di layar tinjau di bawah 80%, pertimbangkan R. Hentikan kapan saja bila pasien lelah (Q dua kali).

## Hasil

```
data\stage1\participants.csv              satu baris per sesi (kode, usia, JK, dominan, sisi, kelayakan)
data\stage1\kunci_identitas.csv           penghubung kode <-> nama (jangan dibagikan)
data\stage1\lembar_cetak\<session_id>.html Lembar 1 terisi MEMUAT NAMA: buka di browser, Ctrl+P untuk cetak/PDF
data\stage1\P01\P01_S1_<tanggal>_<jam>\
    lembar_tahap1.html   salinan lembar TANPA nama (ikut data sesi)
    session.json         metadata sesi (kamera, MediaPipe, versi kode)
    frames.csv           landmark mentah semua frame (±60 per percobaan)
    trials.csv           daftar percobaan, termasuk yang diulang/dilewati
    videos\              satu video per percobaan
```

Wajah boleh terlihat di video (keputusan peneliti), **dengan syarat** formulir etik dan informed consent
sudah direvisi dan disetujui sebelum pengambilan data pasien. Selama revisi etik belum disetujui,
arahkan kamera ke tangan agar wajah tidak terekam.

Folder `kunci_identitas.csv`, `lembar_cetak\`, dan `videos\` tidak boleh di-commit atau dibagikan.
Folder `data\` berisi data pasien: **jangan** di-commit ke git atau dibagikan di luar tim penelitian.
Simpan maksimal 1 tahun setelah penelitian selesai, sesuai formulir etik.
Bagian VI lembar (sampling 5 FPS, data dibuang, record valid) diisi oleh skrip ekspor.

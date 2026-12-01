# Kumpul Hati

Exergame rehabilitasi tangan pascastroke yang dikendalikan dengan gestur tangan dari webcam. Pengenalan gestur memakai model GRU yang di-*fine tune* dengan data pasien stroke, dan gerakan pasien dianalisis dengan *Motion Stability Analysis* (MSA).

Repositori ini adalah kode skripsi **Pengembangan Exergame Rehabilitasi Stroke melalui Fine Tuning Model GRU dan Motion Stability Analysis** (S-1 Sistem Informasi, Universitas Airlangga). Sistem ini media penelitian dan pendukung latihan, bukan alat diagnosis dan bukan pengganti penilaian klinis.

<p align="center">
  <img src="docs/images/panduan-gestur.png" alt="Layar panduan gestur: empat gestur tangan dan arah geraknya" width="820">
</p>

## Cara bermain

Pemain mengambil semua hati di peta sebelum waktu habis. Karakter bergerak satu petak setiap kali gestur berhasil dikenali.

| Gestur | Kelas model | Arah |
|---|---|---|
| Telapak | `palm` | atas |
| Kepal | `fist` | bawah |
| Cengkeram | `grabbing` | kanan |
| Huruf L | `thumb_index` | kiri |

Satu langkah = bentuk gestur, tahan sekitar 2 detik sampai lingkaran hijau penuh, lepas gestur, lalu bentuk gestur lagi. Ada delapan level (2 sampai 4 hati, 2 sampai 5 menit). Sebelum Level 1 ada sesi latihan yang mengenalkan keempat gestur satu per satu.

<table>
  <tr>
    <td><img src="docs/images/sesi-latihan.png" alt="Sesi latihan" width="400"></td>
    <td><img src="docs/images/level-1.png" alt="Level 1" width="400"></td>
  </tr>
  <tr>
    <td align="center">Sesi latihan</td>
    <td align="center">Level 1</td>
  </tr>
</table>

<details>
<summary>Level 1 sampai 8</summary>
<br>
<img src="docs/images/level-1-sampai-8.jpg" alt="Delapan peta level" width="720">
</details>

## Cara kerja

```
webcam -> MediaPipe Hands (21 landmark) -> 76 fitur -> GRU -> kontrol gestur -> langkah karakter
                                                                      |
                                                                      +-> log per frame dan per event -> MSA
```

- **76 fitur** = 63 koordinat landmark (21 titik x 3, dinormalisasi terhadap pergelangan tangan) + 13 sudut jari. Dibentuk oleh satu fungsi yang sama untuk game, akuisisi data, dan fine tuning (`code/gesture_pipeline.py`) agar fitur saat latihan dan saat bermain identik.
- **Model sumber**: GRU 128 -> 64 -> 32 -> Dense dari Ulfa (2026), dilatih dengan dataset HaGRID.
- **Fine tuning**: dua lapisan GRU awal dibekukan; GRU 32 dan lapisan Dense dilatih dengan data gestur tangan paretik pasien (13.732 dari 130.084 parameter). Pembagian data per pasien, augmentasi hanya pada data latih.
- **Kontrol gestur** adalah mesin keadaan gestur -> tahan -> lepas (`code/gesture_control.py`). Hanya konfirmasi gestur yang menggerakkan karakter.
- **Motion Stability Analysis** (`code/msa.py`) menghitung empat parameter secara terpisah dan tidak digabung menjadi satu skor:

| Parameter | Yang diukur |
|---|---|
| Trajectory Smoothness | Kelancaran lintasan tangan antarinput (LDLJ) |
| Pose Consistency | Keteguhan bentuk tangan selama gestur ditahan |
| Dwell Stability | Lama gestur dapat ditahan dan jumlah *dwell reset* |
| Control Interruptions | Deteksi hilang atau input tidak valid yang mengganggu kendali |

Definisi operasional lengkap ada di [`docs/msa.md`](docs/msa.md).

## Hasil

Angka berikut dari skripsi. Semuanya deskriptif untuk pasien yang diteliti dan bukan generalisasi.

**Pengenalan gestur** pada data uji (2 pasien, 394 *record*; pembagian pasien 6 latih, 2 validasi, 2 uji):

| Model | Accuracy | Precision | Recall | F1-score |
|---|---|---|---|---|
| Pretrained (Ulfa, 2026) | 0,8604 | 0,8756 | 0,8604 | 0,8557 |
| Setelah fine tuning | 0,9289 | 0,9322 | 0,9289 | 0,9283 |

Precision, recall, dan F1-score adalah rata-rata tertimbang. Perbaikan terbesar ada pada `grabbing`, recall naik dari 0,66 menjadi 0,94. Kesalahan yang tersisa terpusat pada `palm`.

**Permainan dan usability** (10 pasien, tangan paretik dan nonparetik):

- 144 dari 147 percobaan level selesai; tiga sisanya dihentikan operator, tidak ada yang gagal karena waktu habis.
- Skor System Usability Scale rata-rata 90,0.

**MSA**, tangan paretik dibanding nonparetik, uji Wilcoxon signed-rank:

| Parameter | Paretik | Nonparetik | Nilai p |
|---|---|---|---|
| Pose Consistency (lebih kecil = lebih konsisten) | 0,231 | 0,126 | 0,0020 |
| Control Interruptions (per menit) | 8,521 | 4,923 | 0,0059 |
| Dwell Stability (detik) | 1,145 | 1,210 | 0,0645 |
| Trajectory Smoothness (LDLJ) | -14,222 | -13,764 | 0,1289 |

Hanya Pose Consistency dan Control Interruptions yang berbeda secara konsisten antarpasien.

## Menjalankan

Dikembangkan dan diuji di Windows dengan webcam. Dibutuhkan Python yang kompatibel dengan TensorFlow 2.16.

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python code\main.py
```

Tanpa command prompt, klik dua kali salah satu berkas berikut. Semuanya memakai `venv` bila ada.

| Berkas | Fungsi |
|---|---|
| `Buka Game.bat` | Menjalankan game, pendaftaran partisipan ada di dalam game |
| `Buka Game (Uji Coba).bat` | Game dengan kode uji coba P99 tanpa pendaftaran |
| `Buka Aplikasi Data.bat` | Aplikasi data di browser lokal: dataset, split, fine tuning, evaluasi, hasil Tahap 2, ekspor |
| `Buka Kuesioner SUS.bat` | Pengisian dan rekap kuesioner SUS |
| `Buat Lembar.bat` | Membuat lembar pengumpul data terisi untuk semua partisipan |

Akuisisi data gestur Tahap 1 dijelaskan di [`docs/panduan_akuisisi_tahap1.md`](docs/panduan_akuisisi_tahap1.md), alur dataset dan fine tuning di [`docs/pipeline_dan_aplikasi_data.md`](docs/pipeline_dan_aplikasi_data.md).

Model yang dipakai game diatur di `code/settings.py` (`MODEL_PATH`) dan dapat diganti dengan `python code\main.py --model <path>`. Model fine tuning ada di `model/finetune/`, model sumber di `model/GRU/`.

## Struktur

```
code/        game, kontrol gestur, pipeline fitur, MSA, fine tuning, aplikasi data
tests/       tes unit; data pada tes adalah data sintetis
tools/       pembuat audio, pemeriksaan model yang dimuat game
model/       model sumber (GRU/), hasil fine tuning (finetune/)
map/         peta level (Tiled)
graphics/    aset gambar
audio/       musik dan efek suara
docs/        dokumentasi teknis
```

Tes dijalankan dengan `python -m unittest discover -s tests`. Angka yang muncul di tes berasal dari data sintetis dan bukan hasil penelitian.

## Data dan privasi

Repositori ini tidak berisi data pasien, rekaman video, maupun landmark mentah. Folder `data/` dan `debug_logs/` sengaja diabaikan git. Data olahan hanya memuat kode partisipan (P01 sampai P10), dan Aplikasi Data tidak pernah membaca berkas penghubung kode ke nama.

## Batasan

- Data diambil dari 10 pasien stroke di satu instalasi rehabilitasi, jadi hasilnya tidak untuk digeneralisasi.
- Penelitian tidak menilai efektivitas klinis atau perubahan kemampuan motorik. Skor permainan dan nilai MSA bukan indikator kondisi klinis.
- Nilai LDLJ sensitif terhadap derau dan durasi, sehingga dibandingkan pada pasien dan level yang sama.

## Penghargaan

Sistem ini melanjutkan exergame dan model dari Sulistio (2025) dan Ulfa (2026). Kode baseline tersimpan pada tag git `baseline-ulfa-2026`. Musik dan efek suara adalah bunyi sintetis buatan sendiri (`tools/make_audio.py`).

<!-- TODO penulis: cantumkan sumber dan lisensi aset grafis dan peta di sini -->

## Sitasi

Ramadhani, S. I. (2026). *Pengembangan Exergame Rehabilitasi Stroke melalui Fine Tuning Model GRU dan Motion Stability Analysis* [Skripsi, Universitas Airlangga].

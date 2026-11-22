# Motion Stability Analysis (v0.8)

Cara pakai: Aplikasi Data -> **Tahap 2** -> **Hitung / perbarui MSA**. Hasil tersimpan di `data/msa/`:

| File | Isi |
|---|---|
| `msa_levels.csv` | Satu baris per sesi x level x percobaan: 4 parameter + hasil permainan |
| `msa_episodes.csv` | Setiap episode pemertahanan: gestur, waktu, berhasil/reset + alasan, T_dwell, tahan maksimum, PC |
| `msa_transitions.csv` | Setiap segmen transisi: gestur asal-tujuan, T, D (px), LDLJ, alasan bila tidak dihitung |
| `msa_interruptions.csv` | Setiap kejadian Control Interruptions: waktu, jenis, durasi |
| `msa_compare.csv` | Per pasien x level: paretik vs nonparetik berdampingan (percobaan terakhir) |
| `msa_info.json` | Parameter, definisi, jumlah, segmen yang dikeluarkan beserta alasannya |

Semua baris punya participant, session_id, hand_condition, level, dan attempt, sehingga bisa ditelusuri
sampai ke episode (Subbab 3.3.9). Empat parameter **tidak digabung** menjadi satu skor.

## Definisi (sesuai proposal + keputusan implementasi)

| Parameter | Proposal | Implementasi |
|---|---|---|
| Trajectory Smoothness | LDLJ Pers. 2.11; pada transisi antarinput; koordinat citra sebelum normalisasi wrist (3.3.9e) | Segmen = confirm input ke-k -> dwell_start yang menghasilkan confirm ke-(k+1). Titik = centroid 21 landmark (x, y) dalam piksel. Celah deteksi <= 0,25 s diinterpolasi; lebih panjang -> segmen dikeluarkan. Resample 30 Hz, Butterworth orde 2 low-pass 6 Hz maju-mundur, turunan numerik. D = panjang lintasan. |
| Pose Consistency | Pers. 2.12-2.13; selama gestur dipertahankan | Episode dwell_start -> confirm. P_i = 63 koordinat ternormalisasi (Pers. 2.1-2.3), jadi pergeseran/ukuran tangan tidak dihitung sebagai perubahan konfigurasi. Satuan: relatif terhadap ukuran tangan. |
| Dwell Stability | Pers. 2.14 (rata-rata), durasi maksimum, Pers. 2.15 (jumlah reset) | T_i: confirm -> dwell_s; reset -> held_s. Tahan maksimum = dwell + lama tetap menahan setelah confirm. Reset dirinci per alasan (lost / low_confidence / changed). |
| Control Interruptions | Pers. 2.16; kehilangan deteksi / input tidak valid; pergantian gestur disengaja dikecualikan | CI = run tangan hilang >= 0,15 s (= toleransi kontroler) + dwell_reset alasan low_confidence. Reset alasan lost tidak dihitung dua kali; alasan changed dikecualikan. Laju per menit bermain juga dilaporkan karena durasi level berbeda. |

Perbandingan paretik vs nonparetik memakai percobaan **terakhir** per level untuk tiap kondisi tangan.

## Validasi yang sudah dijalankan (tes otomatis)

- LDLJ gerakan minimum-jerk = nilai analitik −ln(720) = −6,58 (selisih < 0,3), tidak bergantung amplitudo dan durasi.
- LDLJ turun untuk gerakan dengan tremor dan gerakan dua tahap (berhenti di tengah).
- PC = 0 untuk tangan diam, termasuk bila seluruh tangan bergeser/membesar; PC naik bila konfigurasi jari bervariasi.
- Episode, durasi dwell, run kehilangan deteksi, dan konsistensi CI = run + reset low_confidence.
- Alur lengkap dari log Tahap 2 sintetis (ditulis GameSessionLogger asli): sesi uji coba dikecualikan, jumlah transisi
  sesuai jumlah langkah, dan arah perbedaan paretik/nonparetik benar pada data yang sengaja diberi tremor.

Belum divalidasi: nilai pada data pasien asli. Ambang (filter 6 Hz, celah 0,25 s, 0,15 s) adalah keputusan implementasi;
LDLJ sensitif terhadap derau dan durasi (Subbab 2.11.1), jadi nilainya ditafsirkan deskriptif dan dibandingkan
intra-pasien pada level yang sama, bukan sebagai indikator klinis.

## Untuk Bab III/IV

Tuliskan definisi segmen transisi, episode pemertahanan, titik lintasan, filter, dan aturan CI di atas sebagai
definisi operasional, karena proposal belum merincinya. Semua nilai parameter juga tercatat di `msa_info.json`.

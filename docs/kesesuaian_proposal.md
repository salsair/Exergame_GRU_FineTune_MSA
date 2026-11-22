# Kesesuaian game dengan proposal (v0.4)

| Bagian proposal | Baseline Ulfa | Sekarang |
|---|---|---|
| Tabel 3.8 pemetaan gestur | label 2/3 tertukar namanya; gambar kiri.png/kanan.png tertukar namanya | urutan label 0 palm, 1 fist, 2 grabbing, 3 thumb_index; gambar dipilih per gestur |
| Subbab 3.3.7 dwell time | hold, ambang confidence naik per level (0.1-0.9) | gestur -> lepas -> gestur, satu ambang semua level (settings.CONTROL_CONFIG) |
| Tabel 3.9 target heart | 2,2,3,3,3,4,4,4 | 2,2,2,2,3,3,4,4 (L1-L2: satu heart per gestur dasar; **Tabel 3.9 & Lembar 2 perlu direvisi dari 1 menjadi 2**); heart yang muncul = target (Ht) |
| Tabel 3.9 arah Level 1-2 | tidak dicek | heart dipilih yang tercapai dengan arah level (atas/bawah, kiri/kanan) |
| Tabel 3.10 durasi | dipilih di menu (3/4/5/7 menit) | 2,2,3,3,4,4,5,5 menit, tidak bisa diubah di menu |
| 3.3.8a tutorial | level trial | Sesi Latihan: 1 kali per gestur di peta kecil (heart 2 langkah ke arah gestur), salah baca dicatat, lalu langsung Level 1. Peta trial dihapus dari alur |
| 3.3.8 urutan tangan | tidak ada | pendaftaran paretik/nonparetik; nonparetik dibatasi ke level yang dicoba tangan paretik |
| 3.3.8b/Tabel 3.11 data | log FPS/CPU per detik | frames.csv (landmark tiap frame), events.csv, levels.csv, session.json |
| 3.3.8c penghentian | - | Akhiri sesi + alasan (Lembar 2), jeda istirahat tercatat |
| 2.13 evaluasi performa | waktu sejak game dibuka, waktu habis = selesai | CT per level tanpa jeda, status 3 kategori, HCR, Level Achievement |
| 3.3.7c-d gamifikasi | - | Training History, Personal Best, Leaderboard (kode partisipan saja) |

Belum termasuk (tahap berikutnya): skrip Motion Stability Analysis (LDLJ, PC, Dwell, CI) dan
skrip ekspor + fine tuning dari data Tahap 1.

## Audio (v0.4)
Musik `audio/music/menu.ogg`, `audio/music/level.ogg` dan efek suara `audio/sfx/*.wav` adalah
bunyi orisinal hasil sintesis `tools/make_audio.py` (tanpa lisensi pihak ketiga). Volume dibuat
rendah; F10 = bisu. File boleh diganti audio lain (mis. Ninja Adventure Asset Pack, CC0) dengan
nama yang sama. Bunyi salah baca dan waktu habis sengaja netral (bukan bunyi "gagal").

## Perubahan v0.5

| Hal | Sebelum (v0.4) | Sekarang (v0.5) | Alasan |
|---|---|---|---|
| Jarak heart Level 1 | Heart peta coba2: 3 langkah atas, 4 langkah bawah | Heart diletakkan tepat 3 langkah atas dan 3 langkah bawah dari posisi awal (`heart_offsets`) | Beban latihan L1 dan L2 setara |
| Jarak heart Level 2 | Heart peta lv2: 7 langkah kiri, 6 langkah kanan | 3 langkah kiri dan 3 langkah kanan | Sama dengan L1; total minimal 9 langkah tiap level |
| Gerak karakter di level | Teleport 64 px per langkah (terlihat patah-patah) | Animasi geser 0,28 s (ease-out), collision dan heart tetap dihitung per petak | Sama halusnya dengan sesi latihan |
| Musik | Menu 72 BPM, level 96 BPM (terlalu lambat) | Chiptune: menu 112 BPM, level 132 BPM, drum ringan, puncak sekitar -7 dB | Permintaan peneliti |
| Efek suara | 10 SFX | Tidak diubah | Sudah disetujui |

Jarak 3 langkah diatur di `settings.LEVEL12_HEART_STEPS` / `heart_offsets`. Posisi heart dicek `level_design.plan_hearts`: bila suatu petak ternyata terhalang di peta, log `[INFO]` dan `check_levels.py` akan menampilkannya.

## Perubahan v0.6 - Bahasa antarmuka

Semua teks yang tampil di layar memakai bahasa Indonesia agar mudah dipahami pasien.
Hanya teks tampilan yang diubah. Label kelas model, kolom CSV, dan nilai status di file data TIDAK diubah.

| Di layar sebelumnya | Sekarang | Di file data (tetap) |
|---|---|---|
| HEART COLLECTOR | KUMPUL HATI (`settings.GAME_TITLE`) | - |
| Palm / Fist / Grabbing / Thumb Index | Telapak / Kepal / Cengkeram / Huruf L (`settings.GESTURE_DISPLAY`) | palm / fist / grabbing / thumb_index |
| heart | hati | heart (nama objek peta, event) |
| Completed / Partially / Not completed | Selesai / Sebagian / Belum selesai (`settings.STATUS_DISPLAY`) | completed / partially_completed / not_completed |
| Personal Best | Rekor Pribadi | - |
| Leaderboard | Papan Peringkat | - |
| HCR (layar hasil) | Capaian (%) | hcr_percent |
| Dwell rata2 | Lama tahan | mean_dwell_s |
| No Camera | Kamera tidak ada | - |
| F10: suara on/off | F10: suara nyala/mati | - |

Kata "Level" dipertahankan karena sudah umum dipakai dan sama dengan istilah di proposal.
Di naskah skripsi, sebutkan padanan nama gestur tampilan dengan nama kelas (tabel di atas).

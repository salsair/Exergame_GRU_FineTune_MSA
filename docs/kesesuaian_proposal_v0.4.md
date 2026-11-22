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

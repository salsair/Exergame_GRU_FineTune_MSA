# Perubahan game – tahap B

| File | Status | Isi |
|---|---|---|
| code/session_form.py | baru | Formulir awal sesi Tahap 2: kode, tangan paretik/nonparetik, sisi, kamera, uji coba |
| code/game_logger.py | baru | Log Tahap 2 (Tabel 3.11): session.json, frames.csv, events.csv, levels.csv |
| code/progress_store.py | baru | Training History, Personal Best, Leaderboard (riwayat_permainan.csv) |
| code/gamification_ui.py | baru | Layar Riwayat, Peringkat, dan alasan akhir sesi |
| code/display_utils.py | baru | Jendela bisa diperbesar (SCALED/RESIZABLE), F11 layar penuh |
| code/diag_gesture.py | baru | Diagnosis prediksi per gestur pada mode kamera baseline/480p/720p |
| code/main.py | ganti | Alur sesi lengkap, layar hasil + keluhan/catatan, akhiri sesi |
| code/main_menu.py | ganti | Tombol RIWAYAT, PERINGKAT, AKHIRI SESI, label sesi, F11 |
| code/level/level.py | ganti | Hook log (level_start, step, heart, pause/resume) |
| code/camera.py | ganti | Inisialisasi MediaPipe lebih aman |
| code/settings.py | ganti | STAGE1_ROOT, STAGE2_ROOT |
| tests/test_stage2_data.py | baru | Uji formulir, logger, gamifikasi |

Data sesi: data/stage2/<P>/<P>_S2_<tanggal>_<jam>_<paretik|nonparetik>/
Riwayat gamifikasi: data/stage2/riwayat_permainan.csv

# Perubahan game – tahap A

| File | Status | Isi |
|---|---|---|
| code/gesture_control.py | baru | Mesin keadaan gestur -> release -> gestur (opsi A) |
| code/game_metrics.py | baru | Completion Status, Completion Time, HCR, Level Achievement, timer tanpa jeda |
| code/check_levels.py | baru | Cek jumlah heart & spawn tiap peta terhadap Tabel 3.9 |
| code/settings.py | ganti | MODEL_PATH, CAMERA_INDEX, CONTROL_CONFIG, LEVELS (Tabel 3.9–3.10) |
| code/camera.py | ganti | Thread kamera tunggal, gesture_pipeline, kontrol gestur-release, K1 |
| code/level/player.py | ganti | Arah dari GESTURE_TO_DIRECTION (Tabel 3.8), keyboard mati, batas peta |
| code/level/level.py | ganti | Target/durasi per level, timer tanpa jeda, status 3 kategori, tanpa crash |
| code/ui.py | ganti | Pratinjau 16:9, status kontrol, lingkaran oranye saat menunggu release |
| code/main.py | ganti | Konfigurasi level, layar hasil, lanjut L1->L8, --model/--camera/--keyboard |
| code/tutorial_overlay.py | ganti | Teks gestur dibetulkan, tombol durasi dihapus, cara bermain baru |
| tests/test_gesture_control.py, test_game_metrics.py, test_camera_integration.py | baru | Uji logika |

Tidak diubah: main_menu.py, camera_debug.py, button.py, map_loader.py, camera_game.py, tile.py, level/support.py, peta, aset.

Parameter kontrol di settings.CONTROL_CONFIG adalah nilai awal dan harus ditetapkan lewat uji pilot
(orang sehat) sebelum Tahap 2, bukan dari data testing pasien.

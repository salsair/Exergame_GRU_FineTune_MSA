# game setup
WIDTH    = 1280
HEIGHT   = 720
FPS      = 60
TILESIZE = 64

# ui
BAR_HEIGHT = 20
HEALTH_BAR_WIDTH = 200
ENERGY_BAR_WIDTH = 140
ITEM_BOX_SIZE = 80
UI_FONT = '../graphics/font/joystix.ttf'
UI_FONT_SIZE = 18

# general colors
WATER_COLOR = '#71ddee'
UI_BG_COLOR = '#222222'
UI_BORDER_COLOR = '#111111'
TEXT_COLOR = '#EEEEEE'

# ui colors
HEALTH_COLOR = 'red'
ENERGY_COLOR = 'blue'
UI_BORDER_COLOR_ACTIVE = 'gold'

# upgrade menu
TEXT_COLOR_SELECTED = '#111111'
BAR_COLOR = '#EEEEEE'
BAR_COLOR_SELECTED = '#111111'
UPGRADE_BG_COLOR_SELECTED = '#EEEEEE'

# Item types
ITEM_TYPES = ['coin', 'potion', 'weapon', 'armor', 'key', 'heart']

# Hitbox offsets for different sprite types
HITBOX_OFFSET = {
    'player': -26,
    'object': -40,
    'grass': -10,
    'invisible': 0,
    'tile': 0,
}

# ===========================================================================
# Konfigurasi penelitian (Salsabila, 2026)
# ===========================================================================

# Model yang dipakai game: hasil fine tuning GRU (22-11-2026, tanpa augmentasi cermin; dipilih
# dari akurasi validasi). Model pretrained Ulfa (2026) tetap ada di model/GRU/311025_GRU_3.keras.
# Ganti lewat: python code\main.py --model <path>. Jalur dan sha256 model dicatat di tiap sesi.
MODEL_PATH = "model/finetune/FT_20261122_173459/gru_ft.keras"

# Indeks kamera awal di formulir sesi
CAMERA_INDEX = 1   # Logitech Brio (MJPG); 0 = kamera laptop. Cek ulang: --cek-kamera

# Pratinjau kamera (rasio 16:9 sama dengan 1280x720)
CAMERA_PREVIEW_SIZE = (320, 180)
CAMERA_MIRROR = True      # hanya tampilan; fitur model TIDAK di-flip (sama dengan Tahap 1)

# Kontrol gestur -> release -> gestur (code/gesture_control.py).
# Nilai awal; tetapkan lewat uji pilot orang sehat sebelum Tahap 2, bukan dari data testing.
CONTROL_CONFIG = {
    "dwell_time_s": 2.0,           # baseline Ulfa (2026)
    "confidence_threshold": 0.5,   # satu ambang untuk semua level
    "release_threshold": 0.3,
    "release_time_s": 0.3,
    "dwell_grace_s": 0.15,
}

# Folder data (diabaikan git lewat data/ di .gitignore)
STAGE1_ROOT = "data/stage1"          # registry Tahap 1 (sisi paretik)
STAGE2_ROOT = "data/stage2"          # log sesi game + riwayat_permainan.csv

# Keyboard (panah atau WASD) ikut menggerakkan karakter sebagai BANTUAN peneliti bila pasien
# kesulitan. Memakai mekanisme langkah yang sama dengan gestur (tabrakan, animasi), dan SETIAP
# langkah keyboard dicatat di events.csv (source=keyboard, type=keyboard_step) serta dihitung di
# levels.csv (kolom keyboard_steps) agar level yang dibantu dapat dikenali saat analisis.
# Matikan dengan False. Lewat perintah: python code\main.py --keyboard (memaksa aktif).
ALLOW_KEYBOARD = True

# Motion Stability Analysis di layar hasil level: empat parameter dihitung dari log level yang baru selesai
# (kode yang sama dengan code\msa.py) di thread terpisah, ditampilkan sebagai angka deskriptif tanpa skor
# gabungan, dan disalin ke msa_live.csv di folder sesi. Kegagalan hitung tidak memengaruhi permainan.
# Analisis resmi tetap dari: python code\msa.py. Matikan dengan False.
MSA_LIVE = True

# ---------------------------------------------------------------------------
# Gambar panduan gestur.
# PERHATIAN: nama file baseline menyesatkan. Isi gambarnya:
#   kiri.png  = gestur GRABBING dengan panah ke KANAN
#   kanan.png = gestur THUMB_INDEX (huruf L) dengan panah ke KIRI
# Jadi gambar dipilih berdasarkan gestur, bukan nama file.
# ---------------------------------------------------------------------------
GESTURE_GUIDE_IMAGES = {
    "palm": "graphics/tutorials/atas.png",
    "fist": "graphics/tutorials/bawah.png",
    "grabbing": "graphics/tutorials/kiri.png",
    "thumb_index": "graphics/tutorials/kanan.png",
}
# Nama gestur yang TAMPIL di layar (bahasa Indonesia, singkat agar mudah dipahami pasien).
# Label kelas model/data tetap palm, fist, grabbing, thumb_index (GESTURE_LABELS).
GESTURE_DISPLAY = {"palm": "Telapak", "fist": "Kepal", "grabbing": "Cengkeram", "thumb_index": "Huruf L"}

# Teks antarmuka berbahasa Indonesia. Nilai di file data (status, ended_by) tetap
# dalam kode aslinya (completed, partially_completed, not_completed) agar analisis konsisten.
GAME_TITLE = "KUMPUL HATI"
STATUS_DISPLAY = {"completed": "Selesai", "partially_completed": "Sebagian", "not_completed": "Belum selesai"}
GESTURE_INSTRUCTIONS = {   # Tabel 3.5 proposal
    "palm": "Buka telapak tangan, jari-jari direntangkan sesuai kemampuan.",
    "fist": "Tekuk seluruh jari hingga membentuk kepalan.",
    "grabbing": "Lengkungkan jari-jari seperti gerakan mencengkeram.",
    "thumb_index": "Rentangkan ibu jari dan telunjuk membentuk huruf L.",
}
DIRECTION_TEXT = {"atas": "ATAS", "bawah": "BAWAH", "kanan": "KANAN", "kiri": "KIRI"}

# ---------------------------------------------------------------------------
# Sesi latihan (Subbab 3.3.8a: tutorial sebelum Level 1).
# Satu kali per gestur: di peta kecil, heart diletakkan PRACTICE_STEPS langkah
# dari karakter ke arah gestur itu (palm atas, fist bawah, grabbing kanan,
# thumb_index kiri). Gestur lulus bila heart terambil. Tidak masuk evaluasi.
# ---------------------------------------------------------------------------
PRACTICE_ORDER = ["palm", "fist", "grabbing", "thumb_index"]
PRACTICE_STEPS = 2

# ---------------------------------------------------------------------------
# Level sesuai Tabel 3.9 (arah, target heart) dan Tabel 3.10 (durasi maksimum).
# REVISI (disetujui peneliti, 28 Okt 2026): Level 1 dan 2 = 2 heart, satu per gestur
# dasar (L1: palm-atas & fist-bawah; L2: thumb_index-kiri & grabbing-kanan).
# Tabel 3.9 dan kolom Ht Lembar 2 perlu disesuaikan: 2,2,2,2,3,3,4,4.
# "hearts" = target heart = jumlah heart yang DIMUNCULKAN di peta (Ht, Pers. 2.23).
# Level selesai (completed) bila SEMUA heart yang muncul sudah diambil.
# Peta baseline berisi heart lebih banyak dari Tabel 3.9 di beberapa level; heart
# yang dipakai diatur lewat "heart_ids" (id objek di file .tmx). None = heart
# dengan id terkecil sebanyak target. Cek: python code\check_levels.py
# ---------------------------------------------------------------------------
ALL_DIRECTIONS = ["atas", "bawah", "kiri", "kanan"]

# Level 1 dan 2: heart diletakkan dengan JARAK SAMA dari posisi awal karakter agar
# panjang lintasan kedua level setara (peta baseline: L1 3+4 langkah, L2 7+6 langkah).
# "heart_offsets" menggantikan posisi heart di file .tmx untuk level tersebut.
LEVEL12_HEART_STEPS = 3
LEVELS = {
    "LEVEL_1": {"number": 1, "map": "map/coba2.tmx", "hearts": 2, "time_limit_s": 120,
                "directions": ["atas", "bawah"], "heart_ids": None,
                "heart_offsets": [("atas", LEVEL12_HEART_STEPS), ("bawah", LEVEL12_HEART_STEPS)],
                "title": "Satu arah per gestur dasar", "challenge": "Adaptasi kontrol gestur dasar"},
    "LEVEL_2": {"number": 2, "map": "map/lv2.tmx", "hearts": 2, "time_limit_s": 120,
                "directions": ["kiri", "kanan"], "heart_ids": None,
                "heart_offsets": [("kiri", LEVEL12_HEART_STEPS), ("kanan", LEVEL12_HEART_STEPS)],
                "title": "Kombinasi dua arah", "challenge": "Pergantian arah sederhana"},
    "LEVEL_3": {"number": 3, "map": "map/lv3.tmx", "hearts": 2, "time_limit_s": 180,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Empat arah", "challenge": "Navigasi dengan beberapa target"},
    "LEVEL_4": {"number": 4, "map": "map/lv4.tmx", "hearts": 2, "time_limit_s": 180,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Empat arah", "challenge": "Jalur permainan lebih bervariasi"},
    "LEVEL_5": {"number": 5, "map": "map/lv5.tmx", "hearts": 3, "time_limit_s": 240,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Empat arah", "challenge": "Peningkatan target dan variasi kontrol"},
    "LEVEL_6": {"number": 6, "map": "map/lv6.tmx", "hearts": 3, "time_limit_s": 240,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Empat arah", "challenge": "Area permainan lebih luas"},
    "LEVEL_7": {"number": 7, "map": "map/lv7.tmx", "hearts": 4, "time_limit_s": 300,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Tantangan lanjutan", "challenge": "Rute dan interaksi lebih kompleks"},
    "LEVEL_8": {"number": 8, "map": "map/lv8.tmx", "hearts": 4, "time_limit_s": 300,
                "directions": ALL_DIRECTIONS, "heart_ids": None,
                "title": "Tantangan lanjutan", "challenge": "Kombinasi rute dan kontrol tertinggi"},
}
LEVEL_ORDER = [f"LEVEL_{i}" for i in range(1, 9)]

# ---------------------------------------------------------------------------
# Audio. File boleh diganti (mis. dari Ninja Adventure Asset Pack, CC0) asal
# namanya sama. File yang tidak ada diganti bunyi sederhana buatan kode.
# Tombol F10 = bisu / suara.
# ---------------------------------------------------------------------------
AUDIO = {
    "music_volume": 0.30,
    "sfx_volume": 0.55,
    "music": {
        "menu": "audio/music/menu.ogg",
        "level": "audio/music/level.ogg",
    },
    "sfx": {
        "click": "audio/sfx/click.wav",              # tombol
        "step": "audio/sfx/step.wav",                # karakter melangkah
        "bump": "audio/sfx/bump.wav",                # langkah terhalang
        "release": "audio/sfx/release.wav",          # gestur sudah dilepas, siap gestur berikutnya
        "heart": "audio/sfx/heart.wav",              # heart diambil
        "level_complete": "audio/sfx/level_complete.wav",
        "new_record": "audio/sfx/new_record.wav",
        "time_warning": "audio/sfx/time_warning.wav",  # sisa 10 detik (sekali)
        "time_up": "audio/sfx/time_up.wav",
        "wrong": "audio/sfx/wrong.wav",              # salah baca di sesi latihan (lembut)
    },
}

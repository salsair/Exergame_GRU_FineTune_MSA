"""
Uji pencatatan bantuan keyboard peneliti (Tahap 2): langkah keyboard dicatat terpisah dari gestur,
tidak terbaca oleh MSA sebagai kejadian kontrol gestur, dan dihitung di levels.csv.
(Logika gerak Player/Level memerlukan pygame; diuji manual di PC.)
"""
import csv
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))
from game_logger import EVENT_COLUMNS, LEVEL_COLUMNS, GameSessionLogger  # noqa: E402
import msa  # noqa: E402


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestKeyboardAssistLogging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.t = 100.0
        info = {"participant": "P03", "hand_condition": "paretik", "hand_side": "kiri", "sisi_paretik": "kiri",
                "tanggal": "2026-11-20", "uji": False}
        self.lg = GameSessionLogger(self.tmp, info, {"model_path": "m.keras", "keyboard_allowed": True},
                                    clock=lambda: self.t, now=lambda: datetime(2026, 11, 20, 9, 0, 0))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_keyboard_step_logged_with_own_source_and_type(self):
        self.lg.level_start(1, "LEVEL_1")
        self.lg.step({"gesture": "palm", "direction": "atas", "moved": True, "pos": (320, 256)})
        self.lg.keyboard_step({"direction": "kanan", "moved": False, "pos": (352, 256)})
        self.lg.level_end({"level_key": "LEVEL_1", "level_number": 1, "status": "completed",
                           "completion_time_s": 9.0, "hearts_collected": 1, "hearts_target": 1,
                           "hcr_percent": 100.0, "ended_by": "target", "keyboard_steps": 1})
        self.lg.close("selesai", "")
        ev = read(os.path.join(self.lg.session_dir, "events.csv"))
        kb = [e for e in ev if e["source"] == "keyboard"]
        self.assertEqual(len(kb), 1)
        self.assertEqual((kb[0]["type"], kb[0]["direction"], kb[0]["moved"]), ("keyboard_step", "kanan", "0"))
        self.assertEqual(kb[0]["level"], "1")
        gestures = [e for e in ev if e["type"] == "step"]
        self.assertEqual(len(gestures), 1)                      # langkah gestur tetap terpisah
        self.assertEqual(gestures[0]["source"], "game")
        lv = read(os.path.join(self.lg.session_dir, "levels.csv"))
        self.assertEqual(lv[0]["keyboard_steps"], "1")
        self.assertIn("keyboard_steps", LEVEL_COLUMNS)

    def test_level_without_keyboard_has_empty_or_zero_count(self):
        self.lg.level_start(1, "LEVEL_1")
        self.lg.level_end({"level_key": "LEVEL_1", "level_number": 1, "status": "completed", "ended_by": "target"})
        self.lg.close("selesai", "")
        lv = read(os.path.join(self.lg.session_dir, "levels.csv"))
        self.assertIn(lv[0]["keyboard_steps"], ("", "0"))

    def test_keyboard_event_not_selected_by_msa_control_filter(self):
        """Salinan filter kejadian kontrol di msa.py (baris ~261): source keyboard tidak ikut."""
        e = {"source": "keyboard", "type": "keyboard_step"}
        selected = e.get("source") == "control" or e.get("type") in (
            "dwell_start", "confirm", "dwell_reset", "release", "control_reset")
        self.assertFalse(selected)
        self.assertTrue(set(["source", "type", "direction", "moved", "player_x", "player_y"]) <= set(EVENT_COLUMNS))


if __name__ == "__main__":
    unittest.main()

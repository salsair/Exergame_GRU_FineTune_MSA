"""
Uji pembatalan level oleh peneliti (salah pilih level): tidak ada baris di levels.csv sehingga tidak ikut
analisis, tetapi jejaknya tetap ada di events.csv dan session.json. Level berikutnya tetap tercatat normal.
(Menu jeda dan alur main.py memerlukan pygame; diuji manual di PC.)
"""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))
from game_logger import GameSessionLogger  # noqa: E402


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestLevelDiscard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.t = 100.0
        info = {"participant": "P03", "hand_condition": "paretik", "hand_side": "kiri", "sisi_paretik": "kiri",
                "tanggal": "2026-11-20", "uji": False}
        self.lg = GameSessionLogger(self.tmp, info, {"model_path": "m.keras"},
                                    clock=lambda: self.t, now=lambda: datetime(2026, 11, 20, 9, 0, 0))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _complete(self, number):
        self.lg.level_start(number, f"LEVEL_{number}")
        self.lg.level_end({"level_key": f"LEVEL_{number}", "level_number": number, "status": "completed",
                           "ended_by": "target"})

    def test_discard_leaves_no_levels_row_but_keeps_trace(self):
        self.lg.level_start(7, "LEVEL_7")           # salah pilih level 7
        self.lg.pause()
        self.t += 3
        self.lg.cancel_pause()
        self.lg.level_discard()
        self._complete(1)                           # level benar sesudahnya
        self.lg.close("selesai", "")
        d = self.lg.session_dir
        lv = read(os.path.join(d, "levels.csv"))
        self.assertEqual([r["level_number"] for r in lv], ["1"])        # level 7 tidak tercatat
        self.assertEqual(lv[0]["attempt"], "2")                         # nomor attempt tidak dipakai ulang
        ev = read(os.path.join(d, "events.csv"))
        disc = [e for e in ev if e["type"] == "level_discard"]
        self.assertEqual(len(disc), 1)
        self.assertEqual((disc[0]["attempt"], disc[0]["level"]), ("1", "7"))
        meta = json.load(open(os.path.join(d, "session.json"), encoding="utf-8"))
        self.assertEqual(meta["discarded_levels"][0]["attempt"], 1)
        self.assertEqual(meta["discarded_levels"][0]["level"], 7)
        self.assertEqual(meta.get("rest_breaks", {}).get("count", 0), 0)   # jeda ini bukan istirahat

    def test_level_after_discard_is_tagged_with_its_own_level(self):
        self.lg.level_start(7, "LEVEL_7")
        self.lg.level_discard()
        self.lg.level_start(2, "LEVEL_2")
        self.lg.step({"gesture": "palm", "direction": "atas", "moved": True, "pos": (1, 2)})
        self.lg.close("selesai", "")
        ev = read(os.path.join(self.lg.session_dir, "events.csv"))
        step = [e for e in ev if e["type"] == "step"][0]
        self.assertEqual((step["level"], step["attempt"]), ("2", "2"))


if __name__ == "__main__":
    unittest.main()

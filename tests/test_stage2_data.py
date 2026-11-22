"""
Uji formulir sesi (logika), logger Tahap 2, dan gamifikasi (riwayat, personal best, leaderboard).
"""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))
from game_logger import FRAME_COLUMNS, GameSessionLogger  # noqa: E402
from progress_store import ProgressStore  # noqa: E402
from session_form import load_stage1_participants, validate_session_form  # noqa: E402

TODAY = date(2026, 11, 20)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def result(level, status, t, hc, ht, ended="target"):
    return {"level_key": f"LEVEL_{level}", "level_number": level, "status": status, "completion_time_s": t,
            "time_limit_s": 120, "hearts_collected": hc, "hearts_target": ht,
            "hcr_percent": 100.0 * min(hc, ht) / ht, "ended_by": ended}


class TmpDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestSessionForm(TmpDir):
    def test_side_from_stage1_and_nonparetic_uses_opposite_hand(self):
        os.makedirs(os.path.join(self.tmp, "s1"))
        with open(os.path.join(self.tmp, "s1", "participants.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["session_id", "participant", "sisi_paretik"])
            w.writeheader()
            w.writerow({"session_id": "x", "participant": "P03", "sisi_paretik": "kiri"})
        sides = load_stage1_participants(os.path.join(self.tmp, "s1"))
        info, err = validate_session_form({"participant": "p03", "hand_condition": "nonparetik", "camera": "1"}, sides, TODAY)
        self.assertEqual(err, [])
        self.assertEqual((info["participant"], info["sisi_paretik"], info["hand_side"]), ("P03", "kiri", "kanan"))
        self.assertEqual(info["camera"], 1)
        self.assertTrue(info["in_stage1"])

    def test_conflicting_side_and_bad_code_rejected(self):
        _, err = validate_session_form({"participant": "P03", "hand_condition": "paretik", "sisi_paretik": "kanan"},
                                       {"P03": "kiri"}, TODAY)
        self.assertTrue(any("berbeda" in e for e in err))
        _, err = validate_session_form({"participant": "Budi", "hand_condition": "paretik", "sisi_paretik": "kanan"}, {}, TODAY)
        self.assertTrue(any("P01-P99" in e for e in err))

    def test_p99_is_always_uji(self):
        info, _ = validate_session_form({"participant": "P99", "hand_condition": "paretik", "sisi_paretik": "kanan"}, {}, TODAY)
        self.assertTrue(info["uji"])


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class TestGameLogger(TmpDir):
    def make(self, cond="paretik"):
        self.clock = FakeClock()
        info = {"participant": "P03", "hand_condition": cond, "hand_side": "kiri", "sisi_paretik": "kiri",
                "tanggal": "2026-11-20", "uji": False}
        return GameSessionLogger(self.tmp, info, {"model_path": "m.keras"}, clock=self.clock,
                                 now=lambda: datetime(2026, 11, 20, 9, 0, 0))

    def test_full_flow(self):
        lg = self.make()
        self.assertEqual(lg.session_id, "P03_S2_20261120_090000_paretik")
        lg.level_start(1, "LEVEL_1")
        lms = [[0.1 * i, 0.2, -0.01] for i in range(21)]
        lg.frame({"t": 100.5, "frame_index": 1, "level": 1, "active": True, "detected": True, "landmarks": lms,
                  "handedness": "Right", "handedness_score": 0.98, "probs": [0.9, 0.05, 0.03, 0.02],
                  "state": "DWELL", "state_label": 0, "latency_ms": 18.2})
        lg.frame({"t": 100.53, "frame_index": 2, "level": 1, "active": True, "detected": False, "landmarks": None,
                  "probs": None, "state": "DWELL", "state_label": 0})
        lg.frame({"t": 100.56, "frame_index": 3, "level": None, "active": False, "detected": False})   # menu: dilewati
        lg.control_event({"type": "confirm", "t": 102.5, "label": 0, "gesture": "palm", "dwell_s": 2.0,
                          "confidence": 0.9, "level": 1})
        lg.step({"gesture": "palm", "direction": "atas", "moved": True, "pos": (320, 256)})
        self.clock.t = 110.0
        lg.pause()
        self.clock.t = 170.0
        lg.resume()
        lg.heart(1, (320, 192))
        self.clock.t = 175.0
        lg.level_end(result(1, "completed", 15.0, 1, 1))
        lg.update_level_notes(1, "Ya", "jari kaku")
        lg.close("pasien_berhenti", "")

        frames = read(os.path.join(lg.session_dir, "frames.csv"))
        self.assertEqual(len(frames), 2)
        self.assertEqual(list(frames[0].keys()), FRAME_COLUMNS)
        self.assertEqual(frames[0]["t_s"], "0.5")
        self.assertEqual(frames[0]["x1"], "0.1")
        self.assertEqual((frames[0]["pred"], frames[0]["attempt"]), ("0", "1"))
        self.assertEqual(frames[1]["detected"], "0")
        events = read(os.path.join(lg.session_dir, "events.csv"))
        self.assertEqual([e["type"] for e in events],
                         ["level_start", "confirm", "step", "pause", "resume", "heart", "level_end"])
        self.assertEqual(events[1]["t_s"], "2.5")
        levels = read(os.path.join(lg.session_dir, "levels.csv"))
        self.assertEqual((levels[0]["status"], levels[0]["keluhan"], levels[0]["catatan"]), ("completed", "Ya", "jari kaku"))
        self.assertEqual(levels[0]["t_end_s"], "75.0")
        with open(os.path.join(lg.session_dir, "session.json"), encoding="utf-8") as f:
            meta = json.load(f)
        self.assertEqual(meta["end_reason"], "pasien_berhenti")
        self.assertEqual(meta["rest_breaks"], {"count": 1, "total_s": 60.0})
        self.assertEqual(meta["model_path"], "m.keras")
        for name in ("frames.csv", "events.csv", "levels.csv", "session.json"):
            with open(os.path.join(lg.session_dir, name), encoding="utf-8") as f:
                self.assertNotIn("Budi", f.read())

    def test_cancel_pause_not_counted_as_rest(self):
        lg = self.make()
        lg.level_start(2, "LEVEL_2")
        lg.pause()
        self.clock.t += 30
        lg.cancel_pause()
        lg.close("lainnya", "x")
        with open(os.path.join(lg.session_dir, "session.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["rest_breaks"]["count"], 0)

    def test_writes_after_close_are_ignored(self):
        lg = self.make()
        lg.close("selesai")
        lg.frame({"t": 101, "frame_index": 1, "active": True, "detected": False})
        lg.close("selesai")                          # idempoten


class TestProgressStore(TmpDir):
    def add(self, store, p, cond, res, uji=False, when=datetime(2026, 11, 20, 9, 0)):
        sess = {"session_id": f"{p}_x", "participant": p, "hand_condition": cond, "hand_side": "kiri", "uji": uji}
        return store.add(sess, res, when)

    def test_personal_best_history_leaderboard(self):
        s = ProgressStore(self.tmp)
        self.add(s, "P01", "paretik", result(1, "completed", 80, 1, 1))
        self.assertTrue(s.is_new_personal_best("P01", "paretik", result(1, "completed", 60, 1, 1)))
        self.assertFalse(s.is_new_personal_best("P01", "paretik", result(1, "completed", 90, 1, 1)))
        self.add(s, "P01", "paretik", result(1, "completed", 60, 1, 1), when=datetime(2026, 11, 20, 9, 5))
        self.add(s, "P01", "paretik", result(2, "partially_completed", 120, 0, 1, "time"))
        self.add(s, "P02", "paretik", result(1, "completed", 50, 1, 1))
        self.add(s, "P02", "paretik", result(2, "completed", 100, 1, 1))
        self.add(s, "P04", "paretik", result(1, "not_completed", 120, 0, 1, "time"))
        self.add(s, "P99", "paretik", result(3, "completed", 10, 2, 2), uji=True)
        self.add(s, "P01", "nonparetik", result(3, "completed", 40, 2, 2))

        pb = s.personal_best("P01", "paretik")
        self.assertEqual(pb[1]["completion_time_s"], "60")
        self.assertEqual(pb[2]["status"], "partially_completed")
        hist = s.history("P01", "paretik")
        self.assertEqual(hist[0]["waktu"], "09:05:00")

        board = s.leaderboard("paretik")
        self.assertEqual([(b["participant"], b["level_achievement"]) for b in board],
                         [("P02", 2), ("P01", 1), ("P04", 0)])
        self.assertNotIn("P99", [b["participant"] for b in board])          # uji coba tidak masuk
        self.assertEqual(s.leaderboard("nonparetik")[0]["participant"], "P01")
        self.assertEqual(s.levels_attempted("P01", "paretik"), [1, 2])

    def test_zero_heart_not_completed_is_never_pb(self):
        s = ProgressStore(self.tmp)
        self.assertFalse(s.is_new_personal_best("P05", "paretik", result(1, "not_completed", 120, 0, 1, "time")))


if __name__ == "__main__":
    unittest.main()

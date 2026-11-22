"""
Uji evaluasi performa (code/game_metrics.py) dan konfigurasi level (settings.LEVELS).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))
import game_metrics as gm  # noqa: E402
from settings import LEVELS, LEVEL_ORDER  # noqa: E402


class TestMetrics(unittest.TestCase):
    def test_completion_status(self):
        self.assertEqual(gm.completion_status(2, 2), gm.COMPLETED)
        self.assertEqual(gm.completion_status(1, 3), gm.PARTIAL)
        self.assertEqual(gm.completion_status(0, 1), gm.NOT_COMPLETED)

    def test_hcr(self):
        self.assertEqual(gm.heart_completion_rate(1, 4), 25.0)
        self.assertEqual(gm.heart_completion_rate(5, 4), 100.0)   # dibatasi target
        with self.assertRaises(ValueError):
            gm.heart_completion_rate(1, 0)

    def test_level_achievement(self):
        res = [{"level_number": 1, "status": gm.COMPLETED},
               {"level_number": 2, "status": gm.COMPLETED},
               {"level_number": 3, "status": gm.PARTIAL}]
        self.assertEqual(gm.level_achievement(res), 2)
        self.assertEqual(gm.level_achievement([]), 0)

    def test_timer_excludes_pause(self):
        t = gm.LevelTimer()
        t.start(1000)
        t.pause(31000)                       # 30 s main
        self.assertEqual(t.elapsed_s(91000), 30.0)
        t.resume(91000)                      # jeda 60 s
        self.assertEqual(t.elapsed_s(101000), 40.0)
        self.assertEqual(t.paused_total_s(101000), 60.0)

    def test_result_time_up(self):
        r = gm.build_level_result("LEVEL_3", 3, 1, 2, 180.4, 180, "time")
        self.assertEqual(r["status"], gm.PARTIAL)
        self.assertEqual(r["completion_time_s"], 180)
        self.assertEqual(r["hcr_percent"], 50.0)

    def test_result_target(self):
        r = gm.build_level_result("LEVEL_1", 1, 1, 1, 42.25, 120, "target", {"gesture_steps": 7})
        self.assertEqual(r["status"], gm.COMPLETED)
        self.assertEqual(r["completion_time_s"], 42.25)
        self.assertEqual(r["gesture_steps"], 7)

    def test_format(self):
        self.assertEqual(gm.format_mmss(125.4), "02:05")


class TestLevelConfig(unittest.TestCase):
    def test_tables_3_9_and_3_10(self):
        hearts = [LEVELS[k]["hearts"] for k in LEVEL_ORDER]
        minutes = [LEVELS[k]["time_limit_s"] // 60 for k in LEVEL_ORDER]
        self.assertEqual(hearts, [2, 2, 2, 2, 3, 3, 4, 4])
        self.assertEqual(minutes, [2, 2, 3, 3, 4, 4, 5, 5])
        self.assertEqual([LEVELS[k]["number"] for k in LEVEL_ORDER], list(range(1, 9)))


if __name__ == "__main__":
    unittest.main()

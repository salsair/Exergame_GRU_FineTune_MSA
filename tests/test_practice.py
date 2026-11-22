"""Uji logika sesi latihan (code/practice.py, tanpa pygame)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))
try:
    import pygame  # noqa: F401
except ImportError:
    import types
    sys.modules["pygame"] = types.ModuleType("pygame")
from practice import CORRECT, WRONG, PracticeSession  # noqa: E402


class TestPractice(unittest.TestCase):
    def test_flow_correct_wrong_skip(self):
        p = PracticeSession(["palm", "fist", "grabbing", "thumb_index"], reps=2)
        self.assertEqual(p.on_confirm("grabbing", 2.0), WRONG)
        self.assertEqual(p.on_confirm("palm", 2.1), CORRECT)
        self.assertFalse(p.current_passed())
        p.on_confirm("palm", 1.9)
        self.assertTrue(p.current_passed())
        p.advance()
        self.assertEqual(p.current, "fist")
        p.skip_current()
        p.on_confirm("grabbing"); p.on_confirm("grabbing"); p.advance()
        p.on_confirm("thumb_index"); p.on_confirm("thumb_index"); p.advance()
        self.assertTrue(p.done)
        s = p.summary()
        self.assertEqual((s["palm"]["correct"], s["palm"]["wrong"], s["palm"]["accuracy"]), (2, 1, 0.667))
        self.assertEqual(s["palm"]["confused_with"], {"grabbing": 1})
        self.assertAlmostEqual(s["palm"]["mean_dwell_s"], 2.0)
        self.assertTrue(s["fist"]["skipped"] and not s["fist"]["passed"])
        self.assertFalse(p.all_passed())

    def test_restart_and_invalid(self):
        p = PracticeSession(reps=1)
        p.on_confirm("palm"); p.advance(); p.restart()
        self.assertEqual((p.index, p.items["palm"]["correct"]), (0, 0))
        with self.assertRaises(ValueError):
            PracticeSession(reps=0)


if __name__ == "__main__":
    unittest.main()

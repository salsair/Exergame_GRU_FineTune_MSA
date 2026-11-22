"""
Uji mesin keadaan gestur -> release -> gestur (code/gesture_control.py).
Jalankan dari folder akar proyek:  python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))
from gesture_control import DWELL, IDLE, WAIT_RELEASE, DwellReleaseController  # noqa: E402

PALM, FIST, THUMB, GRAB = 0, 1, 2, 3
DT = 1 / 30


def p(label, conf=0.9):
    rest = (1.0 - conf) / 3
    v = [rest] * 4
    v[label] = conf
    return v


class Sim:
    """Memberi frame 30 FPS ke controller dan mengumpulkan event."""

    def __init__(self, **cfg):
        base = dict(dwell_time_s=1.0, confidence_threshold=0.5, release_threshold=0.3,
                    release_time_s=0.2, dwell_grace_s=0.1)
        base.update(cfg)
        self.c = DwellReleaseController(**base)
        self.t = 0.0
        self.events = []

    def feed(self, probs, seconds):
        n = int(round(seconds / DT))
        for _ in range(n):
            self.events += self.c.update(self.t, probs)
            self.t += DT
        return self

    def of(self, kind):
        return [e for e in self.events if e["type"] == kind]


class TestDwellRelease(unittest.TestCase):
    def test_hold_confirms_once_then_requires_release(self):
        s = Sim().feed(p(PALM), 5.0)                     # ditahan 5 s tanpa dilepas
        self.assertEqual(len(s.of("confirm")), 1)        # hanya satu langkah
        self.assertEqual(s.c.state, WAIT_RELEASE)
        self.assertGreaterEqual(s.of("confirm")[0]["dwell_s"], 1.0)

    def test_gesture_release_gesture_gives_three_steps(self):
        s = Sim()
        for _ in range(3):
            s.feed(p(FIST), 1.2).feed(None, 0.4)         # gestur lalu lepas (tangan turun)
        self.assertEqual([e["label"] for e in s.of("confirm")], [FIST] * 3)
        self.assertEqual(len(s.of("release")), 3)
        self.assertEqual(s.c.state, IDLE)

    def test_release_by_low_confidence_of_same_class(self):
        s = Sim().feed(p(PALM), 1.2).feed(p(PALM, 0.2), 0.3).feed(p(PALM), 1.2)
        self.assertEqual(len(s.of("confirm")), 2)
        self.assertEqual(s.of("release")[0]["reason"], "low_confidence")

    def test_release_shorter_than_release_time_does_not_unlock(self):
        s = Sim().feed(p(PALM), 1.2).feed(None, 0.1).feed(p(PALM), 2.0)
        self.assertEqual(len(s.of("confirm")), 1)
        self.assertEqual(len(s.of("release")), 0)

    def test_switch_to_other_gesture_counts_as_release_then_new_step(self):
        s = Sim().feed(p(PALM), 1.2).feed(p(GRAB), 1.6)
        self.assertEqual([e["label"] for e in s.of("confirm")], [PALM, GRAB])
        self.assertEqual(s.of("release")[0]["reason"], "changed")

    def test_dwell_reset_when_gesture_not_held(self):
        s = Sim().feed(p(THUMB), 0.5).feed(None, 0.3)
        resets = s.of("dwell_reset")
        self.assertEqual(len(resets), 1)
        self.assertEqual(resets[0]["reason"], "lost")
        self.assertAlmostEqual(resets[0]["held_s"], 0.5, delta=DT * 1.5)
        self.assertEqual(len(s.of("confirm")), 0)

    def test_short_flicker_within_grace_does_not_reset(self):
        s = Sim(dwell_grace_s=0.1).feed(p(PALM), 0.5).feed(None, DT * 2).feed(p(PALM), 0.6)
        self.assertEqual(len(s.of("dwell_reset")), 0)
        self.assertEqual(len(s.of("confirm")), 1)

    def test_change_during_dwell_resets_and_starts_new_candidate(self):
        s = Sim().feed(p(PALM), 0.5).feed(p(FIST), 1.2)
        self.assertEqual(s.of("dwell_reset")[0]["reason"], "changed")
        self.assertEqual([e["label"] for e in s.of("confirm")], [FIST])

    def test_low_confidence_never_starts_dwell(self):
        s = Sim().feed(p(PALM, 0.45), 3.0)
        self.assertEqual(s.events, [])
        self.assertEqual(s.c.state, IDLE)

    def test_dwell_progress_and_reset_api(self):
        s = Sim().feed(p(PALM), 0.5)
        self.assertEqual(s.c.state, DWELL)
        self.assertAlmostEqual(s.c.dwell_progress(s.t), 0.5, delta=0.05)
        ev = s.c.reset(s.t, reason="pause")
        self.assertEqual(ev[0]["type"], "control_reset")
        self.assertEqual(s.c.state, IDLE)
        self.assertEqual(s.c.dwell_progress(s.t), 0.0)

    def test_invalid_config_rejected(self):
        with self.assertRaises(ValueError):
            DwellReleaseController(confidence_threshold=0.3, release_threshold=0.5)
        with self.assertRaises(ValueError):
            DwellReleaseController().update(0.0, [0.5, 0.5])

    def test_settings_control_config_is_valid(self):
        from settings import CONTROL_CONFIG
        c = DwellReleaseController.from_config(CONTROL_CONFIG)
        self.assertEqual(c.dwell_time_s, CONTROL_CONFIG["dwell_time_s"])


if __name__ == "__main__":
    unittest.main()

"""
Uji msa.py (Motion Stability Analysis).

Validasi LDLJ memakai nilai analitik: gerakan minimum-jerk lurus x(t) = A(10s^3 - 15s^4 + 6s^5),
s = t/T, memberi integral J^2 dt = 720 A^2 / T^5, sehingga LDLJ = -ln(720) = -6,579 untuk
amplitudo dan durasi berapa pun (D = A untuk lintasan lurus).
"""
import math
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import msa  # noqa: E402
from synthetic_data import hand_landmarks, make_stage2  # noqa: E402

LDLJ_MINJERK = -math.log(720)


def minjerk(A=200.0, T=1.0, fs=30.0, direction=(1.0, 0.3)):
    t = np.arange(0, T + 1e-9, 1 / fs)
    s = t / T
    x = A * (10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5)
    d = np.array(direction) / np.linalg.norm(direction)
    return t, np.outer(x, d) + np.array([300.0, 200.0])


class TestLDLJ(unittest.TestCase):
    def test_minimum_jerk_matches_analytic(self):
        t, p = minjerk()
        v, info = msa.ldlj(t, p)
        self.assertAlmostEqual(v, LDLJ_MINJERK, delta=0.3)
        self.assertAlmostEqual(info["D_px"], 200.0, delta=5)

    def test_dimensionless(self):
        base = msa.ldlj(*minjerk(A=200, T=1.0))[0]
        self.assertAlmostEqual(msa.ldlj(*minjerk(A=50, T=1.0))[0], base, delta=0.05)     # amplitudo
        self.assertAlmostEqual(msa.ldlj(*minjerk(A=200, T=1.8))[0], base, delta=0.3)     # durasi

    def test_less_smooth_is_lower(self):
        t, p = minjerk(T=1.2)
        smooth = msa.ldlj(t, p)[0]
        # tremor 7 Hz (di bawah fc? tidak: 7 Hz > 6 Hz, sebagian teredam), amplitudo 4 px
        trem = p + 4 * np.column_stack([np.sin(2 * np.pi * 4 * t), np.cos(2 * np.pi * 3 * t)])
        self.assertLess(msa.ldlj(t, trem)[0], smooth - 0.5)
        # dua sub-gerakan (berhenti di tengah)
        t1, p1 = minjerk(A=100, T=0.6)
        t2, p2 = minjerk(A=100, T=0.6)
        tt = np.concatenate([t1, t1[-1] + 1 / 30 + t2])
        pp = np.vstack([p1, p1[-1] + (p2 - p2[0])])
        self.assertLess(msa.ldlj(tt, pp)[0], smooth - 0.5)

    def test_gaps_and_exclusions(self):
        t, p = minjerk()
        q = p.copy()
        q[10:13] = np.nan                                   # celah 0,1 s -> diinterpolasi
        v, info = msa.ldlj(t, q)
        self.assertIsNotNone(v)
        self.assertEqual(info["missing_frames"], 3)
        q = p.copy()
        q[8:20] = np.nan                                    # celah 0,4 s -> ditolak
        self.assertEqual(msa.ldlj(t, q)[1]["reason"], "celah_deteksi")
        self.assertEqual(msa.ldlj(t[:6], p[:6])[1]["reason"], "segmen_pendek")
        still = np.tile([300.0, 200.0], (len(t), 1))
        self.assertEqual(msa.ldlj(t, still)[1]["reason"], "tanpa_gerakan")

    def test_filtfilt_preserves_slow_signal(self):
        b, a = msa.butter2_lowpass(6, 30)
        x = np.sin(2 * np.pi * 0.5 * np.arange(60) / 30)
        np.testing.assert_allclose(msa.filtfilt(b, a, x), x, atol=0.02)


class TestHoldMetrics(unittest.TestCase):
    def test_pose_consistency(self):
        rng = np.random.default_rng(0)
        h = hand_landmarks("palm", rng, noise=0)
        self.assertAlmostEqual(msa.pose_consistency(np.stack([h] * 10)), 0.0, places=9)
        # pergeseran dan pembesaran seluruh tangan bukan perubahan konfigurasi
        moved = np.stack([(h - h[0]) * (1 + 0.1 * k) + h[0] + 0.01 * k for k in range(10)])
        self.assertAlmostEqual(msa.pose_consistency(moved), 0.0, places=6)
        small = np.stack([h + rng.normal(0, 0.002, h.shape) for _ in range(30)])
        big = np.stack([h + rng.normal(0, 0.01, h.shape) for _ in range(30)])
        self.assertGreater(msa.pose_consistency(big), msa.pose_consistency(small) * 2)

    def test_hold_episodes(self):
        ev = [{"type": "dwell_start", "t_s": "1.0", "gesture": "palm", "label": "0"},
              {"type": "dwell_reset", "t_s": "1.8", "held_s": "0.65", "reason": "lost"},
              {"type": "dwell_start", "t_s": "2.0", "gesture": "palm", "label": "0"},
              {"type": "confirm", "t_s": "4.0", "dwell_s": "2.0"},
              {"type": "release", "t_s": "4.9", "hold_after_confirm_s": "0.6"}]
        eps = msa.hold_episodes(ev)
        self.assertEqual([e["outcome"] for e in eps], ["reset", "confirm"])
        self.assertEqual([e["T_dwell_s"] for e in eps], [0.65, 2.0])
        self.assertEqual(eps[1]["hold_after_confirm_s"], 0.6)

    def test_loss_runs(self):
        t = np.arange(20) / 30
        det = np.ones(20, bool)
        det[3:5] = False            # 2 frame: 0,067 s -> bukan interupsi
        det[8:14] = False           # 6 frame: 0,2 s -> interupsi
        det[18:] = False            # hilang sampai akhir level: 0,033 s -> bukan
        runs = msa.loss_runs(t, det, 0.15)
        self.assertEqual(len(runs), 1)
        self.assertAlmostEqual(runs[0][2], 0.2, places=6)


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.s2 = os.path.join(cls.tmp, "stage2")
        lv = [{"level": L, "hearts_target": 2, "hearts_collected": 2, "time_s": 60.0 + L, "time_limit_s": 120,
               "status": "completed", "ended_by": "target", "steps": 6} for L in (1, 2)]
        make_stage2(cls.s2, "P01", "paretik", "kanan", lv, seed=1, tremor=0.006,
                    start=datetime(2026, 11, 9, 10, 0, 0))
        make_stage2(cls.s2, "P01", "nonparetik", "kiri", lv, seed=2, tremor=0.0005,
                    start=datetime(2026, 11, 9, 11, 0, 0))
        make_stage2(cls.s2, "P99", "paretik", "kanan", lv, seed=3, uji=True, start=datetime(2026, 11, 9, 12, 0, 0))
        cls.out = os.path.join(cls.tmp, "msa")
        cls.info = msa.run(cls.s2, cls.out)
        import csv
        cls.rows = {}
        for n in ("msa_levels", "msa_episodes", "msa_transitions", "msa_interruptions", "msa_compare"):
            with open(os.path.join(cls.out, f"{n}.csv"), newline="", encoding="utf-8") as f:
                cls.rows[n] = list(csv.DictReader(f))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_uji_excluded_and_counts(self):
        self.assertEqual(self.info["n_sessions"], 2)
        self.assertEqual(len(self.rows["msa_levels"]), 4)
        self.assertNotIn("P99", {r["participant"] for r in self.rows["msa_levels"]})
        # 6 langkah per level -> 5 transisi per level
        self.assertEqual(self.info["n_transitions"], 4 * 5)
        self.assertGreater(self.info["n_transitions_valid"], 0)

    def test_traceable(self):
        for r in self.rows["msa_episodes"] + self.rows["msa_transitions"]:
            for k in ("participant", "session_id", "hand_condition", "level", "attempt"):
                self.assertNotEqual(r[k], "")

    def test_direction_paretik_vs_nonparetik(self):
        """Data sintetis: tangan 'paretik' diberi tremor dan lebih banyak hilang deteksi."""
        lv = {(r["hand_condition"]): r for r in self.rows["msa_levels"] if r["level"] == "1"}
        self.assertGreater(float(lv["paretik"]["pc_mean"]), float(lv["nonparetik"]["pc_mean"]))
        self.assertLess(float(lv["paretik"]["ts_ldlj_mean"]), float(lv["nonparetik"]["ts_ldlj_mean"]))

    def test_dwell_and_ci_consistent(self):
        for r in self.rows["msa_levels"]:
            resets = int(r["dwell_resets"])
            self.assertEqual(resets, int(r["dwell_resets_changed"]) + int(r["dwell_resets_lost"]) +
                             int(r["dwell_resets_low_conf"]) + int(r["dwell_resets_other"]))
            self.assertEqual(int(r["dwell_resets_other"]), 0)
            self.assertEqual(int(r["ci_count"]), int(r["ci_loss_runs"]) + int(r["dwell_resets_low_conf"]) + int(r["dwell_resets_other"]))
            self.assertEqual(int(r["dwell_resets_other"]), 0)
            self.assertLessEqual(float(r["dwell_mean_s"]), 2.2)
        cmp = self.rows["msa_compare"]
        self.assertEqual({r["level"] for r in cmp}, {"1", "2"})
        self.assertTrue(all(r["ts_ldlj_mean_paretik"] and r["ts_ldlj_mean_nonparetik"] for r in cmp))


if __name__ == "__main__":
    unittest.main()

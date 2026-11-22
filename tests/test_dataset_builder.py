"""
Uji dataset_builder.py dengan data Tahap 1 sintetis yang ditulis Stage1SessionWriter asli.
"""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import dataset_builder as db  # noqa: E402
from gesture_pipeline import GESTURE_LABELS, engineer_features  # noqa: E402
from synthetic_data import make_stage1  # noqa: E402


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestSampling(unittest.TestCase):
    def test_targets_10_per_trial(self):
        t = db.sample_targets(2.0, 5.0)
        self.assertEqual(len(t), 10)
        self.assertAlmostEqual(t[1], 0.2)
        self.assertAlmostEqual(t[-1], 1.8)

    def test_select_nearest_unique(self):
        rows = [{"t_trial_s": f"{k / 30:.6f}", "id": k} for k in range(60)]
        picked = db.select_frames(rows, db.sample_targets())
        ids = [r["id"] for _, _, r in picked]
        self.assertEqual(ids, [0, 6, 12, 18, 24, 30, 36, 42, 48, 54])

    def test_select_handles_irregular_fps(self):
        rows = [{"t_trial_s": f"{k / 24:.6f}", "id": k} for k in range(48)]   # kamera 24 FPS
        picked = db.select_frames(rows, db.sample_targets())
        gaps = [abs(float(r["t_trial_s"]) - t) for _, t, r in picked]
        self.assertEqual(len(picked), 10)
        self.assertLess(max(gaps), 1 / 48 + 1e-6)

    def test_qc_rules(self):
        lm = np.random.default_rng(0).random((21, 3))
        row = {"detected": "1"}
        row.update({c: str(v) for c, v in zip(db.LANDMARK_COLUMNS, lm.reshape(-1))})
        self.assertIsNotNone(db.landmarks_from_row(row)[0])
        self.assertEqual(db.landmarks_from_row(dict(row, detected="0"))[1], "not_detected")
        self.assertEqual(db.landmarks_from_row(dict(row, lm5_x=""))[1], "incomplete")
        self.assertEqual(db.landmarks_from_row(dict(row, lm5_x="nan"))[1], "incomplete")
        flat = {c: "0.5" for c in db.LANDMARK_COLUMNS}
        self.assertEqual(db.landmarks_from_row(dict(flat, detected="1"))[1], "degenerate")


class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.s1 = os.path.join(cls.tmp, "stage1")
        cls.codes = [f"P{i:02d}" for i in range(1, 6)]
        make_stage1(cls.s1, cls.codes + ["P99"], seed=1, drop_rate=0.1, redo_every=4)
        cls.out = os.path.join(cls.tmp, "dataset")
        cls.info = db.build_dataset(cls.s1, cls.out)
        cls.records = read(os.path.join(cls.out, "records.csv"))
        cls.qc = read(os.path.join(cls.out, "qc_trials.csv"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_p99_excluded_and_identity_not_read(self):
        self.assertNotIn("P99", {r["participant"] for r in self.records})
        self.assertEqual(self.info["participants"], self.codes)

    def test_only_accepted_trials(self):
        # 20 percobaan diterima per pasien; percobaan 'redo' tidak dipakai
        self.assertEqual(self.info["n_trials_accepted"], 20 * len(self.codes))
        self.assertTrue(all(q["attempt_id"].endswith("_a2") or q["attempt_id"].endswith("_a1") for q in self.qc))
        redo = [q for q in self.qc if q["attempt_id"].endswith("_a1")
                and any(o["attempt_id"] == q["attempt_id"].replace("_a1", "_a2") for o in self.qc)]
        self.assertEqual(redo, [])

    def test_counts_consistent(self):
        self.assertEqual(self.info["n_frames_sampled"], 10 * self.info["n_trials_accepted"])
        self.assertEqual(self.info["n_records"], len(self.records))
        self.assertEqual(self.info["n_records"] + self.info["n_excluded_qc"], self.info["n_frames_sampled"])
        self.assertGreater(self.info["n_excluded_qc"], 0)        # drop_rate 10 %
        for q in self.qc:
            excl = int(q["excluded_not_detected"]) + int(q["excluded_incomplete"]) + int(q["excluded_degenerate"])
            self.assertEqual(int(q["n_valid"]) + excl, int(q["n_sampled"]))

    def test_label_from_gesture_name(self):
        for r in self.records:
            self.assertEqual(GESTURE_LABELS[int(r["label"])], r["gesture"])

    def test_features_identical_to_pipeline(self):
        r = self.records[17]
        lm = np.array([float(r[c]) for c in db.LANDMARK_COLUMNS]).reshape(21, 3)
        f = np.array([float(r[c]) for c in db.FEATURE_COLUMNS])
        np.testing.assert_allclose(f, engineer_features(lm), atol=1e-6)

    def test_arrays(self):
        lm, x, y, sel = db.arrays_for(self.records, ["P01", "P02"])
        self.assertEqual(lm.shape[1:], (21, 3))
        self.assertEqual(x.shape, (len(sel), 76))
        self.assertEqual(len(y), len(sel))
        self.assertEqual({r["participant"] for r in sel}, {"P01", "P02"})


class TestSplit(unittest.TestCase):
    def test_15_patients_9_3_3(self):
        codes = [f"P{i:02d}" for i in range(1, 16)]
        s = db.make_split(codes, seed=42)
        self.assertEqual([len(s["groups"][k]) for k in db.SPLIT_NAMES], [9, 3, 3])
        self.assertEqual(db.validate_split(s, codes), [])
        self.assertEqual(s, dict(db.make_split(codes, seed=42), created_at=s["created_at"]))   # reproducible

    def test_no_overlap_detected(self):
        codes = ["P01", "P02", "P03"]
        bad = {"groups": {"train": ["P01", "P02"], "val": ["P02"], "test": ["P03"]}}
        self.assertTrue(any("dua kelompok" in p for p in db.validate_split(bad, codes)))
        missing = {"groups": {"train": ["P01"], "val": ["P02"], "test": []}}
        probs = db.validate_split(missing, codes)
        self.assertTrue(any("P03" in p for p in probs))
        self.assertTrue(any("test kosong" in p for p in probs))

    def test_save_refuses_invalid(self):
        tmp = tempfile.mkdtemp()
        try:
            with self.assertRaises(ValueError):
                db.save_split(tmp, {"groups": {"train": ["P01"], "val": ["P01"], "test": ["P02"]}}, ["P01", "P02"])
            ok = db.save_split(tmp, {"method": "manual", "groups": {"train": ["P01"], "val": ["P02"],
                                                                     "test": ["P03"]}}, ["P01", "P02", "P03"])
            self.assertEqual(db.load_split(tmp)["groups"], ok["groups"])
            json.dumps(db.load_split(tmp))
        finally:
            shutil.rmtree(tmp)


class TestStratifiedSplit(unittest.TestCase):
    SIDES10 = {"P01": "kiri", "P02": "kanan", "P03": "kiri", "P04": "kiri", "P05": "kanan",
               "P06": "kanan", "P07": "kiri", "P08": "kiri", "P09": "kanan", "P10": "kanan"}

    def count_sides(self, split, sides):
        return {k: (sum(sides[p] == "kiri" for p in v), sum(sides[p] == "kanan" for p in v))
                for k, v in split["groups"].items()}

    def test_10_patients_6_2_2_balanced_by_side(self):
        codes = sorted(self.SIDES10)
        for seed in range(20):                               # seimbang untuk seed mana pun
            s = db.make_split(codes, seed=seed, sides=self.SIDES10)
            self.assertEqual(s["method"], "terstratifikasi_sisi")
            self.assertEqual([len(s["groups"][k]) for k in db.SPLIT_NAMES], [6, 2, 2])
            self.assertEqual(db.validate_split(s, codes), [])
            self.assertEqual(self.count_sides(s, self.SIDES10),
                             {"train": (3, 3), "val": (1, 1), "test": (1, 1)})

    def test_reproducible_and_seed_changes_assignment(self):
        codes = sorted(self.SIDES10)
        a = db.make_split(codes, seed=42, sides=self.SIDES10)
        b = db.make_split(codes, seed=42, sides=self.SIDES10)
        self.assertEqual(a["groups"], b["groups"])
        self.assertTrue(any(db.make_split(codes, seed=k, sides=self.SIDES10)["groups"] != a["groups"]
                            for k in range(1, 10)))

    def test_15_patients_still_9_3_3_and_both_sides_in_val_test(self):
        codes = [f"P{i:02d}" for i in range(1, 16)]
        sides = {c: ("kiri" if i % 2 else "kanan") for i, c in enumerate(codes)}
        s = db.make_split(codes, seed=42, sides=sides)
        self.assertEqual([len(s["groups"][k]) for k in db.SPLIT_NAMES], [9, 3, 3])
        self.assertEqual(db.validate_split(s, codes), [])
        for k in ("val", "test"):
            self.assertEqual({sides[p] for p in s["groups"][k]}, {"kiri", "kanan"})

    def test_fallback_to_random_without_complete_sides(self):
        codes = sorted(self.SIDES10)
        part = {k: v for k, v in self.SIDES10.items() if k != "P03"}
        self.assertEqual(db.make_split(codes, seed=42, sides=part)["method"], "acak")
        self.assertEqual(db.make_split(codes, seed=42)["method"], "acak")

    def test_participant_sides_from_records(self):
        recs = [{"participant": "P01", "hand_side": "kiri"}, {"participant": "P01", "hand_side": "kiri"},
                {"participant": "P02", "hand_side": "kanan"}, {"participant": "P03", "hand_side": "?"}]
        self.assertEqual(db.participant_sides(recs), {"P01": "kiri", "P02": "kanan"})


if __name__ == "__main__":
    unittest.main()

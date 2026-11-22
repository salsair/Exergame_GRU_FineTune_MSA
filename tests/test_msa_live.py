"""
Uji MSA dalam game (analyse_session(only_attempt=...)): angkanya harus identik dengan analisis sesi penuh,
tahan terhadap baris frames.csv terakhir yang belum utuh (file sedang ditulis), dan tidak memengaruhi
hasil analisis offline. (Thread dan layar hasil di main.py diuji manual di PC.)
"""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import msa  # noqa: E402
from synthetic_data import make_stage2  # noqa: E402


class TestMsaLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        lv = [{"level": L, "hearts_target": 2, "hearts_collected": 2, "time_s": 60.0 + L, "time_limit_s": 120,
               "status": "completed", "ended_by": "target", "steps": 6} for L in (1, 2)]
        cls.sdir = make_stage2(os.path.join(cls.tmp, "s2"), "P01", "paretik", "kanan", lv, seed=1, tremor=0.004,
                               start=datetime(2026, 11, 9, 10, 0, 0))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_single_attempt_equals_full_session_row(self):
        full = msa.analyse_session(self.sdir)[0]
        for att in (1, 2):
            one = msa.analyse_session(self.sdir, only_attempt=att)[0]
            self.assertEqual(len(one), 1)
            ref = [r for r in full if r["attempt"] == att][0]
            self.assertEqual(one[0], ref)                    # semua kolom identik

    def test_partial_last_frame_row_is_ignored(self):
        path = os.path.join(self.sdir, "frames.csv")
        with open(path, "rb") as f:
            original = f.read()
        ref = msa.analyse_session(self.sdir, only_attempt=2)[0]
        try:
            with open(path, "ab") as f:
                f.write(b"99.5,2,0.5,0.4")                   # baris terpotong, belum utuh
            one = msa.analyse_session(self.sdir, only_attempt=2)[0]
            self.assertEqual(len(one), 1)
            self.assertEqual(one, ref)
        finally:
            with open(path, "wb") as f:
                f.write(original)

    def test_unknown_attempt_gives_no_rows(self):
        self.assertEqual(msa.analyse_session(self.sdir, only_attempt=99)[0], [])


if __name__ == "__main__":
    unittest.main()

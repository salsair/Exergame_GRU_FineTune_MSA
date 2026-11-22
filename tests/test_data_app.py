"""
Uji aplikasi data (code/data_app.py): API, keamanan dasar, privasi, dan ekspor.
Server dijalankan di thread dengan data sintetis.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import data_app as app  # noqa: E402
from synthetic_data import make_demo  # noqa: E402

SECRET = "NAMA_RAHASIA_PASIEN"


class TestDataApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.data = os.path.join(cls.tmp, "data")
        make_demo(cls.data, n_patients=6, seed=3)
        with open(os.path.join(cls.data, "stage1", "kunci_identitas.csv"), "w", encoding="utf-8") as f:
            f.write(f"session_id,participant,nama,tanggal\nP01_S1_20261102_090000,P01,{SECRET},2026-11-02\n")
        os.makedirs(os.path.join(cls.tmp, "model", "GRU"))
        cls.httpd, cls.url = app.serve(cls.data, os.path.join(cls.tmp, "model"), cls.tmp, port=app.free_port(8840),
                                       open_browser=False)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.seen = []

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp)

    def req(self, path, body=None, host=None, raw=False):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.url.rstrip("/") + path, data=data,
                                   headers={"Content-Type": "application/json"} | ({"Host": host} if host else {}))
        try:
            with urllib.request.urlopen(r) as resp:
                b = resp.read()
                self.seen.append(b)
                return resp.status, (b if raw else json.loads(b))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_1_pages_and_overview(self):
        code, html = self.req("/", raw=True)
        self.assertEqual(code, 200)
        self.assertIn(b"Data Penelitian", html)
        code, o = self.req("/api/overview")
        self.assertEqual(o["stage1"]["participants"], 6)
        self.assertEqual(o["stage2"]["participants"], 3)
        self.assertFalse(o["dataset"]["built"])

    def test_2_build_split_flow(self):
        code, info = self.req("/api/dataset/build", {})
        self.assertEqual(code, 200)
        self.assertEqual(info["n_participants"], 6)
        code, bad = self.req("/api/split/save", {"groups": {"train": ["P01"], "val": ["P01"], "test": ["P02"]}})
        self.assertEqual(code, 400)
        code, sp = self.req("/api/split/random", {"seed": 7})
        self.assertEqual([len(sp["groups"][k]) for k in ("train", "val", "test")], [4, 1, 1])
        code, saved = self.req("/api/split/save", sp)
        self.assertEqual(code, 200)
        code, ds = self.req("/api/dataset")
        self.assertEqual(ds["split_problems"], [])
        self.assertEqual(sum(r["records"] for r in ds["split_table"]), ds["info"]["n_records"])

    def test_3_stage1_detail_and_trial(self):
        code, s1 = self.req("/api/stage1")
        sid = s1["sessions"][0]["session_id"]
        code, d = self.req(f"/api/stage1/session?id={sid}")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(d["trials"]), 20)
        code, t = self.req(f"/api/stage1/trial?id={sid}&attempt=palm_r1_a1")
        self.assertEqual(sum(1 for f in t["frames"] if f["sampled"] is not None), 10)

    def test_4_security(self):
        self.assertEqual(self.req("/api/stage1/session?id=../../etc/passwd")[0], 404)
        self.assertEqual(self.req("/api/overview", host="contoh.com")[0], 403)
        self.assertEqual(self.req("/api/export/tidak_ada.csv")[0], 404)
        self.assertEqual(self.req("/api/job/evaluate", {"run_id": "../x"})[0], 400)

    def test_5_stage2(self):
        code, s2 = self.req("/api/stage2")
        self.assertEqual(len(s2["sessions"]), 6)
        lv = s2["levels"][0]
        self.assertIn("detection_rate", lv)
        self.assertTrue(all(r["frames"] > 0 for r in s2["levels"]))
        cmp = s2["compare"]
        self.assertTrue(any(r["completion_time_s_paretik"] is not None and r["completion_time_s_nonparetik"] is not None
                            for r in cmp))

    def test_5b_msa(self):
        code, m = self.req("/api/msa")
        self.assertFalse(m["computed"])
        code, r = self.req("/api/msa/run", {})
        self.assertEqual(code, 200)
        self.assertEqual(r["n_sessions"], 6)
        code, m = self.req("/api/msa")
        self.assertTrue(m["computed"])
        self.assertFalse(m["stale"])
        self.assertEqual(len(m["levels"]), r["n_levels"])
        self.assertIsInstance(m["levels"][0]["ci_count"], float)
        self.assertTrue(any(c["ts_ldlj_mean_paretik"] is not None for c in m["compare"]))
        code, o = self.req("/api/overview")
        self.assertTrue(o["msa"]["computed"])

    def test_6_exports(self):
        code, ex = self.req("/api/exports")
        for name in ex:
            code, body = self.req(f"/api/export/{name}.csv", raw=True)
            self.assertEqual(code, 200, name)
            self.assertTrue(body.startswith("﻿".encode()))
        code, body = self.req("/api/export/tahap2_level.xlsx", raw=True)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(body)).testzip(), None)
        try:
            import openpyxl
        except ImportError:
            return
        wb = openpyxl.load_workbook(io.BytesIO(body))
        ws = wb.active
        head = [c.value for c in ws[1]]
        self.assertIn("completion_time_s", head)
        col = head.index("completion_time_s")
        self.assertIsInstance(ws.cell(2, col + 1).value, (int, float))     # angka, bukan teks
        code, body = self.req("/api/export/semua.xlsx", raw=True)
        wb = openpyxl.load_workbook(io.BytesIO(body))
        self.assertGreaterEqual(len(wb.sheetnames), 10)

    def test_9_never_exposes_names(self):
        for b in self.seen:
            self.assertNotIn(SECRET.encode(), b)
        for name in app.EXPORTS:
            self.req(f"/api/export/{name}.xlsx", raw=True)
        for b in self.seen:
            self.assertNotIn(SECRET.encode(), b)


class TestXlsxWriter(unittest.TestCase):
    def test_types_and_escaping(self):
        b = app.to_xlsx_bytes([("uji", ["a", "b", "c"], [{"a": 1, "b": "x<&>\"", "c": "0.25"}, {"a": None, "b": True}])])
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl tidak terpasang")
        ws = openpyxl.load_workbook(io.BytesIO(b)).active
        self.assertEqual([c.value for c in ws[2]], [1, 'x<&>"', 0.25])
        self.assertEqual(ws.cell(3, 2).value, "ya")


if __name__ == "__main__":
    unittest.main()

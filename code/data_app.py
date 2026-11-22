r"""
data_app.py - Aplikasi Data Penelitian
======================================
Aplikasi lokal untuk melihat, mengolah, dan mengekspor data Tahap 1 dan Tahap 2 tanpa
command prompt. Jalankan dengan klik dua kali "Buka Aplikasi Data.bat" di folder proyek,
atau:  python code\data_app.py

  - Server hanya mendengarkan 127.0.0.1 (tidak bisa diakses komputer lain).
  - Hanya pustaka bawaan Python + numpy (sudah terpasang untuk game). Tidak ada dependensi baru.
  - kunci_identitas.csv (nama pasien) TIDAK PERNAH dibaca. Yang ditampilkan hanya kode partisipan.
  - Fine tuning dan evaluasi dijalankan sebagai proses terpisah (finetune_gru.py,
    evaluate_models.py) dan log-nya ditampilkan di aplikasi.

Menu: Ringkasan | Tahap 1 | Dataset & Split | Model | Tahap 2 | Ekspor
"""

import argparse
import csv
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CODE_DIR)
import dataset_builder as db  # noqa: E402
import msa  # noqa: E402
from gesture_pipeline import GESTURE_LABELS  # noqa: E402

WEB_DIR = os.path.join(CODE_DIR, "data_app_web")
APP_VERSION = "data-app 1.0"
SESSION_ID_RE = re.compile(r"^P\d{2}_S[12]_\d{8}_\d{6}(_(paretik|nonparetik))?$")
RUN_ID_RE = re.compile(r"^FT_\d{8}_\d{6}$")
NEVER_READ = {"kunci_identitas.csv"}


# ----------------------------------------------------------------------------
# Utilitas
# ----------------------------------------------------------------------------
def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fnum(x, default=None):
    try:
        v = float(x)
        return v if v == v else default
    except (TypeError, ValueError):
        return default


def to_csv_bytes(columns, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})
    return ("﻿" + buf.getvalue()).encode("utf-8")          # BOM: Excel membaca UTF-8 dengan benar


def _xml(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def to_xlsx_bytes(sheets):
    """
    Penulis .xlsx minimal (tanpa openpyxl). sheets: [(nama, kolom, baris_dict), ...].
    Angka disimpan sebagai angka agar bisa dihitung di Excel.
    """
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(sheets)))
                   + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{_xml(n[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                             for i, (n, _, _) in enumerate(sheets))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                             for i in range(len(sheets)))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font>'
                   '<font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                   '</styleSheet>')
        for i, (_, cols, rows) in enumerate(sheets):
            parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                     '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/>'
                     '</sheetView></sheetViews><sheetData>']
            parts.append('<row r="1">' + "".join(f'<c r="{_col(j)}1" t="inlineStr" s="1"><is><t>{_xml(c)}</t></is></c>'
                                                for j, c in enumerate(cols)) + "</row>")
            for ri, r in enumerate(rows, start=2):
                cells = []
                for j, c in enumerate(cols):
                    v = r.get(c)
                    if v is None or v == "":
                        continue
                    ref = f"{_col(j)}{ri}"
                    if isinstance(v, bool):
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{"ya" if v else "tidak"}</t></is></c>')
                        continue
                    num = v if isinstance(v, (int, float)) else (fnum(v) if re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", str(v)) else None)
                    if num is not None:
                        cells.append(f'<c r="{ref}"><v>{num}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{_xml(v)}</t></is></c>')
                parts.append(f'<row r="{ri}">' + "".join(cells) + "</row>")
            parts.append("</sheetData></worksheet>")
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", "".join(parts))
    return out.getvalue()


# ----------------------------------------------------------------------------
# Akses data (semua path diturunkan dari folder data; id divalidasi)
# ----------------------------------------------------------------------------
class DataStore:
    def __init__(self, data_root, model_root, project_root):
        self.data_root = os.path.abspath(data_root)
        self.stage1_dir = os.path.join(self.data_root, "stage1")
        self.stage2_dir = os.path.join(self.data_root, "stage2")
        self.dataset = os.path.join(self.data_root, "dataset")
        self.model_root = os.path.abspath(model_root)
        self.ft_root = os.path.join(self.model_root, "finetune")
        self.msa_dir = os.path.join(self.data_root, "msa")
        self.project_root = os.path.abspath(project_root)
        self._cache = {}

    # -- cache sederhana berbasis mtime -------------------------------------
    def _cached(self, key, paths, fn):
        stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in paths)
        hit = self._cache.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
        val = fn()
        self._cache[key] = (stamp, val)
        return val

    def _session_dir(self, root, session_id):
        if not SESSION_ID_RE.match(session_id or ""):
            raise KeyError("id sesi tidak valid")
        d = os.path.join(root, session_id[:3], session_id)
        if not os.path.isfile(os.path.join(d, "session.json")):
            raise KeyError("sesi tidak ditemukan")
        return d

    # -- Tahap 1 ------------------------------------------------------------
    def stage1_sessions(self):
        rows = []
        for sdir in db.find_sessions(self.stage1_dir):
            s = self._cached(("s1sum", sdir), [os.path.join(sdir, "trials.csv"), os.path.join(sdir, "session.json")],
                             lambda d=sdir: db.session_summary(d))
            r = dict(s)
            for g in GESTURE_LABELS:
                r[f"diterima_{g}"] = s["accepted_per_gesture"].get(g, 0)
            r.pop("accepted_per_gesture", None)
            r.pop("camera_actual", None)
            rows.append(r)
        return rows

    def stage1_registry(self):
        reg = read_csv(os.path.join(self.stage1_dir, "participants.csv"))
        return [{k: v for k, v in r.items() if k != "nama"} for r in reg]

    def stage1_session(self, session_id):
        d = self._session_dir(self.stage1_dir, session_id)
        meta, trials, frames = db.load_session(d)
        safe_meta = {k: meta.get(k) for k in ("session_id", "participant", "hand_status", "hand_side", "started_at",
                                              "ended_at", "end_reason", "camera_actual", "protocol", "app_version")}
        out_trials = []
        for t in trials:
            fr = frames.get(t["attempt_id"], [])
            hs = Counter(r.get("handedness_label", "") for r in fr if r.get("detected") == "1")
            out_trials.append({k: t.get(k) for k in ("attempt_id", "gesture", "repetition", "attempt", "decision",
                                                     "accepted", "gesture_form", "n_frames", "n_detected",
                                                     "detection_rate", "effective_fps", "duration_s", "note")}
                              | {"handedness": ", ".join(f"{k} {v}" for k, v in hs.most_common() if k)})
        return {"meta": safe_meta, "trials": out_trials}

    def stage1_trial_frames(self, session_id, attempt_id):
        d = self._session_dir(self.stage1_dir, session_id)
        meta, trials, frames = db.load_session(d)
        rows = frames.get(attempt_id)
        if rows is None:
            raise KeyError("percobaan tidak ditemukan")
        hold = float((meta.get("protocol") or {}).get("hold_seconds", db.DEFAULT_HOLD_S))
        picked = {id(r): k for k, _, r in db.select_frames(rows, db.sample_targets(hold))}
        out = []
        for r in sorted(rows, key=lambda r: float(r["t_trial_s"])):
            lm, why = db.landmarks_from_row(r)
            out.append({"t": fnum(r["t_trial_s"]), "sampled": picked.get(id(r)), "qc": why or "ok",
                        "lm": None if lm is None else [[round(v, 4) for v in p] for p in lm.tolist()]})
        return {"attempt_id": attempt_id, "frames": out}

    # -- Dataset ------------------------------------------------------------
    def dataset_state(self):
        info = read_json(os.path.join(self.dataset, "dataset_info.json"))
        if not info:
            return {"built": False}
        split = db.load_split(self.dataset)
        summary = read_csv(os.path.join(self.dataset, "qc_summary.csv"))
        res = {"built": True, "info": {k: v for k, v in info.items() if k != "sources"}, "qc_summary": summary,
               "split": split, "split_table": None, "split_problems": []}
        if split:
            recs = self.records()
            res["split_problems"] = db.validate_split(split, info.get("participants", []))
            res["split_table"] = db.split_table(recs, split) if not res["split_problems"] else None
        return res

    def records(self):
        path = os.path.join(self.dataset, "records.csv")
        return self._cached("records", [path], lambda: db.load_records(self.dataset) if os.path.exists(path) else [])

    def build_dataset(self, include_p99=False):
        info = db.build_dataset(self.stage1_dir, self.dataset, exclude_codes=() if include_p99 else db.EXCLUDED_CODES_DEFAULT)
        return {k: v for k, v in info.items() if k != "sources"}

    # -- Model --------------------------------------------------------------
    def model_runs(self):
        runs = []
        if os.path.isdir(self.ft_root):
            for rid in sorted(os.listdir(self.ft_root), reverse=True):
                d = os.path.join(self.ft_root, rid)
                if not (RUN_ID_RE.match(rid) and os.path.isdir(d)):
                    continue
                cfg = read_json(os.path.join(d, "run_config.json"))
                hist = read_csv(os.path.join(d, "history.csv"))
                ev = read_json(os.path.join(d, "evaluation", "evaluation.json"))
                runs.append({"run_id": rid, "complete": cfg is not None,
                             "has_model": os.path.exists(os.path.join(d, "gru_ft.keras")),
                             "config": cfg, "history": hist, "evaluation": ev})
        return runs

    def baseline_models(self):
        d = os.path.join(self.model_root, "GRU")
        return sorted(os.path.join("model", "GRU", f) for f in os.listdir(d) if f.endswith(".keras")) \
            if os.path.isdir(d) else []

    # -- Tahap 2 ------------------------------------------------------------
    def stage2_session_dirs(self):
        out = []
        if not os.path.isdir(self.stage2_dir):
            return out
        for code in sorted(os.listdir(self.stage2_dir)):
            pdir = os.path.join(self.stage2_dir, code)
            if os.path.isdir(pdir):
                for sid in sorted(os.listdir(pdir)):
                    if os.path.isfile(os.path.join(pdir, sid, "session.json")):
                        out.append(os.path.join(pdir, sid))
        return out

    def _stage2_session_stats(self, d):
        meta = read_json(os.path.join(d, "session.json"), {})
        levels = read_csv(os.path.join(d, "levels.csv"))
        events = read_csv(os.path.join(d, "events.csv"))
        ev_by = defaultdict(Counter)
        for e in events:
            ev_by[(e.get("attempt"), e.get("level"))][e.get("type")] += 1
        frame_stats = defaultdict(lambda: [0, 0])
        fpath = os.path.join(d, "frames.csv")
        if os.path.exists(fpath):
            with open(fpath, newline="", encoding="utf-8") as f:
                rdr = csv.reader(f)
                head = next(rdr, [])
                ia, idet = head.index("attempt") if "attempt" in head else None, head.index("detected") if "detected" in head else None
                for row in rdr:
                    if ia is None or idet is None or len(row) <= max(ia, idet):
                        continue
                    s = frame_stats[row[ia]]
                    s[0] += 1
                    s[1] += row[idet] == "1"
        lv_rows = []
        for r in levels:
            c = ev_by.get((r.get("attempt"), r.get("level_number")), Counter())
            fs = frame_stats.get(r.get("attempt"), [0, 0])
            lv_rows.append({
                "session_id": r.get("session_id"), "participant": r.get("participant"),
                "hand_condition": r.get("hand_condition"), "hand_side": r.get("hand_side"),
                "uji": bool(meta.get("uji")), "tanggal": meta.get("tanggal") or (meta.get("started_at") or "")[:10],
                "attempt": int(fnum(r.get("attempt"), 0)), "level": int(fnum(r.get("level_number"), 0)),
                "status": r.get("status"), "completion_time_s": fnum(r.get("completion_time_s")),
                "time_limit_s": fnum(r.get("time_limit_s")), "hearts_collected": int(fnum(r.get("hearts_collected"), 0)),
                "hearts_target": int(fnum(r.get("hearts_target"), 0)), "hcr_percent": fnum(r.get("hcr_percent")),
                "ended_by": r.get("ended_by"), "paused_s": fnum(r.get("paused_s")),
                "gesture_steps": int(fnum(r.get("gesture_steps"), 0)), "blocked_steps": int(fnum(r.get("blocked_steps"), 0)),
                "confirmed_gestures": int(fnum(r.get("confirmed_gestures"), 0)),
                "dwell_resets": int(fnum(r.get("dwell_resets"), 0)), "releases": int(fnum(r.get("releases"), 0)),
                "mean_dwell_s": fnum(r.get("mean_dwell_s")),
                "frames": fs[0], "frames_detected": fs[1],
                "detection_rate": round(fs[1] / fs[0], 4) if fs[0] else None,
                "keluhan": r.get("keluhan"), "catatan": r.get("catatan"),
            })
        sess = {
            "session_id": meta.get("session_id"), "participant": meta.get("participant"),
            "hand_condition": meta.get("hand_condition"), "hand_side": meta.get("hand_side"),
            "uji": bool(meta.get("uji")), "started_at": meta.get("started_at"), "ended_at": meta.get("ended_at"),
            "end_reason": meta.get("end_reason"), "end_note": meta.get("end_note"),
            "rest_count": (meta.get("rest_breaks") or {}).get("count"),
            "rest_total_s": (meta.get("rest_breaks") or {}).get("total_s"),
            "levels_played": len(levels),
            "level_achievement": max([x["level"] for x in lv_rows if x["status"] == "completed"], default=0),
            "practice_passed": _practice_passed(meta),
            "model": meta.get("model_path") or meta.get("model"),
        }
        return sess, lv_rows

    def stage2(self):
        sessions, levels = [], []
        for d in self.stage2_session_dirs():
            s, lv = self._cached(("s2", d), [os.path.join(d, f) for f in ("session.json", "levels.csv", "events.csv",
                                                                            "frames.csv")],
                                 lambda d=d: self._stage2_session_stats(d))
            sessions.append(s)
            levels.extend(lv)
        return sessions, levels

    # -- MSA ----------------------------------------------------------------
    def msa_state(self):
        info = read_json(os.path.join(self.msa_dir, "msa_info.json"))
        if not info:
            return {"computed": False}
        num = lambda rows: [{k: (fnum(v) if fnum(v) is not None and k not in ("session_id", "participant",
                             "hand_condition", "hand_side", "status", "gesture", "from_gesture", "to_gesture")
                             else (v if v != "" else None)) for k, v in r.items()} for r in rows]
        # sesi yang lebih baru dari hasil MSA -> perlu dihitung ulang
        newest = max([os.path.getmtime(os.path.join(d, "levels.csv")) for d in msa.find_sessions(self.stage2_dir)]
                     or [0])
        stale = newest > os.path.getmtime(os.path.join(self.msa_dir, "msa_info.json"))
        return {"computed": True, "stale": stale, "info": info,
                "levels": num(read_csv(os.path.join(self.msa_dir, "msa_levels.csv"))),
                "compare": num(read_csv(os.path.join(self.msa_dir, "msa_compare.csv")))}

    def run_msa(self, include_uji=False):
        return msa.run(self.stage2_dir, self.msa_dir, include_uji)

    def stage2_compare(self, include_uji=False):
        """Per pasien x level: percobaan TERAKHIR tangan paretik vs nonparetik (pembanding intra-pasien)."""
        _, levels = self.stage2()
        last = {}
        for r in sorted(levels, key=lambda r: (r["session_id"] or "", r["attempt"])):
            if r["uji"] and not include_uji:
                continue
            last[(r["participant"], r["level"], r["hand_condition"])] = r
        out = []
        for p, lv in sorted({(k[0], k[1]) for k in last}):
            a, b = last.get((p, lv, "paretik")), last.get((p, lv, "nonparetik"))
            row = {"participant": p, "level": lv}
            for tag, r in (("paretik", a), ("nonparetik", b)):
                for k in ("status", "completion_time_s", "hcr_percent", "dwell_resets", "confirmed_gestures",
                          "detection_rate", "mean_dwell_s"):
                    row[f"{k}_{tag}"] = r.get(k) if r else None
            out.append(row)
        return out


def _practice_passed(meta):
    pr = meta.get("practice") or []
    if not pr:
        return None
    summ = pr[-1].get("summary") or {}
    return sum(1 for v in summ.values() if isinstance(v, dict) and v.get("passed"))


# ----------------------------------------------------------------------------
# Proses latar (fine tuning / evaluasi)
# ----------------------------------------------------------------------------
class JobRunner:
    def __init__(self, project_root):
        self.project_root = project_root
        self.job = None
        self.lock = threading.Lock()

    def start(self, kind, args):
        with self.lock:
            if self.job and self.job["status"] == "berjalan":
                raise RuntimeError("Masih ada proses yang berjalan")
            script = {"finetune": "finetune_gru.py", "evaluate": "evaluate_models.py"}[kind]
            cmd = [sys.executable, "-u", os.path.join(CODE_DIR, script)] + args
            env = dict(os.environ, PYTHONIOENCODING="utf-8", TF_CPP_MIN_LOG_LEVEL="2")
            proc = subprocess.Popen(cmd, cwd=self.project_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace", env=env)
            self.job = {"id": int(time.time() * 1000), "kind": kind, "cmd": " ".join(cmd[2:]), "status": "berjalan",
                        "lines": [], "started": datetime.now().isoformat(timespec="seconds"), "returncode": None,
                        "proc": proc}
            threading.Thread(target=self._pump, args=(self.job,), daemon=True).start()
            return self.public()

    def _pump(self, job):
        for line in job["proc"].stdout:
            job["lines"].append(line.rstrip("\n"))
            if len(job["lines"]) > 4000:
                del job["lines"][:1000]
        job["returncode"] = job["proc"].wait()
        job["status"] = "selesai" if job["returncode"] == 0 else "gagal"

    def stop(self):
        if self.job and self.job["status"] == "berjalan":
            self.job["proc"].terminate()
            self.job["status"] = "dihentikan"
        return self.public()

    def public(self):
        if not self.job:
            return None
        return {k: v for k, v in self.job.items() if k != "proc"}


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
EXPORTS = {
    "tahap1_sesi": "Tahap 1 - ringkasan sesi",
    "tahap1_partisipan": "Tahap 1 - registry partisipan (tanpa nama)",
    "tahap1_percobaan": "Tahap 1 - semua percobaan",
    "dataset_qc": "Dataset - QC per pasien",
    "dataset_qc_percobaan": "Dataset - QC per percobaan",
    "dataset_split": "Dataset - pembagian pasien",
    "dataset_records": "Dataset - records (fitur 76)",
    "model_ringkasan": "Model - metrik evaluasi",
    "model_per_kelas": "Model - metrik per kelas",
    "model_per_pasien": "Model - akurasi per pasien",
    "tahap2_sesi": "Tahap 2 - ringkasan sesi",
    "tahap2_level": "Tahap 2 - hasil per level",
    "tahap2_perbandingan": "Tahap 2 - paretik vs nonparetik",
    "msa_level": "MSA - ringkasan per level",
    "msa_episode": "MSA - episode pemertahanan (PC, dwell)",
    "msa_transisi": "MSA - segmen transisi (LDLJ)",
    "msa_interupsi": "MSA - kejadian Control Interruptions",
    "msa_perbandingan": "MSA - paretik vs nonparetik",
}


def export_table(store, name, include_uji=False):
    """(kolom, baris) untuk satu tabel ekspor."""
    if name == "tahap1_sesi":
        rows = store.stage1_sessions()
    elif name == "tahap1_partisipan":
        rows = store.stage1_registry()
    elif name == "tahap1_percobaan":
        rows = []
        for s in store.stage1_sessions():
            for t in store.stage1_session(s["session_id"])["trials"]:
                rows.append({"session_id": s["session_id"], "participant": s["participant"], **t})
    elif name == "dataset_qc":
        rows = read_csv(os.path.join(store.dataset, "qc_summary.csv"))
    elif name == "dataset_qc_percobaan":
        rows = read_csv(os.path.join(store.dataset, "qc_trials.csv"))
    elif name == "dataset_split":
        st = store.dataset_state()
        rows = st.get("split_table") or []
    elif name == "dataset_records":
        rows = store.records()
        return db.RECORD_COLUMNS, rows
    elif name.startswith("model_"):
        rows = []
        for run in store.model_runs():
            ev = run.get("evaluation")
            if not ev:
                continue
            for m in ev["models"]:
                base = {"run_id": run["run_id"], "model": m["model"]}
                if name == "model_ringkasan":
                    rows.append(base | {k: m[k] for k in ("n", "accuracy", "precision_weighted", "recall_weighted",
                                                          "f1_weighted")}
                                | {"best_val_accuracy": ((run.get("config") or {}).get("result") or {}).get("best_val_accuracy")})
                elif name == "model_per_kelas":
                    rows += [base | {"kelas": k} | v for k, v in m["per_class"].items()]
                else:
                    rows += [base | {"participant": p} | v for p, v in m["per_patient"].items()]
    elif name == "tahap2_sesi":
        rows = [s for s in store.stage2()[0] if include_uji or not s["uji"]]
    elif name == "tahap2_level":
        rows = [r for r in store.stage2()[1] if include_uji or not r["uji"]]
    elif name == "tahap2_perbandingan":
        rows = store.stage2_compare(include_uji)
    elif name.startswith("msa_"):
        fname = {"msa_level": "msa_levels", "msa_episode": "msa_episodes", "msa_transisi": "msa_transitions",
                 "msa_interupsi": "msa_interruptions", "msa_perbandingan": "msa_compare"}[name]
        rows = read_csv(os.path.join(store.msa_dir, fname + ".csv"))
    else:
        raise KeyError("ekspor tidak dikenal")
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    return cols or ["(kosong)"], rows


def make_handler(store, jobs):
    class Handler(BaseHTTPRequestHandler):
        server_version = APP_VERSION

        def log_message(self, fmt, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
            if isinstance(body, (dict, list)) or body is None:
                body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _err(self, code, msg):
            self._send(code, {"error": msg})

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}") if n else {}

        def _local_only(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self._local_only():
                return self._err(403, "hanya lokal")
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            path = u.path
            try:
                if path in ("/", "/index.html"):
                    with open(os.path.join(WEB_DIR, "index.html"), "rb") as f:
                        return self._send(200, f.read(), "text/html; charset=utf-8")
                if path == "/api/overview":
                    s1 = store.stage1_sessions()
                    s2s, s2l = store.stage2()
                    ds = store.dataset_state()
                    runs = store.model_runs()
                    return self._send(200, {
                        "data_root": store.data_root, "app_version": APP_VERSION,
                        "stage1": {"participants": len({s["participant"] for s in s1 if not s["uji"]}),
                                   "sessions": len(s1), "accepted": sum(s["n_accepted"] for s in s1 if not s["uji"]),
                                   "uji_sessions": sum(1 for s in s1 if s["uji"])},
                        "dataset": {"built": ds["built"], "n_records": (ds.get("info") or {}).get("n_records"),
                                    "n_participants": (ds.get("info") or {}).get("n_participants"),
                                    "split_saved": bool(ds.get("split")),
                                    "split_ok": bool(ds.get("split")) and not ds.get("split_problems")},
                        "models": {"runs": len(runs), "evaluated": sum(1 for r in runs if r["evaluation"])},
                        "stage2": {"participants": len({s["participant"] for s in s2s if not s["uji"]}),
                                   "sessions": len(s2s), "levels": sum(1 for r in s2l if not r["uji"]),
                                   "uji_sessions": sum(1 for s in s2s if s["uji"])},
                        "msa": {"computed": os.path.exists(os.path.join(store.msa_dir, "msa_info.json"))},
                        "job": jobs.public(),
                    })
                if path == "/api/stage1":
                    return self._send(200, {"sessions": store.stage1_sessions(), "registry": store.stage1_registry()})
                if path == "/api/stage1/session":
                    return self._send(200, store.stage1_session(q.get("id", "")))
                if path == "/api/stage1/trial":
                    return self._send(200, store.stage1_trial_frames(q.get("id", ""), q.get("attempt", "")))
                if path == "/api/dataset":
                    return self._send(200, store.dataset_state())
                if path == "/api/models":
                    cur = db.load_split(store.dataset)
                    return self._send(200, {"runs": store.model_runs(), "baselines": store.baseline_models(),
                                            "job": jobs.public(), "current_split": cur["groups"] if cur else None})
                if path == "/api/job":
                    return self._send(200, jobs.public())
                if path == "/api/stage2":
                    s, lv = store.stage2()
                    return self._send(200, {"sessions": s, "levels": lv,
                                            "compare": store.stage2_compare(q.get("uji") == "1")})
                if path == "/api/msa":
                    return self._send(200, store.msa_state())
                if path == "/api/exports":
                    return self._send(200, EXPORTS)
                m = re.fullmatch(r"/api/export/([a-z0-9_]+)\.(csv|xlsx)", path)
                if m and m.group(1) != "semua":
                    name, ext = m.groups()
                    cols, rows = export_table(store, name, q.get("uji") == "1")
                    stamp = datetime.now().strftime("%Y%m%d_%H%M")
                    if ext == "csv":
                        return self._send(200, to_csv_bytes(cols, rows), "text/csv; charset=utf-8",
                                          {"Content-Disposition": f'attachment; filename="{name}_{stamp}.csv"'})
                    return self._send(200, to_xlsx_bytes([(name[:31], cols, rows)]),
                                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      {"Content-Disposition": f'attachment; filename="{name}_{stamp}.xlsx"'})
                if path == "/api/export/semua.xlsx":
                    sheets = []
                    for name in EXPORTS:
                        if name == "dataset_records":
                            continue
                        cols, rows = export_table(store, name, q.get("uji") == "1")
                        sheets.append((name[:31], cols, rows))
                    stamp = datetime.now().strftime("%Y%m%d_%H%M")
                    return self._send(200, to_xlsx_bytes(sheets),
                                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      {"Content-Disposition": f'attachment; filename="rekap_penelitian_{stamp}.xlsx"'})
                return self._err(404, "tidak ditemukan")
            except KeyError as e:
                return self._err(404, str(e).strip("'"))
            except Exception as e:                      # tampilkan ke pengguna, jangan matikan server
                return self._err(500, f"{type(e).__name__}: {e}")

        def do_POST(self):
            if not self._local_only():
                return self._err(403, "hanya lokal")
            path = urlparse(self.path).path
            try:
                body = self._body()
                if path == "/api/dataset/build":
                    return self._send(200, store.build_dataset(bool(body.get("include_p99"))))
                if path == "/api/split/random":
                    info = read_json(os.path.join(store.dataset, "dataset_info.json"), {})
                    parts = info.get("participants", [])
                    if len(parts) < 3:
                        return self._err(400, "Butuh minimal 3 pasien di dataset untuk membagi train/val/test")
                    sides = db.participant_sides(store.records())
                    return self._send(200, db.make_split(parts, int(body.get("seed", db.DEFAULT_SEED)),
                                                         sides=sides))
                if path == "/api/split/save":
                    info = read_json(os.path.join(store.dataset, "dataset_info.json"), {})
                    split = {"method": body.get("method", "manual"), "seed": body.get("seed"),
                             "ratios": list(db.SPLIT_RATIOS), "groups": body.get("groups", {}),
                             "created_at": body.get("created_at") or datetime.now().isoformat(timespec="seconds")}
                    try:
                        return self._send(200, db.save_split(store.dataset, split, info.get("participants", [])))
                    except ValueError as e:
                        return self._err(400, str(e))
                if path == "/api/job/finetune":
                    args = ["--dataset", store.dataset, "--out", store.ft_root]
                    for k in ("lr", "batch_size", "epochs", "patience", "seed", "aug_mode", "aug_copies"):
                        if body.get(k) not in (None, ""):
                            args += ["--" + k.replace("_", "-"), str(body[k])]
                    if body.get("source"):
                        args += ["--source", body["source"]]
                    return self._send(200, jobs.start("finetune", args))
                if path == "/api/job/evaluate":
                    rid = body.get("run_id", "")
                    if not RUN_ID_RE.match(rid):
                        return self._err(400, "run tidak valid")
                    ftp = os.path.join(store.ft_root, rid, "gru_ft.keras")
                    if not os.path.exists(ftp):
                        return self._err(400, "model hasil fine tuning belum ada untuk run ini")
                    args = ["--ft", ftp, "--dataset", store.dataset]
                    if body.get("baseline"):
                        args += ["--baseline", body["baseline"]]
                    return self._send(200, jobs.start("evaluate", args))
                if path == "/api/msa/run":
                    info = store.run_msa(bool(body.get("include_uji")))
                    return self._send(200, {k: info[k] for k in ("n_sessions", "n_levels", "n_hold_episodes",
                                                                 "n_transitions", "n_transitions_valid")})
                if path == "/api/job/stop":
                    return self._send(200, jobs.stop())
                return self._err(404, "tidak ditemukan")
            except RuntimeError as e:
                return self._err(409, str(e))
            except Exception as e:
                return self._err(500, f"{type(e).__name__}: {e}")

    return Handler


def free_port(preferred=8765):
    for port in [preferred] + list(range(preferred + 1, preferred + 30)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("Tidak ada port kosong")


def serve(data_root="data", model_root="model", project_root=".", port=None, open_browser=True):
    store = DataStore(data_root, model_root, project_root)
    jobs = JobRunner(os.path.abspath(project_root))
    port = port or free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(store, jobs))
    url = f"http://127.0.0.1:{port}/"
    print(f"Aplikasi Data Penelitian berjalan di {url}")
    print("Biarkan jendela ini terbuka selama memakai aplikasi. Tutup jendela ini untuk keluar.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    return httpd, url


def main():
    p = argparse.ArgumentParser(description="Aplikasi data penelitian (lokal)")
    p.add_argument("--data", default="data")
    p.add_argument("--model", default="model")
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    project_root = os.path.dirname(CODE_DIR)
    os.chdir(project_root)
    httpd, _ = serve(a.data, a.model, project_root, a.port, not a.no_browser)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

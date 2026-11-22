"""
game_logger.py
==============
Log sesi Tahap 2 (pengujian exergame) sesuai Tabel 3.11 proposal:

  data/stage2/<P>/<session_id>/
    session.json   metadata: kode partisipan, kondisi & sisi tangan, model, kamera,
                   parameter kontrol, jeda istirahat, alasan penghentian
    frames.csv     SETIAP frame kamera selama level berjalan: 21 landmark mentah
                   (koordinat citra, sebelum normalisasi wrist -> untuk LDLJ),
                   probabilitas 4 kelas, prediksi, status kontrol, timestamp
    events.csv     event kontrol (dwell_start, confirm, dwell_reset, release) dan
                   event permainan (level_start, step, heart, pause, resume, level_end)
    levels.csv     satu baris per level yang dimainkan (Lembar Pengumpul Data 2)

Semua waktu t_s = detik sejak sesi dimulai, dari jam yang sama dengan timestamp
frame kamera (time.perf_counter), sehingga frame dan event bisa disejajarkan.
Tidak ada nama atau identitas lain selain kode partisipan.
"""

import csv
import json
import os
import platform
import threading
import time
from datetime import datetime

from gesture_pipeline import GESTURE_LABELS

SCHEMA = "stage2-v1"
LANDMARK_COLUMNS = [f"{axis}{i}" for i in range(21) for axis in ("x", "y", "z")]
PROB_COLUMNS = [f"p_{g}" for g in GESTURE_LABELS]     # urutan = indeks keluaran model
FRAME_COLUMNS = (["t_s", "frame_index", "level", "attempt", "detected", "handedness", "handedness_score"]
                 + LANDMARK_COLUMNS + PROB_COLUMNS
                 + ["pred", "confidence", "ctrl_state", "ctrl_label", "latency_ms"])
EVENT_COLUMNS = ["t_s", "level", "attempt", "source", "type", "target", "gesture", "label", "direction", "moved",
                 "player_x", "player_y", "dwell_s", "held_s", "hold_after_confirm_s", "reason",
                 "confidence", "detail"]
LEVEL_COLUMNS = ["session_id", "participant", "hand_condition", "hand_side", "attempt", "level_number",
                 "level_key", "time_limit_s", "status", "completion_time_s", "hearts_collected",
                 "hearts_target", "hcr_percent", "ended_by", "paused_s", "gesture_steps", "blocked_steps",
                 "confirmed_gestures", "dwell_resets", "releases", "mean_dwell_s",
                 "hearts_available_on_map", "heart_ids_used", "keluhan", "catatan", "t_start_s", "t_end_s",
                 "keyboard_steps"]

END_REASONS = {
    "selesai": "Seluruh level selesai",
    "pasien_berhenti": "Pasien meminta berhenti",
    "lelah": "Lelah/tidak nyaman",
    "klinis": "Kondisi klinis tidak memungkinkan",
    "lainnya": "Lainnya",
}


def _r(x, nd=6):
    return "" if x is None else round(float(x), nd)


class GameSessionLogger:
    def __init__(self, root, session_info, metadata=None, clock=time.perf_counter, now=datetime.now,
                 flush_every=30):
        self.clock = clock
        self.t0 = clock()
        self.started_at = now()
        self.info = dict(session_info)
        p = self.info["participant"]
        cond = self.info["hand_condition"]
        self.session_id = f"{p}_S2_{self.started_at:%Y%m%d_%H%M%S}_{cond}"
        self.info["session_id"] = self.session_id
        self.session_dir = os.path.join(root, p, self.session_id)
        os.makedirs(self.session_dir, exist_ok=False)
        self._lock = threading.Lock()
        self._flush_every = flush_every
        self._n_frames = 0
        self.attempt = 0
        self.level = None
        self._level_t_start = None
        self.rest_count = 0
        self.rest_total_s = 0.0
        self._rest_since = None
        self.closed = False

        self._frames_f = open(os.path.join(self.session_dir, "frames.csv"), "w", newline="", encoding="utf-8")
        self._frames = csv.DictWriter(self._frames_f, fieldnames=FRAME_COLUMNS)
        self._frames.writeheader()
        self._events_f = open(os.path.join(self.session_dir, "events.csv"), "w", newline="", encoding="utf-8")
        self._events = csv.DictWriter(self._events_f, fieldnames=EVENT_COLUMNS)
        self._events.writeheader()
        self._levels_path = os.path.join(self.session_dir, "levels.csv")
        with open(self._levels_path, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=LEVEL_COLUMNS).writeheader()

        self.meta = {
            "schema": SCHEMA,
            "session_id": self.session_id,
            "participant": p,
            "hand_condition": cond,
            "hand_side": self.info.get("hand_side"),
            "sisi_paretik": self.info.get("sisi_paretik"),
            "uji": bool(self.info.get("uji")),
            "tanggal": self.info.get("tanggal"),
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "ended_at": None,
            "end_reason": None,
            "end_note": "",
            "rest_breaks": {"count": 0, "total_s": 0.0},
            "practice": [],
            "python": platform.python_version(),
            "platform": platform.platform(),
        }
        self.meta.update(metadata or {})
        self._write_meta()

    # ------------------------------------------------------------------
    def t(self, t_abs=None):
        return (self.clock() if t_abs is None else t_abs) - self.t0

    def _write_meta(self):
        tmp = os.path.join(self.session_dir, "session.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.meta, f, indent=2, ensure_ascii=False)
        os.replace(tmp, os.path.join(self.session_dir, "session.json"))

    # ------------------------------------------------------------------
    # dari thread kamera
    # ------------------------------------------------------------------
    def frame(self, rec):
        """frame_sink kamera. Hanya frame saat level berjalan (rec['active'])."""
        if not rec.get("active") or self.closed:
            return
        row = {"t_s": _r(self.t(rec["t"])), "frame_index": rec["frame_index"], "level": rec.get("level"),
               "attempt": self.attempt, "detected": int(bool(rec["detected"])),
               "handedness": rec.get("handedness") or "", "handedness_score": _r(rec.get("handedness_score"), 4),
               "ctrl_state": rec.get("state") or "", "ctrl_label": "" if rec.get("state_label") is None else rec["state_label"],
               "latency_ms": _r(rec.get("latency_ms"), 2)}
        lms = rec.get("landmarks")
        if lms is not None:
            for i, (x, y, z) in enumerate(lms):
                row[f"x{i}"], row[f"y{i}"], row[f"z{i}"] = _r(x), _r(y), _r(z)
        probs = rec.get("probs")
        if probs is not None:
            for col, p in zip(PROB_COLUMNS, probs):
                row[col] = _r(p, 5)
            top = max(range(len(probs)), key=lambda i: probs[i])
            row["pred"], row["confidence"] = top, _r(probs[top], 5)
        with self._lock:
            if self.closed:
                return
            self._frames.writerow(row)
            self._n_frames += 1
            if self._n_frames % self._flush_every == 0:
                self._frames_f.flush()

    def flush(self):
        """Tulis buffer ke disk (dipakai sebelum MSA dalam game membaca frames.csv)."""
        with self._lock:
            if not self.closed:
                self._frames_f.flush()
                self._events_f.flush()

    def control_event(self, ev):
        """event_sink kamera."""
        self._event(source="control", t_abs=ev.get("t"), type=ev["type"], gesture=ev.get("gesture"),
                    label=ev.get("label"), dwell_s=ev.get("dwell_s"), held_s=ev.get("held_s"),
                    hold_after_confirm_s=ev.get("hold_after_confirm_s"), reason=ev.get("reason"),
                    confidence=ev.get("confidence"), level=ev.get("level"))

    # ------------------------------------------------------------------
    # dari thread game
    # ------------------------------------------------------------------
    def _event(self, source, t_abs=None, level=None, **fields):
        row = {"t_s": _r(self.t(t_abs)), "level": self.level if level is None else level,
               "attempt": self.attempt, "source": source}
        for k, v in fields.items():
            if v is None:
                continue
            row[k] = _r(v) if isinstance(v, float) else v
        with self._lock:
            if self.closed:
                return
            self._events.writerow(row)
            self._events_f.flush()

    def level_start(self, level_number, level_key):
        self.attempt += 1
        self.level = level_number
        self._level_t_start = self.t()
        self._event("game", type="level_start", detail=level_key)

    def step(self, move):
        """move = Player.last_move: gesture, direction, moved, pos."""
        x, y = move.get("pos", (None, None))
        self._event("game", type="step", gesture=move.get("gesture"), direction=move.get("direction"),
                    moved=int(bool(move.get("moved"))), player_x=x, player_y=y)

    def keyboard_step(self, move):
        """Langkah keyboard (bantuan peneliti), BUKAN gestur. move: direction, moved, pos."""
        x, y = move.get("pos", (None, None))
        self._event("keyboard", type="keyboard_step", direction=move.get("direction"),
                    moved=int(bool(move.get("moved"))), player_x=x, player_y=y)

    def heart(self, collected, pos=None):
        x, y = pos if pos else (None, None)
        self._event("game", type="heart", detail=str(collected), player_x=x, player_y=y)

    def pause(self):
        if self._rest_since is None:
            self._rest_since = self.t()
            self._event("game", type="pause")

    def resume(self):
        if self._rest_since is not None:
            dur = self.t() - self._rest_since
            self.rest_count += 1
            self.rest_total_s += dur
            self._rest_since = None
            self._event("game", type="resume", detail=f"{dur:.1f}")
            self.meta["rest_breaks"] = {"count": self.rest_count, "total_s": round(self.rest_total_s, 1)}
            self._write_meta()

    def practice_event(self, target, read, correct, dwell_s=None, confidence=None, skipped=False):
        """Satu percobaan di sesi latihan: gestur diminta (target) vs gestur terbaca."""
        self._event("practice", type="practice_skip" if skipped else "practice_confirm", target=target,
                    gesture=read, moved=None if skipped else int(bool(correct)), dwell_s=dwell_s,
                    confidence=confidence, detail="dilewati" if skipped else ("benar" if correct else "salah"))

    def practice_summary(self, summary):
        """Ringkasan sesi latihan ke session.json (bisa lebih dari satu kali latihan)."""
        self._event("practice", type="practice_end")
        self.meta.setdefault("practice", []).append({"t_s": round(self.t(), 3), "summary": summary})
        self.level = None
        self._write_meta()

    def cancel_pause(self):
        """Jeda yang diakhiri dengan menghentikan level: dicatat, tetapi tidak dihitung jeda istirahat."""
        if self._rest_since is not None:
            dur = self.t() - self._rest_since
            self._rest_since = None
            self._event("game", type="resume", detail=f"{dur:.1f}|dihentikan")

    def level_discard(self):
        """Level dibatalkan peneliti (salah pilih): tidak ada baris di levels.csv, hanya jejak di events dan
        session.json. Frame/event kontrol attempt ini tetap ada di berkas mentah tetapi tidak dianalisis."""
        info = {"attempt": self.attempt, "level": self.level, "t_s": round(self.t(), 3)}
        self._event("game", type="level_discard", detail=f"level {self.level}")
        self.meta.setdefault("discarded_levels", []).append(info)
        self._write_meta()
        self.level = None

    def level_end(self, result, keluhan="", catatan=""):
        t_end = self.t()
        self._event("game", type="level_end", detail=f"{result['status']}|{result['ended_by']}")
        row = {k: result.get(k, "") for k in LEVEL_COLUMNS}
        row.update({"session_id": self.session_id, "participant": self.info["participant"],
                    "hand_condition": self.info["hand_condition"], "hand_side": self.info.get("hand_side"),
                    "attempt": self.attempt, "keluhan": keluhan, "catatan": catatan,
                    "t_start_s": _r(self._level_t_start, 3), "t_end_s": _r(t_end, 3)})
        with self._lock:
            with open(self._levels_path, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=LEVEL_COLUMNS).writerow(row)
        self.level = None
        return row

    def update_level_notes(self, attempt, keluhan, catatan):
        """Isi keluhan/catatan untuk baris level yang sudah ditulis (dari layar hasil)."""
        with self._lock:
            with open(self._levels_path, newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            for r in rows:
                if str(r["attempt"]) == str(attempt):
                    r["keluhan"], r["catatan"] = keluhan, catatan
            with open(self._levels_path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=LEVEL_COLUMNS)
                w.writeheader()
                w.writerows(rows)

    def levels(self):
        with open(self._levels_path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    # ------------------------------------------------------------------
    def close(self, end_reason, end_note=""):
        if self.closed:
            return
        if self._rest_since is not None:
            self.resume()
        with self._lock:
            self.closed = True
            self._frames_f.close()
            self._events_f.close()
        self.meta.update({"ended_at": datetime.now().isoformat(timespec="seconds"),
                          "end_reason": end_reason, "end_note": end_note,
                          "frames_logged": self._n_frames,
                          "rest_breaks": {"count": self.rest_count, "total_s": round(self.rest_total_s, 1)}})
        self._write_meta()

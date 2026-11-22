"""
synthetic_data.py
=================
Pembuat data SINTETIS untuk pengujian otomatis (bukan data pasien).
Memakai writer asli kedua alat agar format file identik:
  - Tahap 1: stage1_writer.Stage1SessionWriter
  - Tahap 2: game_logger.GameSessionLogger + progress_store.ProgressStore

Bentuk tangan dibuat dari templat sederhana per gestur + variasi per pasien + noise,
cukup untuk menguji alur data (sampling, QC, fitur, split, augmentasi, metrik),
TIDAK untuk menilai model.

Jangan menulis ke folder data/ asli. Tes memakai folder sementara.
"""

import math
import os
import sys
from datetime import datetime, timedelta

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))

GESTURES = ("palm", "fist", "grabbing", "thumb_index")
FINGER_ANGLES = (-0.9, -0.35, 0.0, 0.3, 0.6)          # ibu jari .. kelingking (radian dari sumbu atas)
CURL = {                                               # 0 = lurus, 1 = menekuk penuh
    "palm": (0.0, 0.0, 0.0, 0.0, 0.0),
    "fist": (0.9, 1.0, 1.0, 1.0, 1.0),
    "grabbing": (0.4, 0.55, 0.55, 0.55, 0.55),
    "thumb_index": (0.0, 0.0, 1.0, 1.0, 1.0),
}


def hand_landmarks(gesture, rng, center=(0.5, 0.6), size=0.25, noise=0.003, tremor=0.0):
    """21x3 landmark sintetis bergaya MediaPipe (x, y dinormalisasi citra, y ke bawah)."""
    pts = [np.array([center[0], center[1], 0.0])]
    curls = CURL[gesture]
    for f, (ang, c) in enumerate(zip(FINGER_ANGLES, curls)):
        base_len = size * (0.35 if f == 0 else 0.45)
        seg = size * (0.18 if f == 0 else 0.16)
        d = np.array([math.sin(ang), -math.cos(ang), 0.0])
        p = pts[0] + d * base_len
        chain = [p]
        a = ang
        for _ in range(3):
            a += (1.2 * c) * (1 if f > 0 else -1)
            d = np.array([math.sin(a) * (1 - 0.4 * c), -math.cos(a), -0.2 * c])
            p = p + d * seg * (1 - 0.3 * c)
            chain.append(p)
        pts.extend(chain)
    arr = np.array(pts)
    arr += rng.normal(0, noise + tremor, arr.shape)
    return arr


def make_stage1(root, participants, sides=None, seed=0, hold_s=2.0, fps=30.0, drop_rate=0.05, redo_every=7,
                start=datetime(2026, 11, 2, 9, 0, 0)):
    """Satu sesi Tahap 1 per pasien, 4 gestur x 5 pengulangan; sebagian frame tidak terdeteksi."""
    from stage1_writer import Stage1SessionWriter, append_participant_registry, build_protocol

    rng = np.random.default_rng(seed)
    dirs = []
    for i, code in enumerate(participants):
        side = (sides or {}).get(code, "kanan" if i % 2 == 0 else "kiri")
        meta = {"protocol": {"hold_seconds": hold_s, "repetitions_per_gesture": 5},
                "participant_info": {"participant": code, "memenuhi_syarat": "ya" if code != "P99" else
                                     "uji_coba_peneliti", "sisi_paretik": side},
                "camera_actual": {"width": 1280, "height": 720, "fps": fps}, "synthetic": True}
        w = Stage1SessionWriter(root, code, "paretik", side, meta, save_video=False,
                                now=start + timedelta(minutes=37 * i))
        append_participant_registry(root, w.session_id, {"participant": code, "sisi_paretik": side,
                                                         "memenuhi_syarat": "ya", "consent": "ya"})
        center = (0.45 + 0.1 * rng.random(), 0.55 + 0.1 * rng.random())
        size = 0.2 + 0.08 * rng.random()
        t_sess = 0.0
        k = 0
        for g, rep in build_protocol():
            attempts = 2 if (k % redo_every == redo_every - 1) else 1
            k += 1
            for a in range(attempts):
                w.start_attempt(g, rep, t_sess)
                n = int(round(hold_s * fps))
                for f in range(n):
                    t = f / fps + rng.normal(0, 0.002)
                    lm = None if rng.random() < drop_rate else hand_landmarks(g, rng, center, size)
                    w.add_frame(max(0.0, t), t_sess + t, (1280, 720), lm,
                                None if lm is None else ("Left" if side == "kanan" else "Right"),
                                None if lm is None else 0.97)
                t_sess += hold_s + 3.0
                w.end_attempt(t_sess)
                last = a == attempts - 1
                w.decide(last, "accepted" if last else "redo", gesture_form="penuh" if last else "")
        w.close("selesai")
        dirs.append(w.session_dir)
    return dirs


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make_stage2(root, participant, hand_condition, hand_side, levels, seed=0, uji=False,
                start=datetime(2026, 11, 9, 10, 0, 0), fps=20.0, tremor=0.0):
    """
    Satu sesi Tahap 2 sintetis lewat GameSessionLogger: tiap level berisi frame landmark,
    event kontrol (dwell_start/confirm/dwell_reset/release), langkah, heart, dan hasil level.
    levels: daftar dict {level, hearts_target, hearts_collected, time_s, time_limit_s, status, ended_by}.
    """
    from game_logger import GameSessionLogger
    from progress_store import ProgressStore

    rng = np.random.default_rng(seed)
    clock = _Clock()
    info = {"participant": participant, "hand_condition": hand_condition, "hand_side": hand_side,
            "sisi_paretik": hand_side if hand_condition == "paretik" else ("kiri" if hand_side == "kanan" else "kanan"),
            "uji": uji, "tanggal": start.date().isoformat()}
    log = GameSessionLogger(root, info, {"synthetic": True}, clock=clock, now=lambda: start)
    store = ProgressStore(root)
    labels = {g: i for i, g in enumerate(GESTURES)}
    fi = 0
    for lv in levels:
        log.level_start(lv["level"], f"LEVEL_{lv['level']}")
        steps = int(lv.get("steps", 4 + 2 * lv["level"]))
        resets = 0
        for s in range(steps):
            g = GESTURES[(s + lv["level"]) % 4]
            # transisi (tangan berubah bentuk), lalu tahan 2 s, lalu lepas
            for phase, dur in (("transition", 0.6), ("hold", 2.0), ("release", 0.4)):
                for _ in range(int(dur * fps)):
                    clock.t += 1.0 / fps
                    lost = rng.random() < (0.03 if hand_condition == "paretik" else 0.01)
                    lm = None if lost else hand_landmarks(g, rng, (0.5 + 0.02 * math.sin(clock.t), 0.6), 0.24,
                                                         tremor=tremor)
                    probs = np.full(4, 0.05)
                    probs[labels[g]] = 0.85
                    log.frame({"active": True, "t": clock.t, "frame_index": fi, "level": lv["level"],
                               "detected": lm is not None, "handedness": "Left", "handedness_score": 0.95,
                               "landmarks": lm, "probs": None if lm is None else list(probs),
                               "state": {"transition": "IDLE", "hold": "DWELL", "release": "WAIT_RELEASE"}[phase],
                               "state_label": labels[g], "latency_ms": 30.0})
                    fi += 1
                if phase == "transition":
                    log.control_event({"t": clock.t, "type": "dwell_start", "gesture": g, "label": labels[g],
                                       "level": lv["level"]})
                    if rng.random() < (0.25 if hand_condition == "paretik" else 0.1):
                        resets += 1
                        log.control_event({"t": clock.t + 0.5, "type": "dwell_reset", "gesture": g,
                                           "label": labels[g], "held_s": 0.5,
                                           "reason": ("lost", "low_confidence", "changed")[resets % 3],
                                           "level": lv["level"]})
                        log.control_event({"t": clock.t + 0.6, "type": "dwell_start", "gesture": g,
                                           "label": labels[g], "level": lv["level"]})
                if phase == "hold":
                    log.control_event({"t": clock.t, "type": "confirm", "gesture": g, "label": labels[g],
                                       "dwell_s": 2.0 + rng.normal(0, 0.05), "confidence": 0.85,
                                       "level": lv["level"]})
                    log.step({"gesture": g, "direction": "atas", "moved": True, "pos": (100 + s * 64, 200)})
                if phase == "release":
                    log.control_event({"t": clock.t, "type": "release", "gesture": g, "label": labels[g],
                                       "hold_after_confirm_s": 0.3, "level": lv["level"]})
        for h in range(lv["hearts_collected"]):
            log.heart(h + 1, (100, 100))
        ht = lv["hearts_target"]
        res = {"level_key": f"LEVEL_{lv['level']}", "level_number": lv["level"], "status": lv["status"],
               "completion_time_s": lv["time_s"], "time_limit_s": lv["time_limit_s"],
               "hearts_collected": lv["hearts_collected"], "hearts_target": ht,
               "hcr_percent": round(100.0 * lv["hearts_collected"] / ht, 1), "ended_by": lv["ended_by"],
               "paused_s": 0.0, "gesture_steps": steps, "blocked_steps": 0, "confirmed_gestures": steps,
               "dwell_resets": resets, "releases": steps, "mean_dwell_s": 2.0}
        log.level_end(res, keluhan="Tidak", catatan="")
        store.add(log.info, res, start + timedelta(minutes=5 * lv["level"]))
    log.close("selesai")
    return log.session_dir


def make_demo(root, n_patients=15, seed=0):
    """Data demo lengkap: Tahap 1 untuk n pasien + Tahap 2 paretik dan nonparetik untuk 3 pasien."""
    s1 = os.path.join(root, "stage1")
    s2 = os.path.join(root, "stage2")
    codes = [f"P{i:02d}" for i in range(1, n_patients + 1)]
    make_stage1(s1, codes, seed=seed)
    limits = [120, 120, 180, 180, 240, 240, 300, 300]
    targets = [2, 2, 2, 2, 3, 3, 4, 4]
    for j, code in enumerate(codes[:3]):
        side = "kanan" if j % 2 == 0 else "kiri"
        reach = 5 + j
        par = []
        for L in range(1, reach + 1):
            done = L < reach
            par.append({"level": L, "hearts_target": targets[L - 1],
                        "hearts_collected": targets[L - 1] if done else max(0, targets[L - 1] - 1),
                        "time_s": (40 + 18 * L) if done else limits[L - 1], "time_limit_s": limits[L - 1],
                        "status": "completed" if done else "partially_completed",
                        "ended_by": "target" if done else "time", "steps": 3 + L})
        make_stage2(s2, code, "paretik", side, par, seed=seed + j, tremor=0.004,
                    start=datetime(2026, 11, 9 + j, 10, 0, 0))
        non = [dict(r, status="completed", ended_by="target", hearts_collected=r["hearts_target"],
                    time_s=round(r["time_s"] * 0.7 if r["status"] == "completed" else 30 + 15 * r["level"], 1))
               for r in par]
        make_stage2(s2, code, "nonparetik", "kiri" if side == "kanan" else "kanan", non, seed=seed + 10 + j,
                    tremor=0.001, start=datetime(2026, 11, 9 + j, 11, 0, 0))
    return s1, s2


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="Buat data demo SINTETIS (bukan data pasien)")
    p.add_argument("--out", default="data_demo")
    a = p.parse_args()
    if os.path.exists(a.out) and os.listdir(a.out):
        sys.exit(f"Folder {a.out} sudah berisi file; pilih folder lain.")
    print(make_demo(a.out))

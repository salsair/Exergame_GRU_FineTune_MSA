r"""
msa.py - Motion Stability Analysis (Subbab 2.11 dan 3.3.9 proposal)
====================================================================
Empat parameter dihitung TERPISAH (tidak digabung menjadi satu skor) per sesi x level x
percobaan, dari log Tahap 2 (frames.csv + events.csv), dan dapat ditelusuri ke episode.

1. Trajectory Smoothness - LDLJ (Pers. 2.10-2.11), pada SEGMEN TRANSISI antarinput gestur,
   memakai koordinat citra SEBELUM normalisasi relatif terhadap wrist (Subbab 3.3.9e).
     LDLJ = -ln( T^5 / D^2 * integral |J(t)|^2 dt ),  J = turunan ketiga posisi,
     T = durasi segmen, D = panjang lintasan. Nilai lebih tinggi (kurang negatif) = lebih halus.
2. Pose Consistency - PC (Pers. 2.12-2.13), pada EPISODE PEMERTAHANAN gestur:
     PC = (1/N) sum ||P_i - P_bar||,  P_i = 63 koordinat landmark ternormalisasi (Pers. 2.1-2.3)
     pada frame ke-i. Nilai lebih kecil = konfigurasi tangan lebih konsisten.
3. Dwell Stability (Pers. 2.14-2.15), pada episode pemertahanan:
     T_dwell rata-rata, durasi maksimum mempertahankan gestur, dan jumlah dwell reset R_dwell.
4. Control Interruptions - CI (Pers. 2.16): kehilangan deteksi atau input tidak valid yang
   mengganggu kendali, TIDAK termasuk pergantian gestur yang disengaja.

Definisi operasional (keputusan implementasi; semua tercatat di msa_info.json):
  - Episode pemertahanan = dari event dwell_start sampai confirm (berhasil) atau dwell_reset
    (gagal). Ini adalah "rangkaian frame ketika gestur terdeteksi kontinu hingga berubah atau
    deteksi hilang" (Subbab 3.3.9) sebagaimana diputuskan kontroler gestur, dengan toleransi
    dwell_grace_s.
  - Segmen transisi = dari confirm input ke-k sampai dwell_start yang menghasilkan confirm
    input ke-(k+1) pada percobaan level yang sama: tangan berangkat dari gestur yang ditahan
    dan berakhir saat gestur berikutnya mulai ditahan.
  - Titik lintasan default: centroid 21 landmark pada bidang x-y dalam piksel (x*lebar,
    y*tinggi kamera). Pilihan lain: wrist.
  - Pra-pemrosesan LDLJ: celah deteksi <= max_gap_s diinterpolasi linear; celah lebih panjang
    membuat segmen tidak valid. Sinyal di-resample seragam ke fs Hz lalu disaring Butterworth
    orde 2 low-pass fc Hz tanpa geser fase (maju-mundur), karena turunan ketiga sangat
    sensitif terhadap derau (Subbab 2.11.1). Segmen < min_segment_s atau D < min_path_px
    tidak dihitung (alasannya dicatat).
  - CI = jumlah run kehilangan deteksi (frame berturut-turut tanpa tangan >= min_loss_s)
       + jumlah dwell_reset dengan alasan low_confidence (input tidak valid tanpa tangan hilang).
    dwell_reset alasan "lost" tidak dihitung lagi karena sudah tercakup run kehilangan deteksi;
    alasan "changed" (pergantian gestur) dikecualikan. Laju per menit ikut dilaporkan karena
    durasi level berbeda antar kondisi tangan.

Interpretasi: indikator deskriptif karakteristik gerakan selama bermain, bukan bukti
pemulihan klinis. Tangan nonparetik adalah pembanding intra-pasien.

    python code\msa.py                      # semua sesi di data/stage2 -> data/msa/
    python code\msa.py --sertakan-uji       # ikut sesi uji coba
"""

import argparse
import csv
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gesture_pipeline import NUM_LANDMARKS, engineer_features  # noqa: E402

MSA_VERSION = "msa-v1"
PARAMS = {
    "point": "centroid",          # centroid | wrist
    "resample_hz": 30.0,
    "lowpass_hz": 6.0,
    "max_gap_s": 0.25,
    "min_segment_s": 0.3,
    "min_path_px": 2.0,
    "min_hold_frames": 5,
    "min_loss_s": 0.15,           # = dwell_grace_s kontroler
    "default_camera": [1280, 720],
}
LM_COLS = [f"{a}{i}" for i in range(NUM_LANDMARKS) for a in ("x", "y", "z")]


# ----------------------------------------------------------------------------
# Sinyal
# ----------------------------------------------------------------------------
def butter2_lowpass(fc, fs):
    """Koefisien biquad Butterworth orde 2 (transformasi bilinear dengan prewarping)."""
    k = math.tan(math.pi * fc / fs)
    q = 1 / math.sqrt(2)
    norm = 1 / (1 + k / q + k * k)
    b = np.array([k * k * norm, 2 * k * k * norm, k * k * norm])
    a = np.array([1.0, 2 * (k * k - 1) * norm, (1 - k / q + k * k) * norm])
    return b, a


def _lfilter(b, a, x):
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for n in range(len(x)):
        y[n] = b[0] * x[n] + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1, y2, y1 = x1, x[n], y1, y[n]
    return y


def filtfilt(b, a, x, pad=None):
    """Penyaringan maju-mundur (tanpa geser fase) dengan padding refleksi ganjil."""
    x = np.asarray(x, dtype=float)
    pad = min(pad or 15, len(x) - 1)
    if pad > 0:
        x = np.concatenate([2 * x[0] - x[pad:0:-1], x, 2 * x[-1] - x[-2:-pad - 2:-1]])
    # mulai dari keadaan tunak nilai awal agar tidak ada transien
    y = _lfilter(b, a, x - x[0]) + x[0]
    y = y[::-1]
    y = _lfilter(b, a, y - y[0]) + y[0]
    y = y[::-1]
    return y[pad:len(y) - pad] if pad > 0 else y


def ldlj(t, pos, params=PARAMS):
    """
    LDLJ untuk satu segmen. t: (N,) detik; pos: (N, d) posisi (piksel), baris NaN = tidak terdeteksi.
    Mengembalikan (nilai atau None, info dict).
    """
    t = np.asarray(t, float)
    pos = np.asarray(pos, float)
    info = {"T_s": float(t[-1] - t[0]) if len(t) else 0.0, "n_frames": int(len(t))}
    ok = ~np.isnan(pos).any(axis=1)
    info["missing_frames"] = int((~ok).sum())
    if ok.sum() < 4:
        return None, dict(info, reason="frame_kurang")
    # celah deteksi
    tv = t[ok]
    gaps = np.diff(np.concatenate([[t[0]], tv, [t[-1]]]))
    info["max_gap_s"] = float(gaps.max())
    if gaps.max() > params["max_gap_s"]:
        return None, dict(info, reason="celah_deteksi")
    T = info["T_s"]
    if T < params["min_segment_s"]:
        return None, dict(info, reason="segmen_pendek")
    fs = params["resample_hz"]
    n = max(int(round(T * fs)) + 1, 5)
    tu = np.linspace(t[0], t[-1], n)
    dt = tu[1] - tu[0]
    pu = np.column_stack([np.interp(tu, tv, pos[ok, j]) for j in range(pos.shape[1])])
    b, a = butter2_lowpass(min(params["lowpass_hz"], 0.45 * fs), fs)
    pf = np.column_stack([filtfilt(b, a, pu[:, j]) for j in range(pu.shape[1])])
    D = float(np.sum(np.linalg.norm(np.diff(pf, axis=0), axis=1)))
    info["D_px"] = D
    if D < params["min_path_px"]:
        return None, dict(info, reason="tanpa_gerakan")
    v = np.gradient(pf, dt, axis=0)
    acc = np.gradient(v, dt, axis=0)
    jerk = np.gradient(acc, dt, axis=0)
    j2 = np.sum(jerk ** 2, axis=1)
    integral = float(np.trapezoid(j2, tu) if hasattr(np, "trapezoid") else np.trapz(j2, tu))
    if integral <= 0:
        return None, dict(info, reason="jerk_nol")
    val = -math.log((T ** 5) / (D ** 2) * integral)
    return val, dict(info, reason="")


def pose_consistency(lm_frames):
    """lm_frames: (N, 21, 3) landmark mentah. PC = rata-rata jarak Euclidean P_i ke P_bar (63 dimensi)."""
    P = np.stack([engineer_features(f)[:63] for f in lm_frames])
    pbar = P.mean(axis=0)
    return float(np.mean(np.linalg.norm(P - pbar, axis=1)))


# ----------------------------------------------------------------------------
# Membaca sesi Tahap 2
# ----------------------------------------------------------------------------
def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def load_session(sdir, only_attempt=None):
    with open(os.path.join(sdir, "session.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(sdir, "events.csv"), newline="", encoding="utf-8") as f:
        events = list(csv.DictReader(f))
    with open(os.path.join(sdir, "levels.csv"), newline="", encoding="utf-8") as f:
        levels = list(csv.DictReader(f))
    frames = defaultdict(lambda: {"t": [], "det": [], "lm": []})
    with open(os.path.join(sdir, "frames.csv"), newline="", encoding="utf-8") as f:
        rdr = csv.reader(f)
        head = next(rdr)
        it, ia, idt = head.index("t_s"), head.index("attempt"), head.index("detected")
        ilm = [head.index(c) for c in LM_COLS]
        for row in rdr:
            if only_attempt is not None and (len(row) < len(head) or row[ia] != str(only_attempt)):
                continue                      # mode dalam game: hanya percobaan ini; baris yang belum utuh dilewati
            fr = frames[row[ia]]
            fr["t"].append(float(row[it]))
            det = row[idt] == "1" and row[ilm[0]] != ""
            fr["det"].append(det)
            fr["lm"].append([float(row[i]) for i in ilm] if det else None)
    out = {}
    for att, fr in frames.items():
        order = np.argsort(fr["t"], kind="stable")
        t = np.array(fr["t"])[order]
        det = np.array(fr["det"])[order]
        lm = np.full((len(t), NUM_LANDMARKS, 3), np.nan)
        for k, i in enumerate(order):
            if fr["lm"][i] is not None:
                lm[k] = np.array(fr["lm"][i]).reshape(NUM_LANDMARKS, 3)
        out[att] = {"t": t, "det": det, "lm": lm}
    return meta, events, levels, out


def hold_episodes(events):
    """Episode pemertahanan dari event kontrol satu percobaan (urut waktu)."""
    eps, cur = [], None
    for e in events:
        typ, t = e.get("type"), _f(e.get("t_s"))
        if typ == "dwell_start":
            cur = {"t_start": t, "label": e.get("label"), "gesture": e.get("gesture")}
        elif typ in ("confirm", "dwell_reset") and cur is not None:
            ep = dict(cur, t_end=t, outcome="confirm" if typ == "confirm" else "reset",
                      reason=e.get("reason") or "", dwell_s=_f(e.get("dwell_s")), held_s=_f(e.get("held_s")),
                      gesture=cur.get("gesture") or e.get("gesture"))
            ep["T_dwell_s"] = ep["dwell_s"] if typ == "confirm" else ep["held_s"]
            if ep["T_dwell_s"] is None:
                ep["T_dwell_s"] = t - cur["t_start"]
            eps.append(ep)
            cur = None
        elif typ == "release" and eps and eps[-1]["outcome"] == "confirm":
            eps[-1]["hold_after_confirm_s"] = _f(e.get("hold_after_confirm_s"))
        elif typ == "control_reset":
            cur = None
    return eps


def loss_runs(t, det, min_loss_s):
    """
    Run frame berturut-turut tanpa tangan dengan durasi >= min_loss_s: [(t_mulai, t_akhir, durasi)].
    Durasi = dari frame hilang pertama sampai frame terdeteksi berikutnya (atau frame terakhir level).
    """
    runs, k, n = [], 0, len(t)
    while k < n:
        if det[k]:
            k += 1
            continue
        s = k
        while k < n and not det[k]:
            k += 1
        t_end = t[k] if k < n else t[n - 1]
        d = float(t_end - t[s])
        if d >= min_loss_s:
            runs.append((float(t[s]), float(t_end), d))
    return runs


# ----------------------------------------------------------------------------
# Analisis
# ----------------------------------------------------------------------------
def analyse_session(sdir, params=PARAMS, only_attempt=None):
    """only_attempt: hanya hitung satu percobaan (dipakai tampilan hasil di game); None = seluruh sesi."""
    meta, events, levels, frames = load_session(sdir, only_attempt)
    cam = meta.get("camera_actual") or {}
    W = cam.get("width") or params["default_camera"][0]
    H = cam.get("height") or params["default_camera"][1]
    base = {"session_id": meta.get("session_id"), "participant": meta.get("participant"),
            "hand_condition": meta.get("hand_condition"), "hand_side": meta.get("hand_side"),
            "uji": bool(meta.get("uji"))}
    ev_by = defaultdict(list)
    for e in events:
        if e.get("source") == "control" or e.get("type") in ("dwell_start", "confirm", "dwell_reset", "release",
                                                              "control_reset"):
            ev_by[e.get("attempt")].append(e)
    lvl_rows, ep_rows, tr_rows, ci_rows = [], [], [], []
    for lv in levels:
        att = lv.get("attempt")
        if only_attempt is not None and str(att) != str(only_attempt):
            continue
        key = dict(base, level=int(_f(lv.get("level_number")) or 0), attempt=int(_f(att) or 0))
        t0, t1 = _f(lv.get("t_start_s")), _f(lv.get("t_end_s"))
        evs = sorted([e for e in ev_by.get(att, []) if e.get("level") not in ("", None)],
                     key=lambda e: _f(e.get("t_s")) or 0)
        fr = frames.get(att, {"t": np.array([]), "det": np.array([], bool), "lm": np.zeros((0, 21, 3))})
        t, det, lm = fr["t"], fr["det"], fr["lm"]
        if t0 is not None and t1 is not None and len(t):
            m = (t >= t0 - 1e-6) & (t <= t1 + 1e-6)
            t, det, lm = t[m], det[m], lm[m]

        # --- episode pemertahanan: Dwell Stability + Pose Consistency
        eps = hold_episodes(evs)
        for i, ep in enumerate(eps):
            m = (t >= ep["t_start"]) & (t <= ep["t_end"]) & det if len(t) else np.array([], bool)
            pc = pose_consistency(lm[m]) if m.sum() >= params["min_hold_frames"] else None
            ep_rows.append(dict(key, episode=i + 1, gesture=ep.get("gesture"), label=ep.get("label"),
                                t_start_s=round(ep["t_start"], 4), t_end_s=round(ep["t_end"], 4),
                                outcome=ep["outcome"], reset_reason=ep["reason"],
                                T_dwell_s=_r(ep["T_dwell_s"]), hold_after_confirm_s=_r(ep.get("hold_after_confirm_s")),
                                max_hold_s=_r((ep["T_dwell_s"] or 0) + (ep.get("hold_after_confirm_s") or 0)),
                                n_frames=int(m.sum()), pose_consistency=_r(pc, 6)))

        # --- segmen transisi: Trajectory Smoothness (LDLJ)
        confirmed = [ep for ep in eps if ep["outcome"] == "confirm"]
        for k in range(1, len(confirmed)):
            a, b = confirmed[k - 1], confirmed[k]
            s0, s1 = a["t_end"], b["t_start"]
            m = (t >= s0) & (t <= s1) if len(t) else np.array([], bool)
            pts = lm[m]
            # baris tanpa tangan bernilai NaN di semua landmark -> rata-rata NaN (diinterpolasi/ditolak di ldlj)
            pos = (pts[:, :, :2].mean(axis=1) if params["point"] == "centroid" else pts[:, 0, :2]) \
                if len(pts) else np.zeros((0, 2))
            pos = pos * np.array([W, H])
            val, info = ldlj(t[m], pos, params) if m.sum() >= 2 else (None, {"reason": "frame_kurang", "T_s": s1 - s0})
            tr_rows.append(dict(key, transition=k, from_gesture=a.get("gesture"), to_gesture=b.get("gesture"),
                                t_start_s=round(s0, 4), t_end_s=round(s1, 4), T_s=_r(info.get("T_s")),
                                D_px=_r(info.get("D_px"), 2), n_frames=info.get("n_frames"),
                                missing_frames=info.get("missing_frames"), ldlj=_r(val, 4),
                                excluded_reason=info.get("reason", "")))

        # --- Control Interruptions
        runs = loss_runs(t, det, params["min_loss_s"]) if len(t) else []
        for r in runs:
            ci_rows.append(dict(key, t_s=round(r[0], 4), kind="kehilangan_deteksi", duration_s=_r(r[2])))
        for e in evs:
            if e.get("type") == "dwell_reset" and e.get("reason") == "low_confidence":
                ci_rows.append(dict(key, t_s=_r(_f(e.get("t_s"))), kind="input_tidak_valid", duration_s=None))
        n_ci = len(runs) + sum(1 for e in evs if e.get("type") == "dwell_reset" and e.get("reason") == "low_confidence")

        # --- ringkasan level
        lv_eps = [r for r in ep_rows if r["attempt"] == key["attempt"] and r["session_id"] == key["session_id"]]
        lv_tr = [r for r in tr_rows if r["attempt"] == key["attempt"] and r["session_id"] == key["session_id"]]
        ld = [r["ldlj"] for r in lv_tr if r["ldlj"] is not None]
        pcs = [r["pose_consistency"] for r in lv_eps if r["outcome"] == "confirm" and r["pose_consistency"] is not None]
        tdw = [r["T_dwell_s"] for r in lv_eps if r["T_dwell_s"] is not None]
        resets = Counter(r["reset_reason"] for r in lv_eps if r["outcome"] == "reset")
        play_s = (t1 - t0 - (_f(lv.get("paused_s")) or 0)) if (t0 is not None and t1 is not None) else None
        lvl_rows.append(dict(
            key, status=lv.get("status"), completion_time_s=_f(lv.get("completion_time_s")),
            hcr_percent=_f(lv.get("hcr_percent")),
            ts_ldlj_mean=_r(np.mean(ld) if ld else None, 4), ts_ldlj_median=_r(np.median(ld) if ld else None, 4),
            ts_n_valid=len(ld), ts_n_excluded=len(lv_tr) - len(ld),
            pc_mean=_r(np.mean(pcs) if pcs else None, 6), pc_n=len(pcs),
            dwell_mean_s=_r(np.mean(tdw) if tdw else None), dwell_max_hold_s=_r(max((r["max_hold_s"] or 0) for r in lv_eps) if lv_eps else None),
            dwell_episodes=len(lv_eps), dwell_resets=sum(resets.values()),
            dwell_resets_changed=resets.get("changed", 0), dwell_resets_lost=resets.get("lost", 0),
            dwell_resets_low_conf=resets.get("low_confidence", 0),
            dwell_resets_other=sum(v for k, v in resets.items() if k not in ("changed", "lost", "low_confidence")),
            ci_count=n_ci, ci_loss_runs=len(runs), ci_per_min=_r(n_ci / (play_s / 60) if play_s else None, 3),
            frames=int(len(t)), frames_detected=int(det.sum()) if len(t) else 0,
            play_s=_r(play_s),
        ))
    return lvl_rows, ep_rows, tr_rows, ci_rows


def _r(v, nd=4):
    return None if v is None or (isinstance(v, float) and v != v) else round(float(v), nd)


def find_sessions(stage2_root):
    out = []
    if not os.path.isdir(stage2_root):
        return out
    for code in sorted(os.listdir(stage2_root)):
        pdir = os.path.join(stage2_root, code)
        if os.path.isdir(pdir):
            for sid in sorted(os.listdir(pdir)):
                d = os.path.join(pdir, sid)
                if all(os.path.exists(os.path.join(d, f)) for f in ("session.json", "frames.csv", "events.csv", "levels.csv")):
                    out.append(d)
    return out


COMPARE_METRICS = ("ts_ldlj_mean", "pc_mean", "dwell_mean_s", "dwell_max_hold_s", "dwell_resets", "ci_count",
                   "ci_per_min", "completion_time_s", "hcr_percent")


def compare(levels):
    """Per pasien x level: percobaan TERAKHIR tiap kondisi tangan, paretik vs nonparetik berdampingan."""
    last = {}
    for r in sorted(levels, key=lambda r: (r["session_id"] or "", r["attempt"])):
        last[(r["participant"], r["level"], r["hand_condition"])] = r
    rows = []
    for p, lv in sorted({(k[0], k[1]) for k in last}):
        a, b = last.get((p, lv, "paretik")), last.get((p, lv, "nonparetik"))
        row = {"participant": p, "level": lv}
        for m in COMPARE_METRICS:
            row[f"{m}_paretik"] = a.get(m) if a else None
            row[f"{m}_nonparetik"] = b.get(m) if b else None
        rows.append(row)
    return rows


def run(stage2_root="data/stage2", out_dir="data/msa", include_uji=False, params=PARAMS, progress=None):
    os.makedirs(out_dir, exist_ok=True)
    L, E, T, C, skipped = [], [], [], [], []
    sessions = find_sessions(stage2_root)
    for i, d in enumerate(sessions):
        with open(os.path.join(d, "session.json"), encoding="utf-8") as f:
            if json.load(f).get("uji") and not include_uji:
                skipped.append(os.path.basename(d))
                continue
        if progress:
            progress(f"{i + 1}/{len(sessions)} {os.path.basename(d)}")
        l, e, t, c = analyse_session(d, params)
        L += l
        E += e
        T += t
        C += c
    cmp = compare(L)
    for name, rows in (("msa_levels", L), ("msa_episodes", E), ("msa_transitions", T), ("msa_interruptions", C),
                       ("msa_compare", cmp)):
        _write(os.path.join(out_dir, f"{name}.csv"), rows)
    info = {"msa_version": MSA_VERSION, "created_at": datetime.now().isoformat(timespec="seconds"),
            "stage2_root": os.path.abspath(stage2_root), "params": params, "include_uji": include_uji,
            "n_sessions": len(sessions) - len(skipped), "skipped_uji": skipped, "n_levels": len(L),
            "n_hold_episodes": len(E), "n_transitions": len(T),
            "n_transitions_valid": sum(1 for r in T if r["ldlj"] is not None),
            "excluded_transitions": dict(Counter(r["excluded_reason"] for r in T if r["ldlj"] is None)),
            "definitions": {
                "trajectory_smoothness": "LDLJ (Pers. 2.11) pada segmen confirm(k) -> dwell_start yang menghasilkan confirm(k+1); "
                                         "centroid landmark x-y piksel; resample + Butterworth orde 2 low-pass, maju-mundur",
                "pose_consistency": "Pers. 2.13 pada episode dwell_start -> confirm; P_i = 63 koordinat ternormalisasi",
                "dwell_stability": "T_dwell rata-rata (Pers. 2.14) seluruh episode (confirm: dwell_s; reset: held_s), "
                                   "durasi maksimum (dwell + tahan setelah confirm), R_dwell = jumlah dwell_reset (Pers. 2.15)",
                "control_interruptions": "run kehilangan deteksi >= min_loss_s + dwell_reset alasan low_confidence "
                                         "(Pers. 2.16); pergantian gestur (changed) dikecualikan",
            },
            "note": "Indikator deskriptif; bukan bukti pemulihan klinis. Empat parameter tidak digabung."}
    with open(os.path.join(out_dir, "msa_info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    return info


def _write(path, rows):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols or ["(kosong)"])
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r.get(k) is None else r.get(k) for k in cols})
    os.replace(tmp, path)


def main():
    p = argparse.ArgumentParser(description="Motion Stability Analysis dari log Tahap 2")
    p.add_argument("--stage2", default="data/stage2")
    p.add_argument("--out", default="data/msa")
    p.add_argument("--sertakan-uji", action="store_true")
    p.add_argument("--titik", choices=["centroid", "wrist"], default=PARAMS["point"])
    p.add_argument("--lowpass", type=float, default=PARAMS["lowpass_hz"])
    a = p.parse_args()
    params = dict(PARAMS, point=a.titik, lowpass_hz=a.lowpass)
    info = run(a.stage2, a.out, a.sertakan_uji, params, progress=print)
    print(json.dumps({k: info[k] for k in ("n_sessions", "n_levels", "n_hold_episodes", "n_transitions",
                                           "n_transitions_valid", "excluded_transitions")}, indent=2))


if __name__ == "__main__":
    main()

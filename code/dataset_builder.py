r"""
dataset_builder.py
==================
Data Tahap 1 (alat akuisisi) -> dataset siap fine tuning, sesuai Subbab 3.3.2-3.3.4 proposal.

Langkah:
  1. Ambil percobaan yang DITERIMA operator (trials.csv, accepted = 1) dari tangan paretik.
     Jendela rekam satu percobaan = pose efektif (default 2 detik, session.json).
  2. Sampling 5 FPS berbasis waktu: untuk setiap titik t = 0; 0,2; ...; 1,8 s dipilih frame
     dengan t_trial_s terdekat (Tabel 3.6: 10 frame per percobaan). Berbasis waktu agar
     tetap benar bila laju kamera tidak tepat 30 FPS.
  3. Pemeriksaan kualitas (Subbab 3.3.3a): frame terpilih DIKELUARKAN bila landmark tidak
     terdeteksi, tidak lengkap (63 nilai), bernilai tidak hingga, atau tangan degeneratif
     (jarak maksimum ke wrist = 0). Frame yang dikeluarkan tidak diganti frame lain.
  4. 76 fitur dihitung dengan gesture_pipeline.engineer_features (fungsi yang sama dengan
     game) -> konsisten antara training dan real-time.
  5. Patient-wise split 60:20:20 (6/2/2 untuk 10 pasien; 9/3/3 bila 15 pasien), acak dengan seed
     tetap yang dicatat, atau pembagian manual. Bila sisi paretik tiap pasien diketahui, pembagian
     DISTRATIFIKASI menurut sisi (kiri/kanan) agar val dan test memuat kedua sisi.
     Satu pasien hanya ada di satu kelompok.

Label kelas diturunkan dari NAMA gestur (kolom `gesture`) memakai GESTURE_LABELS yang
berlaku, bukan dari kolom gesture_index lama (urutan label sempat dikoreksi 28-10-2026).

Kode P99 (uji coba peneliti) dikeluarkan secara default.
Nama pasien tidak pernah dibaca: kunci_identitas.csv tidak disentuh.

Keluaran (data/dataset/):
    records.csv         satu baris per frame yang lolos QC: info + 63 landmark mentah + 76 fitur
    qc_trials.csv       satu baris per percobaan diterima: frame tersampel, lolos, alasan keluar
    qc_summary.csv      jumlah record per pasien x gestur
    dataset_info.json   parameter, jumlah, sumber sesi
    split.json          pembagian pasien (dibuat oleh make_split / disimpan dari aplikasi)
"""

import csv
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gesture_pipeline import GESTURE_LABELS, LABEL_TO_INDEX, NUM_LANDMARKS, engineer_features  # noqa: E402

DATASET_VERSION = "dataset-v1"
SAMPLE_FPS = 5.0
DEFAULT_HOLD_S = 2.0
EXCLUDED_CODES_DEFAULT = ("P99",)
SPLIT_NAMES = ("train", "val", "test")
SPLIT_RATIOS = (0.6, 0.2, 0.2)
DEFAULT_SEED = 42

LANDMARK_COLUMNS = [f"lm{i}_{axis}" for i in range(NUM_LANDMARKS) for axis in ("x", "y", "z")]
FEATURE_COLUMNS = [f"f{i:02d}" for i in range(76)]
RECORD_INFO_COLUMNS = ["participant", "session_id", "hand_side", "trial_id", "attempt_id", "gesture", "label",
                       "repetition", "gesture_form", "sample_idx", "t_target_s", "t_trial_s", "frame_in_trial",
                       "handedness_label", "handedness_score"]
RECORD_COLUMNS = RECORD_INFO_COLUMNS + LANDMARK_COLUMNS + FEATURE_COLUMNS
QC_TRIAL_COLUMNS = ["participant", "session_id", "attempt_id", "gesture", "repetition", "gesture_form",
                    "n_frames_raw", "effective_fps", "n_sampled", "n_valid", "excluded_not_detected",
                    "excluded_incomplete", "excluded_degenerate", "max_time_gap_s"]


# ----------------------------------------------------------------------------
# Membaca data Tahap 1
# ----------------------------------------------------------------------------
def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find_sessions(stage1_root):
    """Daftar folder sesi Tahap 1: data/stage1/<P>/<session_id>/ yang punya session.json."""
    out = []
    if not os.path.isdir(stage1_root):
        return out
    for code in sorted(os.listdir(stage1_root)):
        pdir = os.path.join(stage1_root, code)
        if not os.path.isdir(pdir):
            continue
        for sid in sorted(os.listdir(pdir)):
            sdir = os.path.join(pdir, sid)
            if os.path.isfile(os.path.join(sdir, "session.json")):
                out.append(sdir)
    return out


def load_session(sdir):
    with open(os.path.join(sdir, "session.json"), encoding="utf-8") as f:
        meta = json.load(f)
    trials = _read_csv(os.path.join(sdir, "trials.csv")) if os.path.exists(os.path.join(sdir, "trials.csv")) else []
    frames = defaultdict(list)
    fpath = os.path.join(sdir, "frames.csv")
    if os.path.exists(fpath):
        for row in _read_csv(fpath):
            frames[row["attempt_id"]].append(row)
    return meta, trials, frames


def session_summary(sdir):
    """Ringkasan satu sesi untuk aplikasi (tanpa identitas)."""
    meta, trials, frames = load_session(sdir)
    acc = [t for t in trials if str(t.get("accepted")) == "1"]
    return {
        "session_id": meta.get("session_id", os.path.basename(sdir)),
        "participant": meta.get("participant", ""),
        "hand_side": meta.get("hand_side", ""),
        "started_at": meta.get("started_at", ""),
        "ended_at": meta.get("ended_at", ""),
        "end_reason": meta.get("end_reason", ""),
        "n_attempts": len(trials),
        "n_accepted": len(acc),
        "n_redo": sum(1 for t in trials if t.get("decision") == "redo"),
        "n_skipped": sum(1 for t in trials if t.get("decision") == "skipped"),
        "accepted_per_gesture": dict(Counter(t["gesture"] for t in acc)),
        "mean_detection_rate": (float(np.mean([float(t["detection_rate"]) for t in acc]))
                                if acc else None),
        "camera_actual": meta.get("camera_actual"),
        "hold_seconds": (meta.get("protocol") or {}).get("hold_seconds", DEFAULT_HOLD_S),
        "uji": (meta.get("participant_info") or {}).get("memenuhi_syarat") == "uji_coba_peneliti",
    }


# ----------------------------------------------------------------------------
# Sampling dan QC
# ----------------------------------------------------------------------------
def sample_targets(hold_s=DEFAULT_HOLD_S, fps=SAMPLE_FPS):
    """t = 0, 1/fps, ... < hold_s  (2 s x 5 FPS -> 10 titik)."""
    n = int(round(hold_s * fps))
    return [round(k / fps, 6) for k in range(n)]


def select_frames(frame_rows, targets):
    """
    Untuk setiap waktu target dipilih frame dengan t_trial_s terdekat (tanpa memakai
    frame yang sama dua kali). Mengembalikan [(sample_idx, t_target, row), ...].
    """
    rows = sorted(frame_rows, key=lambda r: float(r["t_trial_s"]))
    times = np.array([float(r["t_trial_s"]) for r in rows])
    used = set()
    out = []
    for k, t in enumerate(targets):
        if len(times) == 0:
            break
        order = np.argsort(np.abs(times - t), kind="stable")
        for idx in order:
            if idx not in used:
                used.add(int(idx))
                out.append((k, t, rows[int(idx)]))
                break
    return out


def landmarks_from_row(row):
    """(21, 3) array atau (None, alasan)."""
    if str(row.get("detected", "0")) != "1":
        return None, "not_detected"
    vals = []
    for c in LANDMARK_COLUMNS:
        v = row.get(c, "")
        if v in ("", None):
            return None, "incomplete"
        try:
            vals.append(float(v))
        except ValueError:
            return None, "incomplete"
    arr = np.array(vals, dtype=float).reshape(NUM_LANDMARKS, 3)
    if not np.all(np.isfinite(arr)):
        return None, "incomplete"
    if np.max(np.linalg.norm(arr - arr[0], axis=1)) <= 0:
        return None, "degenerate"
    return arr, None


def build_dataset(stage1_root, out_dir=None, exclude_codes=EXCLUDED_CODES_DEFAULT, fps=SAMPLE_FPS,
                  progress=None):
    """
    Bangun records.csv, qc_trials.csv, qc_summary.csv, dataset_info.json.
    Mengembalikan dict ringkasan (sama dengan dataset_info.json).
    """
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.normpath(stage1_root)), "dataset")
    os.makedirs(out_dir, exist_ok=True)
    exclude = set(exclude_codes or ())
    sessions = find_sessions(stage1_root)

    records, qc_rows, sources, warnings = [], [], [], []
    for i, sdir in enumerate(sessions):
        meta, trials, frames = load_session(sdir)
        code = meta.get("participant", "")
        sid = meta.get("session_id", os.path.basename(sdir))
        if progress:
            progress(f"{i + 1}/{len(sessions)} {sid}")
        if code in exclude:
            sources.append({"session_id": sid, "participant": code, "used": False, "reason": "kode dikecualikan"})
            continue
        if meta.get("hand_status", "paretik") != "paretik":
            sources.append({"session_id": sid, "participant": code, "used": False, "reason": "bukan tangan paretik"})
            continue
        hold = float((meta.get("protocol") or {}).get("hold_seconds", DEFAULT_HOLD_S))
        targets = sample_targets(hold, fps)
        n_used = 0
        for t in trials:
            if str(t.get("accepted")) != "1":
                continue
            g = t["gesture"]
            if g not in LABEL_TO_INDEX:
                warnings.append(f"{sid} {t['attempt_id']}: gestur tidak dikenal '{g}', dilewati")
                continue
            rows = frames.get(t["attempt_id"], [])
            picked = select_frames(rows, targets)
            excl = Counter()
            valid = 0
            gaps = [abs(float(r["t_trial_s"]) - tt) for _, tt, r in picked]
            for k, tt, r in picked:
                lm, why = landmarks_from_row(r)
                if lm is None:
                    excl[why] += 1
                    continue
                feats = engineer_features(lm)
                rec = {
                    "participant": code, "session_id": sid, "hand_side": meta.get("hand_side", ""),
                    "trial_id": t["trial_id"], "attempt_id": t["attempt_id"], "gesture": g,
                    "label": LABEL_TO_INDEX[g], "repetition": t["repetition"],
                    "gesture_form": t.get("gesture_form", ""), "sample_idx": k, "t_target_s": f"{tt:.3f}",
                    "t_trial_s": r["t_trial_s"], "frame_in_trial": r["frame_in_trial"],
                    "handedness_label": r.get("handedness_label", ""),
                    "handedness_score": r.get("handedness_score", ""),
                }
                rec.update({c: f"{v:.7f}" for c, v in zip(LANDMARK_COLUMNS, lm.reshape(-1))})
                rec.update({c: f"{v:.7f}" for c, v in zip(FEATURE_COLUMNS, feats)})
                records.append(rec)
                valid += 1
            n_used += 1
            qc_rows.append({
                "participant": code, "session_id": sid, "attempt_id": t["attempt_id"], "gesture": g,
                "repetition": t["repetition"], "gesture_form": t.get("gesture_form", ""),
                "n_frames_raw": len(rows), "effective_fps": t.get("effective_fps", ""),
                "n_sampled": len(picked), "n_valid": valid,
                "excluded_not_detected": excl["not_detected"], "excluded_incomplete": excl["incomplete"],
                "excluded_degenerate": excl["degenerate"],
                "max_time_gap_s": f"{max(gaps):.3f}" if gaps else "",
            })
            if len(picked) < len(targets):
                warnings.append(f"{sid} {t['attempt_id']}: hanya {len(picked)} frame tersedia "
                                f"untuk {len(targets)} titik sampling")
        sources.append({"session_id": sid, "participant": code, "used": True, "accepted_trials": n_used})

    # duplikasi percobaan antar sesi (pasien yang sesinya dilanjutkan)
    seen = Counter((q["participant"], q["gesture"], q["repetition"]) for q in qc_rows)
    for (p, g, r), n in seen.items():
        if n > 1:
            warnings.append(f"{p}: {g} pengulangan {r} diterima {n} kali (beberapa sesi); semua dipakai")

    _write_csv(os.path.join(out_dir, "records.csv"), RECORD_COLUMNS, records)
    _write_csv(os.path.join(out_dir, "qc_trials.csv"), QC_TRIAL_COLUMNS, qc_rows)
    summary_rows = qc_summary(records, qc_rows)
    _write_csv(os.path.join(out_dir, "qc_summary.csv"), list(summary_rows[0].keys()) if summary_rows else
               ["participant"], summary_rows)

    n_sampled = sum(q["n_sampled"] for q in qc_rows)
    info = {
        "dataset_version": DATASET_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "stage1_root": os.path.abspath(stage1_root),
        "sample_fps": fps,
        "sampling": "berbasis waktu: frame dengan t_trial_s terdekat ke k/fps, k = 0..hold*fps-1",
        "qc_rules": ["landmark terdeteksi", "63 nilai lengkap dan hingga", "jarak maksimum ke wrist > 0"],
        "excluded_codes": sorted(exclude),
        "gesture_labels": list(GESTURE_LABELS),
        "n_participants": len({r["participant"] for r in records}),
        "participants": sorted({r["participant"] for r in records}),
        "n_trials_accepted": len(qc_rows),
        "n_frames_sampled": n_sampled,
        "n_records": len(records),
        "n_excluded_qc": n_sampled - len(records),
        "records_per_gesture": {g: sum(1 for r in records if r["gesture"] == g) for g in GESTURE_LABELS},
        "sources": sources,
        "warnings": warnings,
    }
    with open(os.path.join(out_dir, "dataset_info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    return info


def qc_summary(records, qc_rows):
    """Satu baris per pasien: record per gestur, total, percobaan, frame dikeluarkan."""
    parts = sorted({q["participant"] for q in qc_rows})
    rows = []
    for p in parts:
        qs = [q for q in qc_rows if q["participant"] == p]
        row = {"participant": p, "trials_accepted": len(qs)}
        for g in GESTURE_LABELS:
            row[f"records_{g}"] = sum(1 for r in records if r["participant"] == p and r["gesture"] == g)
        row["records_total"] = sum(row[f"records_{g}"] for g in GESTURE_LABELS)
        row["frames_sampled"] = sum(q["n_sampled"] for q in qs)
        row["frames_excluded"] = row["frames_sampled"] - row["records_total"]
        row["trials_sebagian"] = sum(1 for q in qs if q["gesture_form"] == "sebagian")
        rows.append(row)
    return rows


def _write_csv(path, columns, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


# ----------------------------------------------------------------------------
# Patient-wise split
# ----------------------------------------------------------------------------
def split_counts(n, ratios=SPLIT_RATIOS):
    """60:20:20 -> 15 pasien = 9/3/3. Validation dan test dibulatkan, sisanya training."""
    n_val = int(round(n * ratios[1]))
    n_test = int(round(n * ratios[2]))
    n_train = n - n_val - n_test
    return n_train, n_val, n_test


SIDES = ("kiri", "kanan")


def participant_sides(records):
    """{kode pasien: sisi paretik} dari kolom hand_side records.csv (sisi terbanyak bila bercampur)."""
    per = defaultdict(Counter)
    for r in records:
        side = str(r.get("hand_side", "")).strip().lower()
        if side in SIDES:
            per[r["participant"]][side] += 1
    return {p: c.most_common(1)[0][0] for p, c in per.items()}


def _stratified_groups(parts, rng, sides, n_val, n_test):
    """Test lalu val diisi bergantian dari sisi yang sisanya paling banyak; sisanya train."""
    pools = {s: [p for p in rng.permutation(parts) if sides[str(p)] == s] for s in SIDES}
    pools = {s: [str(p) for p in v] for s, v in pools.items()}
    tie_order = list(rng.permutation(len(SIDES)))          # urutan sisi saat sisa sama banyak
    def take():
        best = max(SIDES, key=lambda s: (len(pools[s]), -tie_order[SIDES.index(s)]))
        return pools[best].pop(0)
    test = [take() for _ in range(n_test)]
    val = [take() for _ in range(n_val)]
    train = [p for s in SIDES for p in pools[s]]
    return {"train": sorted(train), "val": sorted(val), "test": sorted(test)}


def make_split(participants, seed=DEFAULT_SEED, ratios=SPLIT_RATIOS, sides=None):
    """
    Patient-wise split. Tanpa `sides` (atau bila ada pasien tanpa sisi): acak murni dengan seed.
    Dengan `sides` ({kode: 'kiri'|'kanan'}): terstratifikasi menurut sisi paretik.
    """
    parts = sorted(set(participants))
    rng = np.random.default_rng(seed)
    n_train, n_val, n_test = split_counts(len(parts), ratios)
    if sides and all(sides.get(p) in SIDES for p in parts):
        groups = _stratified_groups(parts, rng, sides, n_val, n_test)
        method = "terstratifikasi_sisi"
    else:
        order = [str(p) for p in rng.permutation(parts)]
        groups = {
            "train": sorted(order[:n_train]),
            "val": sorted(order[n_train:n_train + n_val]),
            "test": sorted(order[n_train + n_val:]),
        }
        method = "acak"
    out = {"method": method, "seed": seed, "ratios": list(ratios), "groups": groups,
           "created_at": datetime.now().isoformat(timespec="seconds")}
    if method == "terstratifikasi_sisi":
        out["sides"] = {p: sides[p] for p in parts}
    return out


def validate_split(split, participants):
    """Daftar masalah (kosong = valid): pasien ganda, pasien tak terbagi, pasien tak dikenal."""
    problems = []
    groups = split.get("groups", {})
    seen = {}
    for name in SPLIT_NAMES:
        for p in groups.get(name, []):
            if p in seen:
                problems.append(f"{p} ada di dua kelompok ({seen[p]} dan {name})")
            seen[p] = name
    for p in sorted(set(participants) - set(seen)):
        problems.append(f"{p} belum masuk kelompok mana pun")
    for p in sorted(set(seen) - set(participants)):
        problems.append(f"{p} tidak ada di dataset")
    for name in SPLIT_NAMES:
        if not groups.get(name):
            problems.append(f"kelompok {name} kosong")
    return problems


def save_split(out_dir, split, participants):
    problems = validate_split(split, participants)
    if problems:
        raise ValueError("; ".join(problems))
    split = dict(split)
    split["saved_at"] = datetime.now().isoformat(timespec="seconds")
    with open(os.path.join(out_dir, "split.json"), "w", encoding="utf-8") as f:
        json.dump(split, f, indent=2, ensure_ascii=False)
    return split


def load_split(out_dir):
    path = os.path.join(out_dir, "split.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------------------
# Memuat dataset untuk training / evaluasi
# ----------------------------------------------------------------------------
def load_records(out_dir):
    return _read_csv(os.path.join(out_dir, "records.csv"))


def arrays_for(records, participants):
    """(landmark mentah N x 21 x 3, fitur N x 76, label N, info baris) untuk sekumpulan pasien."""
    sel = [r for r in records if r["participant"] in set(participants)]
    lm = np.array([[float(r[c]) for c in LANDMARK_COLUMNS] for r in sel], dtype=float).reshape(-1, NUM_LANDMARKS, 3)
    x = np.array([[float(r[c]) for c in FEATURE_COLUMNS] for r in sel], dtype=np.float32)
    y = np.array([int(r["label"]) for r in sel], dtype=int)
    return lm, x.reshape(-1, 76), y, sel


def split_table(records, split):
    """Jumlah pasien dan record per kelompok x gestur (pengganti Tabel 3.7 dengan angka aktual)."""
    out = []
    for name in SPLIT_NAMES:
        ps = split["groups"].get(name, [])
        rs = [r for r in records if r["participant"] in set(ps)]
        row = {"kelompok": name, "pasien": len(ps), "kode": " ".join(ps), "records": len(rs)}
        for g in GESTURE_LABELS:
            row[g] = sum(1 for r in rs if r["gesture"] == g)
        row["sisi_kiri"] = len({r["participant"] for r in rs if r["hand_side"] == "kiri"})
        row["sisi_kanan"] = len({r["participant"] for r in rs if r["hand_side"] == "kanan"})
        out.append(row)
    return out


def main():
    import argparse
    p = argparse.ArgumentParser(description="Bangun dataset fine tuning dari data Tahap 1")
    p.add_argument("--stage1", default="data/stage1")
    p.add_argument("--out", default="data/dataset")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--ikutkan-p99", action="store_true", help="ikutkan data uji coba P99")
    a = p.parse_args()
    info = build_dataset(a.stage1, a.out, exclude_codes=() if a.ikutkan_p99 else EXCLUDED_CODES_DEFAULT,
                         progress=print)
    print(json.dumps({k: info[k] for k in ("n_participants", "n_trials_accepted", "n_frames_sampled",
                                           "n_records", "n_excluded_qc", "records_per_gesture")}, indent=2))
    for w in info["warnings"]:
        print("[PERINGATAN]", w)
    if info["n_participants"] >= 3 and not load_split(a.out):
        split = make_split(info["participants"], a.seed, sides=participant_sides(load_records(a.out)))
        save_split(a.out, split, info["participants"])
        print("[INFO] split.json dibuat:", split["groups"])


if __name__ == "__main__":
    main()

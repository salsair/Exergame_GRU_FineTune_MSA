"""
progress_store.py
=================
Training History, Personal Best, dan Leaderboard (Subbab 3.3.7c-d proposal).

Satu file gabungan data/stage2/riwayat_permainan.csv (satu baris per level yang
dimainkan, lintas sesi). Hanya kode partisipan, tanpa nama.

Elemen gamifikasi ini TIDAK digunakan sebagai indikator kondisi klinis.

Aturan:
  Personal Best (per partisipan, per kondisi tangan, per level):
    completed dengan waktu tercepat; bila belum pernah completed, heart terbanyak
    lalu waktu tercepat.
  Leaderboard (per kondisi tangan): peringkat berdasarkan level tertinggi yang
    completed (Level Achievement), lalu waktu penyelesaian terbaik pada level itu.
    Sesi uji coba (uji=1) tidak masuk leaderboard.
"""

import csv
import os

HISTORY_FILE = "riwayat_permainan.csv"
HISTORY_COLUMNS = [
    "tanggal", "waktu", "session_id", "participant", "hand_condition", "hand_side", "uji",
    "level_number", "status", "completion_time_s", "hearts_collected", "hearts_target", "hcr_percent",
    "ended_by",
]


def _f(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _rank_key(row):
    """Semakin kecil semakin baik."""
    completed = row["status"] == "completed"
    return (0 if completed else 1,
            0.0 if completed else -_f(row["hearts_collected"]),
            _f(row["completion_time_s"], 1e9))


class ProgressStore:
    def __init__(self, root):
        self.root = root
        self.path = os.path.join(root, HISTORY_FILE)

    # ------------------------------------------------------------------
    def rows(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def add(self, session, result, when):
        """session: dict session_id/participant/hand_condition/hand_side/uji; result: hasil level."""
        os.makedirs(self.root, exist_ok=True)
        new = not os.path.exists(self.path)
        row = {
            "tanggal": when.strftime("%Y-%m-%d"),
            "waktu": when.strftime("%H:%M:%S"),
            "session_id": session["session_id"],
            "participant": session["participant"],
            "hand_condition": session["hand_condition"],
            "hand_side": session["hand_side"],
            "uji": 1 if session.get("uji") else 0,
            "level_number": result["level_number"],
            "status": result["status"],
            "completion_time_s": result["completion_time_s"],
            "hearts_collected": result["hearts_collected"],
            "hearts_target": result["hearts_target"],
            "hcr_percent": result["hcr_percent"],
            "ended_by": result["ended_by"],
        }
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=HISTORY_COLUMNS)
            if new:
                w.writeheader()
            w.writerow(row)
        return row

    # ------------------------------------------------------------------
    def history(self, participant, hand_condition=None):
        """Training History: terbaru di atas."""
        out = [r for r in self.rows() if r["participant"] == participant
               and (hand_condition is None or r["hand_condition"] == hand_condition)]
        return sorted(out, key=lambda r: (r["tanggal"], r["waktu"]), reverse=True)

    def personal_best(self, participant, hand_condition):
        """{level_number: baris terbaik}."""
        best = {}
        for r in self.rows():
            if r["participant"] != participant or r["hand_condition"] != hand_condition:
                continue
            lv = int(r["level_number"])
            if lv not in best or _rank_key(r) < _rank_key(best[lv]):
                best[lv] = r
        return best

    def is_new_personal_best(self, participant, hand_condition, result):
        """Dipanggil SEBELUM add(): apakah hasil ini lebih baik dari PB sebelumnya."""
        if result["status"] == "not_completed" and result["hearts_collected"] == 0:
            return False
        prev = self.personal_best(participant, hand_condition).get(int(result["level_number"]))
        cand = {"status": result["status"], "hearts_collected": result["hearts_collected"],
                "completion_time_s": result["completion_time_s"]}
        return prev is None or _rank_key(cand) < _rank_key(prev)

    def leaderboard(self, hand_condition, include_uji=False):
        """[{participant, level_achievement, best_time_s, rank}] terurut."""
        per = {}
        for r in self.rows():
            if r["hand_condition"] != hand_condition or (r["uji"] == "1" and not include_uji):
                continue
            if r["status"] != "completed":
                per.setdefault(r["participant"], None)
                continue
            lv, t = int(r["level_number"]), _f(r["completion_time_s"], 1e9)
            cur = per.get(r["participant"])
            if cur is None or lv > cur[0] or (lv == cur[0] and t < cur[1]):
                per[r["participant"]] = (lv, t)
        board = [{"participant": p, "level_achievement": v[0] if v else 0,
                  "best_time_s": v[1] if v else None} for p, v in per.items()]
        board.sort(key=lambda b: (-b["level_achievement"],
                                  b["best_time_s"] if b["best_time_s"] is not None else 1e9,
                                  b["participant"]))
        for i, b in enumerate(board, 1):
            b["rank"] = i
        return board

    def levels_attempted(self, participant, hand_condition, uji=False):
        """Level yang pernah dimainkan (untuk membatasi tangan nonparetik ke level yang dicoba tangan paretik)."""
        return sorted({int(r["level_number"]) for r in self.rows()
                       if r["participant"] == participant and r["hand_condition"] == hand_condition
                       and (r["uji"] == "1") == bool(uji)})

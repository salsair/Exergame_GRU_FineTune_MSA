"""
game_metrics.py
===============
Perhitungan evaluasi performa exergame (Subbab 2.13 proposal), murni Python.

  Completion Status   : completed / partially_completed / not_completed
  Completion Time     : CT = T_finish - T_start (Pers. 2.22), detik, tanpa waktu jeda
  Heart Completion Rate: HCR = Hc / Ht x 100% (Pers. 2.23), Ht = target heart level
  Level Achievement   : LA = level tertinggi yang berstatus completed (Pers. 2.24)
"""

COMPLETED = "completed"
PARTIAL = "partially_completed"
NOT_COMPLETED = "not_completed"


def completion_status(collected, target):
    if target <= 0:
        raise ValueError("target heart harus > 0")
    if collected >= target:
        return COMPLETED
    if collected > 0:
        return PARTIAL
    return NOT_COMPLETED


def heart_completion_rate(collected, target):
    if target <= 0:
        raise ValueError("target heart harus > 0")
    return 100.0 * min(collected, target) / target


def level_achievement(results):
    """Nomor level tertinggi yang completed; 0 bila belum ada."""
    done = [r["level_number"] for r in results
            if r.get("status") == COMPLETED and r.get("level_number")]
    return max(done) if done else 0


class LevelTimer:
    """Stopwatch level dalam milidetik (mis. pygame.time.get_ticks), tidak menghitung jeda."""

    def __init__(self):
        self.start_ms = None
        self._paused_at = None
        self._paused_total = 0

    def start(self, now_ms):
        self.start_ms = now_ms
        self._paused_at = None
        self._paused_total = 0

    @property
    def started(self):
        return self.start_ms is not None

    @property
    def paused(self):
        return self._paused_at is not None

    def pause(self, now_ms):
        if self.started and self._paused_at is None:
            self._paused_at = now_ms

    def resume(self, now_ms):
        if self._paused_at is not None:
            self._paused_total += now_ms - self._paused_at
            self._paused_at = None

    def elapsed_s(self, now_ms):
        if not self.started:
            return 0.0
        end = self._paused_at if self._paused_at is not None else now_ms
        return max(0.0, (end - self.start_ms - self._paused_total) / 1000.0)

    def paused_total_s(self, now_ms):
        extra = (now_ms - self._paused_at) if self._paused_at is not None else 0
        return (self._paused_total + extra) / 1000.0


def build_level_result(level_key, level_number, collected, target, elapsed_s,
                       time_limit_s, ended_by, extra=None):
    """
    ended_by: "target" (heart tercapai), "time" (batas waktu habis),
              "operator" (dihentikan operator lewat menu jeda).
    """
    ct = min(elapsed_s, time_limit_s) if (time_limit_s and ended_by == "time") else elapsed_s
    result = {
        "level_key": level_key,
        "level_number": level_number,
        "status": completion_status(collected, target),
        "completion_time_s": round(ct, 3),
        "time_limit_s": time_limit_s,
        "hearts_collected": int(collected),
        "hearts_target": int(target),
        "hcr_percent": round(heart_completion_rate(collected, target), 1),
        "ended_by": ended_by,
    }
    if extra:
        result.update(extra)
    return result


def format_mmss(seconds):
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"

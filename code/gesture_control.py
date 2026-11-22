"""
gesture_control.py
==================
Mesin keadaan kontrol gestur "gestur -> release -> gestur" (keputusan peneliti,
opsi A: tanpa kelas kelima).

Aturan:
  1. IDLE          : menunggu gestur. Frame valid untuk label L (argmax = L dan
                     probabilitas L >= confidence_threshold) -> masuk DWELL(L).
  2. DWELL(L)      : gestur L harus dipertahankan selama dwell_time_s.
                     - tercapai            -> event "confirm" (= SATU langkah),
                                              masuk WAIT_RELEASE(L).
                     - frame tidak valid berturut-turut >= dwell_grace_s
                                           -> event "dwell_reset" (Persamaan 2.15),
                                              kembali IDLE.
  3. WAIT_RELEASE(L): langkah berikutnya dikunci sampai gestur L dilepas, yaitu
                     selama >= release_time_s frame tidak lagi "menahan" L
                     (tangan hilang, argmax bukan L, atau probabilitas L <
                     release_threshold) -> event "release", kembali IDLE.

Release BUKAN langkah. Hanya event "confirm" yang menghasilkan aksi permainan.

Modul ini murni Python (tanpa kamera, model, atau pygame) agar dapat diuji.
Waktu `t` dalam detik dari jam monotonic yang sama dengan timestamp frame.
"""

DEFAULT_CONTROL = {
    "dwell_time_s": 2.0,           # baseline Ulfa (2026): DWELL_TIME_SECONDS = 2
    "confidence_threshold": 0.5,   # ambang masuk/konfirmasi gestur
    "release_threshold": 0.3,      # di bawah ini gestur dianggap dilepas
    "release_time_s": 0.3,         # lama release minimum
    "dwell_grace_s": 0.15,         # toleransi frame tidak valid sebelum dwell reset
}

IDLE = "IDLE"
DWELL = "DWELL"
WAIT_RELEASE = "WAIT_RELEASE"


def _argmax(probs):
    best_i, best_p = 0, probs[0]
    for i, p in enumerate(probs):
        if p > best_p:
            best_i, best_p = i, p
    return best_i, float(best_p)


class DwellReleaseController:
    def __init__(self, n_classes=4, dwell_time_s=2.0, confidence_threshold=0.5,
                 release_threshold=0.3, release_time_s=0.3, dwell_grace_s=0.15):
        if not (0.0 < release_threshold <= confidence_threshold <= 1.0):
            raise ValueError("harus 0 < release_threshold <= confidence_threshold <= 1")
        if dwell_time_s <= 0 or release_time_s < 0 or dwell_grace_s < 0:
            raise ValueError("durasi tidak valid")
        self.n_classes = n_classes
        self.dwell_time_s = float(dwell_time_s)
        self.confidence_threshold = float(confidence_threshold)
        self.release_threshold = float(release_threshold)
        self.release_time_s = float(release_time_s)
        self.dwell_grace_s = float(dwell_grace_s)
        self._clear()

    @classmethod
    def from_config(cls, config, n_classes=4):
        cfg = dict(DEFAULT_CONTROL)
        cfg.update(config or {})
        return cls(n_classes=n_classes, **cfg)

    def config(self):
        return {"dwell_time_s": self.dwell_time_s,
                "confidence_threshold": self.confidence_threshold,
                "release_threshold": self.release_threshold,
                "release_time_s": self.release_time_s,
                "dwell_grace_s": self.dwell_grace_s}

    # ------------------------------------------------------------------
    def _clear(self):
        self.state = IDLE
        self.label = None            # label kandidat (DWELL) / terkonfirmasi (WAIT_RELEASE)
        self._dwell_start = None
        self._invalid_since = None
        self._invalid_reason = None
        self._confirm_t = None
        self._release_since = None
        self._release_reason = None

    def reset(self, t, reason="reset"):
        """Kosongkan keadaan (mis. jeda, ganti level). Tidak dihitung sebagai dwell reset."""
        ev = []
        if self.state != IDLE:
            ev.append({"type": "control_reset", "t": t, "state": self.state,
                       "label": self.label, "reason": reason})
        self._clear()
        return ev

    # ------------------------------------------------------------------
    def _invalid_reason_for(self, probs, label):
        if probs is None:
            return "lost"
        top, p = _argmax(probs)
        if top != label and p >= self.confidence_threshold:
            return "changed"
        return "low_confidence"

    def _holding(self, probs, label):
        if probs is None:
            return False
        top, _ = _argmax(probs)
        return top == label and float(probs[label]) >= self.release_threshold

    def _try_start(self, t, probs, events):
        if probs is None:
            return
        top, p = _argmax(probs)
        if p >= self.confidence_threshold:
            self.state, self.label = DWELL, top
            self._dwell_start = t
            self._invalid_since = None
            events.append({"type": "dwell_start", "t": t, "label": top, "confidence": p})

    def update(self, t, probs):
        """
        probs: urutan probabilitas per kelas (panjang n_classes) atau None bila
        tangan tidak terdeteksi / model tidak tersedia. Mengembalikan list event.
        """
        if probs is not None and len(probs) != self.n_classes:
            raise ValueError(f"probs harus {self.n_classes} kelas, diterima {len(probs)}")
        events = []

        if self.state == IDLE:
            self._try_start(t, probs, events)

        elif self.state == DWELL:
            L = self.label
            valid = probs is not None and _argmax(probs)[0] == L and float(probs[L]) >= self.confidence_threshold
            if valid:
                self._invalid_since = None
                if t - self._dwell_start >= self.dwell_time_s:
                    events.append({"type": "confirm", "t": t, "label": L,
                                   "dwell_s": t - self._dwell_start,
                                   "confidence": float(probs[L])})
                    self.state = WAIT_RELEASE
                    self._confirm_t = t
                    self._release_since = None
            else:
                if self._invalid_since is None:
                    self._invalid_since = t
                    self._invalid_reason = self._invalid_reason_for(probs, L)
                if t - self._invalid_since >= self.dwell_grace_s:
                    events.append({"type": "dwell_reset", "t": t, "label": L,
                                   "held_s": self._invalid_since - self._dwell_start,
                                   "reason": self._invalid_reason})
                    self._clear()
                    self._try_start(t, probs, events)

        elif self.state == WAIT_RELEASE:
            L = self.label
            if self._holding(probs, L):
                self._release_since = None
            else:
                if self._release_since is None:
                    self._release_since = t
                    self._release_reason = self._invalid_reason_for(probs, L)
                if t - self._release_since >= self.release_time_s:
                    events.append({"type": "release", "t": t, "label": L,
                                   "hold_after_confirm_s": self._release_since - self._confirm_t,
                                   "reason": self._release_reason})
                    self._clear()
                    self._try_start(t, probs, events)
        return events

    # ------------------------------------------------------------------
    def dwell_progress(self, t):
        if self.state != DWELL or self._dwell_start is None:
            return 0.0
        return max(0.0, min(1.0, (t - self._dwell_start) / self.dwell_time_s))

    def waiting_release(self):
        return self.state == WAIT_RELEASE

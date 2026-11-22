"""
camera.py
=========
Input gestur untuk game: kamera -> MediaPipe Hands -> 76 fitur -> GRU ->
kontrol gestur-release (gesture_control.py) -> aksi langkah.

Perubahan dari baseline Ulfa (2026):
  - Kamera dibaca SATU kali per frame di thread terpisah. Baseline membaca kamera
    dan menjalankan MediaPipe dua kali per frame (process() dan get_frame()) dan
    game hanya ~8 FPS (temuan T1, S4, S6).
  - Fitur, label, konfigurasi kamera, dan MediaPipe diambil dari gesture_pipeline.py,
    sama persis dengan alat akuisisi Tahap 1 (konsistensi training dan real-time).
  - Kontrol "hold" baseline diganti mekanisme gestur -> release -> gestur.
  - Satu ambang confidence untuk semua level (baseline: ambang berbeda per level).
  - Pemetaan arah mengikuti Tabel 3.8 lewat GESTURE_TO_DIRECTION (perbaikan K1).
  - Tanpa kamera atau tanpa model, game tetap berjalan tanpa crash (S5).

Antarmuka yang dipakai modul lain tetap: process(), consume_action(),
get_dwell_progress(), get_frame(), evaluate_level(), release(), get_game_fps(),
serta atribut debug untuk camera_debug.py.
"""

import collections
import threading
import time

import cv2
import numpy as np
import pygame

from gesture_control import DwellReleaseController
from gesture_pipeline import (GESTURE_LABELS, GESTURE_TO_DIRECTION, NUM_FEATURES,
                              create_hands, engineer_features, extract_landmarks, open_camera)
from settings import CAMERA_INDEX, CAMERA_MIRROR, CAMERA_PREVIEW_SIZE, CONTROL_CONFIG, MODEL_PATH

# Game dianggap sedang memakai kontrol bila process() dipanggil dalam rentang ini.
# Di menu atau saat jeda process() tidak dipanggil, kontrol di-reset dan aksi dibuang.
ACTIVE_TIMEOUT_S = 0.3

from settings import GESTURE_DISPLAY as DISPLAY_NAMES   # nama gestur tampilan (bahasa Indonesia)


def load_gesture_model(path):
    """Muat model .keras dengan cara yang sama seperti baseline; validasi bentuk I/O."""
    from tensorflow.keras.models import load_model
    from keras.initializers import Orthogonal
    from keras.utils import custom_object_scope

    with custom_object_scope({'Orthogonal': Orthogonal}):
        model = load_model(path, compile=False, safe_mode=False)
    in_shape, out_shape = model.input_shape, model.output_shape
    if in_shape[-1] != NUM_FEATURES or out_shape[-1] != len(GESTURE_LABELS):
        raise ValueError(f"Model {path}: input {in_shape}, output {out_shape}; "
                         f"diharapkan input (*, 1, {NUM_FEATURES}) dan output (*, {len(GESTURE_LABELS)})")
    return model


class HandGestureCamera:
    def __init__(self, model_path=MODEL_PATH, camera_index=CAMERA_INDEX,
                 control_config=CONTROL_CONFIG, mirror=CAMERA_MIRROR, clock=time.perf_counter):
        print("[INFO] Inisialisasi HandGestureCamera")
        self.clock = clock
        self.mirror = mirror
        self.model_path = model_path
        self.camera_index = camera_index

        # --- atribut yang dibaca camera_debug.py dan UI ---
        self.processing_latency_ms = 0.0
        self.landmark_status = "Not Detected"
        self.last_prediction_confidence = 0.0
        self.last_predicted_label = None
        self.game_fps = 0.0
        self.current_level = None
        self.camera_fps = 0.0

        self._lock = threading.Lock()
        self._actions = collections.deque()
        self._preview_rgb = None
        self._last_probs = None
        self._heartbeat = -1e9
        self._was_active = False
        self._frame_index = 0
        self._running = False
        self._thread = None
        self.frame_sink = None      # fungsi(record) per frame, dipasang logger sesi (tahap B)
        self.event_sink = None      # fungsi(event) per event kontrol
        self.controller = DwellReleaseController.from_config(control_config, n_classes=len(GESTURE_LABELS))
        self.reset_level_stats()

        # --- kamera ---
        self.cap, self.camera_actual = open_camera(camera_index)
        self.is_camera_available = self.cap is not None
        if not self.is_camera_available:
            print(f"[ERROR] Kamera indeks {camera_index} tidak bisa dibuka. Game berjalan tanpa kontrol gestur.")
        else:
            print(f"[INFO] Kamera {camera_index}: {self.camera_actual}")

        # --- MediaPipe ---
        self.hands = None
        self._mp_draw = None
        self._mp_connections = None
        try:
            self.hands = create_hands()
        except Exception as e:
            print(f"[ERROR] MediaPipe Hands gagal dimuat: {e}")
        try:
            import mediapipe as mp
            self._mp_draw = mp.solutions.drawing_utils
            self._mp_connections = mp.solutions.hands.HAND_CONNECTIONS
        except Exception as e:
            print(f"[WARN] Gambar landmark di pratinjau dimatikan: {e}")

        # --- model ---
        self.model = None
        try:
            self.model = load_gesture_model(model_path)
            self.model(np.zeros((1, 1, NUM_FEATURES), dtype=np.float32), training=False)  # warm-up
            print(f"[INFO] Model dimuat: {model_path}")
        except Exception as e:
            print(f"[ERROR] Model '{model_path}' gagal dimuat: {e}. Kontrol gestur dinonaktifkan.")
            self.model = None

        if self.is_camera_available:
            self._running = True
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    # ==================================================================
    # Thread kamera + inference
    # ==================================================================
    def _predict(self, landmarks):
        features = engineer_features(landmarks).astype(np.float32)
        x = features.reshape(1, 1, NUM_FEATURES)
        return np.asarray(self.model(x, training=False))[0].astype(float)

    def _loop(self):
        fps_t0, fps_n = self.clock(), 0
        while self._running:
            ret, frame = self.cap.read()
            t = self.clock()
            if not ret or frame is None:
                time.sleep(0.01)
                continue
            fps_n += 1
            if t - fps_t0 >= 1.0:
                self.camera_fps = fps_n / (t - fps_t0)
                fps_t0, fps_n = t, 0

            t_proc = time.perf_counter()
            landmarks, handedness, hand_score, result, probs = None, None, None, None, None
            try:
                if self.hands is not None:
                    result = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    landmarks, handedness, hand_score = extract_landmarks(result)
                if landmarks is not None and self.model is not None:
                    probs = self._predict(landmarks)
            except Exception as e:
                print(f"[WARN] Gagal memproses frame: {e}")
                landmarks, probs = None, None
            self.processing_latency_ms = (time.perf_counter() - t_proc) * 1000

            self.landmark_status = "Detected (21 landmarks)" if landmarks is not None else "Not Detected"
            if probs is not None:
                top = int(np.argmax(probs))
                self.last_predicted_label = top
                self.last_prediction_confidence = float(probs[top])
            else:
                self.last_predicted_label = None
                self.last_prediction_confidence = 0.0

            active = (t - self._heartbeat) < ACTIVE_TIMEOUT_S
            with self._lock:
                self._frame_index += 1
                self._last_probs = probs
                events = []
                if active:
                    if not self._was_active:
                        events += self.controller.reset(t, reason="activated")
                    events += self.controller.update(t, probs.tolist() if probs is not None else None)
                elif self._was_active:
                    events += self.controller.reset(t, reason="inactive")
                    self._actions.clear()
                self._was_active = active
                for ev in events:
                    self._handle_event(ev)
                record = self._make_record(t, active, landmarks, handedness, hand_score, probs)
            self._update_preview(frame, result, landmarks)
            if self.frame_sink is not None:
                try:
                    self.frame_sink(record)
                except Exception as e:
                    print(f"[WARN] frame_sink gagal: {e}")

    def _handle_event(self, ev):
        ev = dict(ev)
        ev["level"] = self.current_level
        if ev.get("label") is not None:
            ev["gesture"] = GESTURE_LABELS[ev["label"]]
        kind = ev["type"]
        if kind == "confirm":
            self._actions.append(ev)
            self._stats["confirmed"] += 1
            self._stats["dwell_times_s"].append(ev["dwell_s"])
            print(f"[GESTUR] {ev['gesture']} -> {GESTURE_TO_DIRECTION[ev['gesture']]} "
                  f"(dwell {ev['dwell_s']:.2f} s, p={ev['confidence']:.2f})")
        elif kind == "dwell_reset":
            self._stats["dwell_resets"] += 1
        elif kind == "release":
            self._stats["releases"] += 1
        if self.event_sink is not None:
            try:
                self.event_sink(ev)
            except Exception as e:
                print(f"[WARN] event_sink gagal: {e}")

    def _make_record(self, t, active, landmarks, handedness, hand_score, probs):
        return {
            "t": t,
            "frame_index": self._frame_index,
            "level": self.current_level,
            "active": active,
            "detected": landmarks is not None,
            "landmarks": landmarks.tolist() if landmarks is not None else None,
            "handedness": handedness,
            "handedness_score": hand_score,
            "probs": probs.tolist() if probs is not None else None,
            "state": self.controller.state,
            "state_label": self.controller.label,
            "latency_ms": self.processing_latency_ms,
        }

    def _update_preview(self, frame, result, landmarks):
        try:
            view = frame.copy()
            if landmarks is not None and self._mp_draw is not None:
                self._mp_draw.draw_landmarks(view, result.multi_hand_landmarks[0], self._mp_connections)
            if self.mirror:
                view = cv2.flip(view, 1)
            view = cv2.resize(view, CAMERA_PREVIEW_SIZE, interpolation=cv2.INTER_AREA)
            self._preview_rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
        except Exception as e:
            print(f"[WARN] Pratinjau kamera gagal: {e}")

    # ==================================================================
    # Antarmuka untuk game
    # ==================================================================
    @property
    def control_available(self):
        return self.is_camera_available and self.model is not None and self.hands is not None

    def process(self):
        """Dipanggil setiap frame game saat level berjalan: menandai kontrol aktif."""
        self._heartbeat = self.clock()

    def consume_action(self):
        """Label gestur terkonfirmasi (satu langkah) atau None."""
        ev = self.consume_confirm()
        return None if ev is None else ev["label"]

    def consume_confirm(self):
        """Event konfirmasi lengkap (label, gesture, dwell_s, confidence) atau None."""
        with self._lock:
            return self._actions.popleft() if self._actions else None

    def clear_actions(self):
        with self._lock:
            self._actions.clear()

    def get_latest_probs(self):
        """Probabilitas 4 kelas pada frame terakhir (list) atau None bila tangan tidak terdeteksi."""
        probs = self._last_probs
        return None if probs is None else [float(p) for p in probs]

    def get_dwell_progress(self):
        with self._lock:
            return self.controller.dwell_progress(self.clock())

    def is_waiting_release(self):
        with self._lock:
            return self.controller.waiting_release()

    def get_status_text(self):
        """Teks singkat untuk UI di bawah pratinjau kamera."""
        if not self.is_camera_available:
            return "Kamera tidak tersedia"
        if self.model is None:
            return "Model tidak dimuat"
        with self._lock:
            state, label = self.controller.state, self.controller.label
        if state == "WAIT_RELEASE":
            return "Lepaskan gestur"
        if state == "DWELL" and label is not None:
            return f"Tahan: {DISPLAY_NAMES[GESTURE_LABELS[label]]}"
        if self.last_predicted_label is None:
            return "Tangan tidak terdeteksi"
        return "Bentuk gestur"

    def get_game_fps(self):
        return self.game_fps

    def get_frame(self):
        """Surface pygame dari frame terakhir yang sudah diproses (tanpa membaca kamera lagi)."""
        rgb = self._preview_rgb
        if rgb is None:
            placeholder = pygame.Surface(CAMERA_PREVIEW_SIZE)
            placeholder.fill((50, 50, 50))
            font = pygame.font.Font(None, 28)
            label = "Kamera tidak ada" if not self.is_camera_available else "Menunggu kamera"
            text = font.render(label, True, (255, 255, 255))
            placeholder.blit(text, text.get_rect(center=(CAMERA_PREVIEW_SIZE[0] // 2, CAMERA_PREVIEW_SIZE[1] // 2)))
            return placeholder
        return pygame.surfarray.make_surface(rgb.swapaxes(0, 1))

    # ------------------------------------------------------------------
    def reset_level_stats(self):
        with getattr(self, "_lock", threading.Lock()):
            self._stats = {"confirmed": 0, "dwell_resets": 0, "releases": 0, "dwell_times_s": []}

    def get_level_stats(self):
        with self._lock:
            s = dict(self._stats)
            times = list(s.pop("dwell_times_s"))
        s["mean_dwell_s"] = round(sum(times) / len(times), 3) if times else None
        return s

    def evaluate_level(self):
        """Ringkasan kontrol level berjalan. Aman dipanggil kapan saja (dipakai camera_debug.py)."""
        stats = self.get_level_stats()
        print(f"[INFO] Statistik kontrol level {self.current_level}: {stats}")
        return stats

    def release(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.hands is not None:
            try:
                self.hands.close()
            except Exception:
                pass
            self.hands = None
        print("Camera released.")

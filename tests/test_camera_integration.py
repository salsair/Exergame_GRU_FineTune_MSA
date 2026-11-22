"""
Uji integrasi camera.HandGestureCamera dengan kamera, MediaPipe, model, dan pygame PALSU.
Memastikan thread kamera -> fitur -> model -> kontrol gestur-release -> consume_action()
berjalan, dan kontrol non-aktif saat game tidak memanggil process() (menu/jeda).

Uji ini TIDAK membuktikan kamera, MediaPipe, TensorFlow, atau pygame asli berfungsi.
Itu harus diuji langsung di laptop penelitian.
"""
import os
import sys
import threading
import time
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))

# --- pygame dan mediapipe palsu (camera.py mengimpor keduanya) ----------------
# Modul asli dipakai bila terpasang (laptop penelitian); stub hanya bila tidak ada.
try:
    import pygame  # noqa: F401
except ImportError:
    sys.modules["pygame"] = types.ModuleType("pygame")
try:
    import mediapipe  # noqa: F401
    mediapipe.solutions.hands  # noqa: B018
except (ImportError, AttributeError):
    _mp = types.ModuleType("mediapipe")
    _mp.solutions = types.SimpleNamespace(drawing_utils=None,
                                          hands=types.SimpleNamespace(HAND_CONNECTIONS=[]))
    sys.modules["mediapipe"] = _mp

import camera  # noqa: E402

PALM, FIST = 0, 1


class Script:
    """Skenario per waktu: list (durasi_s, label|None)."""

    def __init__(self, steps):
        self.steps = steps
        self.t0 = None

    def label_at(self, t):
        if self.t0 is None:
            self.t0 = t
        el = t - self.t0
        for dur, label in self.steps:
            if el < dur:
                return label
            el -= dur
        return None


class FakeCap:
    def __init__(self):
        self.released = False

    def read(self):
        time.sleep(1 / 30)
        return True, np.zeros((72, 128, 3), dtype=np.uint8)

    def release(self):
        self.released = True


class FakeHands:
    def process(self, rgb):
        return object()

    def close(self):
        pass


class FakeModel:
    def __init__(self, script):
        self.script = script
        self.calls = 0
        self.input_shape = (None, 1, 76)
        self.output_shape = (None, 4)

    def __call__(self, x, training=False):
        assert x.shape == (1, 1, 76) and x.dtype == np.float32
        self.calls += 1
        label = self.script.label_at(time.perf_counter())
        v = np.full((1, 4), 0.03)
        v[0, label] = 0.91
        return v


class TestCameraIntegration(unittest.TestCase):
    def make_camera(self, steps):
        self.script = Script(steps)
        self.model = FakeModel(self.script)
        lm = np.random.default_rng(0).uniform(0, 1, (21, 3))

        def fake_extract(result):
            label = self.script.label_at(time.perf_counter())
            return (lm, "Right", 0.99) if label is not None else (None, None, None)

        self.orig = (camera.open_camera, camera.create_hands, camera.load_gesture_model, camera.extract_landmarks)
        self.orig_preview = camera.HandGestureCamera._update_preview
        camera.HandGestureCamera._update_preview = lambda *a: None
        camera.open_camera = lambda idx: (FakeCap(), {"width": 1280, "height": 720})
        camera.create_hands = lambda: FakeHands()
        camera.load_gesture_model = lambda path: self.model
        camera.extract_landmarks = fake_extract
        cfg = dict(dwell_time_s=0.6, confidence_threshold=0.5, release_threshold=0.3,
                   release_time_s=0.2, dwell_grace_s=0.1)
        cam = camera.HandGestureCamera(model_path="fake.keras", camera_index=0, control_config=cfg, mirror=False)
        return cam

    def tearDown(self):
        self.cam.release()                     # hentikan thread dulu, baru pulihkan fungsi asli
        camera.open_camera, camera.create_hands, camera.load_gesture_model, camera.extract_landmarks = self.orig
        camera.HandGestureCamera._update_preview = self.orig_preview

    def play(self, seconds, active=True):
        actions, records = [], []
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            if active:
                self.cam.process()
            a = self.cam.consume_action()
            if a is not None:
                actions.append(a)
            time.sleep(0.01)
        return actions

    def test_gesture_release_gesture_while_playing(self):
        # palm 1.0 s -> tangan hilang 0.5 s -> palm 1.0 s -> fist 1.0 s
        self.cam = self.make_camera([(1.0, PALM), (0.5, None), (1.0, PALM), (1.0, FIST)])
        events = []
        self.cam.event_sink = events.append
        frames = []
        self.cam.frame_sink = frames.append
        actions = self.play(3.8)
        self.assertEqual(actions, [PALM, PALM, FIST])
        kinds = [e["type"] for e in events]
        self.assertGreaterEqual(kinds.count("release"), 2)
        self.assertTrue(all("gesture" in e for e in events if e["type"] == "confirm"))
        stats = self.cam.get_level_stats()
        self.assertEqual(stats["confirmed"], 3)
        self.assertTrue(any(r["detected"] for r in frames) and any(not r["detected"] for r in frames))
        self.assertTrue(all(r["probs"] is None or len(r["probs"]) == 4 for r in frames))
        self.assertGreater(self.cam.camera_fps, 20)

    def test_inactive_in_menu_produces_no_actions(self):
        self.cam = self.make_camera([(3.0, PALM)])
        actions = self.play(1.5, active=False)       # game di menu: process() tidak dipanggil
        self.assertEqual(actions, [])
        self.assertEqual(self.cam.get_level_stats()["confirmed"], 0)
        self.assertEqual(self.cam.controller.state, "IDLE")


if __name__ == "__main__":
    unittest.main()

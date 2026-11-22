"""
sound.py
========
Musik latar dan efek suara.

- File dari settings.AUDIO. Bila file tidak ada atau gagal dimuat, efek suara
  diganti bunyi sederhana buatan kode (tidak crash).
- Volume dibuat rendah agar tidak mengganggu pasien. Tombol M: bisu / suara.
- Aman dipanggil dari mana saja: semua fungsi tidak melakukan apa pun bila
  mixer tidak tersedia.
"""

import io
import math
import os
import struct
import wave

import pygame

from settings import AUDIO

_state = {"ready": False, "muted": False, "music": None, "sfx": {}}


def _synth(kind, sr=22050):
    """Bunyi cadangan sederhana (mono 16-bit WAV di memori)."""
    notes = {
        "click": [(1200, 0.03)],
        "step": [(520, 0.06)],
        "bump": [(180, 0.09)],
        "release": [(880, 0.05)],
        "heart": [(784, 0.08), (988, 0.08), (1319, 0.16)],
        "level_complete": [(523, 0.12), (659, 0.12), (784, 0.12), (1047, 0.3)],
        "new_record": [(1047, 0.08), (1319, 0.08), (1568, 0.2)],
        "time_warning": [(660, 0.08), (660, 0.08)],
        "time_up": [(523, 0.18), (392, 0.3)],
        "wrong": [(330, 0.12), (294, 0.16)],
    }.get(kind, [(600, 0.05)])
    frames = bytearray()
    for freq, dur in notes:
        n = int(sr * dur)
        for i in range(n):
            env = min(1.0, i / (0.005 * sr)) * math.exp(-4.0 * i / n)
            v = 0.35 * env * (math.sin(2 * math.pi * freq * i / sr) + 0.3 * math.sin(4 * math.pi * freq * i / sr))
            frames += struct.pack("<h", int(max(-1, min(1, v)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))
    buf.seek(0)
    return buf


def init():
    if _state["ready"]:
        return True
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception as e:
        print(f"[WARN] Audio tidak tersedia: {e}")
        return False
    vol = AUDIO.get("sfx_volume", 0.5)
    for name, path in AUDIO.get("sfx", {}).items():
        snd = None
        try:
            if path and os.path.exists(path):
                snd = pygame.mixer.Sound(path)
            else:
                snd = pygame.mixer.Sound(file=_synth(name))
        except Exception as e:
            print(f"[WARN] Efek suara '{name}' gagal dimuat ({e}); memakai bunyi cadangan")
            try:
                snd = pygame.mixer.Sound(file=_synth(name))
            except Exception:
                snd = None
        if snd is not None:
            snd.set_volume(vol)
            _state["sfx"][name] = snd
    _state["ready"] = True
    return True


def play(name):
    if not _state["ready"] or _state["muted"]:
        return
    snd = _state["sfx"].get(name)
    if snd is not None:
        try:
            snd.play()
        except Exception:
            pass


def music(name):
    """Putar musik latar 'menu' / 'level' berulang. Tidak memulai ulang bila sudah diputar."""
    if not _state["ready"] or _state["music"] == name:
        return
    path = AUDIO.get("music", {}).get(name)
    _state["music"] = name
    try:
        if path and os.path.exists(path):
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(0 if _state["muted"] else AUDIO.get("music_volume", 0.3))
            pygame.mixer.music.play(-1, fade_ms=800)
        else:
            pygame.mixer.music.fadeout(500)
            print(f"[WARN] Musik '{path}' tidak ditemukan")
    except Exception as e:
        print(f"[WARN] Musik '{name}' gagal diputar: {e}")


def toggle_mute():
    _state["muted"] = not _state["muted"]
    try:
        pygame.mixer.music.set_volume(0 if _state["muted"] else AUDIO.get("music_volume", 0.3))
    except Exception:
        pass
    return _state["muted"]


def is_muted():
    return _state["muted"]

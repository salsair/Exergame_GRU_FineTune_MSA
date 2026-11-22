r"""
make_audio.py
=============
Membuat musik latar dan efek suara ORISINAL (disintesis dengan numpy) untuk game,
sehingga tidak ada masalah lisensi. Hasil: audio/music/*.ogg dan audio/sfx/*.wav.

Jalankan dari folder akar proyek (butuh numpy; .ogg butuh ffmpeg, bila tidak ada
musik disimpan sebagai .wav dan settings.AUDIO perlu disesuaikan):
    python tools\make_audio.py

File ini boleh diganti dengan audio lain (mis. Ninja Adventure Asset Pack, CC0)
asal nama file sama dengan settings.AUDIO.
"""

import os
import shutil
import subprocess
import wave

import numpy as np

SR = 44100
OUT_MUSIC = os.path.join("audio", "music")
OUT_SFX = os.path.join("audio", "sfx")


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def env_adsr(n, a=0.01, d=0.1, s=0.6, r=0.2, sr=SR):
    a_n, d_n, r_n = int(a * sr), int(d * sr), int(r * sr)
    s_n = max(0, n - a_n - d_n - r_n)
    e = np.concatenate([np.linspace(0, 1, a_n, endpoint=False), np.linspace(1, s, d_n, endpoint=False),
                        np.full(s_n, s), np.linspace(s, 0, r_n)])
    return np.pad(e, (0, max(0, n - len(e))))[:n]


def tone(freq, dur, kind="sine", decay=None, sr=SR):
    t = np.arange(int(dur * sr)) / sr
    if kind == "bell":
        y = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.01 * t)
             + 0.15 * np.sin(2 * np.pi * freq * 3.02 * t))
    elif kind == "pluck":
        y = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t) + 0.1 * np.sin(6 * np.pi * freq * t)
    elif kind == "tri":
        y = 2 / np.pi * np.arcsin(np.sin(2 * np.pi * freq * t))
    else:
        y = np.sin(2 * np.pi * freq * t)
    if decay:
        y = y * np.exp(-t / decay)
    return y


def fade(y, ms=5):
    n = min(len(y) // 2, int(SR * ms / 1000))
    if n:
        y[:n] *= np.linspace(0, 1, n)
        y[-n:] *= np.linspace(1, 0, n)
    return y


def norm(y, peak_db=-6.0):
    p = np.max(np.abs(y)) or 1.0
    return y / p * 10 ** (peak_db / 20)


def save_wav(path, y):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = (np.clip(y, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def seq(notes, kind="bell", decay=0.25, gap=0.0):
    out = []
    for n, d in notes:
        y = tone(midi(n), d + 0.3, kind, decay)[: int((d + 0.3) * SR)]
        out.append((y, d + gap))
    total = int(sum(d for _, d in out) * SR + 0.4 * SR)
    buf = np.zeros(total)
    pos = 0
    for y, d in out:
        buf[pos:pos + len(y)] += y[: total - pos]
        pos += int(d * SR)
    return fade(buf)


# ----------------------------------------------------------------------------
def make_sfx():
    rng = np.random.default_rng(7)
    sfx = {}
    sfx["click"] = norm(fade(tone(1400, 0.035, "sine", 0.01)), -14)
    thump = tone(110, 0.09, "sine", 0.03) + 0.15 * rng.normal(size=int(0.09 * SR)) * np.exp(-np.arange(int(0.09 * SR)) / (0.01 * SR))
    sfx["step"] = norm(fade(thump + 0.5 * tone(midi(76), 0.09, "pluck", 0.04)), -10)
    sfx["bump"] = norm(fade(tone(140, 0.14, "sine", 0.05) + 0.6 * tone(95, 0.14, "sine", 0.06)), -12)
    sfx["release"] = norm(seq([(84, 0.05)], "sine", 0.05), -16)
    sfx["heart"] = norm(seq([(84, 0.07), (88, 0.07), (91, 0.07), (96, 0.25)], "bell", 0.18), -6)
    sfx["level_complete"] = norm(seq([(72, 0.14), (76, 0.14), (79, 0.14), (84, 0.6)], "bell", 0.35), -6)
    sfx["new_record"] = norm(seq([(88, 0.06), (91, 0.06), (96, 0.06), (100, 0.06), (103, 0.4)], "bell", 0.2), -7)
    tick = tone(1000, 0.05, "tri", 0.012)
    sfx["time_warning"] = norm(np.concatenate([tick, np.zeros(int(0.12 * SR)), tick]), -12)
    sfx["time_up"] = norm(seq([(79, 0.22), (72, 0.5)], "bell", 0.3), -9)
    sfx["wrong"] = norm(seq([(64, 0.12), (62, 0.22)], "sine", 0.15), -14)
    for name, y in sfx.items():
        save_wav(os.path.join(OUT_SFX, f"{name}.wav"), y)
    return list(sfx)


# ----------------------------------------------------------------------------
# Musik: gaya chiptune (gelombang kotak/segitiga + drum noise), tempo cepat.
# ----------------------------------------------------------------------------
def square(freq, dur, harmonics=7, duty_soft=1.0):
    """Gelombang kotak band-limited (harmonik ganjil) agar tidak kasar."""
    t = np.arange(int(dur * SR)) / SR
    y = np.zeros_like(t)
    for k in range(1, harmonics * 2, 2):
        if freq * k > SR / 2.5:
            break
        y += np.sin(2 * np.pi * freq * k * t) / k * (duty_soft ** (k // 2))
    return y * 4 / np.pi


def triangle(freq, dur):
    t = np.arange(int(dur * SR)) / SR
    return 2 / np.pi * np.arcsin(np.sin(2 * np.pi * freq * t))


def drum(kind, rng):
    if kind == "kick":
        n = int(0.16 * SR)
        t = np.arange(n) / SR
        f = 140 * np.exp(-t / 0.04) + 45
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.07)
    if kind == "snare":
        n = int(0.14 * SR)
        t = np.arange(n) / SR
        nz = rng.normal(size=n)
        nz = nz - np.convolve(nz, np.ones(4) / 4, mode="same")         # buang frekuensi rendah
        return (0.7 * nz + 0.4 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t / 0.045)
    n = int(0.04 * SR)                                                  # hihat
    nz = rng.normal(size=n)
    nz = nz - np.convolve(nz, np.ones(3) / 3, mode="same")
    return nz * np.exp(-np.arange(n) / (0.008 * SR))


def render_song(bpm, chords, lead, drums, arp_on=True, lead_harm=6, lead_vol=0.16, arp_vol=0.06,
                bass_vol=0.22, drum_vol=0.28, seed=3):
    """
    chords: satu akor per birama (list nada MIDI). lead: per birama 8 not 1/8 (MIDI, None=diam, '-'=sambung).
    drums: pola 16 langkah per birama, huruf k/s/h/'.'.
    """
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    e8, e16 = beat / 2, beat / 4
    bars = len(chords)
    n = int(bars * 4 * beat * SR)
    out = np.zeros(n + 2 * SR)

    def add(y, t, vol):
        i = int(t * SR)
        out[i:i + len(y)] += vol * y[: len(out) - i]

    for b, ch in enumerate(chords):
        t0 = b * 4 * beat
        # bass: segitiga, not 1/8 akar-akar-oktaf-akar
        root = ch[0] - 24
        for k, m in enumerate([root, root, root + 12, root, root, root, root + 12, root + 7]):
            y = triangle(midi(m), e8 * 0.9) * env_adsr(int(e8 * 0.9 * SR), 0.003, 0.05, 0.7, 0.03)
            add(y, t0 + k * e8, bass_vol)
        # arpeggio 1/16
        if arp_on:
            arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12]
            for k in range(16):
                y = square(midi(arp[k % 4]), e16 * 0.8, 3, 0.6) * env_adsr(int(e16 * 0.8 * SR), 0.002, 0.04, 0.3, 0.02)
                add(y, t0 + k * e16, arp_vol)
        # drum
        pat = drums[b % len(drums)]
        for k, c in enumerate(pat):
            if c in "ksh":
                add(drum({"k": "kick", "s": "snare", "h": "hat"}[c], rng), t0 + k * e16,
                    drum_vol * (0.45 if c == "h" else 1.0))
        # melodi utama
        notes = lead[b % len(lead)]
        k = 0
        while k < 8:
            m = notes[k]
            if m is None or m == "-":
                k += 1
                continue
            length = 1
            while k + length < 8 and notes[k + length] == "-":
                length += 1
            dur = length * e8 * 0.92
            y = square(midi(m), dur, lead_harm, 0.8) * env_adsr(int(dur * SR), 0.005, 0.08, 0.6, 0.06)
            # vibrato ringan dihilangkan agar tetap bersih; tambah oktaf bawah tipis
            y += 0.25 * triangle(midi(m - 12), dur) * env_adsr(int(dur * SR), 0.005, 0.08, 0.6, 0.06)
            add(y, t0 + k * e8, lead_vol)
            k += length

    loop = out[:n].copy()
    loop[: len(out) - n] += out[n:]
    loop = np.convolve(loop, np.ones(3) / 3, mode="same")              # sedikit lebih lembut
    return norm(loop, -7)


def make_music():
    _ = None
    # ---- LEVEL: 132 BPM, petualangan ceria. Am - F - C - G (x2), lalu F - G - Em - Am (x2)
    Am, F, C, G, Em = [57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62], [52, 55, 59]
    lvl_chords = [Am, F, C, G, Am, F, C, G, F, G, Em, Am, F, G, C, C]
    lvl_lead = [
        [76, _, 81, _, 79, 76, 74, 72], [69, 72, 77, "-", 76, 72, 69, _],
        [67, 72, 76, 79, "-", 76, 74, 72], [74, _, 71, _, 67, 71, 74, _],
        [76, _, 81, _, 79, 76, 74, 72], [69, 72, 77, "-", 76, 77, 79, _],
        [84, "-", 79, 76, 72, 76, 79, 76], [74, 76, 77, 79, "-", "-", _, _],
        [77, _, 81, _, 84, 81, 77, 76], [74, _, 79, _, 83, 79, 74, 71],
        [76, 79, 83, "-", 81, 79, 76, 74], [72, 76, 81, "-", "-", _, 79, 81],
        [84, _, 81, _, 77, 81, 84, 86], [83, "-", 79, 74, 79, 83, 86, "-"],
        [84, "-", "-", 79, 76, 79, 84, "-"], [_, _, _, _, _, _, _, _],
    ]
    lvl_drums = ["k.h.s.h.k.k.s.h.", "k.h.s.h.k.h.s.hh"]
    level = render_song(132, lvl_chords, lvl_lead, lvl_drums)

    # ---- MENU: 112 BPM, ringan dan bersemangat. C - Am - F - G
    menu_chords = [C, Am, F, G, C, Am, F, G]
    menu_lead = [
        [72, _, 76, _, 79, "-", 76, _], [72, _, 76, _, 81, "-", 79, _],
        [77, _, 76, _, 74, _, 72, _], [74, "-", 71, _, 67, _, _, _],
        [72, _, 76, _, 79, "-", 84, _], [81, _, 79, _, 76, "-", 72, _],
        [77, _, 79, _, 81, _, 77, _], [79, "-", "-", "-", _, _, _, _],
    ]
    menu_drums = ["k...h...s...h...", "k...h.k.s...h..h"]
    menu = render_song(112, menu_chords, menu_lead, menu_drums, lead_harm=4, lead_vol=0.13,
                       arp_vol=0.05, bass_vol=0.2, drum_vol=0.2)

    paths = []
    for name, y in (("menu", menu), ("level", level)):
        wav = os.path.join(OUT_MUSIC, f"{name}.wav")
        save_wav(wav, y)
        if shutil.which("ffmpeg"):
            ogg = os.path.join(OUT_MUSIC, f"{name}.ogg")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5", ogg],
                           check=True)
            os.remove(wav)
            paths.append(ogg)
        else:
            paths.append(wav)
    return paths


if __name__ == "__main__":
    import sys
    if "--music-only" not in sys.argv:
        print("SFX  :", make_sfx())
    print("Musik:", make_music())

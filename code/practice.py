"""
practice.py
===========
Sesi latihan sebelum Level 1 (Subbab 3.3.8a proposal: tutorial singkat mengenai
mekanisme kontrol gestur dan hubungan gestur dengan arah gerak karakter).

Alur (satu kali per gestur, urutan palm -> fist -> grabbing -> thumb_index):
  1. KENALKAN  : gambar gestur, instruksi (Tabel 3.5), dan arah gerak (Tabel 3.8).
  2. PRAKTIK   : peta kecil; heart diletakkan PRACTICE_STEPS langkah dari karakter
                 ke arah gestur tersebut. Pasien membentuk gestur -> tahan -> lepas ->
                 gestur lagi sampai heart terambil. Ini sekaligus melatih mekanisme
                 gestur -> lepas -> gestur.
  3. VALIDASI  : bila terbaca gestur lain, karakter tidak bergerak, layar menampilkan
                 gestur yang terbaca, dan salah baca dicatat (diminta vs terbaca).
  4. RINGKASAN : langkah benar, salah baca, dwell rata-rata per gestur -> Level 1.

Hasil latihan tidak masuk evaluasi performa (Subbab 3.3.10) dan dicatat terpisah.
"""

import math

import pygame

import sound
import theme as T
from display_utils import handle_common_event
from gesture_pipeline import GESTURE_LABELS, GESTURE_TO_DIRECTION
from settings import (CAMERA_PREVIEW_SIZE, DIRECTION_TEXT, GESTURE_DISPLAY, GESTURE_GUIDE_IMAGES,
                      GESTURE_INSTRUCTIONS, PRACTICE_ORDER, PRACTICE_STEPS, WIDTH, HEIGHT)

CORRECT, WRONG = "correct", "wrong"
DIR_VEC = {"atas": (0, -1), "bawah": (0, 1), "kanan": (1, 0), "kiri": (-1, 0)}
DIR_SPRITE = {"atas": "up", "bawah": "down", "kanan": "right", "kiri": "left"}


class PracticeSession:
    """Logika sesi latihan (tanpa pygame, dapat diuji). reps = langkah benar yang dibutuhkan per gestur."""

    def __init__(self, order=PRACTICE_ORDER, reps=PRACTICE_STEPS):
        if reps < 1:
            raise ValueError("reps harus >= 1")
        self.order = list(order)
        self.reps = reps
        self.items = {g: {"correct": 0, "wrong": [], "skipped": False, "dwell_s": []} for g in self.order}
        self.index = 0

    @property
    def current(self):
        return self.order[self.index] if self.index < len(self.order) else None

    @property
    def done(self):
        return self.index >= len(self.order)

    def on_confirm(self, read_gesture, dwell_s=None):
        """Satu gestur terkonfirmasi oleh kontrol. Mengembalikan CORRECT / WRONG."""
        target = self.current
        if target is None:
            raise RuntimeError("latihan sudah selesai")
        item = self.items[target]
        if read_gesture == target:
            item["correct"] += 1
            if dwell_s is not None:
                item["dwell_s"].append(float(dwell_s))
            return CORRECT
        item["wrong"].append(read_gesture)
        return WRONG

    def current_passed(self):
        g = self.current
        return g is not None and self.items[g]["correct"] >= self.reps

    def advance(self):
        if not self.done:
            self.index += 1

    def skip_current(self):
        if not self.done:
            self.items[self.current]["skipped"] = True
            self.index += 1

    def restart(self):
        self.__init__(self.order, self.reps)

    def summary(self):
        out = {}
        for g, it in self.items.items():
            attempts = it["correct"] + len(it["wrong"])
            confused = {}
            for w in it["wrong"]:
                confused[w] = confused.get(w, 0) + 1
            out[g] = {
                "target": self.reps,
                "correct": it["correct"],
                "wrong": len(it["wrong"]),
                "attempts": attempts,
                "accuracy": round(it["correct"] / attempts, 3) if attempts else None,
                "confused_with": confused,
                "mean_dwell_s": round(sum(it["dwell_s"]) / len(it["dwell_s"]), 3) if it["dwell_s"] else None,
                "skipped": it["skipped"],
                "passed": it["correct"] >= self.reps,
            }
        return out

    def all_passed(self):
        return all(v["passed"] for v in self.summary().values())


# ======================================================================
# Layar pygame
# ======================================================================
FEEDBACK_OK_S = 0.7          # jeda singkat setelah langkah benar
FEEDBACK_DONE_S = 1.6        # setelah heart terambil
FEEDBACK_BAD_S = 1.8         # setelah salah baca
MOVE_MS = 260                # animasi langkah karakter
GRID = 5                     # peta latihan 5 x 5
CELL = 84


def _draw_prob_bars(screen, rect, probs, target):
    T.text(screen, "Yang terbaca kamera", 18, T.MUTED, (rect.x, rect.y))
    y = rect.y + 30
    for i, g in enumerate(GESTURE_LABELS):
        p = probs[i] if probs else 0.0
        is_top = probs is not None and i == max(range(len(probs)), key=lambda k: probs[k])
        color = T.SUCCESS if (is_top and g == target) else (T.DANGER if is_top else T.ACCENT)
        T.text(screen, GESTURE_DISPLAY[g], 18, T.TEXT if is_top else T.MUTED, (rect.x, y), bold=is_top)
        T.progress_bar(screen, (rect.x + 130, y + 5, rect.w - 182, 12), p, color)
        T.text(screen, f"{p * 100:3.0f}%", 16, T.MUTED, (rect.right, y + 1), "topright")
        y += 28
    if probs is None:
        T.text(screen, "Tangan belum terdeteksi", 18, T.WARNING, (rect.x, y + 2))


def _draw_arrow(screen, center, direction, color, size=30):
    cx, cy = center
    a = math.radians({"atas": -90, "bawah": 90, "kanan": 0, "kiri": 180}[direction])
    tip = (cx + math.cos(a) * size, cy + math.sin(a) * size)
    back = (cx - math.cos(a) * size, cy - math.sin(a) * size)
    pygame.draw.line(screen, color, back, tip, 9)
    left = (tip[0] - math.cos(a - 0.6) * 20, tip[1] - math.sin(a - 0.6) * 20)
    right = (tip[0] - math.cos(a + 0.6) * 20, tip[1] - math.sin(a + 0.6) * 20)
    pygame.draw.polygon(screen, color, [tip, left, right])


class _MiniMap:
    """Peta latihan 5x5: karakter di tengah, heart PRACTICE_STEPS langkah ke arah gestur."""

    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.heart = T.image("graphics/items/heart.png", (56, 56))
        self.sprites = {d: T.image(f"graphics/player/{d}_idle/idle_{d}.png", (64, 64))
                        for d in ("up", "down", "left", "right")}
        self.reset("atas")

    def reset(self, direction):
        self.direction = direction
        c = GRID // 2
        self.pos = [c, c]
        self.draw_pos = [float(c), float(c)]
        dx, dy = DIR_VEC[direction]
        self.goal = (c + dx * PRACTICE_STEPS, c + dy * PRACTICE_STEPS)
        self.heart_taken = False
        self.anim = None                 # (from, to, start_ms)

    def step(self, now):
        dx, dy = DIR_VEC[self.direction]
        start = tuple(self.pos)
        self.pos = [self.pos[0] + dx, self.pos[1] + dy]
        self.anim = (start, tuple(self.pos), now)

    @property
    def moving(self):
        return self.anim is not None

    def update(self, now):
        if self.anim:
            (x0, y0), (x1, y1), t0 = self.anim
            f = min(1.0, (now - t0) / MOVE_MS)
            self.draw_pos = [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f]
            if f >= 1.0:
                self.anim = None
                if tuple(self.pos) == self.goal and not self.heart_taken:
                    self.heart_taken = True
                    return "heart"
        return None

    def draw(self, screen):
        T.panel(screen, self.rect.inflate(20, 20), T.PANEL_2, radius=14)
        for gx in range(GRID):
            for gy in range(GRID):
                cell = pygame.Rect(self.rect.x + gx * CELL, self.rect.y + gy * CELL, CELL, CELL)
                pygame.draw.rect(screen, (92, 150, 82) if (gx + gy) % 2 else (102, 162, 90), cell)
                pygame.draw.rect(screen, (70, 120, 64), cell, 1)
        # jalur ke heart
        dx, dy = DIR_VEC[self.direction]
        c = GRID // 2
        for k in range(1, PRACTICE_STEPS + 1):
            cell = pygame.Rect(self.rect.x + (c + dx * k) * CELL, self.rect.y + (c + dy * k) * CELL, CELL, CELL)
            hl = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
            hl.fill((255, 205, 70, 45))
            screen.blit(hl, cell)
        if not self.heart_taken:
            hx = self.rect.x + self.goal[0] * CELL + (CELL - 56) // 2
            hy = self.rect.y + self.goal[1] * CELL + (CELL - 56) // 2
            screen.blit(self.heart, (hx, hy))
        spr = self.sprites[DIR_SPRITE[self.direction]]
        px = self.rect.x + self.draw_pos[0] * CELL + (CELL - 64) / 2
        py = self.rect.y + self.draw_pos[1] * CELL + (CELL - 64) / 2
        screen.blit(spr, (px, py))


def run_practice(screen, clock, camera, logger=None, session_label=""):
    """
    Jalankan sesi latihan. Mengembalikan dict:
      {"action": "LEVEL_1" | "MENU" | "QUIT", "summary": {...}}
    """
    practice = PracticeSession()
    state = "INTRO"
    feedback = None                 # (jenis, teks, mulai_ms, durasi_s)
    camera.current_level = "latihan"
    if logger:
        logger.level_start("latihan", "LATIHAN")
    camera.clear_actions()
    minimap = _MiniMap((WIDTH // 2 - GRID * CELL // 2 - 60, 110, GRID * CELL, GRID * CELL))
    minimap.reset(GESTURE_TO_DIRECTION[practice.current])
    cam_rect = pygame.Rect(WIDTH - 360, 100, 320, 180)

    def finish(action):
        summary = practice.summary()
        if logger:
            logger.practice_summary(summary)
        camera.current_level = None
        return {"action": action, "summary": summary}

    def next_gesture():
        practice.advance()
        camera.clear_actions()
        if not practice.done:
            minimap.reset(GESTURE_TO_DIRECTION[practice.current])

    while True:
        now = pygame.time.get_ticks()
        mouse = pygame.mouse.get_pos()
        T.background(screen, dim=200)
        T.text(screen, "SESI LATIHAN", 30, T.TEXT, (40, 28), title=True)
        if session_label:
            T.text(screen, session_label, 20, T.MUTED, (WIDTH - 40, 36), "topright")

        # ------------------------------------------------------------------
        if state == "INTRO":
            card = T.panel(screen, (140, 100, WIDTH - 280, 500))
            T.text(screen, "Cara bermain", 34, T.TEXT, (card.x + 40, card.y + 30), bold=True)
            steps = [
                ("1", "Bentuk gestur sesuai gambar yang diminta."),
                ("2", "Tahan sampai lingkaran hijau penuh. Karakter melangkah satu petak."),
                ("3", "Lepaskan gestur sampai lingkaran oranye hilang, lalu bentuk gestur lagi."),
                ("4", f"Ambil hati yang berjarak {PRACTICE_STEPS} langkah. Satu kali untuk setiap gestur."),
            ]
            y = card.y + 95
            for num, s in steps:
                pygame.draw.circle(screen, T.ACCENT, (card.x + 60, y + 16), 18)
                T.text(screen, num, 22, T.WHITE, (card.x + 60, y + 16), "center", bold=True)
                T.text_block(screen, s, 24, T.TEXT, pygame.Rect(card.x + 95, y + 2, card.w - 140, 60))
                y += 62
            T.text(screen, "Gestur dan arah gerak:", 22, T.MUTED, (card.x + 40, y + 8))
            x = card.x + 40
            for g in PRACTICE_ORDER:
                screen.blit(T.image(GESTURE_GUIDE_IMAGES[g], (200, 100)), (x, y + 40))
                T.text(screen, GESTURE_DISPLAY[g], 20, T.TEXT, (x + 100, y + 146), "midtop", bold=True)
                x += 222
            b_start = T.UIButton((WIDTH // 2 - 160, 620, 320, 60), "Mulai latihan", "success", 26)
            b_back = T.UIButton((40, 630, 160, 50), "Kembali", "secondary", 22)
            for b in (b_start, b_back):
                b.draw(screen, mouse)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return finish("QUIT")
                if handle_common_event(event):
                    continue
                if b_start.clicked(event) or (event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN):
                    state = "GESTURE"
                    camera.clear_actions()
                if b_back.clicked(event):
                    return finish("MENU")

        # ------------------------------------------------------------------
        elif state == "GESTURE":
            camera.process()                                 # kontrol aktif
            target = practice.current
            direction = GESTURE_TO_DIRECTION[target]
            item = practice.items[target]

            # animasi langkah; heart terambil
            if minimap.update(now) == "heart":
                sound.play("heart")
                feedback = ("done", f"Hebat! {GESTURE_DISPLAY[target]} berhasil", now, FEEDBACK_DONE_S)

            # konfirmasi gestur baru
            ev = camera.consume_confirm() if (feedback is None and not minimap.moving) else None
            if ev is not None:
                read = ev.get("gesture") or GESTURE_LABELS[ev["label"]]
                verdict = practice.on_confirm(read, ev.get("dwell_s"))
                if logger:
                    logger.practice_event(target, read, verdict == CORRECT, ev.get("dwell_s"), ev.get("confidence"))
                if verdict == CORRECT:
                    minimap.step(now)
                    sound.play("step")
                    if not practice.current_passed():
                        left = practice.reps - item["correct"]
                        feedback = ("ok", f"Benar! Lepaskan, lalu {left} langkah lagi", now, FEEDBACK_OK_S)
                else:
                    sound.play("wrong")
                    feedback = ("bad", f"Terbaca {GESTURE_DISPLAY[read]}. Coba {GESTURE_DISPLAY[target]} lagi",
                                now, FEEDBACK_BAD_S)
            if feedback and now - feedback[2] > feedback[3] * 1000:
                kind = feedback[0]
                feedback = None
                if kind == "done":
                    next_gesture()
                    if practice.done:
                        state = "SUMMARY"
                        sound.play("level_complete")

            # kiri: gestur yang diminta
            left_card = T.panel(screen, (40, 100, 300, 470))
            T.text(screen, f"Gestur {practice.index + 1} dari {len(practice.order)}", 18, T.MUTED,
                   (left_card.x + 22, left_card.y + 18))
            T.text(screen, GESTURE_DISPLAY[target], 32, T.TEXT, (left_card.x + 22, left_card.y + 44), bold=True)
            screen.blit(T.image(GESTURE_GUIDE_IMAGES[target], (256, 128)), (left_card.x + 22, left_card.y + 96))
            T.text_block(screen, GESTURE_INSTRUCTIONS[target], 20, T.TEXT,
                         pygame.Rect(left_card.x + 22, left_card.y + 240, 256, 90))
            T.text(screen, "Karakter bergerak ke", 18, T.MUTED, (left_card.x + 22, left_card.y + 360))
            T.text(screen, DIRECTION_TEXT[direction], 30, T.GOLD, (left_card.x + 22, left_card.y + 386), bold=True)
            _draw_arrow(screen, (left_card.right - 60, left_card.y + 404), direction, T.GOLD)

            # tengah: peta latihan
            minimap.draw(screen)
            T.text(screen, f"Langkah {item['correct']} / {practice.reps}   |   salah baca {len(item['wrong'])}",
                   20, T.MUTED, (minimap.rect.centerx, minimap.rect.bottom + 20), "midtop")

            # kanan: kamera, status, probabilitas
            frame = camera.get_frame()
            if frame.get_size() != cam_rect.size:
                frame = pygame.transform.smoothscale(frame, cam_rect.size)
            T.panel(screen, cam_rect.inflate(14, 14), T.PANEL_2, radius=12)
            screen.blit(frame, cam_rect)
            ring_c = (cam_rect.x + 30, cam_rect.bottom + 44)
            T.dwell_ring(screen, ring_c, 24, camera.get_dwell_progress(), camera.is_waiting_release(), 6)
            T.text(screen, camera.get_status_text(), 22, T.TEXT, (ring_c[0] + 40, ring_c[1]), "midleft", bold=True)
            probs_card = T.panel(screen, (cam_rect.x - 7, cam_rect.bottom + 84, cam_rect.w + 14, 156))
            _draw_prob_bars(screen, probs_card.inflate(-32, -24), camera.get_latest_probs(), target)

            if feedback:
                kind, msg = feedback[0], feedback[1]
                color = {"ok": T.ACCENT, "done": T.SUCCESS, "bad": T.DANGER}[kind]
                bar = pygame.Rect(0, 0, minimap.rect.w + 20, 56)
                bar.midbottom = (minimap.rect.centerx, minimap.rect.bottom - 6)
                T.panel(screen, bar, color, radius=14, border=None)
                T.text(screen, msg, 20, T.WHITE, bar.center, "center", bold=True)

            b_skip = T.UIButton((40, 600, 300, 54), "Lewati gestur ini", "warning", 20, sublabel="pasien tidak mampu")
            b_redo = T.UIButton((WIDTH // 2 - 210, 640, 260, 54), "Ulangi gestur ini", "secondary", 20)
            b_stop = T.UIButton((WIDTH - 360, 640, 320, 54), "Hentikan latihan", "danger", 20)
            for b in (b_skip, b_redo, b_stop):
                b.draw(screen, mouse)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return finish("QUIT")
                if handle_common_event(event):
                    continue
                if b_skip.clicked(event):
                    if logger:
                        logger.practice_event(target, None, False, None, None, skipped=True)
                    practice.skip_current()
                    feedback = None
                    camera.clear_actions()
                    if practice.done:
                        state = "SUMMARY"
                    else:
                        minimap.reset(GESTURE_TO_DIRECTION[practice.current])
                elif b_redo.clicked(event):
                    item["correct"] = 0
                    item["wrong"].clear()
                    item["dwell_s"].clear()
                    feedback = None
                    camera.clear_actions()
                    minimap.reset(direction)
                elif b_stop.clicked(event):
                    state = "SUMMARY"

        # ------------------------------------------------------------------
        elif state == "SUMMARY":
            summary = practice.summary()
            card = T.panel(screen, (140, 90, WIDTH - 280, 500))
            T.text(screen, "Hasil sesi latihan", 32, T.TEXT, (card.x + 36, card.y + 26), bold=True)
            cols = [card.x + 36, card.x + 290, card.x + 450, card.x + 600, card.x + 760]
            y = card.y + 90
            for x, h in zip(cols, ["Gestur", "Langkah", "Salah baca", "Lama tahan", "Status"]):
                T.text(screen, h, 20, T.MUTED, (x, y), bold=True)
            y += 40
            for g in practice.order:
                s = summary[g]
                screen.blit(T.image(GESTURE_GUIDE_IMAGES[g], (100, 50)), (cols[0], y - 8))
                T.text(screen, GESTURE_DISPLAY[g], 22, T.TEXT, (cols[0] + 112, y + 6))
                T.text(screen, f"{s['correct']}/{s['target']}", 22, T.TEXT, (cols[1], y + 6))
                T.text(screen, str(s["wrong"]), 22, T.DANGER if s["wrong"] else T.TEXT, (cols[2], y + 6))
                T.text(screen, f"{s['mean_dwell_s']:.1f} s" if s["mean_dwell_s"] else "-", 22, T.TEXT, (cols[3], y + 6))
                if s["passed"]:
                    status, color = "Lulus", T.SUCCESS
                elif s["skipped"]:
                    status, color = "Dilewati", T.WARNING
                else:
                    status, color = "Belum lulus", T.DANGER
                T.text(screen, status, 22, color, (cols[4], y + 6), bold=True)
                y += 66
            notes = []
            for g in practice.order:
                for other, n in summary[g]["confused_with"].items():
                    notes.append(f"{GESTURE_DISPLAY[g]} {n}x terbaca {GESTURE_DISPLAY[other]}")
            if practice.all_passed() and not notes:
                msg, color = "Semua gestur terbaca benar. Pasien siap memulai Level 1.", T.SUCCESS
            elif notes:
                msg, color = "Perhatikan posisi tangan/kamera: " + "; ".join(notes), T.WARNING
            else:
                msg, color = "Ada gestur yang dilewati atau belum lulus.", T.WARNING
            T.text_block(screen, msg, 21, color, pygame.Rect(card.x + 36, card.bottom - 92, card.w - 72, 70))

            b_level = T.UIButton((WIDTH // 2 + 20, 615, 320, 62), "Mulai Level 1", "success", 26)
            b_again = T.UIButton((WIDTH // 2 - 340, 615, 320, 62), "Ulangi latihan", "secondary", 24)
            for b in (b_level, b_again):
                b.draw(screen, mouse)
            T.text(screen, "ESC: kembali ke menu", 18, T.MUTED, (WIDTH // 2, HEIGHT - 18), "midbottom")
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return finish("QUIT")
                if handle_common_event(event):
                    continue
                if b_level.clicked(event):
                    return finish("LEVEL_1")
                if b_again.clicked(event):
                    practice.restart()
                    feedback = None
                    camera.clear_actions()
                    minimap.reset(GESTURE_TO_DIRECTION[practice.current])
                    state = "GESTURE"
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    return finish("MENU")

        pygame.display.flip()
        clock.tick(30)

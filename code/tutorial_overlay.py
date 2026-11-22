import pygame

import theme as T
from display_utils import handle_common_event
from gesture_pipeline import GESTURE_TO_DIRECTION
from settings import (CONTROL_CONFIG, DIRECTION_TEXT, GESTURE_DISPLAY, GESTURE_GUIDE_IMAGES,
                      GESTURE_INSTRUCTIONS, LEVELS, LEVEL_ORDER, PRACTICE_ORDER, WIDTH, HEIGHT)


class TutorialOverlay:
    """
    Panduan gestur (menu "Panduan gestur").
      - Gestur, instruksi (Tabel 3.5), dan arah (Tabel 3.8). Gambar dipilih per gestur
        karena nama file baseline kiri.png / kanan.png tertukar dengan isinya.
      - Cara bermain gestur -> lepas -> gestur.
      - Ringkasan level (Tabel 3.9 dan 3.10).
    """

    def __init__(self, screen, game, level_key=None):
        self.screen = screen
        self.game = game
        self.level_key = level_key
        self.clock = pygame.time.Clock()

    def show_help_menu(self):
        dwell = CONTROL_CONFIG.get("dwell_time_s", 2.0)
        while True:
            mouse = pygame.mouse.get_pos()
            T.background(self.screen, dim=200)
            T.text(self.screen, "PANDUAN GESTUR", 34, T.TEXT, (60, 34), title=True)

            # --- empat gestur ---
            x, y = 60, 100
            for g in PRACTICE_ORDER:
                card = T.panel(self.screen, (x, y, 270, 300), radius=14)
                self.screen.blit(T.image(GESTURE_GUIDE_IMAGES[g], (238, 119)), (card.x + 16, card.y + 16))
                T.text(self.screen, GESTURE_DISPLAY[g], 24, T.TEXT, (card.x + 16, card.y + 146), bold=True)
                T.text(self.screen, "Gerak ke " + DIRECTION_TEXT[GESTURE_TO_DIRECTION[g]], 20, T.GOLD,
                       (card.x + 16, card.y + 180), bold=True)
                T.text_block(self.screen, GESTURE_INSTRUCTIONS[g], 18, T.MUTED,
                             pygame.Rect(card.x + 16, card.y + 214, 238, 80))
                x += 290

            # --- cara bermain & level ---
            how = T.panel(self.screen, (60, 420, 560, 210), radius=14)
            T.text(self.screen, "Cara bermain", 22, T.TEXT, (how.x + 20, how.y + 16), bold=True)
            T.text_block(self.screen,
                         f"1. Bentuk gestur, tahan sampai lingkaran hijau penuh (+/- {dwell:g} detik): karakter "
                         "melangkah satu petak.\n2. Lepaskan gestur sampai lingkaran oranye hilang.\n"
                         "3. Bentuk gestur lagi untuk langkah berikutnya.\n4. Ambil semua hati sebelum waktu habis.",
                         19, T.TEXT, pygame.Rect(how.x + 20, how.y + 50, how.w - 40, 150))

            lv = T.panel(self.screen, (650, 420, 570, 210), radius=14)
            T.text(self.screen, "Level", 22, T.TEXT, (lv.x + 20, lv.y + 16), bold=True)
            for i, key in enumerate(LEVEL_ORDER):
                cfg = LEVELS[key]
                col, row = divmod(i, 4)
                T.text(self.screen, f"L{cfg['number']}: {cfg['hearts']} hati, {cfg['time_limit_s'] // 60} menit",
                       18, T.TEXT, (lv.x + 20 + col * 275, lv.y + 54 + row * 36))

            b_back = T.UIButton((WIDTH // 2 - 120, HEIGHT - 76, 240, 56), "Kembali", "secondary", 24)
            b_back.draw(self.screen, mouse)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return
                if handle_common_event(ev):
                    continue
                if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE) or b_back.clicked(ev):
                    return
            pygame.display.flip()
            self.clock.tick(30)

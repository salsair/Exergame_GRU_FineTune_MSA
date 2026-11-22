"""
ui.py - HUD permainan

  kiri atas  : nama level, heart terkumpul / target, sisa waktu + bilah waktu, tombol Jeda
  kanan atas : pratinjau kamera, lingkaran dwell, status kontrol, gestur yang terbaca
  kanan bawah: panduan gestur level ini (digambar oleh Level)
"""

import pygame

import theme as T
from gesture_pipeline import GESTURE_LABELS
from game_metrics import format_mmss
from settings import GESTURE_DISPLAY


class UI:
    def __init__(self, screen_surface):
        self.display_surface = screen_surface
        self.camera_object = None
        self.show_camera_feed = True
        self.pause_button_rect = pygame.Rect(20, 176, 150, 44)
        self.is_paused = False
        self.heart_icon = T.image('graphics/items/heart.png', (34, 34))
        self.heart_empty = self.heart_icon.copy()
        self.heart_empty.set_alpha(70)

    # ------------------------------------------------------------------
    def set_camera(self, camera_instance):
        self.camera_object = camera_instance

    def toggle_camera_feed(self):
        self.show_camera_feed = not self.show_camera_feed

    # ------------------------------------------------------------------
    def draw_level_card(self, player, target, level):
        s = self.display_surface
        card = T.panel(s, (16, 14, 330, 150), T.PANEL, radius=14, alpha=225)
        title = f"LEVEL {level.level_number}" if level and level.level_number else "PETA LATIHAN"
        T.text(s, title, 22, T.TEXT, (card.x + 18, card.y + 12), title=True)
        collected = player.inventory.get('heart', 0) if player else 0
        x = card.x + 18
        for i in range(target):
            s.blit(self.heart_icon if i < collected else self.heart_empty, (x, card.y + 48))
            x += 40
        T.text(s, f"{collected} / {target}", 22, T.TEXT, (card.right - 18, card.y + 54), "topright", bold=True)
        if level:
            remaining = level.remaining_s()
            frac = remaining / level.time_limit_s if level.time_limit_s else 0
            color = T.SUCCESS if frac > 0.5 else (T.WARNING if frac > 0.2 else T.DANGER)
            T.text(s, "Sisa waktu", 18, T.MUTED, (card.x + 18, card.y + 98))
            T.text(s, format_mmss(remaining), 26, color, (card.right - 18, card.y + 92), "topright", bold=True)
            T.progress_bar(s, (card.x + 18, card.y + 128, card.w - 36, 10), frac, color)

    def draw_pause_button(self, y_offset=None):
        rect = self.pause_button_rect.copy()
        if y_offset is not None:
            rect.y = y_offset
        T.UIButton(rect, "II  Jeda", "secondary", 20).draw(self.display_surface)

    def display_camera_feed(self):
        if not (self.camera_object and self.show_camera_feed):
            return None
        s = self.display_surface
        try:
            cam_surface = self.camera_object.get_frame()
        except Exception as e:
            print(f"Error displaying camera feed: {e}")
            return None
        w, h = cam_surface.get_size()
        card = pygame.Rect(s.get_width() - w - 34, 14, w + 18, h + 110)
        T.panel(s, card, T.PANEL, radius=14, alpha=225)
        cam_rect = cam_surface.get_rect(topleft=(card.x + 9, card.y + 9))
        s.blit(cam_surface, cam_rect)
        pygame.draw.rect(s, T.BORDER, cam_rect, 2, border_radius=4)
        return card, cam_rect

    def display_dwell_clock(self, rects):
        if not (self.camera_object and rects):
            return
        card, cam_rect = rects
        s = self.display_surface
        cam = self.camera_object
        center = (cam_rect.x + 34, cam_rect.bottom + 48)
        T.dwell_ring(s, center, 24, cam.get_dwell_progress(), cam.is_waiting_release(), 6)
        T.text(s, cam.get_status_text(), 20, T.TEXT, (center[0] + 40, center[1] - 14), "midleft", bold=True)
        label = cam.last_predicted_label
        read = f"Terbaca: {GESTURE_DISPLAY[GESTURE_LABELS[label]]} {cam.last_prediction_confidence * 100:.0f}%" \
            if label is not None else "Terbaca: -"
        T.text(s, read, 17, T.MUTED, (center[0] + 40, center[1] + 14), "midleft")

    # ------------------------------------------------------------------
    def handle_pause_click(self, pos):
        return self.pause_button_rect.collidepoint(pos)

    def handle_event(self, event, game_instance=None):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.pause_button_rect.collidepoint(event.pos):
                if game_instance and game_instance.current_game_state == "PLAYING_LEVEL":
                    game_instance.pause_level()

    def display(self, player, target, level=None):
        self.draw_level_card(player, target, level)
        self.draw_pause_button()
        self.display_dwell_clock(self.display_camera_feed())

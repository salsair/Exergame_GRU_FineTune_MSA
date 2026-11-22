"""
display_utils.py
================
Jendela game yang bisa diperbesar dan layar penuh.

Game tetap digambar pada resolusi logis WIDTH x HEIGHT (1280x720); pygame.SCALED
menskalakan ke ukuran jendela / layar sehingga posisi klik mouse tetap benar.
  F11  : layar penuh <-> jendela
  F10  : bisu / suara
"""

import pygame

from settings import WIDTH, HEIGHT


def create_window(fullscreen=False, title="Kumpul Hati - Exergame Rehabilitasi Tangan"):
    flags = pygame.SCALED | pygame.RESIZABLE
    screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
    pygame.display.set_caption(title)
    if fullscreen:
        toggle_fullscreen()
    return pygame.display.get_surface()


def toggle_fullscreen():
    try:
        pygame.display.toggle_fullscreen()
    except pygame.error as e:
        print(f"[WARN] Layar penuh tidak didukung: {e}")


def handle_common_event(event):
    """Dipanggil di setiap loop event. True bila event sudah ditangani."""
    if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
        toggle_fullscreen()
        return True
    if event.type == pygame.KEYDOWN and event.key == pygame.K_F10:
        import sound
        print("[INFO] Suara", "dimatikan" if sound.toggle_mute() else "dinyalakan")
        return True
    return False

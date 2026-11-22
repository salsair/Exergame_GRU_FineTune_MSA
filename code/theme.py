"""
theme.py
========
Gaya tampilan bersama untuk semua layar game: warna, font, panel, tombol, gambar.
"""

import os

import pygame

from settings import WIDTH, HEIGHT

# --- warna -------------------------------------------------------------------
BG = (17, 21, 30)
BG_2 = (27, 33, 46)
PANEL = (31, 38, 52)
PANEL_2 = (41, 50, 68)
BORDER = (66, 79, 104)
TEXT = (236, 240, 246)
MUTED = (152, 162, 180)
ACCENT = (70, 160, 255)
SUCCESS = (64, 196, 120)
WARNING = (255, 176, 64)
DANGER = (232, 86, 86)
GOLD = (255, 205, 70)
WHITE = (255, 255, 255)

BUTTON_STYLES = {
    "primary": (ACCENT, (98, 182, 255)),
    "success": (SUCCESS, (92, 216, 146)),
    "danger": (DANGER, (246, 116, 116)),
    "warning": (WARNING, (255, 196, 102)),
    "secondary": (PANEL_2, (58, 70, 94)),
}

TITLE_FONT_PATH = "graphics/font/joystix.ttf"
_font_cache = {}
_image_cache = {}
_bg_cache = {}


def font(size, bold=False, title=False):
    key = (size, bold, title)
    if key not in _font_cache:
        if title and os.path.exists(TITLE_FONT_PATH):
            f = pygame.font.Font(TITLE_FONT_PATH, size)
        else:
            try:
                f = pygame.font.SysFont("segoeui,arial,helvetica", size, bold=bold)
            except Exception:
                f = pygame.font.Font(None, int(size * 1.3))
        _font_cache[key] = f
    return _font_cache[key]


def text(surface, value, size, color=TEXT, pos=(0, 0), anchor="topleft", bold=False, title=False):
    surf = font(size, bold, title).render(str(value), True, color)
    rect = surf.get_rect(**{anchor: pos})
    surface.blit(surf, rect)
    return rect


def wrap(value, size, max_width, bold=False):
    f = font(size, bold)
    lines = []
    for paragraph in str(value).split("\n"):
        current = ""
        for word in paragraph.split(" "):
            test = f"{current} {word}".strip()
            if f.size(test)[0] <= max_width:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines


def text_block(surface, value, size, color, rect, line_gap=4, bold=False):
    """Teks terbungkus di dalam rect. Mengembalikan y akhir."""
    y = rect.y
    for line in wrap(value, size, rect.w, bold):
        r = text(surface, line, size, color, (rect.x, y), bold=bold)
        y = r.bottom + line_gap
    return y


def panel(surface, rect, color=PANEL, radius=16, border=BORDER, shadow=True, alpha=None):
    rect = pygame.Rect(rect)
    if shadow:
        sh = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 90), sh.get_rect(), border_radius=radius)
        surface.blit(sh, (rect.x + 4, rect.y + 6))
    if alpha is not None:
        s = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(s, (*color, alpha), s.get_rect(), border_radius=radius)
        surface.blit(s, rect.topleft)
    else:
        pygame.draw.rect(surface, color, rect, border_radius=radius)
    if border:
        pygame.draw.rect(surface, border, rect, 2, border_radius=radius)
    return rect


def background(surface, image_path="graphics/tilemap/Background.png", dim=150):
    """Latar: gambar baseline digelapkan, atau gradien bila gambar tidak ada."""
    key = (image_path, dim)
    if key not in _bg_cache:
        bg = pygame.Surface((WIDTH, HEIGHT))
        try:
            img = pygame.image.load(image_path).convert()
            bg.blit(pygame.transform.smoothscale(img, (WIDTH, HEIGHT)), (0, 0))
        except Exception:
            for y in range(HEIGHT):
                t = y / HEIGHT
                c = tuple(int(BG[i] * (1 - t) + BG_2[i] * t) for i in range(3))
                pygame.draw.line(bg, c, (0, y), (WIDTH, y))
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((10, 13, 20, dim))
        bg.blit(shade, (0, 0))
        _bg_cache[key] = bg
    surface.blit(_bg_cache[key], (0, 0))


def image(path, size=None, alpha=True):
    key = (path, size)
    if key not in _image_cache:
        try:
            img = pygame.image.load(path)
            img = img.convert_alpha() if alpha else img.convert()
            if size:
                img = pygame.transform.smoothscale(img, size)
        except Exception:
            img = pygame.Surface(size or (64, 64), pygame.SRCALPHA)
            img.fill((80, 80, 90, 255))
        _image_cache[key] = img
    return _image_cache[key]


def progress_bar(surface, rect, fraction, color=ACCENT, back=PANEL_2, radius=6):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, back, rect, border_radius=radius)
    w = int(rect.w * max(0.0, min(1.0, fraction)))
    if w > 0:
        pygame.draw.rect(surface, color, (rect.x, rect.y, w, rect.h), border_radius=radius)


class UIButton:
    """Tombol berwarna dengan hover dan status nonaktif."""

    def __init__(self, rect, label, style="primary", size=24, enabled=True, sublabel=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.style = style
        self.size = size
        self.enabled = enabled
        self.sublabel = sublabel

    def draw(self, surface, mouse_pos=None):
        mouse_pos = mouse_pos if mouse_pos is not None else pygame.mouse.get_pos()
        base, hover = BUTTON_STYLES.get(self.style, BUTTON_STYLES["primary"])
        hovered = self.enabled and self.rect.collidepoint(mouse_pos)
        color = hover if hovered else base
        if not self.enabled:
            color = (60, 66, 78)
        pygame.draw.rect(surface, (0, 0, 0), self.rect.move(0, 4), border_radius=12)
        pygame.draw.rect(surface, color, self.rect, border_radius=12)
        txt_color = TEXT if self.enabled else MUTED
        if self.sublabel:
            text(surface, self.label, self.size, txt_color, (self.rect.centerx, self.rect.centery - 2), "midbottom", bold=True)
            text(surface, self.sublabel, max(14, self.size - 8), txt_color, (self.rect.centerx, self.rect.centery + 2), "midtop")
        else:
            text(surface, self.label, self.size, txt_color, self.rect.center, "center", bold=True)

    def clicked(self, event):
        hit = (self.enabled and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
               and self.rect.collidepoint(event.pos))
        if hit:
            import sound
            sound.play("click")
        return hit


class Segmented:
    """Pilihan beberapa opsi (mis. Paretik | Nonparetik)."""

    def __init__(self, rect, options, value=None, size=22):
        self.rect = pygame.Rect(rect)
        self.options = list(options)          # [(value, label)]
        self.value = value
        self.size = size

    def _cells(self):
        n = len(self.options)
        w = self.rect.w // n
        return [pygame.Rect(self.rect.x + i * w, self.rect.y, w if i < n - 1 else self.rect.w - w * (n - 1), self.rect.h)
                for i in range(n)]

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for (val, _), cell in zip(self.options, self._cells()):
                if cell.collidepoint(event.pos):
                    self.value = val
                    return True
        return False

    def draw(self, surface):
        pygame.draw.rect(surface, PANEL_2, self.rect, border_radius=10)
        for (val, label), cell in zip(self.options, self._cells()):
            if val == self.value:
                pygame.draw.rect(surface, ACCENT, cell.inflate(-6, -6), border_radius=8)
            text(surface, label, self.size, TEXT if val == self.value else MUTED, cell.center, "center", bold=val == self.value)
        pygame.draw.rect(surface, BORDER, self.rect, 2, border_radius=10)


class TextField:
    """Kotak teks satu baris."""

    def __init__(self, rect, value="", max_len=40, uppercase=False, placeholder=""):
        self.rect = pygame.Rect(rect)
        self.value = value
        self.max_len = max_len
        self.uppercase = uppercase
        self.placeholder = placeholder
        self.active = False

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
            return self.active
        if event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.value = self.value[:-1]
                return True
            if event.key in (pygame.K_TAB, pygame.K_ESCAPE):
                self.active = False
                return True
            ch = getattr(event, "unicode", "")
            if ch and ch.isprintable() and len(self.value) < self.max_len:
                self.value += ch.upper() if self.uppercase else ch
                return True
        return False

    def draw(self, surface, size=24):
        pygame.draw.rect(surface, (24, 29, 40), self.rect, border_radius=10)
        pygame.draw.rect(surface, ACCENT if self.active else BORDER, self.rect, 2, border_radius=10)
        shown = self.value if self.value else self.placeholder
        color = TEXT if self.value else MUTED
        r = text(surface, shown, size, color, (self.rect.x + 14, self.rect.centery), "midleft")
        if self.active and (pygame.time.get_ticks() // 500) % 2 == 0:
            x = r.right + 2 if self.value else self.rect.x + 14
            pygame.draw.line(surface, TEXT, (x, self.rect.y + 10), (x, self.rect.bottom - 10), 2)


def dwell_ring(surface, center, radius, progress, waiting_release=False, width=7):
    import math
    pygame.draw.circle(surface, PANEL_2, center, radius, width)
    if waiting_release:
        pygame.draw.circle(surface, WARNING, center, radius, width)
    elif progress >= 1.0:
        pygame.draw.circle(surface, SUCCESS, center, radius, width)
    elif progress > 0:
        start = math.pi / 2
        pygame.draw.arc(surface, SUCCESS, (center[0] - radius, center[1] - radius, radius * 2, radius * 2),
                        start - progress * 2 * math.pi, start, width)

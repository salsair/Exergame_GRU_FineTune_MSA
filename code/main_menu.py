import pygame
from settings import *
import theme as T
from tutorial_overlay import TutorialOverlay
from display_utils import handle_common_event


class MainMenu:
    """
    Menu utama, menu jeda, dan pilihan level.
    Alur sesi (Subbab 3.3.8): Sesi Latihan -> Level 1 .. Level 8.
    """

    def __init__(self, screen, game):
        self.screen = screen
        self.game = game
        self.clock = pygame.time.Clock()
        self.font = T.font(40, title=True)          # dipakai Level sebagai font_renderer
        self.tutorial = TutorialOverlay(self.screen, self.game)

    def get_font(self, size):
        return T.font(size, title=True)

    def _header(self, subtitle=None):
        T.background(self.screen, dim=140)
        T.text(self.screen, GAME_TITLE, 46, T.TEXT, (60, 40), title=True)
        T.text(self.screen, subtitle or "Exergame rehabilitasi tangan pascastroke", 22, T.MUTED, (64, 100))
        label = getattr(self.game, "session_label", "")
        if label:
            r = T.font(20, bold=True).size(label)
            chip = pygame.Rect(0, 0, r[0] + 32, 40)
            chip.topright = (WIDTH - 40, 44)
            T.panel(self.screen, chip, T.PANEL_2, radius=20, shadow=False)
            T.text(self.screen, label, 20, T.TEXT, chip.center, "center", bold=True)

    def _play_hint(self):
        allowed = getattr(self.game, "allowed_levels", None)
        if allowed:
            return "Nonparetik: level " + ", ".join(map(str, sorted(allowed))) + " (sesuai tangan paretik)"
        return "Lanjut berurutan sampai Level 8"

    # ------------------------------------------------------------------
    def show_main_menu(self):
        while True:
            mouse = pygame.mouse.get_pos()
            self._header()
            practice_done = getattr(self.game, "practice_done", False)
            next_level = getattr(self.game, "suggested_level_key", lambda: "LEVEL_1")()
            next_num = LEVELS[next_level]["number"] if next_level else None

            # kolom kiri: alur sesi
            flow = T.panel(self.screen, (60, 150, 560, 470))
            T.text(self.screen, "Alur sesi", 26, T.TEXT, (flow.x + 30, flow.y + 24), bold=True)
            b_practice = T.UIButton((flow.x + 30, flow.y + 80, flow.w - 60, 92), "1.  Sesi Latihan", "primary", 28,
                                    sublabel="Kenali dan validasi 4 gestur" + ("  -  selesai" if practice_done else ""))
            b_play = T.UIButton((flow.x + 30, flow.y + 196, flow.w - 60, 92),
                                f"2.  Mulai Level {next_num}" if next_num else "2.  Semua level dimainkan",
                                "success", 28, enabled=next_num is not None,
                                sublabel=(self._play_hint() if practice_done
                                          else "Disarankan: selesaikan sesi latihan dulu"))
            b_levels = T.UIButton((flow.x + 30, flow.y + 312, flow.w - 60, 64), "Pilih level", "secondary", 24)
            T.text(self.screen, "Hasil latihan tidak masuk evaluasi performa.", 17, T.MUTED,
                   (flow.x + 30, flow.bottom - 50))

            # kolom kanan: lainnya
            side = T.panel(self.screen, (660, 150, 560, 470))
            T.text(self.screen, "Lainnya", 26, T.TEXT, (side.x + 30, side.y + 24), bold=True)
            b_guide = T.UIButton((side.x + 30, side.y + 80, side.w - 60, 64), "Panduan gestur", "secondary", 24)
            b_hist = T.UIButton((side.x + 30, side.y + 160, side.w - 60, 64), "Riwayat & Rekor Pribadi", "secondary", 24)
            b_board = T.UIButton((side.x + 30, side.y + 240, side.w - 60, 64), "Papan Peringkat", "secondary", 24)
            b_quit = T.UIButton((side.x + 30, side.y + 360, side.w - 60, 64), "Akhiri sesi", "danger", 24)

            buttons = [b_practice, b_play, b_levels, b_guide, b_hist, b_board, b_quit]
            for b in buttons:
                b.draw(self.screen, mouse)
            T.text(self.screen, "F11: layar penuh   |   F10: suara nyala/mati", 16, T.MUTED,
                   (WIDTH - 40, HEIGHT - 16), "bottomright")

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "QUIT"
                if handle_common_event(event):
                    continue
                if b_practice.clicked(event):
                    return "PRACTICE"
                if b_play.clicked(event):
                    return "PLAY"
                if b_levels.clicked(event):
                    return "LEVELS"
                if b_guide.clicked(event):
                    self.tutorial.show_help_menu()
                    pygame.event.clear()
                if b_hist.clicked(event):
                    return "HISTORY"
                if b_board.clicked(event):
                    return "LEADERBOARD"
                if b_quit.clicked(event):
                    return "QUIT"

            pygame.display.update()
            self.clock.tick(30)

    # ------------------------------------------------------------------
    def show_pause_menu(self, frozen_surface=None):
        """Aksi: RESUME, MENU (hentikan, hasil dicatat), DISCARD (batalkan, TIDAK dicatat), QUIT."""
        confirm = False                                  # konfirmasi dua langkah untuk DISCARD
        while True:
            if frozen_surface:
                self.screen.blit(frozen_surface, (0, 0))
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((8, 10, 16, 170))
            self.screen.blit(shade, (0, 0))
            mouse = pygame.mouse.get_pos()

            card = T.panel(self.screen, (WIDTH // 2 - 260, 120, 520, 480))
            T.text(self.screen, "JEDA", 40, T.TEXT, (card.centerx, card.y + 34), "midtop", title=True)
            if not confirm:
                T.text(self.screen, "Waktu level berhenti selama jeda istirahat.", 20, T.MUTED,
                       (card.centerx, card.y + 100), "midtop")
                b_resume = T.UIButton((card.x + 60, card.y + 150, card.w - 120, 70), "Lanjutkan", "success", 28)
                b_stop = T.UIButton((card.x + 60, card.y + 240, card.w - 120, 70), "Hentikan level", "danger", 26,
                                    sublabel="hasil tetap dicatat")
                b_discard = T.UIButton((card.x + 60, card.y + 330, card.w - 120, 70), "Batalkan level", "secondary",
                                       26, sublabel="salah pilih level: TIDAK dicatat")
                buttons = (b_resume, b_stop, b_discard)
            else:
                T.text(self.screen, "Level ini akan dibuang dan tidak masuk data.", 22, T.WARNING,
                       (card.centerx, card.y + 100), "midtop", bold=True)
                T.text(self.screen, "Gunakan hanya bila level salah dipilih.", 20, T.MUTED,
                       (card.centerx, card.y + 136), "midtop")
                b_yes = T.UIButton((card.x + 60, card.y + 200, card.w - 120, 70), "Ya, batalkan", "danger", 28)
                b_back = T.UIButton((card.x + 60, card.y + 290, card.w - 120, 70), "Kembali", "secondary", 26)
                buttons = (b_yes, b_back)
            for b in buttons:
                b.draw(self.screen, mouse)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "QUIT"
                if handle_common_event(event):
                    continue
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if confirm:
                        confirm = False
                        break
                    return "RESUME"
                if confirm:
                    if b_yes.clicked(event):
                        return "DISCARD"
                    if b_back.clicked(event):
                        confirm = False
                        break
                else:
                    if b_resume.clicked(event):
                        return "RESUME"
                    if b_stop.clicked(event):
                        return "MENU"
                    if b_discard.clicked(event):
                        confirm = True
                        break

            pygame.display.update()
            self.clock.tick(30)

    # ------------------------------------------------------------------
    def show_levels_menu(self):
        """Kartu Level 1-8 (target heart, durasi, hasil terbaik tangan ini)."""
        best = getattr(self.game, "personal_best_for_session", lambda: {})()
        allowed = getattr(self.game, "level_allowed", lambda n: True)
        while True:
            mouse = pygame.mouse.get_pos()
            self._header("Pilih level  -  jumlah hati dan lama waktu tiap level")
            cards = []
            w, h, gap = 260, 190, 24
            x0 = (WIDTH - (4 * w + 3 * gap)) // 2
            for i, key in enumerate(LEVEL_ORDER):
                cfg = LEVELS[key]
                r, c = divmod(i, 4)
                rect = pygame.Rect(x0 + c * (w + gap), 160 + r * (h + gap), w, h)
                ok = allowed(cfg["number"])
                hover = ok and rect.collidepoint(mouse)
                T.panel(self.screen, rect, T.PANEL_2 if hover else T.PANEL, radius=14, border=T.BORDER if ok else None)
                T.text(self.screen, f"LEVEL {cfg['number']}", 24, T.TEXT, (rect.x + 18, rect.y + 16), title=True)
                T.text(self.screen, cfg["title"], 18, T.ACCENT, (rect.x + 18, rect.y + 56), bold=True)
                T.text(self.screen, f"{cfg['hearts']} hati  |  {cfg['time_limit_s'] // 60} menit", 18, T.MUTED,
                       (rect.x + 18, rect.y + 84))
                pb = best.get(cfg["number"])
                if not ok:
                    T.text(self.screen, "Tidak dicoba tangan paretik", 16, T.WARNING, (rect.x + 18, rect.bottom - 46))
                elif pb:
                    status = {"completed": (STATUS_DISPLAY["completed"], T.SUCCESS),
                              "partially_completed": (STATUS_DISPLAY["partially_completed"], T.WARNING),
                              "not_completed": (STATUS_DISPLAY["not_completed"], T.DANGER)}.get(pb["status"], (pb["status"], T.MUTED))
                    T.text(self.screen, "Terbaik:", 16, T.MUTED, (rect.x + 18, rect.bottom - 46))
                    T.text(self.screen, status[0], 18, status[1], (rect.x + 90, rect.bottom - 47), bold=True)
                else:
                    T.text(self.screen, "Belum dimainkan", 16, T.MUTED, (rect.x + 18, rect.bottom - 46))
                if ok:
                    cards.append((key, rect))
            b_back = T.UIButton((WIDTH // 2 - 120, 600, 240, 60), "Kembali", "secondary", 22)
            b_back.draw(self.screen, mouse)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "BACK"
                if handle_common_event(event):
                    continue
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    return "BACK"
                if b_back.clicked(event):
                    return "BACK"
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for key, rect in cards:
                        if rect.collidepoint(event.pos):
                            return key

            pygame.display.update()
            self.clock.tick(30)

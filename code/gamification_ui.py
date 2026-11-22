"""
gamification_ui.py
==================
Layar Training History + Personal Best, Leaderboard, dan akhir sesi
(Subbab 3.3.7c-d). Elemen gamifikasi tidak digunakan sebagai indikator kondisi klinis.
"""

import pygame

import theme as T
from display_utils import handle_common_event
from game_metrics import format_mmss
from game_logger import END_REASONS
from settings import WIDTH, HEIGHT, STATUS_DISPLAY

STATUS = {"completed": (STATUS_DISPLAY["completed"], T.SUCCESS),
          "partially_completed": (STATUS_DISPLAY["partially_completed"], T.WARNING),
          "not_completed": (STATUS_DISPLAY["not_completed"], T.DANGER)}


def _status(row):
    return STATUS.get(row["status"], (row["status"], T.MUTED))


def _tabs(cond):
    return T.Segmented((WIDTH - 460, 40, 420, 48), [("paretik", "Tangan paretik"), ("nonparetik", "Tangan nonparetik")], cond, 20)


def show_history(screen, clock, store, session):
    tabs = _tabs(session["hand_condition"])
    b_back = T.UIButton((WIDTH // 2 - 120, HEIGHT - 76, 240, 56), "Kembali", "secondary", 24)
    while True:
        mouse = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if handle_common_event(event):
                continue
            tabs.handle(event)
            if b_back.clicked(event) or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                return
        cond, p = tabs.value, session["participant"]
        T.background(screen, dim=200)
        T.text(screen, "RIWAYAT LATIHAN", 32, T.TEXT, (60, 34), title=True)
        T.text(screen, f"Partisipan {p}", 22, T.MUTED, (62, 80))
        tabs.draw(screen)

        pb_card = T.panel(screen, (60, 120, 500, 500), radius=14)
        T.text(screen, "Rekor Pribadi", 24, T.GOLD, (pb_card.x + 24, pb_card.y + 18), bold=True)
        pb = store.personal_best(p, cond)
        y = pb_card.y + 64
        for lv in range(1, 9):
            r = pb.get(lv)
            T.text(screen, f"Level {lv}", 20, T.TEXT, (pb_card.x + 24, y), bold=True)
            if r:
                label, color = _status(r)
                T.text(screen, label, 20, color, (pb_card.x + 130, y))
                T.text(screen, format_mmss(float(r["completion_time_s"])), 20, T.TEXT, (pb_card.x + 300, y))
                T.text(screen, f"{r['hearts_collected']}/{r['hearts_target']}", 20, T.TEXT, (pb_card.right - 24, y), "topright")
            else:
                T.text(screen, "belum dimainkan", 20, T.MUTED, (pb_card.x + 130, y))
            y += 52

        h_card = T.panel(screen, (590, 120, 630, 500), radius=14)
        T.text(screen, "Riwayat terbaru", 24, T.GOLD, (h_card.x + 24, h_card.y + 18), bold=True)
        hist = store.history(p, cond)[:10]
        y = h_card.y + 64
        if not hist:
            T.text(screen, "Belum ada riwayat untuk tangan ini.", 20, T.MUTED, (h_card.x + 24, y))
        for r in hist:
            label, color = _status(r)
            T.text(screen, f"{r['tanggal']}  {r['waktu'][:5]}", 18, T.MUTED, (h_card.x + 24, y + 2))
            T.text(screen, f"L{r['level_number']}", 20, T.TEXT, (h_card.x + 210, y), bold=True)
            T.text(screen, label, 20, color, (h_card.x + 270, y))
            T.text(screen, format_mmss(float(r["completion_time_s"])), 20, T.TEXT, (h_card.x + 440, y))
            T.text(screen, f"{r['hearts_collected']}/{r['hearts_target']}", 20, T.TEXT, (h_card.right - 24, y), "topright")
            y += 42
        T.text(screen, "Pencapaian permainan, bukan indikator kondisi klinis.", 17, T.MUTED, (60, HEIGHT - 36), "bottomleft")
        b_back.draw(screen, mouse)
        pygame.display.flip()
        clock.tick(30)


def show_leaderboard(screen, clock, store, session):
    tabs = _tabs(session["hand_condition"])
    include_uji = bool(session.get("uji"))
    b_back = T.UIButton((WIDTH // 2 - 120, HEIGHT - 76, 240, 56), "Kembali", "secondary", 24)
    while True:
        mouse = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if handle_common_event(event):
                continue
            tabs.handle(event)
            if b_back.clicked(event) or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                return
        T.background(screen, dim=200)
        T.text(screen, "PAPAN PERINGKAT", 32, T.TEXT, (60, 34), title=True)
        T.text(screen, "Peringkat: level tertinggi yang selesai, lalu waktu tercepat di level itu.", 20, T.MUTED, (62, 80))
        tabs.draw(screen)
        card = T.panel(screen, (180, 120, 920, 500), radius=14)
        cols = [card.x + 40, card.x + 160, card.x + 400, card.x + 660]
        for x, h in zip(cols, ["Peringkat", "Kode", "Level tertinggi", "Waktu"]):
            T.text(screen, h, 20, T.MUTED, (x, card.y + 22), bold=True)
        board = store.leaderboard(tabs.value, include_uji=include_uji)
        y = card.y + 64
        if not board:
            T.text(screen, "Belum ada data.", 22, T.MUTED, (cols[0], y))
        for b in board[:10]:
            me = b["participant"] == session["participant"]
            if me:
                pygame.draw.rect(screen, T.PANEL_2, (card.x + 16, y - 8, card.w - 32, 42), border_radius=10)
            medal = {1: T.GOLD, 2: (200, 205, 215), 3: (205, 140, 80)}.get(b["rank"])
            if medal:
                pygame.draw.circle(screen, medal, (cols[0] + 16, y + 12), 15)
            T.text(screen, str(b["rank"]), 20, T.BG if medal else T.TEXT, (cols[0] + 16, y + 12), "center", bold=True)
            T.text(screen, b["participant"], 22, T.GOLD if me else T.TEXT, (cols[1], y), bold=True)
            T.text(screen, f"Level {b['level_achievement']}" if b["level_achievement"] else "-", 22, T.TEXT, (cols[2], y))
            T.text(screen, format_mmss(b["best_time_s"]) if b["best_time_s"] is not None else "-", 22, T.TEXT, (cols[3], y))
            y += 44
        T.text(screen, "Hanya kode partisipan yang ditampilkan. Bukan penilaian kemampuan motorik atau pemulihan.",
               17, T.MUTED, (60, HEIGHT - 36), "bottomleft")
        b_back.draw(screen, mouse)
        pygame.display.flip()
        clock.tick(30)


def ask_end_reason(screen, clock):
    """Penghentian / akhir pengujian (Lembar 2). Mengembalikan (kunci, catatan) atau None bila batal."""
    keys = list(END_REASONS)
    note = T.TextField((WIDTH // 2 - 360, 470, 720, 52), max_len=120, placeholder="Catatan (wajib bila 'Lainnya')")
    buttons = []
    for i, k in enumerate(keys):
        col, row = i % 2, i // 2
        buttons.append((k, T.UIButton((WIDTH // 2 - 360 + col * 370, 200 + row * 84, 350, 66), END_REASONS[k],
                                      "success" if k == "selesai" else "secondary", 22)))
    b_cancel = T.UIButton((WIDTH // 2 - 120, HEIGHT - 90, 240, 56), "Batal", "secondary", 22)
    warn = ""
    while True:
        mouse = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return ("lainnya", "jendela ditutup")
            if handle_common_event(event):
                continue
            note.handle(event)
            if b_cancel.clicked(event):
                return None
            for k, b in buttons:
                if b.clicked(event):
                    if k == "lainnya" and not note.value.strip():
                        note.active, warn = True, "Isi catatan untuk alasan 'Lainnya'."
                        break
                    return k, note.value.strip()
        T.background(screen, dim=200)
        card = T.panel(screen, (WIDTH // 2 - 400, 90, 800, 470), radius=16)
        T.text(screen, "Akhiri sesi", 30, T.TEXT, (card.x + 40, card.y + 28), bold=True)
        T.text(screen, "Pilih alasan penghentian / akhir pengujian:", 20, T.MUTED, (card.x + 40, card.y + 72))
        for _, b in buttons:
            b.draw(screen, mouse)
        note.draw(screen, 22)
        if warn:
            T.text(screen, warn, 18, T.DANGER, (note.rect.x, note.rect.bottom + 8))
        b_cancel.draw(screen, mouse)
        pygame.display.flip()
        clock.tick(30)

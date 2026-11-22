"""
session_form.py
===============
Layar pendaftaran sesi Tahap 2 di dalam game (Lembar Pengumpul Data 2, kepala lembar):
kode partisipan, kondisi tangan yang diuji (paretik / nonparetik), sisi paretik,
kamera, dan penanda uji coba.

Sisi paretik diisi otomatis dari data Tahap 1 (data/stage1/participants.csv) bila ada.
Tidak ada nama yang diminta atau disimpan.
"""

import csv
import os
import re
from datetime import date

PARTICIPANT_PATTERN = re.compile(r"^P\d{2}$")
HAND_CONDITIONS = ("paretik", "nonparetik")
SIDES = ("kiri", "kanan")


def opposite(side):
    return {"kiri": "kanan", "kanan": "kiri"}.get(side, "")


def load_stage1_participants(stage1_root):
    """{kode: sisi_paretik} dari registry Tahap 1 (baris terakhir per kode)."""
    path = os.path.join(stage1_root, "participants.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = (row.get("participant") or "").strip().upper()
            if PARTICIPANT_PATTERN.match(code):
                out[code] = (row.get("sisi_paretik") or "").strip()
    return out


def validate_session_form(values, stage1_sides=None, today=None):
    """
    values: participant, hand_condition, sisi_paretik, camera, uji.
    Mengembalikan (info, errors).
    """
    stage1_sides = stage1_sides or {}
    today = today or date.today()
    errors = []
    code = (values.get("participant") or "").strip().upper()
    if not PARTICIPANT_PATTERN.match(code):
        errors.append("Kode partisipan harus P01-P99 (jangan nama atau No. RM).")
    cond = values.get("hand_condition")
    if cond not in HAND_CONDITIONS:
        errors.append("Pilih kondisi tangan: paretik atau nonparetik.")
    sisi_paretik = values.get("sisi_paretik") or stage1_sides.get(code, "")
    if sisi_paretik not in SIDES:
        errors.append("Pilih sisi paretik (kiri/kanan).")
    known = stage1_sides.get(code)
    if known in SIDES and sisi_paretik in SIDES and known != sisi_paretik:
        errors.append(f"Sisi paretik {code} di data Tahap 1 = {known}, berbeda dengan isian ({sisi_paretik}).")
    try:
        camera = int(values.get("camera", 0))
        if camera < 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append("Indeks kamera harus bilangan bulat >= 0.")
        camera = 0
    uji = bool(values.get("uji"))
    if code == "P99":
        uji = True
    if errors:
        return None, errors
    hand_side = sisi_paretik if cond == "paretik" else opposite(sisi_paretik)
    info = {"participant": code, "tanggal": today.isoformat(), "hand_condition": cond,
            "sisi_paretik": sisi_paretik, "hand_side": hand_side, "camera": camera, "uji": uji,
            "in_stage1": code in stage1_sides}
    return info, []




def run_session_form(screen, clock, stage1_root, levels_attempted_fn=None, default_camera=0, today=None):
    """
    Layar formulir sesi (pygame). Mengembalikan info sesi, atau None bila operator keluar.
    levels_attempted_fn(kode, kondisi, uji) -> daftar level yang pernah dimainkan.
    """
    import pygame

    import theme as T
    from display_utils import handle_common_event
    from settings import GAME_TITLE, WIDTH, HEIGHT

    stage1_sides = load_stage1_participants(stage1_root)
    known_codes = sorted(stage1_sides)

    card = pygame.Rect(60, 110, 720, 520)
    side = pygame.Rect(810, 110, 410, 520)
    lx, fx, fw = card.x + 36, card.x + 250, 430
    f_code = T.TextField((fx, card.y + 90, 200, 50), max_len=3, uppercase=True, placeholder="P01")
    f_code.active = True
    seg_cond = T.Segmented((fx, card.y + 170, fw, 50), [("paretik", "Paretik"), ("nonparetik", "Nonparetik")], "paretik")
    seg_side = T.Segmented((fx, card.y + 250, fw, 50), [("kiri", "Kiri"), ("kanan", "Kanan")], None)
    seg_mode = T.Segmented((fx, card.y + 410, fw, 50), [(False, "Sesi penelitian"), (True, "Uji coba / pilot")], False)
    b_cam_minus = T.UIButton((fx, card.y + 330, 50, 50), "-", "secondary", 26)
    b_cam_plus = T.UIButton((fx + 130, card.y + 330, 50, 50), "+", "secondary", 26)
    b_start = T.UIButton((side.x, side.bottom + 22, side.w, 62), "Mulai sesi", "success", 28)
    b_quit = T.UIButton((card.x, card.bottom + 26, 160, 54), "Keluar", "secondary", 22)
    camera_index = int(default_camera)
    errors = []
    last_code = None

    def chips_rects():
        rects, x, y = [], fx + 220, card.y + 92
        for code in known_codes[:6]:
            r = pygame.Rect(x, y, 64, 22)
            rects.append((code, r))
            x += 70
            if x + 64 > card.right - 20:
                x, y = fx + 220, y + 26
        return rects

    def submit():
        return validate_session_form({"participant": f_code.value, "hand_condition": seg_cond.value,
                                      "sisi_paretik": seg_side.value, "camera": camera_index,
                                      "uji": seg_mode.value}, stage1_sides, today)

    while True:
        mouse = pygame.mouse.get_pos()
        code = f_code.value.strip().upper()
        if code != last_code:                       # isi sisi paretik dari data Tahap 1
            last_code = code
            if stage1_sides.get(code) in SIDES:
                seg_side.value = stage1_sides[code]
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if handle_common_event(event):
                continue
            f_code.handle(event)
            seg_cond.handle(event)
            seg_side.handle(event)
            seg_mode.handle(event)
            if b_cam_minus.clicked(event):
                camera_index = max(0, camera_index - 1)
            if b_cam_plus.clicked(event):
                camera_index = min(9, camera_index + 1)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for c, r in chips_rects():
                    if r.collidepoint(event.pos):
                        f_code.value = c
            if b_quit.clicked(event):
                return None
            if b_start.clicked(event) or (event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN):
                info, errors = submit()
                if info:
                    return info

        # ------------------------------------------------------------------
        T.background(screen, dim=170)
        T.text(screen, GAME_TITLE, 40, T.TEXT, (60, 30), title=True)
        T.text(screen, "Exergame rehabilitasi tangan  -  Pendaftaran sesi pengujian (Tahap 2)", 22, T.MUTED, (62, 78))

        T.panel(screen, card)
        T.text(screen, "Data sesi", 28, T.TEXT, (lx, card.y + 28), bold=True)
        T.text(screen, "Isi kode partisipan, bukan nama.", 18, T.MUTED, (lx, card.y + 62))

        T.text(screen, "Kode partisipan", 22, T.TEXT, (lx, card.y + 103))
        f_code.draw(screen, 26)
        if known_codes:
            T.text(screen, "Data Tahap 1:", 16, T.MUTED, (fx + 220, card.y + 72))
            for c, r in chips_rects():
                pygame.draw.rect(screen, T.ACCENT if c == code else T.PANEL_2, r, border_radius=8)
                T.text(screen, c, 16, T.TEXT, r.center, "center", bold=True)

        T.text(screen, "Tangan yang diuji", 22, T.TEXT, (lx, card.y + 183))
        seg_cond.draw(screen)
        T.text(screen, "Sisi paretik", 22, T.TEXT, (lx, card.y + 263))
        seg_side.draw(screen)
        if stage1_sides.get(code) in SIDES:
            T.text(screen, "terisi dari data Tahap 1", 16, T.SUCCESS, (fx, card.y + 304))

        T.text(screen, "Kamera", 22, T.TEXT, (lx, card.y + 343))
        b_cam_minus.draw(screen, mouse)
        b_cam_plus.draw(screen, mouse)
        T.text(screen, str(camera_index), 28, T.TEXT, (fx + 90, card.y + 355), "center", bold=True)
        T.text(screen, "indeks kamera (C922)", 16, T.MUTED, (fx + 200, card.y + 348))

        T.text(screen, "Mode", 22, T.TEXT, (lx, card.y + 423))
        seg_mode.draw(screen)

        # --- ringkasan ---
        T.panel(screen, side, T.PANEL_2)
        T.text(screen, "Ringkasan", 26, T.TEXT, (side.x + 28, side.y + 26), bold=True)
        y = side.y + 76
        play_side = None
        if seg_side.value:
            play_side = seg_side.value if seg_cond.value == "paretik" else opposite(seg_side.value)
        rows = [("Partisipan", code or "-"),
                ("Tangan diuji", seg_cond.value.capitalize()),
                ("Tangan bermain", play_side.upper() if play_side else "-"),
                ("Kamera", str(camera_index)),
                ("Mode", "Uji coba" if (seg_mode.value or code == "P99") else "Penelitian")]
        for k, v in rows:
            T.text(screen, k, 20, T.MUTED, (side.x + 28, y))
            T.text(screen, v, 22, T.GOLD if k == "Tangan bermain" else T.TEXT, (side.right - 28, y), "topright", bold=True)
            y += 40
        y += 6
        pygame.draw.line(screen, T.BORDER, (side.x + 28, y), (side.right - 28, y), 1)
        y += 16
        info_lines = []
        if code and code not in stage1_sides:
            info_lines.append(("Kode belum ada di data Tahap 1. Pilih sisi paretik secara manual.", T.WARNING))
        if seg_cond.value == "nonparetik" and levels_attempted_fn and code:
            lv = levels_attempted_fn(code, "paretik", bool(seg_mode.value or code == "P99"))
            info_lines.append(("Level yang sudah dicoba tangan paretik: " + (", ".join(map(str, lv)) if lv else "belum ada")
                               + ". Mainkan level yang sama.", T.ACCENT))
        if seg_cond.value == "paretik":
            info_lines.append(("Protokol: tangan paretik diuji lebih dulu, hingga level tertinggi yang aman.", T.MUTED))
        for msg, color in info_lines + [(e, T.DANGER) for e in errors]:
            y = T.text_block(screen, msg, 18, color, pygame.Rect(side.x + 28, y, side.w - 56, 80)) + 8

        b_start.draw(screen, mouse)
        b_quit.draw(screen, mouse)
        T.text(screen, "F11: layar penuh   |   Enter: mulai", 16, T.MUTED, (WIDTH - 40, HEIGHT - 14), "bottomright")
        pygame.display.flip()
        clock.tick(30)

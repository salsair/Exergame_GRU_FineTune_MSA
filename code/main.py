r"""
main.py - Kumpul Hati (exergame rehabilitasi stroke)

Jalankan dari folder akar proyek:
    python code\main.py                          pendaftaran sesi -> menu
    python code\main.py --fullscreen             langsung layar penuh (F11 untuk ganti)
    python code\main.py --model model\finetune\gru_ft.keras
    python code\main.py --uji --tangan paretik --sisi kanan    uji coba tanpa pendaftaran (P99)
    python code\main.py --keyboard               debugging: keyboard ikut menggerakkan karakter

Alur sesi Tahap 2 (Subbab 3.3.8 proposal):
  pendaftaran (kode, tangan paretik/nonparetik) -> SESI LATIHAN (kenalkan + validasi
  4 gestur) -> Level 1 .. Level 8 (hasil tiap level: status, waktu, HCR, keluhan,
  catatan) -> AKHIRI SESI (alasan penghentian). Log di data/stage2/<P>/<session_id>/.
"""

import argparse
import hashlib
import csv
import os
import sys
import threading
from datetime import date, datetime

import pygame

from settings import *
import theme as T
import sound
from main_menu import MainMenu
from level.level import Level
from camera import HandGestureCamera
from camera_debug import GameDebugger
from ui import UI
from display_utils import create_window, handle_common_event
from game_logger import GameSessionLogger
from game_metrics import format_mmss, level_achievement
from gamification_ui import ask_end_reason, show_history, show_leaderboard
from gesture_pipeline import CAMERA_CONFIG, GESTURE_LABELS, MEDIAPIPE_CONFIG
from practice import run_practice
from progress_store import ProgressStore
from session_form import opposite, run_session_form

APP_VERSION = "exergame 0.6"
STATUS_TEXT = {
    "completed": (STATUS_DISPLAY["completed"], T.SUCCESS),
    "partially_completed": (STATUS_DISPLAY["partially_completed"], T.WARNING),
    "not_completed": (STATUS_DISPLAY["not_completed"], T.DANGER),
}
ENDED_BY_TEXT = {"target": "semua hati terkumpul", "time": "waktu habis", "operator": "dihentikan operator"}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Kumpul Hati - exergame rehabilitasi stroke")
    p.add_argument("--model", default=MODEL_PATH, help=f"Path model .keras (default {MODEL_PATH})")
    p.add_argument("--camera", type=int, default=CAMERA_INDEX, help="Indeks kamera awal di pendaftaran")
    p.add_argument("--fullscreen", action="store_true", help="Mulai dalam layar penuh")
    p.add_argument("--keyboard", action="store_true", help="Izinkan keyboard menggerakkan karakter (debug)")
    p.add_argument("--no-debug-log", action="store_true", help="Matikan log FPS/CPU di debug_logs/")
    p.add_argument("--uji", action="store_true", help="Uji coba tanpa pendaftaran (kode P99)")
    p.add_argument("--tangan", choices=["paretik", "nonparetik"], default="paretik", help="Untuk --uji")
    p.add_argument("--sisi", choices=["kiri", "kanan"], default="kanan", help="Sisi paretik untuk --uji")
    args, _ = p.parse_known_args(argv)
    return args


def file_sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def uji_info(args):
    side = args.sisi
    return {"participant": "P99", "tanggal": date.today().isoformat(), "hand_condition": args.tangan,
            "sisi_paretik": side, "hand_side": side if args.tangan == "paretik" else opposite(side),
            "camera": args.camera, "uji": True, "in_stage1": False}


def show_loading(screen, message):
    T.background(screen, dim=190)
    card = T.panel(screen, (WIDTH // 2 - 300, HEIGHT // 2 - 80, 600, 160))
    T.text(screen, "Mohon tunggu", 28, T.TEXT, (card.centerx, card.y + 36), "midtop", bold=True)
    T.text(screen, message, 20, T.MUTED, (card.centerx, card.y + 90), "midtop")
    pygame.display.flip()
    pygame.event.pump()


class Game:
    def __init__(self, args, session_info, screen, clock):
        self.screen = screen
        self.clock = clock
        self.current_game_state = "MENU"
        self.active_level_instance = None
        self.current_level_key = None
        self.allow_keyboard = args.keyboard or ALLOW_KEYBOARD
        self.session_results = []
        self.practice_done = False
        self.logger = None
        self.debugger = None

        show_loading(self.screen, "Membuka kamera dan memuat model gestur...")
        self.camera = HandGestureCamera(model_path=args.model, camera_index=session_info["camera"])

        self.logger = GameSessionLogger(STAGE2_ROOT, session_info, metadata={
            "app_version": APP_VERSION,
            "model_path": args.model,
            "model_sha256": file_sha256(args.model),
            "model_loaded": self.camera.model is not None,
            "gesture_labels": list(GESTURE_LABELS),
            "camera_index": session_info["camera"],
            "camera_requested": CAMERA_CONFIG,
            "camera_actual": self.camera.camera_actual,
            "mediapipe_config": MEDIAPIPE_CONFIG,
            "control_config": self.camera.controller.config(),
            "levels": LEVELS,
            "practice_steps": PRACTICE_STEPS,
            "audio": AUDIO,
            "keyboard_allowed": self.allow_keyboard,
        })
        self.camera.frame_sink = self.logger.frame
        self.camera.event_sink = self.logger.control_event
        self.session = {k: self.logger.info[k] for k in ("session_id", "participant", "hand_condition", "hand_side")}
        self.session["uji"] = bool(session_info.get("uji"))
        self.store = ProgressStore(STAGE2_ROOT)
        self.session_label = (f"{self.session['participant']}  |  {self.session['hand_condition']} "
                              f"({self.session['hand_side']})" + ("  |  UJI COBA" if self.session["uji"] else ""))
        print(f"[INFO] Sesi {self.logger.session_id} -> {self.logger.session_dir}")

        # Subbab 3.3.8: tangan nonparetik hanya pada level yang telah dicoba tangan paretik
        self.allowed_levels = None
        if self.session["hand_condition"] == "nonparetik":
            attempted = self.store.levels_attempted(self.session["participant"], "paretik", self.session["uji"])
            if attempted:
                self.allowed_levels = set(attempted)
                print(f"[INFO] Tangan nonparetik dibatasi ke level {sorted(attempted)} (dicoba tangan paretik)")
            else:
                print("[PERINGATAN] Belum ada level tangan paretik untuk partisipan ini; semua level dibuka.")

        self.main_menu = MainMenu(self.screen, self)
        if not args.no_debug_log:
            self.debugger = GameDebugger(self.camera)
        self.ui = UI(self.screen)

        sound.init()
        sound.music("menu")

    # ------------------------------------------------------------------
    def level_allowed(self, number):
        return not number or self.allowed_levels is None or number in self.allowed_levels

    def suggested_level_key(self):
        """Level berikutnya dalam sesi ini: setelah level tertinggi yang sudah dimainkan."""
        played = [r["level_number"] for r in self.session_results]
        start = max(played) if played else 0
        for key in LEVEL_ORDER:
            n = LEVELS[key]["number"]
            if n > start and self.level_allowed(n):
                return key
        return None

    def personal_best_for_session(self):
        return {lv: row for lv, row in self.store.personal_best(self.session["participant"],
                                                                 self.session["hand_condition"]).items()}

    def start_level(self, level_key):
        cfg = LEVELS.get(level_key)
        if cfg is None:
            print(f"[ERROR] Level '{level_key}' tidak ada di settings.LEVELS")
            self.current_game_state = "MENU"
            return
        print(f"[INFO] Memulai {level_key}: {cfg}")
        show_loading(self.screen, f"Menyiapkan {'Level ' + str(cfg['number']) if cfg['number'] else 'peta latihan'}...")
        self.current_level_key = level_key
        self.camera.current_level = cfg["number"]
        try:
            self.active_level_instance = Level(
                self.camera, self.screen, self.main_menu.font,
                map_file=cfg["map"],
                hearts_to_collect=cfg["hearts"],
                level_key=level_key,
                level_number=cfg["number"],
                time_limit_s=cfg["time_limit_s"],
                directions=cfg["directions"],
                allow_keyboard=self.allow_keyboard,
                session_logger=self.logger,
                heart_ids=cfg.get("heart_ids"),
                heart_offsets=cfg.get("heart_offsets"),
            )
            self.active_level_instance.set_ui(self.ui)
            self.current_game_state = "PLAYING_LEVEL"
            sound.music("level")
        except Exception as e:
            print(f"[ERROR] Gagal memulai level '{level_key}': {e}")
            self.active_level_instance = None
            self.current_game_state = "MENU"

    def next_level_key(self, level_key):
        if level_key in LEVEL_ORDER:
            for key in LEVEL_ORDER[LEVEL_ORDER.index(level_key) + 1:]:
                if self.level_allowed(LEVELS[key]["number"]):
                    return key
        return None

    def pause_level(self):
        if self.current_game_state == "PLAYING_LEVEL" and self.active_level_instance:
            self.last_game_surface_before_pause = self.screen.copy()
            self.active_level_instance.pause()
            self.current_game_state = "PAUSE_MENU"

    def save_result(self, result):
        """Simpan hasil level ke levels.csv sesi dan riwayat gamifikasi. Mengembalikan (attempt, PB baru?)."""
        self.logger.level_end(result)
        attempt = self.logger.attempt
        is_pb = False
        if result.get("level_number"):              # peta latihan (nomor 0) tidak masuk evaluasi/riwayat
            is_pb = self.store.is_new_personal_best(self.session["participant"], self.session["hand_condition"], result)
            self.store.add(self.session, result, datetime.now())
            self.session_results.append(result)
            print(f"[INFO] Level Achievement sesi ini: Level {level_achievement(self.session_results)}")
        return attempt, is_pb

    def stop_level_by_operator(self):
        level = self.active_level_instance
        if level:
            self.logger.cancel_pause()
            self.save_result(level.finish("operator"))
        self.active_level_instance = None
        self.current_game_state = "MENU"

    MSA_LIVE_COLUMNS = ("session_id", "participant", "hand_condition", "level", "attempt", "ts_ldlj_mean",
                        "ts_n_valid", "pc_mean", "dwell_mean_s", "dwell_max_hold_s", "dwell_resets", "ci_count",
                        "ci_per_min")

    def start_msa_live(self, attempt):
        """Hitung MSA level yang baru selesai di thread terpisah. Gagal = tampil '-', permainan tidak terganggu."""
        state = {"attempt": attempt, "state": "mati", "row": None}
        self.msa_live = state
        if not MSA_LIVE:
            return state
        state["state"] = "menghitung"
        sdir = self.logger.session_dir

        def work():
            try:
                import msa
                self.logger.flush()
                rows = msa.analyse_session(sdir, only_attempt=attempt)[0]
                if not rows:
                    raise ValueError("tidak ada baris level untuk attempt ini")
                state["row"] = rows[0]
                path = os.path.join(sdir, "msa_live.csv")
                new = not os.path.exists(path)
                with open(path, "a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=self.MSA_LIVE_COLUMNS, extrasaction="ignore")
                    if new:
                        w.writeheader()
                    w.writerow(rows[0])
                state["state"] = "selesai"
            except Exception as e:                      # jangan pernah mengganggu permainan
                print(f"[WARN] MSA dalam game gagal (analisis resmi tetap dari msa.py): {e}")
                state["state"] = "gagal"

        threading.Thread(target=work, daemon=True).start()
        return state

    def discard_level_by_operator(self):
        """Batalkan level yang salah dipilih: TIDAK masuk levels.csv, riwayat, maupun analisis.
        Jejaknya tetap ada di events.csv/session.json (level_discard) supaya bisa ditelusuri."""
        level = self.active_level_instance
        if level:
            level.finished = True
            self.logger.cancel_pause()
            self.logger.level_discard()
        self.active_level_instance = None
        self.current_game_state = "MENU"

    def end_session(self, reason, note=""):
        if self.active_level_instance:
            self.stop_level_by_operator()
        if self.debugger:
            self.debugger.stop()
            self.debugger = None
        if self.camera:
            self.camera.release()
        if self.logger and not self.logger.closed:
            self.logger.close(reason, note)
            print(f"[INFO] Sesi ditutup ({reason}). Data: {self.logger.session_dir}")

    def quit(self, reason="lainnya", note="jendela ditutup"):
        self.end_session(reason, note)
        pygame.quit()
        sys.exit()

    def run_practice(self):
        sound.music("level")
        out = run_practice(self.screen, self.clock, self.camera, self.logger, self.session_label)
        if out["action"] == "QUIT":
            self.quit()
        self.practice_done = True
        if out["action"] == "LEVEL_1" and self.level_allowed(1):
            self.start_level(out["action"])
        else:
            self.current_game_state = "MENU"

    # ------------------------------------------------------------------
    def run(self):
        if self.debugger:
            self.debugger.start()

        while True:
            self.camera.game_fps = self.clock.get_fps()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit()
                if handle_common_event(event):
                    continue
                if self.current_game_state == "PLAYING_LEVEL" and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.pause_level()
                if self.ui:
                    self.ui.handle_event(event, self)

            if self.current_game_state == "MENU":
                sound.music("menu")
                action = self.main_menu.show_main_menu()
                if action == "PRACTICE":
                    self.run_practice()
                elif action == "PLAY":
                    key = self.suggested_level_key()
                    if key:
                        self.start_level(key)
                elif action == "LEVELS":
                    self.current_game_state = "LEVEL_SELECT_MENU"
                elif action == "HISTORY":
                    show_history(self.screen, self.clock, self.store, self.session)
                elif action == "LEADERBOARD":
                    show_leaderboard(self.screen, self.clock, self.store, self.session)
                elif action == "QUIT":
                    answer = ask_end_reason(self.screen, self.clock)
                    if answer:
                        self.quit(*answer)

            elif self.current_game_state == "LEVEL_SELECT_MENU":
                choice = self.main_menu.show_levels_menu()
                if choice == "BACK":
                    self.current_game_state = "MENU"
                elif choice in LEVELS and self.level_allowed(LEVELS[choice]["number"]):
                    self.start_level(choice)

            elif self.current_game_state == "PLAYING_LEVEL":
                level = self.active_level_instance
                if level is None:
                    self.current_game_state = "MENU"
                elif level.run() == "LEVEL_FINISHED":
                    result = level.result
                    attempt, is_pb = self.save_result(result)
                    self.start_msa_live(attempt)
                    self.active_level_instance = None
                    is_trial = not result.get("level_number")
                    next_key = self.suggested_level_key() if is_trial else self.next_level_key(self.current_level_key)
                    action, keluhan, catatan = self.show_result_screen(result, next_key, is_pb)
                    self.logger.update_level_notes(attempt, keluhan, catatan)
                    if action == "NEXT" and next_key:
                        self.start_level(next_key)
                    else:
                        self.current_game_state = "MENU"

            elif self.current_game_state == "PAUSE_MENU":
                action = self.main_menu.show_pause_menu(getattr(self, 'last_game_surface_before_pause', None))
                if action == "RESUME":
                    if self.active_level_instance:
                        self.active_level_instance.resume()
                    self.current_game_state = "PLAYING_LEVEL"
                elif action == "MENU":
                    self.stop_level_by_operator()
                elif action == "DISCARD":
                    self.discard_level_by_operator()
                elif action == "QUIT":
                    self.quit()
                if hasattr(self, 'last_game_surface_before_pause'):
                    del self.last_game_surface_before_pause

            pygame.display.update()
            self.clock.tick(FPS)

    # ------------------------------------------------------------------
    @staticmethod
    def _fmt(v, nd=2):
        try:
            return "-" if v in (None, "") else f"{float(v):.{nd}f}"
        except (TypeError, ValueError):
            return "-"

    def draw_msa_live(self, card):
        """Empat parameter MSA level ini, terpisah (tanpa skor gabungan atau penilaian). Gaya sama dengan
        baris statistik di atasnya. Arah pembacaan dan definisi: code/msa.py dan Subbab 2.11 proposal."""
        st = getattr(self, "msa_live", None)
        if not st or st["state"] == "mati":
            return
        T.text(self.screen, "Analisis gerakan (MSA)", 16, T.MUTED, (card.x + 60, card.y + 306))
        sx, y = card.x + 60, card.y + 330
        if st["state"] != "selesai" or not st["row"]:
            msg = "menghitung..." if st["state"] == "menghitung" else "tidak tersedia"
            T.text(self.screen, msg, 22, T.MUTED, (sx, y + 10))
            return
        r, f = st["row"], self._fmt
        items = [("Kelancaran", f(r.get("ts_ldlj_mean"))),
                 ("Konsistensi", f(r.get("pc_mean"), 3)),
                 ("Dwell", f"{f(r.get('dwell_mean_s'))} s"),
                 ("Gangguan", str(r.get("ci_count", "-")))]
        for label, value in items:
            T.text(self.screen, label, 18, T.MUTED, (sx, y))
            T.text(self.screen, value, 26, T.TEXT, (sx, y + 22), bold=True)
            sx += 190

    def show_result_screen(self, result, next_key, is_pb=False):
        """Hasil level + keluhan/catatan (Lembar 2). Mengembalikan (aksi, keluhan, catatan)."""
        is_trial = not result.get("level_number")
        card = pygame.Rect(0, 0, 860, 560)
        card.center = (WIDTH // 2, HEIGHT // 2 - 10)
        keluhan = T.Segmented((card.x + 230, card.y + 400, 300, 48), [("Tidak", "Tidak"), ("Ya", "Ya")], "Tidak")
        note = T.TextField((card.x + 230, card.y + 462, card.w - 270, 48), max_len=120, placeholder="opsional")
        if next_key:
            label = (f"Mulai Level {LEVELS[next_key]['number']}" if is_trial
                     else f"Lanjut Level {LEVELS[next_key]['number']}")
            b_next = T.UIButton((card.right - 330, card.bottom + 20, 330, 62), label, "success", 26)
            b_menu = T.UIButton((card.x, card.bottom + 20, 240, 62), "Menu", "secondary", 24)
        else:
            b_next = None
            b_menu = T.UIButton((card.centerx - 150, card.bottom + 20, 300, 62), "Kembali ke menu", "primary", 24)
        if is_pb:
            sound.play("new_record")
        heart = T.image("graphics/items/heart.png", (52, 52))
        heart_empty = heart.copy()
        heart_empty.set_alpha(60)
        status_label, status_color = STATUS_TEXT.get(result["status"], (result["status"], T.MUTED))

        while True:
            mouse = pygame.mouse.get_pos()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.logger.update_level_notes(self.logger.attempt, keluhan.value, note.value.strip())
                    self.quit()
                if handle_common_event(event):
                    continue
                keluhan.handle(event)
                note.handle(event)
                if b_next and b_next.clicked(event):
                    return "NEXT", keluhan.value, note.value.strip()
                if b_menu.clicked(event):
                    return "MENU", keluhan.value, note.value.strip()

            T.background(self.screen, dim=190)
            T.panel(self.screen, card, radius=18)
            title = "PETA LATIHAN SELESAI" if is_trial else f"LEVEL {result['level_number']} SELESAI"
            T.text(self.screen, title, 30, T.TEXT, (card.centerx, card.y + 24), "midtop", title=True)
            chip = pygame.Rect(0, 0, 360, 42)
            chip.midtop = (card.centerx, card.y + 74)
            pygame.draw.rect(self.screen, status_color, chip, border_radius=21)
            T.text(self.screen, status_label, 22, T.WHITE, chip.center, "center", bold=True)
            T.text(self.screen, ENDED_BY_TEXT.get(result["ended_by"], ""), 18, T.MUTED,
                   (card.centerx, chip.bottom + 8), "midtop")
            if is_pb:
                T.text(self.screen, "Rekor pribadi baru!", 22, T.GOLD, (card.centerx, chip.bottom + 34), "midtop", bold=True)

            x = card.centerx - (result["hearts_target"] * 60) // 2
            for i in range(result["hearts_target"]):
                self.screen.blit(heart if i < result["hearts_collected"] else heart_empty, (x + i * 60, card.y + 176))
            stats = [("Waktu", f"{format_mmss(result['completion_time_s'])} / {format_mmss(result['time_limit_s'])}"),
                     ("Hati", f"{result['hearts_collected']} / {result['hearts_target']}"),
                     ("Capaian", f"{result['hcr_percent']:.0f}%"),
                     ("Langkah", str(result.get("gesture_steps", 0)))]
            sx = card.x + 60
            for k, v in stats:
                T.text(self.screen, k, 18, T.MUTED, (sx, card.y + 238))
                T.text(self.screen, v, 26, T.TEXT, (sx, card.y + 260), bold=True)
                sx += 190

            self.draw_msa_live(card)
            T.text(self.screen, "Keluhan pasien", 22, T.TEXT, (card.x + 40, card.y + 412))
            keluhan.draw(self.screen)
            T.text(self.screen, "Catatan", 22, T.TEXT, (card.x + 40, card.y + 474))
            note.draw(self.screen, 22)
            T.text(self.screen, "Diisi operator untuk Lembar Pengumpul Data 2.", 16, T.MUTED,
                   (card.x + 40, card.bottom - 34))
            for b in (b_next, b_menu):
                if b:
                    b.draw(self.screen, mouse)
            pygame.display.flip()
            self.clock.tick(30)


def main():
    args = parse_args()
    pygame.init()
    screen = create_window(args.fullscreen)
    clock = pygame.time.Clock()
    sound.init()
    sound.music("menu")
    store = ProgressStore(STAGE2_ROOT)
    if args.uji:
        info = uji_info(args)
    else:
        info = run_session_form(screen, clock, STAGE1_ROOT, store.levels_attempted, default_camera=args.camera)
        if info is None:
            pygame.quit()
            print("[INFO] Pendaftaran dibatalkan.")
            return 0
    game = Game(args, info, screen, clock)
    try:
        game.run()
    finally:
        print("\nExiting game...")
        game.end_session("lainnya", "program berhenti tidak normal")
        pygame.quit()
    return 0


if __name__ == '__main__':
    sys.exit(main())

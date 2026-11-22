import pygame, sys
from settings import *
from tile import Tile
from level.player import Player
from level.support import *
from random import choice
from ui import UI
from button import Button
from map_loader import TiledMap
import pytmx
from camera_game import Camera
from game_metrics import LevelTimer, build_level_result
from gesture_pipeline import GESTURE_TO_DIRECTION
from settings import GESTURE_GUIDE_IMAGES
import theme as T
import sound
from level_design import RouteMap, plan_hearts

DIRECTION_TO_GESTURE = {d: g for g, d in GESTURE_TO_DIRECTION.items()}


class Item(pygame.sprite.Sprite):
    def __init__(self, pos, groups, item_type, surface=None):
        super().__init__(groups)
        self.sprite_type = 'item'
        self.item_type = item_type
        if surface:
            self.image = surface
        else:
            self.image = pygame.Surface((TILESIZE, TILESIZE))
            self.image.fill('red' if self.item_type == 'heart' else 'grey')
        self.rect = self.image.get_rect(center=pos)
        self.hitbox = self.rect.inflate(0, 0)


OBSTACLE_NAMES = ["obs", "0", "01", "02", "03", "04", "05", "06", "07", "08",
                  "09", "10", "11", "12", "14", "15", "17", "18",
                  "grass_1", "grass_2", "grass_3", "health"]


class Level:
    """
    Satu level permainan.

    Perubahan dari baseline:
      - Target heart, batas waktu, dan panduan arah diambil dari settings.LEVELS
        (Tabel 3.9 dan 3.10), bukan durasi yang dipilih di menu.
      - Waktu dihitung sejak level mulai dan tidak termasuk waktu jeda (K3).
      - Waktu habis TIDAK dianggap selesai: status completed / partially_completed /
        not_completed dihitung dari heart yang diperoleh (K4).
      - Level tidak lagi bergantung pada camera.evaluate_level() sehingga tidak
        crash bila belum ada gestur terkonfirmasi (K5).
      - pygame.display.update() tidak dipanggil di sini; cukup sekali di main.py (S6).
      - Jumlah heart yang dimunculkan = target Tabel 3.9 (Ht). Level completed bila
        semua heart yang tampak sudah diambil; tidak ada heart sisa di peta.
    """

    def __init__(self, camera_instance, screen_surface, font_renderer, map_file, hearts_to_collect=2,
                 level_key=None, level_number=None, time_limit_s=240, directions=None, allow_keyboard=False,
                 session_logger=None, heart_ids=None, heart_offsets=None):
        print("Loading TMX map:", map_file)

        self.level_key = level_key
        self.level_number = level_number
        self.directions = directions or ["atas", "bawah", "kiri", "kanan"]

        # --- Surface & UI ---
        self.screen_surface = screen_surface
        self.font_renderer = font_renderer
        self.game_camera = camera_instance
        self.hearts_to_collect = hearts_to_collect
        self.ui = None
        self.logger = session_logger

        # --- Level state ---
        self.time_limit_s = time_limit_s
        self.timer = LevelTimer()
        self.finished = False
        self.result = None
        self.hearts_available = 0       # heart yang dimunculkan (= Ht)
        self.hearts_on_map = 0          # heart yang ada di file .tmx
        self._was_waiting_release = False
        self._time_warned = False
        self.gesture_steps = 0          # gestur terkonfirmasi yang dieksekusi
        self.blocked_steps = 0          # gestur terkonfirmasi tetapi terhalang
        self.keyboard_steps = 0         # langkah keyboard (bantuan peneliti), bukan gestur

        # --- Sprite groups ---
        self.visible_sprites = YSortCameraGroup(self.screen_surface, None)
        self.obstacle_sprites = pygame.sprite.Group()
        self.item_sprites = pygame.sprite.Group()

        # --- Load map TMX ---
        print("DEBUG Loading TMX from:", map_file)
        self.map = TiledMap(map_file)

        # --- Pastikan map surface minimal sebesar layar ---
        map_w = max(self.map.width, self.screen_surface.get_width())
        map_h = max(self.map.height, self.screen_surface.get_height())
        self.map_surface = pygame.Surface((map_w, map_h))
        self.map_surface.fill((0, 0, 0))  # background jika tile tidak menutupi
        self.map.render(self.map_surface)
        self.map_rect = self.map_surface.get_rect(topleft=(0, 0))

        # --- Kamera viewport ---
        self.camera = Camera(
            self.map.width,
            self.map.height,
            self.screen_surface.get_width(),
            self.screen_surface.get_height()
        )
        self.visible_sprites.camera = self.camera

        # === Panduan gestur: gambar dipilih per GESTUR (nama file baseline menyesatkan) ===
        self.gesture_images = {d: T.image(GESTURE_GUIDE_IMAGES[DIRECTION_TO_GESTURE[d]], (180, 90))
                               for d in DIRECTION_TO_GESTURE}

        # --- Spawn objects dari TMX ---
        tile_w, tile_h = self.map.tmxdata.tilewidth, self.map.tmxdata.tileheight
        default_spawn = (
            (self.map.tmxdata.width * tile_w) // 2,
            (self.map.tmxdata.height * tile_h) // 2
        )

        try:
            heart_image = pygame.image.load("graphics/items/heart.png").convert_alpha()
            heart_image = pygame.transform.scale(heart_image, (64, 64))
        except pygame.error:
            heart_image = None

        # --- Posisi awal karakter ---
        player_spawn = None
        for obj in self.map.tmxdata.objects:
            if obj.name == "Player":
                player_spawn = (obj.x, obj.y)
        spawn_pos = player_spawn if player_spawn else default_spawn
        spawn_pos = (spawn_pos[0] * self.map.SCALE, spawn_pos[1] * self.map.SCALE)

        # --- Heart: hanya sebanyak target Tabel 3.9, dipilih lewat analisis rute ---
        heart_objs = [o for o in self.map.tmxdata.objects if o.name == "heart"]
        self.hearts_on_map = len(heart_objs)
        route_map = RouteMap.from_objects(self.map.tmxdata.objects, self.map.width, self.map.height,
                                          self.map.SCALE, OBSTACLE_NAMES, HITBOX_OFFSET)
        if heart_offsets:
            # posisi heart relatif terhadap posisi awal: (arah, jumlah langkah)
            vec = {"atas": (0, -1), "bawah": (0, 1), "kiri": (-1, 0), "kanan": (1, 0)}
            hearts = [(f"{d}{n}", (spawn_pos[0] + vec[d][0] * n * TILESIZE, spawn_pos[1] + vec[d][1] * n * TILESIZE))
                      for d, n in heart_offsets]
            heart_ids = [h for h, _ in hearts]
        else:
            hearts = [(o.id, (o.x * self.map.SCALE, o.y * self.map.SCALE)) for o in heart_objs]
        chosen_ids, self.heart_plan = plan_hearts(route_map, spawn_pos, hearts, self.hearts_to_collect,
                                                  self.directions, heart_ids)
        for hid, pos in hearts:
            if hid in chosen_ids:
                Item(pos, [self.visible_sprites, self.item_sprites], "heart", heart_image)
        self.hearts_available = len(chosen_ids)
        self.heart_ids_used = list(chosen_ids)
        for hid in chosen_ids:
            r = self.heart_plan[hid]["route_level_dirs"] or self.heart_plan[hid]["route_any"]
            print(f"[INFO] {level_key}: heart id {hid} -> "
                  + (f"{r['steps']} langkah, arah {sorted(set(r['directions']))}" if r else "TIDAK TERCAPAI"))
        print(f"[INFO] {level_key}: heart di peta {self.hearts_on_map}, dimunculkan {self.hearts_available} "
              f"(id {self.heart_ids_used}), target {self.hearts_to_collect}")

        for obj in self.map.tmxdata.objects:
            ox = obj.x * self.map.SCALE
            oy = obj.y * self.map.SCALE

            if obj.name in OBSTACLE_NAMES:
                tile_img = self.map.tmxdata.get_tile_image_by_gid(obj.gid)
                if tile_img:
                    tile_img = tile_img.convert_alpha()
                    tile_img.set_colorkey((0, 0, 0))
                    scaled = pygame.transform.scale(
                        tile_img,
                        (self.map.tmxdata.tilewidth * self.map.SCALE,
                         self.map.tmxdata.tileheight * self.map.SCALE)
                    )
                    Tile((ox, oy), [self.visible_sprites, self.obstacle_sprites], obj.name, scaled)

        if self.hearts_available < self.hearts_to_collect:
            print(f"[PERINGATAN] {map_file}: hanya {self.hearts_available} heart di peta, "
                  f"target {self.hearts_to_collect}. Level tidak bisa completed.")

        # --- Buat player ---
        self.player = Player(
            pos=spawn_pos,
            groups=[self.visible_sprites],
            obstacle_sprites=self.obstacle_sprites,
            camera_input=self.game_camera,
            map_width=self.map.width,
            map_height=self.map.height,
            allow_keyboard=allow_keyboard,
        )
        self.camera.update(self.player)

    # ------------------------------------------------------------------
    def set_ui(self, ui_instance):
        self.ui = ui_instance
        if self.game_camera:
            self.ui.set_camera(self.game_camera)

    def pause(self):
        if self.timer.started and not self.timer.paused and not self.finished:
            self.timer.pause(pygame.time.get_ticks())
            if self.logger:
                self.logger.pause()

    def resume(self):
        if self.timer.paused:
            self.timer.resume(pygame.time.get_ticks())
            if self.logger:
                self.logger.resume()

    def remaining_s(self):
        return max(0.0, self.time_limit_s - self.timer.elapsed_s(pygame.time.get_ticks()))

    # ------------------------------------------------------------------
    def run(self):
        """Satu frame permainan. Mengembalikan "RUNNING" atau "LEVEL_FINISHED"."""
        if self.finished:
            return "LEVEL_FINISHED"

        now = pygame.time.get_ticks()
        if not self.timer.started:
            self.timer.start(now)
            if self.game_camera:
                self.game_camera.reset_level_stats()
            if self.logger:
                self.logger.level_start(self.level_number, self.level_key)

        # --- input gestur: satu gestur terkonfirmasi = satu langkah ---
        if self.game_camera and self.player.control_with_gesture:
            self.game_camera.process()
            action = self.game_camera.consume_action()
            if action is not None:
                if self.player.execute_gesture_move(action):
                    self.gesture_steps += 1
                    sound.play("step")
                else:
                    self.blocked_steps += 1
                    sound.play("bump")
                if self.logger and self.player.last_move:
                    self.logger.step(self.player.last_move)

            waiting = self.game_camera.is_waiting_release()
            if self._was_waiting_release and not waiting:
                sound.play("release")              # gestur sudah dilepas: siap gestur berikutnya
            self._was_waiting_release = waiting

        self.screen_surface.fill("black")
        self.visible_sprites.update()
        if self.player.keyboard_moves:                 # bantuan keyboard: hitung dan catat terpisah dari gestur
            for km in self.player.keyboard_moves:
                self.keyboard_steps += 1
                sound.play("step" if km["moved"] else "bump")
                if self.logger:
                    self.logger.keyboard_step(km)
            self.player.keyboard_moves.clear()
        self.player_item_collection_logic()

        self.visible_sprites.custom_draw(self.player, map_surface=self.map_surface, map_rect=self.map.rect)

        self.draw_gesture_panel()
        if self.ui:
            self.ui.display(self.player, self.hearts_to_collect, self)

        if not self.finished and not self._time_warned and self.time_limit_s - self.timer.elapsed_s(now) <= 10:
            self._time_warned = True
            sound.play("time_warning")
        if not self.finished and self.timer.elapsed_s(now) >= self.time_limit_s:
            self.finish("time")
            sound.play("time_up")

        return "LEVEL_FINISHED" if self.finished else "RUNNING"

    def finish(self, ended_by):
        """Tutup level dan simpan hasil evaluasi performa. ended_by: target / time / operator."""
        if self.finished:
            return self.result
        self.finished = True
        now = pygame.time.get_ticks()
        stats = self.game_camera.get_level_stats() if self.game_camera else {}
        self.result = build_level_result(
            level_key=self.level_key,
            level_number=self.level_number,
            collected=self.player.inventory.get('heart', 0),
            target=self.hearts_to_collect,
            elapsed_s=self.timer.elapsed_s(now),
            time_limit_s=self.time_limit_s,
            ended_by=ended_by,
            extra={
                "paused_s": round(self.timer.paused_total_s(now), 3),
                "hearts_available_on_map": self.hearts_on_map,
                "heart_ids_used": " ".join(map(str, self.heart_ids_used)),
                "gesture_steps": self.gesture_steps,
                "blocked_steps": self.blocked_steps,
                "keyboard_steps": self.keyboard_steps,
                "confirmed_gestures": stats.get("confirmed", 0),
                "dwell_resets": stats.get("dwell_resets", 0),
                "releases": stats.get("releases", 0),
                "mean_dwell_s": stats.get("mean_dwell_s"),
            },
        )
        print(f"[HASIL] {self.result}")
        return self.result

    # ------------------------------------------------------------------
    def draw_gesture_panel(self):
        """Panduan gestur level ini di kanan bawah (gambar gestur + panah arah)."""
        dirs = [d for d in self.directions if d in self.gesture_images]
        if not dirs:
            return
        img_w, img_h, gap = 180, 90, 8
        cols = 2 if len(dirs) > 1 else 1
        rows = (len(dirs) + cols - 1) // cols
        sw, sh = self.screen_surface.get_size()
        panel = pygame.Rect(0, 0, cols * img_w + (cols + 1) * gap, rows * img_h + (rows + 1) * gap + 28)
        panel.bottomright = (sw - 16, sh - 16)
        T.panel(self.screen_surface, panel, T.PANEL, radius=12, alpha=220)
        T.text(self.screen_surface, "Panduan gestur", 16, T.MUTED, (panel.x + gap + 2, panel.y + 6))
        for i, d in enumerate(dirs):
            r, c = divmod(i, cols)
            x = panel.x + gap + c * (img_w + gap)
            y = panel.y + 28 + gap + r * (img_h + gap)
            self.screen_surface.blit(self.gesture_images[d], (x, y))

    def player_item_collection_logic(self):
        if self.player and not self.finished:
            collided_items = pygame.sprite.spritecollide(self.player, self.item_sprites, True)
            for item_sprite in collided_items:
                self.player.collect_item(item_sprite.item_type)
                if self.logger and item_sprite.item_type == 'heart':
                    self.logger.heart(self.player.inventory.get('heart', 0), self.player.rect.center)
                sound.play("heart")
                if self.player.inventory.get('heart', 0) >= self.hearts_to_collect:
                    print(f"{self.level_key} Objective Achieved!")
                    self.finish("target")
                    sound.play("level_complete")
                    break


class Collision(pygame.sprite.Sprite):
    def __init__(self, pos, size, groups):
        super().__init__(groups)
        self.image = pygame.Surface(size, pygame.SRCALPHA)  # invisible
        self.rect = self.image.get_rect(topleft=pos)
        self.hitbox = self.rect.copy()


class YSortCameraGroup(pygame.sprite.Group):
    def __init__(self, screen_surface, camera_instance):
        super().__init__()
        self.screen_surface = screen_surface
        self.half_width = self.screen_surface.get_width() // 2
        self.half_height = self.screen_surface.get_height() // 2
        self.camera = camera_instance
        self.offset = pygame.math.Vector2()

        try:
            self.floor_surf = pygame.image.load("graphics/tilemap/Background.png").convert()
        except pygame.error:
            self.floor_surf = pygame.Surface(self.screen_surface.get_size())
            self.floor_surf.fill((30, 30, 30))
        self.floor_rect = self.floor_surf.get_rect(topleft=(0, 0))

    def custom_draw(self, player, map_surface=None, map_rect=None):
        # Update kamera mengikuti player
        if self.camera:
            self.camera.update(player)

        # Gambar background
        floor_offset = pygame.math.Vector2(self.floor_rect.topleft) - self.camera.offset
        self.screen_surface.blit(self.floor_surf, floor_offset)

        # Gambar map (hanya sekali blit)
        if map_surface and map_rect:
            map_offset = pygame.math.Vector2(map_rect.topleft) - self.camera.offset
            self.screen_surface.blit(map_surface, map_offset)

        # Gambar semua sprite sesuai urutan Y
        for sprite in sorted(self.sprites(), key=lambda spr: spr.rect.centery):
            offset_pos = pygame.math.Vector2(sprite.rect.topleft) - self.camera.offset
            self.screen_surface.blit(sprite.image, offset_pos)

    def update(self, **kwargs):
        for sprite in self.sprites():
            sprite.update(**kwargs)

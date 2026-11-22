# Di player.py

import pygame
import os
from settings import *
from gesture_pipeline import GESTURE_LABELS, GESTURE_TO_DIRECTION

GLIDE_MS = 280      # lama animasi satu langkah gestur

# Arah (Tabel 3.8) -> (dx, dy, status animasi)
DIRECTION_VECTORS = {
    "atas": (0, -1, "up"),
    "bawah": (0, 1, "down"),
    "kanan": (1, 0, "right"),
    "kiri": (-1, 0, "left"),
}


# Tombol keyboard bantuan peneliti -> arah (Tabel 3.8)
KEYBOARD_KEYS = (
    ("atas", (pygame.K_UP, pygame.K_w)),
    ("bawah", (pygame.K_DOWN, pygame.K_s)),
    ("kiri", (pygame.K_LEFT, pygame.K_a)),
    ("kanan", (pygame.K_RIGHT, pygame.K_d)),
)


class Player(pygame.sprite.Sprite):
    def __init__(self, pos, groups, obstacle_sprites, camera_input=None, map_width=None, map_height=None,
                 allow_keyboard=False):
        super().__init__(groups)
        try:
            self.image = pygame.image.load('graphics/player/down_idle/idle_down.png').convert_alpha()
        except pygame.error as e:
            print(f"Error loading player image: {e}. Creating placeholder.")
            self.image = pygame.Surface((TILESIZE, TILESIZE))
            self.image.fill((0, 0, 255)) # Blue placeholder

        self.rect = self.image.get_rect(center=pos)
        self.hitbox = self.rect.inflate(0, -10)
        self.hitbox.center = self.rect.center

        # Tile-based Movement
        self.tile_size = TILESIZE
        self.move_cooldown_duration = 200  # Cooldown for keyboard movement
        self.last_move_time = 0

        self.obstacle_sprites = obstacle_sprites
        self.inventory = {'heart': 0}

        # Gesture Control Toggle
        self.control_with_gesture = True
        # Keyboard hanya untuk debugging (temuan T4: baseline tetap menerima keyboard saat mode gestur)
        self.allow_keyboard = allow_keyboard
        self.keyboard_moves = []    # langkah keyboard (bantuan peneliti) yang belum dicatat oleh Level

        # Status
        self.status = 'down_idle'

        # Animation
        self.frame_index = 0
        self.animation_speed = 0.15

        # Animations dictionary
        self.animations = {
            'up': self.load_images('graphics/player/up'),
            'down': self.load_images('graphics/player/down'),
            'left': self.load_images('graphics/player/left'),
            'right': self.load_images('graphics/player/right'),
            'up_idle': [pygame.image.load('graphics/player/up_idle/idle_up.png').convert_alpha()],
            'down_idle': [pygame.image.load('graphics/player/down_idle/idle_down.png').convert_alpha()],
            'left_idle': [pygame.image.load('graphics/player/left_idle/idle_left.png').convert_alpha()],
            'right_idle': [pygame.image.load('graphics/player/right_idle/idle_right.png').convert_alpha()]
        }

        self.direction = pygame.math.Vector2()
        self.speed = 2
        self.target_pos = None
        self.moving = False

        self.map_width = map_width
        self.map_height = map_height

        # Jejak langkah gestur untuk log sesi (tahap B)
        self.last_move = None
        # Animasi langkah gestur (baseline memindahkan karakter seketika -> terlihat patah-patah)
        self._glide = None          # (start_center, target_center, start_ms)

    def input(self):
        if self.control_with_gesture and not self.allow_keyboard:
            return
        keys = pygame.key.get_pressed()
        if self.moving:
            return  # jangan ambil input kalau sedang bergerak ke target

        if self.control_with_gesture:
            # Mode gestur + bantuan keyboard: langkah satu tile dengan mekanisme yang sama dengan gestur
            if pygame.time.get_ticks() - self.last_move_time < self.move_cooldown_duration:
                return
            for direction, key_codes in KEYBOARD_KEYS:
                if any(keys[k] for k in key_codes):
                    self.keyboard_move(direction)
                    break
            return

        if keys[pygame.K_UP] or keys[pygame.K_w]:
            self.direction = pygame.math.Vector2(0, -1)
            self.status = 'up'
            self.start_tile_move()

        elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
            self.direction = pygame.math.Vector2(0, 1)
            self.status = 'down'
            self.start_tile_move()

        elif keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.direction = pygame.math.Vector2(-1, 0)
            self.status = 'left'
            self.start_tile_move()

        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.direction = pygame.math.Vector2(1, 0)
            self.status = 'right'
            self.start_tile_move()

    def keyboard_move(self, direction):
        """Satu langkah keyboard (bantuan peneliti). Dicatat di self.keyboard_moves untuk dilog Level."""
        dx, dy, status = DIRECTION_VECTORS[direction]
        self.finish_glide()
        self.status = status
        moved = self.move_tile(dx, dy)
        target = self._glide[1] if self._glide else self.rect.center
        self.last_move_time = pygame.time.get_ticks()
        self.keyboard_moves.append({"direction": direction, "moved": moved,
                                    "pos": (int(target[0]), int(target[1]))})
        return moved

    def start_tile_move(self):
        self.moving = True
        self.target_pos = (
            self.rect.centerx + self.direction.x * self.tile_size,
            self.rect.centery + self.direction.y * self.tile_size
        )

    def smooth_move(self):
        """Gerak keyboard (debug). Langkah gestur memakai glide()."""
        if not self.moving or self._glide is not None or self.target_pos is None:
            return

        move_x = self.direction.x * self.speed
        move_y = self.direction.y * self.speed

        distance_x = self.target_pos[0] - self.rect.centerx
        distance_y = self.target_pos[1] - self.rect.centery

        # Snap jika lewat target
        if abs(move_x) > abs(distance_x):
            move_x = distance_x
        if abs(move_y) > abs(distance_y):
            move_y = distance_y

        self.rect.centerx += move_x
        self.rect.centery += move_y

        # --- Batas map ---
        if self.rect.left < 0:
            self.rect.left = 0
        if self.rect.right > self.map_width:
            self.rect.right = self.map_width
        if self.rect.top < 0:
            self.rect.top = 0
        if self.rect.bottom > self.map_height:
            self.rect.bottom = self.map_height

        self.hitbox.center = self.rect.center

        # stop move kalau sudah sampai tile atau sudah mentok batas
        if (self.rect.center == self.target_pos or
            self.rect.left == 0 or
            self.rect.right == self.map_width or
            self.rect.top == 0 or
            self.rect.bottom == self.map_height):
            self.moving = False

    def get_status(self):
        # buang "_idle" dulu
        base = self.status.replace("_idle", "")

        # saat bergerak -> animasi jalan
        if self.moving:
            new_status = base
        else:
            # idle mengarah ke arah terakhir
            new_status = base + "_idle"

        # reset frame saat berubah status
        if new_status != self.status:
            self.frame_index = 0

        self.status = new_status

    def execute_gesture_move(self, action_label):
        """
        Satu gestur terkonfirmasi = satu langkah satu tile.
        action_label: indeks kelas model (0 palm, 1 fist, 2 grabbing, 3 thumb_index).
        Arah mengikuti Tabel 3.8 (palm atas, fist bawah, grabbing kanan, thumb_index kiri).
        Mengembalikan True bila karakter berpindah, False bila terhalang.
        """
        if not self.control_with_gesture:
            return False
        try:
            gesture = GESTURE_LABELS[int(action_label)]
        except (IndexError, TypeError, ValueError):
            print(f"[WARN] Label gestur tidak dikenal: {action_label}")
            return False

        direction = GESTURE_TO_DIRECTION[gesture]
        dx, dy, status = DIRECTION_VECTORS[direction]
        self.finish_glide()                     # langkah sebelumnya selesai dulu
        self.status = status
        moved = self.move_tile(dx, dy)
        target = self._glide[1] if self._glide else self.rect.center
        self.last_move = {"gesture": gesture, "direction": direction, "moved": moved,
                          "pos": (int(target[0]), int(target[1]))}
        return moved

    def move_tile(self, dx_tile, dy_tile):
        """Moves the player by a number of tiles, checking for collisions first."""
        target_center_x = self.rect.centerx + dx_tile * self.tile_size
        target_center_y = self.rect.centery + dy_tile * self.tile_size

        # Jangan keluar peta (baseline tidak membatasi langkah gestur)
        if self.map_width is not None and self.map_height is not None:
            if not (0 <= target_center_x < self.map_width and 0 <= target_center_y < self.map_height):
                return False

        future_hitbox = self.hitbox.copy()
        future_hitbox.center = (target_center_x, target_center_y)

        if not self.check_obstacle_collision(future_hitbox):
            # mulai animasi; hitbox langsung di tujuan agar cek tabrakan berikutnya benar
            self._glide = (self.rect.center, (target_center_x, target_center_y), pygame.time.get_ticks())
            self.hitbox.center = (target_center_x, target_center_y)
            self.moving = True
            return True
        return False

    def finish_glide(self):
        if self._glide:
            self.rect.center = self._glide[1]
            self.hitbox.center = self.rect.center
            self._glide = None
            self.moving = False

    def glide(self):
        """Gerak halus satu petak dalam GLIDE_MS (berbasis waktu, tidak bergantung FPS)."""
        if not self._glide:
            return
        (x0, y0), (x1, y1), t0 = self._glide
        f = min(1.0, (pygame.time.get_ticks() - t0) / GLIDE_MS)
        f = 1 - (1 - f) ** 2                    # ease-out
        self.rect.center = (round(x0 + (x1 - x0) * f), round(y0 + (y1 - y0) * f))
        if f >= 1.0:
            self.finish_glide()

    def check_obstacle_collision(self, future_hitbox):
        for sprite in self.obstacle_sprites:
            if hasattr(sprite, 'hitbox') and sprite.hitbox.colliderect(future_hitbox):
                return True
        return False

    def collect_item(self, item_name):
        self.inventory.setdefault(item_name, 0)
        self.inventory[item_name] += 1
        print(f"Player collected {item_name}. Inventory: {self.inventory}")

    def animate(self):
        animation = self.animations[self.status]

        # Loop frame index
        self.frame_index += self.animation_speed
        if self.frame_index >= len(animation):
            self.frame_index = 0

        old_center = self.rect.center
        self.image = animation[int(self.frame_index)]
        self.rect = self.image.get_rect(center=old_center)

    def update(self, **kwargs):
        self.input()
        self.smooth_move()
        self.glide()
        self.get_status()
        self.animate()

    def load_images(self, path):
        images = []
        for img_name in sorted(os.listdir(path)):
            if img_name.endswith('.png'):
                img = pygame.image.load(f"{path}/{img_name}").convert_alpha()
                images.append(img)
        return images

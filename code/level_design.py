"""
level_design.py
===============
Analisis rute pada peta level (murni Python, tanpa pygame) untuk memastikan
rancangan level sesuai Tabel 3.9 proposal:

  - heart yang dimunculkan = target heart level (Ht),
  - heart dapat dicapai dengan langkah satu petak dari posisi awal karakter,
  - pada Level 1-2 heart dapat dicapai HANYA dengan arah yang diajarkan level itu
    (Level 1: atas/bawah, Level 2: kiri/kanan).

Model gerak sama dengan Player.move_tile: langkah 64 px, hitbox pemain 64x54,
hitbox rintangan sesuai Tile, pemain tidak boleh keluar peta; heart terambil bila
rect pemain (64x64) bersinggungan dengan rect heart (64x64).
"""

from collections import deque

STEP = 64
PLAYER_SIZE = (64, 64)
PLAYER_HITBOX = (64, 54)
ITEM_SIZE = (64, 64)
DIRS = {"atas": (0, -1), "bawah": (0, 1), "kiri": (-1, 0), "kanan": (1, 0)}


def _rect_center(cx, cy, w, h):
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class RouteMap:
    def __init__(self, map_w, map_h, obstacle_rects):
        """obstacle_rects: [(x0, y0, x1, y1)] hitbox rintangan dalam piksel game."""
        self.map_w, self.map_h = map_w, map_h
        self.obstacles = list(obstacle_rects)

    @classmethod
    def from_objects(cls, objects, map_w, map_h, scale, obstacle_names, hitbox_offset):
        rects = []
        for o in objects:
            if o.name in obstacle_names:
                x0, y0 = o.x * scale, o.y * scale
                off = hitbox_offset.get(o.name, 0)
                rects.append((x0, y0 - off / 2, x0 + 64, y0 + 64 + off / 2))   # Rect.inflate(0, off)
        return cls(map_w, map_h, rects)

    def can_stand(self, cx, cy):
        if not (0 <= cx < self.map_w and 0 <= cy < self.map_h):
            return False
        hb = _rect_center(cx, cy, *PLAYER_HITBOX)
        return not any(_overlap(hb, r) for r in self.obstacles)

    def route(self, start, goal, allowed=None, max_steps=400):
        """
        Rute terpendek dari start (pusat pemain) sampai menyentuh heart di goal (pusat heart).
        Mengembalikan {"steps", "directions" (urutan arah), "turns"} atau None bila tidak tercapai.
        """
        allowed = list(allowed or DIRS)
        goal_rect = _rect_center(goal[0], goal[1], *ITEM_SIZE)

        def touches(p):
            return _overlap(_rect_center(p[0], p[1], *PLAYER_SIZE), goal_rect)

        if touches(start):
            return {"steps": 0, "directions": [], "turns": 0}
        prev = {start: None}
        q = deque([start])
        while q:
            p = q.popleft()
            for d in allowed:
                dx, dy = DIRS[d]
                n = (p[0] + dx * STEP, p[1] + dy * STEP)
                if n in prev or not self.can_stand(*n):
                    continue
                prev[n] = (p, d)
                if touches(n):
                    dirs = []
                    cur = n
                    while prev[cur] is not None:
                        cur, d2 = prev[cur]
                        dirs.append(d2)
                    dirs.reverse()
                    turns = sum(1 for a, b in zip(dirs, dirs[1:]) if a != b)
                    return {"steps": len(dirs), "directions": dirs, "turns": turns}
                if len(prev) > 20000:
                    return None
                q.append(n)
        return None


def plan_hearts(route_map, spawn, hearts, target, level_dirs, heart_ids=None):
    """
    hearts: [(id, (cx, cy))] pusat heart dalam piksel game.
    Memilih heart yang dimunculkan:
      - heart_ids diberikan -> dipakai apa adanya;
      - selain itu: heart yang tercapai dengan arah level (level_dirs), urut id;
        bila kurang dari target, ditambah heart yang tercapai dengan empat arah.
    Mengembalikan (chosen_ids, info) dengan info per heart.
    """
    info = {}
    for hid, pos in hearts:
        info[hid] = {"pos": pos,
                     "route_level_dirs": route_map.route(spawn, pos, level_dirs),
                     "route_any": route_map.route(spawn, pos, None)}
    if heart_ids:
        chosen = [h for h, _ in hearts if h in set(heart_ids)]
    else:
        by_id = sorted(h for h, _ in hearts)
        chosen = [h for h in by_id if info[h]["route_level_dirs"]][:target]
        if len(chosen) < target:
            chosen += [h for h in by_id if h not in chosen and info[h]["route_any"]][:target - len(chosen)]
        if len(chosen) < target:
            chosen += [h for h in by_id if h not in chosen][:target - len(chosen)]
    return chosen, info

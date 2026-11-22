r"""
check_levels.py
===============
Cek setiap peta terhadap Tabel 3.9 dan 3.10 tanpa membuka game:
  - jumlah heart di peta vs target, heart yang akan dimunculkan (sama dengan game),
  - rute dari posisi awal ke setiap heart (jumlah langkah, arah yang dibutuhkan),
  - apakah heart Level 1-2 dapat dicapai hanya dengan arah level itu,
  - perkiraan waktu minimum (langkah x (dwell + release)) dibanding batas waktu.

Jalankan dari folder akar proyek:
    python code\check_levels.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level_design import RouteMap, plan_hearts  # noqa: E402
from settings import CONTROL_CONFIG, HITBOX_OFFSET, LEVELS, LEVEL_ORDER  # noqa: E402

SCALE = 4
OBSTACLE_NAMES = ["obs", "0", "01", "02", "03", "04", "05", "06", "07", "08",
                  "09", "10", "11", "12", "14", "15", "17", "18",
                  "grass_1", "grass_2", "grass_3", "health"]     # sama dengan level/level.py


def analyse(key):
    import pytmx
    cfg = LEVELS[key]
    tmx = pytmx.TiledMap(cfg["map"])                     # tanpa memuat gambar
    objs = list(tmx.objects)
    map_w, map_h = tmx.width * tmx.tilewidth * SCALE, tmx.height * tmx.tileheight * SCALE
    spawn = next(((o.x, o.y) for o in objs if o.name == "Player"),
                 (tmx.width * tmx.tilewidth // 2, tmx.height * tmx.tileheight // 2))
    spawn = (spawn[0] * SCALE, spawn[1] * SCALE)
    rmap = RouteMap.from_objects(objs, map_w, map_h, SCALE, OBSTACLE_NAMES, HITBOX_OFFSET)
    if cfg.get("heart_offsets"):
        vec = {"atas": (0, -1), "bawah": (0, 1), "kiri": (-1, 0), "kanan": (1, 0)}
        hearts = [(f"{d}{n}", (spawn[0] + vec[d][0] * n * 64, spawn[1] + vec[d][1] * n * 64))
                  for d, n in cfg["heart_offsets"]]
        ids = [h for h, _ in hearts]
    else:
        hearts = [(o.id, (o.x * SCALE, o.y * SCALE)) for o in objs if o.name == "heart"]
        ids = cfg.get("heart_ids")
    chosen, info = plan_hearts(rmap, spawn, hearts, cfg["hearts"], cfg["directions"], ids)
    return cfg, objs, chosen, info


def main():
    ok = True
    per_step = CONTROL_CONFIG["dwell_time_s"] + CONTROL_CONFIG["release_time_s"]
    for key in LEVEL_ORDER:
        cfg = LEVELS[key]
        print(f"\n{key}  ({cfg['map']})  target {cfg['hearts']} heart, {cfg['time_limit_s'] // 60} menit, "
              f"arah level {cfg['directions']}")
        if not os.path.exists(cfg["map"]):
            print("   FILE PETA TIDAK ADA")
            ok = False
            continue
        cfg, objs, chosen, info = analyse(key)
        n_player = sum(1 for o in objs if o.name == "Player")
        print(f"   heart di peta: {len(info)}  |  dimunculkan: {chosen}"
              + ("" if n_player else "  |  tanpa objek Player: mulai di tengah peta"))
        if len(chosen) < cfg["hearts"]:
            print("   MASALAH: heart di peta kurang dari target")
            ok = False
        total = 0
        for hid in sorted(info, key=str):
            r_lvl, r_any = info[hid]["route_level_dirs"], info[hid]["route_any"]
            r = r_lvl or r_any
            mark = "*" if hid in chosen else " "
            if r is None:
                print(f"  {mark} heart {hid}: TIDAK TERCAPAI dari posisi awal")
                if hid in chosen:
                    ok = False
                continue
            need = sorted(set(r["directions"]))
            print(f"  {mark} heart {hid}: {r['steps']} langkah, {r['turns']} belokan, arah {need}"
                  + ("" if r_lvl else "  (butuh arah di luar arah level)"))
            if hid in chosen:
                total += r["steps"]
                if cfg["number"] in (1, 2) and not r_lvl:
                    print("     MASALAH: Level 1-2 harus dapat dicapai dengan arah level saja")
                    ok = False
        est = total * per_step
        print(f"   perkiraan waktu minimum (jarak lurus dari awal, tanpa kesalahan): {est:.0f} s "
              f"dari batas {cfg['time_limit_s']} s")
    print("\nSemua peta sesuai." if ok else "\nAda peta yang perlu diperbaiki (lihat MASALAH).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

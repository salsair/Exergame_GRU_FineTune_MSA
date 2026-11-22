"""Uji analisis rute peta (code/level_design.py)."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code"))
from level_design import RouteMap, plan_hearts  # noqa: E402


def obj(id, name, x, y):
    return types.SimpleNamespace(id=id, name=name, x=x, y=y)


class TestRoute(unittest.TestCase):
    def setUp(self):
        # peta 10x10 tile (640x640 px game); dinding vertikal di kolom 5 baris 0-7
        walls = [obj(100 + r, "obs", 5 * 16, r * 16) for r in range(8)]
        self.objs = walls
        self.rmap = RouteMap.from_objects(walls, 640, 640, 4, ["obs"], {})
        self.spawn = (2 * 64 + 32, 2 * 64 + 32)

    def test_straight_route(self):
        r = self.rmap.route(self.spawn, (2 * 64 + 32, 7 * 64 + 32), ["atas", "bawah"])
        self.assertEqual((r["steps"], set(r["directions"]), r["turns"]), (5, {"bawah"}, 0))

    def test_wall_blocks_and_detour(self):
        goal = (8 * 64 + 32, 2 * 64 + 32)
        self.assertIsNone(self.rmap.route(self.spawn, goal, ["kiri", "kanan"]))
        r = self.rmap.route(self.spawn, goal)
        self.assertGreater(r["steps"], 6)
        self.assertTrue({"bawah", "kanan", "atas"} <= set(r["directions"]))

    def test_plan_prefers_level_directions(self):
        hearts = [(1, (8 * 64 + 32, 2 * 64 + 32)), (2, (2 * 64 + 32, 6 * 64 + 32))]
        chosen, info = plan_hearts(self.rmap, self.spawn, hearts, 1, ["atas", "bawah"])
        self.assertEqual(chosen, [2])
        chosen, _ = plan_hearts(self.rmap, self.spawn, hearts, 2, ["atas", "bawah"])
        self.assertEqual(sorted(chosen), [1, 2])
        chosen, _ = plan_hearts(self.rmap, self.spawn, hearts, 1, ["atas", "bawah"], heart_ids=[1])
        self.assertEqual(chosen, [1])


if __name__ == "__main__":
    unittest.main()

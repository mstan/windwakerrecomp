# SPDX-License-Identifier: MIT
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from annotations import Index
from game_state import layout, observe


class GameObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.offsets = layout()

    def setUp(self):
        self.ram = bytearray(0x20000)
        self.base = 0x80000000
        self.player = 0x8001E000
        self.index = Index({"modules": [{"id": 0, "symbols": [
            {"name": "g_dComIfG_gameInfo", "kind": "object", "start": self.base, "size": 0x1D1C8}]}]})
        o = self.offsets
        stage = o["play"] + o["current_stage"]
        self.ram[stage:stage+8] = b"LinkRM\0\0"
        struct.pack_into(">hbb", self.ram, stage + 8, 0, 0, -1)
        self.pointer_offset = o["play"] + o["player"]
        self.current = self.player - self.base + o["actor_current"]

    def read(self, address, size):
        offset = address - self.base
        return bytes(self.ram[offset:offset+size])

    def test_null_player_is_an_observation_not_a_gameplay_pass(self):
        result = observe(self.index, self.offsets, self.read)
        self.assertEqual(result["stage"], "LinkRM")
        self.assertEqual(result["layer"], -1)
        self.assertIsNone(result["player"])
        self.assertNotIn("gameplay_pass", result)

    def test_position_changes_come_from_actual_read_bytes_without_writes(self):
        struct.pack_into(">I", self.ram, self.pointer_offset, self.player)
        struct.pack_into(">fffhhhbb", self.ram, self.current, 10, -20, 30, 0, -100, 0, 2, 0)
        before = bytes(self.ram)
        first = observe(self.index, self.offsets, self.read)
        self.assertEqual(tuple(first["player"]["position"]), (10, -20, 30))
        self.assertEqual(bytes(self.ram), before)
        struct.pack_into(">f", self.ram, self.current, 12)
        second = observe(self.index, self.offsets, self.read)
        self.assertEqual(second["player"]["position"][0] - first["player"]["position"][0], 2)

    def test_invalid_pointer_and_nonfinite_position_rejected(self):
        struct.pack_into(">I", self.ram, self.pointer_offset, 0xCC000000)
        with self.assertRaisesRegex(ValueError, "pointer"):
            observe(self.index, self.offsets, self.read)
        struct.pack_into(">I", self.ram, self.pointer_offset, self.player)
        struct.pack_into(">f", self.ram, self.current, float("nan"))
        with self.assertRaisesRegex(ValueError, "finite"):
            observe(self.index, self.offsets, self.read)

    def test_member_reads_stay_in_verified_global_extent(self):
        self.index.modules[0]["symbols"][0]["size"] = 4
        with self.assertRaisesRegex(ValueError, "extent"):
            observe(self.index, self.offsets, self.read)


if __name__ == "__main__":
    unittest.main()

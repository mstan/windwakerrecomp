# SPDX-License-Identifier: MIT
"""Read-only title observations from pinned decomp symbols/member annotations."""
from __future__ import annotations
import hashlib
import math
from pathlib import Path
import re
import struct

from annotations import PROFILE, ROOT, checked_checkout


def layout(decomp: Path = ROOT / "third_party/tww"):
    checked_checkout(decomp, PROFILE["annotation_commit"])
    paths = {"game": "include/d/d_com_inf_game.h", "actor": "include/f_op/f_op_actor.h",
             "stage": "include/d/d_stage.h", "counter": "include/SSystem/SComponent/c_counter.h",
             "counter_update": "src/SSystem/SComponent/c_counter.cpp",
             "game_loop": "src/f_ap/f_ap_game.cpp", "main_loop": "src/m_Do/m_Do_main.cpp"}
    headers = {key: (decomp / path).read_text(encoding="utf-8") for key, path in paths.items()}
    def member(text, name):
        matches = re.findall(r"/\*\s*(0x[\dA-Fa-f]+)\s*\*/[^\r\n]*\b" + re.escape(name) + r"\s*[;\[]", text)
        if len(matches) != 1:
            raise ValueError(f"Ambiguous/missing decomp member annotation: {name}")
        return int(matches[0], 16)
    player = re.findall(r"/\*\s*(0x[\dA-Fa-f]+)\s*\*/\s*struct\s*\{[^}]+\}\s*mPlayerInfo\[1\];", headers["game"])
    if len(player) != 1:
        raise ValueError("Missing player-info layout annotation")
    actor_place = headers["actor"].split("struct actor_place {", 1)[1].split("};", 1)[0]
    start_stage = headers["stage"].split("class dStage_startStage_c {", 1)[1].split("};", 1)[0]
    return {"game_symbol": "g_dComIfG_gameInfo", "play": member(headers["game"], "play"),
            "current_stage": member(headers["game"], "mCurStage"), "player": int(player[0], 16),
            "actor_current": member(headers["actor"], "current"),
            "position": member(actor_place, "pos"), "angle": member(actor_place, "angle"),
            "actor_room": member(actor_place, "roomNo"),
            "stage_name": member(start_stage, "mName"), "stage_point": member(start_stage, "mPoint"),
            "stage_room": member(start_stage, "mRoomNo"), "stage_layer": member(start_stage, "mLayer"),
            "counter0": member(headers["counter"], "mCounter0"),
            "provenance": {"commit": PROFILE["annotation_commit"],
                "sources_sha256": {paths[k]: hashlib.sha256((decomp / paths[k]).read_bytes()).hexdigest() for k in paths},
                "basis": "decomp member-offset annotations; observed values are not a gameplay pass"}}


def counter_addresses(index, offsets):
    symbols = index.modules[0]["symbols"]
    counter = [s for s in symbols if s["name"] == "g_Counter" and s["kind"] == "object"
               and s["size"] >= offsets["counter0"] + 4
               and s["source_units"] == ["SSystem/SComponent/c_counter.cpp"]]
    main = [s for s in symbols if re.fullmatch(r"frame\$\d+", s["name"]) and s["kind"] == "object"
            and s["size"] == 4 and s["source_units"] == ["m_Do/m_Do_main.cpp"]]
    if len(counter) != 1 or len(main) != 1:
        raise ValueError("Missing unique annotated game-loop counters")
    return {"framework_frames": counter[0]["start"] + offsets["counter0"], "main_loops": main[0]["start"]}


def counters(addresses, read_memory):
    result = {}
    for name, address in addresses.items():
        value = read_memory(address, 4)
        if len(value) != 4:
            raise ValueError("Truncated game-loop counter")
        result[name] = int.from_bytes(value, "big")
    return result


def observe(index, offsets, read_memory):
    symbols = [s for s in index.modules[0]["symbols"] if s["name"] == offsets["game_symbol"] and s["kind"] == "object"]
    if len(symbols) != 1:
        raise ValueError("Missing unique verified game-state symbol")
    symbol = symbols[0]
    def member(offset, size):
        if offset < 0 or offset + size > symbol["size"]:
            raise ValueError("Member outside verified global extent")
        return read_memory(symbol["start"] + offset, size)
    play = offsets["play"]
    stage = play + offsets["current_stage"]
    name = member(stage + offsets["stage_name"], 8).split(b"\0", 1)[0]
    if not re.fullmatch(rb"[A-Za-z0-9_]*", name):
        raise ValueError("Stage name is not initialized/sane")
    result = {"global_symbol": offsets["game_symbol"], "global_address": f"0x{symbol['start']:08X}",
              "stage": name.decode("ascii") or None,
              "point": int.from_bytes(member(stage + offsets["stage_point"], 2), "big", signed=True),
              "room": int.from_bytes(member(stage + offsets["stage_room"], 1), "big", signed=True),
              "layer": int.from_bytes(member(stage + offsets["stage_layer"], 1), "big", signed=True),
              "player": None}
    pointer = int.from_bytes(member(play + offsets["player"], 4), "big")
    if pointer:
        if pointer % 4 or not 0x80000000 <= pointer <= 0x81800000 - offsets["actor_current"] - 20:
            raise ValueError("Player pointer is not a valid MEM1 actor")
        current = pointer + offsets["actor_current"]
        position = struct.unpack(">fff", read_memory(current + offsets["position"], 12))
        if not all(math.isfinite(v) and abs(v) < 1e9 for v in position):
            raise ValueError("Player position is not finite/sane")
        result["player"] = {"address": f"0x{pointer:08X}", "position": position,
                            "angle": struct.unpack(">hhh", read_memory(current + offsets["angle"], 6)),
                            "room": int.from_bytes(read_memory(current + offsets["actor_room"], 1), "big", signed=True)}
    return result

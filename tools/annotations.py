# SPDX-License-Identifier: MIT
"""Import verified decomp structure; never copy guest bytes or promote code."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads((ROOT / "title.json").read_text())


def checked_checkout(path: Path, expected: str) -> str:
    actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(["git", "-C", str(path), "status", "--porcelain", "--untracked-files=normal"], text=True)
    if actual != expected or dirty:
        raise ValueError(f"Expected clean pinned checkout {expected}: {path} ({actual})")
    return actual


def source_path(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Invalid annotation source path: {relative}")
    return path


def splits(text: str):
    sections, units = [], []
    unit = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line or line == "Sections:":
            continue
        if not raw[:1].isspace() and ":" in line:
            unit, attributes = line.split(":", 1)
            if attributes.strip() and not re.fullmatch(r"comment:\d+", attributes.strip()):
                raise ValueError(f"Unsupported source-unit attributes at split line {number}")
            continue
        fields = line.split()
        attributes = dict(item.split(":", 1) for item in fields[1:])
        if "type" in attributes:
            if unit is not None or fields[0] in [s["name"] for s in sections]:
                raise ValueError(f"Duplicate/misplaced section at split line {number}")
            if attributes["type"] not in ("code", "rodata", "data", "bss"):
                raise ValueError(f"Unknown section type at split line {number}")
            sections.append({"name": fields[0], "kind": attributes["type"],
                             "alignment": int(attributes.get("align", "1"), 0)})
        else:
            if unit is None or set(attributes) - {"start", "end", "align", "common", "skip", "rename"}:
                raise ValueError(f"Unsupported split at line {number}: {line}")
            units.append({"source": unit, "section": fields[0],
                          "start": int(attributes["start"], 0), "end": int(attributes["end"], 0)})
    return sections, units


def symbols(text: str):
    result = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"(.+?) = (\S+):(0x[\da-fA-F]+);\s*//\s*(.*)", line)
        if not match:
            raise ValueError(f"Unsupported symbol at line {number}")
        name, section, address, attributes = match.groups()
        tokens = attributes.split()
        flags = [t for t in tokens if ":" not in t]
        if set(flags) - {"hidden", "stripped", "noreloc"}:
            raise ValueError(f"Unknown symbol flags at line {number}")
        attributes = dict(item.split(":", 1) for item in tokens if ":" in item)
        if set(attributes) - {"type", "size", "scope", "align", "data"}:
            raise ValueError(f"Unsupported symbol attributes at line {number}")
        if attributes["type"] not in ("function", "object", "label"):
            raise ValueError(f"Unknown symbol type at line {number}")
        result.append({"name": name, "section": section, "start": int(address, 0),
                       "size": int(attributes["size"], 0) if "size" in attributes else None,
                       "kind": attributes["type"], "scope": attributes["scope"], "flags": flags,
                       "alignment": int(attributes.get("align", "1"), 0),
                       "data_kind": attributes.get("data")})
    return result


def word(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def dol_sections(data: bytes, declared: list, units: list):
    if len(data) < 0x100:
        raise ValueError("Truncated DOL")
    physical = []
    for i in range(18):
        offset, start, size = (word(data, base + 4 * i) for base in (0, 0x48, 0x90))
        if size:
            if offset < 0x100 or offset + size > len(data):
                raise ValueError("Invalid DOL file extent")
            physical.append({"index": i, "start": start, "size": size, "file_offset": offset,
                             "executable": i < 7})
    bss_start, bss_size = word(data, 0xD8), word(data, 0xDC)
    # BSS is an envelope: small-data initialized sections can occupy holes in it.
    physical.append({"index": "bss", "start": bss_start, "size": bss_size, "file_offset": None,
                     "executable": False})
    result = []
    for section in declared:
        spans = [u for u in units if u["section"] == section["name"] and u["end"] > u["start"]]
        if not spans:
            raise ValueError(f"No structural extent for DOL section {section['name']}")
        start, end = min(u["start"] for u in spans), max(u["end"] for u in spans)
        candidates = [p for p in physical if p["start"] <= start and end <= p["start"] + p["size"]
                      and ((p["index"] == "bss") == (section["kind"] == "bss"))]
        if len(candidates) != 1 or candidates[0]["executable"] != (section["kind"] == "code"):
            raise ValueError(f"Ambiguous/incompatible DOL section {section['name']}")
        p = candidates[0]
        # Non-BSS sections correspond to full original DOL sections, including padding.
        result.append({**section, "index": p["index"], "start": start if p["index"] == "bss" else p["start"],
                       "size": end - start if p["index"] == "bss" else p["size"],
                       "file_offset": p["file_offset"]})
    return result


def rel_sections(data: bytes, declared: list):
    if len(data) < 0x40 or not 1 <= word(data, 0x1C) <= 3:
        raise ValueError("Invalid REL header")
    count, table = word(data, 0xC), word(data, 0x10)
    if not 1 <= count <= 64 or table < 0x40 or table + count * 8 > len(data):
        raise ValueError("Invalid REL section table")
    # Original MW section order is specified by the DTK splits. Section zero is
    # null; trailing empty section headers have no named address space.
    headers = [(word(data, table + i * 8), word(data, table + i * 8 + 4)) for i in range(count)]
    if headers[0] != (0, 0) or count <= len(declared) or any(a or b for a, b in headers[len(declared)+1:]):
        raise ValueError("REL layout does not match declared section order")
    result = []
    for index, section in enumerate(declared, 1):
        offset, size = headers[index]
        if bool(offset & 1) != (section["kind"] == "code") or offset & 2:
            raise ValueError(f"REL section flags disagree: {section['name']}")
        offset &= ~3
        if section["kind"] == "bss":
            if offset or size != word(data, 0x20):
                raise ValueError("Invalid REL BSS extent")
        elif not offset or offset + size > len(data):
            raise ValueError("Invalid REL file extent")
        result.append({**section, "index": index, "start": 0, "size": size,
                       "file_offset": offset if offset else None})
    return result


def validate_metadata(sections, entries, units):
    by_name = {s["name"]: s for s in sections}
    for u in units:
        s = by_name[u["section"]]
        if not s["start"] <= u["start"] <= u["end"] <= s["start"] + s["size"]:
            raise ValueError(f"Source split outside original section: {u}")
    units_by_section = {name: [u for u in units if u["section"] == name] for name in by_name}
    for entry in entries:
        s = by_name[entry["section"]]
        size = entry["size"] or 0
        if not s["start"] <= entry["start"] <= entry["start"] + size <= s["start"] + s["size"]:
            raise ValueError(f"Symbol outside original section: {entry}")
        if entry["kind"] == "function" and (s["kind"] != "code" or entry["start"] % 4 or size % 4):
            raise ValueError(f"Invalid function extent: {entry}")
        entry["source_units"] = sorted({u["source"] for u in units_by_section[entry["section"]]
                                         if u["start"] <= entry["start"] < u["end"]})


def ingest(decomp: Path, dol: Path, files: Path, collect_rels):
    commit = checked_checkout(decomp, PROFILE["annotation_commit"])
    config_path = source_path(decomp, PROFILE["annotation_config"])
    config = yaml.safe_load(config_path.read_text())
    original = collect_rels(files)
    folded = {name.casefold(): (name, data) for name, data in original.items()}
    if len(folded) != len(original) or len(config["modules"]) != len(original):
        raise ValueError("Ambiguous/incomplete REL catalog")
    modules, source_hashes, used = [], {}, set()
    for record in [config, *config["modules"]]:
        is_dol = record is config
        if is_dol:
            name, data = "main.dol", dol.read_bytes()
        else:
            name, data = folded[record["object"].rsplit("/", 1)[-1].casefold()]
        actual = hashlib.sha1(data).hexdigest()
        if actual != record["hash"]:
            raise ValueError(f"Decomp binary identity mismatch: {name}: {actual}")
        if is_dol and hashlib.sha256(data).hexdigest() != PROFILE["dol_sha256"]:
            raise ValueError("Unsupported title DOL")
        metadata = {}
        for kind in ("symbols", "splits"):
            path = source_path(decomp, record[kind])
            blob = path.read_bytes()
            source_hashes[record[kind]] = hashlib.sha256(blob).hexdigest()
            metadata[kind] = blob.decode("utf-8")
        declared, units = splits(metadata["splits"])
        sections = dol_sections(data, declared, units) if is_dol else rel_sections(data, declared)
        entries = symbols(metadata["symbols"])
        validate_metadata(sections, entries, units)
        module_id = 0 if is_dol else word(data, 0)
        if module_id in used:
            raise ValueError(f"Duplicate module identity {module_id}")
        used.add(module_id)
        modules.append({"name": name, "id": module_id, "binary_sha1": actual,
                        "binary_sha256": hashlib.sha256(data).hexdigest(),
                        "coordinates": "absolute" if is_dol else "section-relative",
                        "sections": sections, "symbols": entries, "source_splits": units})
    return {"schema": 1, "disc_id": PROFILE["disc_id"], "revision": PROFILE["revision"],
            "provenance": {"repository": "https://github.com/zeldaret/tww", "commit": commit,
                           "license": "CC0-1.0", "config": PROFILE["annotation_config"],
                           "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
                           "metadata_sha256": source_hashes},
            "policy": "verified structural metadata; no bytes, disassembly or automatic code promotion",
            "modules": sorted(modules, key=lambda m: m["id"])}


class Index:
    def __init__(self, document):
        self.modules = {m["id"]: m for m in document["modules"]}

    def lookup(self, module: int, section: str | int | None, address: int):
        m = self.modules[module]
        candidates = [s for s in m["sections"] if (section is None or section in (s["name"], s["index"]))
                      and s["start"] <= address < s["start"] + s["size"]]
        if len(candidates) != 1:
            raise ValueError("Specify a unique module section; no guessed REL load addresses")
        s = candidates[0]
        matches = [e for e in m["symbols"] if e["section"] == s["name"] and
                   (e["start"] == address or e["start"] <= address < e["start"] + (e["size"] or 0))]
        matches.sort(key=lambda e: (e["start"] != address, e["kind"] != "function", e["name"]))
        return {"module": m["name"], "module_id": module, "section": s["name"],
                "section_index": s["index"], "coordinate": address,
                "coordinate_kind": m["coordinates"], "symbols":
                [{**e, "displacement": address - e["start"]} for e in matches]}

    def absolute(self, address: int, bindings=()):
        # Bindings must describe the current loader state, never a remembered
        # placement from a previous session or an unrelocated file offset.
        candidates = [b for b in bindings if b["start"] <= address < b["start"] + b["size"]]
        if len(candidates) > 1:
            raise ValueError("Overlapping live module bindings")
        if candidates:
            b = candidates[0]
            m = self.modules[b["module_id"]]
            section = next(s for s in m["sections"] if s["index"] == b["section"])
            if b["size"] != section["size"]:
                raise ValueError("Live module section size differs from verified binary")
            result = self.lookup(b["module_id"], b["section"], address - b["start"])
        else:
            result = self.lookup(0, None, address)
        return {**result, "pc": f"0x{address:08X}"}


def live_bindings(request, port, index):
    """Read the guest's current OSModuleInfo list, not cached native bindings."""
    def memory(address, size):
        result = request(port, "read_ram", addr=address, len=size)
        data = bytes.fromhex(result["data"])
        if len(data) != size:
            raise ValueError("Truncated guest memory observation")
        return data
    def u32(data, offset):
        return int.from_bytes(data[offset:offset + 4], "big")
    header = u32(memory(0x800030C8, 4), 0)
    visited, result = set(), []
    while header:
        if header in visited or len(visited) >= 1024 or header % 4 or not 0x80000000 <= header <= 0x817FFFC0:
            raise ValueError("Invalid/cyclic live module list")
        visited.add(header)
        data = memory(header, 0x40)
        module_id, count, table = u32(data, 0), u32(data, 12), u32(data, 16)
        if module_id not in index.modules or not 1 <= count <= 64 or not 0x80000000 <= table <= 0x81800000 - count * 8:
            raise ValueError("Unknown/invalid live module")
        sections = memory(table, count * 8)
        for s in index.modules[module_id]["sections"]:
            if s["index"] >= count:
                raise ValueError("Missing live module section")
            start, size = u32(sections, s["index"] * 8) & ~3, u32(sections, s["index"] * 8 + 4)
            if size != s["size"] or (size and not 0x80000000 <= start <= 0x81800000 - size):
                raise ValueError("Live module extent differs from verified annotation")
            if size:
                result.append({"module_id": module_id, "section": s["index"], "start": start, "size": size})
        header = u32(data, 4)
    return result

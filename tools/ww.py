# SPDX-License-Identifier: MIT
"""Build and run Wind Waker through the pinned real-reset gcnllr machine."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import time

from annotations import PROFILE, ROOT, Index, checked_checkout, ingest


def framework(path):
    path = path.resolve()
    checked_checkout(path, PROFILE["framework_commit"])
    sys.path.insert(0, str(path / "tools"))
    return path


def write_annotations(work, extracted):
    from common import write_json
    from prepare_rels import collect
    doc = ingest(ROOT / "third_party/tww", extracted / "sys/main.dol", extracted / "files", collect)
    output = work / "annotations/GZLE01.json"
    write_json(output, doc)
    counts = {"modules": len(doc["modules"]),
              "symbols": sum(len(m["symbols"]) for m in doc["modules"]),
              "functions": sum(e["kind"] == "function" for m in doc["modules"] for e in m["symbols"]),
              "source_splits": sum(len(m["source_splits"]) for m in doc["modules"])}
    write_json(work / "annotations/summary.json", {**counts, "path": str(output),
               "decomp_commit": PROFILE["annotation_commit"], "binary_identities_verified": True})
    print(json.dumps(counts), flush=True)
    return output


def build(args, work):
    from native_workflow import build as native_build
    native_build(args, work)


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--framework", type=Path, default=ROOT / "gcnllr",
                        help="Optional clean checkout at the exact framework pin")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--bios", type=Path, required=True)
    b.add_argument("--disc", type=Path, required=True)
    b.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    b.add_argument("--resume-built-from", type=Path,
                   help="Continue a verified built checkpoint after a metadata-only framework fix")
    b.add_argument("--graphics", choices=("aurora", "software"), default="aurora")
    b.add_argument("--dsp", choices=("hle", "aot"), default="hle")
    b.add_argument("--dsp-aot-dir", type=Path)
    b.add_argument("--memory-mode", choices=("guarded", "eager"), default="guarded")
    b.add_argument("--gx-copies", choices=("eager", "resident", "streamed", "composed"), default="composed")
    b.add_argument("--gx-worker",choices=("threaded","synchronous"),default="synchronous")
    b.add_argument("--render-pipeline",choices=("auto","retail","packet"),default="auto")
    b.add_argument("--vertex-preparation",choices=("planned","reference"),default="planned")
    b.add_argument("--copy-owner",choices=("auto","whole","sliced"),default="sliced")
    b.add_argument("--gx-submission",choices=("segmented","batched","queued"),default="queued")
    b.add_argument("--gx-completion",choices=("physical","owned"),default="owned")
    b.add_argument("--firmware-blocks",choices=("reference","prepared","lean","lean-memory","behaviour","behaviour-memory"),default="behaviour")
    b.add_argument("--firmware-cpu",choices=("reference","module"),default="module")
    b.add_argument("--firmware-services",choices=("original","sdk","native-gx","native-gx-inline"),default="native-gx-inline")
    b.add_argument("--firmware-access",choices=("checked","spans"),default="spans")
    b.add_argument("--firmware-timing",choices=("strict","bounded"),default="bounded")
    b.add_argument("--service-stack",choices=("coupled","independent","native-video","native-memory"),default="native-memory")
    b.add_argument("--scheduler", choices=("immediate", "lagged"), default="immediate")
    b.add_argument("--native-rel", choices=("checked", "observed"), default="checked")
    b.add_argument("--memory-cache", choices=("hash", "visible"), default="visible")
    b.add_argument("--sdk", choices=("hle", "lle"), default="hle")
    b.add_argument("--graphics-operations",type=Path,
                   help="Optional SDK transaction profile, e.g. profiles/native-graphics.json; omit for original native bodies")
    b.add_argument("--title-math", action=argparse.BooleanOptionalAction, default=False,
                   help="Optional host-dispatched title math provider; CPU producer choices are recorded separately")
    r = sub.add_parser("run")
    r.add_argument("--bios", type=Path, required=True)
    r.add_argument("--disc", type=Path, required=True)
    r.add_argument("--session", default="windwaker-" + time.strftime("%Y%m%d-%H%M%S"))
    r.add_argument("--port", type=int, default=4381)
    r.add_argument("--duration", type=int, default=0)
    r.add_argument("--playtest", action="store_true")
    r.add_argument("--card-fixture", type=Path)
    r.add_argument("--paced", action="store_true")
    a = sub.add_parser("annotate")
    a.add_argument("--extracted", type=Path, required=True)
    s = sub.add_parser("symbol")
    s.add_argument("address", type=lambda x: int(x, 0))
    s.add_argument("--module", type=int, default=0)
    s.add_argument("--section")
    s.add_argument("--live", action="store_true")
    s.add_argument("--port", type=int, default=4381)
    misses = sub.add_parser("misses", help="Add verified function/source names to the actual coverage journal")
    misses.add_argument("--session", required=True)
    misses.add_argument("--bindings", type=Path, help="Optional same-session loader section bindings JSON")
    for p in (b, r, a, s, misses):
        p.add_argument("--work-root", type=Path, required=True)
    qa = sub.add_parser("qa", help="Strict native boot/controller route on a disposable card copy")
    qa.add_argument("--work-root", type=Path, required=True)
    qa.add_argument("--bios", type=Path, required=True)
    qa.add_argument("--disc", type=Path, required=True)
    qa.add_argument("--card-fixture", type=Path, required=True)
    qa.add_argument("--inputs", type=Path, default=ROOT / "qa/outset-native.json")
    qa.add_argument("--session", required=True)
    args = parser.parse_args()
    framework(args.framework)
    from common import digest, work_root
    work = work_root(args.work_root)
    if args.command == "build":
        build(args, work)
    elif args.command == "annotate":
        write_annotations(work, args.extracted)
    elif args.command == "symbol":
        index = Index(json.loads((work / "annotations/GZLE01.json").read_text()))
        if args.live:
            from native_workflow import request
            if not request(args.port, "execution_state")["paused"]:
                raise ValueError("Park the guest before reading live module annotations")
            print(json.dumps(index.absolute(args.address, live_bindings(request, args.port, index)), indent=2))
        else:
            print(json.dumps(index.lookup(args.module, args.section, args.address), indent=2))
    elif args.command == "misses":
        from common import write_json
        from cpu_coverage import summarize_journal
        index = Index(json.loads((work / "annotations/GZLE01.json").read_text()))
        data = work / "sessions" / args.session
        summary = summarize_journal(data / "native-misses.jsonl")
        bindings = json.loads(args.bindings.read_text()) if args.bindings else []
        for miss in summary["misses"]:
            for field in ("pc", "lr"):
                try:
                    miss[field + "_annotation"] = index.absolute(int(miss[field], 0), bindings)
                except (KeyError, ValueError):
                    miss[field + "_annotation"] = None
        summary["annotation_commit"] = PROFILE["annotation_commit"]
        write_json(data / "annotated-misses.json", summary)
        print(json.dumps({k: v for k, v in summary.items() if k != "misses"}, indent=2))
    elif args.command == "qa":
        from native_workflow import qa
        qa(args, work)
    else:
        from native_workflow import launch
        launch(args, work)



if __name__ == "__main__":
    main()

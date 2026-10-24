# SPDX-License-Identifier: MIT
"""Build and run Wind Waker through the pinned real-reset gcnllr machine."""
from __future__ import annotations
import argparse
import json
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
    from common import digest, write_json
    from reference_build import ReferenceBuild
    from prepare_apploader import prepare as apploader
    from prepare_rels import prepare as rels
    if digest(args.disc) != PROFILE["disc_sha256"]:
        raise ValueError("Expected the exact GZLE01 revision 0 disc from title.json")
    library = args.native_gx_library
    if library is None:
        from native_services_build import build as services
        library = services(work, args.jobs)
    b = ReferenceBuild(work, args.jobs, coverage=args.coverage, native_gx=library.resolve(),
                       lle=args.lle, dsp=args.dsp, dsp_aot_dir=args.dsp_aot_dir)
    compiler = b.build / "reference/compiler" / ("dolrecomp" + b.suffix)
    if not compiler.is_file() or not (b.base / "ipl.json").is_file():
        b.configure()
        b.compile()
    else:
        cache = (b.build / "CMakeCache.txt").read_text(encoding="utf-8")
        home = next((line.split("=", 1)[1] for line in cache.splitlines()
                     if line.startswith("CMAKE_HOME_DIRECTORY:INTERNAL=")), None)
        if home is None or Path(home).resolve() != args.framework.resolve():
            raise ValueError("Existing CMake cache uses another source checkout; use its pinned --framework or a fresh work root")
        # Hashing an old compiler only identifies that binary; it does not
        # establish that it was rebuilt after a framework/compiler update.
        b.command("refresh-tools", [b.cmake, "--build", b.build, "--parallel", args.jobs,
                                   "--target", "dolrecomp", "ipl_descramble"])
    b.firmware(args.bios.resolve(), link=False)
    stamp = json.loads((b.base / "ipl.json").read_text())
    title = b.base / "windwaker"
    extracted = title / "extracted"
    dol = extracted / "sys/main.dol"
    if not dol.is_file() or digest(dol) != PROFILE["dol_sha256"]:
        b.command("extract-windwaker", [compiler, "extract", "--native-only", args.disc.resolve(), extracted])
    annotation = write_annotations(work, extracted)
    apploader(work, compiler, extracted / "sys/apploader.img", args.jobs)
    generated = title / "native/generated"
    identity = {"disc": PROFILE["disc_sha256"], "dol": PROFILE["dol_sha256"], "compiler": digest(compiler)}
    receipt = title / "title.json"
    prior = json.loads(receipt.read_text()) if receipt.is_file() else {}
    if prior.get("identity") != identity or not (generated / "generated.h").is_file():
        b.command("generate-windwaker", [compiler, "--gamecube", dol, title / "native",
                                       "--chunk-instructions", "1024", "-j", args.jobs])
    rels(work, compiler, extracted / "files", args.jobs)
    b.configure(Path(stamp["generated"]), generated, dol)
    if args.configure_only:
        print("Configured; no completed build or run claimed", flush=True)
        return
    b.compile("gcn_boot")
    write_json(receipt, {"identity": identity, "generated": str(generated),
               "boot_route": "real-ipl-di-apploader-title", "qualification": "unverified",
               "rel_coverage": "415 native modules; actual runtime routes require qualification"})
    write_json(work / "windwaker-build.json", {"title": PROFILE,
               "annotation": {"path": str(annotation), "sha256": digest(annotation)},
               "framework": str(args.framework.resolve()), "cpu_coverage": args.coverage,
               "qualification": "unverified; build success does not establish gameplay"})


def live_bindings(request, port, index):
    """Read the guest's current OSModuleInfo list, not cached native bindings."""
    def memory(address, size):
        result = request(port, "read_ram", addr=address, len=size)
        data = bytes.fromhex(result["hex"])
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
    for p in (b,):
        p.add_argument("--bios", type=Path, required=True)
        p.add_argument("--disc", type=Path, required=True)
        p.add_argument("--native-gx-library", type=Path)
        p.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
        p.add_argument("--configure-only", action="store_true")
        p.add_argument("--dsp-aot-dir", type=Path)
    r = sub.add_parser("run")
    r.add_argument("--bios", type=Path, required=True)
    r.add_argument("--disc", type=Path, required=True)
    r.add_argument("--session", default="windwaker-" + time.strftime("%Y%m%d-%H%M%S"))
    r.add_argument("--port", type=int, default=4381)
    r.add_argument("--duration", type=int, default=0)
    r.add_argument("--playtest", action="store_true")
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
    for p in (b, r):
        p.add_argument("--lle", action="append", choices=("graphics", "firmware", "clock"), default=[])
        p.add_argument("--dsp", choices=("lle", "aot"), default="lle",
                       help="Game microcode is not qualified for the BIOS-only AOT catalog")
        cpu = p.add_mutually_exclusive_group()
        cpu.add_argument("--strict", dest="coverage", action="store_false")
        cpu.add_argument("--coverage", dest="coverage", action="store_true")
        p.set_defaults(coverage=True)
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
            from gcnllr import request
            if not request(args.port, "checkpoint_status")["parked"]:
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
    else:
        from gcnllr import launch
        stamp = json.loads((work / "windwaker-build.json").read_text())
        if stamp["title"] != PROFILE or digest(args.disc) != PROFILE["disc_sha256"]:
            raise ValueError("Title/disc identity differs from completed title build")
        args.profile, args.gpu = "machine-native", True
        launch(args, work)


if __name__ == "__main__":
    main()

# SPDX-License-Identifier: MIT
"""Bounded, muted real-boot observations; never marks gameplay from a picture."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import shutil
import socket
import time

from annotations import PROFILE, ROOT, Index
from ww import framework, live_bindings
from game_state import counter_addresses, counters, layout, observe


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--framework", type=Path, default=ROOT / "gcnllr")
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--bios", type=Path, required=True)
    p.add_argument("--disc", type=Path, required=True)
    p.add_argument("--session", required=True)
    p.add_argument("--port", type=int, default=0, help="Local diagnostics port; zero asks the OS for an available port")
    p.add_argument("--fields", type=int, nargs="+", default=[120, 600, 1200, 2400])
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--inputs", type=Path, help="JSON array of field-counted controller states")
    p.add_argument("--card-fixture", type=Path, help="Copy a raw card into this fresh disposable session; preserve its source")
    p.add_argument("--dsp", choices=("lle", "aot"), default="lle",
                   help="Select an already built DSP artifact; AOT requires game microcode coverage")
    cpu = p.add_mutually_exclusive_group()
    cpu.add_argument("--strict", dest="coverage", action="store_false")
    cpu.add_argument("--coverage", dest="coverage", action="store_true")
    p.set_defaults(coverage=True)
    a = p.parse_args()
    if Path(a.session).name != a.session or a.session in (".", ".."):
        p.error("Use a simple fresh session name")
    if any(f <= 0 for f in a.fields) or sorted(set(a.fields)) != a.fields:
        p.error("Fields must be positive, unique and increasing")
    framework(a.framework)
    from common import digest, work_root, write_json
    from gcnllr import launch, request
    from PIL import Image
    work = work_root(a.work_root)
    if (work / "sessions" / a.session).exists():
        raise FileExistsError("Use a fresh session; preserve previous cards and evidence")
    stamp = json.loads((work / "windwaker-build.json").read_text())
    if stamp["title"] != PROFILE or digest(a.disc) != PROFILE["disc_sha256"]:
        raise ValueError("Unexpected title build/disc")
    annotation = work / "annotations/GZLE01.json"
    if digest(annotation) != stamp["annotation"]["sha256"]:
        raise ValueError("Annotation differs from completed title build")
    index = Index(json.loads(annotation.read_text()))
    offsets = layout()
    addresses = counter_addresses(index, offsets)
    observations = []
    recipe = json.loads(a.inputs.read_text()) if a.inputs else []
    allowed = {"field", "stick_x", "stick_y", "buttons","substick_x","substick_y","trigger_l","trigger_r"}
    for item in recipe:
        if set(item) - allowed or "field" not in item:
            raise ValueError("Input recipe may contain only controller states and VI fields")
        # The debug API requires a complete primary stick/button state.
        # A sparse button-only recipe means neutral axes, not absent fields.
        item.setdefault("stick_x", 128)
        item.setdefault("stick_y", 128)
        item.setdefault("buttons", 0)
    # Windows can reserve whole port ranges. Fail/select before copying a
    # fixture; the machine launcher will recheck immediately before startup.
    with socket.socket() as check:
        check.bind(("127.0.0.1", a.port))
        a.port = check.getsockname()[1]
    print(f"Diagnostics port: {a.port}", flush=True)
    if a.card_fixture:
        source = a.card_fixture.resolve(strict=True)
        if not source.is_file() or source.stat().st_size not in {512*1024 << n for n in range(6)}:
            raise ValueError("Expected a supported raw GameCube memory-card image")
        data = work / "sessions" / a.session
        data.mkdir(parents=True)
        destination = data / "MemoryCardA.raw"
        shutil.copyfile(source, destination)
        source_hash, copy_hash = digest(source), digest(destination)
        if source_hash != copy_hash:
            raise ValueError("Card fixture copy differs from source")
        write_json(data / "card-fixture.json", {"source": str(source), "source_sha256": source_hash,
                   "initial_copy_sha256": copy_hash, "source_is_read_only_input": True})

    def coordinate(process, data):
        def wait_for(predicate, description):
            end = time.monotonic() + a.timeout
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Guest exited before {description}; see {data/'run.log'}")
                try:
                    if predicate():
                        return
                except (OSError, TimeoutError):
                    pass
                if time.monotonic() > end:
                    raise TimeoutError(description)
                time.sleep(0.1)
        wait_for(lambda: request(a.port, "ping"), "debug connection")
        extended={"substick_x","substick_y","trigger_l","trigger_r"}
        if any(extended.intersection(item) for item in recipe):
            if request(a.port,"input_schedule_state").get("schema",1)<2:
                raise ValueError("This runner cannot schedule C-stick/trigger inputs; rebuild with input schema 2")
        for item in recipe:
            request(a.port, "input_schedule", **item)
        write_json(data / "route-inputs.json", recipe)
        write_json(data / "game-layout-provenance.json", offsets)
        for field in a.fields:
            request(a.port, "checkpoint_field", field=field)
            wait_for(lambda: request(a.port, "checkpoint_status")["parked"], f"VI field {field}")
            observation = {"field": field, "wall_monotonic": time.monotonic()}
            for command in ("execution_state", "present_state", "xfb_pub_count", "audio_state", "rel_state",
                            "get_registers", "input_schedule_state"):
                observation[command] = request(a.port, command)
            if observation["present_state"]["vi_fields"] != field:
                raise AssertionError("Checkpoint field differs from observed guest field")
            if observations and observation["execution_state"]["cpu_cycles"] <= observations[-1]["execution_state"]["cpu_cycles"]:
                raise AssertionError("CPU execution did not advance")
            try:
                bindings = live_bindings(request, a.port, index)
                observation["loader_bindings"] = bindings
                pc = observation["get_registers"]["pc"]
                observation["pc_annotation"] = index.absolute(int(pc, 0) if isinstance(pc, str) else pc, bindings)
            except (KeyError, ValueError) as error:
                observation["annotation_unavailable"] = str(error)
            try:
                def read_memory(address, size):
                    response = request(a.port, "read_ram", addr=address, len=size)
                    blob = bytes.fromhex(response["hex"])
                    if len(blob) != size:
                        raise ValueError("Truncated title observation")
                    return blob
                observation["game_state"] = observe(index, offsets, read_memory)
                observation["game_counters"] = counters(addresses, read_memory)
            except (KeyError, ValueError) as error:
                observation["game_state_unavailable"] = str(error)
            try:
                capture = data / f"field-{field}.ppm"
                observation["framebuffer"] = request(a.port, "screenshot", path=str(capture))
                with Image.open(capture) as img:
                    img.save(capture.with_suffix(".png"))
                observation["framebuffer_sha256"] = digest(capture)
            except RuntimeError as error:
                observation["framebuffer_unavailable"] = str(error)
            observations.append(observation)
            write_json(data / "boot-observations.json", observations)
            e = observation["execution_state"]
            print(f"field={field}; cycles={e['cpu_cycles']}; CPU fallback={e['interpreter_instructions']}; misses={e['unique_native_misses']}", flush=True)
        request(a.port, "quit")

    a.profile, a.gpu, a.playtest, a.paced = "machine-native", True, False, False
    a.duration, a.lle = 0, []
    launch(a, work, coordinate=coordinate)
    data = work / "sessions" / a.session
    log = (data / "run.log").read_text(encoding="utf-8", errors="replace")
    activations = re.findall(r"\[aot-title\] activated @ (0x[\dA-Fa-f]+) after live-byte verification", log)
    bindings = re.findall(r"\[native-rel\] bound (\S+) id=(\d+) section=(\d+) at=(0x[\dA-Fa-f]+) bytes=(\d+)", log)
    write_json(data / "route.json", {"fields": a.fields, "inputs": recipe,
               "debug_port": a.port,
               "boot_route": PROFILE["boot_route"], "annotation_commit": PROFILE["annotation_commit"],
               "observed_native_title_activations": activations,
               "observed_native_rel_bindings": [dict(name=n, module_id=int(m), section=int(s), address=pc, size=int(size))
                                                for n, m, s, pc, size in bindings],
               "actual_framebuffer_hashes": sorted({o["framebuffer_sha256"] for o in observations if "framebuffer_sha256" in o}),
               "timing": "unpaced; checkpoints perturb timing, not a performance measurement",
               "qualification": "boot observations only; review frames, transitions and journals separately"})


if __name__ == "__main__":
    main()

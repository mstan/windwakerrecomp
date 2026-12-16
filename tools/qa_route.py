# SPDX-License-Identifier: MIT
"""Hidden, muted Wind Waker boot-route observation through the engine's Play.

Needs a development build from `gcnllr/tools/title.py build --development`
whose receipt matches this title's `build.selections`. The route runs the
engine's own `title.py play --background` (hidden window, muted audio) in a
fresh profile, with a copy of a raw memory card when one is given; the source
card is only read. Field-scheduled controller states come from
qa/outset-native.json. At each observed field the tool records execution,
present and audio state, decomp-annotated game state and framebuffer captures.
These are observations only: they never establish gameplay, speed or audio.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

from annotations import PROFILE, ROOT, Index, ingest, live_bindings
from game_state import counter_addresses, counters, layout, observe

ENGINE = ROOT / "gcnllr"
CONTROLLER = ("buttons", "stick_x", "stick_y", "substick_x", "substick_y", "trigger_l", "trigger_r")
NEUTRAL = {"buttons": 0, "stick_x": 128, "stick_y": 128, "substick_x": 128, "substick_y": 128,
           "trigger_l": 0, "trigger_r": 0}
CARD_SIZES = {512 * 1024 << n for n in range(6)}
# Exit-report lines that carry GPU-owned copy, texture and failure evidence.
REPORT = re.compile(r"\[(native-gpu-readback|native-gpu-texture-views|native-owned-incompatible|"
                    r"[a-z-]*(?:copy|copies|texture|materiali[sz]|resident|scanout|xfb|readback|owned|ownership|"
                    r"error|fault|fail)[a-z-]*)\]|\b(?:errors?|failed|failures?|faults?)\b", re.IGNORECASE)
# Each newly interpreted address prints one line and is also in interpreter.jsonl.
FIRST_INTERPRETED = "[system-interpreter] first interpreted entry"
REPORT_LIMIT = 400


def engine_tools():
    path = str(ENGINE / "tools")
    if path not in sys.path:
        sys.path.insert(0, path)


def strict(execution, audio=None):
    """A native route has no CPU fallback, misses, unsupported work or failure."""
    for name in ("cpu_interpreter_instructions", "native_misses", "unsupported_instructions", "unsupported_io"):
        if execution[name] != 0:
            raise RuntimeError(f"Native route rejected: {name}={execution[name]}")
    if execution["failed"] or (audio is not None and (
            audio["dsp_failed"] or audio["dsp_interpreter_instructions"] != 0)):
        raise RuntimeError("Native machine/audio failed")
    if audio is not None:
        provider = audio["dsp_provider"]
        if provider == "interpreter-development":
            raise RuntimeError("Development DSP provider cannot qualify a native route")
        if provider not in ("native-hle", "native-aot"):
            raise RuntimeError("Unknown DSP provider: " + str(provider))
        if provider == "native-aot":
            # Absent counters cannot establish zero fallback or misses.
            for name in ("dsp_native_instructions", "dsp_native_misses", "dsp_native_bindings"):
                if type(audio.get(name)) is not int or audio[name] < 0:
                    raise RuntimeError("Incomplete AOT DSP evidence: " + name)
        if audio.get("dsp_native_misses", 0) != 0:
            raise RuntimeError("Native DSP dispatch missed")


def completed_audio(audio):
    """A native DSP claim needs positive retirement, not just zero fallback."""
    if audio["dsp_provider"] == "native-aot" and (
            audio["dsp_native_instructions"] == 0 or audio["dsp_native_bindings"] == 0):
        raise RuntimeError("AOT DSP did not execute a bound native image")


def discovery(execution, audio, *, completed=False):
    """Explicit interpreted DSP coverage, never native-route acceptance."""
    strict(execution)
    if audio["dsp_failed"] or audio["dsp_provider"] != "interpreter-development":
        raise RuntimeError("DSP discovery requires a functioning development interpreter")
    for name in ("dsp_native_instructions", "dsp_interpreter_instructions", "dsp_native_misses"):
        if type(audio.get(name)) is not int or audio[name] < 0:
            raise RuntimeError("Incomplete DSP discovery counters: " + name)
    if completed and not audio["dsp_interpreter_instructions"]:
        raise RuntimeError("Development DSP did not execute")


def route(value):
    """Validate field-ordered controller states; absent inputs are neutral."""
    if not isinstance(value, list) or not value:
        raise ValueError("A route is a non-empty list of field steps")
    result, previous = [], 0
    for item in value:
        if not isinstance(item, dict) or set(item) - {"field", "input", "observe"}:
            raise ValueError("A route step has only field, input and observe")
        field = item.get("field")
        if type(field) is not int or field <= previous:
            raise ValueError("Route fields must be positive, unique and increasing")
        controls = item.get("input", {})
        if not isinstance(controls, dict) or set(controls) - set(CONTROLLER):
            raise ValueError("Route input names controller state only: " + ", ".join(CONTROLLER))
        limit = {"buttons": 65535}
        for name, number in controls.items():
            if type(number) is not int or not 0 <= number <= limit.get(name, 255):
                raise ValueError(f"Invalid controller value {name}={number!r}")
        if type(item.get("observe", False)) is not bool:
            raise ValueError("observe is a boolean")
        result.append({"field": field, "input": {**NEUTRAL, **controls}, "observe": item.get("observe", False)})
        previous = field
    return result


def standard_build(work):
    """The standard title receipt, matching the current title declaration."""
    receipt = json.loads((work / PROFILE["application"]["receipt"]).read_text(encoding="utf-8"))
    host = json.loads(Path(receipt["native_host"]).read_text(encoding="utf-8"))
    selections = receipt.get("selections", {})
    if selections.get("declared") != PROFILE["build"].get("selections", {}) or selections.get("overrides"):
        raise ValueError("This build differs from title.json build.selections; build it with title.py build")
    if host.get("configuration", {}).get("development") is not True:
        raise ValueError("The route needs debug controls; build with title.py build --development")
    return receipt, host


def annotation_index(work):
    """Verified decomp structure for the prepared original DOL and RELs."""
    engine_tools()
    from rel_format import decompress
    rels = work / "retail-rels"
    def collect(_):
        return {path.name: decompress(path.read_bytes()) for path in sorted(rels.glob("*.rel"))}
    return Index(ingest(ROOT / "third_party/tww", work / "main.dol", rels, collect))


def exit_report(text):
    rows = text.splitlines()
    lines = [line.strip() for line in rows if FIRST_INTERPRETED not in line and REPORT.search(line)]
    return {"lines": lines[:REPORT_LIMIT], "total": len(lines), "truncated": len(lines) > REPORT_LIMIT,
            "first_interpreted_entries": sum(FIRST_INTERPRETED in line for line in rows)}


def native_route(execution, audio):
    try:
        strict(execution, audio)
        completed_audio(audio)
        return {"accepted": True}
    except (KeyError, RuntimeError) as error:
        return {"accepted": False, "reason": str(error)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--bios", type=Path, help="Original IPL or its directory for an IPL build")
    p.add_argument("--disc", type=Path, required=True)
    p.add_argument("--profile", type=Path, required=True, help="A new, empty profile directory")
    p.add_argument("--card-fixture", type=Path, help="Raw card copied into the profile as card A; never written")
    p.add_argument("--inputs", type=Path, default=ROOT / "qa/outset-native.json")
    p.add_argument("--port", type=int, default=0, help="Debug port; zero chooses a free local port")
    p.add_argument("--timeout", type=float, default=600, help="Seconds allowed to reach each route field")
    a = p.parse_args(argv)
    engine_tools()
    from common import digest, write_json
    from workflow_support import DebugClient
    from PIL import Image

    work = a.work_root.resolve(strict=True)
    standard_build(work)
    steps = route(json.loads(a.inputs.read_text(encoding="utf-8")))
    index = annotation_index(work)
    offsets = layout()
    addresses = counter_addresses(index, offsets)
    profile = a.profile.resolve()
    if profile.exists() and any(profile.iterdir()):
        raise FileExistsError("Use a new profile; preserve previous cards and evidence")
    evidence = profile / "qa-route"
    evidence.mkdir(parents=True)
    if a.card_fixture:
        source = a.card_fixture.resolve(strict=True)
        if source.stat().st_size not in CARD_SIZES:
            raise ValueError("Expected a raw GameCube memory-card image")
        destination = profile / "MemoryCardA.raw"
        shutil.copyfile(source, destination)
        if digest(source) != digest(destination):
            raise ValueError("Card copy differs from its source")
        write_json(evidence / "card-fixture.json", {"source": str(source), "source_sha256": digest(source),
                   "copy": str(destination), "source_is_read_only_input": True})
    port = a.port
    if not port:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
    command = [sys.executable, "-B", str(ENGINE / "tools/title.py"), "--title", str(ROOT / "title.json"), "play",
               "--work-root", str(work),
               "--disc", str(a.disc.resolve(strict=True)), "--profile", str(profile),
               "--port", str(port), "--background"]
    if a.bios is not None:
        command.extend(("--bios", str(a.bios.resolve(strict=True))))
    write_json(evidence / "route-inputs.json", {"inputs": str(a.inputs), "steps": steps, "command": command})
    write_json(evidence / "game-layout-provenance.json", offsets)
    observations, completed, problem = [], False, None
    log = (evidence / "play.log").open("xb")
    process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    client = None
    try:
        deadline = time.monotonic() + a.timeout
        while client is None:
            if process.poll() is not None:
                raise RuntimeError("The game exited before its debug controls opened")
            if time.monotonic() > deadline:
                raise TimeoutError("The debug controls did not open")
            try:
                client = DebugClient(port, connect_timeout=1, read_timeout=30)
                client.command("ping")
            except (OSError, RuntimeError):
                if client:
                    client.close()
                client = None
                time.sleep(0.5)

        def read_memory(address, size):
            data = bytes.fromhex(client.command("read_ram", addr=address, len=size)["data"])
            if len(data) != size:
                raise ValueError("Truncated title observation")
            return data

        for step in steps:
            field = step["field"]
            client.command("checkpoint_field", field=field)
            deadline = time.monotonic() + a.timeout
            while True:
                state = client.command("execution_state")
                if state["paused"] and state["fields"] >= field:
                    break
                if state["failed"] or process.poll() is not None:
                    raise RuntimeError(f"The machine stopped before field {field}")
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Field {field} was not reached")
                time.sleep(0.1)
            if step["observe"]:
                row = {"field": field, "wall_monotonic": time.monotonic()}
                for name in ("execution_state", "present_state", "audio_state", "controller_state"):
                    row[name] = client.command(name)
                try:
                    bindings = live_bindings(lambda _, name, **params: client.command(name, **params), port, index)
                    row["loader_bindings"] = len(bindings)
                    row["pc_annotation"] = index.absolute(row["execution_state"]["pc"], bindings)
                except (KeyError, ValueError) as error:
                    row["annotation_unavailable"] = str(error)
                try:
                    row["game_state"] = observe(index, offsets, read_memory)
                    row["game_counters"] = counters(addresses, read_memory)
                except (KeyError, ValueError) as error:
                    row["game_state_unavailable"] = str(error)
                capture = evidence / f"field-{field}-xfb.ppm"
                try:
                    client.command("screenshot", path=str(capture))
                    with Image.open(capture) as image:
                        image.save(capture.with_suffix(".png"))
                    row["xfb_capture"] = {"path": str(capture.with_suffix(".png")), "ppm_sha256": digest(capture)}
                    capture.unlink()
                except (OSError, RuntimeError) as error:
                    row["xfb_capture_unavailable"] = str(error)
                presented = evidence / f"field-{field}-present.ppm"
                try:
                    client.command("request_present_capture")
                    until = time.monotonic() + 3
                    while client.command("take_present_capture", path=str(presented)).get("pending"):
                        if time.monotonic() > until:
                            raise RuntimeError("No host present while paused")
                        time.sleep(0.1)
                    with Image.open(presented) as image:
                        image.save(presented.with_suffix(".png"))
                    row["present_capture"] = {"path": str(presented.with_suffix(".png")), "ppm_sha256": digest(presented)}
                    presented.unlink()
                except (OSError, RuntimeError) as error:
                    row["present_capture_unavailable"] = str(error)
                observations.append(row)
                write_json(evidence / "observations.json", observations)
                e = row["execution_state"]
                stage = (row.get("game_state") or {}).get("stage")
                print(f"field={field} stage={stage} interpreted={e['cpu_interpreter_instructions']} "
                      f"misses={e['native_misses']} failed={e['failed']}", flush=True)
            client.command("set_controller", port=0, connected=1, **step["input"])
        completed = True
        client.command("quit")
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError) as error:
        problem = f"{type(error).__name__}: {error}"
    finally:
        if client:
            if not completed:
                try:
                    client.command("quit")
                except (OSError, RuntimeError):
                    pass
            client.close()
        try:
            code = process.wait(timeout=120 if client else 5)
        except subprocess.TimeoutExpired:
            # title.py play runs the game as its child; stop the whole tree.
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
            else:
                process.kill()
            code = process.wait()
            problem = problem or "The game did not exit after quit"
        log.close()
    sessions = sorted((profile / "sessions").glob("play-*/run.log"), key=lambda path: path.stat().st_mtime_ns)
    run_log = sessions[-1] if sessions else None
    report = exit_report(run_log.read_text(encoding="utf-8", errors="replace")) if run_log else None
    final = observations[-1] if observations else None
    result = {"boot_route": PROFILE["boot_route"], "annotation_commit": PROFILE["annotation_commit"],
              "debug_port": port, "completed": completed and code == 0, "play_exit": code, "problem": problem,
              "run_log": str(run_log) if run_log else None, "exit_report": report,
              "native_route": native_route(final["execution_state"], final["audio_state"]) if final else None,
              "observed_fields": [row["field"] for row in observations],
              "timing": "paced hidden run; checkpoints pause the guest, not a performance measurement",
              "qualification": "boot observations only; frames, sound, transitions and saves need owner review"}
    write_json(evidence / "route.json", result)
    print(f"Route {'completed' if result['completed'] else 'FAILED'}: {evidence / 'route.json'}")
    return 0 if result["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

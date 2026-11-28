# SPDX-License-Identifier: MIT
"""Observe an already running integrated title; never infer game FPS from presents."""
from __future__ import annotations
import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import time

from annotations import PROFILE, ROOT, Index
from game_state import counter_addresses, counters, layout
from ww import framework


def finalized_frames(data, first, last):
    with (data / "frame-times.csv").open(newline="") as stream:
        times = [int(row["time_ns"]) for row in csv.DictReader(stream)
                 if first <= int(row["time_ns"]) <= last]
    intervals = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
    result = {"samples": len(intervals), "source": "closed runner CSV"}
    if intervals:
        result.update(mean_ms=statistics.mean(intervals), p99_ms=sorted(intervals)[int(.99*(len(intervals)-1))],
                      maximum_ms=max(intervals), reference_game_hz=30,
                      intervals_over_50ms=sum(t > 50 for t in intervals),
                      intervals_over_66_7ms=sum(t > 1000/15 for t in intervals))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--framework", type=Path, default=ROOT / "gcnllr")
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--session", required=True)
    p.add_argument("--label", required=True, help="Identify the actual gameplay scenario")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--port", type=int, default=45480)
    p.add_argument("--finalize", action="store_true", help="After runner exit, add flushed frame times and complete native journals")
    a = p.parse_args()
    for name in (a.session, a.label):
        if Path(name).name != name or name in (".", ".."):
            p.error("Session and label must be simple names")
    if not math.isfinite(a.seconds) or a.seconds < 10:
        p.error("Measure at least ten finite seconds")
    framework(a.framework)
    from common import digest, write_json
    from shared_workflow import workflow
    request = workflow.request
    work = a.work_root.resolve()
    data = work / "sessions" / a.session
    output = data / f"measurement-{a.label}.json"
    if a.finalize:
        from cpu_coverage import summarize_journal
        measured = json.loads(output.read_text())
        if any(digest(data / name) != sha for name, sha in measured["session_identities"].items()):
            raise ValueError("Session was replaced/reused after this measurement")
        if (data / "result.json").stat().st_mtime_ns < measured["sample_end_unix_ns"]:
            raise ValueError("Wait for the measured runner to exit and flush its evidence")
        first, last = measured["host_time_range_ns"]
        measured["host_frame_intervals"] = finalized_frames(data, first, last)
        measured["final_cpu_journal"] = summarize_journal(data / "native-misses.jsonl")
        complete = measured["final_cpu_journal"]["journal_complete"]
        if measured["dsp_execution"] == "aot":
            from dsp_coverage import summarize_journal as dsp_journal
            measured["final_dsp_journal"] = dsp_journal(data / "dsp-aot.jsonl")
            complete = complete and measured["final_dsp_journal"]["journal_complete"]
        measured["final_journal_required"] = not complete
        write_json(output, measured)
        print(json.dumps({k: measured[k] for k in ("metrics", "host_frame_intervals")}, indent=2))
        return
    context = json.loads((data / "session.json").read_text())
    if context["profile"] != "machine-native" or context["boot_route"] != "real-ipl" or not context["paced"]:
        raise ValueError("Measure an integrated, real-reset, paced session")
    if request(a.port, "checkpoint_status")["parked"]:
        raise ValueError("Resume the guest before measuring cadence")
    stamp = json.loads((work / "windwaker-build.json").read_text())
    annotation = work / "annotations/GZLE01.json"
    if stamp["title"] != PROFILE or digest(annotation) != stamp["annotation"]["sha256"]:
        raise ValueError("Title annotation/build identity mismatch")
    machine = json.loads((data / "machine-build.json").read_text())
    live = request(a.port, "execution_state")
    if live["services"] != machine["services"]:
        raise ValueError("Live service identity differs from session receipt")
    if output.exists():
        raise FileExistsError("Use a new label to preserve previous measurement evidence")
    index = Index(json.loads(annotation.read_text()))
    offsets = layout()
    addresses = counter_addresses(index, offsets)
    def read_memory(address, size):
        result = request(a.port, "read_ram", addr=address, len=size)
        return bytes.fromhex(result["hex"])
    def sample():
        begin = time.perf_counter_ns()
        state = {key: request(a.port, key) for key in
                 ("execution_state", "present_state", "audio_state", "xfb_pub_count")}
        state["game_counters"] = counters(addresses, read_memory)
        end = time.perf_counter_ns()
        state.update(host_time_ns=(begin + end) // 2, query_span_ms=(end - begin) / 1e6)
        return state
    # Buffer observations instead of rewriting a growing JSON every two
    # seconds on the same spindle as the game. Flush after the final sample.
    with (data / f"measurement-{a.label}-samples.jsonl").open("x", buffering=1024*1024) as raw:
        observations = [sample()]
        raw.write(json.dumps(observations[0]) + "\n")
        if observations[0]["game_counters"]["framework_frames"] == 0:
            raise ValueError("No game-framework updates observed yet")
        deadline, progress = time.monotonic() + a.seconds, time.monotonic() + 30
        while time.monotonic() < deadline:
            time.sleep(min(2, max(0, deadline - time.monotonic())))
            observations.append(sample())
            raw.write(json.dumps(observations[-1]) + "\n")
            if time.monotonic() >= progress:
                elapsed = (observations[-1]["host_time_ns"] - observations[0]["host_time_ns"]) / 1e9
                delta = (observations[-1]["game_counters"]["framework_frames"] - observations[0]["game_counters"]["framework_frames"]) & 0xFFFFFFFF
                print(f"{a.label}: {elapsed:.0f}s, {delta/elapsed:.3f} game-framework updates/sec", flush=True)
                progress = time.monotonic() + 30
    first, last = observations[0], observations[-1]
    seconds = (last["host_time_ns"] - first["host_time_ns"]) / 1e9
    def rate(group, key, wrap=False):
        delta = last[group][key] - first[group][key]
        return ((delta & 0xFFFFFFFF) if wrap else delta) / seconds
    metrics = {"seconds": seconds, "game_loop_hz": rate("game_counters", "framework_frames", True),
               "main_loop_hz": rate("game_counters", "main_loops", True),
               "vi_hz": rate("present_state", "vi_fields"), "xfb_hz": rate("xfb_pub_count", "generation"),
               "distinct_host_presents_hz": rate("present_state", "distinct"),
               "audio_frames_hz": rate("audio_state", "frames_received"),
               "max_query_span_ms": max(o["query_span_ms"] for o in observations),
               **{key: last["audio_state"][key] - first["audio_state"][key] for key in ("underruns", "dropped_frames")}}
    result = {"qualification": "measurement only; representative gameplay, controls and save/reload require route evidence",
              "metrics": metrics, "host_frame_intervals": {"pending": "runner shutdown flush; use --finalize"}, "samples": observations,
              "counter_addresses": addresses, "counter_provenance": offsets["provenance"],
              "dsp_execution": machine["dsp_execution"],
              "cpu_zero_fallback_through_interval": all(o["execution_state"]["interpreter_instructions"] == 0 and
                o["execution_state"]["unique_native_misses"] == 0 for o in observations),
              "final_journal_required": True, "source_session": str(data),
              "host_time_range_ns": [first["host_time_ns"], last["host_time_ns"]],
              "sample_end_unix_ns": time.time_ns(),
              "session_identities": {name: digest(data / name) for name in ("session.json", "machine-build.json")}}
    write_json(output, result)
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == "__main__":
    main()

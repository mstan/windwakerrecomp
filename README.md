# Wind Waker

Fresh title integration on [gcnllr](https://github.com/mstan/gcnllr), with the
real reset/IPL → retail apploader → DOL → guest-loaded REL route. This repo
does not use BlueWake's executable or its direct-title startup. It uses
gcnllr's first-class direct Aurora command/geometry/resource service and machine
infrastructure. The fast build excludes the legacy packet/state-preparation
renderer. Useful GPU copy kernels remain shared.

Game bring-up is in progress; see [STATUS.md](STATUS.md). Build success is
not a gameplay or performance claim.

Current candidate: accepted Aurora BIOS foundation, integrated native texture
copies and a fresh guarded CPU/firmware build. The older gameplay measurements
do not establish performance for this candidate. The next handoff is a normal
window with normal audio for owner validation of the actual game.

## Build

Supply your own GZLE01 revision 0 disc and firmware directory containing
`ipl.bin`, `dsp_rom.bin`, `dsp_coef.bin`. No game/firmware bytes, generated guest
code or user saves belong in source control. `title.json` fixes binary and
dependency identities. Dependencies retain their licenses; original glue is MIT.

Windows tools: Python 3.10+, MinGW64 GCC/CMake/Ninja, Visual Studio C++ and
clang for native graphics. Start with a healthy drive and ample build space.

```powershell
git submodule update --init
git -C gcnllr submodule update --init --depth 1
py -m pip install -r requirements.txt
py tools/ww.py build --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso
```

Use a fresh work root for the cold producer. It builds dependencies and bootstraps code from the supplied
originals. An existing clean gcnllr checkout at the exact pin can be used with
`--framework F:/Projects/gcnllr` **before** the command. The producer reuses
verified dependency caches where available; those caches never initialize
guest machine state.

The normal workflow produces a native-only CPU candidate. Its bounded
development bootstrap may interpret original firmware to discover code; that
bootstrap is separate from the final machine's execution. A dispatch miss in
the final candidate is an error, rather than an interpreter fallback.

Audio defaults to the native DSP HLE provider. The functioning DSP LLE route
remains available through `--dsp aot --dsp-aot-dir PATH` at build time, using
a separately prepared catalog covering the game's uploaded microcode.
Real boot can record those uploads in the session's `dsp-code` directory.
Generate a private catalog with `gcnllr/tools/dsp_aot.py --irom PATH --iram
PATH [--iram PATH ...] --out PATH`. Earlier game AOT checks do not qualify
the current renderer or replace the pending owner gameplay check.

Build choices are fixed in the artifact: the current fast defaults select
direct Aurora, composed GPU copies, native firmware services and the guarded
shared CPU. The normal native producer records each effective choice.
Original firmware callers, software graphics and the AOT DSP catalog remain
build alternatives; GPU ownership/submission options must match the selected
provider. The current native CLI exposes these explicit provider choices,
rather than the older `--lle` syntax. Expanded mixed-build qualification is
deferred and is not a prerequisite for this owner playtest. See
[the shared contract policy](gcnllr/docs/HLE.md).

G01's optional SDK transaction plan is prepared in
`profiles/native-graphics.json`. After pinning the qualified framework that
supports it, pass `--graphics-operations profiles/native-graphics.json` to
`build` to select it; omit the flag for original native operation bodies.
The shared producer verifies original DOL/source and backend fingerprints.
This is unqualified development work, not the default or a new performance
claim. Generated guest bodies remain outside the repository.

## Run and diagnose

```powershell
# Automated, real renderer and paced device audio, output muted
py tools/ww.py run --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --session first-boot --paced --duration 120

# Owner-facing QA: normal window and normal audio
py tools/ww.py run --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --session playtest --playtest
```

`tools/playtest.py` can prepare the verified native candidate through the
real boot/controller route using a copied card, release scripted input and
leave the normal-window/audio game running. Supply the same `--framework`,
`--work-root`, `--bios`, `--disc`, plus `--card-fixture` and a fresh `--session`.
It retains actual framebuffers, execution/audio liveness and pending owner
observations. See [the short owner checklist](qa/OWNER-PLAYTEST.md).

Sessions retain actual logs, CPU misses/code-page identities, audio captures
and frame times. Memory cards and SRAM currently live in the chosen session;
preserve those files and reuse the same owner-playtest session for that card.
Copy a card to a fresh test session when creating a fixture; preserve its source.

## Decomp annotations

The pinned [zeldaret/tww](https://github.com/zeldaret/tww) source is CC0.
The importer verifies its expected SHA-1 for the original DOL and all 415
RELs, plus our DOL SHA-256. It validates section types, flags, extents, function
alignment, declared symbols and source splits against original file headers.
Output contains structural metadata and provenance, with no guest instruction
bytes or disassembly. This follows the SMW `ingest_smwdisx.py` approach.

```powershell
py tools/ww.py annotate --work-root G:/Temp/windwaker --extracted G:/Temp/windwaker/integrated-title/extracted
py tools/ww.py symbol 0x80003140 --work-root G:/Temp/windwaker
py tools/ww.py symbol 0 --module 7 --section .text --work-root G:/Temp/windwaker
py tools/ww.py misses --work-root G:/Temp/windwaker --session first-boot
py tools/ww.py qa --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --card-fixture F:/saves/MemoryCardA.raw --session boot-observation
py -m unittest discover -s tests -v
```

The current `ww.py qa` route verifies the actual native executable/module and
runtime-library identities, boots from real reset and applies controller input
through `qa/outset-native.json`. It copies the caller's established Outset card,
checks interpreter/miss/error counters, and retains real framebuffer captures,
live game-state observations, audio counters and source-card preservation.
Checkpointed route checks do not establish sustained performance or audio.

Decomp annotations describe the original binaries. Names do not establish that
every decompiled function matches or authorize an HLE replacement. REL symbols
retain module/section coordinates; `symbol --live` reads the guest loader's
actual section table while a debug checkpoint is parked.

For bounded rendered performance work, `tools/qa_native_system.py` accepts the
candidate's explicit `--host-receipt`, `--module-receipt`, `--ipl`, `--disc`,
`--card-fixture`, `--framework`, `--work-root` and a fresh `--session`.
It records actual game-framework updates and main-loop iterations separately
from VI/presentation, plus PCM production, underruns, guest cycles and host load.
The default is unpaced with audio emulation and muted output; `--paced` checks
normal-speed delivery. `--route-only` omits the timing interval. Source/binary
identities and raw evidence remain with each session. These short checks do not
qualify ten-minute gameplay, headroom or native save/reload.

The older `qa_boot.py`, `measure.py` command-line workflow and manual CPU-adapter
experiments target the predecessor reference ABI, rather than this title's
current launcher. Use the native workflow above for this candidate. Shared CSV
analysis from `measure.py` is still used by the native QA tool.

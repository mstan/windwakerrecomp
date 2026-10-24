# Wind Waker

Fresh title integration on [gcnllr](https://github.com/mstan/gcnllr), with the
real reset/IPL → retail apploader → DOL → guest-loaded REL route. This repo
does not use BlueWake's executable or its direct-title startup. It uses
gcnllr's adapted GXCore/Aurora service and machine infrastructure.

Game bring-up is in progress; see [STATUS.md](STATUS.md). Build success is
not a gameplay or performance claim.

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

The cold route builds dependencies and bootstraps code from the supplied
originals. An existing clean gcnllr checkout at the exact pin can be used with
`--framework F:/Projects/gcnllr` **before** the command. A verified local
graphics service can be supplied as `build --native-gx-library PATH` to reuse
its dependency build. Existing content-identified generation/build caches are
reused; they never initialize guest machine state.

Development defaults to native CPU execution with logged interpreter misses.
Use `build --strict` and `run --strict` for a separate native-only artifact.
Audio initially uses the functioning DSP LLE floor: the existing BIOS AOT
catalog does not cover all game microcode. `--dsp aot --dsp-aot-dir PATH` at
build time requires a separately prepared/qualified catalog.
Real boot records actual DSP uploads in the session's `dsp-code` directory.
Generate a private catalog with `gcnllr/tools/dsp_aot.py --irom PATH --iram
PATH [--iram PATH ...] --out PATH`, including every captured IRAM image.
Game AOT has now passed the title-to-save-file-creation route with complete
zero-fallback CPU/DSP journals; gameplay qualification remains in progress.

Optimized graphics/firmware/clock providers stay enabled by default. Repeat
`build --lle graphics --lle firmware --lle clock` to replace selected groups
with their functioning LLE implementations; use the same selection for `run`.
This selects a compiled artifact, with no live provider switching. See
[the shared contract policy](gcnllr/docs/HLE.md).

## Run and diagnose

```powershell
# Automated, real renderer and paced device audio, output muted
py tools/ww.py run --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --session first-boot --paced --duration 120

# Owner-facing QA: normal window and normal audio
py tools/ww.py run --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --session playtest --playtest
```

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
py tools/ww.py annotate --work-root G:/Temp/windwaker --extracted G:/Temp/windwaker/reference/windwaker/extracted
py tools/ww.py symbol 0x80003140 --work-root G:/Temp/windwaker
py tools/ww.py symbol 0 --module 7 --section .text --work-root G:/Temp/windwaker
py tools/ww.py misses --work-root G:/Temp/windwaker --session first-boot
py tools/qa_boot.py --work-root G:/Temp/windwaker --bios F:/firmware --disc F:/games/GZLE01.iso --session boot-observation
py -m unittest discover -s tests -v
```

`qa_boot.py --dsp aot` selects an already built game DSP AOT artifact.
`--card-fixture PATH` copies a supported raw card into a fresh disposable
session. `--inputs PATH` accepts an ordered JSON array with VI `field` and
primary-stick/button states; omitted axes/buttons mean neutral. Other controller
fields are rejected because this scheduling API does not support them yet.

REL symbols keep module ID and section-relative coordinates. Absolute
symbolization requires the current guest loader section table; `symbol
--live` reads that list only while a debug checkpoint is parked. Offline miss
reports can take a same-session `--bindings` JSON list of
`module_id, section, start, size`. A missing binding leaves a REL address
unannotated; no guessed heap address or stale placement is imported.

These annotations describe the original binaries. They do not establish that
every decompiled C function currently matches, promote data to code, or
authorize an HLE replacement from a name alone.

`qa_boot.py` retains field-counted original framebuffer captures, CPU/VI/XFB
liveness, audio counters, actual native-title activation logs and actual REL
binding evidence. It uses a fresh disposable session/card, muted output and
the real GPU. Optional `--inputs` accepts only controller states. Its debug
checkpoints perturb timing, so this route does not establish sustained speed
or gameplay merely by reaching an image.

The same observations include read-only stage/room and player position/angle
data. The global address comes from the verified DOL symbol; member offsets
come directly from the pinned decomp header annotations, with source hashes.
Invalid pointers, out-of-range members and nonfinite positions are rejected.
These values support movement checks; they do not substitute for testing input,
collision, transitions or saving.

`tools/measure.py` attaches to a running **paced** session and measures actual
game-framework updates (`g_Counter`, incremented by `fapGm_Execute`) and main
loop iterations separately from VI/XFB/host presentation. For example:

```powershell
py tools/measure.py --work-root G:/Temp/windwaker --session playtest --label outset --port 4381 --seconds 600
# After closing that runner, finalize its buffered frame times/native journal:
py tools/measure.py --work-root G:/Temp/windwaker --session playtest --label outset --finalize
```

It records audio delivery/underruns, query overhead and host frame-time tails.
Measurements alone do not prove representative gameplay or persistence. The
final native journal and route evidence must also support those claims.

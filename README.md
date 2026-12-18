# The Legend of Zelda: The Wind Waker

> [!WARNING]
> **Early preview — playtesters wanted**
>
> This game boots and appears to run well, but hasn’t been tested from start to finish.
>
> We’re sharing the source to show what [gcnllr](https://github.com/mstan/gcnllr) can do and find early playtesters. Build from source or [join RAID](https://discord.gg/Ad9BwSzctP) to request a playtest build.

> [!NOTE]
> This bare-bones version of The Wind Waker is a byproduct of work on [gcnllr](https://github.com/mstan/gcnllr), a general-purpose GameCube recompiler. If you want a more fully featured PC port, check out other projects dedicated to The Wind Waker.

[Tingle Tuner](#tingle-tuner) · [Build from source](#build-from-source)

## Outset Island

**Ultrawide · 21:9**

![Link on the pier at Outset Island in 21:9](docs/screenshots/outset-21x9.png)

| Original · 4:3 | Widescreen · 16:9 |
| :---: | :---: |
| ![Outset Island in the original 4:3 view](docs/screenshots/outset-4x3.png) | ![Outset Island with a wider 16:9 field of view](docs/screenshots/outset-16x9.png) |

Choose **Mods → GameCube Display → Widescreen** to follow the window or
pick a fixed aspect ratio. Turn Widescreen off for the original 4:3 view.

## Tingle Tuner

Player 1 controls Link. Leave the **Player 2** controller type set to **None** for
single-screen play. To use the Tingle Tuner, choose **Game Boy Advance**
for Player 2 and assign a keyboard or second controller. Use the tuner in
the game and confirm the call to Tingle. The handheld screen opens when
the transfer finishes. Closing that screen disconnects the tuner for the
rest of the session. Your choice is remembered the next time you play.

Under **Mods** in **GBA Display**, **GBA internal resolution** scales the tuner
from 1× to 4× independently of **GameCube Display**. The tuner keeps its
original 3:2 aspect ratio. Fit to screen applies to the main game only.

| Calling Tingle | Connected on Outset Island |
| :---: | :---: |
| ![Link uses the Tingle Tuner on the pier](docs/screenshots/gamecube-calling.png) | ![Wind Waker confirms that Tingle has appeared](docs/screenshots/gamecube-connected.png) |
| ![Tingle floats into view on the GBA while the call connects](docs/screenshots/tuner-calling.png) | ![The GBA shows Link's position and a message from Tingle](docs/screenshots/tuner-outset.png) |

## Build from source

This title uses the pinned **gcnllr** engine, its recomp-ui launcher, build entry
and packager. This repository supplies the original disc identity, title data,
art and game-specific hook bodies. Function-native execution with shared HLE memory, graphics and sound services
is the default. Any instruction fallback or native miss is a reported coverage
gap, not an accepted native route.

Supply your original GZLE01 USA revision 0 disc as a read-only input.
Builds from this revision start without `ipl.bin`. Older playtest builds may still ask for it.
Install stable Rust and Cargo on the build machine. The engine builds the
shared decoder for the Tingle Tuner during generation.
Generated code and build output stay outside the source tree.

```powershell
git submodule update --init --recursive
python gcnllr/tools/title.py --title title.json build --disc ORIGINAL.iso --work-root WORK --cache SHARED_CACHE --jobs 8 --quality release
```

This is the only build entry. `title.json` `build.selections` holds the tuned
host configuration: GPU-owned display and texture copies (`gx_copies:
gpu-owned`), single frame packets, one-copy GX, persistent geometry, visible
memory epochs, the native-memory service stack and generated stack spans. The
build forwards every selection, fails on one it cannot honour and records them
in the receipt; packaging refuses a runtime whose receipt differs. See the
engine README for the selection names.

The engine fetches pinned annotation/compiler source and derives its inputs.
Windows uses MinGW-w64. Use optimized Release builds for every owner review
and player package. The quick configuration is for agent engineering only. `--development` explicitly
adds development diagnostics; player builds have rings/listeners off.

Open the title executable in `WORK/launcher`. Choose the original disc,
then **Play**. The launcher remembers player settings and preserves native
memory-card progress. Its **Mods** page offers the features supported by the
prepared runtime. Widescreen defaults to **Fit to screen**, with fixed 16:9,
21:9 and 32:9 options. It widens the camera view, keeps the HUD at its original
proportions and anchors its side groups to the screen edges. Pause menus remain
centered; the original animations and full-screen transitions are preserved.
Memory cards A and B use separate tabs. **GameCube internal resolution** offers 1×, 2×,
3× and 4× rendering; **GameCube frame interpolation** uses the engine's existing
60/120 fps presentation. Both mods preserve saved player choices.

```powershell
python gcnllr/tools/title.py --title title.json package --work-root WORK --output OUTPUT
```

Packages contain compiled code and launcher resources. Players supply their own
disc. Native saves and settings are separate from build output.
Build success does not establish a gameplay or performance Pass.

The shared producer compiles the verified DOL and all 415 REL modules, including
those in the original disc's RELS.arc. Thread continuation and loader bindings
come from the pinned Wind Waker annotations. Older experimental title renderers
are not part of this configuration. See STATUS.md and qa/OWNER-PLAYTEST.md
for integration status and review scenarios.

A `--development` build can run the bounded boot route hidden and muted:

```powershell
python tools/qa_route.py --work-root WORK --disc ORIGINAL.iso --profile NEW_PROFILE --card-fixture CARD.raw
```

It starts the engine's Play entry in the background on a fresh profile with a
copy of the card, applies the field-timed inputs in `qa/outset-native.json` and
writes state, decomp-annotated game state, framebuffer captures and the exit
report under `NEW_PROFILE/qa-route`. These are observations, not a gameplay,
speed or audio pass.

The pinned zeldaret/tww decomp also supplies a structural annotation overlay:
symbol names and extents, section classifications and source-file mappings.
The shared generator checks original object identities and keeps REL locations
module/section-relative. It adds readable comments to generated functions;
it does not replace original code with decompiled C or assert C matching.
To export the metadata from prepared original inputs without building:

```powershell
python gcnllr/tools/title.py --title title.json annotations --work-root WORK --checkout third_party/tww --output WORK/annotations
```

See [the shared overlay documentation](gcnllr/docs/DECOMP-OVERLAYS.md).

---

<p align="center">
  <sub><b>R.A.I.D. — Retro AI Development</b> · a Discord for AI-assisted retro reverse-engineering, decomp &amp; recomp</sub>
</p>

<p align="center">
  <a href="https://discord.gg/Ad9BwSzctP"><img src=".github/raid-discord.png" alt="Join the Retro AI Development (R.A.I.D.) Discord" width="200"></a>
</p>

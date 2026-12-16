# Current integration

2026-12-16: gcnllr main `b1d0e5b` defaults to booting through the disc apploader
without an IPL. The optimized development build loaded a memory-card save
on Outset Island, saved again and showed the new local time on restart.

2026-12-12: engine pin advanced from `7a4697e` to main `28d8750` (GPU-owned
texture copies are the engine default). The candidate below was built at
`545d674`; `28d8750` differs from it in build tools and docs only and has not
been built for this title. `gcnllr/tools/title.py build` is the only build; title.json
`build.selections` declares GPU-owned display and texture copies
(`gx_copies: gpu-owned`), frame packets, one-copy GX, persistent geometry,
visible memory epochs, the native-memory service stack and stack spans. The
optimized development build honours all of them (`GCNLLR_GPU_OWNED_TEXTURES=ON`).
The hidden, muted `tools/qa_route.py` route with the Outset card copy reached
controllable Outset (`sea`, room 44): stick input moved Link, 3,903 GPU texture
hits, zero incompatible or materialized texture copies, 8 GPU readbacks, no
machine, DSP or GX failure. Startup still interprets 2,083,643 CPU
instructions from four low-memory/IPL entries, so the native route is not
accepted. Picture, sound, speed, transitions and saves still need owner review.
The pre-unify firmware module/provider selections are not declared: game
builds do not import the IPL providers that `native-gx-inline`, firmware
spans and bounded timing require (see gcnllr docs/FIRMWARE.md).

2026-12-10: the shared pinned decomp overlay now preserves source-unit ranges,
section classifications and symbol extents for the DOL and all 415 RELs.
Original object identities and range bounds pass the source-only import.
Title-screen models queued in the dedicated 2D draw buffer now use the shared
centered proportion correction. The optimized title-screen visual check passes;
the prior gameplay, pause and transition checks remain accepted.

2026-12-10: the title uses the merged gcnllr function-native producer and shared
HLE configuration used by Prime 2. It declares its verified loader/input/thread
bindings and original REL archive, without the older experimental renderer.
The optimized build reaches Outset through the launcher's normal Play action.
Adaptive widescreen defaults to Fit to screen, with fixed 16:9, 21:9 and 32:9
choices, proportional HUD anchors, and shared menu/map framing and clipping.
The shared launcher provides memory-card A/B tabs, 2×/3×/4× internal resolution
and the existing frame interpolation. The engine pin includes these changes
from its default branch.
Startup interpreter coverage remains incomplete; the gameplay check recorded
no additional CPU interpreter work. Native saves and prior accepted evidence
remain preserved.

The checkpoints below describe older candidates.

# Status

2026-10-28 owner checkpoint: the framework's first-class direct Aurora BIOS
passes the owner's visual/audio/control validation. Resume Wind Waker; broad
BIOS qualification and additional BIOS-only tuning are deferred in
`F:/Projects/gcnllr/docs/DEFERRED-QUALIFICATION.md`.

The direct renderer now passes focused native texture-copy/ownership GPU502
checks, including I4/I8, RGB565/RGBA8, Z16/IA8, CPU overwrites, overlap and RGB8
blending. Framework pin/submodule are updated to candidate `f07bfb9`. The normal
cold title workflow completed at `G:/Temp/Codex/gcnllr-ww504` with guarded
memory, shared native firmware/title CPU, direct composed Aurora and native DSP
HLE. It replaces the cached eager-memory CPU's requirement to materialize every
copy. The accepted BIOS baseline remains retained separately.

The first build stopped after linking because the orchestration checker omitted
two derived host-provider fields. The fix retains the original failed receipt
and profile. An orchestration-only continuation verifies unchanged runtime
sources, inputs, binary hashes and receipts before fresh native boot probes.

Bounded real boot now completes with zero CPU/DSP interpreter execution,
native misses or unsupported operations. Route `ww505-route` loads the existing
Outset save from a copy, reaches real 3D gameplay, and records controller-driven
movement, actual framebuffers and live REL bindings. The source card is unchanged.
This is a functional route check, not steady-state performance or audio
qualification. All 25 title tooling tests and 36 framework orchestration tests
pass. Owner session `ww507-owner` is open with normal window/audio and physical
input restored. A short passive paced sample records 26.216 actual game updates/sec,
52.331 VI fields/sec and 27,961 PCM frames/sec over 20.026 seconds, with 746 new
audio underrun requests. This fails normal speed and audio delivery; the scene
and machine load are uncontrolled, so it establishes no comparative win.
GPU ownership is active: thousands of native texture hits, zero texture-copy
materializations on the observed route, and six total materializations including
explicit captures. Owner observations, area transitions and current-candidate
save/reload remain pending. The historical gameplay measurements below do not
qualify this renderer.

2026-10-26 BIOS service follow-up: the framework now exposes build-time
`--service-stack independent --gx-copies streamed --gx-worker synchronous`
through the title workflow and records the effective translation provider.
Actual GPU contracts and bounded BIOS routes pass, but the owner's BIOS audio
check fails. Short Memory Card cadence checks remain below normal speed and
underrun. This is framework work, with no new Wind Waker performance claim,
title CPU rebuild or framework-pin promotion. See the framework's current
STATUS.md and docs/COOPERATING-SERVICES.md for retained evidence.

2026-10-26 checkpoint: the integrated RecompCore/Aurora route executes actual
reset/IPL, apploader, DOL and live REL bindings with native save loading and
controller movement. Private write-observed REL candidate255 measured 36.875
actual game updates/sec over one 25.46-second interval with no timed audio
underruns. This is provisional and below the required 39/sec headroom; it does
not establish ten-minute gameplay or sustained audio acceptance. The later
native-boundary/target/deadline-cache bundle averaged 27.516 versus 30.527 for
its controls under unequal load. It establishes no gain and is not promoted.
These actual routes have zero CPU/DSP interpreter execution and native misses,
and preserve the source card. Common HLE and AOT DSP, software graphics and
mixed builds have passed bounded real routes; final-candidate substitution
checks remain open.

Normal `--native-rel checked|observed` framework/title wiring now builds both
hosts267/268, and both actual reset-to-gameplay routes269/270 pass with zero
CPU/DSP interpreter execution or native misses and preserved source cards.
The first observed performance interval271 reaches35.261 actual updates/sec
with no timed audio underruns; its controls are resource-held, so comparative
gain is unestablished. These checks reuse CPU253 and retained firmware code.
Cold title generation and the framework pin below still need validation and
an update before delivery. Current source
and evidence details are in the framework's STATUS.md and
docs/PERFORMANCE-BURNDOWN.md. No scheduler performance gain is claimed.

2026-10-24, tracked as central `beads-oib.1`.

- Fresh private repository created; predecessor preserved locally and archived
  remotely as `WindWakerRecomp-old-20261024`.
- Framework pinned to gcnllr `077ba0e`; BIOS and integrated-boot fixes are
  pushed privately.
- The delayed BIOS memory-card audio/frame-time defect is deferred as
  [gcnllr #1](https://github.com/mstan/gcnllr/issues/1). No memory leak established.
- Decomp pinned to zeldaret/tww `98153338`. Actual original DOL and all 415 REL
  SHA-1 identities match its GZLE01 configuration. Imported 76,837 symbols,
  39,319 functions and 5,737 source splits across 416 modules. Section extents
  and declared function/data classifications validate against original headers.
- Fourteen ROM-free annotation/observation checks pass, including section-relative address
  ambiguity, live loader bindings, corrupt extents and incompatible REL layouts.
- Boot observations include actual stage/room and player position reads using
  the verified global symbol and pinned decomp member-offset annotations.
  Invalid state is reported explicitly; controller movement has since been
  observed on Outset as recorded below.
- Cadence tooling reads actual main-loop/game-framework counters derived from
  decomp symbols and source annotations, separately from VI/XFB/host presents.
  Finalization waits for closed frame-time logs and complete native journals.
  Full 3D measurements below fail the normal-speed gate. Frame-gap reporting
  uses the game's 30 Hz update period, with separate 50/66.7 ms counts.
- Integrated native CPU build completed. `ww-integrated002` executes real
  reset/BS1 DMA, retail apploader and native DOL activation at `0x80003140`,
  then binds the guest-loaded native `f_pc_profile_lst` REL. Its complete CPU
  journal has zero interpreter instructions and native misses through field
  2400, but game counters freeze at 119/120: this is a Nintendo-logo stall,
  not normal-speed execution.
- Bring-up isolated a masked DSP external interrupt that was not reconsidered
  after unmasking. The shared runtime fix passes its native/LLE regression
  and advances real boot through Dolby into additional native REL loads,
  including `d_a_tsubo`.
- A GPU write trace then proved heap corruption: the donor's native decoder
  omitted the SDK's special Z16 copy format `0xB`, doubling a texture-copy
  row and overwriting a draw-buffer object. A guarded adaptation fixes the
  decoder; the real-GPU tile-footprint regression fails before and passes
  after the change. Boot passes the former overwrite point.
- The next integration fix accepts the renderer's explicitly classified
  incomplete-quad no-op, rather than treating it as an unsupported draw.
  A real-GPU regression passes. `ww-noop008` now reaches the rendered Wind
  Waker title / PRESS START screen through the real boot path. Its completed
  CPU journal has zero interpreter instructions and zero native misses through
  field 2400. This unpaced diagnostic takes 52 seconds including checkpoints;
  it is not a speed pass. Input-to-gameplay validation comes next.
  Start reaches the native memory-card creation prompt (`ww-start010`);
  annotated state changes from `sea_T` to `Name`, with advancing game counters.
- `ww-card011` creates the game's real save file on a copy of the disposable
  card. It executes 788,832,502 AOT-native DSP instructions with zero DSP
  interpreter instructions/misses and a complete DSP journal, alongside zero
  CPU fallback/misses through field 3300. This is file creation, not saved
  gameplay/reload acceptance.
- `ww-play012` reaches controllable Outset through the actual new-game story.
  Primary-stick input changes Link's observed position and orientation. Native
  pause / Save / Yes reports success. Complete CPU and DSP journals show zero
  interpreter execution and misses, with 5,446,832,680 native DSP instructions.
  `ww-strict013` restarts the strict CPU build from that card, recognizes the
  saved file `A` and returns directly to controllable Outset without the intro.
- Full 3D gameplay speed **fails**: the stopped `ww-strict013` attempt measures
  13.28 game updates/sec, 26.54 VI fields/sec and 14,165 audio frames/sec over
  190.49 seconds, with 13,524 underruns. The 30-second opening story held 29.99
  game updates/sec with zero underruns, but does not qualify heavier gameplay.
  CPU dispatch, older translation and synchronous service costs are being
  profiled. A larger execution quantum alone stays near 12 updates/sec and is
  not adopted as a speed fix. Experimental donor-native CPU integration is in
  progress, not yet pinned or qualified here. No ten-minute normal-speed or
  audible-quality acceptance is claimed.

Local private artifacts remain under `G:/Temp/Codex/gcnllr`. The original disc
is preserved in the archived checkout's `media/GZLE01.iso`; it is not copied
into this repo. Retain the existing BIOS evidence and native cards. Work-root
cleanup must preserve game saves and evidence needed for ongoing bring-up.

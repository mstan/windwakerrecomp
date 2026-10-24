# Status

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
  This has not yet qualified gameplay; invalid state is reported explicitly.
- Cadence tooling reads actual main-loop/game-framework counters derived from
  decomp symbols and source annotations, separately from VI/XFB/host presents.
  Finalization waits for closed frame-time logs and complete native journals.
  No game performance measurement has been taken yet.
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
  gameplay/reload acceptance. No gameplay, audible quality or sustained
  normal-speed qualification is claimed yet.

Local private artifacts remain under `G:/Temp/Codex/gcnllr`. The original disc
is preserved in the archived checkout's `media/GZLE01.iso`; it is not copied
into this repo. Retain the existing BIOS evidence and native cards. Work-root
cleanup must preserve game saves and evidence needed for ongoing bring-up.

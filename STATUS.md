# Status

2026-10-24, tracked as central `beads-oib.1`.

- Fresh private repository created; predecessor preserved locally and archived
  remotely as `WindWakerRecomp-old-20261024`.
- Framework pinned to gcnllr `aaaeea48`; BIOS checkpoint is pushed privately.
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
- Integrated native CPU build is in progress. No new title boot, gameplay,
  save/reload, audio or sustained normal-speed qualification is claimed yet.

Local private artifacts remain under `G:/Temp/Codex/gcnllr`. The original disc
is preserved in the archived checkout's `media/GZLE01.iso`; it is not copied
into this repo. Retain the existing BIOS evidence and native cards. Work-root
cleanup must preserve game saves and evidence needed for ongoing bring-up.

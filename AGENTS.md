# Wind Waker

Work solo. Track substantive work centrally under `beads-oib.1` (GameCube
`beads-dvy`, game `beads-oib`). Read README.md and STATUS.md first.

This is a fresh title on gcnllr. Execute the real reset/IPL, retail apploader,
DOL and guest-loaded RELs. Do not launch a standalone upstream executable as
the deliverable. Keep the optimized defaults and functioning LLE service
implementations interchangeable at build time; follow gcnllr/docs/HLE.md.
Build only through `gcnllr/tools/title.py build`; tuned host choices live in
title.json `build.selections` (GPU-owned copies included). Title tools observe
and qualify; they never build or select providers.
Development interpreter coverage is allowed and must be counted. Accepted
native routes require zero interpreter execution and unresolved native misses.

Use the pinned zeldaret/tww decomp as verified structural annotations. Check
original binary identities before importing metadata. REL addresses remain
module/section relative. Names alone never authorize code generation or HLE.
Keep source provenance, declared extents and source-unit mappings. Do not
claim decompiled source is matching solely because symbol metadata is present.

Original code is MIT; dependencies retain their licenses. Do not commit game
bytes, firmware, generated guest code, captures, user saves or Ghidra databases.
Native memory-card saves must be preserved. Save states are build disposable.
Never crawl drives/project roots. Check storage before large jobs and retain
only requested outputs and reproducible ongoing evidence. Muted automation;
owner-facing QA uses a normal window and normal audio.

The delayed BIOS audio/frame-time defect is deferred as mstan/gcnllr#1.
Do not resume that investigation instead of bringing up Wind Waker unless
the owner redirects work or the defect actually blocks title execution.

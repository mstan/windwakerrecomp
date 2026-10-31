# Provenance

- `gcnllr`: private framework, pinned in `title.json` and the submodule gitlink.
  Its original glue is MIT. Imported LLE/compiler/DSP components include GPL;
  adapted BlueWake/GXCore/Aurora components retain their upstream licenses.
  See `gcnllr/THIRD_PARTY.md` and the dependency license files. GPL reuse is
  owner-authorized. A root MIT license does not relicense the linked product.
- `third_party/tww`: https://github.com/zeldaret/tww, pinned in `title.json`
  and its gitlink. CC0-1.0, full license in `third_party/tww/LICENSE`.
  Used for verified symbol/source/section metadata. Decompiled implementation
  bodies are not currently compiled into this title.
- `PyYAML`: MIT, https://github.com/yaml/pyyaml; used to read DTK metadata.
- `profiles/native-graphics.json`: SDK entry/range/indirect-target metadata
  derived from BlueWake `scripts/windows/native_gx_gen.py` at
  `99ac007bd73477aa617f237c695cc27759135d9f` (GPL-3.0-or-later;
  license in `gcnllr/third_party/bluewake/LICENSE`). Includes original-source
  fingerprints, with no game instruction bytes. Optional and unqualified;
  original operation bodies remain the default without explicit selection.

The retail disc, firmware, native user saves and translated guest program
remain local inputs/outputs. They are never repository content.

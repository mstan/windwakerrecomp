# The Legend of Zelda: The Wind Waker

This title uses the pinned **gcnllr** engine, its recomp-ui launcher, build entry
and packager. This repository supplies the original disc identity, title data,
art and game-specific hook bodies. Function-native execution with shared HLE memory, graphics and sound services
is the default. Any instruction fallback or native miss is a reported coverage
gap, not an accepted native route.

Supply your original GZLE01 USA revision 0 disc and GameCube firmware directory containing
`ipl.bin`. Native HLE sound needs no additional firmware. Original files
are read-only inputs.
Generated code and build output stay outside the source tree.

```powershell
git submodule update --init --recursive
python gcnllr/tools/title.py --title title.json build --disc ORIGINAL.iso --bios FIRMWARE --work-root WORK --cache SHARED_CACHE --jobs 8 --quality release
```

The engine fetches pinned annotation/compiler source and derives its inputs.
Windows uses MinGW-w64. Use optimized Release builds for every owner review
and player package. The quick configuration is for agent engineering only. `--development` explicitly
adds development diagnostics; player builds have rings/listeners off.

Open the title executable in `WORK/launcher`. Choose the original disc and IPL,
then **Play**. The launcher remembers player settings and preserves native
memory-card progress. Its **Mods** page offers the features supported by the
prepared runtime. Widescreen defaults to **Fit to screen**, with fixed 16:9,
21:9 and 32:9 options. It widens the camera view, keeps the HUD at its original
proportions and anchors its side groups to the screen edges. Pause menus remain
centered; the original animations and full-screen transitions are preserved.
Memory cards A and B use separate tabs. **Internal resolution** offers 2×,
3× and 4× rendering; **Frame interpolation** uses the engine's existing
60/120 fps presentation. Both mods preserve saved player choices.

```powershell
python gcnllr/tools/title.py --title title.json package --work-root WORK --output OUTPUT
```

Packages contain compiled code and launcher resources. Players supply their own
disc and firmware; native saves and settings are separate from build output.
Build success does not establish a gameplay or performance Pass.

The shared producer compiles the verified DOL and all 415 REL modules, including
those in the original disc's RELS.arc. Thread continuation and loader bindings
come from the pinned Wind Waker annotations. Older experimental title renderers
are not part of this configuration. See STATUS.md and qa/OWNER-PLAYTEST.md
for integration status and review scenarios.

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

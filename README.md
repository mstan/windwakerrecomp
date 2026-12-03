# The Legend of Zelda: The Wind Waker

This title uses the pinned **gcnllr** engine, its recomp-ui launcher, build entry
and packager. This repository supplies the original disc identity, title data,
art and game-specific hook bodies. Native execution is the default; counted
instruction fallback continues when compiled code is unavailable.

Supply your original GZLE01 USA revision 0 disc and GameCube firmware directory containing
`ipl.bin`, `dsp_rom.bin` and `dsp_coef.bin`. Original files are read-only inputs.
Generated code and build output stay outside the source tree.

```powershell
git submodule update --init --recursive
python gcnllr/tools/title.py --title title.json build --disc ORIGINAL.iso --bios FIRMWARE --work-root WORK --cache SHARED_CACHE --jobs 2
```

The engine fetches pinned annotation/compiler source and derives its inputs.
Windows uses MinGW-w64. Local builds use the quick configuration; add
`--quality release` for an optimized package build. `--development` explicitly
adds development diagnostics; player builds have rings/listeners off.

Open the title executable in `WORK/launcher`. Choose the original disc and IPL,
then **Play**. The launcher remembers player settings and preserves native
memory-card progress. Its **Mods** page offers the features supported by the
prepared runtime. Widescreen, where supported, defaults to Fit to screen.

```powershell
python gcnllr/tools/title.py --title title.json package --work-root WORK --output OUTPUT
```

Packages contain compiled code and launcher resources. Players supply their own
disc and firmware; native saves and settings are separate from build output.
Build success does not establish a gameplay or performance Pass.

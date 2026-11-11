# Native J3D packet provider

This experimental GZLE01 revision 0 provider reads live material/shape packets,
instance poses and material values and submits native resource draws through
the shared core's J3D C API. Its object layout annotations come from the pinned
CC0 decompilation; the glue is original MIT code. Verify the original DOL and
annotation identities in `title.json` before installing an entry hook.

The current binding handles LightOn/TevBlockPatched materials and ordinary,
immediate and concatenated-view rigid/weighted matrix palettes. Unsupported
classes, structural per-shape overrides, CPU-deformed geometry, NBT scaling and
inherited shape matrices fail explicitly.

Call `capture_diff` at the material-diff boundary to retain typed values
for each shape instance. Capturing a shared material later, at draw time or
after a frame, can read another instance's values. Per-shape diffs require a
matching snapshot and reject structural changes outside the supported family.
Only rows updated by the original diff flags override the asset values;
material-color updates preserve the asset's ambient colors. `capture_material`
remains available for component probes that explicitly supply all inputs.

`tools/native_renderer.py` builds an experimental CPU module with whole-function
entries at `J3DMaterial::diff` and `J3DMatPacket::draw`, plus a model-data lifetime
observer. It verifies the original DOL, annotation extents, prepared CPU headers
and sources before overlaying three generated chunks. The original CPU module
and generated sources remain unchanged. The selected family is one explicitly
identified rupee BDL; other families use the visibly counted original path.
Failures within the selected family are terminal. No native geometry/material
commands are emitted through GX, and no interpreter fallback is installed.

The machine-owned graphics callback completes earlier guest FIFO work through
the existing physical ring and CP owner before native submission. A partial
32-byte gather burst receives separately counted NOP alignment. This is an
explicit mixed native/original slice, so whole-frame FIFO elimination is not an
acceptance claim. Guest J3D pointers and caches are published at draw return;
model-data destruction invalidates imported resources. Rebinding the module
clears provider resources and typed instance captures. The native reset host
currently has no user save-state interface.

The separate original renderer remains the build-selected reference. Linking
the overlay does not establish route, image or performance acceptance; use the
same host renderer and copied native card for the native/original comparison.

For component builds, configure this directory with `GC_WII_CORE_DIR` pointing
to the shared core containing `include/gcnllr/native_j3d.h`.

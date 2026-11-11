# Native J3D packet provider

This experimental GZLE01 revision 0 provider reads live material/shape packets,
instance poses and material values and submits native resource draws through
the shared core's J3D C API. Its object layout annotations come from the pinned
CC0 decompilation; the glue is original MIT code. Verify the original DOL and
annotation identities in `title.json` before installing an entry hook.

The current binding handles LightOn/TevBlockPatched materials and ordinary,
immediate and concatenated-view rigid/weighted matrix palettes. Unsupported
classes, structural per-shape overrides, CPU-deformed geometry, NBT scaling and
inherited shape matrices fail explicitly. It is not enabled in the normal title
producer and does not yet replace the original function in a running game.
Guest-side J3D material-list construction also still needs replacement before
the full native renderer contract can pass.

Call `capture_material` at the material-diff boundary to retain typed values
for each shape instance. Capturing a shared material later, at draw time or
after a frame, can read another instance's values. Per-shape diffs require a
matching snapshot and reject structural changes outside the supported family.

The consumer owns coherent memory reads, resource lifetimes and game-visible
side effects at the replacement boundary. Call `forget_resource` before freeing
an asset or reusing its address, and rebuild the provider on state restore.
Do not install this as a whole-function hook until the remaining boundary side
effects and inherited graphics state have been qualified against the original.
The separate original renderer remains the build-selected reference.

For component builds, configure this directory with `GC_WII_CORE_DIR` pointing
to the shared core containing `include/gcnllr/native_j3d.h`.

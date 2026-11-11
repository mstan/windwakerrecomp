/* SPDX-License-Identifier: MIT */
#ifndef WW_NATIVE_J3D_ENTRY_H
#define WW_NATIVE_J3D_ENTRY_H
#include "core/cpu.h"
/* 1: entry completed (or yielded at its original PC); 0: explicitly unselected
 * family, so the separately retained original body runs. A selected failure
 * terminates the candidate with a diagnostic rather than invoking that body. */
int ww_native_j3d_entry(CPUState*,u32 entry);
#endif

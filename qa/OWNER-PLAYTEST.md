# Wind Waker owner check

Use the current prepared candidate in a normal window with normal audio.
The game starts through the actual BIOS/disc boot. Its memory card is a copy;
source saves are preserved. This check starts once the prepared game is ready.

1. Move Link and rotate the camera. Check that controls feel responsive.
2. Look around and listen to music and effects. Note visible errors, stutter,
   slow simulation or crackling audio.
3. Enter and leave a nearby area.
4. Save through the game's menu. Close normally, relaunch the same playtest
   session, and load that save.

Use the connected controller. Keyboard fallback: arrows move, I/J/K/L control
the camera, X is A, Z is B, Enter is Start, S/D are L/R and A is Z.

Report pass/fail and a short note per item. Prepared sessions keep local
`owner-validation.json` observations; a visual pass is not automatically a
save/reload pass. Broader BIOS checks are deferred.

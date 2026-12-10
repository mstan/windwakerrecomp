# Wind Waker owner check

## Title-screen proportions

At the title screen, use Fit to screen in a wide window. The Zelda logo, boat
and clouds around the logo should retain their original proportions and stay
centered while the background fills the screen. Resize the window and enter
the file-selection screen; title artwork and menu text should remain aligned.
This is a separate check from the already accepted gameplay, pause and area
transition behavior.

## Adaptive widescreen candidate

Use the native review selector for separate results. Check Fit to screen first:
resize the window and look for additional world content with proportional HUD
icons and text. Then try fixed 16:9, 21:9 and 32:9 in Mods.

For each mode, open and close both pause pages several times, switch pages, and
return to gameplay. Enter and leave a nearby building or area. HUD groups should
keep their anchors throughout their animations, menus and maps should remain
aligned with their cursors, and fades should cover the whole screen. Report
clipping, stretching, misplaced elements or a layout that changes after closing
a screen.

## Original migration check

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

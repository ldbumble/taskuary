# intent-box recording — what was seen (second take, after the fix)

Branch `origin/intent-box` at 64b3bab (the fix on top of 431eb78, 4bdabf9), `taskuary --demo` on :8742, 1280x800, typing 120 ms/key.
Recorded with `website/browser/recorder.mjs` (Chrome screencast, every paint) by `record.mjs` here; `intent-box.mp4` is those frames
at their real spacing, re-encoded H.264 30 fps, 40.2 s. Captions: `intent-box.srt`.

**Chips come from a stand-in model.** No AI key exists in this environment. The demo's own scripted suggester (`demo._suggest`)
answered every `/api/suggest`, wrapped by a launcher outside the repo so it answers after ~150 ms. No product code was changed for it.

`record.mjs` now also samples every paint (requestAnimationFrame) and keeps each change: chip count and words, the chip row's top,
New's card bottom, and the Settings engine picker's top - in `log.json` (not committed; the numbers below are from it).

Timeline: (a) New 0–13.9 s · (b) task chat 13.9–23.1 s · (c) Settings 23.1–40.2 s.

## The first take's findings, now
1. **Chips clear New's card** — row top 237 px, card bottom edge 231 px, every frame chips showed (shot 1). Fixed.
2. **No blank beat after a take** — Tab (4.08 s): 3 chips → the 2 others stand at once → the answer arrives with the same words, nothing
   moves. Click (6.00 s): 2 → 1 standing → 6.28 s the new pair replaces it in place. Chat Tab (18.77 s): 3 → 2 standing. In no frame
   were the chips gone between the take and the answer. Fixed.
3. **Nothing after Enter** — 10.28 s: chips go with the send and stay gone, including when the demo refuses the start and puts the words
   back (shot 4: the red demo line is uncovered). Chat: chips gone at the send (19.49 s). Fixed.
7. **Settings order** — `suggest_on`, `suggest_engine`, then `intent1_key`, `intent1_url`, directly under the picker, only while Intent-1
   is picked (shot 6); own AI: the key and address are gone. Fixed.
8. **Settings does not move on a pick** — picker row top 552 px before and after Intent-1, 371 px before and after the pick back to own
   (the script had scrolled to the key in between); select width 262 px throughout. Fixed. Found while fixing: once the rows came and went,
   the chat's hold on the card snapped the page 181–430 px back to an older place; that is fixed in the same commit.

## Still there (honest)
- **One-frame "Working…" on New's Enter** (10.31 s, ~50 ms): the line is drawn as a chat bubble before the demo's refusal restores the
  box. The demo refusing `/api/start`, not the chips (finding 3/4 of the first take).
- **The task does not start in the demo** — `/api/start` is not a demo-allowed write, so scene (a) ends on the refusal.
- **Settings, back to own AI:** the two rows go and blank room stays under the page's last row while it is scrolled to its foot - the cost
  of the picker not moving; it goes when the page grows or he scrolls. The open MUI menu fades over it for ~150 ms.
- One paint sample at the pick back to own read the picker 181 px low for a single requestAnimationFrame before the hold put it back;
  the painted screencast frames (36.46–36.61 s) show it never moved - a layout read before the paint, not a visible jump.
- Stand-in chips are not always sensible (chip text is appended, never inserted); the chat's own scroll after a send (finding 6) was
  not looked at here.

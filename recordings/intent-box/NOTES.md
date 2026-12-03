# intent-box recording — things picked inline as tokens (third take)

Branch `origin/intent-box` at aaf16e6 (d94968f, then the fixes this walk found), `taskuary --demo` on :8742, 1280x800, typing 130 ms/key.
Recorded with `website/browser/recorder.mjs` (Chrome screencast, every paint) by `record.mjs` here; `intent-box.mp4` is those frames at
their real spacing, re-encoded H.264 30 fps, 29.6 s. Captions: `intent-box.srt`.

**The ranker is a stand-in.** No TypeSafe key exists in this environment. A launcher outside the repo replaced `jev.ask` with an answer
after ~200 ms (0.70 for an act a typed word starts, 0.28 for a person, 0.08 for a task or note, 0.03 otherwise - the shape of the owner's
measured `email er`: Email 0.70, Erin Blake 0.28), reported a TypeSafe card so the ranker is used, and kept Settings from saying there is
no card. No product code was changed for it. What the real Jev keeps or drops is not in this video: run `tools/suggest_bench.py` on his
machine for that.

`record.mjs` samples every paint (requestAnimationFrame) and keeps each change - the list's rows, its top and left, the tokens, how far
the token layer stands from the box, the box's words - in `log.json` (not committed; the numbers below are from it).

Timeline: (a) New 0–10.9 s · (b) task chat 10.9–24.3 s · (c) Settings 24.3–29.6 s.

## What it shows
- **'/' lists acts, only what the demo's connections take** (shot 1): Email, Message on Northwind Teams, Create/Close issue on GitHub,
  Message on WhatsApp, Post on LinkedIn, Schedule a meeting, Report, Dashboard, Routine. `/po` narrows to Post on LinkedIn; Enter, while
  picking with '/', puts it in.
- **'@' lists people with their addresses**, latest correspondents first (shot 2); `@ma` → Marcus Reed, Tab puts him in (shot 3).
- **A token is one unit**: Backspace takes the space after it, the next Backspace the whole "Marcus Reed" (shot 4, 8.67 s).
- **`email er` in a task's chat** (shot 5): Email and Erin Blake at once (12.84 s, plain match), the same two after the pause in the
  stand-in's order. A click on Email: "email" becomes [Email], the list is Erin Blake alone; a click on her: [Email] [Erin Blake] (shot 6).
- **Enter carries the tokens** (23.35 s): the POST is `{"text": "Email Erin Blake the signed audit list", ..., "picked": [{"kind":
  "action", "id": "email"}, {"kind": "person", "id": "eblake@northwind.example"}]}`; his bubble reads his words alone (shot 7). The demo
  runs no agent, so the facts the agent would hear are pinned by `tests/test_suggest.py` (the real road, no mocks), not shown here.
- **Settings** (shot 8): Suggestions, Next words from (nothing - things only, by default), Ranked by (TypeSafe Jev).

## Found in the first two takes, fixed in aaf16e6
1. **A blank frame at `email e`** — the page asked with the caret where it stood before the key (after the space), got nothing, and the
   list blinked off for one paint. The caret is now read off the box. This take: Email stands through every key of `email er`.
2. **The list slid right with every key** (left 598→638 px over `email er`). It now stands at the start of the words it is for: left
   591 px from `em` to `email er`.
3. **The list went at the space and came back with the next letter** — past a space the act a whole word named stays offered.
4. **Titles under prose**: typing "the signed audit list" brought up task titles under `th`, `sig`, `aud`, `li` and took them away at the
   next key. Tasks, files and notes now come only with the pause, from four letters, and never the task the box is in.
5. **The token chips stood a line below the words** (first build, found before recording): the layer is placed by where both stand on
   screen. Every paint of this take: layer offset 0 px.

## Still there (honest)
- **One flash in prose**: at "audit `li`" the list showed Post on LinkedIn for ~150 ms (19.36–19.51 s) and went at the next key. An act or
  a person is still offered at once from two letters (`er` must find Erin); the real Jev at the pause decides whether anything stays.
- **The picked word is replaced by the thing's own name**: "email" becomes "Email", "er" becomes "Erin Blake" - the token is the thing.
- In New the demo refuses `/api/start`, so Enter there was not recorded; the same `picked` rides New's start (tested in node and python).
- A pick made from a list that is a key behind uses the words it matched, found again before the caret; not seen to misplace here.

# intent-box recording — what was seen

Branch `origin/intent-box` (431eb78, 4bdabf9), `taskuary --demo` on :8742, 1280x800, typing 120 ms/key.
Recorded with `website/browser/recorder.mjs` (Chrome screencast, every paint) by `record.mjs` here; `intent-box.mp4`
is those frames at their real spacing, re-encoded H.264 30 fps, 40.7 s. Captions: `intent-box.srt`.

**Chips come from a stand-in model.** No AI key exists in this environment. The demo's own scripted suggester
(`demo._suggest`, which the branch's bench used) answered every `/api/suggest`, wrapped by a launcher outside the
repo so it answers after ~150 ms (measured: 161 ms server-side). No product code was changed.

Timeline: (a) New 0–13.8 s · (b) task chat 13.8–23.1 s · (c) Settings 23.1–40.7 s.

## Works as described
- Chips appear ~250 ms after the last keystroke, no spinner; the prompt box never moved (top/height measured
  identical before and after chips, in both boxes).
- Tab took the first chip (`reply to Erin` → `reply to Erin Blake`); click on the second appended it; Esc hid them.
- Enter sent exactly the box: the POST body's `text` equalled the box word for word.
- Task chat: chips drawn above the box (lower half of the window), nothing covered; Tab took one; Enter sent it.
- Settings shows the switch and the engine select; Intent-1 picked and back to own AI both took (a "Changed" note
  appeared and went).

## Findings (frame by frame)
1. **Chips straddle the New card's bottom border** (frames 60–149, shots 1–2): the card's outline line runs through
   the middle of the chip row. Looks clipped/overlapping rather than placed below the card.
2. **Blank beat after every take**: after Tab or a click the chips vanish and a fresh set arrives ~250–300 ms later
   (4.13→4.38 s, 6.03→6.33 s, 18.8→19.1 s). Expected from the design (new box = new ask), but it reads as a flicker.
3. **After Enter, chips come back and cover the demo's error banner** (10.33→10.38 s, shot 4): the demo refuses to
   start a task, the line jumps into a chat bubble with "Working…" for one frame (~50 ms), then the box is restored —
   and the old chips are redrawn on top of the red "This is the demo…" line, hiding its first half.
4. **The task does not start in the demo** — `/api/start` is not a demo-allowed write, so scene (a) ends on the
   refusal, not a started task. Shot 4 is named for that.
5. **The stand-in's chips are not always sensible**: in the task chat "loop in Erin on" got "Blake" appended to the
   end (seen in a trial take; the final take types "loop in Erin" instead). Chip text is appended, never inserted.
6. **Task chat order**: after send, the demo's agent reply is drawn above his own line, which sits as a pending pill
   at the foot (19.57 s), and the thread scrolls a second time ~0.5 s later (20.12 s) — a small jump. Demo/chat
   behaviour, not the chips', but visible in the take.
7. **Settings layout**: "Suggestions come from" sits *above* its own on/off switch, and "Intent-1 key" / "Intent-1
   self-hosted address" sit four rows higher, separated by the embedding/semantic-search knobs. Picking Intent-1
   reveals nothing new — the key field is always there, so the video has to scroll up to show it.
8. **Settings jumps on pick**: the select narrows from "your own AI - the quick model" to "Intent-1 (MagicX)", and the
   "Changed - the default is…" note pushes the description onto a new line; both shift on every change. The open
   menu covers the switch row while open.

# Prompt pills - design mock and spec

A **look** to approve, not the engine. `mock.html` plays it in a browser (open it from this folder; it links the
app's own `website/src/fonts.css`, `appTheme.css` and `generalWorkspace.css`, and copies `AgentSummary.OneBox`'s
markup - paperclip, words, mic, Send - so the box is the app's box). Everything new is an `.ip-*` rule in that file.
People and tasks are the repository's stand-ins.

| file | what |
|---|---|
| `intent-pills.mp4` | the whole take, 1440x900, 60 fps, ~31 s |
| `intent-pills-zoom.mp4` | the chat's foot and the box, ~1.9x, 1920x1080 |
| `frames/1..6-*.png` | key frames at 2x |
| `record.mjs` | `node recordings/intent-pills/record.mjs` remakes all of the above (needs ffmpeg) |

## What the owner sees

1. **Pills rise while he types.** A row of fully rounded choices floats **8 px above the box**, left edge on the
   words' left edge. Mixed kinds, in this order: acts, people, tasks; at most 5 (6 for an `@`/`/` list).
   The first is **lit** - it is what Tab takes.
2. **The ghost.** After the caret, the lit choice is drawn **as a pill**, dashed and muted, with its key on it
   (`Tab`, or `↵` in an `@`/`/` list). The words it would replace get a faint wash, so he sees what goes.
3. **Tab** turns the ghost into a **solid chip** inside his words, in place of the words it matched, followed by
   one space. A space he types straight after it is that space (never two).
4. **Backspace** right after a chip takes the chip whole (chip and its space, one press).
5. **`@`** at a word's start lists **people only**; **`/`** lists **acts only**. Arrows move the light (↑↓ and ←→,
   wrapping); **Enter picks** from such a list. Otherwise Enter sends. **Esc** closes the row.
6. **Enter sends**: his line goes up as his bubble with the chips kept (a size down), the box empties, and the
   agent's turn with its working line ("Drafting an email to Erin Blake…") is under it **at once**.

## Kinds

| kind | pill icon (20 px well) | chip in the box | chip colours (bg / border / ink) |
|---|---|---|---|
| act: Email | envelope (Material Mail) | `✉ Email` | slate `#e4e9ee` / `#cbd4dc` / `#41525f` |
| act: Post | the network's logo glyph (LinkedIn "in", 18 px rounded square `#0a66c2`) | `in Post on LinkedIn` | slate |
| act: Schedule | calendar (Material CalendarMonth) | `▦ Schedule` | slate |
| act: Reply, Remind me | reply arrow, bell | | slate |
| person | initials avatar circle, the person's own colour, white 10 px initials | `(EB) Erin Blake` | sage `#e5ece2` / `#c4d2c0` / `#3f5943` |
| task | `#` in IBM Plex Mono on brass; its ref (`TQ-0031`) after the title, mono 10.5 px muted | `# Erin's vendor review` | brass `#ede7da` / `#d8ccb4` / `#5f5440` |

The tints are the app's own STATUS palette (`theme.jsx`: working slate, you sage, info brass) - no new colours.

## Sizes

| part | size |
|---|---|
| row pill | 28 px high, radius 999, padding 0 11 0 4, gap 6 between, 12.5 px / 500, bg `#fffdfb`, border `#e1dcd5`, shadow `0 1px 2px rgb(38 37 33/.06), 0 2px 6px rgb(38 37 33/.05)` |
| lit pill | border `#9fb0bf`, bg `#f4f6f8`, ring `0 0 0 3px rgb(85 105 122/.13)`. **Same width as unlit** - no key inside it, so lighting another never shifts the row |
| hint | right end of the row, 11 px `#a09b92`: "Tab takes the lit one · ↑↓ move · Esc" (or "↵ picks the lit one…") |
| chip in the box | 20 px high, line-height 18, radius 999, padding 0 7 0 3, 12.5 px / 500, icon 14 px; `display: inline-block` so its words share his words' baseline |
| chip in his bubble | 19 px high, 12 px |
| ghost | as the chip, but 1 px **dashed** `#c3bcb1`, ink `#9a958c`, icon well `#efece6`, keycap 9 px mono |
| wash on replaced words | `#efe9dd`, radius 4 |

**The box never changes height.** The words' line is 20 px and a chip is 20 px; the box stays 48 px tall (measured: 48 px in every state, empty to six pills) with chips,
ghost or pills. The row is `position: absolute` over the chat's foot; the chat keeps a
46 px bottom pad all the time (the pill lane), so pills never cover its last line and nothing moves when they come.
Nothing is drawn over the box's border.

## Timings (ease `cubic-bezier(.2,.7,.2,1)`)

| what | how |
|---|---|
| a pill arriving | opacity 0→1, translateY 6 px + scale .96 → none, **160 ms**, staggered 30 ms per pill |
| a pill leaving | opacity →0, translateY 4 px + scale .94, **90 ms** ease-in, where it stood |
| pills that stay | glide to their new place (FLIP), **160 ms**, waiting 70 ms for a leaving pill so they never overlap it |
| lit moves | background / border / ring, 160 ms |
| ghost | fades in from 3 px left, 160 ms; not replayed when the lit choice is unchanged |
| chip born on Tab | scale .86→1, opacity .2→1, 160 ms |
| his line into the chat | rises 10 px and fades in, 180 ms; the working line in the same frame |
| caret | steady while typing, blinks (1.06 s) after 500 ms idle |

## Matching in the mock (stand-in only - the engine run decides the real one)

Free typing: the caret's word (2+ letters) offers anything whose name starts with it; the word before it may still
offer an **act** ("email er" offers Email, Erin Blake, Erin's vendor review). `@`/`/` switch to one kind. This is a
word-prefix list so the video is deterministic; per CLAUDE.md the real choices are the model's reading, not a word
list.

## Notes for the build

- Keys belong to the box only while a row is up: Tab with no row keeps its normal meaning; ↑↓ with no row are the box's.
- The chips should go to the agent as what they are (an act, a person's address, a task id), with his words around them.
- The phone: the row scrolls sideways inside its lane rather than wrapping (not shown in this mock).

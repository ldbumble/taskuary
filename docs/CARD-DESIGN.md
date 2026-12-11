# Card design: the standard

Everything an agent sets down in the chat stands in one frame (`.tq-turn-frame`, `website/src/Artifact.jsx`). That includes an action card, a question card, a file it made and a view it drew. This page is the visual standard for that frame and everything inside it. It covers **presentation only**: what a press does, when a card appears and how it holds the agent are fixed by `CLAUDE.md` → *The basic interactions (locked)*, and nothing here changes them.

The owner's taste decides every tie: quiet surfaces, serious copy, no decoration, nothing that jumps or flickers. The aim is a card he can read at a glance. It should be obvious what it is, what will happen, and what he can change.

## Where the numbers come from

I read these sources for this standard on 2026-12-11:

- Anthropic's frontend-design skill: `anthropics/skills`, `skills/frontend-design/SKILL.md`
- Vercel's Web Interface Guidelines: `vercel-labs/web-interface-guidelines`
- GitHub Primer typography: primer.style/foundations/typography
- WCAG 2.2: 1.4.3 contrast, 1.4.11 non-text contrast, 2.5.8 target size, 2.4.11 and 2.4.13 focus
- Nielsen Norman Group on radio buttons and checkboxes, on button states, and on OK/Cancel order
- Material 3 card, button and state-layer tokens
- Apple's Human Interface Guidelines on buttons
- Refactoring UI on hierarchy, greys and borders

## The ten rules

1. **One frame, one voice.** Every card is the same surface:
   - frame: `--tq-frame-bg`, a 1px `BORDER` hairline, 12px corners and the one soft shadow
   - padding: 12px top and bottom, 14px at the sides
   - head: one title line
   - body: content
   - foot: the press row

   No card kind gets a frame of its own, and no card is drawn inside a second bordered box.
2. **A 4px grid.** Use only 4, 8, 12, 16 and 24px for gaps and padding. Inside a card the steps are:
   - 4px within a group, such as a label and its value
   - 8px between rows of one group
   - 12px between head, body and foot

   Never 6, 10 or 14 inside a card, except the frame's own 14px sides.
3. **Four type sizes, three weights.** Plex is loaded at 400, 500 and 600 only. A 700 is smeared by the browser, so it is never asked for.

   | role | size | weight | colour |
   |---|---|---|---|
   | title | 14px | 600 | INK |
   | body | 13px / 1.5 | 400 | INK |
   | label, meta | 12px | 500 | FAINT, or DIM where it must be read |
   | fine print | 11.5px | 400 | FAINT; only for a count, a time or a fold press |

   Code is 12px Plex Mono. Use sentence case throughout: no capitals, no letter-spacing.
4. **Colour carries a role, never decoration.**
   - Text: three greys, INK > DIM > FAINT.
   - One accent (slate) for the one press and for links.
   - Oxblood only for a failure or a destructive no.
   - Green only for a done tick.

   Every state says a word as well as a colour. Body text contrast is at least 4.5:1. Borders that mark a control are at least 3:1 against the card, or the control also carries a label that says it is one.
5. **One filled button per card.**
   - The filled button is the press, named by what it does: Send, Post to LinkedIn, Delete 3 files.
   - Other presses are outlined.
   - Dismiss is a text button.
   - A no in red is a red text button.

   Buttons sit at the card's left in reading order, primary first. Every button is 32px tall (WCAG target size 24px, plus room) and keeps its label on one line.
6. **Constrained or free answers look different.**
   - **Choices** are full-width option rows, one per line. Each row has a radio or check glyph at its left edge and its number. The whole row is the hit target and is at least 32px tall. Picked, the row is filled with the accent and the glyph is checked.
   - **Free words** go in the one prompt box. It sits under a label that says *"Your answer"*, so a box never stands unexplained.
   - Once settled:
     - every option stays, greyed, and the chosen one keeps its glyph and a ✓
     - a free answer is shown as his words in body ink, under the question
6a. **A question is a question.** The question line is 13px/600 INK, with 4px to its first option. Questions on one card are separated by 12px. No option is preselected, because a default would be a guess entered as his answer.
7. **An email reads like a mail client's preview.**
   - Header rows sit in a two-column grid: labels (To, Cc, Subject) right-aligned in FAINT 12px; values in INK 13px.
   - A hairline divides the header from the body.
   - The body is 13px/1.5 and wraps at its words, never sideways.
   - Attachments are chips: name and size.
   - Editable fields look exactly like the read ones. The only differences are a dashed underline on hover or focus, and the caret.
8. **Data is set for reading numbers.**
   - Numbers use tabular figures and are right-aligned under right-aligned headers.
   - Headers are 12px/500 DIM in sentence case.
   - Rows are separated by hairlines, not stripes.
   - JSON is shown as a key and value grid, with monospace only for raw values. Deep levels are folded.
   - A chart has explicit dimensions, so nothing moves while it draws.
9. **States, each with a word.**

   | state | what the press row shows |
   |---|---|
   | **waiting** | full contrast; the one press lit |
   | **working** | a spinner and "Sending…", in the place of the press row |
   | **done** | every press it had, greyed; the one taken drawn pressed with a ✓ and its word; where it went |
   | **failed** | the presses still live; one oxblood line saying why; Why opens the whole reason |
   | **set aside** | every option greyed in place; one line saying why |

   A card never changes its size or its rows between these states (`test/cardBox.test.mjs`).
10. **Focus is visible, and nothing moves by itself.**
    - Focus is a 2px accent ring with 2px offset, on `:focus-visible` only.
    - Transitions are 100–200ms, on colour, opacity and transform only, and none under `prefers-reduced-motion`.
    - No entrance animation and no hover lift.
    - A card is never re-laid out after its first paint. Media and charts are sized before they load.

## Anatomy, top to bottom

```
┌──────────────────────────────────────────────────┐  12px radius, 1px BORDER, soft shadow
│ [face] Title, 14/600 INK            ⧉ copy        │  head: sticky, 12px under it
│        meta line, 12 FAINT                         │
│ ┃ agent's note, 12 DIM italic, 2px rule            │  why (optional), 8px under it
│ To      Erin Blake <erin@northwind.example>         │  fields: 12px labels, 13px values
│ Subject The ledger portal is live Monday           │
│ ───────────────────────────────────────────────── │  hairline
│ Body text, 13/1.5 ...                              │
│                                                    │  12px
│ [ Send ]  ( Edit to )  Dismiss      one-line note  │  press row, 32px buttons, 8px gaps
└──────────────────────────────────────────────────┘
```

## Tokens

These tokens already exist. Use them; never add a raw hex code to a card.

| token | role |
|---|---|
| `INK` `--tq-text` | titles, body, values |
| `DIM` `--tq-secondary` | secondary text that must be read: a note, a sent line |
| `FAINT` `--tq-muted` | labels, meta, counts |
| `BORDER` `--tq-border` | hairlines, the frame's edge, an outlined button |
| `ACCENT` / `--tq-link` | the one press, links, focus ring, a picked option |
| `ALERT_INK` `--tq-danger` | failure text, a red no |
| `--tq-ok` | the done tick |
| `--tq-inset` | a code block, a picked file row, hover |
| `--tq-frame-bg` | the card's surface |

## What a judge checks on every screenshot

- Is it clear in one second what this card is and what its one press does?
- Is there exactly one filled button? Do the others read as lesser?
- Do all gaps land on 4, 8, 12 or 16px? Does anything collide or float?
- Is every bold a 600? Is there any all-caps, any stray middle dot, any arrow decoration?
- Choices or free text: is it obvious which, and where to type?
- Settled: are all options still there, greyed, with the one taken marked and its result said?
- Narrow (430px): does nothing overflow the card, and does no button wrap onto two lines?
- Dark: is every text still readable, and does the card stand off the chat?

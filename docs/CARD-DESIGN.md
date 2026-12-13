# Card design: the standard

Everything an agent sets down in the chat stands in one frame (`.tq-turn-frame`, `website/src/Artifact.jsx`). That includes an action card, a question card, a file it made and a view it drew. This page is the visual standard for that frame and everything inside it. It covers **presentation only**: what a press does, when a card appears and how it holds the agent are fixed by `CLAUDE.md` → *The basic interactions (locked)*, and nothing here changes them.

Pictured: the first pass in [card-design/](card-design/README.md), and the second (the pressed button is the result) in [card-design-2/](card-design-2/README.md).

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
   - frame: `.tq-turn-frame`, with `--tq-frame-bg`, a 1px `BORDER` hairline, 12px corners and the one soft shadow
   - padding: `.tq-card-pad`, 12px top and bottom, 16px at the sides
   - head: one title line
   - body: content
   - foot: the press row

   An action card's head and foot are ruled off by a hairline the card's full width (15px title in the head; the presses in the foot, one
   height in every state). No card kind draws a frame of its own. A card inside a card (a row of a bulk card opened to review, a tab of a set) lies flat: no second border, only a rule at its side.
2. **A 4px grid.** Use only 4, 8, 12, 16 and 24px for gaps and padding:
   - 4px within a group (a label and its value, a question and its first choice)
   - 8px between rows of one group and between buttons
   - 12px between head, body and foot, and between questions
3. **One title, one body, one label.**

   | role | size | weight | colour | where |
   |---|---|---|---|---|
   | title | 14px / 1.35 | 600 | INK | `.tq-card-title`: every card's head, a file's name, a view's title and its blocks' heads |
   | body | 13px / 1.5 | 400 | INK | |
   | label, lead, meta | 12px | 500 | FAINT for a label; DIM for a lead line that must be read | |
   | fine print | 11.5px | | FAINT | only for a count, a time or a fold press |

   Code is 12px Plex Mono. Use sentence case throughout: no capitals, no letter-spacing ("Cc", never "CC").
4. **Colour carries a role, never decoration.**
   - Text: three greys, INK > DIM > FAINT.
   - One accent (slate) for the one filled press, links, focus and a picked choice.
   - Oxblood only for a failure.
   - Green only for a thing that went (the ✓ mark).
   - Amber (`--tq-warning`) only for a flag to check before the press (an address guessed).

   A lead line is never green. A no is never red. Text is at least 4.5:1 against its surface.
5. **One filled button per card.**
   - The filled button is the press, named by what it does: Send, Post to LinkedIn, Send 3 emails. It is a size up from the rest (32px, 13px
     type) so it reads as the card's action.
   - Other acts are text presses in INK, a step quieter (the judge, 2026-12-13: outlined, Connect and Copy pulled the eye from the press).
   - A no (Dismiss, Don't send, Discard) is a quiet text button in DIM ink that darkens under the pointer.

   Primary sits first, at the card's left edge. A button keeps its label on one line.
6. **A choice is a row to press; a free answer says where it goes.**
   - **Choices:** an agent's choices are full-width rows, one per line, numbered (`Artifact.Picks`; a view's choice is drawn the same).
     - Each row is 36px tall, with rows 8px apart: INK text on the card, a hairline edge, the accent edge under the pointer.
     - A choice picked while the card waits is the slate tint with the accent edge and a ✓, never a fill, so the card keeps one filled press.
     - A click on a choice is the answer. No radio and no separate submit is drawn where none exists.
   - **No choices:** a question with no choices says under it, in DIM, *"Type your answer in the message box below"*. The card never draws a box of its own that is not one.
   - **Settled:**
     - Every row stays in place, greyed.
     - The one he took stays readable: INK on the inset, with a green ✓.
     - A free question keeps its line: his answer, *"Your answer is your message below"*, or *"No answer"*.
     - A choice question left unanswered says *"No answer"* on its question's line, never as a row of its own.
   - No choice is preselected.
7. **An email reads like a mail client's preview.**
   - The labels To, Cc, Bcc and Subject stand in one column (`.tq-head-col`, 4em), so their values start at one edge.
   - One address a line, stacked under its label (the owner, 2026-12-12). The To address is bold INK, with Change following the last one;
     each Cc and Bcc address is INK with its remove beside it, Add another following the last. Addresses wrap after their "@" and before a dot,
     never hidden or cut mid-word.
   - Cc and Bcc stay at the end of the To line at any width.
   - Settled, Change, Add another, Cc, Bcc and Attach keep their room unseen: nothing to press, and nothing moves.
   - The body is in the one draft box.
   - Attachments are chips (name and size).
   - Sent, the same rows with the words still readable in DIM.
8. **Data is set for reading numbers.**
   - Numbers use tabular figures and are right-aligned under right-aligned heads.
   - Heads are in sentence case.
   - Rows are separated by hairlines.
   - A view's blocks lie flat in its one frame.
   - A chart has its room before it draws.
9. **States, each with a word, in the pressed button's place** (the owner, 2026-12-11 and 2026-12-12: [CARD-DESIGN-OWNER.md](CARD-DESIGN-OWNER.md)).

   | state | what the foot shows |
   |---|---|
   | **waiting** | the presses, the one filled press first |
   | **working** | the pressed button reads "Sending…" with a spinner, in the neutral tint; the other presses step out of the row |
   | **done** | the pressed button's result alone, word first: "Sent ✓", "Posted ✓" (green on the sage tint); nothing else |
   | **dismissed** | "Dismissed" alone, neutral |
   | **failed** | "Not sent" where the press stood, the reason under it read whole in oxblood, and under that the presses to try again |
   | **set aside** | "Not sent" alone, and why beside it in the secondary ink |

   The buttons it waited with are kept in the page, named, for the record, and out of sight (`KeptPresses`): the one he took gives its place to the result, the others hold their room after it, so a row that wrapped at phone width wraps the same once settled. Beside
   a result goes only what the card does not already say: where a post can be seen, the rest of a sentence it came with. Never whom it went to.

   A card never changes its rows or its size between these states (`test/cardBox.test.mjs`, `test/pressedIsTheResult.test.mjs`); a failure
   alone grows it, by the reason the owner asked to read whole.

10. **Focus is visible, and nothing moves by itself.**
    - Focus is a 2px accent ring (`FOCUS_RING`).
    - Transitions are 100–200ms, on colour and border only.
    - No hover lift.
    - Every room a later state needs (a bar, a result mark) is there from the first paint: an empty bar's track and "0 of 3", never a blank band.

## Anatomy, top to bottom

```
┌──────────────────────────────────────────────────┐  12px radius, 1px BORDER, soft shadow
│ [face] Title, 14/600 INK            ⧉ copy        │  head: sticky, 12px under it
│        meta line, 12 FAINT                         │
│ ┃ agent's note, 12 DIM italic, 2px rule            │  why (optional), 8px under it
│ To      Erin Blake <erin@northwind.example>         │  fields: 12px labels, 13px values
│ Subject The ledger portal is live Monday           │
│ ───────────────────────────────────────────────── │  hairline
│ ┌ the draft box: body 13/1.5 ───────────────────┐  │
│                                                    │  12px
│ [ Send ]  ( Edit to )  Dismiss      one-line note  │  press row: filled, outlined, quiet text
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
| `--tq-warning` | a flag to check before pressing (an address guessed), never a failure |
| `--tq-inset` | a code block, a picked file row, hover |
| `--tq-frame-bg` | the card's surface |

## Where each rule lives in the code

| rule | where |
|---|---|
| frame, padding, title, label column | `appTheme.css`: `.tq-turn-frame`, `.tq-card-pad`, `.tq-card-title`, `.tq-head-col` |
| press row: one filled press, a quiet no | `Artifact.jsx` `Press` (tones p / s / q / x) |
| result marks (✓ Sent, set aside, dismissed) | `PassedCard.jsx` `PressedButton`, `KeptPresses` |
| choice rows and the free-answer line | `Artifact.jsx` `Picks` (`PICK_*`), `Ask` (`BOX_HINT`); a view's choices in `viewSpec.css` |
| email header | `ui.jsx` `ToRow`, `CcRow`; `Artifact.jsx` `Row`; `ReplyFiles.jsx` |
| file cards | `TurnFiles.jsx`, `PublishedPages.jsx`, `publishedPages.css` |
| data views | `ViewSpec.jsx`, `viewSpec.css`; any table's number columns in `tableFit.markNums` |
| bulk, held commands | `BulkCard.jsx` (`processBar`), `HeldSteps.jsx` |

## What a judge checks on every screenshot

- Is it clear in one second what this card is and what its one press does?
- Is there exactly one filled button? Do the others read as lesser? Is a picked choice a tint, not a fill?
- Is there a blank band anywhere: a room held for a later state with nothing said in it?
- Do all gaps land on 4, 8, 12 or 16px? Does anything collide or float?
- Is every bold a 600? Is there any all-caps or any arrow decoration? (A middle dot between a kind and its size is the app's own separator and stays.)
- Choices or free text: is it obvious which, and where to type?
- Settled: are all options still there, greyed, with the one taken marked and its result said?
- Narrow (430px): does nothing overflow the card, and does no button wrap onto two lines?
- Dark: is every text still readable, and does the card stand off the chat?

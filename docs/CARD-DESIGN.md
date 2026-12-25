# Card design: the standard (D, Ticket - and C, Bold, for a question)

Everything an agent sets down in the chat is a card: an action card, a question, a file it made, a view it drew. On 2026-12-12 the owner
picked **D, Ticket** for every card and **C, Bold** for question cards, from four mock-ups ("I like D more ... build it"; "C for questions is
the best though.."). The mock-ups and the owner's notes are in [card-design-d/](card-design-d/README.md); their inline styles are the exact
values. This page is the standard the code follows. It covers **presentation only**: what a press does, when a card appears and how it holds
the agent are fixed by `CLAUDE.md` → *The basic interactions (locked)*, and nothing here changes them. The owner's rulings on how a press reads
are in [CARD-DESIGN-OWNER.md](CARD-DESIGN-OWNER.md).

## The ticket

```
┌───────────────────┬──────────────────────────────────────────┐  white, 1px #DCE0DA, 12px corners, nothing raised
│ EMAIL      [SENT] │ Bus for the March offsite                │  stub: kind (and, pressed, its stamp)
│                   │                                          │  content: title, Space Grotesk 19/600
│ TO                │ Hi Ray,                                  │  stub facts: 11px small-caps label over a 13/600 value
│ Ray Colton        │                                          │  content: the words, 15px / 1.6
│ ray.colton@north… │ Could you quote a bus for 40 people?     │
│ CC                │                                          │
│ Gail Moreno       │ Thanks,                                  │
│ gail.moreno@…     │ Alex                                     │
│ ATTACHED          │                                          │
│ offsite-budget.pdf│                                          │
├───────────────────┴──────────────────────────────────────────┤  the action bar: under both, a 1px rule over it
│                                 Don't send  [  Send to Ray  ] │  the primary filled #1F4D36, 44px tall, 180px floor
└──────────────────────────────────────────────────────────────┘
```

1. **Two columns.** On the left a **210px stub**, tinted by kind, its right edge dashed. It says what the card is - its **kind** in Space
   Grotesk 13/600 small caps (0.08em) - then every fact the card goes by, each a small-caps label (11px, 600, #5F6B61 - the mock-up's #7A867C read 3.3:1 on its own tint) over its value
   (13px, 600):
   - **To, Cc, Bcc: one person a line** - the name, then the address under it in 12px muted, **each on one line** - cut with an ellipsis where too long, the whole of it on hover, never wrapped or broken after its @ (the owner, 2026-12-14). An address alone stands as the value;
     a name the address book knows is drawn over it. Change and the Cc/Bcc/Add presses sit at the label's far end.
   - **Attached**: one file a line, its name and size.
   - **A post**: On (the network, with its mark), As, Who sees it, When, With (its picture).
   - Any other short labelled line the card goes by (In, From, the place a step runs). What it *changes* is content, never a stub fact.
2. **The content** on the right: the title (a subject is the title, his to change in place), then the words at 15px/1.6. The box he types in
   shows no edge until the pointer or the caret is in it.
3. **The action bar** runs the full width under both columns. Its presses sit on the right in the order they read: the others, the quiet no
   ("Don't send", "Dismiss"), then the one filled press. In the DOM the primary stays first, so the keyboard meets it first (CSS `order`).
4. **Stub tint by kind**: an email, a reply and any act grey-green #EEF1EC, a post blue #E8F0F8, a question sand #F6EFE2.
5. **A card with no fact for its stub** (a bulk card, a setting) takes the **band form**: its kind on a tinted band over the content, never an
   empty column.

## A press, start to end

| state | stub | bar |
|---|---|---|
| **waiting** | its kind's tint | the presses, the primary filled |
| **working** | unchanged | the pressed button reads what it does ("Sending…") in its own box, a spinner in it; the presses he did not take unseen in their places - nothing moves |
| **done** | turns green #E4F1E7, **stamped** beside the kind: SENT, POSTED, PAID, DONE - an outlined 11px stamp at -4deg | **the pressed button itself is the result**: "✓ Sent", green on #E4F1E7, the same 44px box; where the other buttons stood, the time ("Dec 12, 10:42 AM") - never again whom it went to. Nothing to press |
| **failed** | turns red, stamped **NOT SENT** (NOT POSTED, its act's word) | **the pressed button reads "Not sent"** in its own box, in the failure's red tint; beside it the way past it (its presses, live, as quiet words - never a lit row of buttons again), and **the reason whole under the bar** - never cut, never a click away |
| **dismissed / set aside** | neutral, stamped DISMISSED / SET ASIDE (NOT SENT where he pressed Don't send - the word of the press he took) | the result reads "Dismissed" ("Not sent") / "Set aside" in the neutral tint, the reason where the time would stand |

A settled bar is drawn over an unseen copy of the row it waited with (one grid cell), so **a card is the same height before and after its
press**. The stub's facts are the same in every state: what could change is kept unseen in its place once it cannot (Change, Add, Attach).

## A post

The content is the post **as its network will show it**: the face, the name it goes out as, when and who sees it ("Now · Anyone"), the words,
and the picture **across the whole preview**, rounded 8px, in a 1.91:1 box from its first frame so nothing grows as it loads. A set of posts
raised in one call is one card with a tab each (Artifact `CardLine`): the tab row over them, each tab's body a ticket edge to edge.

## A question (C, Bold)

No stub. White, 18px corners, a soft shadow, 28px inside - and 12px over and under its presses, whose own 44px box is the rest.

- A pill chip: **"Your call"** while it waits (#8A4B00 on #FBEEDC), **"✓ Answered"** once answered (green), the reason once set aside.
- The question at **16px / 600** (15px where a card asks several; the owner found 24px far too big), then the agent's lean in 15px muted.
- Each choice a **56px row**, 12px corners, ground #F7F7F4, text 16px. The one picked is **filled dark #1C1B18, white, with a ✓** at its
  end; the others step back to #A3A29B. A click on a row is the answer. No numbers drawn.
- A question with no choices is the question alone: he answers in the chat's own message box, as in the plain CLI, and nothing on the card tells
  him to (the owner, 2026-12-14: "Any question should not say fill out box no?"). Answered, the chip says so; the card keeps its height.
- A view's choice (the `show` tool's `choice`) and a card's versions are drawn with the same rows (`.tq-pick`).

## Files and views

A file and a view are tickets in their **band form** (a view with no title draws no band), so their preview and their blocks keep the card's whole width: a tinted band with the
kind in small caps (PDF · 2 KB, VIEW) and the name or title in the display face, its Download filled at the band's end, a dashed edge under
it, then the preview or the view's blocks.

## Narrow, dark

- **Narrow** (a phone, or the chat at half width - the card under 560px, a container query): the stub stacks over the content as a tinted
  band, its facts in a wrapping row of label over value. Addresses stay one per line. The bar keeps its presses on one line.
- **Dark**: every token has a dark value (`ticket.css`); the stub tints are the same hues a step darker, the stamp and the result their light
  inks, and the filled press a step lighter green.

## Width

A card is the chat's share and never past it (locked rule 14): the ticket's width is `--tq-turn-item`. Inputs right, outputs left.

## Where each rule lives in the code

| rule | where |
|---|---|
| the ticket: stub, content, bar, stamp, result, band, narrow, dark | `website/src/ticket.css` |
| every action card | `Artifact.jsx` `ReviewCard` (one component for every kind - locked rule 8), its stub facts `StubField`, its bar `Result` and `When` |
| a card that draws its own inside (held steps, a kept card, a landing) | `Artifact.jsx` `Ticket`, `stampFor` - `HeldSteps.jsx`, `PassedCard.jsx`, `LandingCard.jsx` |
| one person a line | `ui.jsx` `ToRow` / `CcRow` `stacked`, `personsOf`, `Person`, `StubLabel` |
| a post's preview and stub | `ReviewDecision.jsx` `ActReview` (`facts`, `poster`); its picture `Artifact.jsx` `CARD_MEDIA` |
| a question (C) | `Artifact.jsx` `ReviewCard` (kind `questions`), `Ask`, `Picks` (`.tq-pick`); a view's choice `ViewSpec.jsx` `Answer` |
| a set of tabs | `Artifact.jsx` `CardLine` (`.tq-tk-set`) |
| files and views | `TurnFiles.jsx`, `PublishedPages.jsx` (band via `ticket.css`); `ViewSpec.jsx` (`.tq-tk-headband`) |
| the display face | `website/src/fonts.css`, Space Grotesk 500/600 bundled (SIL OFL) |

## What a judge checks on every screenshot

- Is it clear in one second what this card is (the stub's kind) and what its one press does?
- Is every fact on the stub a small-caps label over its value, one person a line, nothing cut?
- After a press: is the stub green and stamped, does the pressed button read the result in the same box, is the time where the other button
  stood - and is there **nothing else to press**? Is the card the height it was?
- Failed: red stub, NOT SENT, "Not sent" in the pressed button's box (red, never the green of a result that went), the reason whole under the bar, a way past it?
- A post: does it read as the network shows it, its picture across the whole preview?
- A question: chip, 16px question, 56px rows, the pick filled dark with ✓, the rest stepped back?
- Narrow (430px): does the stub stack as a band, nothing overflow, no button wrap onto two lines?
- Dark: is every text readable, does the card stand off the chat?

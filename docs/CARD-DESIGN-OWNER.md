# The owner's card-design rulings

Read by every agent working on card UI/UX. Presentation only: what a press does never changes here.

## The pressed button shows what came of the press (2026-12-11)

"When you hit send on email the sending ... card grays out as sending.. it's weird because it looks like it's in the
process. The button itself should say sent, not a button next to saying sent."

Every action card (email, a post and its tabs, bulk items, every Approve / Send / Post / Pay / Run):

- **Pressed:** that button reads "Sending…" in place - same size, same spot.
- **Done:** the same button reads "Sent ✓" (Posted / Paid / Done). The card reads finished, never greyed like a
  disabled control or a card still waiting.
- **Failed:** the same button reads "Not sent", the reason and the way past it right under it.

Nothing appears or vanishes beside the button, and the card keeps its size.

## After a press the card is the same, with no extra buttons (2026-12-12)

"check the ui/ux after each press is the same and don't have extra buttons after. ... Images on post wide still don't take up the full
width. email addresses list are still horizontal and not vertical no?"

- **One result, in the pressed button's place.** Settled, the card's foot shows only what came of the press: "✓ Sent", "✓ Posted",
  "Dismissed", "Not sent". The buttons he did not press stay where they stood, greyed and not pressable (2026-12-27: "when you hit approve
  it should never remove the buttons"; until then they stepped out of the row), and nothing beside the result says it again (no chip, no
  "to erin@…" line). Only what the card does not already say may follow it: where a post can be seen, the rest of a sentence the result came
  with.
- **The card itself never leaves.** "Cards should never ever leave even after click" (2026-12-27): whatever settles it - a press, a no, his line, a
  failure, a restart - it stands where it was drawn.
- **Nothing to press once it settled.** Change, Add another, Cc, Bcc and Attach keep their room unseen, so the card keeps its size.
- **A failure is read whole.** "Not sent" where the press stood, the reason wrapping under it, then the presses to try again or say no.
- **Addresses one a line.** To, Cc and Bcc list each address on its own line under the label.
- **A picture is the card's width.** It sits in a 1.91:1 box from its first frame, never taller than 420 px, shown whole (never cropped).

## Pixel perfect: no stray space, one line a name, one grid (2026-12-14)

"this is not pixel perfect. extra space on bottom" - of a reply copying one, its footer a band taller than its button, a long display name
broken in the stub with its last word alone on a line.

- **The footer is its controls plus the card's padding**, the same room over the button as under it; nothing drawn (or hidden) under it
  leaves blank card.
- **A name and an address are each one line** on the stub: cut with an ellipsis where too long, the whole value on hover; addresses stay one a
  line, stacked; a Remove sits centred on its line.
- **One grid**: a fact's label and its lines on one left edge, the presses at the label's end on its baseline; the stub's kind and the
  content's first line on one top line; the stub and the content end together at the footer's rule.

The measures are `website/browser/pixels.mjs`; the fixes and their pictures are [card-design/PIXELS.md](card-design/PIXELS.md).

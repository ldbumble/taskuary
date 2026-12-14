# Card design D: the owner's pick (2026-12-12)

The owner chose direction **D, Ticket** for every card, and direction **C, Bold** for question cards. The mock-ups are shown with invented people.

- `D-ticket.mockup.html`: D. Read its inline styles for the exact values. It needs the canvas runtime to render, so read it; don't open it.
- `C-bold.mockup.html`: C. Use only its **Question · answered** card (and the same card before an answer).

## D, Ticket, as the standard for every action and file card
- **Two columns.** On the left is a 210px tinted stub with a dashed right edge. It holds the KIND in small caps (Space Grotesk 13px, 600, 0.08em), then each fact as a small-caps label (11px, 600, #7A867C) over its value (13px, 600): To, Cc and Bcc with **one person per line** (name, then address in 12px muted, each on one line - cut with its whole value on hover, 2026-12-14); Attached; and for a post, On / As / Who sees it / When / With. On the right is the content: the subject or title (Space Grotesk 19px, 600) and the words (15px, line height 1.6).
- **Stub tint by kind.** An email is grey-green #EEF1EC, a post blue #E8F0F8, a question sand #F6EFE2. After a press the stub turns green #E4F1E7 and is stamped (SENT / POSTED / PAID / DONE: an outlined 11px stamp at -4deg beside the kind). A failed press turns it red, with the stamp NOT SENT.
- **The action bar** runs the full width under both columns, with a 1px top rule. Actions sit on the right: a quiet text "Don't send" and the primary as a filled #1F4D36 button, 44px tall, min-width 180px. **After a press**, the pressed button itself becomes the result ("✓ Sent", green tint #E4F1E7 on #1E6B34). The other button's place holds the time ("Dec 12, 10:42 AM"). Same height, nothing added. A failed press: the button reads "Not sent" and the reason is shown whole under the bar.
- **A post** shows on the right as it will look on the network: avatar, name, when and audience, the words, and the image at the **full width** of the preview (rounded 8px).
- The card itself: white, 1px #DCE0DA border, radius 12, overflow hidden. Page ground #F3F4F1.
- **Narrow width (a phone, or the chat at half width):** the stub stacks above the content as a tinted band, with its facts in a wrapping row of label over value. Addresses stay one per line.

## C, Bold, for question cards
- A pill chip ("Your call"), then the question in 24px 700, then the agent's lean in 15px muted.
- Each choice is a 56px row with radius 12, ground #F7F7F4, text 16px.
- The picked choice is filled dark #1C1B18 with white text and a ✓ on the right. The others step back to #A3A29B on the same ground.
- A free-text question says its answer is typed in the message box.
- No stub on a question card. It is C's card: white, radius 18, soft shadow.

## Built (2026-12-13)
D and C are the standard now: [../CARD-DESIGN.md](../CARD-DESIGN.md). The pictures, every kind before and after and each action card's
press (before, after, failed, his no) wide, on a phone and in the dark: [PICTURES.md](PICTURES.md). Made with
`website/browser/card-gallery.mjs` (the gallery; `SIZE=1 REC=1` measures and films each press) and `website/browser/card-d-proof.py`.

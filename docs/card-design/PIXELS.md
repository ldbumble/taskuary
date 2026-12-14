# Cards to the pixel (2026-12-14)

The owner, of a design-D reply copying one person (the paperclip on the left, Dismiss and "Send, copying 1" on the right): "this is not pixel
perfect. extra space on bottom". His screenshot, told again with invented people: a band of empty card under the footer's button; a long display
name ("Moreno-Blake, Gail D. at NORTHWIND HOLDINGS") breaking in the stub with its last word alone on a line; the stub's lines and the letter's
first line not on one grid.

Every card kind was then shot the same way, before and after, at 1400 and 1000 px wide in light and dark, on the demo world's invented tasks
(`website/browser/card-gallery.mjs`, `VIEWS=1400:light,1000:light,1400:dark,1000:dark`). Each picture in [pixels/](pixels/) is one shot:
**before on the left, after on the right** (`website/browser/card-pairs.py`).

The eye's checks are now measured on every card the gallery shoots: `website/browser/pixels.mjs` (its findings are `PIXELS` in the gallery's
README.txt beside each shot). It reads the room over a footer's controls against the room under them, blank card under the last thing drawn, a
name, address or label on more than one line, a fact's lines on one left edge, a press at a label's end on the label's baseline, a Remove centred
on its line, the stub's kind and the content's first line on one top line (capital to capital, by the font's own metrics), and the content's last
line its column's own room off the footer. Before this pass 55 of the shots (a kind in one width, theme or state) had a finding; after it, 9 - the ones said
under "What is left".

## The fixes

| # | what was wrong | the fix (at its source) | before / after | deleted |
|---|---|---|---|---|
| 1 | **A reply's footer had a 14px band of blank card under Send** (the owner's "extra space on bottom"). A reply on its task drew a line under its bar ("Send sends this to … - the task stays open …") that every chat hides; the box holding it was then not empty, so its 14px bottom padding stood under the button. | The line is not drawn: its words stay where they help, as the Send press's title. | [reply-1400-light](pixels/reply-1400-light.png), [reply-1000-dark](pixels/reply-1000-dark.png), [replyversions-1400-light](pixels/replyversions-1400-light.png), [reply-sent](pixels/reply-sent.png) | the `data-tq-then-line` element (`ReviewDecision.jsx`), the chat's two rules hiding it, and the dead `redraft-warn` / `redraft-btn` selectors beside them (`generalWorkspace.css`) |
| 2 | **The content stood 16.5px further off the footer than its column's own room**: a draft's MUI box kept its bottom padding inside the column, so under "Alex" there was 38px where the stub had 22. | The box's padding lies outside the column at the bottom as it already did at its sides (`margin: 0 -14px -16.5px`); its edge, shown on hover, reaches into the column's room and no further. | [email-1400-light](pixels/email-1400-light.png), [names-1400-light](pixels/names-1400-light.png), [meeting-1400-light](pixels/meeting-1400-light.png), [email-sent](pixels/email-sent.png) | - |
| 3 | **The last row of a card's content carried its row gap under it** (a pull request's Branch line, a settings line, a sign-in's words: 6-8px more than the column's room). | The last row shown in a ticket's content carries no margin under it (`ticket.css`, one rule). | [pr-1400-light](pixels/pr-1400-light.png), [settings-1400-light](pixels/settings-1400-light.png), [signin-1400-light](pixels/signin-1400-light.png) | - |
| 4 | **A recipient's name and address wrapped in the stub** - a long display name onto a second line, its last word alone; a long address broken after its "@". | Each is one line: cut with an ellipsis where too long, the whole value its title (on hover), never wrapped, never broken after the @. People are split at the commas between them only - "Moreno-Blake, Gail D." stays one name. | [names-1400-light](pixels/names-1400-light.png), [names-1000-light](pixels/names-1000-light.png), [names-1400-dark](pixels/names-1400-dark.png), [names-sent](pixels/names-sent.png) | `atBreak` and its `<wbr>`s, `overflow-wrap: anywhere` on the stub's names and addresses (`ui.jsx`, `ticket.css`) |
| 5 | **A CC address's ✕ sat on the second line of a wrapped address**, 19px off its line's middle. | The ✕ stands in the address's own line, centred on it (`align-items: center`), the address cut before it. | [names-1400-light](pixels/names-1400-light.png) | - |
| 6 | **The letter's first line stood 2.8px under the stub's EMAIL**: an editable subject kept 2px of padding over its words that a plain title has not. | The subject's box keeps only its rule's room under the words, read and editable alike - its capitals on the kind's line. | [email-1400-light](pixels/email-1400-light.png), [reply-1400-light](pixels/reply-1400-light.png) | the subject's top padding (`Artifact.jsx`) |
| 7 | **A long kind (PULL REQUEST, YOUR STEP, COMMAND) stood 2.5px higher than a short one**, and the content's first line under it. | Its first line is centred in the kind's 22px row as a short kind's is. | [pr-1400-light](pixels/pr-1400-light.png) | - |
| 8 | **A post's poster stood 1.5px over the stub's POST.** | The preview starts 1.5px lower. | [post-1400-light](pixels/post-1400-light.png), [post-posted](pixels/post-posted.png) | - |
| 9 | **A band-form stub held a blank line under a long kind** (a sign-in's YOUR STEP stood 26px over ON; a done hand-over's DONE stamp on a line of its own): the room a narrow stub keeps for a stamp under a long kind, kept where the band has the width for it beside the kind. | Where the stub is a band (a narrow card, a band form) a long kind is one line with its stamp beside it, as a short kind is. | [signin-1400-light](pixels/signin-1400-light.png), [handover-1400-light](pixels/handover-1400-light.png), [handover-done](pixels/handover-done.png), [delete-1000-dark](pixels/delete-1000-dark.png) | - |
| 10 | **A question card's bar had 20px over its press and 28px under it.** | 28px over it, as under it. | [question-1400-light](pixels/question-1400-light.png), [question-answered](pixels/question-answered.png), [freeq-1400-light](pixels/freeq-1400-light.png), [mixedq-1400-light](pixels/mixedq-1400-light.png) | - |

Every other kind was shot and measured and needed nothing more than the fixes above: bulk ([bulk-1400-light](pixels/bulk-1400-light.png),
[bulk-finished](pixels/bulk-finished.png)), bulk posts, tabs ([postset-1400-light](pixels/postset-1400-light.png),
[postset-posted](pixels/postset-posted.png)), cards one after another ([postline-1400-light](pixels/postline-1400-light.png),
[twoemails-1400-light](pixels/twoemails-1400-light.png)), a press that failed ([failed-failed](pixels/failed-failed.png),
[mailfails-1400-light](pixels/mailfails-1400-light.png)), a held command ([shell-dismissed](pixels/shell-dismissed.png),
[delete-deleted](pixels/delete-deleted.png)), a signed form, a file ([pdf-1400-light](pixels/pdf-1400-light.png)) and a view
([view-1400-light](pixels/view-1400-light.png)). Through every press the pressed button itself reads what came of it, nothing is added beside it,
and the card keeps its size: `website/browser/rule-checks.mjs cards.keeps_its_size cards.width truth.on_screen` holds at 1400 and 1000.

## What is left

- **A post whose agent's note comes first** (a set of tabs, posts one after another): the note's italic line stands 1px over the stub's POST - the
  poster, when it is first, is on the line. Under the measure's 1px floor to the eye.
- **Two emails, the first set aside and scrolled half out of the window**: the measure read the first card's top line from where the window cut
  it; whole ([twoemails-1400-light](pixels/twoemails-1400-light.png), the gallery's `-all` shot) its EMAIL and its subject are on one line.
- **The not-connected line under a post's bar** ends 2px short of its padding in the measure: its line's own leading, not blank card.
- **At 1000 px with the browser pane open** a sign-in card is under 200px wide; its Dismiss and I'm done stand on two lines. The card is the chat's
  share (locked rule 14) and the pane takes the rest; nothing in the card can make two presses fit there.
- **An agent's `to` written as one string with a quoted name holding a comma** (`"Moreno-Blake, Gail D." <…>`) is refused with "no address for
  "Moreno-Blake": the server splits it at the comma. Given as a list it goes. Not a card's pixels; noted for the server.

## How to shoot it again

```
cd website
ONLY=names,email,reply,question,post,postset,bulk,signin,pr VIEWS=1400:light,1000:light,1400:dark,1000:dark node browser/card-gallery.mjs <folder>
python browser/card-pairs.py <before folder> <after folder> <out folder>
```

The `names` shape is the owner's case with invented people: a reply to a sender whose display name is too long for the stub, copying a short
address and a long one.

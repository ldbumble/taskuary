# Card design, second pass: the pressed button is the result

The owner looked at the first pass (docs/card-design/) on 2026-12-12: *"check the ui/ux after each press is the same and don't have extra
buttons after ... Images on post wide still don't take up the full width. email addresses list are still horizontal and not vertical no?"*
This pass answers each point. The rulings are in [../CARD-DESIGN-OWNER.md](../CARD-DESIGN-OWNER.md) and the standard is in [../CARD-DESIGN.md](../CARD-DESIGN.md).
Every shot is of the demo world's invented tasks, taken by `website/browser/card-gallery.mjs`.

## What changed

- **After a press, one thing in the foot.** The button he pressed turns into its result in place: "Sent ✓", "Posted ✓", "Entered ✓",
  "Dismissed", "Not sent".
  - The presses he did not take step out of the row.
  - No chip stands beside the result, and no "to erin@…" line repeats whom it went to.
  - Change, Add another, Cc, Bcc, a file's ✕ and the not-connected footnote keep their room, unseen.
- **Same size before and after.** Every button and result in the foot is 32px tall. The size walk (`SIZE=1`) reads each card's height in every
  painted frame from its press to its settle. Every connected press, dismiss and send was the same height to the pixel (see below).
- **While it works,** the pressed button reads "Sending…" in the neutral tint, and the other presses step out. A bulk run reads
  "Sending…" in its press's place, with Stop the rest quiet where Dismiss stood.
- **A failure is read whole.**
  - "Not sent" or "Not posted" stands where the press stood.
  - The reason wraps whole under it, in oxblood, never cut with "…".
  - Under the reason come the presses to try again or say no, quiet.
- **Addresses one a line.** To, Cc and Bcc stack each address on its own line under the label. Change follows the last To address, and Add
  another follows the last Cc.
- **A post's picture is the card's width.** It sits in a 1.91:1 box held from its first frame, never taller than 420px, and is never cropped.
- **An email's Attach is in its foot.** It is a paperclip at the far end of the foot, beside Send. A sent email has no "No files attached"
  line and no blank band where Attach stood.
- **The card in three parts you see at once.**
  - A 15px title, ruled off across the full width of the card.
  - The body.
  - A foot ruled off the same way, with the one filled press a size up (32px, 13px type).
  - The rules are drawn in the card's own ink, faint, so they read on the dark frame too.

## Before and after the press, new code

In each picture the card waits for his press on the left, and stands after it on the right. Find these in `press/`.

| picture | what it shows |
|---|---|
| [email-sent](press/email-sent.png) | Send: "Sent ✓" where Send stood; Don't send, Change, Add another, Bcc and the paperclip gone, the card the same height |
| [reply-sent](press/reply-sent.png) | a reply sent: "Sent ✓" alone, no "No files attached" line, no band where Attach stood |
| [chatreply-sent](press/chatreply-sent.png) | a WhatsApp reply sent |
| [meeting-sent](press/meeting-sent.png) | an invite's email sent |
| [notrun-sent](press/notrun-sent.png) | an email under a view, sent |
| [line-first-sent](press/line-first-sent.png) | the first of three emails sent; the next comes forward at the foot |
| [line-second-not-sent](press/line-second-not-sent.png) | Don't send: "Not sent", nothing else |
| [replyversions-picked](press/replyversions-picked.png) | a version picked (not a press of the act): the tint and its tick |
| [question-answered](press/question-answered.png) | a question answered: "Answered ✓", the pick marked |
| [post-posted](press/post-posted.png) | a connected post: "Posted ✓" and where it can be seen |
| [postline-posted](press/postline-posted.png) | the first of three posts, posted |
| [failed-failed](press/failed-failed.png) | a post the service refused: "Not posted" where Post stood, the reason whole, the way past it at its end |
| [mailfails-failed](press/mailfails-failed.png) | an email the mailbox refused: "Not sent", the reason whole, Send and Don't send at its end, nothing else in the foot |
| [qbobill-approved](press/qbobill-approved.png) | a bill entered: "Entered ✓", where to see it |
| [syswrite-approved](press/syswrite-approved.png) | a ticket moved |
| [jira-commented](press/jira-commented.png) | a Jira comment posted |
| [comment-commented](press/comment-commented.png) | a GitHub comment posted: "See it on github.example", never the raw address |
| [pr-opened](press/pr-opened.png) | a pull request opened |
| [push-pushed](press/push-pushed.png) | a push approved and run |
| [delete-deleted](press/delete-deleted.png) | a held delete that ran: "Done ✓" alone |
| [form-approved](press/form-approved.png) | a page form's Submit approved |
| [bulk-finished](press/bulk-finished.png) | a bulk card that went: "Sent ✓" in its press's place |
| [bulk-sending](press/bulk-sending.png) | a bulk card at work: "Sending…" in its press's place, Stop the rest quiet beside it |
| [bulkposts-finished](press/bulkposts-finished.png) | six posts that went |
| [postvia-handed](press/postvia-handed.png) | a post handed to the agent's browser |
| [signneeded-saved](press/signneeded-saved.png) | a card with no body: one rule between head and foot |

## Old code and new code

In each picture the base (`origin/master`, the first pass) is on the left and this pass is on the right.

| picture | what it shows |
|---|---|
| [email-wide](email-wide.png) | an email waiting: To and Cc one address a line under their labels, a ruled head and foot, Send a size up |
| [email-sent](email-sent.png) | sent: "Sent ✓" where Send stood, nothing beside it; Change, Add another, Bcc and the paperclip gone without the card moving |
| [email-narrow](email-narrow.png) | at phone width: the address wraps after its "@", Change and Add another follow the last address |
| [email-dark](email-dark.png) | dark: the card's rules drawn in its own ink, faint, so they read on the dark frame |
| [reply-wide](reply-wide.png) | a reply waiting: Attach is the paperclip at the foot's far end, never a row of the body |
| [reply-sent](reply-sent.png) | sent: no "No files attached" line, no blank band where Attach stood - "Sent ✓" alone |
| [replyversions-picked](replyversions-picked.png) | versions to pick from, one picked: the tint with its tick, one filled press |
| [question-wide](question-wide.png) | a question's choices as rows to press, its head ruled |
| [question-answered](question-answered.png) | answered: "Answered ✓", the one taken marked |
| [bulk-wide-all](bulk-wide-all.png) | a bulk card waiting |
| [bulk-finished-all](bulk-finished-all.png) | a bulk card that went: "Sent ✓" in Send 2 emails' place; each row's own mark |
| [post-wide](post-wide.png) | a post waiting: its picture the card's whole width |
| [post-posted](post-posted.png) | posted: "Posted ✓" and where it can be seen, nothing else |
| [postset-wide](postset-wide.png) | a set of posts, a tab each |
| [failed-failed](failed-failed.png) | a press that failed: "Not posted" where Post stood, the reason whole under it, the presses to try again under that |
| [mailfails-failed](mailfails-failed.png) | an email that failed: "Not sent", the reason whole, Send and Don't send at its end |
| [line-second-not-sent](line-second-not-sent.png) | an email let go with Don't send: "Not sent", nothing else |
| [shell-dismissed](shell-dismissed.png) | a held command he dismissed: "Dismissed" alone |
| [delete-wide](delete-wide.png) | a held delete waiting |
| [delete-deleted](delete-deleted.png) | it ran: "Done ✓" alone (it said "Done ✓ it ran") |
| [pr-opened](pr-opened.png) | a pull request opened: its result and its link |
| [qbobill-approved](qbobill-approved.png) | a bill entered: "Entered ✓" and where to see it |
| [signin-wide](signin-wide.png) | a sign-in handed to him: ruled head, I'm done the one press |
| [meeting-sent](meeting-sent.png) | an invite's email sent |
| [twoemails-wide](twoemails-wide.png) | a card set aside under a newer one |
| [postbrowser-wide](postbrowser-wide.png) | a post not connected: Post via the browser the one filled press, Connect and Copy text presses in ink, Dismiss the quietest |
| [view-wide-all](view-wide-all.png) | a view (not an action card): unchanged |

## The size walk

`SIZE=1 RECORD=1 node browser/card-gallery.mjs <out>` settles each card three ways: his press, his no, and a press that fails. It reads every
card's height in every painted frame and films each settle into `rec/<kind>-<settle>/`. On this pass's code, the card's height in every frame
was:

| kind | his press | his no | a press that fails |
|---|---|---|---|
| email | 391 | 391 | 391>477 |
| reply | 299 | 299 | 299>385 |
| chatreply | 207 | 207 | 207>293 |
| post | 527 | 527 | 527>554>594 |
| postset | 552 | 552 | 552>579>619 |
| qbobill | 329 | 329 | 329>355>395 |
| syswrite | 207 | 207 | 207>234 |
| delete | 180 | 180 | 180 |
| bulk | 824>563>824 | 824 | 824>563>824 |
| bulkposts | 654 | 654 | 654>653 |
| failed | 197>224>283 | 197 | 197>224>264 |
| mailfails | 299>385 | 299 | 299>385 |
| pr | 192 | 192 | 192 |
| settings | 209 | 227 | 227 |
| signin | 185 | 185>168 | 185 |
| meeting | 362 | 362 | 362>448 |
| line | 299 | 299 | 299>385>345 |
| comment | 207 | 207 | 207 |
| jira | 239 | 239 | 239>266>306 |

The heights are in pixels, from the walk on commit 608def6. Each settle seeds a fresh card, so compare within a cell, not across cells.

- **His press and his no.** Every card that settles on its card kept its height to the pixel.
- **A press that fails.** The card grows by its reason, which the owner asked to read whole.
  - An act's card grows in two steps. The middle step is the one-frame "set aside" flash under *Found and not fixed* below.
  - `line` shrinks 40px after its growth: the reason it first showed was replaced by a shorter one.
  - `failed` and `mailfails` are shapes whose press always fails.
- **Not the card's own doing.**
  - `bulk` changes because the walk itself presses Hide and Open on a row.
  - `signin`'s no closes the browser pane, which widens the chat and rewraps the card's line.
- **Still open: `bulkposts` failing ends 1px short.** It is a bulk run's row and is not fixed yet.

## Found and not fixed here (not presentation)

- **A failed act's card flashes greyed for one frame.** For a post whose service refused it, about 0.2s after the press the whole card was
  drawn as moved past ("Greyed - the chat moved past it"). Then it drew as failed. The parent decides `past` from the server's view of the
  row (`cardView.isPassed`: `set_aside`), so the row reads set aside for one read before it reads failed. That is the server's state order,
  not the card's look.
- **A post put up through the browser shows a second Approve.** It shows its held Post step as Approve and Dismiss on the same card (locked
  rule 8 and docs/CARD-DESIGN-PLUMBING.md item 12).
- **"Sent ✓ not yet seen on the site; the agent is checking it went."** This is a post through the browser that has not yet been confirmed.
  The rest of the sentence is the truth of where it stands, so it stays beside the mark. The word "Sent" for a post is the server's.
- **A browser form's "Approve runs: agent-browser click @e12" opens as a box after the press.** That is the fold's own state, not this pass.

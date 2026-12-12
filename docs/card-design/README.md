# Card design: before and after

Each picture is one card in one state, shot from the demo world's invented tasks by `website/browser/card-gallery.mjs`. The base branch (`next-0501`) is on the left and this pass is on the right. `website/browser/card-pairs.py` paired and cropped them. The standard they are judged against is [../CARD-DESIGN.md](../CARD-DESIGN.md).

| picture | what it shows |
|---|---|
| email-wide, email-dark, email-narrow | an email waiting: To, Cc and Subject in one column, a quiet "Don't send", the address whole at phone width |
| email-sent, reply-sent | sent: the words still readable, the buttons it waited with greyed (never "Sending…"), no blank band where Attach stood |
| replyversions-wide | versions to pick from: the picked one a tint with its tick, one filled press |
| question-wide, question-answered, question-dark | choices as rows to press; answered, the one taken stands out and the rest step back |
| freeq-wide, onequestion-wide, mixedq-wide | a question with no choices says that the message box answers it |
| choice-wide | a view's choice drawn as the question card's rows, with what a pick does |
| bulk-wide-all, bulk-narrow | a bulk card: its bar at nothing rather than a blank band, opened rows lying flat, flags kept whole |
| post-wide, failed-failed | a post card, and a post whose press failed |
| signin-wide, delete-wide, pr-wide, settings-wide | action cards: a quiet Dismiss, lead lines in the secondary ink, labels and values on two edges |
| view-wide-all, charts-wide, ids-wide | the show tool's views: one title, 13px block heads, the type scale of the cards |
| xlsx-wide, csv-wide, diff-wide, markdown-wide, pdf-wide | files: kind and size in the head, bodies on the card's edge, numbers right-aligned, a diff tinted |
| twoemails-wide, meeting-wide | a card set aside under a newer one; an invite's email |

`after-only/` holds kinds the base branch's gallery never drew:
- `blocks-*`: every other block a view can hold, which the gallery gained in this pass.
- `issue-wide`: an act card on an unconnected service, whose not-connected line now stays once it is settled.

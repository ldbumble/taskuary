# A question card, waiting and answered, with the message box under it

The owner, 2026-12-14, on a question card with no choices: *"Any question should not say fill out box no? you can just answer in the
current message the agent box?"*, and on the same screen: *"and no input box?? what happened here"*.

Shot from a running app with invented people (`website/browser` harness, a fresh home), at 1400 and 1000 px, light and dark:

| | 1400 | 1000 |
|---|---|---|
| waiting, light | [shot](question-waiting-1400-light.png) | [shot](question-waiting-1000-light.png) |
| waiting, dark | [shot](question-waiting-1400-dark.png) | [shot](question-waiting-1000-dark.png) |
| answered, light | [shot](question-answered-1400-light.png) | [shot](question-answered-1000-light.png) |
| answered, dark | [shot](question-answered-1400-dark.png) | [shot](question-answered-1000-dark.png) |

- **No line telling him to fill out a box.** Waiting, the card shows the "Your call" chip, the question and Dismiss. He answers in the
  agent's own message box under the chat, as in the plain CLI (locked rule 4).
- **The same height in both states.** Answered, only the chip ("✓ Answered") and the foot (the time where Dismiss stood) change. The card is
  198 px at 1400 and 221 px at 1000 in every shot, waiting or answered.
- **The box is there and on screen** in every shot. The missing box came from two height floors: a 340 px floor on the canvas view and a
  240 px floor on the chat room. In a window about 560 px high or less, these made the chat taller than the view, so the box at its foot sat
  under the dock's Back / Next row. A stranger's task also lost the box under its own trust line. See `taskLayout.CANVAS_ITEM_HEIGHT`,
  `chatRoomFloor` and `.tq-aui-over-box`.

This world has no AI connected, so his typed line waits for one and no turn hears it. The answered shots settle the card with the same call
the server makes once a turn does (`workerstate.line_answers`), then reload the page. That is why his line is not drawn under the card there.

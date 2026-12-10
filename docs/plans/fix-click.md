# fix-click: his click on a row is never queued (branch `fix-click`, on `fix-reads`, 2026-12-10)

**The shape.** A walk move was answered 202 "working"; what came of it never reached the page. `surface()` awaited it for good, so `busy`
and `turnFlight` stood. Every rail click after it took `pull()`'s busy branch: drawn ahead from its row, its move kept in `openLater` for
the day `busy` cleared - which never came. Nothing was asked of the server for the clicked task, and the next chat read put the pane back
on the task the server still held. Reproduced in Chrome on the demo world (the first `/api/walk/open` never answered, three more rows
clicked): before, no `POST /api/walk/open` for any of them; after, one per click, each task drawn with its own read.

**The fix (website/src: AssistantView.jsx, funnelPile.js, pressRoad.js)**

| where | what |
|---|---|
| `funnelPile.moveGoes` | the one gate: a row named goes `beside` whatever is out; only the walk's own steps (Next, a close) are one at a time |
| `surface()` | a move beside another takes no interlock and gives none back; every surface start bumps `rowsDrawn`, so any answer still out is `off` the table - it fills its own line, never takes him back |
| `landed(data, off, below, extra)` | the line a press drew and the start it rides in on belong to that move; `belowRef` and `openExtra` (one ref two moves would share) are gone |
| `pull`, `openTaskCard`, `openMsgCard` | no busy gate; `openLater` and its replay effect are deleted |
| `send()` | the Assistant's answer landing after he opened a row is its line only: the page, task, New or lit row it would open stays shut |
| the rail row | a row triage is still reading opens at its click (the server's `railwalk.open` already answers its key) |
| `pressRoad.pressed` | **what left busy set**: a press waited on its push alone while the socket was up. Now read every 10 s up, every 2 s down |

**The browser pane.** Already found and fixed on `fix-browser-pane` (never merged into `walk-1210`): `SessionPane` laid the view
`position: absolute` over a chat's slot. Merged here rather than written twice - the view is a flex column of the slot, the chat the rest.
Its report, and three things it leaves for the owner to rule on (a standing card narrows while the view is open), are in
[fix-browser-pane.md](fix-browser-pane.md).

**Tests.** `website/test/coldLink.test.mjs` (the gate; nothing on the open's road queues; a settling row's click) and
`website/test/pressRoad.test.mjs` (a push lost with the socket up is read) - both fail on the old source. `npm test` 2,150 pass;
`tests/contract`, the lock, `tests/test_evals.py` 1,225 pass. The page is rebuilt (`taskuary/web`).

**Left.** Not walked on a real home under load: the next walk is the proof. A settling row with no rail card draws when its answer comes,
not at the click. Why the push was lost (the server's bus, or the socket) is not found - the page no longer depends on it. Every
`setBusy(true)` in AssistantView has its `finally` or straight-line reset; the only one that could stand was the awaited move.

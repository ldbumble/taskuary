# Speed findings - 2026-12-15 (for Codex to review)

Goal (the owner): every button instant - Next, Back, row/search click, typing, Send - on HIS long tasks, with agents running.
Measured on his live app: Next onto a 1,271-row / 5.3 MB chat 12-17 s before `d8356cae3`, 1.2 s after. Still slow: Back 2.6 s,
the rail (`/api/funnel/pile`) up to 4.6 s and read 34 times in 4 min while an agent streamed, typing in a card on a long task.
Two independent Fable reviews (read-only, measured on a test fixture and on his live pid) found the causes below. Nothing here is fixed yet
unless it says so. Each item: cause, evidence, smallest fix.

## A. Typing in a card's text box (still slow on long tasks)

1. **Every pause in typing re-reads and redraws the whole chat** (biggest; high confidence).
   - Each key calls `holdEdit`, saving 400 ms after the last key (`website/src/heldEdits.js:33`, `ReviewDecision.jsx:99`). The server's
     `hold_review_edit` pushes `task-changed` (`taskuary/store.py:6809-6818` -> `_poke_review` 6307-6326); for an email card `_owners` ->
     `set_review_sid` pushes it again (`server.py:8383`, `store.py:6858`).
   - That push wakes the chat read (`GeneralWorkspace.jsx:405`), the task read (`TaskPage.jsx:846`), the rail pile (`AssistantView.jsx:1938,1945`)
     and `forgetTasks` (`taskDetail.js:175`). No chat row is memoised (`Conversation`, `GeneralWorkspace.jsx:562-609`) and `Md` re-parses markdown
     on every render (`md.jsx:242`), so every landed read redraws every row.
   - Measured: 5 bursts of 5 keys with 1.6 s pauses -> 14 main-thread blocks of 0.9-1.2 s in 17 s.
   - Fix: a held edit changes nothing anyone else draws - `hold_review_edit` writes `OwnerEdit` without `_review_changed`; `_owners` skips the
     write when the draft is already his. Then memoise chat rows (by row id + rev) and the parsed markdown.
2. **Every key restyles every row** (high confidence).
   - Two sibling `:has()` rules make every row re-check on each key: `generalWorkspace.css:67` (`:has(+ [data-tq-turn-unborn]:last-child)`) and
     `:179` (`.tq-aui-message:has(+ .tq-aui-user-more)`). Measured: one style pass of 537 elements per key, 20-38 ms; with both rules removed, 0.
     Linear in rows (~2.7x on his chat).
   - Fix: `Conversation` knows each row's neighbours - set an attribute on the row and drop both `:has()` rules.
3. Smaller per-key costs: `AssistantView.jsx:2022-2066` runs `querySelectorAll` + 2 `getBoundingClientRect` over the whole DOM on each keydown
   (keep a ref to the live card); `DraftField` with marks still measures per key (`ui.jsx:1606-1620`); disabled `<textarea>` on settled cards
   restyle per key (draw settled words as text).

## B. Next / Back / opening a task while its agent works

4. **A working task is always opened cold** (high confidence, from code). `5e7a48790` marks a streaming task's held read `stale`
   (`taskDetail.js:175`); `fresh`, `openRead`, `heldName` then refuse it (`:22`, `:72`), so Next/Back onto it is a full server open.
   Fix: patch the held copy with each pushed step (`chatStore.stream` from the `taskDetail` listener) and keep it fresh; stale only for a step
   on a turn it does not hold.
5. **`/conversation` serves every row on each read** - `chatlog.read` selects and JSON-decodes all rows (1,389 on the fixture; 230-380 ms
   with real-size tool outputs). Fix: serve only rows after the page's `since` (needs the four writes that change a row without bumping its
   revision fixed first: `store.py:1581`, `cardrow.py:132`, `turnend.py:296`, `chatlog.py:1759`).
6. Each streamed step redraws all rows (no row memo) - same fix as A1's memo. Agent state outside steps can lag up to 3 s mid-turn (only the
   backup poll reads it) - confirm which fields.

## C. The rail (`/api/funnel/pile`)

7. **The pile is rebuilt per burst of non-step writes, ~0.1 s warm and up to 4.6 s under load, even when nothing it shows changed.**
   Readers: `AssistantView.jsx` `reloadFor`, woken by task-changed / feed-changed (at once for the task on the table, else <= 1/s); the page
   already dedupes in flight. About half the warm cost is `funnel_presentation.present()` hashing and copying every item on every read.
   Fix (server): answer a `since` read with "same" from a name (cached build's mark, the walk's place, `current`, `fyi`) before
   `funnel.present` / `page_fyi` / `since` run - the pattern `chatlog.stamp` uses for the chat. Measure first whether live seconds are build
   time or `store.lock` waits (his log's `store.lock: held Ns by ...` lines).
8. Opening a task fans out ~14 `GET /api/messages/{id}/attachments` + 3 `GET /api/tasks/{id}/runs/{run}` (42 attachment reads took 4.0 s in
   one window) - fold into the open's one read.

## D. Held, not merged: branch `busy-server` (421a2050b)

Splits streamed steps (`chatlog_task.Steps`) from other chat writes and keeps the task read / agent state across steps (statements per read:
task 53->3, conversation 33->22, open 79->25). Fable: **merge with changes** - the kept read goes stale for up to 15 s on: a write-up
running (memory only), a start standing behind an open turn row (showed "agent done" while working - locked rule 6), files written mid-turn.
Before merge: one name function shared with `_open_name` (nothing kept while a start or write-up is in flight), an invariant test that every
non-step change (card raised/settled, his line, question, turn start/end, write-up stage, session end) makes the kept read equal a fresh one,
and a timing on real-size data.

## E. Already merged today
- `5e7a48790` streamed steps drawn as pushed; off-screen working task not re-read per step (but see B4).
- `d8356cae3` long chat opens as a read and a draw (native text-box sizing, tables measured once, off-screen rows skipped). Next 12-17 s -> 1.2 s live.
- Fable: `cfe9adbb2` (approval card elapsed time) is fine - the timer is local to the one busy button.

## Proof required for every fix
A test that fails on the old code; then a recorded click-through on the owner's LIVE app with an agent streaming on a long task
(scratchpad `livenext.mjs` / `livetype.mjs` pattern: row click, Next, Back, typing in the message box - never a press that marks, sends or
approves). Idle copies and the demo world don't count.

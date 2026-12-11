SEARCH PICK OF A CLOSED TASK - demo world (taskuary --demo world via browser/press-keep.mjs), recorder.mjs at 30 fps, 1440x900.
Done: Search (Ctrl+K), type a closed task's title, click its Task hit.
Should be seen: the task and its rail row together on the frame after the click, the row in the slot it keeps; nothing moves when the rail read lands.

before.jpg (master 7569ddf): task drawn at +0; its rail row absent (Tasks 23) until the rail read at ~+1.7 s, when Tasks becomes 24 and the rail jumps.
after.jpg (this branch): task and ringed row at +0, at its arrival slot; the rows under it glide down beneath it; the walk answer (+~150 ms)
  refines the row's words in place; the rail read (~+1.7 s) changes nothing on screen.
Per-frame sampler (row index in the rail, its key, page drawn): row index fixed from the first frame to the end; key task:N -> the rail's
  processing key at the answer, same slot.
Requests on the search pick and on a rail-row click, same demo world: POST /api/walk/open, GET /api/tasks/N/conversation (the chat card worker's
  run-tail wake, on both roads), GET /api/funnel/pile behind the answer. Equal.
Verdict: pass.

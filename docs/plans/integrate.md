# integrate: the gap branches on card-row, one merge each (2026-12-10)

Branch `integrate`, from `origin/card-row` at `ccc30883d` (it did not move again). Each branch is one `git merge --no-ff`, so one `git revert -m 1`
takes it out. `master` not pushed, nothing tagged.

## Merged and standing
| branch | merge | conflicts, and how resolved |
|---|---|---|
| gap-small | `11d65fcdf` | none |
| gap-bulk | `9916a4586` | `bulkcard.run`: bulk's rows read once, card-row's "set aside by his line" refusal kept on it; bundle rebuilt |
| gap-page | `566d50d3f` | bundle only, rebuilt |
| gap-speed | `76759aa5a` | `store.decide_review`: speed's `_no_went` around small's `post` column; `server.decide`: both; bundle rebuilt |
| gap-done | `c06d58408` | bundle only, rebuilt |
| gap-core | `af85bc5d0` | `server.decide`, `press.js`: three branches each built "a press answers at its claim". ONE road kept: core's (`Prefer: respond-async`, nothing in memory), answering page's row (`chatlog.pressed_row`, what `chatStore.settle` reads). Deleted: speed's `_press_behind`, `_BEHIND`, `DecideBody.behind`, `store.LEFT`; core's second row shape and `rev`. Speed's two tests re-pointed at the header; `test_pressroad` reads the one row. LOCK taken as core rehashed it (its commit states the owner's OK) |

## Merged, then reverted: left out
| branch | merge / revert | why |
|---|---|---|
| gap-mail | `a0b385c4e` / `8dc5da6d0` | gap-review: DO NOT MERGE as is (queued header with no card after a restart, a press waking twice, lines of his removed unasked, ~50 reds) |
| gap-turns | `538d805e6` / `128247d3c` | gap-review: DO NOT MERGE (contract tests, a turn Taskuary starts itself). Its head moved after the review: needs a new one |
| gap-parity | `c7fab69de` / `60c1eadeb` | gap-review-2: DO NOT MERGE (the code host's sign-in keyed to a host the agent names; the never-list read through a listing; writes and deletes outside unpressed) |
| gap-goal | never merged | built on gap-mail: it cannot come in without it |

The reviews landed minutes after these three merges were pushed; each was reverted as read. To bring one back: revert its revert, then merge its new head.

## What each review asked, and whether done (each its own commit)
- **gap-bulk** (5, 8): invariant seeds off `_save`/`BOOT` -> `36b6e9f38`; tab tests seed `Form` -> `3d5da49e1`; the bar finished during a retry -> `7b66ae205`. Not done: `Went` beside Status, tabs re-read from `kind == 'post'`.
- **gap-small** (6): already card-row's side after its rebase (no diff). "Read once" twice -> `2d23efd6f`; dead `plural`/`textOf`/`BriefLine` -> `3dfbc5f53`.
- **gap-page** (7): three tests restored -> `1f12e168a` (`paintable`'s stays gone with its function); a lost push after a press -> one rev poll, `b874d339a` (so Approve is 1 POST + 1 rev poll; the React effect that wires it is not mounted by a test); dead `applySince`, `waiting` -> `3fc5a68b5`. Not done: `waits` decided twice, `component`'s `shell_act` case.
- **gap-speed** (1, 2): Next on a cold rail, the rail built in the transaction -> `fad3bf58f`. Not done: 3 (`CHAT_KEPT` 15 s), 4.
- **gap-done** (1, 2): the stale stop -> `592407621`; a failed stop owed, retried, said once true -> `57859ee32`; `dac5b5a77` a test. Not done: 3 in full (the owed stop is in memory, retried on session reads and at Quit, no timer; `stops_settled` has no product caller); 4 (the 150 ms bound fails on a loaded box).
- **gap-core**: no review on the remote yet.
- Merge-caused test fixes: `3b78f6576` (the core world compared an answer's own count), `e39445e1d`, `0896d8458`.

## Tests
- Website `npm test`: 2150 pass, 0 fail (at `986e26f1e`; the later page change ran its own file).
- Python, full, `-n 8`, at `986e26f1e` (parity still in): 17,996 passed, 125 failed. After the fixes above the files that failed were run again: see the last section.
- NOT re-run in full after the last ten commits: the box ran out of time.

## Red and left
- **gap-done's own, not fixed:** `test_walk_open_answers_at_once.py` x2 (a heading's open and the heavy Next no longer carry the rail: red on `origin/gap-done` itself, green on gap-speed). The phone and an older page read that rail - his call or a fix on the branch.
- **Also red on card-row and master, untouched:** `test_shell_gate` x10 (red in the full run, green in the last), `test_realloop_presses` x2, `test_load_reads_once`, `test_agent_lights`, `test_conversation_list`, `test_ideas_triage`, `test_latest_wins`.
- **Under load only:** `test_moves_instant` (150 ms), `test_wabridge` x1, invariant seed 3 (card-row's too).
- Found, not fixed: `chatlog._unjoin` fails every read of a task whose kept log holds both a `j:` row and its `m:` arrival.

## Net lines vs origin/master
`taskuary/` without `web`: +1301 -982 (net +319). `website/src`: +281 -486 (net -205).

## Last run
At `0896d8458`, the 28 files that had a failure + `tests/contract` + the lock, `-n 8`: 2,046 passed, 14 failed, 1 error. Contract and lock: green.
Invariant seeds: 59 of 60 (seed 3). The 14: the two rail tests above; `test_moves_instant` x2, `test_wabridge`, seed 3 (load);
`test_core_simple_spec::test_one_act_to_three_people...[api]` (once, under load, NOT rechecked alone - treat as open); the rest are card-row's.
The error: `test_conversation_list::...reopening_mail...` (not rechecked). `test_shell_gate`'s ten passed in this run.

NOT READY - three branches are left out on their reviews (one a security finding), gap-done reddens two rail tests, gap-core is unreviewed, and the full suite was not run again on the final head.

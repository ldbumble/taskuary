# Audit: deleting several things asks once per thing

2026-12-10, branch `audit-bulk-press` (base `merge-1209`). His words, 12-09: "For approval to delete something it asks 20
times." It breaks locked rule 8 - "one call with `items` (one act to many people) is one card that does every item with
one press" - and his "Bulk cards one press of course" (2026-11-29).

## The roads, traced through the real code

Every road ends in `proposals.queue` (proposals.py:829): **one call in, one review row out**. Only a call's own `items`
gathers rows into one card (agenttools.py:1270 `_many`, the rows share a Batch).

| road | where a call becomes a card | N similar acts today |
|---|---|---|
| a connection's own tool (`github_close`, `aws_s3_delete_object` ...) | agenttools.py:1524 `_system` -> `_card_call('propose', kind=system)` | **N cards** - the schema took one target (systemtools.py `spec`) - FIXED |
| `propose` with `items` | agenttools.py:1270 | 1 card (tests/test_bulk_card.py: 40 issues, 25 emails) |
| `propose {kind: command}` with `items` | shellgate.py:1044 `command_for` | 1 card on his screen, **agent told "Nothing was filed"** - FIXED |
| a shell line the gate holds | shellgate.py:701 `check`, card at :738 | 1 card per line: a line that loops counts once; N lines are N cards |
| a browser click, an outside MCP tool, a desktop act | browsergate.py:1139-1149, gate.py:275 `held`, agentdesktop.py:319 | N cards, one per held call |

Run in a scratch home: `git push origin --delete a b c d e`, `git branch -D a b c d e`, a `for` loop of deletes and an
`rm -rf` of five paths are each **1 card**; the same five as five lines, each approved before the next, are **5 cards** -
his yes is kept by the exact line (gate.py:168).

## The roots

1. **Bulk lived on one tool, and the natural call was another.** Since 2026-12-09 every operation of a connection is a tool
   of its own, the call every road makes. `items` existed only on `propose`; `_system` built the card from one call. Twenty
   deletes were twenty calls, each a card holding its agent (locked rule 3).
2. **Three places decide what one call's cards are, and they disagreed.** `_many` counts the cards by each door's answer
   (`review`); `command_for` answered without one; `cardqueue._turn` (cardqueue.py:177) groups shell steps by session, turn
   and folder; `cardqueue.needs_agent` called every shell step one "its agent carries on after". So one call of five
   commands stood as one card for him while its agent heard "Nothing was filed, so no card stands" (it says it can't, and it
   can). Two tell-once roads beside it (`shellgate._batch`, `verdicts.QUIET`): a list card's shell rows each told and woke
   the agent, then the run told it again (it says duplicate things).
3. **A held call is one card, and it holds its agent there.** The older "a turn's held steps are one card, one Approve"
   (shellgate.py:758 `turn_of`, cardqueue.py:202) gathered steps while the agent ran on; since 2026-12-01 the call waits at
   the card, so the second step is only made after his press on the first and is "the next card, never a row of the one he
   pressed". With the yes kept by the exact line, N lines, clicks or outside-tool calls are N presses by construction.
   Nothing removes this without a new press: it is his to decide (below).

## What is fixed (pushed, targeted tests green)

- **Every tool that writes takes `items`** - propose's own schema entry, generated (systemtools.py:73 `_many`, :98 `taken`;
  a modelled AWS operation's items are each its model's call whole). `_system` hands them to propose's one bulk road
  (agenttools.py:1527). A refused item is answered with the call of the tool the agent called, never `propose`.
  Tests: `test_a_connections_own_write_tool_takes_items_...`, `test_a_refused_item_of_a_connections_own_tool_...`
  (test_bulk_card.py), `test_a_modelled_operations_write_to_many_is_one_card_...` (test_systemtools.py).
- **Several commands in one call are the list card, and said so.** `command_for` / `push_for` name the card they filed;
  a command his press itself runs (no call waits on it) finishes on its card, so it shares one (cardqueue.py:346); a row
  of a list card's run is not told on its own (shellgate.py:1184). Test: `test_five_commands_in_one_call_are_one_card_...`.
- Ran green: test_bulk_card, test_systemtools, test_agent_toolbox, test_harness, test_shell_gate, test_shellgate_trusted,
  test_floor_bypasses, test_approve_carries_on, test_held_steps_one_card, test_set_siblings_stay, tests/contract (untouched).
- Lines: source **+29 / -10** (4 files), tests +60 / -1 - not a net delete: what could go is B below, not removed unseen.

**One thing he will see differently** (inside rule 8, said here so it is not a surprise): several `command` items in one
call were drawn by the held-steps card, which stopped at the first step that failed; they are now the list card every
other bulk act uses - every row is run, a failed one marked beside the rest. Not recorded in a browser (rule 5's
recorder): it needs a watch on the demo world before release.

## What needs his OK (written, not built)

**A. One yes for a run of the same held act** (a shell line, a browser click, an outside tool: no list can exist). It
changes AGENT-DESIGN pillar 4's "A remembered yes is the exact act he pressed, never 'the same kind of act on the same
target'". Proposed text, an addition to locked rule 9:

> A held step's card may carry a second press, "Approve all like this": until his next line on that task, a step of the
> same tool and verb in the same folder, repository or site - only what it names differing - runs without a new card,
> and is written on that card as a row, with what came of it. It never covers what the rulebook walls (a payment, his
> secrets), what ships or speaks for him, or a step whose target cannot be read. His next line ends it.
> Asked: yes or no; and which kinds - only deletes (`delete_outside`, `destroy_repo`), or more.

**B. One multi-step card, not two.** The held-steps card (`shellgate.approve_steps`, the page's `heldGroups`) and the list
card (`bulkcard.py`) both draw "several steps, one press" with different rules (stop at the first failure / run every
row). Folding the first into the second would delete its ~45 lines and one page component, and changes what a turn's
held steps look like. Ask: should steps held together stop at the first failure, or run all and mark each?

**Seen on the way, not this symptom.** `github_close` with no `number` or `repo` still raises a card (rule 1: "A bad card ... is never shown"). A connection's
own tool's schema takes neither `after_press`, `todo` nor `found`, which every `propose` call takes.

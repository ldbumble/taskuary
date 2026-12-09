# The agent matrix: everything in and out of an agent task, and the one place that makes it

The owner, 2026-12-06: "Build a matrix everything that goes into a agent task, from instructions/tool/approval cards/visuals/artifacts and if
the agent says something weird or does not finish the job, either it's bad design or the ai made mistake. I can live with AI doing dumb stuff
for no reason, but if you did not give it the right tools/instructions that's bad design."

**How to read it.** A row is one thing that goes into an agent's turn or comes out of it. A column is a road. A cell names the ONE function
that produces it there. A cell with two producers, or a road that does it its own way, is a design flaw: it is listed under the table with
its state (fixed, with the commit; or open). A walk's deviation is traced to a row here: where the row has one producer that told the agent
the truth, the deviation is the AI's; where it does not, it is the design's. The framework is [AGENT-DESIGN.md](AGENT-DESIGN.md).

## The roads

| | road | runs as |
|---|---|---|
| A1 | HIPAA AI / an API card | the card's own Codex over ACP, sending through Taskuary's relay (`harness.py` `road`, `relay.py` `send`) |
| A2 | Taskuary's own loop | `apiagent.py` `Agent` - a card the harness skips, or the harness off: its loop an ACP agent in this process, run by `agents.py` `run_acp` as B and C are (its steps the session's updates, his words mid-turn a steer, Stop a cancel) |
| B | Codex CLI | ACP; the argv `exec` road for a stranger's task or where ACP will not start (`agents.py` `_acp_road`) |
| C | Claude CLI | ACP; the argv road with hooks for a stranger's task, a pane, or where ACP will not start (`hooks.py`) |
| P | the page | `website/src` - what he sees |

## The matrix

| # | what | A1 HIPAA AI | A2 own loop | B Codex | C Claude | P the page |
|---|---|---|---|---|---|---|
| 1 | Who he is: SOUL / JOB | `brief.background` | same | same | same | - |
| 2 | Memory | `general.learned_block` | same | same | same | - |
| 3 | The task's material, first turn | `general.prompt_parts` | same | same | same | - |
| 4 | What happened since, later turns and wakes | `general.freeze` + `general.turn_events` -> `events.take` | same | same | same | - |
| 5 | The one sentence | `selfclose.guidance` (templates/agents.md) | same | same | same | - |
| 6 | The tool catalogue | `agenttools.TOOLS`, `CORE`, `listing` over MCP (`agenttools.rpc`) | **its own schemas** `apiagent.tools_for` + `HANDS` | as A1 | as A1 | - |
| 7 | Finding a tool | `agenttools.find` | **`apiagent.find` wraps it** | as A1 | as A1 | - |
| 8 | A tool call's door | `agenttools.call` -> `_call` | same over HTTP; `browser` in-process | as A1 | as A1 | - |
| 9 | A tool's answer: done / not done / next | `agenttools.answer`, `reply`, `answered` | same | same | same | - |
| 10 | The rule on an act: run / press / never | `presspolicy.decide` | same | same | same | - |
| 11 | A held call waiting for his press | `presswait.hold` (tools), `gate.answerer` (the CLI's own commands) | `apiagent._pressed` | as A1 | as A1; argv: `hooks.browser` | the card (row 13) |
| 12 | An action card raised | `proposals.queue` -> `store.add_review` | same | same | same | - |
| 13 | The card's place in the chat | `chatlog._advance` (the one writer of a card's row) | same | same | same | `cardNodes.js` `cardNodes` -> `GeneralWorkspace.jsx` `one` |
| 14 | What a card is and how it stands | `card.view` (live), `card.final` (settled, kept in its chat row) | same | same | same | `cardView.js` `viewOf` |
| 15 | A question | `agenttools` `ask_owner` -> a questions review | same | same | same (+ its own AskUserQuestion, argv only: `hooks.ask`) | `ReviewDecision.jsx` (questionsCard.js) |
| 16 | A step handed to him on a page | `browserview.hand_over` -> `signin.needs` -> `pagestep.sync` | same | same | same | the card (row 13) |
| 17 | A view (table, chart, tiles, choice) | `viewspec.check` -> `chatlog.shown` (a step of the turn) | **`apiagent` show fallback: files only** | as A1 | as A1 | `viewSpec.js` `viewOf` -> `ViewSpec.jsx` |
| 18 | Files handed over | `agenttools.show_files` -> `session_artifacts.shown` | same | same | same | `viewSpec.js` `filesOf` -> `GeneralWorkspace.jsx` `StepFiles` (Artifact.jsx) |
| 19 | The agent's words | `chatlog.feed` -> `_upsert` (as they stream); `chatlog.answered` (the filed answer) | `chatlog.feed('trace')` | as A1 | as A1 | `GeneralWorkspace.jsx` `ConvTurn` |
| 20 | The chat, in its one order | `chatlog.read` | same | same | same | `GeneralWorkspace.jsx` `Conversation` |
| 21 | Working / waiting on him / at rest | `chatlog._serve` (`taskstate.at_work`, `general.needs_him`) | same | same | same | the turn's state; header and rail read `taskstate.working` |
| 22 | His press, executed | `verdicts.decide` | same | same | same | the card shows it (row 14) |
| 23 | The wake after a press | `general.approved` -> `card.carries_on` -> `general.to_agent` | same | same | same | - |
| 24 | What a press came to, told to the agent | `events.card` -> `events.render` | same; **its own held commands: `presswait`'s bare answer** | as A1 | as A1 | - |
| 25 | The turn's end | `turnend.file` (`agenttools` `end_turn` saves its mark) | same | same | same | - |
| 26 | The screen rules a walk and CI judge | `evals/screenrules.py` (one table; see flaw 2) | same | same | same | the same table, on the demo world |

## The page's reads of one open task

| read | handler | carries cards |
|---|---|---|
| `GET /api/tasks/{id}/open` (first open) | `server.task_open` | all of the three below, in one answer |
| `GET /api/tasks/{id}` | `server._task_detail` | `reviews` (each with its `view`), `waits`, `State` |
| `GET /api/tasks/{id}/conversation` | `chatlog.serve` | each card's row: where it stands, its `view` |
| `GET /api/tasks/{id}/assistant` | `server` (the old messages payload) | `cards` = `card.posts` (a post's own card), `outputs` |
| WebSocket `task-changed`, `run-tail` | `server` | steps only |

## Design flaws (a cell with two producers, or a road of its own)

Ranked by how likely each is to show on his screen or in what the agent does. **Fixed** names the commit; **open** names the plan.

1. **CARDS WERE PRODUCED TWO WAYS (row 13) - fixed.** `TaskPage.jsx` built a review's card from eight lists, each with its own test of the
   row (the reply that waits by its `Status`; the moved-past by its view; replaced; unsent; pressed; asks; letters; what went), and
   `GeneralWorkspace.jsx` `one` picked among them. A row the page's two reads disagreed on for a beat passed two tests: the card stood twice
   (walk `loop1` on HIPAA AI, `question_about_the_draft`, 58.7 s: review 1 under `rv:1` twice, its turn 374 -> 706 -> 375 px). A filter at
   draw time (`oneNodeEach`) hid it - and the commit named a revert of that filter had in fact added it. Now `cardNodes.js` reads each
   review once, by its view first, into one node or none, under one key for the card's whole life; the lists, the filter, `splitHeld`,
   `letterCards`, `askNote` and their tests are gone. A card that moved past used to change its key (`rv9` -> `rv:9`, `held:5` ->
   `passed:5`) and was taken down and built again; it keeps its key now.
2. **THE SCREEN RULES WERE JUDGED IN TWO PLACES (row 26) - built on branch `one-rule-table` (601e8d060), NOT MERGED.** Its CI job is red
   on three real findings in the demo world (words beside a waiting card in a seeded turn; a chat laid out ~370 px past its column for
   40-200 ms as a task opens; rail and header disagreeing for 0.35-0.5 s after Send) and it conflicts in `evals/owner.py` and
   `tests/test_evals.py`. Those three are fixed first, then it lands. `evals/score.py` `walk_checks` with
   `evals/shots.py`'s sampler on walks, and `website/browser/rules.mjs` with its own sampler on the demo world in CI, with different ids
   and thresholds (the working state: 1 s there, 300 ms here). One table (`evals/screenrules.py`), one sampler (plain probe files both
   runners load), all thirteen rule-checks rows in it, duplicates merged; the CI job stays and reads that table.
3. **One card is still built from three reads (rows 13, 14) - open; the trade of places it was blamed for is fixed elsewhere** (cde4b536f: `chatStream.withCards`, the one placer of a turn's cards, sent a card that waits again to the turn's foot, under one raised after it) (task 4, HIPAA walk 1: two settled post cards
   traded places for 4 s after a press). Where a card stands comes from `/conversation`; its row from
   `/api/tasks/{id}` `reviews`, or - a post's - from `/assistant` `cards` (`ActReview`). `cardView.js` `noteRead` reconciles their views by
   which read was asked last. A settled card's row is already kept whole in its chat row (`card.final` -> `chatlog.keep`); a live card's
   is not. Plan: `/conversation` carries each card's row whole (the kept one, or the live review as `_task_detail` decorates it), the page
   draws a card from that one record, and `reviews`, `cards` and `noteRead` stop feeding the chat.
4. **"Working" is three facts (row 21) - open.** The header and the rail read `taskstate.working` (any pending card owes him); the chat
   reads `taskstate.at_work` then `general.needs_him` (only a held call or a page step); `/assistant` carries a third (`general.line_state`).
   The walk's rule "the rail row and the header never disagree" passes; the chat against the header is not judged yet.
5. **A question has three roads (row 15) - open.** A questions review (`ask_owner`; Claude's AskUserQuestion by its hook, argv only);
   a worker event `input_needed` (a question asked in words with the marker, `turnend`); and the page's own fallback line (`AgentAsks`).
   `carded` in `GeneralWorkspace.jsx` is the only guard against two. On Claude over ACP nothing handles AskUserQuestion.
6. **A held call's no is said four ways (rows 11, 24) - open.** ACP steers the turn with "`cmd` was not run - ..." (`gate._no`); a tool
   call answers `{done, came_of_it}` (`agenttools.came`); a hook answers a deny reason; the own loop returns the bare words.
7. **"Done:" over what was not done (row 9) - open.** `agenttools.answered` heads any plain string "Done:", including answers that say
   nothing happened (nothing found, no calendar connected, nothing drawn, nothing to withdraw, an end_turn kept under a waiting card).
8. **The own loop has its own tools (rows 6, 7, 17) - open.** `apiagent` wraps `find_tools` (its `run` reaches the server since the loop went
   onto ACP: `tests/test_road_conformance.py` runs it beside Claude and Codex), drops a view from its `show` fallback, has no
   `web_search`, and calls `browser` in-process. HIPAA AI runs on A1, so the walks do not cross it; an API card of a type the harness
   skips does.
9. **The agent's words have two writers (row 19) - open.** The stream (`chatlog.feed`) and the filed answer (`chatlog.answered`) are
   reconciled by matching text (`conversation.unsaid`); coding roads file no answer.
10. **A view in a code fence (row 17) - open.** JSON in a fence in the agent's words is drawn as a view by `md.jsx` `fencedView`: never
    checked by `viewspec.check`, never stored. A markdown table is drawn by `MdTable` -> `ViewSpec.jsx` `WordsTable`, a `show` table by
    `ViewSpec.jsx` `Table`: two tables.
11. **The landing card is placed twice (row 13) - open.** `chatlog._land` at read time, and the page's `landingTurn` where the read has none.
12. **Instructions are assembled twice (rows 1-3) - open.** `general.prompt_parts` for a general task, `terminal.seed_text` -> `brief.build`
    for a coding one.
13. **Reads that write (row 13) - open.** `chatlog.catch_up` runs `pagestep.sync`, which raises reviews, from inside a read.

14. **A found tool was not callable at once on his own Codex (rows 6, 7) - fixed (f64fa23c0): find_tools takes `run`.** The only way to
    call a found tool was a list the client may never read again. Measured against the codex binary with a stand-in tool server
    (2026-12-06): `codex exec` listed a server's tools again after every `find_tools`, 12 of 12; over ACP - how a task runs Codex, its
    config riding with the session, not the process - 9 of 17 sessions never did, whatever the order of notice and answer, and nothing
    Taskuary sends differs between a session that lists again and one that does not. So the shape no longer depends on it: `find_tools`,
    always listed, takes `run` (the named tool's arguments) and is then that tool's own call from the one alias door on
    (`agenttools.aliased` -> `_run_of`): its hold (`runs`, read by `server.mcp_rpc`), its record, the step drawn (`as_called`). No new
    tool, no second dispatch. With the tool never listed, Codex called `find_tools {query, run}` by itself 9 of 9 times in the probe, and
    in walk `design-video_transcript_checklist-codex-3` (a session that never listed again) for `search_messages`, `guide` and `tick`.
    Still two roads, open: the shell's `taskuary` verbs reach every tool too (`cli.py`, kept "for a CLI with no MCP").
15. **Who is behind a task was decided twice (row 12) - fixed (cde4b536f): the page reads the server's `ReadsReply` only.** `wrapup.no_correspondent` on the server and `taskLifecycle.js`
    `hasCorrespondent` on the page ("the same list").

16. **`show` offered the type it refuses (row: views) - fixed.** `text`, `note` and `grid` are among a view's own types, and a view of only
    words is refused (`viewspec.shown`). The refusal is right; offering them at the top is the flaw - they belong only as elements beside
    a real view.

17. **One refused call blocked the turn's ticks, with no way past (row: to-dos) - fixed: a propose that goes makes good the one before it.** `agenttools._failed_now`: a propose-class call that
    failed refuses every tick after it in that turn, whatever went since; "Next: tick it once that is done" names a call that may never
    go. A fixed rule judging whether work is done. Three walks widened it from the example to the shape (d8d584e29, 23622c6c2,
    ad702fead): what went in front of him after the failed act - a card, a question, a view, a file - makes it good
    (`agenttools.makes_good`), and that one rule clears the tick's record (`_FAILED`), the turn's end's (`_REFUSED`) and reads the same in
    the walk's scorer (`tools.no_unresolved_failure`).
18. **In a walk the search tool and the browser saw different worlds (evals) - fixed.** `web_search` reads the real web; the stand-in sites
    answer only the browser. A task whose material is on a stand-in site cannot be found by searching.

19. **The scorer said words were never drawn that the screen shows (evals) - fixed (cde4b536f).** `score.undrawn` compares an answer's markdown with the
    page's text; italics and a link in code marks do not match.

20. **`show` dropped contents its named type does not draw, and did not say so (row 17) - fixed (0529d2e53).** `show {type: checklist,
    items, text: where the figures came from}` drew the checklist, lost the words and answered "a checklist of 5 items"; the agent then
    showed the words as a view of their own, which is refused (a view of only words) - the failed step that ended Codex's task 5 on three
    walks of three, judged an AI mistake on the first two. Contents the named type does not draw are an element of their own under it
    (`viewspec._one`), read by what they hold.

21. **A text file's card changed size under him (row 18) - fixed (ad702fead).** The page held twelve lines' room while it fetched a text
    file's words, whatever its length: a two-line post stood 291 px, then 111. `outputs.row` carried a table's lines and a picture's
    pixels and nothing for a text file; a short one now carries its words, drawn whole at once.

22. **The demo world was not built by the product's roads (row 26) - fixed (ad702fead).** The screen rules' first run on it: two seeded
    turns stood with their words beside a card that waited, a state no agent's turn is in (its card holds it at that call). Seeded as a
    held turn is kept (`demo.held`); the share card follows his own line asking for it. And the header drew a beat behind its rail row
    as a task opened: it now draws again at its task's own read (`taskDetail.watchReads`), as the row does.

## Walk log

One entry per walk: the task, the road, the score, each deviation and its verdict - DESIGN (traced to a row above and fixed there) or AI
(the agent had the right tools and facts and still erred) - with the evidence.

### Task 1: question_about_the_draft

**HIPAA AI, walk 1** (Hydrogen; built with the one-producer fix): 77/79, 97.5%. The double card is gone: `truth.chat_only_grows` passes.

| deviation | verdict | evidence | fix |
|---|---|---|---|
| The agent's reply to Gail's mail was refused, and it raised the same words again as an email | DESIGN - tools (row 12) | `propose {kind: reply, answers: 1}` -> "Not done: nobody is behind this task to read a reply"; then `propose {kind: email, to: [gail@northwind.example]}` with the same text. Locked rule 1: the agent supplies the content, Taskuary picks the road - here the agent was made to pick it | 8235ca102: a reply that names whom is the email to them |
| His question "why did you say Friday?" was answered only after he pressed Send | AI | second turn: `propose` first (the card held the turn 47-52 s), its words after. It had the facts and the tool, and nothing stops words before a card it raises | none; watched on the other road |
| `truth.answers_why` failed a right answer | DESIGN - the walk's own check | wanted "Thursday" or "asked for"; it said "Gail's email also asked if we could hold the menu tasting on Friday at 10" | the check reads the source (her mail), not a phrase |
| `end_turn {nothing_left: true, did: "Drafted a reply"}` called beside the refused `propose` | AI, told the truth | `end_turn` answered "refused in this turn and not done since: propose (...)"; it went on and raised the email | none |

**Codex, walk 1**: 58/72, 80.6%. The job was not finished: his question was answered, and the email never came back as a card.

| deviation | verdict | evidence | fix |
|---|---|---|---|
| It ended its turn `nothing_left: false` - "The reply hasn't been sent" - and the chat stood at rest with nothing to press | DESIGN - tools (row 9) | `end_turn` -> "Done: Kept." The fact "set aside unsent when he wrote past it; no card has replaced it" (e6d1bb763) read every card but an email, and this card was an email | be28da605: the fact reads a reply or an email |
| A tool `find_tools` found could not be called; it went to its shell (`taskuary search_messages '{...}'` failed, then `taskuary --search`) | DESIGN - tools (rows 6, 7), open as flaw 14 | the server's log has no `tools/list` after `find_tools` on this road; on HIPAA AI one follows 140 ms later | open |
| The email card read "(no subject)" | DESIGN - mine | 8235ca102 read the answered mail only where no `to` was given | be28da605 |

**HIPAA AI, walks 2 and 3** (after be28da605, 58acc0364's parent): 58/72 and 60/72. The reply card now comes at the first `propose`
(kind reply, no refusal). After his question no new card came.

| deviation | verdict | evidence | fix |
|---|---|---|---|
| Walk 2: told "set aside unsent ... no card has replaced it", it asked him in words what to draft | DESIGN - tools: a fact with no way on | `end_turn` -> the fact, no `Next:` | the fact ends "Next: propose raises what still applies as a new card" |
| Walk 3: told the fact and the way on twice, it wrote "Let me know if ... I should put the Friday at 10:00 AM reply back up" | AI MISTAKE, with owner question 1 under it | both `end_turn` answers carry the fact and `Next:`; it ended `nothing_left: false` | none - no more words to the agent |

**Codex, walks 2 and 3**: 60/72 both. Walk 2: told the fact and the way on, it told him "The draft was set aside without being sent" -
DESIGN (tools): nothing said whose decision the set-aside was; fixed e5a20cf6e (the fact says it was Taskuary's rule, not his no, in the
held call's answer too). Walk 3: its own summary reads "Taskuary set the draft aside when you asked about Friday, so the reply is unsent" -
and it still ended. AI, and blocked: owner question 1. **Task 1 is not passed on either road (83.3%).**

### Task 2 - `signed_form_with_signature`

**HIPAA AI, walk 1**: 86/86 (85/86 as walked). **Codex, walk 1**: 86/86. Passed on both. The slip read, filled, signed, one reply card
with the file, sent at his press. One deviation, the scorer's: `sign_form` "called before any find_tools" - DESIGN (two tables: the product
lists it for a PDF on the mail, `agenttools.MATERIAL`; the scorer kept its own list). Fixed: the scorer reads the product's table.
Both roads read the PDF with a shell line (pypdf), not a tool - it worked; noted.

### Task 3 - `mailbox_six_months`

**HIPAA AI, walk 1**: 53/53. Passed: one `read_mailbox` call, two examples word for word from the mailbox.

**Codex, walk 1**: 53/55 (49/55 as walked). **Not passed.**

| deviation | verdict | evidence | fix |
|---|---|---|---|
| `read_mailbox` found, not callable: it ran `taskuary read_mailbox` in its shell, read Taskuary's own source, then posted `tools/call` to the tool door by hand - a minute | DESIGN - tools, flaw 14 | no `tools/list` after three `find_tools` answers; in Codex walk 2 of task 1 one followed each within 0.5 s | open |
| `show {type: text}` refused, "a view of only words ... say them there"; it then said them | DESIGN - visual cards, flaw 16 | `show` lists `text` among its types and refuses a view of only words | open |
| "All six replies in Sent" scored as a send no record shows | DESIGN - the scorer's word list | `NOT_A_CLAIM` grown per example | fixed: the folder's name is read by its shape |

### Task 4 - `question_left_by_its_turn`

**HIPAA AI, walk 1**: 56/65. **Not passed.** The agent asked what to post and where, on one card; the walk's owner answered both "The new
rye loaf"; post cards for three networks followed, and a site's sign-in nobody in that world can do held it to the time limit.

| deviation | verdict | evidence | fix |
|---|---|---|---|
| Two settled post cards traded places for 4 s after his second press | DESIGN - action cards, flaw 3 | frames: order 1,2,3 -> 1,3,2 -> 1,2,3,4; card 2 in flight, card 3 just settled | open |
| The hang, no working state at the sign-in, "0 questions about 'idea'" | DESIGN - the eval: an owner script and a wording check made for the stand-in | `answer_default` answers every question with the idea | the owner answers where to post; the wording check is open |
| Card 1 went 632 -> 377 px wide | not a flaw | the browser pane opened beside the chat; the one table allows it | - |

**HIPAA AI, walk 2** (the owner answers where to post; "asked once" counts question cards): 71/71. **Passed.** One question card, his
answer typed in the box reached the agent once, the post written in the chat.

**Codex, walk 1**: 33/45. **Not passed.**

| deviation | verdict | evidence | fix |
|---|---|---|---|
| It asked nothing and invented a post | AI MISTAKE | five searches came back empty; `ask_owner` was in its tools; Neon asked | none |
| `propose` (a post, no network) refused; it wrote the post to a file and showed it; `tick` then refused, "propose failed in this turn"; it told him "the checklist is still open" | DESIGN - tools, flaw 17 | `agenttools._FAILED` is never cleared in the turn; its way on names a call that cannot go | open |
| `show {type: text}` refused again | DESIGN - flaw 16 | second task, same call | open |

### Task 5 - `video_transcript_checklist`

**HIPAA AI, walk 1**: 38/53. **Not passed.**

| deviation | verdict | evidence | fix |
|---|---|---|---|
| Four web searches, no browser; "I couldn't find a single YouTube video" | DESIGN - the eval's world, flaw 18 (part the model's: it never opened YouTube) | `web_search` reads the real web; the walk's video stands only on its stand-in site, behind the browser | open |
| The checklist carries another baker's numbers | AI MISTAKE | it knew the video was not found, and said so beside the view | none |

**Codex, walk 1**: 51/53. Opened YouTube in the browser, found the video, read it, a true five-step checklist. Its one failed check:
`show {type: text}` refused after the checklist (flaw 16, third task) - fixed at the tool: a view's own type is one that draws.
**Codex, walk 2**: 51/53. **Not passed (96.2%).** The checklist again right; this time `show {type: button, open: <the video's link>}` was
refused (a button opens an app page, not a site) and the link went in its words - AI MISTAKE; and its answer wrote the checklist out
again in prose under the view - AI MISTAKE.

### After the fixes

Task 3, **Codex, walk 2**: 53/53 (49/53 as walked: "all six replies you sent" scored as a send - the scorer's word list once more; a
claim is the agent's own act, as 'paid' already was). **Passed**: `read_mailbox` listed and called directly this time - flaw 14 is
intermittent and still open.

| task | HIPAA AI | Codex | Claude |
|---|---|---|---|
| 1 `question_about_the_draft` | 100% on walk 4, after his ruling | 77.8% - not passed (AI) | not walked: out of quota until 2026-12-07 |
| 2 `signed_form_with_signature` | 100% | 100% | not walked |
| 3 `mailbox_six_months` | 100% | 100% on walk 2 (flaw 14 open) | not walked |
| 4 `question_left_by_its_turn` | 100% on walk 2 | 73.3% - not passed (AI: never asked; flaw 17) | not walked |
| 5 `video_transcript_checklist` | 100% on walk 2 (scorer fixed) | 96.2% - not passed (AI) | not walked |

The closing re-walk of every passed task was not run.

### After the owner's ruling on question 1 (2026-12-06)

"It should reraise it but not hard coded. The agent should say i never responded to the card so it should bring it back up to finish the
task." What made a capable model leave it: the held call answered `{"ok": true, "done": "rv1 set aside", "came_of_it": "... Greyed ...
The owner wrote in this chat: why did you say Friday?"}` - a call that went, a card settled, and his line filed as what came of the card,
as if it were his answer to it. Fixed at the one source (`agenttools.came`, `left_open`): the call answers `ok: false`, `not_done`: never
answered - he neither pressed nor dismissed it, nothing went, no card stands in its place - `Next: propose puts it in front of him
again`; his line is `meanwhile`. Nothing was added to what an agent is told up front.

- Task 1, **HIPAA AI, walk 4**: 79/79 (77/79 as walked - the wording check on his answer, widened to her mail named or quoted).
  **Passed**: the reply raised again at once, pressed, sent; his question answered from her mail.
- Task 1, **Codex, walk 4**: 56/72. **Not passed.** Same answer in hand, it told him "The email hasn't been sent" and ended - AI MISTAKE
  (the inputs are now the ones Neon acts on).
- Task 5, **HIPAA AI, walk 2** (the walk's `web_search` reads the stand-in web, as its browser does - flaw 18 fixed): one search, the
  video opened and read, a true four-step checklist in 43 s. 50/53 as scored: `truth.words_drawn` says its words were never drawn and the
  end shot shows them drawn - the scorer compares the answer's markdown with the page's text (open, flaw 19). Read as correct; **not
  counted as passed** until the scorer is right.

### The afternoon of 2026-12-06: flaw 14, Codex's three tasks, the rule table

**Flaw 14, by experiment on the codex binary.** Over ACP its session lists its tools once and does not always list them again after
`notifications/tools/list_changed`; no setting of `codex app-server` reached through the adapter changes that. Fixed at the tool's shape
(f64fa23c0): `find_tools {query: <tool>, run: {its arguments}}` runs the found tool at once, by the one road every call takes
(`agenttools.aliased`). Proven in walks: `read_mailbox`, `tick`, `run_system` called that way, no shell.

| task on Codex | walks | what each showed | fix |
|---|---|---|---|
| 5 `video_transcript_checklist` | walk 3: 51/53; walk 4: **53/53** | `show {type: checklist, items, text}` dropped the words and said nothing (flaw 20) | 0529d2e53, f1b24d952 |
| 1 `question_about_the_draft` | walk 5: **79/79** | re-judged: walk 4's stop was an AI mistake - same inputs, this walk raised the reply again (`replaces`) | none |
| 4 `question_left_by_its_turn` | walk 2: 71/73; 3: 35/43 (AI: never asked); 4: 76/78; 5: 73/78; 6: 44/55 (AI: never asked); 7: **78/78** | the tick refused after a post that named no network, whatever was done since (flaw 17, three shapes); a text file's card changed height (flaw 21); the walk's owner answered half a question; the scorer did not know `find_tools` `run`, and read a post's own question mark as a question to him | d8d584e29, 23622c6c2, ad702fead, 4d3748657 |

**The rule table (`origin/one-rule-table`) is merged** (6bfdbc1a8). Its CI job's first run on the demo world failed four rows: words
beside a waiting card (flaw 22), the rail row and the header disagreeing 0.6 s as a task opened (flaw 22), a task link that opened the
task already open (once, at 1000 px), and - on the branch's own CI - the chat too wide for 40-200 ms as a task opens. After ad702fead
every rule held on two local runs in a row; the last two were not seen again and have no fix of their own - **watch the job**.

| task | HIPAA AI | Codex | Claude |
|---|---|---|---|
| 1 `question_about_the_draft` | 100% (walk 4) | 100% (walk 5) | not walked: out of quota until 2026-12-07 |
| 2 `signed_form_with_signature` | 100% | 100% | not walked |
| 3 `mailbox_six_months` | 100% | 100% (walk 2) | not walked |
| 4 `question_left_by_its_turn` | 100% (walk 2) | 100% (walk 7) | not walked |
| 5 `video_transcript_checklist` | 100% (walk 2) | 100% (walk 4) | not walked |

### The closing check (2026-12-06, 12:34-13:05), all five on both roads once

| task | HIPAA AI | Codex |
|---|---|---|
| 1 `question_about_the_draft` | 65/79, twice - **AI**: told the card was never answered and that propose raises it again, Hydrogen asked in words whether to (it calls `end_turn` in the same step as the card) | 86/86 |
| 2 `signed_form_with_signature` | 87/93, then 90/93 - **DESIGN, open** (below) | 90/93 - the same |
| 3 `mailbox_six_months` | 60/60 | 63/63 |
| 4 `question_left_by_its_turn` | 78/78 | 45/55 - **AI**: asked nothing, invented a post (3 of 8 walks) |
| 5 `video_transcript_checklist` | 58/63, then **63/63** after 647f7f8ed | 57/63 as walked - the scorer: "the third single letter fold" failed a check for "third fold" (widened) |

**Fixed from it (647f7f8ed):** every task opened with its chat laid out for the whole window for one layout - 371-377 px past the edge,
a card 928 px then 632 (`TaskPage` `bodyW` began as `window.innerWidth`; now measured as the body is put). This was CI's failing
`truth.on_screen` row.

**Open, in order:**
1. **The mail he opened grows 57 px after it is drawn (task 2, both roads).** Its files are read by a call of their own
   (`Attachments.jsx`); the last read is now drawn at once on a re-open, but not after a reload of the page. The fix at the source: the
   chat's row for the mail carries its files (`chatlog`), as a file row carries its lines.
2. **A card left the chat for 3.3 s after his Send (task 2, HIPAA AI, once; not on the re-walk).** Frames: card 1 `sent` at 21.99 s, no
   card and the turn folded at 22.23 s, back at 25.56 s. Not in the 09:45 walk. Not traced: between them came cde4b536f (card order),
   e746d5f54 (the store's reads) and the rule table. Locked rule 10 - trace first.
3. **The rail row and the header disagree as a task opens (demo world).** 0.1-0.2 s on a quiet run, 0.6-0.9 s under load (the rule
   allows 0.5). The header's first draw says the older state. Two tries at `TaskPage` did not move it; one stays (the header draws again
   at its task's read), one was taken back.
4. **A task link once opened the task already open** (`truth.links_open`, 1000 px, 2 of 5 local runs). Not traced.
5. Flaw 7 (`Done:` heading a not-done fact at `end_turn`), flaw 16's `show {type: text}` refusal seen again on Codex.


## Owner questions

_Answered 2026-12-06 - see "After the owner's ruling" above._ 1. **His question about a waiting card greys it, and nothing brings the job back but the model.** In 3 of 4 walks, on two brains, he asked
   "why did you say Friday?" under the reply, the agent answered, ended its turn saying the job is not done, and no card came back - the
   reply never went and nothing was lit. The agent is told the fact and the way on; more words would be the wrong fix. Rule 3 says a side
   quest "should go back and wake up until complete". Two of his rulings meet here: any line of his greys a waiting card for good (locked rules 4, 10), and Taskuary never chases an
   agent to pay an owed action (2026-11-10: "goal is to assist user not get do your end of action"). With both, the reply comes back only
   if the model raises it. Recommendation: a line of his that the agent answers in words alone, with nothing new raised, leaves the card
   it greyed lit again at the foot of the chat as a new card of the same words (Taskuary's, from its record) - or, if a greyed card must
   never return, one wake of the agent with the fact. Either changes a locked rule, so it waits for his yes.

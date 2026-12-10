# Fable review, 2026-12-10: is what blocks really blocking?

A second look, no product code. Six readers fanned out over master at `10a00fa26` (today's commits in two halves; what agents are
told; gates; rewrites and cuts; turn judges and timers); the judgement is mine. Thirteen of the strongest claims were checked in
source by hand; the other line numbers are the readers' and may be a few lines off. `core-pipe` and `fix-runcard` do not exist yet.

## Job 1 - today's work

**The count.** 129 commits on master since midnight: 62 touch no product code (26 are reports, the rest tests and builds); 67 do.
In `taskuary/` + `website/src` (no tests, docs, `taskuary/web`): **+1221 -943, net +278**. 53 commits grew the code, 10 shrank it.
Open branches: `add-monid` +153 net, `fix-roads` +76 net. The rule is "a fix deletes more than it adds"; the day did not keep it.

**The split.** About 18 commits removed something between the agent and him, about 23 added state or guards round a symptom, the
rest are speed and layout (neutral to his complaint). No model call was added. One new setting (`agentmarket_prices`, branch only).

| Removed a blocker (keep doing this) | net | what went |
|---|---|---|
| `eeacbb8eb` | -98 | prose a card call answered with: roads, who-sees-whom, read-backs |
| `b24884e98` | -82 | dead turn machinery |
| `37d1e436a` | -32 | two start roads folded; a silent non-start gone |
| `d1f41ac90` | -25 | "answering slowly" - a guess said as fact |
| `54759ef57` | -13 | two regexes that rewrote the agent's paths and links |
| `bfe4abe9f` | -2 | cuts of his words and the agent's (not all of them - see Job 2) |
| `fd9e9819b` `fcec1473d` `0e0ed7c73` `4b528d385` `24f11f54c` | ~-19 | triage's wordless card, a refusal, a second "stranger" judge, a click queue, an overlay |

| Code added round a symptom | net | why it will recur |
|---|---|---|
| `6f85c862d` `e8ffcd1e4` `1c7409292` `ee5a06749` `36b1ad3b9` | +38 | five patches in one day on one race: "does a call wait at this card" is in-memory state (`_HELD`, `_RAISING`, `Holds.over`, `_WOKEN`) read at different moments |
| `762d470c9` `fbb56bea5` | +7 | guards so Taskuary's own "left without finishing" is not said twice; `chatlog.py:847` reads a comment's ending against strings to decide state. The note is the thing he said to remove |
| `b38335250` | +3 | a sentence appended to every `find_tools` answer telling the agent where its job is done (`agenttools.py:587`). The forbidden fix, verbatim |
| `803a67d33` | +41 | half right (real result, refused at the raise); adds a `gh: ... (HTTP 4xx)` regex and a "Next: run ... as a call of its own" constant |
| `165af8159` `4229a7969`, branch `fix-roads` | +126 | three changes round one cause: the walled shell holds no code-host sign-in. A branches tool, a clone tool, flag allow-lists; tags, pulls and releases come next |
| `d042e724a` | +25 | code decides which task "owes" a sender and refuses the agent's email; adds a 30 s timer |
| `48dc80a2d` | +5 | a chunk counter propping up `_unanswered`, which judges the turn |
| `4d0426abb` `3c76d921e` | +10 | superseded the same day by `fcec1473d` / `fd9e9819b`; likely dead now |
| `2be37ec58` | +54 | a needed read, but its ids live in a process dict: after a restart it refuses |
| `f301330ee` | +9 | his ruling ("any post should ask"), built as method = speech: a GraphQL query, a search API or his own staging API cards, `python -c requests.post` runs. `AGENT-DESIGN.md:165` still says the opposite |
| `add-monid` | +153 | connector work is backbone; "price 0 runs unpressed" is a new exception to rule 9 its own plan doubts |

## Job 2 - what still stands between the agent's loop and him

A plain CLI agent gets his line, whole, and its own prompt. A task agent here gets about 450-500 standing words a turn, his line
under a heading and cut, a model on every click, and its prose edited before he reads it. B = backbone he named; L = locked, his word.

| # | Layer | Where | B? | The deletion, and what it costs |
|---|---|---|---|---|
| 1 | "This is not a plain chat ... not through your prose" plus three more rule sentences (95 of 191 words) | `templates/agents.md:1,5,7` | no | Cut to the one sentence + accuracy + ask-by-card. **L** (LOCK hashes the file). The first sentence is the literal cause of "would answer normally" |
| 2 | A guard model on every click, press, select; 45 s budget; unsure or late = a card | `browsergate.py:789-843, :65` | half | Judge only a press that sends a form or sits by payment fields; unsure runs unless irreversible. Not locked |
| 3 | His line re-headed "THE OWNER'S ASK", cut at 2000, inside a rebuilt 30k digest | `general.py:444-449, 2124-2183` | no | His line is the user turn, whole; the CLI's own session carries history. Risk: API cards with no session. Rule 12 pins order only |
| 4 | The agent's prose edited by string heuristics: repeated opener cut, paragraphs 60% like a card removed, an answer replaced, a table folded | `conversation.py:91-110`, `selfclose.py:381-393`, `conversation.py:384-411`, `chatStream.js:209-246` | no | Delete all four; a model that repeats itself shows it. None locked (table fold: pillar 6 pins the tool answer, not prose) |
| 5 | Triage decides whether mail on a worked task wakes its agent | `ingest.py:1797-1801, 1885-1902` | no | Every non-automatic mail goes to the agent as it arrives (rule 1). Cost: noisy notices spend calls |
| 6 | A side model sets aside or rewrites the agent's waiting card | `channels.py:1066-1090` | no | Delete; his line is an event, the agent re-raises. Breaks rule 1 today, arguably 11 |
| 7 | Turns Taskuary starts itself: retry on a clock (60..600 s, "by itself"), another AI takes the turn, start retries by a keyword tuple | `general.py:196-263, :2499`, `blackboard.py:379-384` | no | Keep the failed line + Try again. Keep the sandbox-wait branch (**L**, `test_sandbox_contract`). Contradicts locked rule 3 as written |
| 8 | Refusals that redirect: a file like a draft (SequenceMatcher), a view of only words, a push in a compound line | `agenttools.py:2136-2158`, `viewspec.py:610`, `shellgate.py:1045` | no | Draw it; split the line in code. Not locked |
| 9 | Cuts `bfe4abe9f` missed: refusals 400/400/1000, question 300, choice 80, said 20000, his lines 3000, mail 1500, comments 300, tool result 12000, output 8000 on disk | `agenttools.py:2504-2600, :35`, `proposals.py:373-481`, `sessionrecord.py:25`, `agents.py:2508`, `codingchat.py:20` | no | Whole, or the rest in a task file. Two contract tests mention a cut - check first |
| 10 | Tool rows reworded: paths to base names, commands paraphrased; thoughts dropped | `agentSteps.js:62, 208-277`, `chatStream.js:74` | no | Draw the command as run; fold thoughts, never drop. `54759ef57` fixed prose only |
| 11 | Coaching in answers and seeds: SHELLS, "Pick up where you left off", "try once more ... Taskuary starts you again", MCP instructions, "Another AI could do this" | `agenttools.py:587, :2382`, `ingest.py:2923`, `hooks.py:189`, `capabilities.py:127` | no | Pure deletions. `next` itself is **L** (rule 4 + two contract tests); cut the fillers only |
| 12 | Limits: 4 agent slots, 1500 AI calls a day, 120 s tool deadline that drops a read's answer, 45 s / 400 chars before the agent's own "done" counts, 8 refusals then Cancelled | `ingest.py:3541`, `brainroute.py:812`, `agenttools.py:1083`, `selfclose.py:75`, `agents.py:1840` | no | Slots only for unattended new starts; cap default 0; never drop a read. Deadline touches one contract test |
| 13 | Steps not written while a card waits (`return 0`, not kept) | `chatlog.py:263` | yes | **L** (rules 3, 10). Only note: the comment nearby says "kept"; it discards |
| 14 | Marker protocol (~300 words) for unwired CLIs; screen regexes that raise a "question" | `general.py:1849`, `terminal.py:2589` | no | Dies when every road is ACP/MCP |

Sound and left alone: `presspolicy.py` (every `never` is pay, secrets, another profile, a stranger), `scopes.ACTIONS` (of 149
executors none that reads is carded), the stranger hold, the sandbox, the send filter, the events block between turns (plain facts).

## Job 3 - the verdict

Today's deletions were real and are the right direction. But two thirds of the product commits grew the code, and most of the
growth sits on three unremoved causes: the hold-at-card state kept in memory, the wall without his code-host sign-in, and answers
used to coach. The biggest blockers were not touched at all.

| Rank | Delete | Why it matters most | Risk |
|---|---|---|---|
| 1 | `agents.md` down to its one sentence (row 1) | It tells the agent not to answer in words | Needs his OK; cards may be raised less often - then the tool shape is wrong, not the prompt |
| 2 | Per-click guard model (row 2) | 6-13 s and a possible card on every click is the largest gap to a plain agent | A wrong submit runs; keep form-send and payment held |
| 3 | The four prose editors (row 4) | The app rewrites what the agent said | Repeats show; a letter may read twice |
| 4 | Heading, cut and digest of his line (row 3) | He is not heard whole | API cards need their own history |
| 5 | Side model on the agent's card + triage's veto (rows 5, 6) | A second voice, forbidden by rule 1 | More wakes, more spend |
| 6 | Self-started turns (row 7) | Contradicts the 12-09 ruling | A rate limit no longer heals itself; Try again is lit |
| 7 | Hand the walled shell the connection's sign-in once; then delete `use_repo`, the branches tool, the lone-line rule, `fix-roads`' allow-lists | One cause, five patches so far | A secret inside the wall: scope it to the task's repo |
| 8 | Remaining cuts and tool-row rewording (rows 9, 10) | Truth of what was said and run | Long output on screen; fold it |
| 9 | Refusals that redirect + coaching (rows 8, 11) | A plain agent just does it | A draft shown as a file beside its card |
| 10 | Limits (row 12) | Work stops for no security reason | Cost on a busy day; he has the spend limit |

**Three things in today's work to revert or redo**

1. **Redo the hold-at-card race as one stored fact on the card row** ("a call waits here: yes/no"), and delete the five patches
   and the "left without finishing" note with its two guards (`762d470c9`, `fbb56bea5`). A sixth patch is otherwise certain.
2. **Revert the sentences**: `b38335250`'s SHELLS, `803a67d33`'s "Next: run ..." constant and gh regex, the "my_task lists..."
   `next` of `124becde0` / `d94c02b3f`. Fix what find_tools returns instead. Keep `803a67d33`'s real result.
3. **Ask him about `f301330ee` before building on it**: did "any post" mean every HTTP POST, or a post that speaks for him? As
   built it cards reads and misses scripts, and the design doc says the opposite. Either narrow it or change the doc - not both
   standing. Hold `add-monid`'s "price 0 runs unpressed" for the same question; fold `fix-roads` into deletion 7.

**Questions that need his word:** agents.md (LOCK); whether a view shown again under its id may hide the earlier one (rule 10);
`chatlog.py:263` discarding steps; the curl rule; the free-call exception.

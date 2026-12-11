# Audit: what stands between the agent and its act (origin/integrate, 2026-12-11)

Hypothesis: each live bug became one more coded refusal, rewrite or added sentence, and together they make Taskuary worse than plain Codex/Claude.
Method: seven read-only passes, one per area (tools; command gates; browser and sign-in; cards and outbound; harness and hooks; prompts
and context; everything else). Every refusal, rewrite, decision made for the agent, added sentence and "no" with no way on is classed
SECURITY / PRESS / LOCKED (named tests/contract test) / FACT (true, with the way on) / IN THE WAY. Line numbers are on origin/integrate.

## Counts (rows across the 7 passes; one mechanism reached from several files counts once per pass)

| SECURITY | PRESS | LOCKED | FACT | IN THE WAY |
|---|---|---|---|---|
| 79 | 38 | 33 | 91 | 97 (about 80 after merging the same mechanism found by two passes) |

**Verdict: the hypothesis holds.** About a third of all rows are IN THE WAY. Nearly all of them come from a dated walk or a single live
incident, and each one carries its own comment explaining why. They fall into five families: the signature rewrite, "his no stands" refusals, the wall's
git/gh refusals, refusals where a card with a fact would do, and how-to sentences in what the agent is told.
The passes disagreed on one class: the dismissed-key refusal was called PRESS by one, FACT by another, and IN THE WAY by two. It is ranked
here as IN THE WAY. His no is already told to the agent as his own (locked rule 3). Refusing a new card for the same act is extra, the
same as card_first.

## IN THE WAY, ranked by how often a real task hits it (5 = most tasks of that kind)

| hit | where | what it does → what plain Codex does / the deletion |
|---|---|---|
| 5 | signatures.py:80-91,119-136; responder.py:103-141,234-244; wrapup.py:753-757; proposals.py:879-883; connectorcatalog.py:238-249 | Strips the agent's sign-off, closing and name lines, adds the saved block (or his bare name), and counts the post signature against the network limit, refusing a post that fits without it → Codex signs as told. Delete the strip and append; the saved signature becomes an editable default on the card, never counted |
| 5 | general.py:2183-2184; signatures.py:149-158; memory.py:527-529; brief.py:71,89 | Three roads tell the agent "Taskuary puts his signature under every email, in place of yours" and rewrite SOUL's "Sign as" → goes with the row above. The memory fact alone |
| 4 | signatures.py:69-77; responder.py:222-228 | plain_text rewrites the agent's email/chat words (Markdown, links, his name lines) → send what the card shows; "this channel is plain text" as a fact |
| 4 | shellgate.py:1109-1124,942,1143-1145 | Inside the wall, any line with push/clone/fetch/pull of a connected host that is not one lone git command is refused (LONE); pull never runs → Codex runs `git add -A && git commit && git push`. Run the line in the wall; only the network step goes as him |
| 4 | wrapup.py:22-48 | At run end a model rewrites the transcript into the report and outcome. The agent's last words are only the fallback → locked rule 6: its last words are its answer. File them |
| 4 | agents.py:2531-2544 (terminal.py:2034-2036) | A second memory road: "Standing notes - FOLLOW these" plus "ask before assuming" → delete memory_block (context.build already carries memory.of_task); agents.task_context:2506 is dead |
| 4 | templates/soul.md:10-30,51-52 | The shipped SOUL default carries triage and escalation rules he never wrote ("when unsure, escalate", "do not speculate") → ship identity only; triage lines go to TRIAGE.md |
| 3 | presspolicy.py:276-279 (via gate.py:344-345, shellgate.py:726, hooks.py:697,863, proposals.py:964-971, browsergate.py:1138-1142,1614-1619, bulkcard.py:197); browsergate.py:300-304 card_first | "His no stands": after one dismissal the same act (or every sign-in for that service) is refused until he writes → Codex asks again. His no is told once as his. A new raise is a new card he can dismiss. Delete both refusals |
| 3 | shellgate.py:530,539,342,1066,730 | Any cd/pushd before a push makes the branch '?', so a feature-branch push is held as ship, then refused MOVES_FIRST → read the cd target the way -C already is |
| 3 | shellgate.py:379-391,438-440 | reset --hard, clean -f, checkout ., branch -D in the agent's own worktree are destroy_repo cards → apply the deletes' own-folder test; hold only in his checkout |
| 3 | shellgate.py:1388-1390; sandbox.py:101 | Inside the wall, gh/glab without a connected card is refused, and his gh login is kept out → the server runs gh reads with his token as a card does; writes stay cards |
| 3 | harness.py:487-497; llm.py:595-598 | On an AI card's Codex, a general task's ~26K base instructions are replaced by one line → keep Codex's base prompt (strip only the commentary-channel line) |
| 3 | terminal.py:1859-1877 | Every cut in the seed appends "Ask the owner for the rest before assuming anything" → "cut at N of M; whole text in <file>" |
| 3 | wrapup.py:535-546,598; slots.py:253 | A reply to a sender whose mail sits on another task is refused ("that task's card") → raise it here, with "TQ-x also owes them an answer" as a fact |
| 3 | wrapup.py:628-629,983 | A reply to an automated sender is refused: "nobody reads it, nothing was saved" with no way on → the fact on the card, or "kind email with `to`" |
| 3 | wrapup.py:657-665 | A reply with nobody behind it is filed as the result, with "say nothing about saving them" → keep the fact, drop the clause |
| 3 | slots.py:260-282 | An address the mail doesn't know is refused when its domain or name matches someone ("ask the owner") → raise the card with that as a fact |
| 3 | proposals.py:706,712-722,1439-1440; agenttools.py:2263 | A card whose words name a file it doesn't carry is refused, and re-checked at his press, so his edit can fail the press → raise it with a note "names x.png, not attached" |
| 3 | proposals.py:725-735,972-976 | Every refusal is also written on the task as a "PROPOSAL REFUSED" comment → the tool answer alone; the audit row stays |
| 3 | agenttools.py:2113-2116,2178-2194 | show draws only outputs/scratch/temp; a file in his repo or on his Desktop is refused → judge by readgate, as attach does |
| 3 | browserview.py:1765-1818 | The browser guide and TURN_LINE carry how-to rules ("the shape of phishing", "is the owner's to do") → keep facts: what holds, where downloads land |
| 3 | continuity.py:177-180; general.py:1868-1869; templates/prompts/reports-agent.md:1 | How-to sentences: "what they ask is the work now", "never search the disk", "no questions back, result FIRST" → the fact alone (N new messages; the checkout path; the instruction) |
| 3 | server.py:9794; reports.py:79,86-87 | Tool output is cut at 20,000 chars with nothing said → say the cut and how to page |
| 3 | asks.py:490-499 (assistant.py:572) | Advisor candidates are dropped by code while told_lines also tells the model: two roads → delete not_just_said |
| 2 | shellgate.py:905-913; verdicts.py:1053 | His press on a held step does not run while the turn works ("press it again") → queue it to run at the turn's end (locked rule 2) |
| 2 | shellgate.py:746,607,857-863,1214 | The card keeps command[:4000] and the press replays the cut line; a retry files a second card → keep the whole argv |
| 2 | readgate.py:316,322 | A program or write path built from a variable is an 'unknown' card even inside the wall → hold only where unwalled |
| 2 | agenttools.py:1956-1960; 1216; 1164-1169,1246-1247 | Reply To rewritten to the newest sender; the why dropped on split letters; ticks refused or silently unticked after a failed act → keep what the agent gave; state the fact |
| 2 | checkback.py:32,76 | check_back is refused on a done task, though due() reopens done tasks → accept it |
| 2 | browsergate.py:1020-1033,1084-1085; 1090,1429-1450; browserview.py:663-689 | Typing in any post composer refused before a card; his pending cards greyed when a tab moves; agent tabs closed at each turn → keep only the send held; keep cards lit; list tabs as a fact |
| 2 | signin.py:627-632,674-700; 57-58,722-728; 844-849; 1973-1975 | The agent's answer is replaced by a Taskuary line; a self-started turn on a code page (locked rule 3); a word list closes the sign-in (rule 2); a sign-up with his details is always held though private_fill is RUN → delete each |
| 2 | harness.py:398-412,558; terminal.py:1880-1889; 925,943; continuity.py:55 | Card Codex: sub-agents and goals off; "[email removed]" in the seed; the resume seed's "read them before you answer" → re-enable; drop no_emails; the fact alone |
| 2 | server.py:6582-6591,6604-6613,6650,6683-6687 | new_task where he never spoke becomes a card; new_task routed through triage into another task; remember capped at 5 a day → start it; say "TQ-x looks like the same work"; delete the cap |
| 2 | server.py:6937-6941; calwrite.py:800; wrapup.py:480-487,584,667-675; landing.py:502-504,548-556 | Meeting refused with "Tell the owner" when the calendar can't write; a letter with [BLANK] refused; a follow-up refused; no Push card; git land rewritten to a 'pr' pick → raise the card with the fact on it (Connect, blank marked, FOLLOW_UP) |
| 2 | proposals.py:386-404; card.py:702-718; concierge.py:788-797; github.py:161,176,197 | ask_owner refused over 300/80 chars; an unbacked `sources` claim refused; the Assistant's correction move dropped; GitHub cuts made silently → wrap long text; mark it unbacked; delete moves_on; say the cut |
| 2 | general.py:2125,2977; context.py:851-855 | "A later line can take back an earlier one"; "open it again only if"; a PROPOSAL sentence naming the retired marker → the fact alone |
| 1 | browsergate.py:250-289 (+prompts/browsergate-act.md, -press.md); browserview.py:1137,1140-1142,573-591; signin.py:702-713,1853-1864 | Side models judge whether a hand-over "writes"; what/site cut at 300; one page step at a time; a self-raised step on a rejected page; password advice; a sign-up refused for an agent-made inbox → delete; presswait holds the call |
| 1 | outbox.py:46-96,147-148; responder.py:29-66; compose.py:34,300-306,516-541; prompts/outbox-compose.md | One-shot side writers draft routine mail, its subject and report configs under a BREVITY rulebook (rule 1: "no one-shot writer") → the routine's or task's agent writes it |
| 1 | proposals.py:53,563,888-892; signatures.py:186-194; outbound.py:906-916; general.py:1822,3326-3360; server.py:6576; lookout.py:1127; agenttools.py:99-115,2296-2300, silent cuts at 1676,1757; assistant.py:1116-1150; askstronger.py; shellgate.py:1397; skills/taskuary-setup, robinhood-trade; prompts/pageview.md | Fewer than one task in ten: silent cap of 5 proposals; a move card in place of the act; held drafts rewritten; a report refused for an input chat with no way on; his line cut at 8,000 chars; toolless marks only logged; title cut at 120; a lead under 12 chars refused; coaching in tool descriptions; another task's attachment refused; silent cuts; Advisor post-filters; how-to tails; gh killed at 10 min; do/don't rules in skills |

## Deletions a builder can take (each deletes more than it adds; one commit and one failing-then-passing test each)

1. **Signature**: delete agent_signed/plain_text rewriting, the counted post-signature part, told(), _SIGN_AS and keep(). The saved block becomes an editable default on the card.
2. **"His no stands"**: delete the dismissed-key branch in presspolicy.py:278-279 and browsergate.card_first/card_act/refused_press with their two prompts. His no reaches the agent once, as a fact.
3. **Wall git/gh**: run compound git lines inside the wall with the network step done as him; read the cd target as -C; use the own-folder test for destroy_repo; let gh reads use his token server-side.
4. **Refuse → raise with the fact** (wrapup theirs/automated/[BLANK]/follow-up, slots unknown address, meeting, file-named posts, sources, Push card): one helper puts the fact on the card. The refusal code goes.
5. **Side writers out**: wrapup report-from-transcript, outbox draft_message/subject_for, compose, concierge moves_on, asks not_just_said, the signin word list.
6. **What the agent is told**: delete memory_block, the SOUL default's rules, the "ask the owner" seed tail, the resume/continue/browser-guide/reports-agent how-to lines, "[email removed]", and tool-description coaching. Keep facts only.
7. **Silent cuts**: every [:N] on agent text or tool output either goes or says the cut and how to get the rest (as _out's CAP line already does).
8. **Codex as Codex**: restore the base instructions, sub-agents and goals on AI cards.
9. **No self-started turns or replaced answers** (signin code page, take_back, the rejected-page step): already against locked rules 3 and 6.

## For the owner, not deletions

- presspolicy.py:60-62: paying is NEVER, even with his yes. Rule 2 says "never flatly refused where he could say yes". Should paying be a PRESS card?
- acp.py:182-207: when the gate itself fails, the agent hears a plain reject that reads as his no. It should name Taskuary's failure and give "run it again".
- outbound.py:395-401 (a Jira reply says only "cannot be replied to") and agenttools.py:2340 (NOT_ASKED) are a "no" with no way on. Each needs a Next line.
- sendfilter.py:207-218: MCP tools not yet judged are dropped from the session, reads included.

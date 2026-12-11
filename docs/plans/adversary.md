# adversary: the social-posts replay's fixes, assumed wrong until the code says otherwise (2026-12-11)
Read-only of product code, on `origin/integrate` `7a1ccc5`. In flight, re-read at the end: `gap-replay` `39b197f`, `gap-signature` `52fa214`, `audit-in-the-way` `ce5f33e`.
## The one finding under all six
**The app decides after the agent has chosen, and tells it so only in a refusal.** A hidden transform or a gate sits between what the agent supplies and what runs. The fact that would have changed the
agent's choice reaches it after the choice, as a "no". The code itself dates the pattern: `taskuary/*.py` carries **2,360** incident datings ("walk N", "the owner, 2026-..") across 176k lines. Each
one is a gate patched for one more shape. Every failure in this replay has an earlier dated patch for the same class; see below.

## (1) Each failure: is the fix the root?
- **(a) Signature appended, X refused.** `proposals.py:879-883` puts the saved footer on at raise ("put on here and never by its agent"). `owned()` (`signatures.py:128`) strips the agent's copy only
  when the text matches. A footer the agent wrote in its own words survives, so the post has two footers. `validate` then counts both (`proposals.py:698`). The agent is told up front about the EMAIL
  signature (`signatures.py:149`, `general.py:2184`) but never about the post one: it hears of it only in the refusal or after the card is decided (`events.py:292`). This is the 5th patch of one
  class: 10-29, 11-11, 11-21, 11-26 and 12-09 twice (`signatures.py:80,113,125,141,153`). gap-signature (make it a fact, append nothing) is the **ROOT** only if it also deletes `post_card`, `owned`
  and `post_words`, and the email road's `agent_signed` (`signatures.py:80`). That function strips the agent's sign-off and writes the block, which is the same hidden rewrite. If gap-signature covers
  posts only, it is a SYMPTOM fix and the bug comes back the first time he asks for an email signed differently.
- **(b) "his no stands".** gap-replay's `presspolicy.his_no` adds a **second** definition of "since he last wrote": a string compare of `CreatedAt` against `DecidedAt`. It sits beside `answer()`'s
  turn-number rule (`presspolicy.py:276`), and its docstring claims they are the same rule. They are not. The two will drift; on a clock or format mismatch they disagree. Verdict: **SYMPTOM, and WRONG
  by rule 3** (one road). The root: `card_first` (`browsergate.py:291`) lets a dismissal of one card veto a *different* act on that service. A new card is itself the ask, and his press is the consent,
  so no dismissal needs to gate it. Delete the his-no clause there. `answer()` already refuses re-raising the *same* step.
- **(c) Codex stopped at LinkedIn's sign-in.** Opening a connected service's site is not gated and is not told (`agenttools.py:1868` → `webtools.browse`). The fact "LinkedIn is connected, with its
  picture or video" (`browsergate.py:238`) is said only on a refused press (`:279`) or a hand_over. The hand_over path waits on a guard model that fails open after 45 s (`:62`, `:250-257`). A turn
  that simply ends on the login page goes through `left_on_signin` (`browserview.py:1123`), which checks `card_first`. For a connected service with no `reads` block, `card_first` returns ''
  (`browsergate.py:300`), so "Sign in to linkedin.com" is put to him. The same failure is dated 11-25 (`browserview.py:1113`), 11-26 walk 25 (`browsergate.py:247`) and 12-08 for github.com
  (`browserview.py:1118`). "Connectors' tool facts say what each carries" is a **SYMPTOM** fix. The agent never sees `linkedin_post` unless the task's title names LinkedIn (`CORE`,
  `agenttools.py:416`; `docsync.py:276`). Codex ignores `alwaysLoad`. The catalogue labels the field "Picture" (`connectorcatalog.json:4463`). Root fix: `browser open` on a connected service's host
  answers with that fact, deterministically, at the moment of choice. No model reads the step, and `card_act`'s model call is deleted.
- **(d) Drafts rewritten into a file.** No fix is in flight. The root is a **cost asymmetry**. `propose` holds the agent's loop until he settles the card (`agenttools.py:881-908`, `in_line` `:814`). A
  file write runs free (`presspolicy.py:32` `write_local: RUN`). When his feedback sets the cards aside, the agent gets `not_done ... set aside by his line`, and the reason is blank when his line did
  it (`events.py:288-296`). Nothing says the drafts left his screen. Every road where showing work costs a blocked loop will drift to files.
- **(e) Reddit dropped, webm, subreddit rules.** No fix is in flight. A routine is free text: `propose kind:"routine"` has no `networks` and no check against the ask (`agenttools.py:2046`,
  `workflows.py:296`). The webm cost Taskuary nothing; `proposals.py:911` converts it to mp4. That choice was the model's own, though the field labelled "Picture" didn't help. No tool reads a
  subreddit's rules (grep `about/rules`: none). Rules arrive only as Reddit's error after the press (`inboxes.py:757`). The same class will return on any routine with more than one target.
- **(f) Speed and width.** `find_tools`' first call is not measured in isolation. `in_line` makes **any** call wait while a card of its task waits (`agenttools.py:814`). A 15 s first call during a
  standing card may be the owner's own think time; check `slowwhere` (`server.py:7087`) before optimising. Otherwise suspects are the cold `reports.REGISTRY` import and an unkept AWS index
  (`aws.py:260-301`). Fixing pile speed is a **SYMPTOM** fix until that is known.

## (2) What made a strong model choose worse than alone
Four things. A **stale goal**: "The task: <his first ask>" heads every turn, and nothing resets it (`general.py:1815`, `store.py:378`). On "post the mp4 now" the agent is still told the task is
drafting. **Capabilities hidden behind search**: only 5 tools up front, about 400 discoverable, and the one that posts video is labelled Picture. **Cards that block while files don't** (d). **Answers
that say "no" without the state**: "his no stands", "set aside" with no reason, a sign-in raised for him. A terminal agent is never refused by an invisible party. It sees its own output and decides.

## (3) Why the plain CLI does better here, and the one change
Alone, Codex would have the mp4 path, `ls`, a LinkedIn API or a script, and its own drafts in the chat to revise. Nothing would be appended or vetoed. It would lose only the press. **Single change:
facts before choice, never a veto after.** Every gate that today refuses or rewrites after the agent acts would instead be a fact in the answer of the call the agent makes just before: the browser's
open, find_tools' roster, propose's result showing the card as it will run, signature included. Every refusal that remains would come only from the security list (`scopes.ACTIONS`). The
audit-in-the-way list is the right inventory; its acceptance test is that the list shrinks.

## (4) The measurement is not sound
A model judge's min-of-six (`tools/realloop/loop.py:678`) scored one wrong finding this round; "5/10" cannot separate the app from the model. `tools/realloop/parity.py` already runs the plain CLI on
the same inputs, but only on the Codex road (`:27`, `:167`). It is not the score. **"Done" should be the parity verdict by plain rules**: did the ask's observable outcome happen (a post with the mp4,
a routine naming three networks), with presses counted against `cards_expected` and wall time against bare's. A task is done when it is not WORSE than bare on two runs. The judge then explains, but
does not score.

## (5) Riskiest assumptions, ranked, with a test for tonight
1. **"Gates make it safe without making it worse."** Test: run this task's 6 asks through `parity.py --job` with every refusal in audit-in-the-way logged. Count the refusals that fired against an act
  the owner then pressed. If any did, the gate cost help and bought no safety.
2. **"A card holding the loop is better than a card that stands while the agent goes on."** Test: replay (d) and the 3-draft feedback step with propose answering at once ("raised; his press wakes
  you"). Compare file writes and cards raised. A drop in file writes proves the asymmetry.
3. **"The original ask is the goal for every turn."** Test: replay "post the mp4 now" with `on_goal` off. If the agent goes to linkedin_post rather than drafting, the stale goal steers.

## Verdict per fix (re-read at the end)
| fix | branch, head | verdict |
|---|---|---|
| his no scoped to the card (`his_no`) | gap-replay `92d9531` | **WRONG**: a 2nd "since he wrote" road beside `presspolicy.py:276`; audit-in-the-way deletion 2 agrees - delete the refusal, not scope it |
| connectors say what they carry | gap-replay `f304e76`, `0516771` | **SYMPTOM, as predicted** (`0516771` rewords only the fact a refused press or hand_over gets, `browsergate._connected`): `carries()` lands in `linkedin_post`'s description (`systemtools.py` `spec`) and `list_systems` (`docsync.act_cards`) - places the agent reads only after it already chose the connector. The agent posts through `propose` `networks`, whose `media` still says nothing per network; `browser open` on linkedin.com still says nothing; `left_on_signin` (`browserview.py:1123`) still raises the sign-in. The (c) path is untouched |
| find_tools + open speed | gap-replay `664befc`, `d630789` | **SYMPTOM**: `systemtools.warm` moves the AWS model read to the start (`server.py:167`), paid at every start whether AWS is connected or not; its own plan says **the live 15 s was not reproduced** (first find 1.7-2.6 s), so the measured cause is still unknown: check `in_line` time in `slowwhere`. Rail patch 262 -> 111 ms but ~0.5 s at his scale, by its own note. Root: index only connected cards; no rail rebuild inside an open |
| card width | gap-replay `2d691ee` | **ROOT, with one risk**: one CSS rule fixes the frame's width (`appTheme.css:35`), and the dashboard rule (`:68`) still wins. But `useKeptWidth` (`Artifact.jsx:84`) is left in as a second width road, and a card nested in a card (`:30`) now also takes `--tq-turn-item` inside a parent that clips (`overflow: clip`). Record an opened bulk row before merging |
| signature as fact | gap-signature `52fa214` | **ROOT for posts** (post_card/owned/post_words/too_long sig all deleted, card shows the whole post); **SYMPTOM for the class**: email `agent_signed` (`signatures.py:80`) still strips and appends, and `told` still says "in place of a sign-off of yours" |
| audit-in-the-way | `ce5f33e` | **ROOT instrument**: 97 IN THE WAY rows, same thesis as here. Its risk: a list is not a deletion - count rows deleted per week |
| Codex hears who the owner is | gap-replay `5e2aefd` | **ROOT in kind, untested in size**: the system now rides Codex's own channel (`-c developer_instructions=`, `llm.py` `shaped`) and so survives compaction - the harness's own road. But the brief says that finding was checked and WRONG: either the check or this fix is. And `llm.py:655` puts the system at ~30K chars: as one argv value (exec) or the CODEX_CONFIG env (ACP) it nears Windows' 32,767-char limit, and a too-long start fails the whole Codex road. Test with his real SOUL/JOB/STYLE on Windows tonight |

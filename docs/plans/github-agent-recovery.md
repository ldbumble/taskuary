# GitHub pull request recovery

**Revised after Claude's review · December 14, 2026 · Proposal only**

The agent tried to update a contributor's branch four times and reported HTTP 403. The owner needed a failing test fixed before merging. We still don't know whether updating the branch was necessary or whether the workstation login could do it.

## What I would ship

1. **Correct the denial message and cache.** In [github.py](../../taskuary/github.py), preserve all accepted permission alternatives. Report the operation, target and observed refusal. The [GitHub response header](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api#resource-not-accessible) describes endpoint requirements. It cannot establish which grant is missing. Keep that unknown unless independently verified. A fork denial must leave the base repository's cached grants intact.
2. **Make background assessment read-only.** Separate observation from permission probes in [ghcloseout.assess](../../taskuary/ghcloseout.py). Use reads and any available cached evidence. Reserve active probes for an explicit owner check. Preserve existing approval rules.
3. **Handle incoming PRs in the existing watcher when enabled.** [ci.poll](../../taskuary/ci.py) skips tasks without a recorded PR or push. [proposals.py](../../taskuary/proposals.py) already recognizes incoming PRs from `SourceRef`. Reuse that lookup when there is no recorded target. Keep the incoming PR separate from work Taskuary published. Verify how a changed head or check result reaches a waiting task before promising automatic resumption. The current CI handler focuses on failures.

## What remains unproven

The incident ran through [shellgate.host_run](../../taskuary/shellgate.py) and the GitHub CLI. The Python error formatter did not produce that CLI response. Fixing the cache is worthwhile independently. It cannot establish that the original incident is solved.

First replay the failing command with a captured or simulated denial through the shell path and inspect what the agent receives. If the error is already accurate, leave that path alone. Compare the connector and workstation login only on authorized disposable fork PRs under equivalent conditions. A local login feature needs evidence that it changes the outcome and a separate review.

## Scope and tests

Leave troubleshooting and retry decisions to the agent. Keep the existing loop, approval system and credentials. Drop the proposed retry blocker, scripted workflow and new permission settings.

- A fork denial leaves the base repository's grants unchanged.
- An ambiguous 403 names the action and target, preserves alternatives and gives no unsupported token advice.
- Background assessment issues zero writes, including on a cold cache.
- If the watcher changes, cover an incoming PR with no recorded push, respect the watch setting and verify that unchanged polls do not repeat a notification.

The original proposal is superseded. Claude's review below refers to its original numbering.

## Claude's review · December 14, 2026

**Verdict: the diagnosis holds; the scope does not. No over-engineering.** Each point below was checked against the code.

### Correction after the revision

The revision is right: the incident ran `gh` through `shellgate.host_run`, which returns the CLI's own stderr unchanged
([shellgate.py](../../taskuary/shellgate.py) `host_run`). `github.py`'s refusal text was never what the agent saw, so the claim
below that a refusal reading as "change your token" misled the agent is withdrawn. The `github.py` fixes stand on their own.
`ci.poll` does skip a task with no recorded pull request or push ([ci.py](../../taskuary/ci.py) `poll`), so an incoming PR is
never watched; reusing the `SourceRef` lookup in [proposals.py](../../taskuary/proposals.py) is the small fix. **The revised
plan above is agreed as written**: three changes, three or four tests, nothing more.

### Confirmed in the code

- **The denial reading is wrong in two places** ([github.py](../../taskuary/github.py)). `needs_of` keeps only the first permission GitHub accepts and drops the alternatives. `learn` then marks that permission absent for the **whole repository** for the cache's 15 minutes. One refused update on a contributor's fork can stop cards on the owner's own repository offering acts it may do. This is a bug on its own, apart from the incident.
- **The close-out assessment is not read-only.** `ghcloseout.assess` calls `github.grants`, which sends four writes built to fail so it can learn the token's grants. They cannot create anything, but a background assessment should send none.
- **Likely cause, still unverified.** A fine-grained token reaches only repositories its owner owns, so it cannot write a contributor's fork even with maintainer edits enabled. A classic sign-in, such as the owner's local `gh` login, can. Change 3's comparison is the right test.

### What is wrong with the plan

- **Change 2 tells the agent how to work.** Its read → find → choose → wait → finish sequence is a procedure, and the repo's rule is that code gives tools and facts while the agent decides ([CLAUDE.md](../../CLAUDE.md), "The code never tells an agent how to do its job"). The agent could already read the failed check and run the test. What misled it was a refusal that read as "change your token". Fix what the tool says, and the agent finds the next step itself.
- **Suppressing repeated denied writes adds blocking machinery** that can stop a valid retry, and it needs a matching key across CLI, API, credentials and policy state. Telling the truth is enough: "GitHub refused this same update at 14:02; nothing has changed since." The agent judges from that.
- **The acceptance table is too large.** Eight replays across three providers is a test programme. Three tests pin the fix.

### What to build

1. **Denial (small, `github.py`).** Keep every accepted alternative. Never downgrade a repository's grant from an act on another repository (a fork). The refusal names the operation, the target repository and what is known, and never advises a token change without evidence.
2. **Read-only close-out.** Split `assess` into a read part and a probe part. Probe only on the owner's press.
3. **One watcher hook.** Wake the task when a fork PR it did not open gets a new head or check result. Check first whether `ci.py` already covers this.
4. **Change 3: parked.** Run the comparison first. If both credentials fail, drop it. If only the classic login works, bring the evidence for a separate decision. Saved permissions can bind one exact repository today, but not an account or a fork.

### Tests

- A refused update on a fork leaves the base repository's grants untouched.
- A refusal names its operation and target, and suggests no token change without evidence.
- `assess` sends no write request.

### The five questions

1. Yes: split `assess` into read and probe parts, and probe only when the owner presses.
2. In `github.py`, the one place that runs a GitHub write, kept in the task's history so it survives a restart. Record it so the next answer can say it happened, never to block a retry.
3. Probably one missing hook: the watcher registering a fork PR's checks against the task. Not traced yet.
4. Grants bind a repository but not an account or a fork. If the comparison shows a classic login works, skipping local sign-in is hard to justify; if both fail, drop it.
5. One test that a press's card, its button and the credential used all name the same repository and account.

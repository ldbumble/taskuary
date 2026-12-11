# del-told: what the agent is told is facts; no silent cuts; Codex as Codex (2026-12-11)
From audit-in-the-way deletions 6, 7, 8 and adversary (2). One commit, one failing-then-passing test each. Branch `del-told`, from `gap-replay`.

## Done
- **0. Windows risk of 5e2aefd**: Codex's ~30-40K system left argv and CODEX_CONFIG. argv: `-p taskuary-<hash>` layers `$CODEX_HOME/<name>.config.toml`
  (codex 0.177 `exec --help`; checked on the real binary against a stand-in endpoint, first turn and `resume`). ACP: codex-acp 2.5.0's `systemPrompt`
  on session/new and resume (stdin). Test: 40K system, argv and every env value < 30,000, whole system reaches the call (`test_acp.py`).
- **6. Told = facts**: memory_block, task_context, no_emails deleted; SOUL default identity only (its triage rule to TRIAGE.md); seed cut says
  "cut at N of M; whole text in <file>"; new-mail, repos, sender-run, browser-offer, PROPOSAL and reports-agent how-to clauses gone.
  Stale goal: later turns say "First asked: ..." and "His latest line: ..." as facts. remember/owner_memory descriptions: coaching out.
- **7. Silent cuts**: server's 20,000 cut gone (`_out`'s says its whole length); reports cut at a whole row and say so; search_tasks, web_search,
  github_issues (and `number` to read one whole) say the cut; his 8,000-char line cut gone.
- **8. Codex as Codex**: AI card's Codex keeps its base instructions (only the commentary-channel sentence is stripped), sub-agents and goals.
- **Tools**: show judged by readgate as attach is; Reply To kept in the agent's order; split letters keep their why; a tick after a failed act
  goes with the fact; a letter naming an unattached picture is raised with "names x.png, not attached".

## Behaviour changes to know
- A stranger's seed no longer carries his own-word notes (memory.of_task gives none on a stranger's task).
- show now draws what attach takes (a readable relative path outside the task too) and refuses other tasks' scratch, as attach does.

## Left (not this branch's files, or the owner's)
- First turn still heads "The task:" (`store.GOAL_HEAD`); proposals.py:706-722 post-names-a-file refusal; `wrapup.newest_of` now dead.
- Silent caps: `repos_block` names[:20], github title 256 / labels 10, reports `[:BODY_CHARS]` at ~454/531/634/916/922/1594, aws/azure/research/
  markets/dashboards executors, show_files 12 files / title 120; general ~3326-3360 marker failures only logged, never told.
- interview.py ~146-150 and demo.py ~1371-1379 still write the old SOUL rules; redact.py:4, guard.py:9 comments name deleted code.
- general ~2183-2184 signature lines: the owner's.
- Pre-existing on gap-replay: test_signin `code_asked_after_the_saved_sign_in` (x2) fails.

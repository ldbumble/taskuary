# Every card takes `items`; every card with words takes `versions`

The owner, 2026-12-11: "cards and other cards don't have the option to use multiple? i thought we added that always like multiple emails?
every card should have that going forward." Locked rules 8 (bulk, one component) and 9 (every write waits for his press).

## Where it is built - one place each

| job | the one place |
|---|---|
| `items` on a card tool's schema | `agenttools.py`, the loop over `TOOLS` that gives every tool on propose's door `after_press`, `todo`, `items` |
| `items` on a connection's write | `systemtools._many` (the same `agenttools.ITEMS`), on every executor `systemtools.writes` says writes |
| `versions` on a card's schema | the same loop: every card tool with a words field (`agenttools.words_of`: `text`, else `note`, read off its schema) |
| a call of many | `agenttools._many`: each item filed by its own door, the rows one `Batch`; a set with one refused item is raised not at all |
| a call with versions | `agenttools._versioned`: the first in the words field, all kept on the card (`store.set_review_versions`) |
| the press | `bulkcard.run`: each row by its own press (`verdicts.decide`), its result on its row (`Went`), the call answered once (`bulkcard.answer`) |
| the card | `website/src/Artifact.jsx` (list card and review card); the pick is `replyDelivery.versionPick`, drawn by `ReviewDecision.jsx` |

An act whose press needs its agent after it (a post through the browser, a sign-in, a page step) is never on the list:
`_many` files the acts that finish on the card first, then each other act as its own card queued behind (`cardqueue.needs_agent`).

## The audit, 2026-12-11

"Driven" means `tests/test_every_card_takes_items.py` takes it through the real doors: three items, one card listing three, nothing before
his press, one press runs each once, one answer with three results, a failed item failed on its row with the rest kept, pressed twice
nothing (connection writes; card tools: the same less the failed-item case).

### Taskuary's own card tools

| tool / kind | items before | items now | versions before | versions now |
|---|---|---|---|---|
| `propose` email | yes | yes, driven | yes | yes, driven |
| `propose` reply | yes | yes, driven | yes | yes |
| `propose` post (`networks` for tabs) | yes | yes, driven | yes | yes, driven |
| `propose` system (any connection write) | yes | yes, driven | yes (act box) | yes |
| `propose` command | yes | yes, driven | n/a: the command is shown, not words | same |
| `propose` setting | yes | yes, driven | n/a | same |
| `propose` routine | yes | yes, driven | yes | yes |
| `propose` break_out | yes | yes, driven | n/a | same |
| `propose` git | yes | yes, not driven here (needs a checkout and a code host; same `_many` and `bulkcard.run` as command) | yes | yes |
| `share` | yes | yes, driven | **no** | **yes, driven** |
| `set_up_meeting` | yes | yes, driven | **no** | **yes, driven** (the note) |
| `answer_invite` | yes, but **3 items left 1 card, answered as 3** | one invite takes one answer: such a set is **refused whole**, with the way on | **no** | **yes, driven** (the note) |
| `add_skill` | yes | yes, driven | **no** | **yes, driven** (the pick drawn over the skill's box; his pick is saved) |

### Every connection's write (generated from `reports.REGISTRY` and `systemtools.writes`)

All 42 on a catalogue card took `items` already and pass every check above, failure included:
bing_webmaster_write, bluesky_post, clockify_write, github_close, github_issue, intacct_create, intacct_update, jira_assign, jira_close,
jira_comment, jira_move, linear_assign, linear_close, linear_comment, linear_move, linkedin_post, mastodon_post, merchant_center_write,
monday_assign, monday_close, monday_comment, monday_move, monid_call, notion_write, onedrive_save, quickbooks_bill, quickbooks_expense,
reddit_post, robinhood_order, search_console_write, sftp_move, sftp_put, sharepoint_save, shopify_write, smb_move, smb_write, square_write,
sweepwidget_write, textline_write, treg_call, winrm, x_post. A write added to the registry is in this list the day it lands.

Also covered elsewhere: an operation of a vendor's model (AWS, `test_systemtools`),
a code host's acts through a shell line (one command of five acts is one card: `tests/contract/test_five_deletes_...`).
Not on a card: `graphql` and `mcp` (on no catalogue card; their schema takes `items` by the same `_many`), `python_script` (no agent's call
reaches it, `scopes`).

### Not a card, so not here

Taskuary's own store is written unpressed (rule 9): `remember`, `todos`, `tick`, `check_back`, `remind`, `new_task`, `note_peers`,
`add_to_task`, `note_lead`, `use_repo`, `withdraw_draft`, `set_level`, `draw_image`. A page step is its own card each (rule 8): `browser`
with `wait`, `hand_over`, `sign_form`.

## What changed

- `versions` given by the loop that gives `items`, to every card tool with words; `_versioned` serves every card tool (was propose's alone).
- `_many` refuses a set whose items take each other back (one target, one card), naming each and the way on - never one card answered as three.
- The review card draws the version pick over a proposal's box (a skill's SKILL.md), as it does over a letter's.
- Folded: the propose-only versions path and its refusal of `items` beside `versions` now serve every card tool.

## The second pass: a write by what its call says, a connection's words, several invites

| tool | had `items` | had `versions` | now |
|---|---|---|---|
| `aws`, `azure` (`scopes.BY_CALL`) | **no** - its schema said read | - | `items`; a set with a write is one card, a set of only reads runs with no card |
| `postgresql`, `mysql`, `mssql`, `sqlite`, `oracle`, `snowflake`, `bigquery`, `clickhouse`, `cockroachdb`, `duckdb`, `database` (`databases.SQL`) | **no** | - | `items`, the same |
| `run_system` with `type` (no typed name) | **no** - only a typed tool's items were routed to the card | - | `items` in its schema, routed by `type` |
| a connection's act with a box (`jira_comment`, `github_issue`, `linkedin_post`, the posts, the tracker comments) | yes | **no** | `versions`, the first in the act's declared box (`words_field`) |
| `answer_invite` | items refused whole: every item answered the one newest invite | yes | `answers` names its invite: answers to several invites are one card |

- `systemtools.can_write` is the one test of "can this tool's call wait for his press": the schema builder (`_many`) and `_system`'s
  routing both read it.
- `agenttools.reads` (what a late or failed call is told it left) decided an Azure POST or a SQL UPDATE by its executor's line - read - and
  said "it only reads, so it changed nothing: call it again". It decides those by the call, as their card is (`scopes.kind_of`).
- Pinned in `tests/test_every_card_takes_items.py`: every by-call tool's three writes are one card, one press, one answer of three, the
  failed one failed on its row; a set of Azure GETs raises nothing; a Jira comment's versions are one card and only his pick goes; three
  invites answered in one call are one card.

# Monid as an Agent tools card, on treg's road (2026-12-10)

**Files.** `taskuary/agentmarket.py` (new, the one road) replaces `taskuary/treg.py` (deleted). Wired in `reports.py` (REGISTRY +
`market_connection`; the Reader's resolver carries the store), `scopes.py` (ACTIONS, REACHES, `kind_of`'s price-0 read), `store.py` +
`connectorcatalog.json` (the Monid card), `channels.py` (one Test line for both), `research.py` (the env-var Monid reader deleted),
`website/src/ConnectorsView.jsx` / `ReportsView.jsx`, `docs/site/connections.md` / `reports.md`, `tests/test_monid.py`, `tests/test_treg.py`.

**The one shared road.** A provider is a small class with what differs (`search`, `inspect`, `call`, `result`, `check`, its price reader, its
refusals with their fixes); every Agent tools card gets the same three executors, its type the prefix: `<card>_search` and `<card>_inspect`
(reads) and `<card>_call` (a write). The fields are one shape for both: `id` (as its search lists it - Monid's `provider:/endpoint`, treg's
`hunter.x...`), `args`, and `run` on inspect to read a run started earlier. Answers are JSON, whole up to 60,000 characters, then cut saying how
much was left out. Tool schemas come from the executors' own docstrings (docsync); the treg card's `agent:` TASKUARY-PROPOSE prose is deleted.
Adding a third provider is one class and one catalogue row.

**Card vs unpressed.** Search and inspect run unpressed: they spend nothing and change nothing. A call is a write, so an agent's call is his
card at any Authority (locked rule 9) - it spends his balance and treg's door also reaches endpoints that publish or order. I chose that
over the spend-limit road: SPENDS needs a fixed price per executor and these vary per endpoint, and "can publish" makes it a write anyway.
The one exception, in plain code: an endpoint whose price **Taskuary recorded** from that card's own catalogue (search or inspect, setting
`agentmarket_prices`) as exactly 0 is a read and runs (Monid: PER_CALL/PER_RESULT amount 0 and no flatFee; treg: usd 0 and not `varies`).
Never seen, priced since, a price shape not read (PER_UNIT_MATRIX), or the caller's say-so: a card. Risk to know: a free endpoint that
posts would run unpressed - Monid's free ones today are Reddit reads; treg bills its publishing endpoints.

**treg's state (probed live without a token).** MCP at `/mcp/` answers 401 without a grant, so `tools/list` and the `call` tool's argument
names could not be read; its documented tools are `catalog_search`, `catalog_get`, `call`, `balance`, `call_result` and more.
Drift fixed: (1) **an agent's `treg_call` never named an endpoint** - `endpoint` is a CONNECTION_KEY, stripped from every agent call; now `id`.
(2) The unverifiable MCP `call` args (`endpoint_id`/`params`/`max_cost`) are replaced by treg's documented HTTP door: open
`GET /catalog/search` and `/catalog/endpoints/<id>` (verified live, shapes in the tests), and `POST|GET /call/<id>` by the endpoint's listed
method with `X-Treg-Token` and `X-Treg-Route-Max-Cost` (live: a bad token answers 401 `invalid_token`; an unknown id 404 with a hint).
(3) Errors answer the fix: bad token, `insufficient_balance`, `route_max_cost`, unknown endpoint. (4) `treg_tools` removed; the card's Test
calls treg's MCP `balance` tool. A saved card url `https://treg.to/mcp/` still works.

**Needs your treg token to verify live:** the Test (`balance` over MCP), one paid call end to end (cost header, `X-Treg-Call-Id`), the
402 shapes, and `GET /calls/<id>/result` (inspect `run`). **Needs a Monid key:** everything Monid - the API shapes were taken from
docs.monid.ai and the brief; a free endpoint (`sft:/free/reddit/post`) is the cheapest live check. The Reader's Monid backend now needs
the Monid card on; `MONID_API_KEY` in the server env is no longer read.

**Tests.** test_monid, test_treg, test_research, tests/contract, test_contract_lock, test_agent_toolbox, test_approval_corpus and every test
naming the registry or catalogue pass, except 3 `curl -X POST/DELETE` shell-rule cases that fail identically on walk-1210 (pre-existing).

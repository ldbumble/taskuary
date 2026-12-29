"""Per-action authority: how far may an agent reach through a connection?

`Roles` says WHAT a connection is for (trigger/feed/report/tool/notify). Scope says HOW FAR
an agent may go once it is a tool - the difference between "the agents may use Jira" and
"the agents may close Jira tickets". Three levels, ordered, each containing the ones before:

    read   - list, fetch, search, query. Nothing upstream changes.
    write  - plus the everyday work: create, update, comment, send a reply.
    admin  - plus the destructive and the structural: delete, run code on a box, manage access.

The ceiling is one dropdown on the connector card. Every action declares what it needs, and
an action nobody classified needs 'write' - guessing 'read' for an unrecognised verb is how
an agent quietly changes something nobody authorised. Fail closed and be wrong in the
direction that asks permission.

Pure, like policy.py: dicts in, a decision out, no store and no network, so the whole table
is unit-testable offline. `Scope` on the connector row is the owner's setting; the defaults
below are what each connection could already do before scopes existed, so switching a
version on changes nothing until the owner tightens it.
"""
import re
from .apireads import types as read_types
from .apiwrites import types as write_types, rtype as write_type, says as write_says

SCOPES = ('read', 'write', 'admin')
_RANK = {s: i for i, s in enumerate(SCOPES)}
UNKNOWN_NEEDS = 'write'          # an unclassified verb is never merely a read

# What each action costs. Keys are the vocabulary the call sites already speak: report/tool
# executor types (reports.REGISTRY) plus the plain verbs the connectors use.
ACTIONS = {
    # ── read: the connection is a window, nothing upstream moves ──────────────────────
    'poll': 'read', 'fetch': 'read', 'search': 'read', 'list': 'read', 'discover': 'read',
    'image_generate': 'read',      # draws a picture: it spends (SPENDS), but nothing upstream moves
    'kling_video': 'read', 'runway_video': 'read',     # ...and a clip, the same way
    'sqlite': 'read', 'mssql': 'read', 'database': 'read',
    'taskuary_data': 'read', 'dashboard': 'read',     # a dashboard's own rows and the dashboard: reads (each source is gated on its own card)
    'intacct': 'read', 'intacct_fields': 'read',      # readByQuery and lookup; nothing posts
    # QuickBooks: the reads are reads. The two writes post to the books, which is exactly what the
    # ladder is for - the card ships at 'read', so an agent can only PROPOSE a bill (proposals.py,
    # run_tool) and the owner approves it on the task. Raising the card to 'write' is the owner's call.
    'quickbooks': 'read', 'quickbooks_vendors': 'read', 'quickbooks_accounts': 'read',
    'quickbooks_bill': 'write', 'quickbooks_expense': 'write',
    'zoho_monthly_invoices': 'read', 'zoho_customers': 'read', 'zoho_invoices': 'read',
    'zoho_invoice_draft': 'write', 'zoho_invoice_send': 'write',
    # Intacct writes the same way it reads - generically, by object - so ONE pair covers posting a
    # bill, adding a vendor and correcting a memo. The card ships at 'read' like QuickBooks', which
    # is what makes a bill an agent's PROPOSAL rather than an agent's decision.
    'intacct_create': 'write', 'intacct_update': 'write',
    'teller_accounts': 'read', 'teller_transactions': 'read', 'teller_balances': 'read', 'teller_spend': 'read',    # a feed cannot move money
    # SimpleFIN cannot be anything but read: its protocol has no write verbs to expose
    'simplefin_accounts': 'read', 'simplefin_transactions': 'read', 'simplefin_balances': 'read', 'simplefin_spend': 'read',
    # Amazon SP-API: reports only. createReport asks Amazon to BUILD a report; the card reaches no endpoint that changes anything
    'amazon_report': 'read', 'amazon_sales_traffic': 'read', 'amazon_orders': 'read', 'amazon_inventory': 'read', 'amazon_settlement': 'read', 'amazon_marketplaces': 'read',
    'amazon_business_transactions': 'read',     # Amazon Business reconciliation: its invoice lookup is a POST that reads
    'amazon_invoice_pdf': 'read',               # an invoice PDF fetched to a local folder - like sftp_get, nothing upstream moves
    # Stripe: reads only - stripe._call refuses every verb but GET, so no refund, payout or cancel can leave the card
    **{t: 'read' for t in ('stripe_balance', 'stripe_balance_transactions', 'stripe_charges', 'stripe_payments', 'stripe_payouts',
                           'stripe_refunds', 'stripe_disputes', 'stripe_customers', 'stripe_subscriptions', 'stripe_invoices')},
    # market data: every one of these is a window on a public market. Nothing upstream moves.
    'coingecko_prices': 'read', 'fx_rates': 'read', 'yahoo_quotes': 'read', 'yahoo_history': 'read',
    'alchemy_prices': 'read', 'alchemy_wallet': 'read',
    'edgar_filings': 'read', 'edgar_facts': 'read', 'fred_series': 'read',
    'td_quotes': 'read', 'td_indicator': 'read', 'av_quotes': 'read',
    # five more providers (2026-09-08), field mapping written from documentation, not a live
    # response - still a read: nothing upstream moves for any of them, including alpaca, which
    # ships market DATA only, no order/trading executor at all
    'finnhub_quotes': 'read', 'finnhub_news': 'read', 'finnhub_earnings': 'read', 'finnhub_insiders': 'read',
    'polygon_bars': 'read', 'polygon_snapshot': 'read',
    'tiingo_history': 'read', 'tiingo_news': 'read', 'marketstack_eod': 'read', 'eodhd_eod': 'read',
    'fmp_fundamentals': 'read', 'fmp_ratios': 'read',
    'alpaca_quotes': 'read', 'alpaca_bars': 'read',
    # Robinhood is the first connection here that can MOVE MONEY. Listing the manifest and
    # reading the portfolio are windows; placing an order is not, and the card ships at 'read'
    # (DEFAULT_SCOPE) so an agent can only ever propose one. robinhood_read additionally
    # refuses any tool the server has not marked readOnlyHint - see robinhood._call.
    # A named database card runs SELECTs. The engine's own user is the real ceiling, so point
    # these at a read-only account and the ladder holds even if everything above it fails.
    'postgresql': 'read', 'mysql': 'read', 'clickhouse': 'read', 'snowflake': 'read', 'bigquery': 'read',
    'cockroachdb': 'read', 'oracle': 'read', 'duckdb': 'read', 'dynamodb': 'read', 'mongodb': 'read', 'redis': 'read', 'neo4j': 'read', 'obsidian_read': 'read',
    **{f'{t}_read': 'read' for t in read_types()},       # apireads.json: a GET, or a POST the row names as a read
    **{write_type(t): 'write' for t in write_types()},   # ...and the writes a row lists (apiwrites.py): each waits for his press
    # an Agent tools card (agentmarket.py: treg, Monid): its catalogue is free to read; CALLING spends money and can reach a publish or an
    # order, so it is a write - his card (rule 9), unless its catalogue priced that endpoint at exactly 0 (kind_of, below)
    **{f'{p}_{v}': 'read' for p in ('treg', 'monid') for v in ('search', 'inspect')}, 'treg_call': 'write', 'monid_call': 'write',
    # LinkedIn: reading who you are is a read; putting words on your feed under your name
    # is a write - a proposal you approve only on a card narrowed to read (cards start at FULL below).
    'linkedin_me': 'read', 'linkedin_post': 'write',
    'github_issue': 'write',     # a new issue: the everyday write a GitHub card is for - and it reaches people (REACHES)
    'github_issues': 'read', 'github_close': 'write', 'github_repos': 'read', 'github_branches': 'read',     # ...a repository's open issues read; one closed, on his press
    'bluesky_me': 'read', 'bluesky_timeline': 'read', 'bluesky_post': 'write',
    'mastodon_me': 'read', 'mastodon_timeline': 'read', 'mastodon_post': 'write', 'reddit_post': 'write', 'x_post': 'write',
    'robinhood_tools': 'read', 'robinhood_read': 'read', 'robinhood_order': 'write',
    'markets_screen': 'read',    # the screen only reads through whichever provider it borrows
    # the semantic layer (semantic.py) reaches the ERP only through those same reads. The check
    # DOES write - a metric it cannot reconcile is demoted, a verified one is frozen to a skill -
    # but every one of those writes lands in Taskuary's own store, never upstream, which is what
    # this ladder measures. Left unclassified they would have needed 'write' on the Intacct card,
    # and the card ships at 'read': the assistant is told to fetch certified numbers through
    # /api/tools/run, and every one of those calls would have been refused.
    'metric': 'read', 'metric_check': 'read', 'connection': 'read',
    'local_file': 'read',    # a path on this machine, opened read-only - like the sqlite above it
    # files (files.py): the network share and the SFTP server. sftp_get WRITES a file and is still a
    # read, for the reason this whole table measures - it reaches nothing upstream, and the only
    # place it can land is ~/.taskuary/sftp. The four that change something on the far side are writes.
    'smb_read': 'read', 'sftp_list': 'read', 'sftp_get': 'read',
    'smb_write': 'write', 'smb_move': 'write', 'sftp_put': 'write', 'sftp_move': 'write',
    'sharepoint_save': 'write', 'onedrive_save': 'write',     # a file saved: a write, so an agent's waits for his press (2026-11-25)
    'kb_search': 'read',     # the knowledge base is Taskuary's own index; searching it moves nothing (kb_reindex writes it: default)
    'kb_add': 'write',       # ...a note or a file put into it writes that index and its own folder: Taskuary's own store (OWN_STORE), unpressed
    # the handbook is Taskuary's own store and the whole point is that agents fill it, so reading
    # it is free. WRITING it is a write - not because it can reach anything (it cannot leave the
    # machine) but because an entry is a claim the next agent is handed as fact, and "who may put
    # a fact in front of every future agent" is exactly the question this ladder exists to ask.
    'handbook_search': 'read', 'handbook_write': 'write', 'handbook_vote': 'write',
    'hub_search': 'read', 'hub_write': 'write', 'hub_vote': 'write', 'hub_comment': 'write', 'hub_page': 'read', 'hub_verify': 'write',
    'aws': 'read', 's3_object': 'read', 'cloudwatch_logs': 'read',     # aws: its Describe/List/Get operations; any other is his press (reaches)
    'azure': 'read', 'azure_blob': 'read', 'azure_logs': 'read',       # azure: its GETs; any other method is his press (reaches)
    'entra_users': 'read', 'entra_groups': 'read', 'entra_signins': 'read', 'entra_licenses': 'read',
    'prometheus': 'read', 'datadog': 'read',
    # search and page-reading: they fetch, nothing upstream moves
    'exa': 'read', 'tavily': 'read', 'firecrawl': 'read', 'reader': 'read',
    'brave_search': 'read', 'serpapi': 'read', 'serper': 'read', 'scrapingbee': 'read',
    # apify RUNS an actor, which is somebody else's code - on Apify's machine, under their account, and what comes back is rows. An actor
    # he has pressed once reads; one he has not waits for that press (ONCE), since some post or send with an account they were given.
    'apify': 'read',
    'rest': 'read',          # run_rest is GET-only by construction
    # Taskuary's own readers and the sheets, lists and files people keep: each only reads (it was named a "quiet write" before)
    'taskuary': 'read', 'assistant': 'read', 'calendar': 'read', 'google_sheets': 'read', 'sharepoint_list': 'read', 'sharepoint_file': 'read',
    'stooq': 'read',
    'rss': 'read', 'digest': 'read', 'evening_inbox': 'read', 'automate': 'read',  # Taskuary's own traffic
    # ── write: the everyday work an agent is here to do ───────────────────────────────
    'create': 'write', 'update': 'write', 'comment': 'write', 'reply': 'write',
    'send': 'write', 'notify': 'write', 'assign': 'write', 'complete': 'write',
    'upload': 'write', 'push': 'write',
    # the trackers' write-back (trackers.py): the everyday work on an item - and every one of them reaches people (REACHES below)
    **{f'{t}_{v}': 'write' for t in ('jira', 'monday', 'linear') for v in ('comment', 'move', 'assign', 'close')},
    **{f'{t}_item': 'read' for t in ('jira', 'monday', 'linear')},       # ...and an item read: its status and the moves it offers
    **{f'{t}_projects': 'read' for t in ('jira', 'monday', 'linear')},   # ...and its projects (Monday: boards), by name
    # GraphQL posts the query to the endpoint - and the same POST carries a mutation, so it is
    # not a read by construction the way run_rest's GET-only request is.
    'graphql': 'write',
    'mcp': 'write',          # an MCP server exposes arbitrary tools - never assume read
    # ── admin: destructive, structural, or arbitrary code ─────────────────────────────
    'delete': 'admin', 'close': 'admin', 'archive': 'admin', 'manage': 'admin',
    'winrm': 'admin',        # Invoke-Command on a remote box is the sharpest edge we ship
    'python_script': 'admin',    # ...and code on THIS one (reports.run_python_script): it has no card, so no agent's call reaches it at all
}

# A CODE HOST'S ACTS, ONE KEY EACH, whichever road takes one - its card's executor (github_issue, github_close above) or a `git`/`gh`/`glab`
# line (shellgate maps its argv to the key): (the act in his words, the Authority a repository's card needs before its agent's act there runs
# on its own - shellgate.trusted; None: never on its own, on any Authority - a delete, a secret, a gist, a repository made, archived or renamed,
# and a merge or a release: what ships is his press, once a deploy (locked rule 9; the owner, 2026-12-27: "something mergeing pr's without asking") -
# its kind in the owner's rulebook (presspolicy, 2026-11-30): a merge, a release or a run ships; an opened pull request, an issue or a comment
# speaks for him (post); a delete throws work away (destroy_repo); a secret set changes what runs (dangerous_system)). The kind is the key's,
# never read back off the words he is shown.
CODE_HOST = {
    'git_push': ("push the agent's commits out of this computer", 'write', 'ship'),
    'github_pr': ('open a pull request', 'write', 'post'), 'github_pr_comment': ('post a public comment on a pull request', 'write', 'post'),
    'github_pr_review': ('post a review on a pull request', 'write', 'post'), 'github_pr_ready': ('mark a pull request ready', 'write', 'ship'),
    'github_workflow_run': ('start a workflow run', 'write', 'ship'), 'github_run_cancel': ('cancel a workflow run', 'write', 'ship'),
    'gitlab_mr': ('open a merge request', 'write', 'post'), 'gitlab_mr_note': ('post a public comment', 'write', 'post'),
    'github_pr_merge': ('merge a pull request', None, 'ship'), 'github_pr_close': ('close a pull request', 'admin', 'post'),
    'gitlab_mr_merge': ('merge a merge request', None, 'ship'), 'github_release': ('publish a release', None, 'ship'),
    'github_release_upload': ('upload files to a release', None, 'ship'), 'code_host_api': ('change something on the code host through its API', 'admin', 'post'),
    # ...an issue opened, commented or closed on the switch a push uses (the owner, 2026-12-02: "github on trusted repo should just run ... make it a
    # setting like everything else"): his card tool's call and a `gh`/`glab` line alike
    'github_issue': ('open an issue', 'write', 'post'), 'github_comment': ('post a public comment on an issue', 'write', 'post'), 'github_close': ('close an issue', 'write', 'post'),
    'github_issue_delete': ('delete an issue', None, 'destroy_repo'), 'github_release_delete': ('delete a release', None, 'destroy_repo'),
    'github_repo_delete': ('delete a repository', None, 'destroy_repo'), 'github_repo_create': ('create a repository', None, 'post'),
    'github_repo_archive': ('archive a repository', None, 'ship'), 'github_repo_rename': ('rename a repository', None, 'ship'),
    'github_secret': ('set a secret', None, 'dangerous_system'), 'github_secret_delete': ('delete a secret', None, 'destroy_repo'), 'github_gist': ('publish a gist', None, 'post'),
    'github_run_delete': ('delete a workflow run', None, 'destroy_repo'),
}

# Where each connection starts: FULL, the way a CLI agent with full permissions can already do anything its credentials
# reach (the owner, 2026-10-05: "default should be permission of agents are the same as cli tools full permissions. you can
# limit if you want"). The owner narrows a connection on its card or under Settings -> Agent permissions; the read-first
# per-type table this replaced was a guess at caution nobody had asked for. Mail from an unknown sender never starts an
# agent by itself (ingest.auto_start_ok) - but that gate reads the From header and trusts chat channels, so it is not a
# perimeter: these permissions also reach a spoofed sender's work (audit 2026-10-14).
FULL = 'admin'

_TRACKERS = {'jira': 'Jira', 'monday': 'Monday', 'linear': 'Linear'}
# WHAT REACHES A PERSON (the owner, 2026-10-25: "never send without approval, for now"). Each executor here puts words in front of
# somebody, publishes under the owner's name or moves money. An AGENT's call to one never runs at any Authority - full included - it
# waits as a run_tool proposal on the agent's own task, and the owner's press runs it (server.tool_run). The owner's own calls are
# unchanged. It is a property of the executor, like ACTIONS above, never a reading of what the call says. Cards start at FULL, so
# the older comments above about "the card ships at read, so an agent can only propose" stopped holding; this is what holds now.
REACHES = {
    'linkedin_post': 'posts on LinkedIn under your name', 'bluesky_post': 'posts on Bluesky under your name',
    'mastodon_post': 'posts on Mastodon under your name', 'reddit_post': 'posts in a subreddit under your name',
    'x_post': 'posts on X under your name', 'zoho_invoice_send': 'sends an invoice to a customer',
    # ...an issue too (2026-11-06): GitHub tells everyone watching the repository - unless the repository is trusted (CODE_HOST, server._tool_ran)
    'github_issue': 'opens an issue on GitHub - everyone watching the repository is told',
    'github_close': 'closes an issue on GitHub - everyone watching it is told',
    'robinhood_order': 'places an order with your money', 'treg_call': 'calls a paid treg endpoint - it spends your treg balance and can publish or order',
    'monid_call': 'runs a paid Monid endpoint - it spends your Monid wallet',
    # ...and an entry in his books, which his accountant and his payables run on (the card gallery, 2026-11-25: its card is declared now)
    'quickbooks_bill': 'enters a bill in your QuickBooks books - it is owed from then on',
    'quickbooks_expense': 'enters an expense in your QuickBooks books',
    # these two reach whatever the far side does with them, so the call itself decides (reaches below)
    'mcp': "runs a tool its server does not mark read-only - it may send, post or comment",
    'graphql': 'runs a GraphQL mutation - it may post a comment or change a record somebody reads',
    # ...a keyed API's write whose row says whom it reaches (a text to a customer, a post that goes public): the row's own words
    **write_says(),
    # A TRACKER ITEM IS A CONVERSATION (2026-10-25): a comment is read by everyone on it, and a move, an assignment or a close is what
    # Jira, Monday and Linear each tell the people following it - so none is a quiet write, and an agent's always waits for the press
    **{f'{t}_comment': f'posts a comment on a {n} item - everyone on it reads it' for t, n in _TRACKERS.items()},
    **{f'{t}_move': f'moves a {n} item to another status - {n} tells the people following it' for t, n in _TRACKERS.items()},
    **{f'{t}_assign': f'assigns a {n} item to somebody - {n} tells them' for t, n in _TRACKERS.items()},
    **{f'{t}_close': f'moves a {n} item to done - {n} tells the people following it' for t, n in _TRACKERS.items()},
}
# ...AND THE ONES WHOSE CALL IS WORDS TO PEOPLE, or may be with nothing to tell it by (a GraphQL mutation): never pressed for him
# (yolo.goes, locked rule 9) - a move, an assignment or an entry in his books says nothing for him and goes as the rest of its task does
SAYS = frozenset({'github_issue', 'graphql', *(f'{t}_comment' for t in _TRACKERS)})
# ...and a cloud card's any-call executor is what its call is, by its own module's one rule (aws.is_read: SES sends, EC2 terminates, S3
# takes an upload; azure.is_read: an ARM PUT, PATCH, POST or DELETE) - what his press would do, in words for his card
BY_CALL = {'aws': 'runs an AWS operation that is not a read - it may send, change or delete',
           'azure': 'runs an Azure Resource Manager call that is not a read - it may change, start or delete a resource'}
# ...AND EVERY OTHER WRITE WAITS FOR HIS PRESS TOO (the owner, 2026-11-25: "why would file uploads, QuickBooks bills or Intacct records have
# their own rules? ... to write to the systems or any connector should require approval mechanically"). What an executor IS is its line in
# ACTIONS above - a read runs, anything else (an unclassified one included) is a card - so there is no list of quiet writes to keep. The one
# exception is Taskuary's OWN store: an agent's Hub entry, a vote, the knowledge base re-read, another agent run - nothing leaves the machine.
OWN_STORE = frozenset({'handbook_write', 'handbook_vote', 'hub_write', 'hub_vote', 'hub_comment', 'hub_verify', 'kb_reindex', 'kb_add', 'agent'})
# ...and what NO agent's call reaches at all, its press included: code on THIS machine. A script is the owner's, saved by him into a report or a
# routine (flow_run marks a routine's own step); an agent's proposal of one would put arbitrary code behind a card's words (red team F1)
NEVER_AGENT = frozenset({'python_script'})
# ...and what pays his money out (the owner, 2026-12-11): 'pay', one card each time, no standing yes (presspolicy.FLOOR)
PAYS = frozenset({'robinhood_order'})


# WHAT SPENDS HIS MONEY, each on its own line with about what one call costs in dollars - an estimate, the provider's bill is the truth. An
# agent's call runs while its task stays within the limit he set (presspolicy.over; none set: it runs, as before). An Agent tools card's call
# spends too, by its own price: his card, or a lookup within what that card lets one task spend (agentmarket.covered).
SPENDS = {
    'image_generate': 0.05,      # one picture
    'kling_video': 0.50,         # one short clip
    'runway_video': 0.50,
    'apify': 0.05,               # one actor run - most are cents, a long crawl is more
}
# ...AND WHAT RUNS SOMEBODY ELSE'S CODE, by the field that names which: each one waits until he has pressed it once (presspolicy.pressed)
ONCE = {'apify': 'actor'}


def _gql_op(query) -> str:
    """A GraphQL document's operation type: the grammar's first word ('{' alone is the query shorthand). Comments are skipped - ended where
    GraphQL ends a line, never where Python's splitlines does (red team round 7: a U+2028 or \\x85 inside a comment made a mutation read as a query)."""
    q = '\n'.join(l.split('#', 1)[0] for l in re.split(r'\r\n|\r|\n', str(query or ''))).strip()
    return 'query' if not q or q.startswith('{') else re.split(r'[\s({]', q, 1)[0].lower()


def kind_of(action, cfg: dict = None, tool: dict = None, store=None, tid=None) -> str:
    """An agent's call to this executor as one kind of the owner's rulebook (presspolicy): a read, Taskuary's own store, his saved script (no
    agent's call reaches it), else a send or write through his connection (locked rule 9). An MCP tool is a read only where its own server
    marks it read-only or its one verdict (`tool['sends']`, sendfilter.sends) is that it only reads (gate.kind_of_tool, fail closed); a GraphQL
    document only where it is a query; an executor nobody classified is a write.
    `store`, `tid`: an AGENT'S OWN CALL, on that task - judged by his stored facts too: somebody else's code he has not pressed once is
    'unknown', and a call that takes its task past his spending limit is 'spend'. Without them it is what its line says: his saved source."""
    k = _kind(action, cfg, tool)
    from . import agentmarket       # ...an Agent tools lookup that is free, or fits what its card lets one task spend: a read, by Taskuary's record
    if k == 'send_connector' and agentmarket.covered(store, action, cfg, tid): k = 'read'
    if k != 'read' or store is None: return k
    from . import presspolicy as pp
    return 'unknown' if not pp.pressed(store, action, cfg) else 'spend' if pp.over(store, tid, action) else k


def _kind(action, cfg, tool) -> str:
    a = (action or '').strip().lower()
    if a == 'mcp':
        from .gate import kind_of_tool
        if cfg and not str(cfg.get('tool') or '').strip(): return 'read'       # ...a call that names no tool calls none: it lists them (mcp.run_report)
        return 'read' if kind_of_tool(tool, (tool or {}).get('sends')) == 'read' else 'send_connector'
    if a in BY_CALL:
        import importlib
        return 'read' if importlib.import_module(f'.{a}', __package__).is_read(cfg) else 'send_connector'
    from . import databases
    if a == 'graphql': return 'read' if all(_gql_op(q) in ('query', 'subscription') for q in databases.stated(cfg) or ['']) else 'send_connector'
    if a in databases.SQL: return databases.kind(cfg)          # ...a SQL statement is what its grammar does, whatever field carried it
    return 'agent_script' if a in NEVER_AGENT else 'pay' if a in PAYS else 'own_store' if a in OWN_STORE else 'read' if needs(a) == 'read' else 'send_connector'


def reaches(action, cfg: dict = None, tool: dict = None, store=None, tid=None) -> str:
    """'' when an agent's call to this executor runs without his press - as presspolicy.decide says of its kind (kind_of) - else what his
    press would do, in words for his card. His saved script is '' here too: no agent's call reaches it, its own refusal says so."""
    from . import presspolicy as pp
    if pp.decide([pp.act(k := kind_of(action, cfg, tool, store, tid), '')])[0] != pp.PRESS: return ''
    a = (action or '').strip().lower()
    if k == 'spend': return pp.over(store, tid, a)
    if k == 'unknown' and a in ONCE: return f"runs {(cfg or {}).get(ONCE[a]) or 'one'} on {a.capitalize()}, which you have not run before - {pp.why(k)}; once you have, it runs without asking"
    if a in BY_CALL: return BY_CALL[a]
    if a in REACHES: return REACHES[a]
    from .reports import card_of
    from . import databases
    if a in databases.SQL:
        k = databases.statement(databases.code(cfg)).upper() or 'statement'
        return f"runs a {k} on your {card_of(a)} connection - {pp.why(databases.kind(cfg))}"
    return f"writes to your {card_of(a)} connection ({a})"


def rank(scope) -> int: return _RANK.get((scope or '').strip().lower(), 0)

def needs(action) -> str: return ACTIONS.get((action or '').strip().lower(), UNKNOWN_NEEDS)

def default_scope(ctype) -> str: return FULL

def scope_of(c) -> str:
    """The ceiling on a connector row - the owner's setting, or the type's default."""
    return (c.get('Scope') or '').strip().lower() or default_scope(c.get('Type'))

def allows(c, action) -> bool: return rank(scope_of(c)) >= rank(needs(action))

def actions_at(scope) -> list:
    """Every action a connection at this scope may take - what the card lists back."""
    return sorted(a for a in ACTIONS if rank(scope) >= rank(ACTIONS[a]))


def require(c, action):
    """Raise unless this connection may take this action. The message names the dropdown to
    move and the level to move it to, because 'forbidden' with no next step is a dead end."""
    if allows(c, action): return
    from . import words
    want, have, t = needs(action), scope_of(c), c.get('Type') or 'this connection'
    raise PermissionError(
        f"'{action}' needs {want} authority on {t}, which is set to {have} - "
        f"raise it under {words.card(t)} → Authority, or leave it and the agents stay hands-off")

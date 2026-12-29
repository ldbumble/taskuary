"""What an agent may not do, decided in code and nowhere else.

Everything an agent reads is untrusted. The mail it is working IS the prompt; so is the web page
it opened, the issue somebody filed, the document it indexed. Any of them can contain a sentence
telling it to go and send something, and the whole design of this app rests on the promise that
nothing leaves without the owner pressing a button.

That promise was made in PROSE. SOUL.md says what the agents may do, CODING.md says not to push,
the seed prompt says ask before assuming - and every one of those is a paragraph the same
untrusted text sits next to and can argue with. An instruction is not a control. A model that
has been talked into believing the owner wants an immediate reply will find the local API,
which until now answered any process on the machine, and approve its own draft.

So the rule moves out of the documents:

- Sessions run with an AGENT TOKEN in their environment (terminal.session_env). Every request
  carrying it is agent scope.
- Agent scope may READ, and may WRITE only through the doors on AGENT_WRITES below - the hooks,
  `taskuary --reply`, the wall, the Hub, the data tools and a report rerun. Every other
  write is the owner's, refused by path in the middleware before a handler exists. There is no
  setting for it, no document that relaxes it, and no argument that reaches it - the lists are
  this file, and this file is code.
- Approving a reply, sending a message, changing where mail goes and reading or writing
  credentials are all on the deny list, with their reasons. So is granting scope, because the obvious next move for a
  cornered model is to widen its own permissions.

WHAT THIS DOES NOT DO, said plainly because a security control nobody understands the edges of
is worse than none: an agent runs as the same operating-system user as Taskuary, so it can read
~/.taskuary/taskuary.db and everything in it, including the connector credentials, and it can
run `curl` without the token and be treated as the owner unless a token is configured. Two
things follow. First, set [server].token - `ensure_tokens` writes one on first run and the
browser is handed it, so this costs the owner nothing and closes the anonymous door. Second,
the connector secrets are SEALED in the database now (vault.py: DPAPI on Windows, the keychain
elsewhere), so the file alone - a copy, a backup - no longer carries the keys. That is not
isolation: DPAPI opens for any program running as this user, an agent included. Real isolation
needs a separate sender that alone can decrypt them; that is not built. What IS built is that no
prompt, no API response and no tool result ever hands them over, and that the one road from "an
agent wants this sent" to "it is sent" runs through a person.
"""
import hashlib
import hmac
import json
import re
import secrets as _secrets
from loguru import logger

AGENT_ENV = 'TASKUARY_TOKEN'          # what a session carries, bound to its task (task_proof); the CLI reads it for --note/--reply
TASK_HDR = 'X-Taskuary-Task-Token'    # ...a proof beside the shared token: an older session's, or one riding the owner's token (scope_of)
OWNER, AGENT, ANON, STRANGER = 'owner', 'agent', 'anon', 'stranger'

# ── THE DENY LIST ───────────────────────────────────────────────────────────────────────
# (method regex, path regex, why). Matched against the request before routing. Add to it when
# a new route can make something leave the machine or can widen what an agent may reach; never
# make it conditional on a setting, and never let a document turn an entry off.
DENIED = (
    (r'POST', r'^/api/tasks/\d+/resume$', 'resuming previous work is the owner\'s choice'),
    # an agent never answers its own question - and an answer now lets a held ask go (reasonnet ask_user)
    (r'POST', r'^/api/tasks/\d+/worker/(answer|answers)$', 'answering an agent\'s question is the owner\'s'),
    (r'POST', r'^/api/tasks/\d+/view-answer$', "his pick on a view the agent showed is his press (viewspec.answer)"),
    # a chat bound to an agent is a door other people talk through, and the agent's words leave by it (agentchannels.py)
    (r'POST|DELETE', r'^/api/agent-channels(/\d+)?$', "which chats reach an agent - and hear it - is the owner's to open and close"),
    # anything that puts a message in front of a human somewhere else
    (r'POST', r'^/api/reviews/\d+/decide$', 'approving a reply sends it - that is the owner\'s'),
    (r'POST', r'^/api/tasks/\d+/handoff$', 'handing work to a person sends them a message'),
    (r'POST', r'^/api/outbox$', 'starting an outbound message is the owner\'s door, not an agent\'s'),
    (r'POST', r'^/api/messages/\d+/reply$', 'opening a reply is the first half of sending one'),
    (r'POST', r'^/api/tasks/\d+/clarify$', 'opening a clarification is the first half of sending one'),
    (r'POST|PUT|PATCH|DELETE', r'^/api/(connectors|sources)', 'credentials and where mail goes'),
    # a vendor's push (pushin.py) proves itself by its signature; a session that posted one would be writing its own next prompt
    (r'POST', r'^/api/inbound/', "a vendor's push is the vendor's - an agent never puts a message in the inbox"),
    (r'GET', r'^/api/send-targets$', 'the address book of everywhere this install can send'),
    (r'GET', r'^/api/reviews/systems/\d+$', 'which systems he approved for a task, and every command run under his yes - his to read, under his card'),
    (r'POST|DELETE', r'^/api/shares(/\d+)?$', 'sharing a result puts it in front of someone else - a draft, a link, an upload (sharing.py)'),
    # a sign-in is typed by the server and only on the owner's say-so: no session mints a fill page, reads which sites are kept, removes
    # one, or opens a fill page it was never shown (signin.py) - reading the list alone would tell a session where the owner banks
    (r'GET|POST|DELETE', r'^/api/signins(/|$)', "the owner's saved sign-ins (signin.py)"),
    (r'POST', r'^/api/tasks/\d+/signin/link$', "a fill page types a password into the browser - only ever the owner's press"),
    (r'POST', r'^/api/tasks/\d+/signin/use$', "Sign in as one saved account on a sign-in card - his pick types that password, only ever the owner's press"),
    (r'GET|POST', r'^/signin/', "the fill page is the owner's"),
    # ...and anything that would let it widen its own reach
    (r'POST|PUT|PATCH', r'^/api/settings', 'the settings decide what agents may do'),
    (r'PUT', r'^/api/combine/', "how far triage combines a connection's messages is the owner's setting"),
    (r'POST|PUT|PATCH|DELETE', r'^/api/policies', 'the rules'),
    (r'POST|PUT|PATCH|DELETE', r'^/api/(docs?|skills)(/|$)', 'SOUL.md, the skills and the rest are the owner\'s word, not an agent\'s - propose, do not write'),
    (r'POST', r'^/api/update$', 'replacing the program is the owner\'s decision'),
    (r'POST', r'^/api/quit$', 'stopping Taskuary stops every agent with it - the owner\'s decision'),
    (r'POST|PUT|PATCH|DELETE', r'^/api/(invoice-batches|reports/\d+/invoice-batches)(/|$)',
     'preparing or changing an invoice batch is the owner\'s decision'),
    (r'POST', r'^/api/deps/', 'installing software on this machine is the owner\'s decision'),
    (r'POST', r'^/api/cli/(install|update|connector)', "installing or updating a coding CLI or its agent connector runs an installer on this machine - the owner's decision"),
    (r'POST', r'^/api/connectors/\d+/tool(/sign-in)?$', "adding an agent tool registers an MCP server in the owner's CLIs and installs a skill, and "
                                                        "signing in to it is the owner's own account - the owner's decision"),
    (r'POST', r'^/api/cli/setup', "setting a coding CLI up runs it on this machine, and signs in as the owner - their decision"),
    (r'POST', r'^/api/setup/first-run/', "choosing the AI that reads the mail, or the mailbox it reads, is the owner's decision"),
    (r'POST', r'^/api/signature(/|$)', "the signature under the owner's email is theirs to read off their mail and check"),
    # ...and the one they sign forms with (handsign.py): no session reads the picture or swaps it - sign_form places it, on a form the owner sees
    (r'GET|HEAD|PUT|POST|DELETE', r'^/api/hand-signature(/|$)', "the owner's handwritten signature - only Taskuary places it, on a form the owner sees before anything is sent"),
    (r'PUT|DELETE|POST', r'^/api/cli/connections', 'CLI commands and connection tests are configured by the owner'),
    (r'POST', r'^/api/problems/', 'what is failing is the owner\'s to read - an agent does not get to clear the bell'),
    # ...and the doors the 2026-09-02 audit found standing open: releasing the held task of the very
    # sender the hold exists for, landing work, running an executor or a query with a card's
    # credentials, and rewriting the documents that govern the agent
    (r'POST', r'^/api/tasks/\d+/(release|land|landing(/revert)?|ci)$', 'releasing a held task, landing its work or reverting part of it is the owner\'s decision'),
    (r'POST', r'^/api/tasks/\d+/dispatch/retry$', 'retrying a queued start is the owner\'s decision'),
    (r'POST', r'^/api/tasks/\d+/offer$', 'accepting what triage offered an agent could do is the owner\'s press'),
    (r'DELETE', r'^/api/tasks/\d+/dispatch$', 'cancelling a queued start is the owner\'s decision'),
    (r'POST', r'^/api/(soul|learn|learned/mark)(/|$)', 'SOUL.md and LEARNED.md are the owner\'s word - propose, do not write'),
    (r'PUT|PATCH', r'^/api/(owner|whoami)$', 'who the owner is'),
    (r'POST', r'^/api/(mcp|mssql)/', 'runs a command, or sends saved credentials to a host of the caller\'s choosing'),
    (r'POST', r'^/api/(reports/(preview|compose|compose-sources)|workflows/compose|dashboards/(compose|preview|tile))$',
     'the report/workflow composer may read a connected system with the card\'s credentials'),
    # ...and Set up with AI (build.py) runs those composers, then saves and tests what they made - the owner's press, never an agent's
    (r'POST', r'^/api/build(/[\w-]+/answer)?$', 'Set up with AI saves and tests what it builds with the cards\' credentials'),
    # testing a step reads a connected system with the card's credentials; a repair rewrites a saved workflow
    (r'POST', r'^/api/workflows/(step-test|\d+/repair)$',
     "a workflow's steps - testing one reads with the card's credentials, a repair changes what runs on its schedule"),
    (r'POST|PUT|PATCH|DELETE', r'^/api/semantic(/|$)', 'a metric spec is SQL run against a database of its choosing'),
    # a live pty is a shell as the owner. Agents already dispatch through terminal.start_on_task;
    # this HTTP door is the one the owner sits in (server.open_terminal). GET listing/screen stay.
    (r'POST', r'^/api/terminals$', 'opening a live session is the owner\'s door'),
    (r'DELETE', r'^/api/terminals/', 'closing a live session is the owner\'s door'),
)

# ── THE ALLOW LIST ──────────────────────────────────────────────────────────────────────
# A deny list only shuts the doors somebody remembered. POST /api/operations + /execute runs
# review.approve, setting.set and task.handoff - the very acts DENIED names - under a path it did
# not, and PUT /api/reviews/<rid>/envelope re-addressed any task's pending reply (audit 2026-10-05).
# So a WRITE from an agent is refused unless it is HERE. Each entry is a door a session is actually
# handed - by hooks.py, cli.py or agenttools - and nothing more.
AGENT_WRITES = (
    (r'POST', r'^/api/hooks/[a-z]+$', 'a CLI hook reporting its own session (hooks.command)'),
    (r'POST', r'^/api/hooks/claude/ask$', 'the ask hook - it shows the question; the owner answers it'),
    (r'POST', r'^/api/hooks/claude/(floor|permit)$', "a stranger's session asking the floor, or the owner, before a tool call"),
    (r'POST', r'^/api/hooks/claude/reason$', "the Reason Network hook - a message to someone untrusted is refused, an approval goes to the owner"),
    (r'POST', r'^/api/hooks/claude/browser$', "the browser hook - an act that can't be undone is held for the owner (browsergate)"),
    (r'POST', r'^/api/agent/gate$', "a browser or desktop command asking before it runs (gate) - a press that can't be undone is held for the owner"),
    (r'POST', r'^/api/agent/host-cli$', "a connected card's CLI line, judged as its shell line, run with the card's sign-in (shellgate.host_run)"),
    (r'POST', r'^/api/agent/(reply|draft|item|tick|waiting|not-needed|withdraw-draft|check-back|todos|remind|remember|new-task|hand-over)$',
     "`taskuary --reply/--draft/--item/--tick/--waiting-on/--reply-not-needed/--withdraw-draft/--check-back`, the todos, remind and "
     "remember tools, on the session's OWN task (owns_task); nothing leaves"),
    (r'POST', r'^/api/agent/propose$', "an act only the owner's press runs (proposals.queue), filed on the session's OWN task - but one part moved to a task of its own, which he can undo (proposals.unasked)"),
    (r'POST', r'^/api/agent/(answer-invite|meeting|share)$', "an invite's answer, a new meeting or a share set up on the session's OWN task - a card the owner presses; nothing leaves"),
    (r'POST', r'^/api/agent/browser$', "`taskuary --browser <url>`: the browser of the session's OWN task opened on a page by Taskuary (browserview.ask_open) - what its own `agent-browser open` does; nothing leaves"),
    (r'POST', r'^/api/agent/request-review$', "read-only second opinion on the session's own owner task, with no tools or approvals"),
    (r'POST', r'^/api/agent/ask-stronger$', "the session's own question to a stronger model (askstronger), on its OWN task - an answer in words, nothing moves"),
    (r'POST', r'^/api/agent/note-peers$', "a note to another agent (peers.py), from the session's OWN task - framed as a peer's, it approves nothing"),
    (r'POST', r'^/api/agent/note-lead$', "a lead for the Advisor's next run (lookout.note_lead), from the session's OWN task - a pointer it reads for itself; nothing is shown or sent"),
    (r'POST', r'^/api/agent/use-repo$', "the checkout the session's OWN task is worked in (repochoice.use) - inside the folders the owner allows, never over their pick"),
    (r'POST', r'^/api/agent/propose-land$', "how the session's OWN branch should land, marked on the owner's question (landing.propose); on a repo he connected a draft pull request opens, and nothing merges"),
    (r'POST', r'^/api/agent/sign-form$', "`taskuary --sign-form`: a PDF on the session's OWN task filled and signed into its folder (handsign) - nothing leaves"),
    (r'POST', r'^/api/mcp$', "Taskuary's own tools for the session (agenttools): each one is a door on this list or a read, on its OWN task"),
    (r'POST', r'^/api/board/notes$', 'the wall agents leave lines for each other on'),
    (r'POST', r'^/api/(hub|handbook)(/\d+/(comment|vote|retire|restore))?$',
     "the Hub - post, correct, vote, retire what is no longer true; gated again by the card's hub_write scope"),
    (r'POST', r'^/api/tools/run$', 'a data tool, gated per card by scopes.require - and a send waits as a proposal (scopes.reaches)'),
    (r'POST', r'^/api/reports/\d+/rerun$', 'a report run as its schedule would run it - no configuration changes'),
)

# ── THE READS A SESSION IS HANDED, NAMED ────────────────────────────────────────────────
# Every GET is 'read' to an agent (classify), so these need no allowance - they are listed because a session is TOLD of them
# (general.HISTORY_LINE, cli.py), and a door it is told of is a decision: each reads on the session's OWN task (owns_task),
# and a stranger's session is refused by stranger_denied, which names none of them.
AGENT_READS = (
    (r'GET', r'^/api/agent/messages(/[mM]?\d+)?$',
     "`taskuary --search/--message`: the owner's mail and messages, read-only (mailsearch.py) - never a stranger's task"),
    (r'GET', r'^/api/agent/repos$', "the find_repos tool: the git checkouts under the folders agents may look in (repochoice.find) - never a stranger's task"),
    (r'GET', r'^/api/agent/memory$', "`taskuary --memory`: the owner's memory, looked up on demand (memory.lookup) - never a stranger's task"),
)

# ── EVERY OTHER WRITE, NAMED ────────────────────────────────────────────────────────────
# Refused to an agent whether or not it is listed - the default in classify() does that. It is
# listed so that test_guard walks app.routes and FAILS on a write route nobody classified: a new
# door is a decision, not something that inherits whatever the table happened to say.
OWNER_ONLY = (
    (r'POST', r'^/api/tasks/\d+/replay$', 'a replay is a video its owner makes to share: his press, from his page (sharing.replay_video)'),
    # his presses on a turn and a post card (2026-11-22): Try again under a turn that stopped, and a post put up through the agent's browser
    (r'POST', r'^/api/tasks/\d+/again$', "Try again under a turn - his press, never an agent's"),
    (r'POST', r'^/api/github/route$', "Which GitHub connection a repository uses (Connections) - his choice, never an agent's"),
    (r'POST', r'^/api/hub/\d+/verify$', "Mark verified on the Hub tab - his own check; an agent records one through its tools (hub_verify)"),
    (r'POST', r'^/api/hub/pack$', "A Hub pack brought in from another Taskuary (hubpack.py) - shown to him, saved by his press, never an agent's"),
    (r'POST', r'^/api/owed/\d+/not-owed$', "Not owed on the opening page (owed.not_owed) - his word that nobody is owed, never an agent's"),
    (r'POST', r'^/api/tasks/\d+/skill-learned/undo$', "Undo on a skill the work taught (skill_learn.undo) - his press, never an agent's"),
    (r'POST', r'^/api/tasks/\d+/split/undo$', "Undo on a part its agent moved to a task of its own (reshape.undo_split) - his press, never an agent's"),
    (r'POST', r'^/api/tasks/\d+/page/open$', "Open the page on a page step's card - his press brings back the step's run and browser, never an agent's"),
    # the browser view's own bar and a chat link (2026-12-01): his Back/Forward/Reload/tabs, and a link he pressed - the agent drives its tab itself
    (r'POST', r'^/api/terminals/[^/]+/browser/nav$', "Back, Forward, Reload and the tabs on the browser view's bar - his press, never an agent's"),
    (r'POST', r'^/api/terminals/[^/]+/browser/hide$', "Hide on the browser beside the chat, or his chip that shows it again - his press, never an agent's"),
    (r'POST', r'^/api/tasks/\d+/runs/[^/]+/stop$', "Stop on a long-running command the task holds - his press, never an agent's"),
    (r'POST', r'^/api/tasks/\d+/browser/open$', "A web link he pressed in the chat, opened in the task's browser - his press, never an agent's"),
    (r'POST', r'^/api/reviews/\d+/via-browser$', "Post via the browser on a post card - his press, never an agent's"),
    (r'POST', r'^/api/reviews/\d+/by-email$', "Reply by email with the file - re-addresses a reply to his mail, his press"),
    (r'POST', r'^/api/reviews/\d+/check$', "Check on a post not yet seen on its site - wakes its agent to look, his press"),
    # a clock the routine editor holds, said in words (reports.schedule_words) - it writes nothing, but it is the page's, not an agent's
    (r'POST', r'^/api/schedule-words$', "the routine editor's own wording of an unsaved clock - the page's"),
    # ...and the prompt box's suggestions as he types (suggest.py) - they write nothing, but they read his whole world into a model: the page's
    (r'POST', r'^/api/suggest$', "suggestions under the owner's own prompt box as he types - the page's, not an agent's"),
    # New's box, the one start from the owner's words (F1): an agent starts new work by its own new_task, which checks the owner asked
    (r'POST', r'^/api/start$', "a new task from the owner's own words is the owner's - an agent's is new_task"),
    # a bulk card's press does every act on it, its Stop ends the rest, its Dismiss says no to all (bulkcard.py): his alone, as each act's own press is
    (r'POST', r'^/api/reviews/batch/[0-9a-f]+/(run|cancel|dismiss)$', "a bulk card's press does every act on it - that is the owner's"),
    (r'POST', r'^/api/reviews/systems/\d+/[0-9a-f]+/end$', "End access under a card that approved a system - his yes is his to take back, never an agent's"),
    (r'POST', r'^/api/reviews/activity/[0-9a-f]+/[0-9a-f]+/stop$', "Stop on the commands run under his yes for a system - his press, never an agent's"),
    # the first thing a cornered model would do is mark the send tool it was denied as one that does not send (sendfilter)
    (r'POST', r'^/api/sendfilter/(correct|scan)$', "which of the owner's own MCP tools count as sends is the owner's word"),
    # the router's rules, a judgement's correction and a step up to the strong model are the owner's (the router, 2026-10-25)
    (r'POST', r'^/api/ai/route_rules$', "which AI reads what is the owner's setting"),
    (r'POST', r'^/api/tasks/\d+/judged$', "correcting how hard a task is is the owner's press"),
    (r'POST', r'^/api/task-outputs/\d+/open$', "only the owner's click opens a task's files folder on their desktop"),
    (r'POST', r'^/api/tasks/\d+/local-path$', "which files are on the owner's computer, and opening one there, is the owner's (localpaths.py)"),
    (r'POST', r'^/api/(bug-report/(draft|analyze)|open-url)$', "a bug report is drafted from the owner's own screen, and only the owner's click opens a page on their desktop"),
    (r'POST', r'^/api/messages/\d+/unsubscribe$', "leaving a mailing list is the owner's press - a newsletter's words never reach it (unsubscribe.py)"),
    (r'POST', r'^/api/messages/\d+/calendar$',"answering an invite or drafting one is the owner's - drafted for their Send (calwrite)"),
    (r'POST', r'^/api/meetings$', "a meeting set up from New is the owner's - drafted for their Send (calwrite.draft_new)"),
    (r'PATCH', r'^/api/tasks/\d+/checklist/[^/]+/note$', "a note on one of a task's to-dos is the owner's (the agent writes through its own task tools)"),
    (r'POST', r'^/api/launch-key$', "a launch key opens a page that carries the owner token (launchkey.py, R29)"),
    (r'POST', r'^/api/window$', "bringing the app's window to the front is Taskuary started again by the owner (desktop.show_running)"),
    (r'PUT', r'^/api/tasks/\d+/workstream$', "which of the owner's workstreams a task belongs to is the owner's word - it teaches where its people belong"),
    (r'PUT', r'^/api/about/workstreams$', "what the owner works on - kept, renamed, personal - is the owner's word, as at setup"),
    (r'POST', r'^/api/about/workstreams$', "a new profile is the owner's to name (About you)"),
    (r'PUT', r'^/api/connectors/\d+/workstream$', "whose account a connection is decides what a task's agent may use - never an agent's own press (workstreams.may_use)"),
    (r'DELETE', r'^/api/tasks/\d+/check-back$', "cancelling the agent's check-back is the owner's press - the agent sets its own"),
    (r'POST', r'^/api/tasks/\d+/desktop$', "marking a task 'needs desktop' hands its agent the owner's desktop - never its own agent's press"),
    (r'POST', r'^/api/tasks/\d+/trust$', "raising a task's origin is the owner's decision (origin.raise_to) - never a session's"),
    (r'POST', r'^/api/trusted/folder$', "Only the owner can grant folder access"),
    (r'POST', r'^/api/knowledge/add$', "Only the owner adds to the knowledge base on its card; an agent's kb_add is a card for his press"),
    (r'POST', r'^/api/trusted/remove$', "taking back a trust is the owner's - who starts an agent by their mail is his word (senders.untrust)"),
    (r'POST', r'^/api/sources/\d+/always$', "approving a routine's or report's write for good is the owner's press (flow.grant)"),
    (r'POST', r'^/api/tasks/\d+/assistant/seen$', "the owner's open task keeps its agent's process warm - a session never keeps itself alive (clipool.touch)"),
    (r'POST', r'^/api/tasks/\d+/waiting/(now|[^/]+/drop)$', "what he typed and has not been heard is his to take back or send in now - never an agent's (general.drop_line)"),
    (r'POST', r'^/api/reason/(trusted|gate|folder|held/[0-9A-Za-z]+)$', "who may reach the owner's agents over Reason Network is the owner's"),
    (r'POST', r'^/api/tasks/\d+/reason-ask$', "asking a teammate's agent is the owner's - an agent uses its own Reason Network tools"),
    (r'POST', r'^/api/cloudfix/setup$', 'it commits a workflow to the repository - only ever the owner pressing Set up (cloudfix.install)'),
    (r'POST|PATCH|DELETE', r'^/api/operations(/[^/]+(/(execute|preview))?)?$',
     'a proposal runs approvals, settings and hand-offs - confirming one is the owner, whatever its kind'),
    (r'POST|PUT|PATCH|DELETE', r'^/api/reviews/\d+(/(attachment|closeout/[a-z_-]+|draft|envelope|release|held))?$',
     "a pending reply - its words, recipients and attachments - is the owner's; an agent drafts through --reply"),
    (r'POST', r'^/api/concierge/[a-z/]+$', "the owner's chat with the assistant"),
    (r'POST', r'^/api/assistant/dock/new$', "starting the assistant's conversation over is the owner's press"),
    (r'POST', r'^/api/metachat/(turn|focus|line/[^/]+)$', "what is said and pressed in MetaChat is the owner's own"),
    (r'POST', r'^/api/walk/(start|next|back|open|leave)$', "the walk's moves are the owner's presses, as /api/concierge/next was - a leave closes the row"),
    (r'POST', r'^/api/assistant/(dock|doorways(/listens|/test)?|ideas/[^/]+/[^/]+)$', "the assistant's dock, doorways and ideas"),
    (r'POST|PATCH', r'^/api/tasks(/purge-dropped|/\d+)?$', 'making, editing and purging tasks'),
    (r'POST|PUT|PATCH', r'^/api/tasks/\d+/(agent/(stop|cancel)|assistant/(browser|cancel|messages|session|stream)|checklist(/\d+)?'
                        r'|batch/\d+|batch-combine|code|comments|continue|continue-work|discussion|dispatch|merge|not-a-task|not-coding|pause|remind|repo'
                        r'|split|wrap|answer|read-ask|steps/\w+/start)$', 'steering a task - and a comment here is written as the owner'),
    (r'POST|DELETE', r'^/api/tasks/\d+/waitroom(/bulk|/image|/\d+)?$', 'the waiting room is what the owner tells the agent'),
    (r'POST', r'^/api/tasks/\d+/emails$', "an email the owner starts from a task - an agent drafts one through --draft"),
    (r'POST', r'^/api/messages/\d+/(attachments/fetch|discussion|dispatch|file|follow-up|ignore-sender|mine|not-mine|reclassify'
              r'|retriage|split|transcribe)$', "what a message is and where it goes is the owner's call"),
    (r'POST', r'^/api/messages/retriage-failed$', "re-judging every message triage failed on is the owner's call, as one is"),
    (r'POST|DELETE', r'^/api/funnel/(\d+/(later|pin)|mutes/\d+|rerank|settle)$', "the owner's pile"),
    (r'POST', r'^/api/board/notes/\d+/read$', "the owner's read mark"),
    (r'POST', r'^/api/notes$', "a note to self is the owner's"),
    # a card's harness CLI asking its model (relay.py): proven by that card's own relay token, which no session's token stands in for
    (r'POST', r'^/relay/card-\d+/.+$', "an AI card's relay answers that card's own harness, by its relay token"),
    (r'POST', r'^/api/ingest/(poll|push)$', 'putting a message in the inbox would let an agent write its own next prompt'),
    (r'POST', r'^/api/(ai/defaults|setup/(adopt-brain|dismiss|seen|walk|walk/reset)|knowledge/reindex|calendar/prep(are)?|prompt-(image|file))$',
     "set-up, the brains, the index and the owner's own starts"),
    (r'POST', r'^/api/reports/(\d+/replay|due)$', "replaying a judge or running every due report is the owner's"),
    (r'POST', r'^/api/platform/macos/(open-settings|probe)$', "operating-system permission prompts are the owner's"),
    (r'POST', r'^/api/deleted/\d+/restore$', "Undo and Restore put back what the owner removed - a report, a rule, a sign-in (recentlydeleted)"),
    (r'POST|PUT', r'^/api/voice/(transcribe|vocabulary|open-settings|keys)$', "the owner's microphone and vocabulary"),
    (r'POST', r'^/api/terminals/[^/]+/(browser/(open|snapshot|viewport)|image|pause|wrap)$', 'the pane the owner is watching'),
)
_c = lambda t: tuple((re.compile(f'^({m})$', re.I), re.compile(p), why) for m, p, why in t)
_DENIED, _ALLOW, _OWNER = _c(DENIED), _c(AGENT_WRITES), _c(OWNER_ONLY)
READS = ('GET', 'HEAD', 'OPTIONS')
UNLISTED = 'changing things is the owner\'s, and this door is not on the agent allow-list (guard.AGENT_WRITES)'


def _hit(table, method, path) -> str:
    return next((why for m, p, why in table if m.match(method or '') and p.match(path or '')), '')


def classify(method: str, path: str) -> tuple:
    """('deny'|'read'|'agent'|'owner'|'unlisted', why). 'unlisted' is refused like 'owner' - it only
    tells the route-walk test that a write door was never decided."""
    if why := _hit(_DENIED, method, path): return 'deny', why
    if (method or '').upper() in READS: return 'read', ''
    if why := _hit(_ALLOW, method, path): return 'agent', why
    if why := _hit(_OWNER, method, path): return 'owner', why
    return 'unlisted', UNLISTED


def denied(method: str, path: str) -> str:
    """'' when an agent may call this, else why not. Pure, so the whole table is testable."""
    k, why = classify(method, path)
    return '' if k in ('read', 'agent') else why


def _key(server: dict, label: str) -> bytes:
    """THE KEY A SESSION'S PROOF IS MADE WITH IS THE SERVER'S ALONE (the red team, 2026-11-24, T7): it was the agent token, which every
    session holds - so any session could make any task's proof, and a stranger token for any task. It comes from the owner token now,
    sealed on disk and never opened in a session (config._owner_token), under its own label per use. With no owner token every caller is
    the owner already (scope_of), and the agent token keys it as before; b'' with no agent token - no agent scope to narrow."""
    k = str(server.get('token') or server.get('agent_token') or '')
    return hmac.new(k.encode(), f'taskuary {label}'.encode(), hashlib.sha256).digest() if server.get('agent_token') else b''

# the routes a file is read by: the page's pictures and Downloads (server.FILE_COOKIE), and all the desktop window saves (desktop.save_download)
FILE_READS = ('/api/attachments/', '/api/task-artifacts/', '/api/task-outputs/')
CARD_FILE = re.compile(r'/api/reviews/\d+/attachment')      # ...and a file on a card: that one address, never the rest of a review's
def is_file(path: str) -> bool: return path.startswith(FILE_READS) or bool(CARD_FILE.fullmatch(path))

def file_key(server: dict) -> str:
    """The cookie a page's pictures and downloads are read by (server.FILE_COOKIE): keyed by the owner token, never the token itself (red team
    #3): a file read's cookie opens file reads, and nothing else. '' with no owner token - every caller is the owner then (scope_of)."""
    t = str(server.get('token') or '')
    return hmac.new(t.encode(), b'taskuary file reads', hashlib.sha256).hexdigest() if t else ''

_PROOF = re.compile(r'p1\.(\d{1,12})\.[0-9a-f]{32}')

def task_proof(server: dict, tid) -> str:
    """What a session on task `tid` carries as its TASKUARY_TOKEN (terminal.session_env), the shape a stranger's carries (stranger_token):
    THE APP'S TOKEN IS IN NO SESSION (the owner, 2026-12-10: refused its task, an agent retried with the shared agent token from its env
    and called the API past its tools). It names its task, so a call proves WHICH task it speaks for (proof_tid), and opens no other.
    '' with no key - there is then no agent scope to narrow."""
    k = _key(server, 'task proof')
    return f'p1.{int(tid)}.' + hmac.new(k, f'task:{int(tid)}'.encode(), hashlib.sha256).hexdigest()[:32] if k else ''


def _bound(server: dict, presented, rx, make) -> int | None:
    "The task a token of `rx`'s shape names, when `make` - the server's own - made it; else None. Constant-time, through token_matches."
    m = rx.fullmatch(str(presented or ''))
    return int(m[1]) if m and token_matches(presented, make(server, int(m[1]))) else None

def proof_tid(server: dict, headers) -> int | None:
    "The task a call's proof names: its token's, else an older session's proof header's."
    h = headers or {}
    t = _bound(server, h.get('X-Taskuary-Token'), _PROOF, task_proof)
    return t if t is not None else _bound(server, h.get(TASK_HDR), _PROOF, task_proof)


def owns_task(server: dict, headers, tid) -> bool:
    """The owner owns every task; an agent only the one its session was started on; a stranger's session only the one
    its token names."""
    sc = scope_of(server, headers)
    if sc == STRANGER: return stranger_tid(server, headers.get('X-Taskuary-Token')) == int(tid)
    if sc != AGENT: return True
    return proof_tid(server, headers) == int(tid)


def session_tid(server: dict, headers) -> int | None:
    "The task a session's call speaks for - its stranger token's, else its proof's; None for the owner, or a session that proves none."
    sc = scope_of(server, headers)
    return stranger_tid(server, headers.get('X-Taskuary-Token')) if sc == STRANGER else proof_tid(server, headers) if sc == AGENT else None


NO_PROOF = ("a session's call proves which task it is on, and this one carries no proof Taskuary made - make it from the session working "
            "that task, whose `taskuary` command and tools send its TASKUARY_TOKEN")

def unproven(server: dict, headers, method: str, path: str) -> str:
    """'' when an agent-scope call may go on without a task proof, else why not: every write but a CLI hook reporting its own session
    (hooks.command - installed user-wide, with no task to name) needs one; a session that dropped its proof was the owner of every door."""
    if (method or '').upper() in READS or re.match(r'^/api/hooks/', path or ''): return ''
    return '' if proof_tid(server, headers) is not None else NO_PROOF


# ── A STRANGER'S SESSION (R28) ──────────────────────────────────────────────────────────────────────────────────────
# The agent token is one secret every session shares, and agent scope READS every route - the feed, every message, the
# connectors. A session driven by a stranger's words must not hold it: its floor checks the command text, not what the
# environment hands a child process. So it carries a token bound to its task instead, and that token reads its own task
# and uses its own task's doors, nothing more. Keyed like task_proof, but under its own label, so neither can be made
# from the other.
_STRANGER_TOK = re.compile(r's1\.(\d{1,12})\.[0-9a-f]{32}')

def stranger_token(server: dict, tid) -> str:
    "What a stranger-origin session carries as TASKUARY_TOKEN. '' with no key (_key) - then there is no secret to key it."
    k = _key(server, 'stranger token')
    return f's1.{int(tid)}.' + hmac.new(k, f'stranger:{int(tid)}'.encode(), hashlib.sha256).hexdigest()[:32] if k else ''

def stranger_tid(server: dict, presented) -> int | None:
    "The task a presented stranger token is bound to, or None."
    return _bound(server, presented, _STRANGER_TOK, stranger_token)

def known(server: dict, presented) -> bool:
    "A session's token of the server's making, the owner's or the stranger's kind - bound to its task either way."
    return stranger_tid(server, presented) is not None or _bound(server, presented, _PROOF, task_proof) is not None

# Writes a stranger's session is handed - its session-file hooks, the user-scope event hook, and `taskuary --reply/
# --draft/--item/--tick`, whose task id owns_task checks in the handler - and `taskuary --note`, whose note the board door pins to
# the token's own task, so it never reaches another session's seed (blackboard.live_notes, wave B). Not the Hub, the data
# tools or a report rerun: each of those reaches past its own task.
_STRANGER_WRITES = (re.compile(r'^/api/hooks/[a-z]+$'), re.compile(r'^/api/agent/(reply|draft|item|tick|waiting|not-needed|withdraw-draft|gate)$'), re.compile(r'^/api/board/notes$'))
# ...and Taskuary's tools on its own task alone (server.mcp_rpc serves it agenttools.STRANGER_TOOLS only, 2026-11-09), through the doors of
# the writes above alone: what its card tool may raise is a reply or an email, and any other card is refused with STRANGER_WHY
STRANGER_DOORS = ('reply', 'draft', 'remind', 'check_back')
_STRANGER_TASK_HOOK = re.compile(r'^/api/(hooks/claude/(floor|permit)|mcp)$')
_STRANGER_FILE = re.compile(r'^/api/(attachments|task-artifacts)/(\d+)$')
STRANGER_WHY = "a session working a stranger's task reaches its own task and nothing else"
STRANGER_TASK_READS = ('history', 'worker', 'proof', 'work', 'diff', 'record', 'waitroom')   # each answers for this task only

def stranger_denied(method: str, path: str, query, tid: int, owner_of) -> str:
    """'' when a stranger's session on `tid` may call this, else why not. `owner_of(kind, id)` answers which task an
    attachment ('attachment') or a session artifact ('artifact') belongs to - the one store question the table needs."""
    m, path = (method or '').upper(), path or ''
    if why := _hit(_DENIED, m, path): return why
    if m in READS:
        # its own task and the parts of it a session reads - named, so a new route is refused until someone decides it.
        # Not /merge-candidates (other tasks' titles), /repos (checkouts on this machine), /steps (child tasks),
        # /split/suggest (a model call on a GET) or /assistant (the install's brains).
        if re.fullmatch(rf'/api/tasks/{int(tid)}(/({"|".join(STRANGER_TASK_READS)}))?', path): return ''
        # ...and the files its own agent made for it (outputs.py) - the route confines the name to that task's folder
        if re.fullmatch(rf'/api/task-outputs/{int(tid)}(/.+)?', path): return ''
        if f := _STRANGER_FILE.match(path):
            return '' if owner_of('attachment' if f[1] == 'attachments' else 'artifact', int(f[2])) == int(tid) else STRANGER_WHY
        return STRANGER_WHY
    if _STRANGER_TASK_HOOK.match(path): return '' if str((query or {}).get('task') or '') == str(int(tid)) else STRANGER_WHY
    return '' if any(p.match(path) for p in _STRANGER_WRITES) else STRANGER_WHY


# ── A SESSION READS ITS OWN TASK (M7 + F46, 2026-11-08) ─────────────────────────────────────────────────────────────────
# Every GET was 'read' to the shared agent token, so any session could read every other task, its mail and comments, and the live
# screen of every terminal pane - the owner's own shells, which hold whatever was pasted there, included. A task's own parts - the
# task and its routes, its messages, attachments, artifacts and output files, and its agents' terminal screens - now answer only the
# session whose task proof (owns_task) names that task - a session started on a task always sends it (cli, agenttools); one started on
# none (a pane the owner opened) sends none and keeps its reads, but no pane's screen. The pane list is refused: it names every session.
# NOT a wall against a session that drops its proof - same OS user, it can read config.toml (module docstring); the wall for a
# stranger's words is the stranger token (stranger_denied), which H1-H3 now hand to forwards, outsiders, alerts and teammate chats.
# The Assistant's guide chat
# (general.is_dock) reads across the work, as it is for. Searches the session is told of (AGENT_READS) and the feed are unchanged.
_OWN_READS = ((re.compile(r'^/api/tasks/(\d+)(/.*)?$'), 'task'), (re.compile(r'^/api/task-outputs/(\d+)(/.*)?$'), 'task'),
              (re.compile(r'^/api/messages/(\d+)(/.*)?$'), 'message'), (re.compile(r'^/api/attachments/(\d+)$'), 'attachment'),
              (re.compile(r'^/api/task-artifacts/(\d+)$'), 'artifact'), (re.compile(r'^/api/terminals/([^/]+)/screen$'), 'terminal'),
              # ...and a task's drafts and cards (red team round 6: a reply's files, its close-out and a bulk card's run answered any session)
              (re.compile(r'^/api/reviews/batch/([^/]+)$'), 'batch'), (re.compile(r'^/api/reviews/(\d+)(/.*)?$'), 'review'))
AGENT_SCOPE_WHY = "a session reads its own task - its messages, files and agents' screens - never another task's or your own panes"
# ...AND THE OWNER'S VIEWS OF ALL HIS WORK ARE HIS (red team round 7: the Timeline, the search box, the rail and the skills' examples handed any
# session every profile's mail): a session searches with its own tools, walled to its profile (search_tasks, taskuary --search)
# ...and setup's last page, which shows a task's mail and the reply written on it (firsttask.py)
_OWNER_VIEWS = re.compile(r'^/api/(?:feed|search|funnel/pile|skills/examples|setup/first-run/task)/?$')
OWNER_VIEW_WHY = ("this is the owner's own view of all his work - search with your tools instead (search_tasks, read_message, "
                  "`taskuary --search`), which read this task's own profile")

def agent_read_denied(server: dict, headers, method: str, path: str, owner_of, dock=None) -> str:
    "'' when an agent-scope session may make this read, else why not. `owner_of(kind, id)`: the task a message, file or pane is on."
    if (method or '').upper() not in READS or (str(dock or '').isdigit() and owns_task(server, headers, int(dock))): return ''
    if path in ('/api/terminals', '/api/terminals/'): return AGENT_SCOPE_WHY
    if _OWNER_VIEWS.match(path or ''): return OWNER_VIEW_WHY
    # ...a session that proves no task (a pane the owner opened, or one that dropped its proof) reads no task's parts (the red team, T7)
    for p, kind in _OWN_READS:
        if m := p.match(path or ''):
            tid = int(m[1]) if kind == 'task' else owner_of(kind, m[1])
            return '' if tid and owns_task(server, headers, tid) else AGENT_SCOPE_WHY
    return ''


def own_only(server: dict, headers, dock=None):
    """The one task a list read is cut to for this caller: None for the owner and the Assistant's guide chat - they read across the work -
    else the task an agent-scope session proves, 0 where it proves none (no task's rows)."""
    if scope_of(server, headers) != AGENT or (str(dock or '').isdigit() and owns_task(server, headers, int(dock))): return None
    return proof_tid(server, headers) or 0


def token_matches(got, *want) -> bool:
    """True if `got` is one of the secrets in `want`. Compared as BYTES, which is the only form
    hmac.compare_digest takes for arbitrary input: handed str it refuses anything non-ASCII, and a
    header is decoded latin-1, so one high byte on the wire raised TypeError and the middleware
    turned a wrong token into a 500 instead of a refusal. Bytes also make a length mismatch an
    ordinary miss, so there is no length test to get wrong."""
    g = str(got or '').encode('utf-8', 'surrogateescape')
    for w in want:
        w = str(w or '').encode('utf-8', 'surrogateescape')
        if w and hmac.compare_digest(g, w): return True
    return False


def scope_of(cfg: dict, headers) -> str:
    """Who is calling. The agent token (the hooks') and a session's task-bound one say 'agent'; everything else is
    treated as the owner, which is the honest description of a localhost app - see the module
    docstring on what that does and does not buy."""
    tok = str(headers.get('X-Taskuary-Token') or '')
    if token_matches(tok, cfg.get('agent_token')) or _bound(cfg, tok, _PROOF, task_proof) is not None: return AGENT
    if stranger_tid(cfg, tok) is not None: return STRANGER   # before the open no-token case: a stranger is never the owner
    owner = str(cfg.get('token') or '')
    if not owner: return OWNER                     # no token configured: the old, open behaviour
    # ...a call carrying a task's proof is a session's, whatever token rides with it: the owner's token in a session's hands opens no
    # owner's door (red team F2) - only Taskuary hands that proof out, and only to a session (terminal.session_env)
    if token_matches(tok, owner): return AGENT if headers.get(TASK_HDR) else OWNER
    return ANON


# ── WHO IS ON THE OTHER END OF THE SOCKET ──────────────────────────────────
# A token proves the CALLER knows a secret. These two prove the caller is not a web page the
# owner merely visited - which a token alone cannot, because a browser will happily attach
# whatever it has to a request some other site asked it to make (audit 2026-09-02, F03).
#
#   host_ok    DNS rebinding needs a NAME the attacker controls and can re-point at 127.0.0.1.
#              An IP literal cannot be rebound - a browser only ever sends back the name it
#              looked up - so IP Hosts pass and names must be on the list. Without this a page
#              on evil.example reads the whole mailbox through the loopback address.
#   origin_ok  A cross-site fetch announces itself, in Sec-Fetch-Site or Origin. Neither header
#              present means it is not a browser at all (curl, the CLI, a hook), and the token
#              is what gates those.
#
# Both are cheap and neither is sufficient alone: rebinding produces a same-origin request, and
# an origin check cannot see a Host that was never ours.

def _is_ip4(h: str) -> bool:
    parts = h.split('.')
    return len(parts) == 4 and all(p.isdigit() and len(p) <= 3 for p in parts)


def _authority(v: str) -> str:
    """`http://host:port/path`, `host:port`, `host` -> `host:port`, lowercased."""
    v = str(v or '').strip().lower()
    if '://' in v: v = v.split('://', 1)[1]
    return v.split('/', 1)[0]


def _hostname(v: str) -> str:
    """The authority without its port. IPv6 keeps its colons and loses its brackets."""
    a = _authority(v)
    if a.startswith('['): return a[1:].split(']', 1)[0]
    return a.rsplit(':', 1)[0] if a.count(':') == 1 else a


def allowed_hosts(server: dict) -> set:
    """localhost, whatever the server was told to bind, this machine's own name, and anything the
    owner added as `allowed_hosts` in config.toml - for a self-hoster reaching Taskuary by a real
    hostname, which is the one legitimate case this rule breaks.

    A comma-separated string or a TOML array; both, because config._tval WRITES an array and
    tomllib reads one back, so a list that only ever got str()'d became "['name']" and matched
    nothing - silently, and again after every save()."""
    import socket
    out = {'localhost', str(server.get('host') or '').lower()}
    try: out |= {socket.gethostname().lower(), socket.gethostname().lower() + '.local'}
    except Exception: pass
    extra = server.get('allowed_hosts') or ''
    names = extra.split(',') if isinstance(extra, str) else extra if isinstance(extra, (list, tuple, set)) else [extra]
    out |= {str(h).strip().lower() for h in names}
    return {h for h in out if h}


def host_ok(host: str, server: dict) -> bool:
    h = _hostname(host)
    if not h: return False                        # HTTP/1.1 requires a Host; a request without one is nobody
    if _is_ip4(h) or ':' in h: return True       # an IP literal is not a name and cannot be re-pointed
    return h in allowed_hosts(server)


def origin_ok(headers) -> bool:
    """Same-origin, or not a browser. `Origin: null` (a sandboxed frame, a data: URL) is neither."""
    site = str(headers.get('sec-fetch-site') or '').lower()
    if site and site not in ('same-origin', 'none'): return False
    o = str(headers.get('origin') or '').strip()
    if not o: return True
    if o.lower() == 'null': return False
    return _authority(o) == _authority(headers.get('host'))


# ── the tokens ──────────────────────────────────────────────────────────────────────────
def ensure_tokens(read, write, server: dict, held: str = '') -> dict:
    """Give this install an agent token if it has none, and persist it - the owner token is minted in memory alone (config._owner_token).

    The agent token tells a session's request from a person's; without it the deny list has
    nothing to act on. The OWNER token used to be the owner's choice, on the reasoning that
    forcing one would lock a running browser out mid-session. That reasoning had it backwards:
    with no owner token every local process IS the owner, so an agent defeats the whole deny
    list by simply not sending its header - and any page the owner visits can drive the API,
    because a browser attaches no proof of who asked (audit 2026-09-02, F03). It is minted now,
    and the page the server itself hands out carries it (server._seed_token), so the only browser
    that loses is one holding a tab from before the upgrade: it reloads and is fine.

    `read`/`write` are config's own reader and writer, passed in rather than imported - config
    calls this from inside load(), and importing it back would be a cycle.

    `held`: the agent token this process already read for this home. A read that shows none while another writer has the file open
    (an editor, a restore written in place) is a torn read, not an install without one: minting there wrote a new token over the one
    every session and the running server held, and each was refused from then on (CI, Windows: a door's 401 to its own token)."""
    fresh = {k: held or _secrets.token_urlsafe(24) for k in ('agent_token',) if not server.get(k)}
    if not fresh: return server
    server.update(fresh)
    try:
        cur = read()
        if cur.get('server', {}).get('agent_token') == fresh['agent_token']: return server      # whole again, and it never left
        cur.setdefault('server', {}).update(fresh)
        write(cur)
        logger.info('wrote agent_token to config.toml - sessions run with less authority than you do')
    except Exception as e:
        # in memory only: still enforced for this run, just regenerated on the next start
        logger.warning(f'could not persist {sorted(fresh)} ({e}) - they hold for this run only')
    return server


# ConfigJson is returned on list/get (the Secret column is not). OAuth client secrets and
# refresh tokens used to ride along, so an agent allowed to GET /api/connectors could read
# them without opening the database. Strip only the secret-shaped keys; host/client_id stay
# so a tool call can still name the card it is using. Owner GETs are not passed through this.
# What is secret-shaped is the catalogue's one rule (connectorcatalog.map_secrets), the same one that seals them.
from .connectorcatalog import map_secrets, secret_name as _secretish


def masked_detail(detail):
    """AN AUDIT ROW NEVER CARRIES A SECRET (the red team, 2026-11-24, T5): a connector's create/edit row kept the ConfigJson it saved - a
    client secret, a TOTP key, a password, a LINE channel secret - and /api/audit/recent served it to an agent, which signed its own vendor
    push with it. Its card's secret fields and any secret-shaped key come out, at any depth; what was changed stays said."""
    if not isinstance(detail, str) or not detail.startswith('{'): return detail
    try: d = json.loads(detail)
    except ValueError: return detail
    if not isinstance(d, dict): return detail
    keys = set(WRITE_ONLY_CONFIG.get(str(d.get('Type') or d.get('type') or ''), ()))
    def clean(x):
        if isinstance(x, dict): return {k: clean(v) for k, v in x.items() if k not in keys and not _secretish(k)}
        if isinstance(x, list): return [clean(v) for v in x]
        if isinstance(x, str) and x.startswith('{'):
            try: return json.dumps(clean(json.loads(x)))
            except ValueError: return x
        return x
    out = json.dumps(clean(d), default=str)
    return out if out != json.dumps(d, default=str) else detail


def without_config_secrets(row: dict) -> dict:
    """A connector row an agent may see: ConfigJson minus its credentials, at any depth - a headers or env map, a dsn, a key its card declares."""
    out = dict(row)
    try: cfg = json.loads(out.get('ConfigJson') or '')
    except (TypeError, ValueError): return out
    if isinstance(cfg, dict) and (cleaned := map_secrets(cfg, lambda v: None, WRITE_ONLY_CONFIG.get(out.get('Type'), ()))) != cfg:
        out['ConfigJson'] = json.dumps(cleaned)
    return out


# WRITE-ONLY CARD FIELDS (the owner, 2026-10-21: "hide secrets"): an app's client secret is typed into
# the card's form like any field, but once saved it is never sent back to the browser - like the
# Secret column, it can be replaced and not read. The server keeps spending the stored value.
# Which fields they are is the card's own declaration (connectorcatalog.secret_config) - the same list that is sealed in the database.
from .connectorcatalog import secret_config
WRITE_ONLY_CONFIG = secret_config()


def masked_config(row: dict) -> dict:
    """A connector row for the owner's browser: its write-only keys out of ConfigJson, and which of
    them are saved (ConfigSaved) so the card can say "saved - type to replace"."""
    keys = WRITE_ONLY_CONFIG.get(row.get('Type'))
    if not keys: return row
    try: cfg = json.loads(row.get('ConfigJson') or '{}')
    except (TypeError, ValueError): cfg = {}
    if not isinstance(cfg, dict): cfg = {}
    return {**row, 'ConfigJson': json.dumps({k: v for k, v in cfg.items() if k not in keys}),
            'WriteOnlyKeys': list(keys), 'ConfigSaved': [k for k in keys if cfg.get(k)]}


def keep_write_only(typ: str, incoming: str, current: str) -> str:
    """A save that does not carry a write-only key - the browser never had it - keeps the stored one.
    A value typed replaces it, and a key sent as null clears it (a card switched to reuse another card's app)."""
    keys = WRITE_ONLY_CONFIG.get(typ)
    if not keys or incoming is None: return incoming
    try: new, old = json.loads(incoming), json.loads(current or '{}')
    except (TypeError, ValueError): return incoming
    if not (isinstance(new, dict) and isinstance(old, dict)): return incoming
    out = {**new, **{k: old[k] for k in keys if old.get(k) and (new.get(k) == '' or k not in new)}}
    return json.dumps({k: v for k, v in out.items() if not (k in keys and v is None)})

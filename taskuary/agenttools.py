"""TASKUARY'S OWN TOOLS FOR AN AGENT, as one MCP server (the owner, 2026-10-25: agents get mail and chats through Taskuary itself, must
KNOW which tools they can call, and anything outbound goes through Taskuary).

One table, `TOOLS`. Each entry is what the model reads (name, description, input schema), what kind it is - `read` (looks, nothing
moves), `own` (changes only this task) or `propose` (puts a button in front of the owner) - and the `door`: the HTTP route the same
act takes from a shell (`taskuary --search`, `--reply`, ...). The door is how this layer is held to the guard: a test walks the table
and fails on any entry whose door guard.classify would refuse an agent, so a tool can never be a way round the middleware. No tool
sends, approves, posts or pays.

Served at POST /api/mcp on the running server (server.mcp_rpc) - Streamable HTTP answered as plain JSON, the session's own agent token
and task proof in its headers - so no token is written to a file: the session's config names the headers by env var (claude_config,
codex_args). The CLI verbs in cli.py stay for a CLI with no MCP.

Results that carry other people's words are fenced (terminal.fence), scrubbed (redact.scrub) and capped, with the cut said in words.
"""
import contextlib, json, re, time
from loguru import logger

from .proposals import NETWORKS, PICK_MAX, QUESTION_MAX
# propose's `kind`: what his press does (_review) - and THE ONE PLACE ITS KINDS ARE SAID (a replay, 2026-12-09: the guide's `propose` topic,
# written apart, still described a `skill` kind the tool refused): kind -> (what his press does, the fields the guide tells of it). The tool's
# description and the guide are written from it (said_kinds, kinds_guide)
KINDS = {'reply': ('a reply', ''),
         'email': ('an email', "`from`: one of his other profile's mailboxes moves this task there at his press, then sends."),
         'post': ('a post', ''),
         'routine': ('a routine', "`routine` its title (none: the one this task is a run of; a new title makes one), and what changes: `text` "
                                  "its instructions, or `script` (standard-library Python, rows on stdin, JSON rows out) with `reads`, or `flow` "
                                  "its steps; `skill` it uses, `browser`, `daily_at` | `cron` | `every_minutes`, `goal`, `done_when`, `rename`."),
         'git': ('a git push, PR or merge', "`how` push, pr, land, rebase, discard, comment, or merge / close the PR, issue or item this task "
                                            "opened or came from (`text`). `cwd`, `repo`: its checkout and its origin by default; `deploy`: the "
                                            "branch it deploys."),
         'system': ('a write on his systems', '`type`, `connector_id`, its fields (list_systems).'),
         'setting': ('a setting', '`changes` [{name, value}].'),
         'command': ('a command run as him', ''),
         'break_out': ('a part of this task broken out', '`title`, `summary`, `messages` [m-ids], `todos` [to-do ids] - a part of this task '
                                                         'that is another job.')}
def said_kinds() -> str: return ', '.join(w for w, _ in KINDS.values())
def kinds_guide() -> str: return "THE REST OF `propose`'S KINDS:\n" + ''.join(f'- {k}: {g}\n' for k, (_, g) in KINDS.items() if g)
# ...AND WHAT EACH KIND NEEDS, said in propose's schema and checked by fit (needs): task 1381's agent was refused twice "run_tool needs type"
BY_KIND = {'propose': {'system': ('type',), 'git': ('how',), 'setting': ('changes',), 'break_out': ('title',), 'routine': ('routine',)}}
# ...A GIT JOB'S `how`, AS THE ACT ITS CARD ASKS (the design audit, 2026-11-27: "git push", "pr" and "push" were guessed as a free-text `action`) -
# the landing card's own answers (landing.HOW) for work in a checkout, and the GitHub issue's comment or close - a push is the agent's own
# `git push` (landing.PUSHED_BY_SHELL), or Taskuary's as him where the agent is walled (shellgate.push_for)
GIT_HOW = {'push': 'push_direct', 'pr': 'open_pr', 'land': 'land', 'rebase': '', 'merge': '', 'discard': '', 'comment': 'comment_issue', 'close': 'close_issue'}
from .selfclose import SHOW_WHAT

SERVER = 'taskuary'
CAP = 12000                                         # one result; past it the agent is told to narrow, never handed half silently

_S = lambda props, need=(): {'type': 'object', 'properties': props, 'required': list(need)}
_STR, _INT = {'type': 'string'}, {'type': 'integer'}
_ATTACH = {'type': 'array', 'items': _STR, 'description': 'files in your task folder, or "attachment 12" of this task\'s mail'}

# name -> (cls, description, input schema, door). Descriptions say what the tool reads, where from, and what it never does.
# the `show` tool's worked example, read through the guide tool (guides.py) instead of riding in every tools/list (2026-11-09)
SHOW_EXAMPLE = ('{"title":"Expense tools for 40 people","elements":{"top":{"type":"grid","props":{"cols":1},"children":["kpi","row","todo"]},'
             '"kpi":{"type":"stats","props":{"items":[{"label":"Cheapest","value":0,"format":"currency","note":"Spendly Free"},'
             '{"label":"Cheapest paid","value":200,"format":"currency","note":"Payworth Basic"},{"label":"Top tier","value":540,"format":"currency",'
             '"trend":{"dir":"up","text":"+$340 vs Basic"}}]}},"row":{"type":"grid","props":{"cols":2},"children":["c","t"]},'
             '"c":{"type":"chart","props":{"kind":"bar","title":"Per month","format":"currency","points":[{"label":"Spendly Free","value":0},'
             '{"label":"Payworth Basic","value":200,"highlight":true},{"label":"Payworth Pro","value":540}]}},"t":{"type":"table","props":'
             '{"title":"What each plan costs","columns":["Plan",{"label":"Per month","format":"currency"},{"label":"Per person","format":"currency"}],'
             '"rows":[["Spendly Free",0,0],["Payworth Basic",200,5],["Payworth Pro",540,13.5]]}},"todo":{"type":"checklist","props":{"title":"Rollout",'
             '"items":[{"text":"Pick the plan","done":true},{"text":"Invite the team","done":false}]}}}}')
TOOLS = {
    'search_messages': ('read', "His saved mail and chats by words, sender, subject and dates (YYYY-MM-DD), best match first, with how far "
                                "the saved copy reaches. Read-only.",
                        _S({'query': _STR, 'sender': _STR, 'subject': _STR, 'since': _STR, 'until': _STR, 'limit': _INT}),
                        ('GET', '/api/agent/messages')),
    # ...AND THE MAILBOX ITSELF (the owner, 2026-12-02, to "one mailbox read tool (any folder, any date range) for every agent": "Yes") - the
    # one read the Advisor and the Assistant take too (mailboxread)
    'read_mailbox': ('read', "Read the owner's connected mailboxes themselves (Outlook, Gmail, IMAP) - not Taskuary's saved copy: any folder, "
                             "any dates, a page at a time, newest first. Each message's date, folder, sender, recipients, subject and first "
                             "words; each folder's count and whether more remain. Read-only.",
                     _S({'folder': {**_STR, 'description': 'inbox, sent, all (the whole mailbox) or a folder by its name; none: inbox and sent'},
                         'since': {**_STR, 'description': 'YYYY-MM-DD'}, 'until': {**_STR, 'description': 'YYYY-MM-DD, inclusive'},
                         'who': {**_STR, 'description': 'the other side: an address or a name'}, 'query': {**_STR, 'description': 'words in the mail'},
                         'page': {**_STR, 'description': 'the page token of the last answer'},
                         'per': {**_INT, 'description': f'how many on a page, up to {__import__("taskuary.mailboxread", fromlist=["PER"]).PER}'},
                         'box': {**_STR, 'description': 'one mailbox by its address; none: every connected one'}}),
                     ('GET', '/api/agent/messages')),
    'read_message': ('read', "One saved message in full - body, recipients, its thread and its attachments' ids. `id`: m1073 or 1073."
                             " Read-only.",
                     _S({'id': {'type': 'string', 'description': 'the message id - m1073 or 1073'},
                         'start': {'type': 'integer', 'description': "where to go on reading a long body - the answer's body_goes_on says it"}},
                        ('id',)), ('GET', '/api/agent/messages/1')),
    'read_attachment': ('read', "The text of one file of a saved message (PDF, Word, Excel, PowerPoint, text) - one it carries (`id`), or a "
                                "document its words link to (`document`), read through the card that reaches it. Read-only.",
                        _S({'id': {**_INT, 'description': 'the number read_message lists beside each file of the mail ("attachment 12")'},
                            'document': {**_STR, 'description': 'a linked document\'s id, as read_message lists it ("m1073/D1a2b3c4")'},
                            'start': {'type': 'integer', 'description': 'where to go on reading a long file - the answer says it'}}), ('GET', '/api/attachments/1')),
    'my_task': ('read', "This task's brief: title, summary, status, checklist with each to-do's id, its files and every card it had. Read-only.", _S({}), ('GET', '/api/tasks/1')),
    'search_tasks': ('read', "Search the owner's tasks, mail, chats and pull requests by words (Taskuary's own search box), and what "
                             "earlier tasks SETTLED - the id found, the route that worked, the account used. Read-only.", _S({'query': _STR}, ('query',)), ('GET', '/api/search')),
    'past_work': ('read', "Search the owner's past work by words or meaning: the Hub's notes from earlier work, his open and closed tasks "
                          "(each with how it ended and the repository it was worked in) and his repositories, each with what it is and how to "
                          "open it more. Read-only.", _S({'query': _STR}, ('query',)), ('GET', '/api/search')),
    'person': ('read', "Who a name or address is in the owner's mail and what the owner has had with them: their address, what the record "
                       "holds on them, their other tasks with the owner newest first - open and closed, each with its ref (TQ-0123), its "
                       "title, the subject they asked it under, where it stands or the day it closed, and its last message's date - and their "
                       "latest messages. Read-only.", _S({'name': _STR}, ('name',)), ('GET', '/api/agent/messages')),
    'past_figures': ('read', "What the owner's saved mail and record already hold in figures for a vendor or person, over a year: their "
                             "charges with amounts, dates and message ids (how often, the change from the one before, the same amount twice), "
                             "the sentences of their mail that state a number (a seat count, a price, a total) with the message id and date, "
                             "and what Taskuary's record holds on them. `who`: a name, company or address. Read-only.",
                     _S({'who': _STR}, ('who',)), ('GET', '/api/agent/messages')),
    'search_knowledge': ('read', "Search the owner's knowledge base - his documents in indexed folders and SharePoint libraries, not his mail "
                                 "(search_messages). Read-only.",
                         _S({'query': _STR}, ('query',)), ('GET', '/api/knowledge/search')),
    'owner_memory': ('read', "Look up the owner's memory: what they said (their rules, their hours, who handles what - each with the subject "
                             "it is kept under), the facts about their people, and what was learned from what they did that they confirmed. "
                             "`about`: one person (a name or address) narrows it to them. What bears on this task is in your brief already. "
                             "Read-only: a fact they tell you is kept with `remember`.",
                     _S({'about': _STR}), ('GET', '/api/agent/memory')),
    # WHAT THE OWNER TELLS ONE AGENT, EVERY READER KNOWS (the owner, 2026-11-14: "if the user tells you something, they should not have to say
    # it again"): kept in his words in the memory's store of what he said (memory.remember), in use at once for triage, every agent and the
    # Assistant, and never drawn
    'remember': ('own', "Keep a fact the owner tells you in this chat that will change how FUTURE work is handled - who handles what now, "
                        "who left or moved, their hours, what they do or do not care about, how they want a kind of work done or written - "
                        "in their memory, at once: triage, every agent and the Assistant read it from then on. `note`: one fact, in their "
                        "words - two facts are two calls. "
                        + __import__('taskuary.memory', fromlist=['SUBJECT_WORDS']).SUBJECT_WORDS + ". `about`: the person it is about "
                        "(name or address) - not the owner himself. `signature`: true when `note` IS how they sign - the closing block "
                        "itself, as it goes under every email, one line per line (\"Best,\" then \"Alex\") - it becomes their "
                        "saved signature. It keeps the owner's own words; a sender's are not his. Nothing of it shows on his screen.",
                 _S({'note': _STR, 'subject': _STR, 'about': _STR, 'signature': {'type': 'boolean'}}, ('note',)), ('POST', '/api/agent/remember')),
    'calendar': ('read', "The owner's meetings from `since` through `until`, past or ahead - each today, tomorrow, yesterday or YYYY-MM-DD; "
                         "today through two weeks on by default - from every connected calendar, with who and where. Read-only.",
                 _S({'since': _STR, 'until': _STR}), ('GET', '/api/calendar/upcoming')),
    'list_systems': ('read', "The owner's other systems you may use (databases, ERPs, file shares, SharePoint...), each with its "
                             "connector id, Authority and tool types, and every other connection as it stands now. Read-only.", _S({}), ('GET', '/api/connectors')),
    # ...and a how-to read when the work comes to one, instead of riding in every prompt (guides.py, 2026-11-09)
    'guide': ('read', "Read one of Taskuary's how-tos - " + __import__('taskuary.guides', fromlist=['index']).index()
              + ". Read-only.", _S({'topic': _STR}, ('topic',)), ('GET', '/api/tasks/1')),
    # ...and THE WEB, for an API card's agent on its harness CLI (harness.py): that CLI's own hosted search goes to its vendor, so it is off,
    # and the search runs here - the card's model's own search through its endpoint (webtools.search). Served only to such a session
    'web_search': ('reach', "Search the web - through this task's AI card's own search, else a connected search service - and read "
                            "what comes back. Read-only. `queries`: several searches at once - they run together, one answer for all.",
                   _S({'query': _STR, 'queries': {'type': 'array', 'items': _STR}}, ()), ('GET', '/api/search')),
    'run_system': ('reach', "Read one of the owner's systems (list_systems): {type, connector_id, ...its fields}; its rows come back. A "
                           "write - a send, post, save, pay or order - is not run here: it is raised as the card propose kind system raises.",
                   {'type': 'object', 'properties': {'type': _STR, 'connector_id': _INT}, 'required': ['type'],
                    'additionalProperties': True}, ('POST', '/api/tools/run')),
    # ...and a VIEW in its own chat (viewspec.py, after Vercel's json-render): changes nothing outside the chat, so its door is the task's own read
    'show': ('read', "Draws in this chat: charts, tables, number tiles, checklists, who can make which times, and controls whose pick comes "
                     "back to you once, as his press. `files` hands him files or a folder you made: one artifact a call. A view never sends, pays or "
                     "closes. " + SHOW_WHAT + " It is the one road onto his screen: a viewer or an app opened on the computer is not on it.",
             _S({'title': _STR, 'id': {**_STR, 'description': 'shown again under it, redrawn in place'},
                 **__import__('taskuary.viewspec', fromlist=['x']).element_fields(),
                 'elements': __import__('taskuary.viewspec', fromlist=['x']).elements_schema(),
                 'state': {'type': 'object', 'description': 'values controls move ({"$expr": "a * 2"})'},
                 'files': {'type': 'array', 'description': 'full paths, or {path, title}'}}),
             ('GET', '/api/tasks/1')),
    # ...and A PICTURE, drawn by the owner's image model (images.pick: an image card, or an AI card whose models include one) - the one road to
    # images.run_image_generate an agent has; with nothing to draw with, its answer is his Connect card (the owner, 2026-11-25)
    'draw_image': ('own', "Draw a picture from `prompt` with the owner's image model; it lands in this task's files - a card's `media` "
                          "by its name, or shown in his chat by `show`. `size`: 1024x1024, 1024x1536 (tall) or 1536x1024 (wide). With no "
                          "image model connected, nothing is drawn and his chat shows the card that connects one.",
                   _S({'prompt': _STR, 'size': {'type': 'string', 'enum': ['1024x1024', '1024x1536', '1536x1024']}}, ('prompt',)),
                   ('GET', '/api/tasks/1')),
    'tick': ('own', "Tick (done=true) or untick one of this task's to-dos: `item` is its id, the one in brackets after it.",
             _S({'item': _STR, 'done': {'type': 'boolean'}}, ('item',)), ('POST', '/api/agent/tick')),
    # ...AND ITS LEVEL (the owner, 2026-12-04: "Can we start agent on hard and ask it to change to the correct level instead of triage"): a task
    # nothing judged starts on the hard level's AI (brainroute.facts); its agent sets the level it reads the work to be - Taskuary's own store
    'set_level': ('own', "Sets this task's level: the AI set for that level under AI routing runs this task from its next turn on. His own "
                         "setting of the level is kept.",
                  _S({'level': {'type': 'string', 'enum': ['quick', 'standard', 'hard']}}, ('level',)), ('GET', '/api/tasks/1')),
    # ...and the list itself (the owner, 2026-11-09: "no new table - triage's to-do list IS the issue list")
    'todos': ('own', "Change this task's to-do list: `add` to-dos (their words), `reword` {id: new words}, `merge` [{ids: [one"
                     " thing said twice], text?}] folds duplicates into the first. Returns the list with ids. Only its"
                     " words change; nothing is sent.",
              _S({'add': {'type': 'array', 'items': _STR}, 'reword': {'type': 'object', 'additionalProperties': _STR},
                  'merge': {'type': 'array', 'items': {'type': 'object', 'properties': {'ids': {'type': 'array', 'items': _STR}, 'text': _STR},
                                                       'required': ['ids']}}}), ('POST', '/api/agent/todos')),
    # WHAT WAS A PROTOCOL TAUGHT IN PROSE IS A TOOL (the owner, 2026-11-23: "everything else the agent can do is a tool"): how a turn ends, the
    # one question only the owner can answer, and the company's skills - each said by its own description, never in every prompt
    # ...AND NO FIELD THAT CLAIMS WORDS NOT YET WRITTEN (the real-AI walk, 2026-12-08: 4 of 10 runs on both roads called end_turn with
    # answer_is_result before their closing words - a turn's words come after its last call, on the API road they ARE its end - and were refused
    # 2-3 times; one showed a words-only view to get past it). What he sees is read from the transcript (on_screen), never claimed in advance
    'end_turn': ('own', "Once, as your turn ends: where the task stands, for its page. name: the task in 3-6 words. about: 2-3 "
                        "sentences: who asked, for whom. did: result first, then what you did. "
                        "on_you: owner-only steps no card or question carries, each with why. nothing_left: goal met once your "
                        "cards are pressed. retry: worth another try. corrections: [{kind: "
                        "redraft|ask, card: its id|null, said: his words}].",
                 _S({'name': _STR, 'about': _STR, 'did': _STR, 'on_you': {'type': 'array', 'items': _STR}, 'nothing_left': {'type': 'boolean'},
                     'retry': {'type': 'boolean'}, 'corrections': {'type': 'array', 'items': {'type': 'object'}}},
                 ('did', 'nothing_left')), ('GET', '/api/tasks/1')),
    # ...ONE QUESTION OR SIX, ONE SHAPE, WITH ITS SUGGESTED ANSWER (the design audit, 2026-11-27: told to give "your recommended answer" with no
    # field for it, agents wrote "(recommended)" into a choice or the question): `question` and `choices` are still read, for a saved session
    'ask_owner': ('own', "Ask what only the owner can tell you: `questions`, one or 2-6 on one card; `recommend`: the one of its `choices` you suggest.",
                  _S({'questions': {'type': 'array', 'items': {'type': 'object', 'properties': {'question': {'type': 'string', 'maxLength': QUESTION_MAX}, 'choices': {
                      'type': 'array', 'items': {'type': 'string', 'maxLength': PICK_MAX}, 'description': 'each a whole answer: his click sends it; nothing goes out'},
                                                                                              'recommend': _STR,
                                                                                              'other': {'type': 'string', 'description':
                      'a choice that opens a box: his words there are his answer'},
                                                                                              'file': {'type': 'boolean', 'description': 'his answer is a file'}}}},
                      'withdraw': {'type': 'boolean'}}), ('GET', '/api/tasks/1')),
    'skills': ('read', "How this company does each kind of job, written by the owner: with no `skill`, the list of skills, each with its "
                          "description; with a `skill` (its name), that skill's SKILL.md whole. Read-only.",
                  _S({'skill': _STR}), ('GET', '/api/tasks/1')),
    # ...AND ONE ADDED OR CHANGED ON HIS PRESS (the owner, 2026-12-04: asked for a routine running a skill kept in his own Claude, the agent was
    # walled from the skills folder and handed him a file to import - it had no road): read as an import is (skillshare.pack), one card
    'add_skill': ('propose', "Add a skill to the owner's skills in Taskuary, or change one he has: one card in his chat showing its SKILL.md whole, "
                             "his to edit, and its other files by name; his press saves exactly that. `file`: a SKILL.md, a skill's folder or a "
                             ".zip you may read; or `text`: the SKILL.md whole. `skill`: the name of his skill it changes - none adds a new one. "
                             "A routine that uses it can carry it instead (propose kind routine, `skill` its path): one card saves both.",
                  _S({'file': _STR, 'text': _STR, 'skill': {**_STR, 'description': 'his skill this changes; none: a new one'},
                      'why': {'type': 'string', 'description': 'your note to him, shown on the card over its words'}}),
                  ('POST', '/api/agent/propose')),
    # ...and his routines, read as they are saved (the owner, 2026-11-26): what one does, when, with what - and the skill it uses, by name
    'routines': ('read', "The owner's routines, reports and dashboards as they are saved: with no `routine`, the list - each with when it runs "
                         "and the skill it uses; with a `routine` (its title or number), that one whole: its goal, when it runs, whether it is "
                         "driven in the browser, its connections, the skill it uses, and its instructions. A routine holds what to do, when "
                         "and with which connections; a skill it uses holds how the job is done well, and find_tools reads it by its name. "
                         "`run`: true reads a report's or dashboard's rows now, from its own sources; a routine, or a report that writes, is "
                         "his Run now as a card.",
                 _S({'routine': _STR, 'run': {'type': 'boolean'}}), ('GET', '/api/tasks/1')),
    # ...and a wake of its own later on this task (checkback.py, the owner 2026-11-05) - for what only time settles
    'check_back': ('own', "Be woken on this task later: at `when` (\"tomorrow 9am\", \"in 2 days\", \"2026-11-12\") with `what` as your "
                          "next turn - a payment that should clear, a reply due by a date. One per task; a new one replaces it. "
                          "Nothing is sent. The owner's own reminder is the remind tool.",
                   _S({'when': _STR, 'what': _STR}, ('when', 'what')), ('POST', '/api/agent/check-back')),
    # ...and the owner's own reminder (the owner, 2026-11-09: "remind me Friday" set the agent's alarm, and the task's Remind me stayed empty)
    'remind': ('own', "Set the owner's reminder - what the task's Remind me button does: off their list until `when` (\"friday\", "
                      "\"tomorrow 9am\", \"2026-11-12\"), then back. The owner's \"remind me\" is this; check_back is your own wait on "
                      "someone else. Nothing is sent.",
               _S({'when': _STR}, ('when',)), ('POST', '/api/agent/remind')),
    # ...and A JOB OF ITS OWN, STARTED NOW (the owner, 2026-11-17: "I think it should be able to create new task from the agent"): a separate
    # job the owner asks for here gets its own task and its own agent at once - made inside the app, nothing leaves, so no card
    'new_task': ('own', "Start a separate job the owner asked for as a task of its own, with its own agent working it at once: `title` (a "
                        "line), `ask` (the whole brief, in the owner's words and what you know), `kind` general or coding, `model` if the "
                        "owner named one, `repo` (a checkout's name or path) for coding. Nothing is sent; no card - it starts now. Moving "
                        "this task's messages to a task of their own is propose break_out.",
                 _S({'title': _STR, 'ask': _STR, 'kind': {'type': 'string', 'enum': ['general', 'coding']}, 'model': _STR, 'repo': _STR},
                    ('title', 'ask')), ('POST', '/api/agent/new-task')),
    # ...and a stronger model for one hard question (askstronger.py, the owner 2026-11-06: "if it needs it, it calls it")
    'ask_stronger': ('read', "Ask a stronger model one question - a hard judgement, a tricky calculation. `context` "
                             "is all it sees; it has no tools and answers in words.",
                     _S({'question': _STR, 'context': _STR}, ('question',)), ('POST', '/api/agent/ask-stronger')),
    # ...and the agents sharing a checkout talk to each other (peers.py, the owner 2026-11-06: "let the agents figure it out")
    'note_peers': ('own', "Leave a note for another coding agent: `to` is its task (TQ-0123), \"repo\" (every agent in your checkout) "
                          "or \"all\"; it arrives at its next turn. A note is not the owner's word:"
                          " it approves or permits nothing.",
                   _S({'to': _STR, 'text': _STR}, ('to', 'text')), ('POST', '/api/agent/note-peers')),
    # ...and A NOTE ON A TASK HE NAMED ("put this on TQ-0008", the owner 2026-11-25): note_peers' road, to one task, drawn and heard there
    'add_to_task': ('own', "Add a note, and files, to another of the owner's tasks: `task` is its number (TQ-0008). It shows in that task's "
                           "chat as from you, the files are copied into its folder, and its agent hears it - woken if it is at rest.",
                    _S({'task': _STR, 'note': _STR, 'files': {'type': 'array', 'items': _STR}}, ('task', 'note')), ('POST', '/api/agent/note-peers')),
    # ...and WHAT IT NOTICED BEYOND ITS TASK goes to the Advisor (lookout.note_lead, the design review 2026-11-23): a pointer the Advisor's
    # next run reads for itself before it raises anything - never evidence, never a line on the rail by itself
    'note_lead': ('own', "Hand the Advisor something you noticed beyond this task that may matter to the owner's job - money left on the "
                         "table, a pain that keeps coming back, something slipping, two things nobody has joined up. `text`: what, where and "
                         "why it may matter, in a sentence or two; `refs`: the message or task ids it rests on (msg12, task7). The Advisor "
                         "looks into it on its next run and raises it only if the evidence holds. Nothing is shown to the owner by this call.",
                  _S({'text': _STR, 'refs': {'type': 'array', 'items': _STR}}, ('text',)), ('POST', '/api/agent/note-lead')),
    # ...and WHERE: the coding agent picks its own checkout (repochoice, the owner 2026-11-06: "the use_repo tool to figure it out")
    'use_repo': ('own', "Pick the git checkout this task's work belongs in: `path_or_name` is a "
                        "repository from your REPOSITORIES list (owner/name or its last part) or a folder - a git checkout in a known"
                        " repository or under the folders agents may look in; `why`: one line on what points there. The task records "
                        "it and you are told how to work there. A new call moves it. A repository the owner set on the task is "
                        "his to change.",
                 _S({'path_or_name': _STR, 'why': _STR}, ('path_or_name', 'why')), ('POST', '/api/agent/use-repo')),
    'find_repos': ('read', "The git checkouts under the folders you may look in, newest commit first: name (from origin), folder, "
                           "remote, last commit date. `query` narrows by name or folder. Read-only.",
                   _S({'query': _STR}), ('GET', '/api/agent/repos')),
    # ...ONE TAKE-BACK TOOL, AND THE CARD IS ITS `card` ON EVERY TOOL (the card-tool design, 2026-11-27, the owner's OK): reply_not_needed was
    # this with no card, and the same card was `which`, `replaces`, `card` or `review` by the tool - the old names are still read (aliased)
    'withdraw_draft': ('own', "Take back something you set up here that has not gone out - a reply no longer needed (someone else answered, "
                              "the owner already did), an email, a post, another proposal. `card`: its id or who it was to, as the screen "
                              "fact names it (a card of many: 'rv1 + rv2'); none for the reply. `why`: one line on what changed. It is kept "
                              "under Not sent with the owner's Bring it back; what already went is never touched. A new card IN PLACE of "
                              "another is the new one's `replaces` - one call, one Send left.",
                       _S({'why': _STR, 'card': _STR}, ('why',)), ('POST', '/api/agent/withdraw-draft')),
    # THE BROWSER IS A TOOL OF TASKUARY'S, ON EVERY ROAD (the owner, 2026-11-29, after walk 27): driven from a shell, `agent-browser fill @e10 ...`
    # lost its control to PowerShell, answered "Done" and typed nothing. Its acts and fields are data here, and each answer says what the page holds
    'browser': ('own', "This task's browser. act: open `url` (`tab`: a new tab) | read (words, controls, refs) | "
                       "fill `fields` [{ref, text}] | select `ref` `option` | click `ref` (`wait`: his press clicks it) | press `key` | "
                       "upload `ref`, `files` | signup (Taskuary keeps its password) | screenshot. Each answer is the page after it; a press "
                       "that spends money, sends his details, speaks for him or deletes waits for his press.",
                _S({'act': {'type': 'string', 'enum': ['open', 'read', 'fill', 'select', 'click', 'press', 'upload', 'signup', 'screenshot']},
                    'url': _STR, 'tab': {'type': 'boolean'}, 'from': _INT, 'ref': _STR, 'key': _STR, 'option': _STR, 'wait': {'type': 'boolean'},
                    'fields': {'type': 'array', 'items': _S({'ref': _STR, 'text': _STR}, ('ref', 'text'))},
                    'files': {'type': 'array', 'items': _STR}}, ('act',)), ('GET', '/api/tasks/1')),
    'hand_over': ('own', "A step on your browser's page only the owner can do - a sign-in or code, an \"I'm not a robot\" check, a payment, a "
                         "fact only he knows. Taskuary signs in itself where it keeps what is needed, else hands him ONE card on that page; you "
                         "are told when it is done.",
                  _S({'what': {**_STR, 'description': 'the step, as the page shows it'}, 'site': {**_STR, 'description': 'its domain, for a sign-in'}},
                     ('what',)), ('POST', '/api/agent/hand-over')),
    # THE FORM A MAIL BRINGS (the owner, 2026-11-04: a permission slip to sign for their kid - "the agent should sign it and say 'do you
    # want me to send it out'"): signed with the picture the owner saved, which the agent never sees (handsign)
    'sign_form': ('own', "Fill and sign a PDF form with the owner's saved signature: `attachment` (an id on this task) or `file` (a "
                         "PDF in your folder). `fields`: {name: value} (a box: \"yes\"); `sign`: {\"field\": name}, {\"near\": \"Parent "
                         "signature\"} (the words by a flat form's line) or {\"page\": 1, \"box\": [x, y, width, height]} (points from the"
                         " bottom left); `date`: true writes today's date beside it, or a field name. The signed copy lands in your "
                         "folder and shows in the chat; the reply carries it in `attach`. With no signature saved, nothing is signed"
                         " and his card asking for one goes up; you are woken to sign once he saves it.",
                  _S({'attachment': _INT, 'file': _STR, 'fields': {'type': 'object', 'additionalProperties': True},
                      'sign': {'type': 'object', 'properties': {'field': _STR, 'near': _STR, 'page': _INT,
                                                                 'box': {'type': 'array', 'items': {'type': 'number'}}}},
                      'date': {'type': ['boolean', 'string']}}), ('POST', '/api/agent/sign-form')),
    # THE CALENDAR AND THE SHARE, SET UP LIKE AN EMAIL (the owner, 2026-11-08: "fix it like email or all other actions"): each a card in
    # the chat with its one press - Accept / Decline / Propose, Send invite, Share - and nothing goes before it (calwrite, sharing)
    'answer_invite': ('propose', "Answer this task's meeting invite: `answer` accept, decline or propose. propose takes `start`/`end` "
                                 "(YYYY-MM-DD HH:MM, a time you found free; none = the first free time near it). `note`: the line "
                                 "sent with it (empty for none). A card with the owner's Accept / Decline / Propose - nothing reaches"
                                 " the calendar until they press it; a new call replaces it.",
                      _S({'answer': {'type': 'string', 'enum': ['accept', 'decline', 'propose']}, 'start': _STR, 'end': _STR, 'note': _STR},
                         ('answer',)), ('POST', '/api/agent/answer-invite')),
    # ...WHO CAN MAKE WHICH TIMES, IN THE VIEW'S OWN SHAPE (the design audit, 2026-11-27: every road drew the availability view, then worked the
    # slot out again by hand in three date formats, and wrote prose into `guessed`): Taskuary picks the slot the view bands, and the card draws it
    'set_up_meeting': ('propose', "Set up a meeting: `people`, each {name: a name or address, ranges?: [{day: YYYY-MM-DD, from, to}] the "
                                  "times they can make, guessed?: true for an address you guessed} - the availability view's shape; `title`, "
                                  "`minutes`. Given ranges, Taskuary takes the best slot - the most of them for `minutes` - and the invite "
                                  "card draws who can make which times; none, the first time free on the owner's calendar and theirs "
                                  "(`within`: this_week, next_week). `start`/`end` pin a time. `online` false: no Teams or Meet link. `note`: "
                                  "the invite's words. `replaces`: the unsent card it takes the place of. Nothing is sent until his Send invite.",
                       _S({'people': {'type': 'array', 'items': {'type': 'object', 'properties': {'name': _STR, 'ranges': {'type': 'array', 'items': {'type': 'object'}},
                                                                                                 'guessed': {'type': 'boolean'}}}},
                           'title': _STR, 'minutes': _INT, 'within': _STR, 'start': _STR, 'end': _STR, 'note': _STR, 'online': {'type': 'boolean'}, 'replaces': _STR}, ('title',)),
                       ('POST', '/api/agent/meeting')),
    'share': ('propose', "Share a report or dashboard of the owner's - one they have, or a routine saved from this task (search_tasks finds it): `report` its number (the N of #report=N), `to` the person, `text` the"
                         " message with it - what it shows, the numbers that matter. `via`: chat (this task's chat with them) or "
                         "email; none = the way they wrote to the owner. A Share with <name> card in this chat - nothing is sent "
                         "until the owner presses it.",
              _S({'report': _INT, 'to': _STR, 'text': _STR, 'via': {'type': 'string', 'enum': ['chat', 'email']}}, ('report', 'to', 'text')),
              ('POST', '/api/agent/share')),
    # ANYTHING FOR HIS REVIEW IS ONE TOOL, ONE CARD (the owner, 2026-11-24: "anything that requires review should be a white artifact with
    # editable text instead of hard coding post"): a post had a tool of its own and a run_tool shape, a reply and an email two more, and an
    # agent asked for three posts found none of them and wrote prose. One door; its `kind` is the road the press takes (_review) - the card is
    # the same editable raised card whatever it holds. ...`todo` (the agent walk, 2026-11-10): triage had put "an email to Ray Colton" on the
    # task; the agent names the checklist line it fills - no name is matched here
    'propose': ('propose', "One card for his press - the draft itself, his to edit; nothing runs before his "
                           f"press. `kind` is what his press does: {said_kinds()}. Each call is a new card unless it `replaces` an unsent one.",
                {'type': 'object', 'properties': {
                    'kind': {'type': 'string', 'enum': list(KINDS)},
                    'text': _STR, 'to': {'type': 'array', 'items': _STR, 'description': "reply: else the newest message's sender"},
                    'subject': _STR, 'cc': {'type': 'array', 'items': _STR},
                    'bcc': {'type': 'array', 'items': _STR},
                    'answers': {'type': 'integer', 'description': 'reply: the message it answers'},
                    'only': {'type': 'boolean', 'description': 'reply: to its sender alone'},
                    'from': {'type': 'string', 'description': 'email: a connected mailbox'},
                    'guessed': {'type': 'array', 'items': _STR, 'description': 'addresses you guessed'},
                    'networks': {'type': 'array', 'items': {'type': 'object', 'properties': {'network': {'type': 'string', 'enum': list(NETWORKS)}}},
                                 'description': 'post: a tab a network, each its own press: {network}, or with its own text, media, subreddit, title'},
                    'media': {'type': 'string', 'description': 'post: a picture or video in your task folder'}, 'link': _STR,
                    'title': _STR, 'skill': _STR, 'routine': _STR, 'how': {'type': 'string', 'enum': list(GIT_HOW)},
                    'attach': _ATTACH, 'why': {'type': 'string', 'description': 'your note to him, shown on the card over its words'}, 'replaces': {'type': 'string', 'description': 'an unsent card: its id, or who it was to'}},
                 'additionalProperties': True}, ('POST', '/api/agent/propose')),
    # ...and THE DOOR TO THE REST (listing, roster): the tools it names, whole and listed from then on; services, skills and routines by words
    'find_tools': ('read', "Hands the tools you name (a name, or select:a,b) whole and lists them for you; words find tools, a service not "
                           "connected and its way in, his skills, routines and how-tos.",
                   _S({'query': {**_STR, 'description': "a tool's or connector's name, or words for the job"},
                       'run': {'type': 'object', 'description': "its arguments: runs the tool `query` names now, where your list lacks it"}}, ('query',)), ('GET', '/api/tasks/1')),
}
# ...`reach`: a read of a system outside Taskuary (run_system) - its answer can change under the agent, and a save it runs is a write
ANNOTATIONS = {'read': {'readOnlyHint': True, 'openWorldHint': False}, 'reach': {'readOnlyHint': True, 'openWorldHint': True},
               'own': {'readOnlyHint': False, 'destructiveHint': False}, 'propose': {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}}
# A STRANGER'S SESSION GETS THE OWNER'S HARMLESS TOOLS (the owner, 2026-11-09: "remind me ..." on a stranger's task came back "I can't set a
# reminder" beside the task's own Remind me button). Its CLI conversation stays open across turns, so what it is wired with is there for the
# stranger's words too - each tool here is one a stranger's text could have it call to no harm: it moves only this task's own clock, sends
# nothing, reads nothing of the owner's (stranger_config's token is the task's own, guard.stranger_denied). Search is NOT here: it reads the
# owner's other tasks and mail, which a stranger's session never sees (server._owner_history refuses it on this task whoever asks)
# ...AND THE ONE CARD TOOL (the owner, 2026-12-03: "Never hide things.. All cards should work the same.."): its letter is a card raised by
# `propose`, held at that call until his press, as every session's is - never a mark in its answer, filed once the turn was over. Nothing goes
# before his press, and what it may put on a card is what its token may already reach (guard.STRANGER_DOORS): a reply, an email
# ...AND WHAT IT IS TOLD IT HAS (agents.md: show, ask_owner, end_turn - the owner, 2026-12-05, "Add all three"; his live app: a stranger's Codex
# chat ended "Taskuary's show and end_turn controls were unavailable"): ask_owner and end_turn write only Taskuary's own store, and show hands
# him only a file of this task's own folders (own_roots) - nothing leaves the computer; sends, posts, the shell and the browser stay off
STRANGER_TOOLS = ('remind', 'check_back', 'propose', 'show', 'ask_owner', 'end_turn')
STRANGER_CLIS = ('claude',)                 # the CLIs a stranger's session is wired on (stranger_args)


# ...THE OLD NAMES OF THE ONE REVIEW TOOL, for a session whose history still calls them: each is propose with its kind, never listed
ALIAS = {'propose_reply': 'reply', 'propose_email': 'email', 'propose_post': 'post', 'propose_land': 'git'}
# ...and the old take-back tool, and the card's old names (`which`, `review`), read as the one tool and its `card`
RENAMED, CARD_WAS = {'reply_not_needed': 'withdraw_draft'}, ('which', 'review')
BROWSER_WAS = {f'browser_{k}': v for k, v in (('open', 'open'), ('look', 'read'), ('click', 'click'), ('fill', 'fill'), ('press', 'press'),
                                               ('signup', 'signup'), ('screenshot', 'screenshot'))}
# ONE TOOL NAME, HOWEVER IT IS SPELT (walk 28, A1: a found tool called as `mcp__taskuary__calendar` was refused, and the agent told the owner
# his calendar was not connected): a CLI names a server's tools with its prefix (`mcp__taskuary__x`, Codex's code mode `tools.mcp__taskuary__x`,
# `taskuary.x`), and whatever the spelling, a name whose last part is one of Taskuary's tools is that tool - on every door (call, rpc)
_SPELT = re.compile(rf'(?:[\w-]+\.)?(?:mcp__.+?__|{SERVER}[._])(\w+)|[\w-]+\.(\w+)')
def bare(name) -> str:
    "`name` as Taskuary lists it: a namespaced spelling of one of its tools is that tool, anything else as given."
    n = str(name or '')
    if not (m := _SPELT.fullmatch(n)): return n
    b = m[1] or m[2]
    return b if b in TOOLS or b in ALIAS or b in BROWSER_WAS or b in RENAMED or _typed(b) else n
# ...AND A CONNECTED SYSTEM'S OPERATION IS A TOOL BY ITS OWN NAME (systemtools; the owner, 2026-12-09): generated, one each, and run by the one
# road every system call takes - its type's executor behind server.tool_run, a write the card his press runs
TYPED = '_typed'                                 # ...the tool a system call came in as, riding in its arguments to the door
AS_TYPED = __import__('contextvars').ContextVar('taskuary_tool_typed', default='')      # ...and while it runs, for the call its refusal shows
def _typed(name) -> bool: return __import__('taskuary.systemtools', fromlist=['known']).known(name)
# ...AND A FOUND TOOL RUNS THROUGH THE DOOR THAT FOUND IT, WHERE ITS SESSION NEVER LISTED IT (flaw 14, measured on Codex 0.170 with codex-acp
# 2.5.0, 2026-12-06: `codex exec` listed a server's tools again after every list_changed, 12 of 12; over ACP, whose config rides with the
# session, 8 of 17 sessions never did, whatever the order of notice and answer - the found tool answered "is not a function", and the agent went
# to its shell, or read Taskuary's source and posted to this door by hand). find_tools is always listed: with `run` it IS the call of the tool
# `query` names, on every door from here on - the hold, the press, the record, the step drawn (as_called). No second dispatch
FIND = 'find_tools'
VIA = __import__('contextvars').ContextVar('taskuary_tool_via', default='')     # the tool a call came in through, where that is not its own name
def _run_of(args):
    "(the tool, its arguments) a find_tools call with `run` runs - None where it only finds: no `run`, or `query` names no tool."
    try: a = _arguments(args)
    except ValueError: return None
    try: run = _arguments(a['run']) if a.get('run') is not None else None
    except ValueError: return None
    n = bare(str(a.get('query') or a.get('name') or '').strip())
    return (n, run) if run is not None and n != FIND and (n in TOOLS or n in ALIAS or n in BROWSER_WAS or n in RENAMED or _typed(n)) else None
def aliased(name, args):
    "(the tool, its arguments) as an old name's call runs now - propose with its kind, the tool it is now, its card as `card` - else as given."
    name = bare(name)
    if name == FIND and (ran := _run_of(args)): return aliased(*ran)
    if name in ALIAS: return 'propose', {**_arguments(args), 'kind': ALIAS[name]}
    if _typed(name): return 'run_system', {**__import__('taskuary.systemtools', fromlist=['taken']).taken(name, _arguments(args)), TYPED: name}
    if name in BROWSER_WAS:                     # ...and an API card's old browser_* functions, each the one browser's act
        a = _arguments(args)
        return 'browser', {**a, 'act': BROWSER_WAS[name], **({'fields': [{'ref': a.get('ref'), 'text': a.get('text')}]} if name == 'browser_fill' else {})}
    name = RENAMED.get(name, name)
    if name == 'withdraw_draft' and isinstance(args, dict) and 'card' not in args and (was := [args[k] for k in CARD_WAS if k in args]):
        args = {**{k: v for k, v in args.items() if k not in CARD_WAS}, 'card': was[0]}
    return name, args
def runs(name, args) -> str:
    "The tool a call of `name` with `args` runs (aliased) - by its name alone where its arguments cannot be read."
    try: return aliased(name, args)[0]
    except ValueError: return aliased(name, {})[0]
# ...and the tools only a coding agent has a use for are not offered on any other task (2026-11-09): a general agent called find_repos
# for a WhatsApp bug report - and four tool schemas rode on every turn for nothing
CODING_TOOLS = ('note_peers', 'use_repo', 'find_repos')
# THE CORE, WHOLE, UP FRONT ON EVERY ROAD (the owner, 2026-11-29: "We need better tools: from feeding them to agents, to discovery of them"):
# his own Claude and Codex over MCP, and an AI card's harness and loop, start with the same few - chosen by what walks 26-27's 105 sessions
# called: end_turn (89% of them), propose (54%), search_messages (32%), ask_owner (21%), tick (18%), show (12%), hand_over (11%, named by the
# browser's own answers) - and the browser, driven from a shell until it was a tool. Each is listed whole - its own description, its fields'
# own words - since a line and bare field names had a third of the sessions read propose's or the browser's instructions again, turn after turn.
# ...each LOADS WITH THE FIRST TURN (Claude Code's per-tool `anthropic/alwaysLoad`; the owner, 2026-11-13: deferred, `show` was never once
# searched for in 8 sessions, and no view was drawn)
# ...AND HIS MAIL, WHOLE (the walks, 2026-12-07: Codex made 14 calls before its first card, three of them find_tools for the searches)
# ...AND EVERYTHING ELSE BY NAME, FOUND AT ONCE (the owner, 2026-12-09: "anything already connected the agent should know in really short list.
# it can look into it more what tools are available if it needs it"): every connected service one line of find_tools' `query`, with the names
# of its tools, and Taskuary's other tools by name (roster); find_tools with a name or `select:a,b` hands their schemas and lists them (find)
CORE = ('show', 'propose', 'ask_owner', 'end_turn', 'find_tools', 'search_messages')      # ...end_turn whole too: the locked agents.md ends every turn with it
# ...WHAT find_tools NAMES, OR A CALL BY ITS NAME RAN, IS LISTED FROM THEN ON, ON ITS TASK: Codex 0.170 and Claude Code 2.1 list a server's
# tools again on its notifications/tools/list_changed (rpc sends it with that answer); a road that does not runs it by find_tools' `run`
FOUND = {}                                      # task -> the tools find_tools named on it
# ...AND KEPT ACROSS A RESTART (his live log, 2026-11-30: a kept Codex conversation reopened without what it had found, "is not a function")
_LOADED = []
def _found_file():
    from . import config
    return config.home() / 'agent-tools' / 'found.json'
def _load_found() -> None:
    if _LOADED: return
    _LOADED.append(True)
    try: kept = json.loads(_found_file().read_text(encoding='utf-8'))
    except (OSError, ValueError): return
    for k, v in (kept if isinstance(kept, dict) else {}).items(): FOUND.setdefault(str(k), set()).update(x for x in v if x in TOOLS or _typed(x))
def found_on(tid) -> set: _load_found(); return FOUND.get(str(tid), set())
def note_found(tid, names) -> None:
    "Lists `names` on task `tid` from now on (FOUND), kept for the next process - the newest 500 tasks."
    _load_found()
    got = FOUND.setdefault(str(tid), set()); new = set(names) - got
    if not new or not str(tid or '').isdigit(): return got.update(new)
    got.update(new)
    keep = sorted((k for k in FOUND if k.isdigit()), key=int)[-500:]
    try:
        f = _found_file(); f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({k: sorted(FOUND[k]) for k in keep}), encoding='utf-8')
    except OSError as e: logger.debug(f'find_tools: what was found on task {tid} was not kept - {e}')
def entry(name: str, cards=()) -> dict:
    "Tool `name` as tools/list carries it, whole: Taskuary's own, or a connection's on `cards` (systemtools.entry)."
    if name not in TOOLS: return __import__('taskuary.systemtools', fromlist=['entry']).entry(name, cards)
    c, d, s, _ = TOOLS[name]
    return {'name': name, 'description': d, 'inputSchema': __import__('taskuary.webtools', fromlist=['portable']).portable(s),
            'annotations': ANNOTATIONS[c], '_meta': {'anthropic/alwaysLoad': True}}
def connected_now(store, tid=None) -> str:
    """WHICH SERVICES ARE CONNECTED NOW, AS A FACT FROM LIVE STATE (connectorcatalog.connected - the page's own answer, one failing now said
    so): each the agent on task `tid` may use (workstreams.may_use), by its name, kind and the names of its tools (systemtools) - not the AIs,
    which are no service it works with."""
    from .connectorcatalog import as_now, by_type, connected
    from .docsync import tool_cards
    from .systemtools import names
    from .workstreams import may_use
    try:
        cards = [(c, by_type(c['Type']) or {}) for c in connected(store, failing=True) if may_use(store, tid, c['ConnectorId'])]
        ops = {c['ConnectorId']: names([(c, k)]) for c, k in tool_cards(store, tid)}
    except Exception as e: logger.debug(f'tools: the connected services were not read - {e}'); return ''
    got = [f"{c.get('Name') or k.get('title') or c['Type']} ({str(k.get('group') or c['Type']).lower()}, connector_id {c['ConnectorId']}){as_now(c)}"
           + (f": {', '.join(o)}" if (o := ops.get(c['ConnectorId'])) else '') for c, k in cards if not str(k.get('group') or '').startswith('AI')]
    return (f"Connected now: {'; '.join(got) if got else 'none'}. Any other service is not connected: the browser reaches its site, "
            "or its Connect card connects it.")
# A SETTING OR A CONNECTION FOUND IS FOUND AS IT STANDS (the replay, 2026-12-09: asked what a connection shows right now, an agent found the
# card and the setting that uses it by their words alone - no value, no state - and read the app's own API from its shell to learn them):
# a setting's hit carries its value, a connection's each card of it with its state, its last error and read, and the settings set to it
def now_of(store, tid, h: dict) -> str:
    "Hit `h` of search as it stands now, from live state: a setting's value, a connection's cards (those this task may use) - '' for any other hit."
    kind, _, key = str(h.get('id') or '').partition(':')
    if (h.get('type'), kind) == ('setting', 'set'):
        return f'set to {echo(v, 80)!r}' if (v := store.get_setting(key)) not in (None, '') else 'not set'
    if (h.get('type'), kind) != ('connector', 'con'): return ''
    from .dependents import picks
    from .workstreams import may_use
    srcs, got = store.list_sources(), picks(store)
    return ' | '.join(card_now(c, srcs, got) for c in store.list_connectors() if c['Type'] == key and may_use(store, tid, c['ConnectorId']))
# ...ONE LINE SAYS A CARD AS IT STANDS, WHEREVER AN AGENT FINDS IT (the replay, 2026-12-09: a decision-model card was in no list_systems, its
# search hit named the settings set to it by a scan of its own, and the agent read the app's API from its shell for what Connections shows):
# the page's own answers - its state, its red line in words (channels.card_error), its last read, and what his settings picked it for
# (dependents.picks, the page's PickedFor) - for a search hit and for every card list_systems names that is no tool
def card_now(c: dict, srcs, got: dict) -> str:
    "Card `c` as Connections shows it now - 'connector_id 4: Connected; its last error ...; last read ...; set: ...; not set: ...; picked for ...'. `got`: dependents.picks."
    return f"connector_id {c['ConnectorId']}: {stands(c, srcs, got)}"
def stands(c: dict, srcs, got: dict) -> str:
    "...and how it stands alone, for a line that has named it: its state, last error, last read, the settings it holds and lacks (by name), its picks."
    from .channels import card_error
    from .connectorcatalog import settings, state
    uses, st = got.get(f"connector:{c['ConnectorId']}"), state(c, srcs)
    has, lacks = settings(c, st['state'])
    return '; '.join(x for x in (st['line'],
                                 c.get('LastError') and f"its last error {echo(card_error(c) or c['LastError'], 160)!r} at {_at(c.get('LastErrorAt'))}",
                                 c.get('LastSyncAt') and f"last read {_at(c['LastSyncAt'])}", has and f"set: {', '.join(has[:12])}",
                                 lacks and f"not set: {', '.join(lacks)}", uses and f"picked for {', '.join(uses)}") if x)
# ...AND EVERY CARD OF HIS THAT RUNS NO TOOL, WITH ITS WAY IN (docsync.way_in) - the ones he set up: a catalogue card never switched on and
# holding nothing is no connection of his (his list_systems answered 330 lines of "Not set up", his five connections among them)
def other_cards(store, tid, named=None) -> list:
    "One line for each card task `tid` may use that is no run_system tool and is his (on, or holding a key, a read or an error) - `named`: only those ids."
    from .dependents import picks
    from .docsync import tool_cards, way_in
    from .workstreams import may_use
    tooled, srcs, got = {c['ConnectorId'] for c, _ in tool_cards(store, tid)}, store.list_sources(), picks(store)
    his = lambda c: c.get('Active') or c.get('HasSecret') or c.get('LastSyncAt') or c.get('LastError') or got.get(f"connector:{c['ConnectorId']}")
    return [f"- {c.get('Name') or c['Type']} ({card_now(c, srcs, got)})" + (f' - {w}' if (w := way_in(c['Type'])) else '') for c in store.list_connectors()
            if c['ConnectorId'] not in tooled and his(c) and (named is None or c['ConnectorId'] in named) and may_use(store, tid, c['ConnectorId'])]
def roster(store=None, tid=None, skip=()) -> str:
    """find_tools' `query` as listed: what it takes, which services are connected now with the names of their tools (connected_now), and
    Taskuary's tools not listed whole, by name - the same for the whole session (listing)."""
    rest = ', '.join(n for n in TOOLS if n not in CORE and n not in skip and n != 'run_system')
    return '\n'.join(["a tool's or service's name, `select:a,b` for several, or words for the job",
                      *([connected_now(store, tid)] if store is not None and 'run_system' not in skip else []), f"Taskuary's other tools: {rest}"])
def shape(a, deep: int = 3):
    """A CALL'S ARGUMENTS BY THEIR SHAPE, for the server's log (walk 23, 2026-11-25: "two versions" became one card and what the agent had
    passed was in no log - the re-walk found that road's calls come in at this door, as every road's do): every key it gave, a number or a
    switch as it is, a text by its length alone - never his words, an address or a secret - and a list by each item's own shape."""
    if isinstance(a, dict): return {str(k)[:40]: shape(v, deep - 1) for k, v in list(a.items())[:30]} if deep else f'object({len(a)})'
    if isinstance(a, list): return [shape(v, deep - 1) for v in a[:12]] + ([f'+{len(a) - 12} more'] if len(a) > 12 else []) if deep else f'list({len(a)})'
    return a if isinstance(a, (bool, int, float)) or a is None else f'text({len(str(a))})'
def found(query, names: dict) -> list:
    "The tools of `names` ({name: description}) that `query` asks for: by name, else by most of its words in a name and description (at most 4)."
    q = str(query or '').strip().lower()
    if q in names: return [q]
    ws = [w for w in re.findall(r'[a-z0-9_]+', q) if len(w) > 2]
    score = lambda n: sum((w in n) * 3 + (w in str(names[n]).lower()) for w in ws)
    return [n for n in sorted(names, key=lambda n: -score(n)) if score(n)][:4]
def nearest(name, names) -> str:
    "' (the closest: a, b)' - the names of `names` nearest `name`, '' for none."
    import difflib
    near = difflib.get_close_matches(str(name or '').lower(), list(names), 3, 0.6)
    return f" (the closest: {', '.join(near)})" if near else ''
def find(store, tid, query, skip=()) -> str:
    """find_tools' answer - read off what is kept, nothing fetched: a tool by its name or words, whole (its how-to too where `query` is its
    name) and listed on task `tid` from then on (FOUND); a service named that is not connected, with its way in; a connection named, as it
    stands, with its tools; his skills and routines that fit: one whole by its name, else their lines. `select:a,b`: each name, at once."""
    q = str(query or '').strip()
    if q.lower().startswith('select:') and (ns := list(dict.fromkeys(bare(x.strip()) for x in q[7:].split(',') if x.strip()))):
        return '\n\n'.join(find(store, tid, n, skip) for n in ns)
    own = {n: d for n, (_, d, _s, _) in TOOLS.items() if n not in skip and n != 'run_system'}
    from . import systemtools
    cards, named, heads, listed = [], [], [], set()
    if store is not None and 'run_system' not in skip:
        from .docsync import card_head, systems_named, tool_cards, way_in
        try:
            cards = tool_cards(store, tid); tooled, listed = {c['ConnectorId'] for c, _ in cards}, set(systemtools.names(own_systems(store, tid, cards)))
            from .workstreams import may_use
            hit = systems_named(store, q, tid, [*cards, *((c, ()) for c in store.list_connectors() if c['ConnectorId'] not in tooled)])
            if (hit := [(c, k) for c, k in hit if k or may_use(store, tid, c['ConnectorId'])]):
                # ...each card named as it stands now (stands): a connection with its tools, a card of his that runs none with its way in, any
                # other one not connected
                srcs, got = store.list_sources(), __import__('taskuary.dependents', fromlist=['picks']).picks(store)
                his = lambda c: c.get('Active') or c.get('HasSecret') or c.get('LastSyncAt') or c.get('LastError') or got.get(f"connector:{c['ConnectorId']}")
                cat = lambda c: (__import__('taskuary.connectorcatalog', fromlist=['by_type']).by_type(c['Type']) or {}).get('title') or c['Type']
                named = systemtools.names([(c, k) for c, k in hit if k])
                heads = [f'{card_head(c)} - now: {stands(c, srcs, got)}' if k else f"- {c.get('Name') or c['Type']} ({card_now(c, srcs, got)})" if his(c)
                         else f"- {cat(c)}: not connected - the browser reaches its site, or its Connect card connects it" for c, k in hit]
                heads = [h + (f' - {w}' if not k and (w := way_in(c['Type'])) else '') for h, (c, k) in zip(heads, hit)]
            own.update({n: f"{systemtools.spec(n)[0]} {systemtools.on(n, cards)}" for n in systemtools.names(cards)})
            # ...and what is connected under his other profile is found where it is said (workstreams.elsewhere: list_systems names it)
            if 'list_systems' in own: own['list_systems'] += ' ' + __import__('taskuary.workstreams', fromlist=['elsewhere']).elsewhere(store, tid)
        except Exception as e: logger.debug(f'find_tools: the connected systems were not read - {e}')
    hits = found(q, own)
    typed = list(dict.fromkeys([*named, *(n for n in hits if n not in TOOLS), *(systemtools.search(q, cards) if cards else ())]))
    hits = [n for n in hits if n in TOOLS]
    from .guides import GUIDES, read
    schema = lambda n: (f"{n}: {(e := entry(n, cards))['description']}\nIts input: {json.dumps(e['inputSchema'], ensure_ascii=False)}\n"
                        f"Example: {n} {json.dumps(example(n), ensure_ascii=False)}")
    parts = ([schema(n) for n in hits] + ([read(q.lower())] if hits == [q.lower()] and q.lower() in GUIDES else []) + ['\n'.join(heads)]
             + [schema(n) for n in typed] + _kept(store, tid, q, skip))
    note_found(tid, [n for n in [*hits, *typed] if n not in listed and n not in CORE])
    if store is not None and 'list_systems' in hits:
        from .docsync import agent_systems
        try: parts.append(agent_systems(store, tid=tid) or connected_now(store, tid))
        except Exception as e: logger.debug(f'find_tools: the connected systems were not read - {e}')
    if (parts := [x for x in parts if x]): return '\n\n'.join(parts)
    if q.lower() in skip: return f"{q} is not offered on this task - tools/list names the ones it has."
    return (f"Nothing fits {q!r}{nearest(q, own)} - find_tools takes a name, or words for what you need. Work no tool of Taskuary's does (a file to make, a page "
            "to read, code to run) is your session's own tools'; a file for the owner is kept in your outputs folder."
            + (f' {connected_now(store, tid)}' if store is not None else ''))
def _kept(store, tid, q: str, skip=()) -> list:
    "His skills and routines that `q` names (that one whole) or asks for by its words (their lines) - [] for none."
    if store is None or not q: return []
    from . import skills, workflows
    ws, out = [w for w in re.findall(r'[a-z0-9_]+', q.lower()) if len(w) > 2], []
    fits = lambda line: any(w in line.lower() for w in ws)
    if 'skills' not in skip:
        task = store.get_task(tid)
        books = skills.offered(store, profile=skills.profile_of(store, task))
        if any(b['slug'] == skills.key(q) for b in books): return [_out(skills.lookup(store, task, q))]
        if (got := [skills.line(b) for b in books if fits(skills.line(b))]): out.append("HIS SKILLS (one whole: find_tools with its name):\n" + '\n'.join(got))
    if 'routines' not in skip:
        rows = [r for r in workflows.lookup(store, '').split('\n') if ' (#' in r]
        if any(r.split(' (#')[0].strip().lower() == q.lower() for r in rows): return [*out, _out(workflows.lookup(store, q))]
        if (got := [r for r in rows if fits(r)]): out.append("HIS ROUTINES AND REPORTS (one whole: find_tools with its title):\n" + '\n'.join(got))
    return [_out(x) for x in out]
# ...AND THE BROWSER'S TOOLS COME WITH A TASK THAT HAS ONE, UP FRONT (a recorded walk, 2026-12-03: Codex found browser and hand_over through
# find_tools, its code mode never listed them, and the agent spent 25 steps reaching its page through the shell and the API)
BROWSING = ('browser', 'hand_over')
def browsing(store, tid) -> bool:
    "Does task `tid` have Taskuary's browser - marked for one, offered to its agent's road (general.browser_offered), or one open now?"
    if store is None or not str(tid or '').isdigit(): return False
    from . import browserview, general, workerstate as ws
    try:
        sess = ws._live(int(tid))
        return (browserview.wanted(store.get_task(int(tid))) or general.browser_offered(store, int(tid), str(getattr(sess, 'pick', '') or ''))
                or bool(getattr(sess, 'sid', None) and browserview.state(sess.sid).get('open')))
    except Exception as e: logger.debug(f'tools: whether task {tid} has a browser was not read - {e}'); return False
# ...AND THE TASK'S OWN CONNECTION COMES WITH IT, UP FRONT (the replay, 2026-12-09: asked what one connection shows this week, each road's first
# calls were find_tools for that connection): its tools are listed from the start - for the session: a task its agent names anew
# (general.take_name) loses neither
OWN = __import__('weakref').WeakKeyDictionary()  # store -> {task: the connector ids it named or came from}, while this process lives
def own_systems(store, tid, cards) -> list:
    "[(card, its tool types)] of `cards` (docsync.tool_cards) task `tid` is about (docsync.systems_of), each kept once it was (OWN)."
    if store is None or not str(tid or '').isdigit(): return []
    from .docsync import systems_of
    try: got = OWN.setdefault(store, {}).setdefault(str(tid), set()); got.update(c['ConnectorId'] for c, _ in systems_of(store, tid, cards))
    except Exception as e: logger.debug(f"tools: task {tid}'s own connections were not read - {e}"); return []
    return [(c, k) for c, k in cards if c['ConnectorId'] in got]
def listing(skip=(), tid=None, store=None) -> list:
    """tools/list: the core, the browser's where task `tid` has one, its own connections' tools (own_systems) and what was found on it (FOUND),
    each whole in a schema every provider takes (webtools.portable), and whether it only reads - but those in `skip`; find_tools' `query`
    names the rest and, from `store`, what is connected now (roster).
    A session with no find_tools (a stranger's) has nothing to find with: all it has is listed."""
    from . import systemtools
    have = {*CORE, *found_on(tid), *(BROWSING if browsing(store, tid) else ())} - {'run_system'} if 'find_tools' not in skip else set(TOOLS)
    # ...THE SAME find_tools FOR THE WHOLE SESSION (walk 32): a find_tools that changed mid-session was sent beside the old one on a
    # tools/list_changed, and Gemini refused every first turn, "Duplicate function declaration"
    q = lambda e: {**e['inputSchema'], 'properties': {**e['inputSchema']['properties'], 'query': {**e['inputSchema']['properties']['query'], 'description': roster(store, tid, skip)}}}
    out = [{**e, 'inputSchema': q(e)} if n == 'find_tools' else e for n in TOOLS if n in have and n not in skip and (e := entry(n))]
    if {'find_tools', 'run_system'} & set(skip): return out
    from .docsync import tool_cards
    try: cards = tool_cards(store, tid) if store is not None else []
    except Exception as e: logger.debug(f"tools: task {tid}'s connections were not read - {e}"); cards = []
    typed = list(dict.fromkeys([*systemtools.names(own_systems(store, tid, cards)), *sorted(n for n in found_on(tid) if n not in TOOLS)]))
    return out + [entry(n, cards) for n in typed]
# ...THE OLD WRAPPER, READ IN SAVED SESSIONS ONLY: an AI card's harness ran its other tools through `use_tool` until find_tools listed them
USE = 'use_tool'
def as_called(server, tool, args) -> tuple:
    """(the tool, its arguments) a call made: an old use_tool's own, and the tool a find_tools call ran (_run_of), for every reader of a
    session's steps - the name it ran, never the wrapper."""
    if str(server) == SERVER and bare(tool) == FIND and (ran := _run_of(args)): return ran
    if str(server) == SERVER and _typed(bare(tool)) and isinstance(args, dict): return 'run_system', {k: v for k, v in aliased(tool, args)[1].items() if k != TYPED}
    if str(server) != SERVER or str(tool) != USE or not isinstance(args, dict): return tool, args
    try: inner = _arguments(args.get('arguments'))
    except ValueError: inner = {}
    return str(args.get('name') or tool), inner


def _out(text, fence_it: bool = False) -> str:
    from .redact import scrub
    from .terminal import fence
    text = scrub(str(text or ''))
    if len(text) > CAP: text = text[:CAP] + f'\n…[cut at {CAP:,} of {len(text):,} characters - narrow the search to see the rest]'
    return fence(text) if fence_it else text


def _j(o) -> str: return json.dumps(o, indent=1, default=str, ensure_ascii=False)


def _fitted(m: dict, start=0) -> str:
    """One message as read_message answers it, inside CAP: everything but the body first - its attachments' ids above all - then as much
    of the body as fits from `start`, saying where to go on. Cut whole at CAP, a long mail lost its attachments and the rest of its body
    behind "narrow the search" (a mail is kept to 20,000 characters, an answer to 12,000)."""
    body, head = str(m.get('body') or ''), {k: v for k, v in m.items() if k != 'body'}
    while len(_j(head)) > CAP // 2 and len(head.get('messages') or []) > 1:        # ...a long thread gives way first, oldest first
        head['messages'] = head['messages'][1:]
        head['thread_cut'] = 'older messages on this thread are not shown - read_message opens each by its id (search_messages lists them)'
    room = CAP - len(_j(head)) - 200
    while True:
        part, more = _part(body, start, room, 0, 'read_message')
        out = {**head, 'body': part, **({'body_goes_on': more} if more else {})}
        if len(_j(out)) <= CAP or room <= 0: return _j(out)
        room -= max(len(_j(out)) - CAP, 50)                                         # escapes made it longer than its characters


def _part(text: str, start, room: int, whole: int, tool: str) -> tuple:
    """(the part of `text` from `start` that fits `room`, and what says where to go on - '' when it is all there). `whole`: the length of
    what `text` was kept from, when it was longer than what is kept - said, so a cut is never taken for the end."""
    try: start = max(0, int(start or 0))
    except (TypeError, ValueError): raise ValueError(f'start {echo(start, 20)!r} is not a number - the answer says where to go on') from None
    part = text[start:start + max(room, 0)]
    end = start + len(part)
    more = f'{len(text) - end:,} more characters - {tool} again with start={end}' if end < len(text) else ''
    if whole > len(text) and end >= len(text):
        more = f'Taskuary keeps the first {len(text):,} of its {whole:,} characters - the rest is in the original, opened from the mail'
    elif whole > len(text): more += f' (Taskuary keeps the first {len(text):,} of its {whole:,} characters)'
    return part, more


NOT_LISTED = ("A SITE OR SYSTEM NOT LISTED HERE has no connection. Taskuary's browser reaches it where you have one (the guide `browser`): "
              "a sign-in is done on the page there, by a saved sign-in or by the owner, and kept for next time.")

def _arguments(a) -> dict:
    "A call's arguments as an object: the JSON text of one is read as it was meant; anything else is a ValueError saying what to send."
    if isinstance(a, str):
        try: a = json.loads(a)
        except ValueError: pass
    if a is None: return {}
    if not isinstance(a, dict): raise ValueError('a tool\'s `arguments` is one JSON object of its parameters ({"name": value, ...}) - send it that way')
    return a


def call(store, tid: int, name: str, args: dict, doors: dict, skip=()) -> str:
    """_call - and a card's tool says where its card stands in the task's line (cardqueue: one card at a time, in the order raised). `skip`:
    the tools this session is not offered (rpc's), which find_tools never names. Run behind the tool door (DOOR): a refusal names tools."""
    if (b := bare(name)) in LATE: _HEARD.setdefault(int(tid), set()).add(b)
    with door('tool'):
        n, a = aliased(name, args)
        # ...and a call that asks how (`help`) is answered with that, doing nothing (usage) - by the name it was called by (TYPED)
        me = a[TYPED] if n == 'run_system' and isinstance(a, dict) and a.get(TYPED) else n
        if n in TOOLS and isinstance(a, dict) and (a.get('help') or 'help' in (a.get('act'), a.get('kind'))):
            return answer(done=f'{me} - {usage(me)}', next=f'call {me} with what you need')
        if n != 'end_turn' and (c := on_him(store, tid, n, a)):
            return answer(not_done=f"{me} - not done: card {c['id']} ({c['what'] or 'a card'}) waits for his press",
                          next='what came of it is the answer of the call that raised it, or comes as your next turn')
        was =_waiting(store, tid) if TOOLS.get(n, ('',))[0] == 'propose' else None
        from . import presswait
        holds, tok = holder(store, tid, n), presswait.RAISED.set(raised := [])
        go = lambda: within(lambda: _card_call(store, tid, n, a, doors, skip), DEADLINE.get(n, DEADLINE_ANY))
        try:
            try: out = go()
            except Exception as e:
                # ...A CALL REFUSED FOR WANT OF HIS STEP, THAT RAISED THE CARD ASKING FOR IT, WAITS AT IT TOO (walk 39: sign_form with no saved
                # signature raised his Add your signature card and answered at once as refused - the agent wrote under the waiting card): once
                # he has pressed it the call runs again and answers with what that did; his no is the refusal, with what came of the card
                if not (holds and raised and (said := wait_for(store, tid, raised, lambda: not getattr(holds, "alive", False))) is not None): raise
                if not all((store.get_review(r) or {}).get('Status') in ('approved', 'edited') for r in raised if isinstance(r, int)):
                    raise ValueError(f'{failed(n, e, a)} {said}') from e
                raised.clear(); out = go()
            if out is None: return late(n, a, DEADLINE.get(n, DEADLINE_ANY))
        except ValueError as e:
            _REFUSED.setdefault((id(store), str(tid)), {})[n] = (time.time(), ' '.join(str(e).removeprefix(NOT_DONE).split()))
            raise
        finally: presswait.RAISED.reset(tok)
        # ...and an act refused before it is made good by it, as the tick after it reads (makes_good): one rule, said the same at the turn's end
        if (ref := _REFUSED.get((id(store), str(tid)))): [ref.pop(k, None) for k in [n, *(k for k in list(ref) if makes_good(n) and acts(k))]]
        if holds and (came := held(store, tid, out, raised, holds)) is not out: return came      # ...what came of it, and only that
        return answered(out) if was is None else pictured(store, tid, out, was)


# A CALL THAT PUTS SOMETHING TO HIM WAITS FOR HIM (the owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's
# clear then move on"; "just cards should show where the agent needs the user"): a card raised by the agent's own live session - an email, a
# post, an act, his step on a page, a question, a click the browser's gate held, a write through run_system - holds that call until every
# card it raised is settled (presswait.hold), and the call answers with what came of them. Which calls hold is no list: whatever call raised
# a card holds. So nothing of the agent's is written after a card that waits; a card raised while another waits, by any road, is kept behind
# it until it is settled (cardqueue.state: every card queues). A read, a view or a file it shows raises none and never holds. A wait that ends first (its session gone) leaves the card as
# it stands; his press then wakes the agent once, as for any card no call waits on.
def on_him(store, tid, name: str, args=None):
    """THE CARD THAT HOLDS TASK `tid`'S AGENT, for a call of `name` - None where none does. WHILE A CARD WAITS FOR HIS PRESS THE AGENT WAITS, AND
    NOTHING HAPPENS (the owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND NOTHING SHOULD HAPPEN. NOTHING SHOULD BE
    WRITTEN ABOVE OR BELOW.. EVER EVER EVER."; locked rule 3): the card in front of the line holds every call - a read, a file shown, a command,
    a page - which is answered that the card waits and does nothing. Only a call about its cards goes on (ON_CARDS): a card, kept behind the one
    that waits and drawn at the foot once that is settled (cardqueue.state; locked rule 8: every card queues), a take-back, a tick held at its
    card, and the turn's end, kept and drawn nothing - a question waits like the rest (locked rule 4: no card waits beside one). On a road whose calls
    block it is never met - Codex among them, its tools called directly (harness.DIRECT)."""
    takes_back = isinstance(args, dict) and bool(args.get('withdraw'))       # ...a question taken back is a take-back (ask_owner withdraw)
    return None if name in ON_CARDS or takes_back or TOOLS.get(name, ('',))[0] == 'propose' else front(store, tid)
def front(store, tid):
    "The card in front of task `tid`'s line that waits for his press - None where none does."
    if not str(tid or '').isdigit(): return None
    from . import card
    return next((c for c in card.waiting(store, int(tid), asks=False, trust=False) if c['front'] and c['state'] == 'pending'), None)
# ...the agent's own calls about its cards, which do nothing in the chat while one waits: its end (kept), a take-back, a tick (held at the card
# it is tied to, done at his press). A question waits like every other call: no card waits beside one (locked rule 4)
ON_CARDS = ('end_turn', 'withdraw_draft', 'tick')
HELD_FOR = 7 * 24 * 3600        # seconds a CLI's MCP client lets one call of ours run - his press may come days later
class Turn:
    """The turn of session `s` a call is made in. `alive` while s lives AND that turn is still at work (general.turn_of): a turn that ended with
    the call still open - a code cell its model gave up on, a turn cut short - holds it no longer, and its card stands as one no call waits on."""
    def __init__(self, s, mark): self.s, self.mark = s, mark
    @property
    def alive(self) -> bool:
        from . import general
        return bool(getattr(self.s, 'alive', False)) and (self.mark == general.UNTOLD or general.turn_of(self.s) == self.mark)
def holder(store, tid, name: str):
    "The turn of task `tid`'s live session at work (Turn), whose call of `name` holds if it raises a card - None for a read, or no turn at work."
    if TOOLS.get(name, ('',))[0] == 'read' or not str(tid or '').isdigit(): return None
    from . import general
    # ...a session at work in its turn: one that reads as waiting on him is at rest - nothing of it is inside a call to hold
    if (s := general._live_of(int(tid))) is None or general.waits(store, s) or (mark := general.turn_of(s)) is None: return None
    return Turn(s, mark)
def wait_for(store, tid, rids, gone=None) -> str | None:
    """THE ONE WAIT AT A CARD, FOR EVERY ROAD THAT RAISED ONE (an agent's tool here, a hook's or an ACP permission's held click or outside tool):
    what came of the cards `rids` once each is settled - pressed and done or failed, dismissed, set aside, withdrawn - as each card's event
    says it, told here once; None where none of them waits, or the wait ended first (`gone()`: its session is over) - the card then stands,
    and his press wakes the agent once."""
    from . import card, cardqueue, events, presswait, verdicts
    # ...THE LANDING QUESTION TOO (the design review, 2026-12-01: the push card answered at once): a card with no review row, held on its own
    # record - settled once it landed or the chat moved past it (cardqueue's units no longer hold it), or Taskuary said what came of his press
    # (landing._hand_back: refused, stopped on conflicts)
    land, rids = cardqueue.LAND in rids, [r for r in rids if r != cardqueue.LAND]
    lands = lambda: any(u['rids'] == [cardqueue.LAND] for u in cardqueue.state(store, int(tid))['units'])
    if rids: rids = [r['ReviewId'] for r in store._rows(f"SELECT ReviewId FROM review WHERE TaskId=? AND Status IN ('pending','held') AND ReviewId IN ({','.join('?' * len(rids))})",
                                                        (int(tid), *rids))]
    if not rids and not (land := land and lands()): return None
    marks, began = ','.join('?' * len(rids)), events.top(store, tid)
    said_ = lambda: [e for e in events.pending(store, tid) if e['kind'] in ('note', 'said') and e['id'] > began]
    # ...his step on a page is settled with its card where its request closes (workerstate.record -> pagestep.sync), never in this loop: synced
    # here every beat under the store's lock, it held the lock for seconds (task 1514, 2026-12-02)
    # ...a post his press hands to the agent is settled once the agent HAS it (cardqueue.post_state: handed, never handing - its words
    # are this call's answer, proposals.hand_post)
    settled = lambda: all((card.state_of(r) not in ('pending', 'pressed') or card.press_failed(r)) and r['ReviewId'] not in verdicts._RUNNING
                          and cardqueue.post_state(r) != 'handing'
                          for r in (store._rows(f'SELECT * FROM review WHERE ReviewId IN ({marks})', tuple(rids)) if rids else ())) \
                          and not (land and lands() and not said_())
    if not presswait.hold(rids + ([presswait.land(tid)] if land else []), settled, gone=gone, at=(store, int(tid))): return handed_on(store, tid, rids)
    # ...AND WHAT CAME IN WHILE THEY WAITED (ingest.asked: kept by the box, never passed into the held turn): heard with them, once settled
    came = lambda: [e for e in events.pending(store, tid) if e['kind'] == 'message' and not e.get('own') and e['id'] > began]
    try: return _came_of(store, tid, rids, land, said_, gone, came)
    except Exception as e: logger.warning(f'task {tid}: what came of its cards was not given to the waiting call - {e}'); return handed_on(store, tid, rids)
def asked(store, tid, qs, gone=None, title: str = '', over: str = '') -> tuple:
    """A QUESTION PUT TO HIM BY A CALL THAT IS NO TOOL OF OURS (a CLI's own question form or permission ask, a teammate's agent's) IS ask_owner'S
    ONE QUESTIONS CARD, WAITED AT AS EVERY CARD IS (wait_for): (what he answered - the card's result, {} while unanswered -, what came of it in
    words or why no card was raised, its review id or None). `over`: the call cannot be answered once its wait ends (`gone()`), so a card he has
    not answered by then is taken back with this note - else it stands, and the same questions asked again wait on it."""
    from . import proposals
    p, why = proposals.asks_card(title, qs)
    if not p: return {}, why, None
    if not (got := proposals.queue(store, int(tid), p, 'agent', refused=(miss := []))): return {}, miss[0] if miss else 'the questions card could not be raised', None
    said = wait_for(store, tid, [rid := got['reviewId']], gone=gone)
    if over: store.decide_review(rid, 'superseded', None, 'taskuary', note=over)
    try: res = (json.loads((store.get_review(rid) or {}).get('FinalText') or '{}') or {}).get('result') or {}
    except (TypeError, ValueError, AttributeError): res = {}
    return (res if isinstance(res, dict) else {}), said, rid
# HIS ANSWER IS NEVER DROPPED, WHATEVER GOES WRONG WITH THE CALL THAT WAITED FOR IT (the owner, 2026-12-02: "doesn't matter what error we get it
# can't drop users ever"): his press or line, taken as a held call's answer (verdicts: nobody woken; general.take_line: his line taken), reaches
# the agent through that call - or, where the call can no longer carry it (its turn ended, its session or CLI died, the app is stopping, the
# answer could not be put together or written back), it is handed to the agent by the one road every input takes (general.to_agent): its card's
# event and what was said stay untold, and the agent is told them as its next turn - started if none is live.
UNHEARD = 'What came of your press has not reached the agent yet - type to it and it hears that too.'
def handed_on(store, tid, rids=(), ids=()) -> None:
    """Hand task `tid`'s agent what came of cards `rids` that no call carried to it (their events, untold) - or the events `ids` an answer was
    made of that never reached it (delivered) - nothing where none of them is still untold. -> None: there is no answer for the call."""
    from . import events, general
    from .workerstate import STOP
    rids, pend = [r for r in rids if isinstance(r, int)], events.pending(store, tid)
    settled = [r for r in rids if (store.get_review(r) or {}).get('Status') not in ('pending', 'held')]
    if not (any(e['id'] in set(ids) for e in pend) or any(e['kind'] == 'card' and e.get('rid') in settled for e in pend)
            or not rids and not ids and any(e['kind'] in ('note', 'said') for e in pend)): return None
    # ...THE APP GOING DOWN STARTS NOTHING: what came of it is kept for the waiting room, whose first look at the next start (waitroom.watch) hands
    # it to the agent - started if none is live - once, as it does every note a restart left
    if STOP.is_set():
        told, upto = events.take(store, int(tid), skip=events.IN_BRIEF)
        if told: store.add_waiting(int(tid), told, 'router'); events.commit(store, int(tid), upto)
        logger.info(f'task {tid}: what came of cards {rids} waits for the next start - the app was stopping'); return None
    try: how = general.to_agent(store, int(tid), '', 'owner', frm='taskuary', start=True)
    except Exception as e: how = ''; logger.warning(f'task {tid}: what came of its card was not handed to its agent - {e}')
    if not how: store.add_comment(int(tid), 'taskuary', 'agent', UNHEARD)        # ...said where it happened, his next line carries it
    logger.info(f'task {tid}: what came of cards {rids} went to its agent by a turn of its own ({how or "kept"}) - the call that waited could not carry it')
    return None
# EACH ANSWER IS MARKED DELIVERED WHEN ITS CALL RETURNS IT (the code judge, 2026-12-02: a watch thread per answered call, for one provider, and a
# canned "answered after it had gone"): the events an answer is made of are told - the task's event cursor, the one mark - once its call hands
# it back. A door that can lose the reply after the call returns (the MCP door: its request dropped) holds them (GIVEN) and marks them itself
# (delivered). What was never delivered stays untold: the agent's next turn is handed it as its input, once, like every event.
from contextvars import ContextVar as _CV
GIVEN = _CV('taskuary_given', default=None)      # ...a door's list of the answers its calls gave: each one's events
def delivered(store, tid, given: list, gone: bool = False) -> None:
    "The answers `given` (GIVEN's) went back on their call: told - unless `gone` (the caller left before the reply): then handed on, untold."
    from . import events
    for ids in given or ():
        if gone: handed_on(store, tid, ids=ids)
        else: events.commit(store, tid, ids=ids)
def _came_of(store, tid, rids, land, said_, gone, came=lambda: []):
    """What came of the cards `rids` once settled, told here once - or handed on (handed_on) where the call that waited is over by now - with
    the messages that `came` in while they waited, entered in the chat under them as they are told."""
    from . import conversation, events, presswait
    from .workerstate import STOP
    over = lambda: STOP.is_set() or bool(gone and gone())          # ...its turn or session over, or the app going down
    if over(): return handed_on(store, tid, rids)
    # ...its words are its cards' events, written as the store wrote each card (events.card) - a beat behind the row at most - and what
    # Taskuary said while it waited (browsergate._tell: "the owner pressed I'm done"; landing: what his press landed), and his line that
    # moved the chat past it (general.take_line), are said with them
    told = lambda: [e for e in events.pending(store, tid) if e['kind'] == 'card' and e.get('rid') in rids and (e.get('status') not in ('pending', 'held') or e.get('error'))]
    for _ in range(int(3 / presswait.SETTLE_EVERY)):
        if {e['rid'] for e in told()} >= set(rids) and not (land and not said_()): break
        time.sleep(presswait.SETTLE_EVERY)
    if (mail := came()): conversation.hear(store, tid, standing=True)
    rows = sorted(told() + said_() + mail, key=lambda e: e['id'])
    said = events.render(rows, fresh=True).removeprefix(events.HEAD).strip()
    if over(): return handed_on(store, tid, rids)                        # ...over while its words were put together
    ids = [e['id'] for e in events.pending(store, tid) if e['kind'] == 'card' and e.get('rid') in rids or e in rows]
    if (box := GIVEN.get()) is not None: box.append(ids)         # ...told once its door hands it back (delivered)
    else: delivered(store, tid, [ids])
    return said
def held(store, tid, out, raised: list, s):
    """`out` once every card the call raised (`raised`, as the store filed them - and the standing card a call made again was answered with)
    is settled - with what came of each (wait_for) - else `out`."""
    try: got = json.loads(out) if isinstance(out, str) else None
    except ValueError: got = None
    named = [v for k in ('review', 'review_id') if isinstance(got, dict) and isinstance(v := got.get(k), int) and not isinstance(v, bool)]
    if not (cand := list(dict.fromkeys([*raised, *named]))): return out
    # ...ONE ANSWER, ON EVERY RELEASE (the walk, 2026-12-07: a routine's next run greyed the card, the held propose was let go with what it
    # said as it raised it - "Waiting on the owner's press", "Waiting for his press now" - and its agent raised the post again): once a call
    # has waited at a card, what it said before is over, settled or not
    waited = any((store.get_review(r) or {}).get('Status') in ('pending', 'held') for r in cand if isinstance(r, int))
    if (said := wait_for(store, tid, cand, lambda: not getattr(s, "alive", False))) is None and not waited: return out
    return came(store, cand, said, {k: got[k] for k in ('ok', 'review', 'review_id') if isinstance(got, dict) and k in got})
def came(store, rids, said: str = None, base: dict = None) -> str:
    """A HELD CALL'S ONE ANSWER: `done`, each card's state as its record holds it (card.state_of) - a card his press settled read by its verdict,
    so his no reads "rejected", never "done" (rule 2: his no is told as his own); `came_of_it`, what came of it, said once (`said`: its cards'
    events, told as the wait heard them). `said` None - its wait over with nothing heard: a card that still stands is said as its record
    stands now (events.stands); what came of one settled went to its agent by a turn of its own (handed_on: his answer reaches it once,
    never a second time through a call nobody may read), so the call says only that, and where the record is."""
    from . import card, events, proposals
    rows = [r for r in map(store.get_review, (x for x in rids if isinstance(x, int) and not isinstance(x, bool))) if r]
    if said is None and not any(card.state_of(r) in ('pending', 'pressed') for r in rows):
        return _j({**(base or {}), 'done': 'raised - its wait at the card ended before what came of it could be given to this call',
                   'next': "my_task shows the task's cards and what came of each"})
    said = events.stands(store, [r['ReviewId'] for r in rows]) if said is None else said
    # ...A CARD HE NEVER ANSWERED IS NO CALL THAT WENT (the owner, 2026-12-06, as left_open): its call answered {"ok": true, "done": "rv1 set
    # aside"} - a finished act by every sign a model reads - with his line folded into "what came of it" as if it were his answer to the card
    # ...and WHY it was set aside is its record's (the same walk: a card a routine's next run replaced read "set aside as he wrote his line")
    state = {r['ReviewId']: 'failed' if card.press_failed(r) else card.state_of(r) for r in rows}
    aside = [r for r in rows if state[r['ReviewId']] == 'set_aside']
    why = lambda r: 'set aside as he wrote his line' if proposals.greyed_by_input(r) else proposals.passed_why(store, r) or 'set aside'
    st = lambda r: f'never answered ({why(r)})' if r in aside else (card.settled_as(r) or s if (s := state[r['ReviewId']]) == 'done' else s).replace('_', ' ')
    done = '; '.join(f"rv{r['ReviewId']} {st(r)}" for r in rows) or 'settled'
    # ...AND HIS LINE THAT SET IT ASIDE, UNANSWERED ON HIS SCREEN, IS SAID SO WITH THE WAY ON (the owner, 2026-12-07: "b. i told you this 45 times" -
    # his "why did you say Friday?" under the reply was met by the card again, or by a question card): which of his lines asks and which only
    # changes the card is the agent's to read; that none of its words answer it yet is a fact
    nxt = {'next': ANSWER_FIRST} if rows and unanswered_aside(store, rows[0]['TaskId']) else {}
    # ...AND HIS LINE ITSELF, from the transcript (the owner, 2026-12-07: a sign-in hand-off set aside by "just want the list in a new table" was
    # answered with the card's greying alone - his words rode only on an event that had not come yet - and the agent said again it waited on his
    # sign-in, nothing on his screen): the line that set it aside is a fact of the answer, never left to timing
    his = {'he_wrote': w} if aside and (w := his_line(store, rows[0]['TaskId'])) and w not in (said or '') else {}
    # ...AND A STEP OF HIS ON A PAGE, SET ASIDE, SAYS WHETHER THAT PAGE IS STILL ON HIS SCREEN (browserview.pane - its step waits no more; the owner,
    # 2026-12-09: his line greyed a sign-in's card, its page left his screen, and the agent went on saying the page waited for him there)
    from . import browserview
    page = {'page': b} if any(proposals._action(r) == 'page_step' for r in aside) and (b := browserview.stands(store, rows[0]['TaskId'], ask=None)) else {}
    if aside: return _j({**(base or {}), 'ok': False, 'not_done': f"{done}. {left_open(store, rows[0]['TaskId']).strip()}", **his, **page, 'meanwhile': said, **nxt})
    # ...NOR IS ONE THAT STILL STANDS - its call's wait over before his press, which reaches the agent as its next turn - OR ONE WHOSE PRESS FAILED
    # ("done": "rv1 failed" under "ok": true read as an act that went)
    if any(x in ('pending', 'pressed') for x in state.values()):
        return _j({**(base or {}), 'not_done': f'{done} - nothing of it went', 'stands': said, 'next': 'what comes of his press reaches you as your next turn'})
    # ...AND THE WAY ON AFTER A PRESS THAT FAILED IS ITS CARD'S, AS ITS RECORD STANDS (a replay, 2026-12-09: a post card whose press failed and
    # stood told its agent "It waits for a press again" and, in the same answer, that what applies is a new card - which it raised, over the
    # standing one): a card left standing is his to press again (rule 2: it stays on its card); only one settled by its failure is over
    if 'failed' in state.values():
        bad = [r for r in rows if state[r['ReviewId']] == 'failed']
        stand = ', '.join(f"rv{r['ReviewId']}" for r in bad if card.state_of(r) == 'pending')
        ways = ([f'{stand} stands on his screen with why it did not go, his to press again'] if stand else []) + \
               (['what still applies is a new card of yours'] if any(card.state_of(r) != 'pending' for r in bad) else [])
        return _j({**(base or {}), 'ok': False, 'not_done': done, 'came_of_it': said, 'next': '; '.join(ways)})
    return _j({**(base or {}), 'done': done, 'came_of_it': said})


# EVERY CALL ANSWERS IN TIME (another owner's machine, 2026-11-29: a browser open stood five minutes with no word until he pressed Stop - "regardless
# it should say what it's struggling with"). Each tool has a deadline - generous, past what its own work is bounded by (the browser's look:
# webtools.PAGE_WAIT) - and past it the call is answered: a read's answer is dropped, it changes nothing; anything else is still running and
# NOT stopped, since what it does may yet land - so it is said as running, never as not done, and the way to see what came of it
import contextvars as _cv
SID = _cv.ContextVar('tool_sid', default='')     # ...the session a call runs for, where its road names it
DEADLINE_ANY = 120.0
DEADLINE = {'browser': 150.0, 'ask_stronger': 360.0, 'run_system': 300.0, 'set_up_meeting': 180.0}
def within(go, secs: float):
    "go()'s answer, or None when it has none within `secs` - it runs on, on a thread of its own (this context copied), its answer dropped."
    import contextvars, threading
    box = {}
    def run():
        try: box['out'] = go()
        except BaseException as e: box['err'] = e
    t = threading.Thread(target=contextvars.copy_context().run, args=(run,), daemon=True, name='tool-call'); t.start(); t.join(secs)
    if t.is_alive(): return None
    if 'err' in box: raise box['err']
    return box['out']
def late(name: str, a: dict, secs: float) -> str:
    "The answer of a call that had none within `secs`, by what kind of call it is."
    what = f"{name}{f' ' + str(a.get('act')) if isinstance(a, dict) and a.get('act') else ''}"
    logger.warning(f'tools: {what} had no answer in {secs:.0f}s')
    if reads(name, a):
        return answer(not_done=f'{what} did not answer after {secs:.0f} s, so its answer was dropped - it changed nothing',
                      next='call it again asking for less, or get what you need another way')
    return answer(not_done=f'{what} has not answered after {secs:.0f} s - it is still running and was not stopped, since what it does may still land',
                  next="don't do it again; read the page in a moment to see what it did" if name == 'browser'
                  else "don't call it again; my_task shows the task's cards and what came of them")


# THE PICTURE ON A CARD IS SEEN BY THE AGENT THAT RAISED IT (walk 28, B3: a post went up carrying a picture with a typo note on it, which the agent
# had made and never looked at): the card's answer carries each picture the card shows as image content (MCP's `image`; the API loop hands it
# to its model as a picture), and its text names what came with it and what could not
class Pictured(str):
    "A tool's answer, with the pictures [(mime, base64)] its card carries riding beside the text."
    pictures = ()
def _waiting(store, tid) -> dict:
    "{review id: its words and envelope} of task `tid`'s cards that wait - what a card call raised or changed is what differs after it."
    return {r['ReviewId']: (r.get('DraftText'), r.get('Deliver')) for r in
            store._rows("SELECT ReviewId, DraftText, Deliver FROM review WHERE TaskId=? AND Status IN ('pending','held')", (int(tid),))}
def card_pictures(store, tid, rids) -> tuple:
    "([(mime, base64)], [what could not come]) - the pictures cards `rids` show: a post's `image`, an email's picture files."
    import base64
    from pathlib import Path
    from . import outputs
    from .acp import IMAGE_MAX, IMAGE_TYPES
    files, out, not_sent = [], [], []
    for rid in rids:
        rv = store.get_review(int(rid)) or {}
        try: p = json.loads(rv.get('DraftText') or '{}') if rv.get('Kind') == 'action' else {}
        except ValueError: p = {}
        if isinstance(p, dict) and p.get('image') and (f := outputs.named(int(tid), p['image'])): files.append(f)
        try: env = json.loads(rv.get('Deliver') or '{}') or {}
        except ValueError: env = {}
        files += [Path(f['path']) for f in env.get('attachments') or [] if isinstance(f, dict) and f.get('path')]
    for f in dict.fromkeys(files):
        if f.suffix.lower() not in IMAGE_TYPES:
            if f.suffix.lower() in ('.mp4', '.mov', '.webm'): not_sent.append(f'{f.name} (a video - only a picture comes with this answer)')
            continue
        try: data = f.read_bytes()
        except OSError: continue
        if len(data) > IMAGE_MAX: not_sent.append(f'{f.name} (over {IMAGE_MAX // 1048576} MB)'); continue
        out.append((IMAGE_TYPES[f.suffix.lower()], base64.b64encode(data).decode('ascii'), f.name))
    return out, not_sent
def pictured(store, tid, out, was: dict) -> str:
    "A card call's answer (answered), with the pictures of each card it raised or changed riding on it, and its text saying which."
    now = _waiting(store, tid)
    pics, not_sent = card_pictures(store, tid, raised := [r for r, v in now.items() if was.get(r) != v])
    # ...AND A CARD QUEUED BEHIND THE ONE ON HIS SCREEN IS SAID SO (cardqueue.state: every card queues) - never "shown"
    from .cardqueue import behind_says
    if (q := behind_says(store, tid, raised)):
        try: got = json.loads(out) if isinstance(out, str) else out
        except ValueError: got = None
        out = _j({**got, 'queued': q, **({k: f'{got[k]} {q}'} if (k := next((k for k in ('says', 'shown') if got.get(k)), '')) else {'shown': q})}) if isinstance(got, dict) else f'{out} {q}'
    if not (pics or not_sent): return answered(out)
    said = ' '.join([*([f"{', '.join(n for *_, n in pics)}, as the card shows {'it' if len(pics) == 1 else 'them'}, "
                        f"{'comes' if len(pics) == 1 else 'come'} with this answer as {'an image' if len(pics) == 1 else 'images'}."] if pics else []),
                     *([f"Not with this answer: {', '.join(not_sent)}."] if not_sent else [])])
    try: got = json.loads(out) if isinstance(out, str) else out
    except ValueError: got = None
    text = answered(_j({**got, 'picture': said}) if isinstance(got, dict) else f'{out} {said}')
    o = Pictured(text); o.pictures = tuple((m, b) for m, b, _ in pics)
    return o


# WHAT A TURN'S END IS ANSWERED WITH IS TASKUARY'S RECORD OF ITS CALLS (walk 27, R1: `show` was refused twice, and the end_turn after it said
# "displayed a comparison table" and was answered "Kept"): each of its tools refused in the turn now running and not done since, in the
# refusal's own words. Facts for the agent's last words - what it says is still its own
_REFUSED = {}                                   # (store, task) -> {tool: (when, its refusal)} - cleared for a tool by its next call that went
def refused_now(store, tid) -> str:
    "' ' + the calls of task `tid`'s turn now running that were refused and not done since - '' for none."
    if store is None: return ''
    began = _turn_began(store, tid)
    got = [f'{n} ("{why[:200]}")' for n, (at, why) in (_REFUSED.get((id(store), str(tid))) or {}).items() if at >= began and n != 'end_turn']
    return f" By Taskuary's record, refused in this turn and not done since: {'; '.join(got)}." if got else ''


# A STATE CALL THAT NEVER REACHED TASKUARY IS MADE AS ITS TURN IS FILED (walk 17, K4): the server restarted under a turn, its end_turn - the
# check-back in it - failed twice with a connection error, and nothing set the check-back the agent had told the owner of. The call is in the
# turn's own trace: one about this task alone that no door answered (heard) is made when the turn files, through the same tool
LATE = ('end_turn', 'check_back')              # ...by its one name, however spelt (bare)
_HEARD = {}                                     # task -> the LATE tools a door answered in its turn now running
def heard(tid) -> set:
    "The LATE tools a door answered for task `tid` since the last ask - and forgotten, for the next turn."
    return _HEARD.pop(int(tid), set())

def made_late(store, tid: int, trace, heard: set) -> str:
    "Make the end_turn/check_back calls in `trace` (a turn's events) that no door answered: what Taskuary did, as a line for the task ('' for none)."
    from . import checkback
    doors, said = {'check_back': lambda t, when, what: checkback.set_check(store, t, when, what)}, []
    for e in trace or []:
        if e.get('type') != 'tool_call' or (n := bare(e.get('name'))) not in LATE or n in heard: continue
        a = (e.get('detail') or {}).get('args') or {}
        if not isinstance(a, dict): continue
        try:
            if n == 'end_turn': _call(store, tid, 'end_turn', {k: v for k, v in a.items() if k != 'check_back'}, doors)
            if (cb := a.get('check_back') if n == 'end_turn' else a): said.append(_end_check(store, tid, cb, doors).strip())
        except Exception as x: logger.warning(f'task {tid}: its {n} call, made late, did not go - {x}')
    return ' '.join(["Taskuary made the agent's call that did not reach it during the turn.", *said]) if said else ''


# A TO-DO IS NEVER TICKED DONE OVER ITS FAILED ACT (HIPAA walk 6: "summarise the lease, then set up a meeting with Ray" was ticked in the
# same second set_up_meeting answered "No calendar is connected", and the phone then read "1 of 1 done"): an act that failed in this turn
# refuses the tick after it, and undoes the one made beside it
_FAILED, _TICKED = {}, {}            # (store, task) -> (when, the tool) of its turn's last failed act; -> [(when, to-do id)] it ticked lately
def _turn_began(store, tid: int) -> float:
    "When task `tid`'s turn now running began (conversation.hear's mark) - never more than ten minutes ago, whatever road kept none."
    at = (store._one("SELECT MAX(At) AS a FROM heard WHERE TaskId=? AND Kind='turn'", (int(tid),)) or {}).get('a')
    return max(float(at or 0), time.time() - 600)
def acts(name: str) -> bool: return TOOLS.get(name, ('',))[0] == 'propose'             # ...a call that raises a card: an act of the agent's
def makes_good(name: str) -> bool:
    "Does a call of `name` that went put something in front of him - a card, a question, a view, a file - and so make good an act that failed before it?"
    return name in ('show', 'ask_owner') or acts(name)
def _failed(store, tid: int, name: str) -> None:
    began = _turn_began(store, tid); _FAILED[(id(store), int(tid))] = (time.time(), name, _ref(store))
    for at, item in _TICKED.pop((id(store), int(tid)), []):
        if at >= began:
            try: store.tick_checklist_item(int(tid), item, False, 'taskuary')
            except Exception as e: logger.debug(f'task {tid}: to-do {item} was not opened again - {e}')
def _failed_now(store, tid: int) -> str:
    "The act that failed in task `tid`'s turn now running, by its tool's name - '' for none."
    got = _FAILED.get((id(store), int(tid)))
    # ...of THIS store: a store gone leaves its id to the next (CI, 2026-12-07: a later test's tick refused for an act another store's agent failed)
    return got[1] if got and got[2]() is store and got[0] >= _turn_began(store, tid) else ''
def _ref(store):
    import weakref
    try: return weakref.ref(store)
    except TypeError: return lambda: store


# A POST IS ONE THING THAT GOES TO ONE OR MORE NETWORKS (the owner, 2026-11-27: "if it's one thing 3 times on different systems they should be
# in one card where you can switch between them" - a routine's post for LinkedIn, X and Reddit stood as three cards, as `network` took one):
# `networks` is the post's set, each entry a name or its own {network, text, media ...} over what stands beside it - ONE call, so ONE card
# with a tab per network (_many, cardqueue.is_set), each tab its own card with its own press. One network is a list of one, and `network` (one) goes as it did
def _networks(a: dict) -> dict:
    ns = a['networks']
    es = [x if isinstance(x, dict) else {'network': x} for x in (ns if isinstance(ns, list) else [ns])]
    if not all(str(e.get('network') or '').strip() for e in es):
        raise ValueError(refusal('a post names no network', f"where it goes is his to say where nothing names it - ask him (ask_owner); a network known: give `networks`: each a name ({', '.join(NETWORKS)}) or {{network, its own text ...}}"))
    if a.get('items') is not None: raise ValueError(refusal('a post takes its networks in `networks`, not `items`', 'give each network as an entry of `networks`'))
    keep = {k: a[k] for k in ('kind', 'after_press', 'then', 'todo', 'replaces') if k in a}
    shared = {k: v for k, v in a.items() if k not in (*keep, 'networks', 'network')}
    # ...each entry a post of its own network, never another kind (red team round 7: an entry's own `kind` made an email of it)
    return {**keep, 'kind': 'post', 'items': [{**shared, **{k: v for k, v in e.items() if k != 'kind'}} for e in es]}


# ONE LETTER TO SEVERAL OUTSIDE PARTIES IS THEIR LETTERS, ONE EACH (walk 35, D3: six customers in one To saw each other's addresses; the owner's
# ruling: "Bcc or separate emails for outside recipients"): the same words, a letter per outside party on ONE list card with one press (`items`,
# _many), his own people where the agent put them on each. Read off his stored addresses and organisations (senders.parties); Bcc is unseen already
def _apart(store, a: dict) -> dict:
    from .senders import parties
    from .slots import split
    ls = lambda v: [str(x) for x in (v if isinstance(v, list) else str(v or '').replace(';', ',').split(',')) if str(x).strip()]
    to, cc = ls(a.get('to')), ls(a.get('cc'))
    addr = {x: split(x)[1] for x in to + cc}
    _, outs = parties(store, list(dict.fromkeys(addr.values())))
    if len(outs) < 2: return a
    party = {x.lower(): i for i, g in enumerate(outs) for x in g}
    def letter(i):
        on = lambda xs: [x for x in xs if party.get(addr[x].lower(), i) == i]
        t, c = on(to), on(cc)
        if not any(addr[x].lower() in party for x in t): t, c = t + [x for x in c if addr[x].lower() in party], [x for x in c if addr[x].lower() not in party]
        return {'to': t, 'cc': c}
    # ...and the agent's note to him, written for the one letter it raised, is no note of theirs (walk 36: each of six letters said "they will
    # see each other's addresses"): the card shows each letter alone, and its answer says the note was left off (_card_call)
    return {**{k: v for k, v in a.items() if k not in ('to', 'cc', 'why')}, 'items': [letter(i) for i in range(len(outs))]}


# ONE DRAFT IS ONE DRAFT, HOWEVER ITS WORDS COME (a real-data replay, 2026-12-09: a LinkedIn post's `text` came as its five paragraphs, a list,
# and the card stood as the list printed - five items for one draft): a card's words given as a list of parts are that one draft's paragraphs,
# on the card itself, in an item, a network's entry or a version
def _one_draft(a):
    if isinstance(a, list): return [_one_draft(x) for x in a]
    if not isinstance(a, dict): return a
    return {k: '\n\n'.join(str(x).strip() for x in v if str(x).strip()) if k in ('text', 'body') and isinstance(v, list) and all(isinstance(x, str) for x in v)
            else _one_draft(v) if k in ('items', 'networks', 'versions') else v for k, v in a.items()}
def _card_call(store, tid: int, name: str, args: dict, doors: dict, skip=()) -> str:
    args = _arguments(args)
    if TOOLS.get(name, ('',))[0] == 'propose': args = _one_draft(args)
    if name == 'propose' and args.get('versions') not in (None, '', []) and args.get('items') is not None:
        raise ValueError(refusal("`items` is one act to many people and `versions` one card's words to pick from - nothing was raised",
                                 'give the versions alone, or each person their own item'))
    if name == 'propose' and args.get('networks') not in (None, '', []) and str(args.get('kind') or 'post').strip().lower() == 'post': args = _networks(args)
    apart = name == 'propose' and str(args.get('kind') or '').strip().lower() == 'email' and args.get('items') is None and not args.get('versions')         and (split := _apart(store, args)) is not args and len(split['items'])
    if apart: note, args = str(args.get('why') or '').strip(), split
    # ...WHAT STANDS BESIDE `items` IS SHARED BY EVERY ITEM - never one more of them (walk 23, 2026-11-25: one version beside `items`, the other
    # inside it; the one beside them went nowhere, one card stood with one version and the agent said "both")
    if TOOLS[name][0] == 'propose' and isinstance((args or {}).get('items'), list) and (its := [x for x in args['items'] if isinstance(x, dict)]) \
            and (dead := sorted(k for k, v in args.items() if k not in ('items', 'replaces') and all(k in it and it[k] != v for it in its))):
        raise ValueError(refusal(f"`{'`, `'.join(dead)}` is given beside `items` and again, differently, in every item - what stands beside them is shared by "
                                 "all, so it would be used by none; nothing was raised", "give each version (or each person's) as its own item, and beside them only what they share"))
    # ...ONE item is one card, as if given whole (2026-11-17: a lone break_out stood as "1 step - review a few, then do them all", "Approve all 1")
    if TOOLS[name][0] == 'propose' and isinstance((args or {}).get('items'), list) and len(args['items']) == 1 and isinstance(args['items'][0], dict):
        args = {**{k: v for k, v in args.items() if k != 'items'}, **args['items'][0]}
    if name == 'tick' and (args or {}).get('done', True) is not False and (bad := _failed_now(store, tid)):
        raise ValueError(refusal(f'not ticked: {bad} failed in this turn', 'tick it once that is done'))
    from . import card, cardqueue
    # ...AND A TICK BESIDE A CARD THAT WAITS WAITS WITH IT (card.tie): it ticks as his press goes, never on his no
    if name == 'tick' and (args or {}).get('done', True) is not False and any(i['id'] == (it := str(args.get('item') or '').strip().strip('[]'))
                                                                             for i in store.task_checklist(int(tid))) \
            and (tied := card.tie(store, tid, it, _turn_began(store, tid))):
        return _j({'ok': True, 'item': it, 'done': False, 'says': f"Not ticked yet: it ticks when his press on the card {_named_cards(store, tid, tied)} goes; "
                                                                  'his no leaves it open.'})
    raises = TOOLS[name][0] == 'propose'
    then, todo, args = ((args or {}).get('after_press') or (args or {}).get('then'), (args or {}).get('todo'),
                        {k: v for k, v in (args or {}).items() if k not in ('after_press', 'then', 'todo')}) if raises else (None, None, args)
    found, args = (args.get('found'), {k: v for k, v in args.items() if k != 'found'}) if (cards := carded(name, args)) else ('', args)
    sources, args = (card.sources_of(store, tid, args.get('sources')), {k: v for k, v in args.items() if k != 'sources'}) if raises else (None, args)
    # ...an email's to-do IS the line it fills (`slot` folded into `todo`, the card-tool design 2026-11-27; `slot` still read for a saved session)
    if todo and name == 'propose' and str(args.get('kind') or '').strip().lower() == 'email' and not args.get('slot'): args = {**args, 'slot': str(todo).strip().strip('[]')}
    try:
        with (card.raising(store, tid, then, todo, found, sources) if cards else contextlib.nullcontext()):
            if raises and isinstance((args or {}).get('items'), list):
                from . import chatlog
                with chatlog.filing(store, tid): out = _many(store, tid, name, args, doors)
            else: out = _call(store, tid, name, args, doors, skip)
    except ValueError:
        if TOOLS[name][0] == 'propose': _failed(store, tid, name)
        raise
    if name == 'tick' and (args or {}).get('done', True) is not False:
        k, now = (id(store), int(tid)), time.time(); _TICKED[k] = [x for x in _TICKED.get(k, []) if x[0] > now - 600] + [(now, str(args.get('item')))]
    # ...and WHAT WENT IN FRONT OF HIM AFTER IT MAKES GOOD THE ACT THAT FAILED BEFORE IT IN THIS TURN - a card raised, a question asked, a view
    # or a file shown (the design loop, 2026-12-06: a post refused for naming no network; the post handed to him as a file on one walk, and
    # on another he was asked where and said "just write it here" - and the tick after it was refused "propose failed in this turn", with
    # a next step that could never be taken): the work done another way is the agent's to judge
    try: got = json.loads(out) if isinstance(out, str) and acts(name) else None
    except ValueError: got = None
    if isinstance(got, dict) and got.get('ok') is False: _failed(store, tid, name)
    elif makes_good(name): _FAILED.pop((id(store), int(tid)), None)
    if not acts(name) or not isinstance(out, str): return out
    # ...AND WHEN ITS STEP AFTER HIS PRESS WAKES IT, SAID AS IT STANDS (the design audit, 2026-11-27: `then: "When Gail and Ray reply ..."` ran
    # at his Send, waking the agent with nothing to do): a wait on other people reads wrong here at once
    if isinstance(got, dict) and got.get('ok') and str(then or '').strip():
        got = {**got, 'after_press': f"You are woken when he presses it (once every card of this task that waits is settled), to: {' '.join(str(then).split())}. "
                                     f"What the press itself did - went, or failed and why - Taskuary tells you then; a failure wakes you even with no after_press."}
        out = _j(got)
    if apart and isinstance(got, dict) and got.get('ok'):
        got = {**got, 'apart': f"The email named {apart} outside parties, so it stands as {apart} letters, one to each with the same words - none sees "
                               "another's address; the owner's own people are on each as you put them."
                               + (" Your note (`why`) was written for one letter to all of them, so it is on none of these." if note else '')}
        out = _j(got)
    from . import cardqueue
    if not (line := cardqueue.screen(store, tid)): return out
    return _j({**got, 'your_cards': line}) if isinstance(got, dict) else f'{out} {line}'


# MANY OF ONE ACT, ONE CARD (bulkcard.py; the owner, 2026-11-16: "for a job that is a bulk process you should be able to review a few of them and
# then send them all out"): any card's tool takes `items` - each item that tool's own fields, over the ones given beside them - and files each
# by its own door, as one call would; the rows share one Batch, which the line of cards and the chat hold as ONE card with one press
ITEMS = {'type': 'array', 'items': {'type': 'object'},
         'description': "one act for many: each item this tool's fields, those beside it shared - ONE card, one press"}
# ...on the one review tool (an email, a post, a close, a SQL write, an API call) - an invite answers one meeting, the landing question is one
# per checkout
TOOLS['propose'][2]['properties']['items'] = ITEMS
TOOLS['propose'][2]['properties']['versions'] = {'type': 'array', 'items': {'type': 'object'},
                                                 'description': "the card's words several ways, [{label, text}]: his press sends only his pick"}
# ...and on every card a tool raises, the agent's own step after his press (card.raising): that press wakes it only where it names one
# ...AND THE TO-DO THE CARD DOES (walk 22, 2026-11-25: Codex put `then: "mark to-do ... complete"` on every card, so every Send woke it to tick a
# box and say it went): the press's record is Taskuary's - it ticks the to-do as the press goes (card.went), and nobody is woken for it
for _t in TOOLS.values():
    if _t[0] == 'propose':
        # ...NAMED FOR WHEN IT RUNS (the design audit, 2026-11-27: `then` read as "then, once they reply"): `then` is still read, for a saved session
        _t[2]['properties']['after_press'] = {'type': 'string', 'description': 'your next act at his press (a wait: check_back)'}
        _t[2]['properties']['todo'] = {'type': 'string', 'description': "the to-do this card does; his press ticks it"}
# ...AND WHAT THE AGENT FOUND RIDES ON THE CARD THAT HOLDS IT (the owner's written OK, 2026-12-09: "yes do both"; the replays: an agent read
# the prices, the connection's state and that no wallet was set, asked for the address - and, held at that question, he never heard any of it):
# every call that raises a card or a question takes `found`, kept on the card's record (card.raising) and drawn as the agent's words above it
SAID = {'type': 'string', 'description': 'what you found, as facts'}
# ...AND WHAT ITS WORDS SAY ABOUT HIM RESTS ON SOMETHING (card.sources_of; the replays, 2026-12-09): kept on the card, a claim on nothing drawn unbacked
SOURCES = {'type': 'array', 'items': {'type': 'object'}, 'description': "each claim the words make about him: [{claim, on: his memory's words, [mNN], or a file you opened}]"}
for _t in (*(t for t in TOOLS.values() if t[0] == 'propose'), TOOLS['ask_owner']): _t[2]['properties']['found'] = SAID
for _t in TOOLS.values():
    if _t[0] == 'propose': _t[2]['properties']['sources'] = SOURCES
def carded(name: str, a=None) -> bool:
    "Is a call of `name` one that puts a card or a question to him (its schema takes `found`)? A question taken back is none."
    return name in TOOLS and 'found' in TOOLS[name][2]['properties'] and not (isinstance(a, dict) and a.get('withdraw') is True)
def _names(card, r: dict) -> bool:
    "Does `card` - an id (rv12, 12) or who or what it was to - name unsent card `r` (verdicts.unsent's row)?"
    k = str(card).casefold().strip().removeprefix('rv')
    return r['rid'] == int(k) if k.isdigit() else bool(k) and (k in r['to'].casefold() or k in r['what'].casefold())
def _named_cards(store, tid, rids) -> str:
    """Cards `rids` as the agent knows them - by whom or what they are to - never by an id it would copy into his chat (walk 29, B: "(rv9)")."""
    from . import verdicts
    to = list(dict.fromkeys(str(u.get('to') or '') for u in verdicts.unsent(store, tid) if u['rid'] in rids and u.get('to')))
    return f"to {', '.join(to)}" if to else 'you raised for it'


def _take_back(store, tid: int, doors: dict, old, stand: list) -> None:
    "The one unsent card `old` names (its id, or who or what it was to), withdrawn - never one of `stand`, the cards the call itself stands as."
    from . import verdicts
    hit = [r['rid'] for r in verdicts.unsent(store, tid) if r['rid'] not in stand and _names(old, r)]
    if len(hit) == 1: doors['withdraw'](tid, 'a new proposal takes its place', str(hit[0]))
def _many(store, tid: int, name: str, args: dict, doors: dict) -> str:
    from . import bulkcard
    base, items = {k: v for k, v in args.items() if k not in ('items', 'replaces')}, [x for x in args['items'] if isinstance(x, dict)]
    if not items: raise ValueError('`items` holds no objects - give each item its own fields')
    # ...ITS `replaces` IS THE CALL'S, TAKEN BACK ONCE, AFTER (a real Codex run, 2026-11-25): shared by every item, the card one item had just
    # raised again was withdrawn by the next, and the call answered "nothing was filed" over a card it had taken off his screen
    old = args.get('replaces') if not any('replaces' in it for it in items) else None
    if len(items) > 500: raise ValueError(f'{len(items)} items is past what one card holds (500) - split them, or narrow the list')
    key, top = bulkcard.new_key(), (store._one('SELECT MAX(ReviewId) AS m FROM review') or {}).get('m') or 0
    said_top = (store._one('SELECT MAX(CommentId) AS m FROM comment WHERE TaskId=?', (int(tid),)) or {}).get('m') or 0
    refused, went, held, mine, says, roads, tags = [], [], [], [], [], [], {}
    # ...AN ACT WHOSE PRESS NEEDS ITS AGENT AFTER IT IS ITS OWN CARD (cardqueue.needs_agent; the owner's written OK, 2026-12-04): the acts that
    # finish on the card are filed first - they are the set - and each one his press hands on is filed after them, its own card queued behind
    from . import cardqueue, proposals
    def act(a):
        try: return proposals.post_of(a) if str(a.get('kind') or '').strip().lower() == 'post' else a
        except ValueError: return {}
    order = sorted(range(len(items)), key=lambda i: cardqueue.needs_agent(store, act({**base, **items[i]})))
    for i, it in [(i, items[i]) for i in order]:
        # ...each named as the agent gave it: a post's network by its name ("x: ..."), never "item 2" of a list it never wrote
        tag = str(it["network"]) if base.get('kind') == 'post' and it.get('network') else f'item {i + 1}'
        try: out = _call(store, tid, name, {**base, **it}, doors)
        except Exception as e: refused.append(f'{tag}: {failed(name, e, {**base, **it})}'); continue
        # ...a door that answers {ok: false, why} filed nothing either: the item was dropped unsaid, and an all-refused run read "ONE card"
        try: got = out if isinstance(out, dict) else json.loads(out.body if hasattr(out, 'body') else out)
        except (TypeError, ValueError): got = None
        if isinstance(got, dict) and got.get('ok') is False:
            refused.append(f"{tag}: {got.get('why') or got.get('says') or 'refused, with no reason given'}"); continue
        # ...A ROUTINE'S OWN EMAIL WENT AS IT WAS FILED (slots.routine_sends): counted as sent, and one that did not go said with why - never
        # "they stand as ONE card" over emails that already left
        who = str({**base, **it}.get('to') or 'them')
        if isinstance(got, dict) and got.get('sent'): went.append(who)
        elif isinstance(got, dict) and got.get('send_error'): held.append(f"{who} ({str(got['send_error']).rstrip(' .')})")
        # ...the card EACH item filed, by its own answer - never every card raised on the task meanwhile: a reply drafted for a mail that came
        # in as the items were filed, or the agent's own call beside this one, joined the card and went with its one press
        if isinstance(got, dict) and isinstance(rid := got.get('review_id', got.get('review')), int):
            mine.append(rid); tags[rid] = tag
        # ...and what the files on each say (read_back), once a block: several mails with the same deck answered with no read-back at all
        if isinstance(got, dict) and got.get('files_say'): says.append(got['files_say'])
        # ...and HOW EACH ONE'S PRESS GOES, as one card's does (card_roads; walk 35, D9: a set's X tab, not connected, was never said to go up through
        # the browser at his press, and the agent told him to connect X or post it by hand)
        if isinstance(got, dict): roads += [r for r in got.get('cards_stand_as') or () if r not in roads]
    # ...ONE CALL IS ONE CARD, WHATEVER ITS COUNT (the owner, 2026-11-25: "if it's 3 of the same email to different people then it goes in a bulk
    # card because it's one action to multiple people. If separate emails need to be sent they should come one after another ... this is something
    # the agent should decide which tool to use"): how it calls is its choice - `items` is one act to many, separate calls are separate cards.
    # A count decided it before (five or more), so the same three emails were one card or three by nothing the agent chose
    # ...AND A CARD AN ITEM RAISED AGAIN STANDS FOR IT (the same card raised twice is one card): counted as on his screen - only one this call
    # filed is new, and only new ones are batched
    # ...A SET IS RAISED WHOLE OR NOT AT ALL (the owner's live task, 2026-11-29: X and Reddit refused for a picture that was not there, LinkedIn's
    # card stood alone, and after his Post nothing was left of the other two): a refused item takes the set's new cards back before any is drawn
    # - they stood only inside this call - and the agent is answered with each item's fix, to raise the whole set again
    if refused and not went:
        if new := [r for r in mine if r > top]:
            marks = ','.join('?' * len(new))
            store._exec(f"DELETE FROM review WHERE TaskId=? AND ReviewId IN ({marks})", (int(tid), *new))
            store._exec("DELETE FROM comment WHERE TaskId=? AND CommentId>? AND ActorType='agent'", (int(tid), said_top))
        return _j({'ok': False, 'why': f"nothing was raised - {len(refused)} of the {len(items)} in this set {'was' if len(refused) == 1 else 'were'} refused: "
                                       + ' | '.join(one_line(x) for x in refused),
                   'fix': f'fix each one named and call {name} again with the whole set: it stands as one card', 'refused': refused})
    stand = [r['ReviewId'] for r in store._rows(f"SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending' AND ReviewId IN ({','.join('?' * len(mine))})",
                                                (int(tid), *mine))] if mine else []
    mine = [r for r in stand if r > top]
    if old and stand: _take_back(store, tid, doors, old, stand)
    # ...ONE CALL IS ONE CARD (the owner, 2026-11-26: what the agent raised together stands together - and two calls are never tabs of one card):
    # its rows share a Batch. Many of the SAME act is the list card, one press doing them all; DIFFERENT acts - posts for different networks,
    # each with its own picture - are that one card with a tab each, each pressed by itself (cardqueue.is_set, the one answer)
    # ...only the acts that finish on the card share it; each the agent carries on after his press stands alone, in the order filed
    alone = [r for r in mine if cardqueue.needs_agent(store, cardqueue._p(store.get_review(r) or {}))]
    mine = [r for r in mine if r not in alone]
    if len(mine) > 1: store._exec(f"UPDATE review SET Batch=? WHERE ReviewId IN ({','.join('?' * len(mine))})", (key, *mine))
    bulk = len(mine) > 1 and not cardqueue.is_set(bulkcard.rows(store, key))
    n = len(stand) - len(alone)
    card = ('They stand as ONE card: the owner does them all with one press; you hear the whole run once.' if bulk
            else f'ONE card stands of the {k} items given: each wrote that same card, and its words are those of the last item - versions of one '
                 'thing for him to pick from go in `versions`.' if n == 1 and (k := len(items) - len(refused) - len(alone)) > 1
            else 'It stands as one card; the rest were refused.' if n == 1 and refused
            else 'It stands as one card.' if n == 1
            else f'They stand as one card with a tab each, {n} of them: the owner sees and presses each, in any order; no press on one tab wakes you; once every tab is settled - posted, failed or dismissed - you are woken once, if one failed or you gave after_press.')
    if alone:
        own = ', then '.join(tags[r] for r in alone)
        card = ((f"{', '.join(tags[r] for r in mine)}: {card} " if n else '')
                + f"{own}: {'its' if len(alone) == 1 else 'each'} press needs you to carry on after it (through the browser), so "
                + ('it stands as its own card' if len(alone) == 1 else f'each stands as its own card, in this order: {own}')
                + (', queued behind that one' if n else '') + ' - each shown once the card before it is settled; its press hands that one to you.')
        n += len(alone)
    shown = ((f"{len(went)} of {len(items)} sent at once - a routine's email to what its owner saved into it goes without a press."
              + (f" Not sent: {'; '.join(held)}." if held else '') + (f" The {n} unsent stand for the owner's Send{' as ONE card' if bulk else ', one at a time'}." if n else '')) if went
             else card if n else 'Nothing was filed, so no card stands - fix what each item was refused for and call it again.')
    return _j({'ok': n > 0 or bool(went), **({'on_the_card': n} if n else {}), **({'batch': key} if len(mine) > 1 else {}),
               **({'own_cards': [tags[r] for r in alone]} if alone else {}), **({'sent': len(went)} if went else {}),
               **({'refused': refused} if refused else {}), 'shown': shown, **({'files_say': '\n\n'.join(dict.fromkeys(says))} if says else {}),
               **({'cards_stand_as': roads} if roads and n else {})})


# THE ARGUMENTS AS THE SCHEMA HAS THEM (the tools stress round, 2026-11-18): a model writes `cc: "paula@..."` where a list is asked, `answers:
# "m12"` or `id: "attachment 12"` where a number is - its own ids as it was shown them. Each came back as a Pydantic dump or "invalid literal
# for int()", or worse: a cc spelled out letter by letter. One rule for every tool, read off its own schema; what cannot be read says what to do
_NUM = re.compile(r'\s*(?:#|#?[a-z]+[=\s#]*)?(\d+)\s*', re.I)       # m12, #12, attachment 12, attachment #12, #report=4: the forms the app writes
INT_MAX = 2 ** 63 - 1                  # ...the largest number a tool's id or count can be: the store keeps it in one SQLite INTEGER


def fit(name: str, args) -> dict:
    """`args` as tool `name`'s schema has them: one value where a list is wanted is a list of it, a number written with its mark (m12, #12,
    attachment 12, "20") that number. A required field missing, or a number that is none, is a ValueError saying what to give."""
    s, a = spec(name)[1], dict(args or {}) if isinstance(args, dict) else {}
    for k, p in (s.get('properties') or {}).items():
        v, t = a.get(k), (p or {}).get('type')
        if v is None: continue
        if t == 'array' and not isinstance(v, (list, tuple)): a[k] = [v] if v != '' else []
        elif t == 'integer':
            if isinstance(v, float) and v.is_integer() and abs(v) <= INT_MAX: a[k] = int(v); continue
            m = None if isinstance(v, bool) else re.fullmatch(r'\s*-?\d+\s*', str(v)) or _NUM.fullmatch(str(v))
            if not m: raise ValueError(wrong(name, f"`{k}` is a number - {echo(v)!r} is not one", a, k))
            digits = m[1] if m.re is _NUM else m[0]
            # ...a number too big to be one is said so, never Python's own limit text (a 5000-digit attachment id); leading zeros make none longer
            if len(sig := digits.strip().lstrip('-').lstrip('0')) > 19 or (sig and int(sig) > INT_MAX):
                raise ValueError(wrong(name, f"`{k}` is a number - {echo(v)!r} is too big to be one", a, k))
            a[k] = int(digits)
    # ...ONE RULE AT THE DOOR FOR A FIELD UNDER ANOTHER NAME (the walks, 2026-12-06: search_knowledge took `text` while its like tools took
    # `query`, tick `item` where agents sent `id` - each a first call refused; search_messages' `query` was dropped unread, and every mail came
    # back as if searched): a tool whose one text field - the one needed, else its only one - is missing takes the one unknown text given;
    # any other field a read does not have is refused, naming what it takes - a read answers as if it used every field it was given, where an
    # act or a card reads its own older shapes past its schema (ask_owner's one `question`, end_turn's `check_back`)
    ps = s.get('properties') or {}
    if not s.get('additionalProperties') and (odd := [k for k in a if k not in ps and not str(k).startswith('_')]):
        texts = [k for k in [*(s.get('required') or ())] if (ps.get(k) or {}).get('type') == 'string'] or [k for k, p in ps.items() if (p or {}).get('type') == 'string' and p is not SAID]       # ...`found` is every card's, never a tool's one text
        # ...and the one text under several names at once (Codex: `{"query": "bakery", "text": "bakery"}`) is that one text
        vals = {a[k] if isinstance(a[k], str) else None for k in odd}
        if len(texts) == 1 and len(vals) == 1 and None not in vals and a.get(texts[0]) in (None, '', *vals):
            a[texts[0]] = vals.pop(); [a.pop(k) for k in odd]
        elif (TOOLS.get(name) or ('',))[0] == 'read' and name not in OWN_CHECKS:
            raise ValueError(wrong(name, f"{', '.join(f'`{k}`' for k in odd)} {'is not a field' if len(odd) == 1 else 'are not fields'} of {name}", a, *odd))
    # ...A FIELD WITH ONE OBVIOUS MEANING, MISSING, IS THAT MEANING (the owner's own Claude, 2026-11-29: `browser {"url": ...}` with no act): said
    # in the answer as what was taken (IMPLIED), never a refusal of a call whose intent its shape already says
    for k, (v, by) in IMPLIED.get(name, {}).items():
        if a.get(k) in (None, '') and a.get(by) not in (None, ''): a[k], a[TOOK] = v, f'no `{k}` was given - a `{by}` alone is {k} {v}'
    if miss := [k for k in needs(name, a) if a.get(k) is None]:
        raise ValueError(wrong(name, f"{', '.join(f'`{k}`' for k in miss)} {'was' if len(miss) == 1 else 'were'} not given{_allowed(s, miss)}", a, *miss))
    # ...AND A VALUE THE SCHEMA CANNOT TAKE IS ANSWERED AT ONCE, NAMED, WITH WHAT IT TAKES (the owner, 2026-11-29: "i thought we fixed this"): a
    # word outside a field's list, text where a yes/no or an object goes, an entry of a list missing what each entry needs - its own schema's
    for k, p in (s.get('properties') or {}).items() if name not in OWN_CHECKS else ():
        if (bad := _off(k, a.get(k), p or {})): raise ValueError(wrong(name, bad, a, k))
    return a
# ...AND A CALL THAT IS WRONG IS HANDED THE TOOL'S WHOLE USAGE (the owner, 2026-11-29: "Why can't it say what it can do with progressive
# disclosure?"): what it does and every field it takes - from the one schema the call was checked against, so the two never drift
def usage(name: str) -> str:
    """Tool `name`'s manual, in a line: its description, then each field - needed or not, its kind, the values it is one of, its own words -
    and an example call. What find_tools, a wrong call, `help` and a first call hand out (handed)."""
    d, s = spec(name)
    need, ps = set(s.get('required') or ()), s.get('properties') or {}
    said = lambda p: f" - {p['description']}" if p.get('description') else ''
    fields = '; '.join(f"{k}{' (needed)' if k in need else ''}: {_kind(p or {})}{said(p or {})}" for k, p in ps.items())
    return f"{d} Its fields: {fields or 'none'}. Example: {name} {json.dumps(example(name), ensure_ascii=False)}"
def _kind(p: dict) -> str:
    if p.get('enum'): return '/'.join(map(str, p['enum']))
    it = p.get('items') or {}
    if p.get('type') == 'array': return f"list of {{{', '.join(it['properties'])}}}" if it.get('properties') else f"list of {_kind(it)}"
    # ...a field of several kinds (sign_form's `date`: yes/no or text) is said as each of them - a list is no dict key
    ts = p.get('type') if isinstance(p.get('type'), list) else [p.get('type')]
    return ' or '.join(dict.fromkeys({'object': 'object', 'boolean': 'yes/no', 'integer': 'number', 'number': 'number'}.get(x, 'text') for x in ts))
def example(name: str, given: dict = None, bad=()) -> dict:
    "A call tool `name` takes: its needed fields (IMPLIED's too), else its first - for a refused call `given`, it, its `bad` fields made right."
    s, was = spec(name)[1], given if isinstance(given, dict) else {}
    given = {k: v for k, v in was.items() if k not in bad and k != TOOK and v not in (None, '')}
    ps = s.get('properties') or {}
    keys = [k for k in [*needs(name, given), *bad, *(by for _, by in IMPLIED.get(name, {}).values())] if k in ps or s.get('additionalProperties')] or list(ps)[:1]
    # ...A REFUSED CALL'S EXAMPLE IS ONE THAT WORKS (the walks, 2026-12-07: `search_messages {"query": "bakery"}` was answered "Next: call
    # search_messages {}", and HIPAA AI searched with no words): a text it gave under a name the tool has not is put in the text field it names
    odd = {v for k, v in was.items() if k in bad and k not in ps and isinstance(v, str) and v.strip() and len(v) <= 200}
    if len(odd) == 1 and len(keys) == 1 and (ps.get(keys[0]) or {}).get('type') == 'string' and keys[0] not in given: given = {**given, keys[0]: odd.pop()}
    kept = {k: v if len(json.dumps(v, default=str)) <= 200 else f'<your {k}>' if isinstance(v, str) else _sample(k, ps.get(k) or {})
            for k, v in given.items() if (k in ps or s.get('additionalProperties')) and not _off(k, v, p := ps.get(k) or {})
            and (p.get('type') != 'integer' or _NUM.fullmatch(str(v)))}
    return {**kept, **{k: UNLISTED[k]() if k in UNLISTED and k not in ps else _sample(k, ps.get(k) or {})
                       for k in dict.fromkeys(keys) if (k in ps or s.get('additionalProperties')) and k not in kept}}
UNLISTED = {'changes': lambda: __import__('taskuary.proposals', fromlist=['a_change']).a_change()}     # ...a needed field the listing leaves out
def needs(name: str, a: dict) -> list:
    "The fields call `a` of tool `name` needs: its schema's required (or an anyOf's first, where it carries no `items`), and its kind's (BY_KIND)."
    return [*((s := spec(name)[1]).get('required') or ([] if a.get('items') else next((x['required'] for x in s.get('anyOf') or []), []))),
            *BY_KIND.get(name, {}).get(str(a.get('kind') or ''), ())]
HANDS = {}                      # ...a road's own tools beyond these: name -> (description, schema)
def spec(name: str) -> tuple:
    "(description, schema) of tool `name`: Taskuary's, a road's own, or a connected system's generated one (systemtools)."
    return TOOLS[name][1:3] if name in TOOLS else HANDS[name] if name in HANDS else __import__('taskuary.systemtools', fromlist=['spec']).spec(name)
def _sample(k: str, p: dict):
    t = p.get('type'); t = t[0] if isinstance(t, list) and t else t      # ...a field of several kinds takes its first
    if p.get('enum'): return p['enum'][0]
    if t in ('integer', 'number'): return 12
    if t == 'boolean': return True
    if t == 'array': return [_sample(k, p.get('items') or {})]
    if t == 'object': return {n: _sample(n, q or {}) for n, q in (p.get('properties') or {}).items() if n in (p.get('required') or list(p.get('properties') or {})[:1])}
    return f'<{k}>'
def wrong(name: str, what: str, a: dict = None, *bad) -> str:
    "The refusal of call `a` to `name` whose shape is wrong: what is wrong, then all it takes (usage), and the step - that call made right (example)."
    return _said(f'{what}. {name} - {usage(name)}', call_of(name, a, *bad))
def _came_as(name: str, a) -> str:
    "The system's own tool a run_system call came in as - riding in its arguments, or the one now running (AS_TYPED) - '' for any other call."
    return (isinstance(a, dict) and _typed(a.get(TYPED)) and a[TYPED] or AS_TYPED.get()) if name == 'run_system' else ''
def call_of(name: str, a=None, *bad) -> str:
    "The step that is a call that works: tool `name`'s call `a` made right (example) - a system's tool type's from its own fields (docsync)."
    if name not in TOOLS and name not in HANDS: return f'call {name} again with that changed'
    from .docsync import system_call
    ex = example(name, a, bad)
    # ...its type's own fields, under what the call gave that was right - and each field it lacked (`bad`), so it is never the call refused
    if name == 'run_system' and str(ex.get('type')) in __import__('taskuary.reports', fromlist=['REGISTRY']).REGISTRY:
        ex = {**system_call(ex['type'], ex.get('connector_id'), bad), **{k: v for k, v in ex.items() if k not in bad}}
    # ...and by the tool it came in as, where that was a system's own (AS_TYPED): its fields, each one it lacked among them
    if (t := _came_as(name, a)):
        ps, ex = spec(t)[1]['properties'], {k: v for k, v in ex.items() if k != TYPED}
        name, ex = t, {**{k: _sample(k, ps[k]) for k in bad if k in ps}, **__import__('taskuary.systemtools', fromlist=['back']).back(t, ex)}
    return f'call {name} {json.dumps(ex, ensure_ascii=False, default=str)}'
IMPLIED = {'browser': {'act': ('open', 'url')}}
# ...but a tool that reads its own shapes past its schema - an old kind's call, a view's entry whose kind its fields say - answers them itself,
# in its own exact words (propose, show): their schema lists what to send, not all they take
OWN_CHECKS = frozenset({'propose', 'show'})
TOOK = '_implied'             # ...what fit took for a missing field (IMPLIED), for the answer to say
_TYPES = {'string': str, 'boolean': bool, 'object': dict, 'array': (list, tuple)}
def _allowed(s: dict, keys) -> str:
    "' - `act` is one of open, read, ...' for each of `keys` the schema lists values for, else ''."
    return ''.join(f" - `{k}` is one of {', '.join(map(str, e))}" for k in keys if (e := ((s.get('properties') or {}).get(k) or {}).get('enum')))
def _off(k: str, v, p: dict) -> str:
    "Why value `v` of field `k` is none its schema `p` takes - '' when it takes it (or it was not given)."
    t = p.get('type')
    if v is None or not isinstance(t, str) or t not in _TYPES: return ''      # ...a field of several kinds is its tool's to read
    if t == 'boolean' and str(v).lower() in ('true', 'false'): return ''
    if t == 'string' and isinstance(v, (int, float)) and not isinstance(v, bool): return ''
    if not isinstance(v, _TYPES[t]) or (t != 'boolean' and isinstance(v, bool)):
        return f"`{k}` is {'a yes/no (true or false)' if t == 'boolean' else 'an object {...}' if t == 'object' else 'a list [...]' if t == 'array' else 'text'} - {echo(v)!r} is not"
    if p.get('enum') and v not in p['enum'] and str(v) not in p['enum']: return f"`{k}` {echo(v)!r} is not one of {', '.join(map(str, p['enum']))}"
    it = p.get('items') or {}
    for i, x in enumerate(v if t == 'array' else ()):
        if it.get('type') == 'object' and not isinstance(x, dict): return f"each of `{k}` is an object {{...}} - entry {i + 1} is {echo(x)!r}"
        if it.get('type') == 'object' and (miss := [n for n in it.get('required') or () if x.get(n) in (None, '')]):
            return f"entry {i + 1} of `{k}` has no {', '.join(f'`{n}`' for n in miss)} - each needs {', '.join(f'`{n}`' for n in it['required'])}"
        if (why := _off(f'{k}[{i + 1}]', x, it)) and it.get('type') != 'object': return why
    return ''


def _searched(one, q: str) -> tuple:
    "One of several searches run together -> (its answer, '') or ('', why it failed): never the others' end, never inside their done."
    try: r = one(q); return (r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)), ''
    except Exception as e: return '', one_line(getattr(e, 'detail', None) or e)


def _end_check(store, tid: int, cb, doors: dict, skip=()) -> str:
    "end_turn's check-back, set as the check_back tool sets one - what it says back, or why it was not set and how to set it."
    if 'check_back' in skip: return ' No check-back was set: a task from someone the owner has not vouched for wakes nobody later.'
    try: out = json.loads(_call(store, tid, 'check_back', cb if isinstance(cb, dict) else {}, doors, skip))
    except Exception as e: return '\n' + refusal(f"The check-back was NOT set: {getattr(e, 'detail', None) or e}", 'call check_back with a day it reads to set it')
    return f" The check-back is set for {out.get('when') or out.get('at')}: {out.get('what')}."


def _system(store, tid: int, a: dict, doors: dict, skip, typed: str) -> str:
    "One call of a connected system's executor by the one road (server.tool_run): a read's answer, or the card a write is - `typed`: the tool it came in as."
    r = doors['tool_run']({**a, 'task_id': tid, '_hand': True})
    r = json.loads(r.body) if hasattr(r, 'body') else r                 # a 202 (queued) comes back as a response
    # ...A WRITE IS THE CARD propose RAISES, ON ITS ROAD (the design audit, 2026-11-27: run_system filed the same card around propose's rules -
    # no after_press, items or replaces, and a card raised under a standing question, locked rule 4): handed to it whole
    if isinstance(r, dict) and isinstance(r.get('write'), dict):
        card = {**{k: a[k] for k in ('after_press', 'then', 'todo', 'replaces') if k in a}, **{k: v for k, v in r['write'].items() if k != 'action'}}
        return _card_call(store, tid, 'propose', {**card, 'kind': 'system'}, doors, skip)
    # ...and a run that failed is not done, in the one shape every refusal takes - never "Done" around its error
    if isinstance(r, dict) and r.get('ok') is False and r.get('error'): raise ValueError(r['error'])
    # ...a report's rows come back as records, the shape a view's table and chart take as they are (viewspec.records)
    if isinstance(r, dict) and (rs := __import__('taskuary.viewspec', fromlist=['x']).records(r.get('output'))): r = {**{k: v for k, v in r.items() if k != 'output'}, 'rows': rs}
    # ...and what came back is said first, from the run's own record: an answer of nothing is said as nothing, never "ok" over "{}" (the
    # replay, 2026-12-09: ten such answers read as done, and the agent told him the services were fine)
    if not (isinstance(r, dict) and 'headline' in r): return _out(_j(r), fence_it=True)
    # ...AND A SYSTEM'S OWN TOOL ANSWERS ITS DATA, ONE SHAPE (the owner, 2026-12-09): what came back in a line, then the rows, or what it
    # holds read as the JSON it is - never prose round it
    if typed:
        try: data = {'data': json.loads(r['output'])} if 'rows' not in r and str(r.get('output') or '').strip()[:1] in ('{', '[') else {}
        except ValueError: data = {}
        return _out(_j({'answered': came_back(r), **({'count': len(r['rows']), 'rows': r['rows']} if 'rows' in r else data or {'text': r.get('output') or ''})}), fence_it=True)
    return f"{DONE}{a.get('type')} answered {came_back(r)}\n" + _out(_j(r), fence_it=True)
def _call(store, tid: int, name: str, args: dict, doors: dict, skip=()) -> str:
    """Run one tool for the session on task `tid`. `doors` are the server's own handlers for the acts that have one (tool_run, tick,
    reply, draft, propose), called with the caller's request so their own checks - owns_task, scopes, the send-to-proposal rule -
    are the ones that hold. Raises ValueError for a call the model can correct; the answer is text the model reads."""
    from . import mailsearch, verdicts
    a = fit(name, args)
    if name == 'search_messages':
        hits = mailsearch.search(store, a.get('sender', ''), a.get('subject', ''), a.get('query', ''), a.get('since', ''), a.get('until', ''),
                                 a.get('limit') or 20, tid=tid)
        return _out(mailsearch.says(hits, store, tid), fence_it=bool(hits))
    if name == 'read_mailbox':
        from . import mailboxread
        r = mailboxread.read(store, **{k: a.get(k) or '' for k in ('folder', 'since', 'until', 'who', 'page', 'box')}, words=a.get('query') or '',
                             per=a.get('per') or mailboxread.PER, tid=tid)
        return _out(mailboxread.says(r), fence_it=bool(r['hits']))
    if name == 'read_message':
        mid = mailsearch.message_id(a.get('id'))
        m = mailsearch.message(store, mid, tid)
        if not m: raise ValueError(no_message(mid))
        return _out(_fitted(m, a.get('start')), fence_it=True)
    if name == 'read_attachment':
        from pathlib import Path
        from . import attachtext
        # ...A DOCUMENT ITS WORDS LINK TO IS READ BY THE SAME CALL (linkdocs.full, the task page's own read): `m1073/D1a2b3c4` as read_message
        # lists it, or the bare id of one on this task. It was a curl line only a coding agent's context carried, which the shell gate could hold
        if a.get('document') not in (None, ''):
            if not (doc := _DOC.match(str(a['document']))):
                raise ValueError(refusal(f"there is no linked document {echo(a['document'])}", see=('read_message', "lists a message's linked documents with their ids")))
            from . import linkdocs
            on = store.get_message(int(doc[1])) if doc[1] else None
            if on: mailsearch.wall(store, tid, on, f"read a document on m{on['MessageId']}")
            d = next((x for x in (linkdocs.of_message(store, on['MessageId']) if on else linkdocs.of_task(store, tid)) if x['id'] == doc[2]), None)
            if not d: raise ValueError(refusal(f"there is no linked document {echo(a['document'])}", see=('read_message', "lists a message's linked documents with their ids")))
            at = int(a.get('start') or 0)
            got = linkdocs.full(store, d, at, DOC_ROWS)
            if 'note' in got: raise ValueError(refusal(f"{got['name']} was not read: {got['note']}", 'open it in the browser, or go on without it'))
            head = f"{got['name']} ({got['kind']}) {got['url']}" + (
                '\nBESIDE IT IN ITS FOLDER: ' + '; '.join(f"{r.get('name')} ({r.get('modified') or '?'}) {r.get('url') or ''}" for r in got['related'][:12])
                if got.get('related') else '')
            if 'rows' in got:                  # a table: `start` counts its rows
                end = at + len(got['rows']) - 1
                more = f' - read_attachment again with start={end}' if got['total_rows'] > end else ''
                return _out(f"{head} - {got['more']}{more}\n{got['text']}", fence_it=True)
            part = got['text'][:CAP - 400]; end = at + len(part)
            more = f" - {got['chars'] - end:,} more characters - read_attachment again with start={end}" if end < got['chars'] else ''
            return _out(f'{head}{more}\n{part}', fence_it=True)
        if a.get('id') is None: raise ValueError(wrong(name, '`id` or `document` was not given', a, 'id'))
        # ...by the id as the attach parameter spells it ("attachment 12"), never Python's "invalid literal for int()"
        n = _AID.match(str(a['id']))
        x = store.get_attachment(int(n[1])) if n else None
        on = store.get_message(x['MessageId']) if x and x.get('MessageId') else None
        if not on or on.get('Channel') == 'assistant':
            raise ValueError(refusal(f"there is no attachment {echo(a['id'])}", see=('read_message', "lists a message's attachments with their ids")))
        mailsearch.wall(store, tid, on, f"read attachment {x['AttachmentId']}")      # a file is read as the mail it came on is
        p = Path(x['Path']) if x.get('Path') else None
        if not p or not p.is_file(): raise ValueError(not_kept(x.get('Name')))
        got = attachtext.read(x.get('Name'), p.read_bytes())
        # ...A FILE WITH NO TEXT TO READ IS HANDED OVER AS THE FILE (walk 26, 2026-11-27: a colleague's picture sat on another task's line;
        # the agent found it, was answered ".png files are not read", was refused the folder it is kept in, and asked the owner what the
        # picture showed): taken into this task's files by the road his own attachments come in by (outputs.take_in), and said where it is
        if not got.get('text'):
            from . import outputs
            kept = outputs.take_in(tid, [str(p)])
            return _out((got.get('note') or '(no text in it)') + (f" - the file itself is among this task's files now: {kept[0]}" if kept else ''))
        part, more = _part(got['text'], a.get('start'), CAP - 400, int(got.get('chars') or 0), 'read_attachment')
        return _out(part, fence_it=True) + (f'\n{more}' if more else '')
    if name == 'my_task':
        t = store.get_task(tid) or {}
        items = [f"[{i['id']}] {'x' if i.get('done') else ' '} {i.get('text')}" for i in store.task_checklist(tid)]
        from . import cardqueue, ledger         # ...and what this task made and was given, off the record (ledger.of_task)
        rec = ledger.of_task(store, tid)
        # ...AND ALL ITS FILES AND EVERY CARD IT HAD, its words with it (the real-AI walk, 2026-12-08: both roads told him a draft and a sheet the
        # task's own earlier turns had handed over did not exist - this listed his ask's files alone, and the turn's head only cards since its last
        # answer): the files every surface lists (task_files), with the agent's path to each
        fs, cards = task_files(store, tid), cardqueue.screen(store, tid, whole=True)
        return _out(_j({'task': t.get('Title'), 'summary': t.get('Summary'), 'status': t.get('Status'), 'done_when': t.get('DoneWhen'),
                        'checklist': items, **({'files': fs} if fs else {}), **({'cards': cards} if cards else {}), **({'on_record': rec} if rec else {})}), fence_it=True)
    if name == 'search_tasks':
        from . import search
        # ...of its own profile's work alone (search.walled)
        got = search.everything(store, a.get('query', ''), reader=tid)
        # ...and the endings of earlier tasks on those words (search.outcomes): what one already settled is not asked of the owner again
        done = search.says_outcomes(list(filter(search.walled(store, tid), search.outcomes(store, a.get('query', ''), skip=tid))))
        # ...and what EXISTS on those words (ledger.find): an account a task made, a mail that went, an address he gave
        from . import ledger
        if rec := ledger.find(store, str(a.get('query') or '').split(), reader=tid): done = '\n'.join(x for x in (done, 'ON RECORD:\n' + '\n'.join(f'- {x}' for x in rec)) if x)
        # ...AND NOTHING FOUND SAYS WHY AND WHAT NEXT (walk 8, 2026-11-20: "the pack" found nothing - "the" is in no title - beside the open board pack)
        if not got.get('hits') and not done:
            # ...with the mail that has SOME of the words (mailsearch's partial matches), said as partial: never a bare nothing over mail near it
            near = mailsearch.search(store, words=a.get('query', ''), limit=8, tid=tid)
            return (f"Nothing has every word of {str(a.get('query') or '')!r} - each word must match. Search again with fewer or other words (a name, a key word)."
                    + (_out(f"\n\nIn his mail: {mailsearch.says(near)}", fence_it=True) if near else ''))
        # ...a report's number rides on its hit (`report`, the N of #report=N): share names a report by it, and nothing else told the agent
        return _out(_j([{**{k: h.get(k) for k in ('type', 'id', 'ref', 'title', 'sub', 'snippet', 'when', 'status') if h.get(k)},
                         **({'report': h['source']} if h.get('channel') == 'report' and h.get('source') else {}),
                         **({'now': now} if (now := now_of(store, tid, h)) else {})} for h in got.get('hits', [])][:40])
                    + (f'\n\n{done}' if done else ''), fence_it=True)
    if name == 'past_work':
        from . import context
        q = ' '.join(str(a.get('query') or '').split())
        if not q: raise ValueError(wrong(name, '`query` was not given', a, 'query'))
        got = context.search_past(store, tid, q)
        if not any(got.values()):
            return answer(done=f"Nothing in his Hub notes, tasks or repositories bears on {q!r}.",
                          next='search again with other words - a name, a system, a key word - or search_messages for his mail')
        more = {'hub': 'each note is whole here', 'tasks': 'search_tasks with a ref reads that task', 'repos': 'use_repo with its name opens its checkout'}
        return _out(_j({k: {'found': v, 'more': more[k]} for k, v in got.items() if v}), fence_it=True)
    if name == 'person':
        from . import ledger, people
        who = people.resolve(store, a.get('name', ''))
        if not who: return f"nobody in the owner's mail matches {echo(a.get('name'))} - try their address"
        if 'candidates' in who: return 'several people match - ask again with one of: ' + ', '.join(who['candidates'])
        # ...what the record holds on them (ledger.person): mail Taskuary sent them from any task, the address he gave, his promises
        rec, ts, hits = ledger.person(store, who['address'], reader=tid), people.tasks_of(store, who['address'], skip=tid), mailsearch.search(store, who['address'], limit=8, tid=tid)
        # ...AND EVERY OTHER TASK THEY ARE ON, IN THE SAME ANSWER (walk 18, 2026-11-24): a second tool for them was never loaded, so an agent
        # answering one of a person's asks did not see that the same mail answered two more
        task = lambda t: f"- {t['ref']} {t['title']}" + (f" (asked as \"{t['asked']}\")" if t['asked'] and t['asked'] != t['title'] else '') + \
            (f" - closed {t['closed']}" if t['closed'] else f" - {t['stands'] or 'open'}") + f"; last message {t['last'] or 'none'}"
        return _out(f"{who['address']}\n\n" + (f"ON RECORD:\n" + '\n'.join(f'- {x}' for x in rec) + '\n\n' if rec else '')
                    + (f"OTHER TASKS WITH THE OWNER ({len(ts)}, newest first):\n" + '\n'.join(map(task, ts)) if ts else 'No other task with the owner.')
                    + "\nTheir figures (charges, prices, counts): past_figures.\n\n" + mailsearch.says(hits), fence_it=True)
    if name == 'past_figures':
        from . import lookout
        return _out(lookout.figures(store, str(a.get('who') or ''), reader=tid), fence_it=True)
    if name == 'search_knowledge':
        from . import knowledge
        hits = knowledge.search(store, a.get('query', ''))
        if hits: return _out(_j(hits), fence_it=True)
        # ...A MISS THERE IS NOT A MISS IN HIS MAIL (walk 36: a knowledge search came back empty and both posts went out generic, while a
        # colleague's mail held every fact): his saved mail is searched for the same words, by the road search_messages takes
        mail = [h for h in mailsearch.search(store, words=str(a.get('query') or ''), limit=5, tid=tid) if not h.get('missing')]
        return _out('Nothing in the knowledge base matches that.' + (f' His saved mail does - the same words, as search_messages finds them:\n\n'
                                                                    f'{mailsearch.says(mail, store)}' if mail else ''), fence_it=bool(mail))
    if name == 'owner_memory':
        from . import memory
        return _out(memory.lookup(store, str(a.get('about') or ''), target=f'task:{tid}'))
    if name == 'calendar':
        from .calendar import reachable, read as cal_read
        # ...READING IT SWITCHED OFF IS HIS CARD TO SWITCH IT ON (the owner, 2026-11-25: "what should a user do next when it refuses things?"):
        # it answered "No calendar is connected" over a connected one, and its Connect link could not lift the switch - the one press is his
        if store.get_setting('calendar_enabled', '1') != '1':
            from . import proposals
            q = proposals.queue(store, tid, {'action': 'settings', 'changes': [{'name': 'calendar_enabled', 'value': '1'}],
                                             'why': "to read the owner's busy times for this task"}, 'agent', refused=(miss := []))
            if not q: return refusal(f"Reading the owner's calendar is switched off - {miss[0] if miss else 'it was not put to him'}", 'go on without it')
            from .selfclose import CARD_TAIL
            return answer(not_done="Reading the owner's calendar is switched off in his settings, so nothing was read", next=f'switching it on: {CARD_TAIL}')
        # ...and no calendar to read says where one is connected, as set_up_meeting does (the owner, 2026-11-09: the agent told the owner to
        # "connect Outlook calendar access" in prose, with no link to press) - as NOT done (the walks, 2026-12-06: answered as done, the step read
        # "looked at your calendar" over nothing read)
        if not reachable(store):
            from .calwrite import connect_fix
            fix = connect_fix(store)
            return answer(not_done="no calendar is connected, so nothing was read", next=f"go on without his busy times - his Connect is [{fix['label']}]({fix['href']})")
        try: return _out(cal_read(store, a.get('since'), a.get('until'), tid), fence_it=True)
        except ValueError as e: raise ValueError(refusal(f'nothing was read - {e}', 'call calendar again with those days')) from e
    if name == 'list_systems':
        from .docsync import agent_systems
        # ...AND WHAT TO DO FOR ONE THAT IS NOT THERE (the recorded walk, 2026-11-11): an agent asked to sign in to a site read this list, found
        # no connection, fetched the sign-in form from its shell and asked the owner for the password - the browser's offer, far up its prompt, unread
        # ...AND EVERY OTHER CARD HE HAS, AS IT STANDS (other_cards): an AI, a decision model or a card that is off is no tool, yet what it shows is his
        rest = other_cards(store, tid)
        return '\n'.join(x for x in (agent_systems(store, tid=tid) or 'no connection is marked as an agent tool - the owner turns that on per card',
                                     rest and 'HIS OTHER CONNECTIONS - no tools of their own, as his Connections page shows them now:\n' + '\n'.join(rest),
                                     NOT_LISTED) if x)
    if name == 'guide':
        from . import guides
        # ...a how-to it does not have is a lookup that found nothing, never a refusal (the Codex walk, 2026-12-06: end_turn listed `guide
        # "post"` as "refused in this turn and not done since")
        try: return _out(guides.read(a.get('topic')))
        except ValueError: return answer(not_done=f"there is no how-to {echo(a.get('topic'), 40)!r}", next=f'guide takes one of: {guides.index()}')
    if name == 'find_tools': return find(store, tid, a.get('query'), skip)
    if name == 'web_search':
        from . import harness, webtools
        # ...SEVERAL SEARCHES IN ONE CALL RUN TOGETHER (the walk, 2026-11-22: a price check was minutes on the HIPAA road - each search its own
        # model round, one after another): `queries` are searched at once, each answer under its own query
        qs = list(dict.fromkeys(q for q in [str(a.get('query') or '').strip(), *(str(x).strip() for x in a.get('queries') or [])] if q))[:6]
        if not qs: raise ValueError(wrong(name, '`query` was not given', a, 'query'))
        one = lambda q: webtools.search(store, tid, q, harness.searcher(store, tid), lambda x: _call(store, tid, 'run_system', x, doors, skip),
                                        lambda u: webtools.fetch(store, {'url': u}))
        if len(qs) == 1: return _out(one(qs[0]), fence_it=True)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(len(qs)) as ex: got = list(ex.map(lambda q: _searched(one, q), qs))
        # ...A SEARCH THAT FAILED IS NOT DONE, said as such (a replay, 2026-12-09: one failed search rode inside the others' done)
        lost = '; '.join(f'{q!r}: {why}' for q, (_, why) in zip(qs, got) if why)
        if not (went := [(q, r) for q, (r, why) in zip(qs, got) if not why]): raise ValueError(f'no search went - {lost}')
        return answer(done=_out('\n\n'.join(f'SEARCH: {q}\n{r}' for q, r in went), fence_it=True), not_done=lost and f'these searches failed - {lost}',
                      next=lost and 'search those again, or tell the owner they could not be searched')
    if name == 'run_system':
        typed, a = a.get(TYPED) if _typed(a.get(TYPED)) else '', {k: v for k, v in a.items() if k != TYPED}
        tok = AS_TYPED.set(typed)
        try: return _system(store, tid, a, doors, skip, typed)
        finally: AS_TYPED.reset(tok)
    if name == 'show':
        from . import viewspec
        drawn = a.get('elements') is not None or a.get('type') is not None
        if not a.get('files') and not drawn: raise ValueError('give `files` (full paths of pictures or pages you made) or a view (`type` and its contents)')
        # ...the files first: the chat reads a view's spec from its mark to the end of the answer (viewSpec.specIn)
        said = [show_files(store, tid, a['files'], roots=doors['own_roots'](tid) if 'own_roots' in doors else None)] if a.get('files') else []
        # ...and the files stand whatever the view: one refused beside them took the pictures down with it. Its why goes ahead of their rows,
        # which the chat reads to their last "]" (viewSpec.filesOf)
        try: view = viewspec.shown(a) if drawn else ''
        except ValueError as e:
            # ...A REFUSAL SAYS WHAT DID NOT HAPPEN (walk 27: refused twice with only the rule it broke, the agent told him it had shown the table)
            if not said: raise ValueError(f'Nothing was shown in his chat - {e}') from e
            view, said = '', [f'The view was not drawn - {e}.', *said]
        said = ' '.join([*said, view] if view else said)
        # ...and drawn from this call, whatever the agent's trace echoes of it (chatlog.shown): said shown only where it now stands
        from . import chatlog
        if any(m in said for m in _MARKED) and not chatlog.shown(store, tid, said):
            raise ValueError('Nothing was shown in his chat - his Stop ended this turn.')
        # ...and its answer is that step without the view's spec: his chat draws the spec, the agent is told what the view holds (viewspec.shown's
        # line before its mark) - handed its whole spec back, it wrote the checklist out again in prose under it (pillar 6)
        return said.partition(viewspec.MARK)[0].rstrip() if view else said
    if name == 'draw_image':
        from . import images, outbound
        # ...nothing to draw with is his one Connect card in this chat (outbound.connect_fix, the card a post on a network not connected shows)
        if fix := outbound.connect_fix(store, 'images'):
            card = _call(store, tid, 'show', {'title': fix['says'], 'root': 'go', 'elements': {'go': {'type': 'button', 'props': {'label': fix['label'], 'open': fix['href']}}}}, doors)
            return f"Nothing was drawn: {fix['says'].lower()}. His chat shows the card that connects one ({fix['label']}); the picture can be drawn once he has. {card}"
        # ...AND PAST HIS SPENDING LIMIT FOR ONE TASK IT IS HIS CARD (the owner, 2026-12-06: "ask me above $X per task"), raised on propose's road
        # as a system call that waits is (run_system): his press draws it
        from . import presspolicy
        if why := presspolicy.over(store, tid, 'image_generate'):
            return _card_call(store, tid, 'propose', {**a, 'kind': 'system', 'type': 'image_generate', 'task_id': tid, 'why': f'it {why}'}, doors, skip)
        try: out = images.run_image_generate(store, a, task_id=tid)
        except RuntimeError as e: raise ValueError(refusal(f'nothing was drawn - {e}', 'try again with another prompt'))
        presspolicy.spend(store, tid, 'image_generate', 'agent')
        # ...A FILE OF THE TASK, DRAWN NOWHERE BY ITSELF (the re-walk, 2026-11-25: a picture the agent then did not use - it made a better one for
        # its cards - stood in the chat as a file of its own): a card that carries it draws it; `show` hands it to him where it is the answer
        return (f"Drew {out['name']} with {out['label']} - a file of this task, {out['file']}. Not in his chat: a card you name it on as its "
                "`media` draws it there, and `show` puts it in the chat where the picture itself is what he asked for.")
    if name == 'tick': return _j(doors['tick'](tid, str(a['item']), a.get('done', True) is not False))
    if name == 'set_level':
        if (want := str(a.get('level') or '').strip().lower()) not in ('quick', 'standard', 'hard'): raise ValueError(wrong(name, '`level` is quick, standard or hard', a, 'level'))
        if (now := store.judge_task(int(tid), {'difficulty': want}, 'agent').get('Difficulty')) != want:
            return answer(not_done=f'the level stays {now} - the owner set it himself', next='go on at this level')
        return answer(done=f'This task is {want} work from its next turn on.')
    if name == 'check_back': return _j(doors['check_back'](tid, str(a.get('when') or ''), str(a.get('what') or '')))
    if name == 'todos': return _j(doors['todos'](tid, a))
    if name == 'remind': return _j(doors['remind'](tid, str(a.get('when') or '')))
    if name == 'new_task': return _j(doors['new_task'](tid, a))
    if name == 'end_turn':
        from . import selfclose
        keep = {k: a[k] for k in ('name', 'about', 'did', 'on_you', 'nothing_left', 'answer_is_result', 'retry', 'corrections') if k in a}
        # ...UNDER A CARD THAT WAITS ITS FACTS ARE KEPT AND NOTHING IS DRAWN (the owner's ruling, 2026-12-02: "a card that waits is never pushed
        # down"): whether its job is met still decides who his press wakes (card.unmet); its words stay off the chat (chatlog.read: `held`)
        if (c := front(store, tid)):
            selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({**keep, 'held': True}))
            return f"Kept; card {c['id']} ({c['what'] or 'a card'}) still waits for his press - nothing drawn."
        selfclose.keep_mark(tid, 'summary', selfclose.summary_mark(keep))
        # ...ITS JOB UNMET, ITS CARD NEVER ANSWERED AND NOTHING IN FRONT OF HIM IS A DEAD END, SO THE TURN IS NOT ANSWERED "Kept." (five walks on
        # three brains, 2026-12-06: told the fact, each agent answered his question under the reply to Gail, said its goal was not met, and
        # stopped - nothing waited and the reply never went): its end is kept, and the call answers what is owed and the way on, as a failure
        # ...ITS CHECK-BACK SET NOW, THROUGH THE check_back TOOL'S OWN DOOR (walk 14, 2026-11-24): kept unread and answered "Kept", a
        # "Thursday 26 November" it could not read was set nowhere at filing, while the agent told the owner "On Thursday, I'll check"
        # ...AND ITS ANSWER IS WHAT WAS KEPT, NOTHING MORE (a Codex chat, 2026-12-02: told "it shows ... when your answer is filed", it wrote a
        # second message): nothing in it asks for more words - what it writes after is drawn like any words it says
        # ...A MAIL THAT CAME IN WHILE IT WORKED IS TOLD, NEVER REFUSED (the owner's written OK, 2026-12-08: a thank-you came in mid-turn, the agent
        # read it as needing no answer, and end_turn refused it into drafting a reply): whether a mail wants an answer is the agent's to read
        o = aside(store, tid, met=a.get('nothing_left') is not False)           # ...one read, for what it says and whether it fails (left_open)
        # ...AND WHAT THIS TURN PUT ON HIS SCREEN, FROM THE TRANSCRIPT (the Claude walk 2, 2026-12-07: "It's in my message above" over nothing
        # above, answer_is_result true, answered "Kept."): words its result claims to be, never drawn, are no result - said so, as a failure
        seen = on_screen(store, tid)
        on = f" On his screen from this turn since his line: {'; '.join(seen)}." if seen else f' {NOTHING_ON}'
        from . import browserview
        on += (' ' + b) if (b := browserview.stands(store, tid, SID.get() or '')) else ''
        said = KEPT + on + left_open(store, tid, o + came_in(store, tid)) +refused_now(store, tid) + (_end_check(store, tid, a['check_back'], doors, skip) if a.get('check_back') else '')
        if a.get('answer_is_result') is True and not seen:
            raise ValueError(refusal(said, 'say the result in your words - they are what he reads - then end_turn'))
        if o: raise ValueError(said)
        return said + (unlit(store, tid) if a.get('nothing_left') is False else '')
    if name == 'ask_owner':
        from . import cardqueue, proposals, workerstate
        if a.get('withdraw') is True:
            gone = workerstate.let_go(store, tid, 'the agent took the question back')
            # ...and its questions card, greyed where it stood as any card its agent takes back
            gone += [cardqueue.what(store, {'rids': [r['ReviewId']], 'rows': [r]}) for r in proposals.asks_waiting(store, tid)
                     if store.decide_review(r['ReviewId'], 'superseded', None, 'agent', note='the agent took its questions back')]
            return f"Withdrawn: {'; '.join(gone)}" if gone else 'No question of yours stands on the task - nothing to withdraw.'
        # ONE QUESTION OR SIX IS ONE CARD (proposals 'questions'; the owner, 2026-12-01: "just cards should show where the agent needs the user"):
        # raised as every card is, and held as every card is (held) - his answer, pressed on it or typed in the box, is this call's answer
        # ...each with its suggested answer first among his picks (proposals.asks_of)
        qs = [q for q in (a.get('questions') if isinstance(a.get('questions'), list) else [{'question': a.get('question'), 'choices': a.get('choices')}]) if isinstance(q, dict)]
        p, why = proposals.asks_card(a.get('question') if isinstance(a.get('questions'), list) else '', qs)
        if not p: raise ValueError(wrong(name, why, a, 'questions'))
        if not proposals.queue(store, int(tid), p, 'agent', refused=(miss := [])):
            raise ValueError(refusal(miss[0] if miss else 'the card could not be raised', 'go on with what does not hang on his answers'))
        n = len(p[proposals.ASKS])
        return f"Asked - {'your question stands' if n == 1 else f'your {n} questions stand'} as one card in his chat; {'his answer comes' if n == 1 else 'his answers come'} to you once."
    if name == 'skills':
        from . import skills
        return _out(skills.lookup(store, store.get_task(tid), str(a.get('skill') or '')))
    if name == 'routines':
        from . import workflows
        if a.get('run') is True:
            try: return _out(workflows.read_now(store, tid, str(a.get('routine') or '')), fence_it=True)
            except ValueError as e: raise ValueError(refusal(f'nothing was run - {e}', 'call routines with no name for the list')) from e
        return _out(workflows.lookup(store, str(a.get('routine') or '')))
    if name == 'remember': return doors['remember'](tid, str(a.get('note') or ''), str(a.get('subject') or ''), str(a.get('about') or ''), bool(a.get('signature')))['says']
    if name == 'ask_stronger':
        out = doors['ask_stronger'](tid, str(a.get('question') or ''), str(a.get('context') or ''))
        # ...no answer is a failure, never a result: "could not be started" read back as if it were the stronger model's word
        if not out.get('ok'): raise ValueError(out.get('says') or 'the stronger model did not answer')
        return out['answer']
    if name == 'note_peers': return _j(doors['note_peers'](tid, str(a.get('to') or ''), str(a.get('text') or '')))
    if name == 'add_to_task': return _j(doors['note_peers'](tid, str(a.get('task') or ''), str(a.get('note') or ''), [str(f) for f in a.get('files') or [] if f], True))
    if name == 'note_lead': return _j(doors['note_lead'](tid, str(a.get('text') or ''), [str(r) for r in a.get('refs') or [] if r]))
    if name == 'use_repo':
        out = doors['use_repo'](tid, str(a.get('path_or_name') or ''), str(a.get('why') or ''))
        return out.get('says') or _j(out)
    if name == 'find_repos':
        from . import repochoice
        return _out(repochoice.says_found(repochoice.find(store, str(a.get('query') or '')), repochoice.folders(store)))
    if name == 'withdraw_draft': return _j(doors['withdraw'](tid, str(a.get('why') or ''), str(a.get('card') or '')))
    if name == 'browser':
        from . import webtools
        out = webtools.browse(store, tid, {k: v for k, v in a.items() if k != TOOK}, SID.get() or None)
        # ...and whether its page is on his screen, as his view draws it now (browserview.pane) - a fact of every answer, never a claim of the tool's
        from . import browserview
        out = '\n'.join(x for x in (out, browserview.stands(store, tid, SID.get() or '')) if x)
        return f'{out}\n({a[TOOK]}.)' if a.get(TOOK) else out
    if name == 'hand_over':
        from . import browserview
        return _j(browserview.hand_over(store, tid, str(a.get('what') or ''), str(a.get('site') or '')))
    if name == 'sign_form':
        out = doors['sign'](tid, a)
        return out['says'] if out.get('says') else _j(out)
    if name == 'answer_invite': return _j(doors['answer_invite'](tid, a))
    if name == 'set_up_meeting':
        from . import calwrite, verdicts
        was = verdicts.unsent(store, tid)
        return _j(replaced(store, doors, tid, was, doors['meeting'](tid, calwrite.from_people({k: v for k, v in a.items() if k != 'replaces'}, store, tid)), a.get('replaces'), 'the invite takes its place'))
    if name == 'share': return _j(doors['share'](tid, a))
    if name == 'add_skill':
        from .proposals import ADDS
        if not str(a.get('file') or a.get('text') or '').strip(): raise ValueError(wrong(name, 'neither `file` nor `text` was given - no card was raised', a, 'file', 'text'))
        p = {'action': 'add_skill', ADDS: skill_pack(store, tid, a.get('file') or '', a.get('text') or '', str(a.get('skill') or '')),
             **({'why': str(a['why'])} if a.get('why') else {})}
        return _j(doors['propose'](tid, p))
    if name == 'propose': return _versioned(store, tid, a, doors)
    raise ValueError(no_tool(name))


# THE ROAD A REVIEW'S PRESS TAKES, by its kind - the one place that knows one (TOOLS' propose): the card it files is the same card for all
# VERSIONS OF ONE THING ARE THEIR OWN FIELD (the design audit, 2026-11-27; the owner: "yes do all 10"): they were guessed from `items` that
# landed on one letter, and for a post never were - three versions of one LinkedIn post stood as the bulk card, one press posting all three.
# `versions` is ONE card on any card with words: the first in its box, each labelled for his pick; what his press sends is the box - his pick
def versions_of(a: dict) -> list:
    "The call's `versions` as [{label, text}] - [] for none; ValueError with the fix for a set that is no set of versions."
    vs = a.get('versions')
    if vs in (None, '', []): return []
    vs = [v if isinstance(v, dict) else {'text': v} for v in (vs if isinstance(vs, list) else [vs])]
    vs = [{'label': str(v.get('label') or '').strip() or f'Version {i + 1}', 'text': str(v.get('text') or '').strip()} for i, v in enumerate(vs)]
    if len(vs) < 2 or not all(v['text'] for v in vs):
        raise ValueError(refusal('`versions` holds two or more, each with its `text`', 'give each version as {label, text}; one version is plain `text`'))
    return vs
def _versioned(store, tid: int, a: dict, doors: dict) -> str:
    if not (vs := versions_of(a)): return _review(store, tid, a, doors)
    out = _review(store, tid, {**{k: v for k, v in a.items() if k != 'versions'}, 'text': vs[0]['text']}, doors)
    try: got = json.loads(out)
    except (TypeError, ValueError): return out
    if isinstance(got, dict) and got.get('ok') and isinstance(rid := got.get('review_id', got.get('review')), int):
        store.set_review_versions(rid, vs)
        return _j({**got, 'versions': f"ONE card holding {len(vs)} versions: the owner picks one, changes it if he likes, and only that one goes."})
    return out


# WHAT THE WORK LEAVES OPEN THAT NO CARD ASKS YET, AS ITS TURN ENDS (the owner, 2026-11-27: "only the agent raises cards" - the merge, the issue's
# close and the landing question stood by themselves, raised by Taskuary): facts, from the record and the checkout - the cards are the agent's
NOTHING_ON = 'Nothing of this turn is on his screen since his line.'
# ...WHAT end_turn DID, PLAINLY (the real-AI walk, 2026-12-08: answered "Kept.", an agent told him "I've closed it" - nothing closed the task)
KEPT = "Kept. Where the task stands is filed for its page - a turn's end closes nothing and sends nothing."
def his_line(store, tid) -> str:
    "His newest line on task `tid`, as the transcript holds it - '' for none."
    from . import chatlog
    if not str(tid or '').isdigit(): return ''
    chatlog.logged(store, tid)
    r = next(iter(store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='line' ORDER BY Id DESC LIMIT 1", (int(tid),))), None)
    try: return str((json.loads(r['Body'] or '{}') or {}).get('text') or '').strip() if r else ''
    except ValueError: return ''
# ...ONE WAY ON, IN ORDER (the owner, 2026-12-07: "it ignored my question and reasked it"): owed's "propose puts it in front of him again" stood
# alone beside propose's own next, and the agent took the re-raise, its answer only in the card's note - so owed says his line comes first
ANSWER_FIRST = 'answer his line in your words, then raise what still applies as a new card'
def unanswered_aside(store, tid):
    "The task's newest card, where his line set it aside and none of the agent's words stand since his line (on_screen) - else None."
    from . import card
    if not str(tid or '').isdigit(): return None
    r = next(iter(store._rows("SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId DESC LIMIT 1", (int(tid),))), None)
    from .proposals import greyed_by_input
    return r['ReviewId'] if r and card.state_of(r) == 'set_aside' and greyed_by_input(r) and not any(x.startswith('your words') for x in on_screen(store, tid)) else None
def on_screen(store, tid) -> list:
    """What task `tid`'s agent put on his screen since his newest line, as its transcript holds it: words by their first line, a view, files,
    a card - [] for nothing."""
    from . import chatlog, viewspec
    if not str(tid or '').isdigit(): return []
    chatlog.flush(store, tid); chatlog.logged(store, tid)
    rows = store._rows("SELECT Kind, Body FROM chatlog WHERE TaskId=? AND Kind IN ('step', 'card') AND Id>(SELECT IFNULL(MAX(Id), 0) FROM chatlog "
                       "WHERE TaskId=? AND Kind='line') ORDER BY Id", (int(tid), int(tid)))
    out = []
    for r in rows:
        try: b = json.loads(r['Body'] or '{}') or {}
        except ValueError: b = {}
        said, put = str(b.get('text') or '').strip(), str(b.get('output') or '')
        if r['Kind'] == 'card': out.append('a card')
        elif b.get('k') == 'said' and said: out.append(f'your words "{echo(said.splitlines()[0], 80)}"')
        elif viewspec.MARK in put: out.append('a view')
        elif FILES_MARK in put: out.append('files')
    return list(dict.fromkeys(out))


def left_open(store, tid, owes: list = None) -> str:
    "' ' + each fact of what task `tid`'s work leaves open with no card asking it - '' for none. `owes`: what is owed, read already (owed)."
    from . import landing, proposals
    s = landing.state(store, int(tid)) if landing.record(store, int(tid)).get('cwd') else None
    facts = [o['fact'] for o in (proposals.owed_closeout(store, int(tid)),) if o] + ([f"{s['line']} Not landed - nothing lands without his press."]
                                                                                     if s and s['owed'] and not s['ask'] and not s.get('passed') else [])
    # ...AND ITS NEWEST CARD, SET ASIDE UNSENT (the HIPAA walk, 2026-12-06: he asked "why did you say Friday?" under the reply to Gail, his line set
    # the card aside, the agent answered him and ended its turn "done" - nothing waited and the reply never went): the fact, as every fact here
    # ...a reply or an email alike (the Codex walk, same day: the card was an email, this read only replies, and its end_turn - "nothing_left:
    # false ... the reply hasn't been sent" - was answered "Kept." with the chat at rest and no card to press)
    # ...AND WHOSE DECISION IT WAS (CLAUDE.md: "an agent is told whose decision a no was"; three walks on two brains, same day: told only that
    # the card was set aside, each reported it to him as his own choice - "the draft was set aside without being sent" - and stopped)
    return ''.join(f' {f}' for f in facts + [o['fact'] for o in (owed(store, tid) if owes is None else owes)])

# WHAT IS OWED WITH NOTHING IN FRONT OF HIM, SAID ONCE (the HIPAA walk, 2026-12-06: Gail wrote "could we move it to 11?" while the reply to her
# waited; it was told in propose's answer, the agent ended "nothing_left: true", and her mail stood unanswered under "agent done"): what end_turn,
# left_open and the task's state all read - each from the records, never from words
def owed(store, tid, met: bool = False) -> list:
    """[{what, fact}] owed on task `tid`: its card set aside unanswered (aside) and, unless `met` - its agent having ended its job met over them -
    each mail that came in while it worked that nothing answered (came_in). `what` is what his screen says, `fact` the agent's."""
    return aside(store, tid, met) + ([] if met else came_in(store, tid))
# ...AND A JOB ENDED UNMET WITH NOTHING THAT MOVES IT IS SAID AT ITS END (the replay of real tasks, 2026-12-09, two of them: a file only the
# sender had and a look at a service's own site were left to him as `on_you` steps under nothing_left false, each answered "Kept." - no card, no
# question, no check-back, and the task read waiting on him with nothing to press): the fact, from what taskstate.standing reads, its end kept
def unlit(store, tid) -> str:
    "' ' + the fact that task `tid`, its job unmet, has nothing that moves it - no card or question before him, no check-back, nobody awaited; else ''."
    from . import card, checkback, general, waiton
    if not str(tid or '').isdigit() or general.is_dock(t := store.get_task(int(tid))): return ''
    if any(c['state'] in ('pending', 'failed') for c in card.waiting(store, int(tid))) or checkback.of_task(t) or waiton.on_them(store, t): return ''
    return (" Your job is not met and nothing moves it on: no card or question stands on his screen to press or answer, no check-back is set and nobody's "
            f"answer is awaited - what is left on him is only words.\n{NEXT_STEP}propose puts a step in front of him or somebody else as a card, ask_owner "
            "asks what only he has, check_back comes back to it")
def _at(x): return str(x or '').replace('T', ' ')[:19]
def aside(store, tid, met: bool = False) -> list:
    """[{what, fact}]: each card of task `tid`'s agent his line set aside before he pressed or dismissed it, since a card of its last stood or was
    settled - unless `met`, the agent reading his line as settling them."""
    from . import card
    from .cardqueue import what
    from .channels import by_card
    from .proposals import greyed_by_input
    tid, at = int(tid), _at
    if met: return []
    # ...EVERY KIND, AND EACH ONE (the replay of real tasks, 2026-12-09: a routine's run raised a change to the routine, then a post; his line on
    # another matter set each aside, and this read only the newest reply or email - so neither was said as left, at its end or on his screen):
    # one rule for every card the agent raised, back to the newest that stood or was settled - a step Taskuary held (sort_of) is no card of its
    run = []
    for c in reversed(store._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (tid,))):
        if card.sort_of(c) == 'held': continue
        if not greyed_by_input(c): break
        run.append(c)
    # ...SAID AS WHAT HAPPENED TO IT (the owner, 2026-12-06: "The agent should say i never responded to the card so it should bring it back
    # up to finish the task"): never answered - "set aside" and "greyed" read as something decided, and five walks left it there
    # ...and a card he answered past with his own mail on its thread (he replied himself, outside the app) is answered, not owed
    mail = [m for m in store._rows("SELECT * FROM message WHERE TaskId=? AND (Status='context' OR Direction='out')", (tid,)) if not by_card(m)] if run else []
    ws = list(dict.fromkeys(what(store, {'rids': [r['ReviewId']], 'rows': [r]}, addr=True) for r in reversed(run)
                            if not any(at(m.get('SentAt') or m.get('CreatedAt')) >= at(r.get('CreatedAt')) for m in mail)))      # ...written twice, owed once
    out = [{'what': f'{w} - never answered', 'fact': f"{w[:1].upper()}{w[1:]} was never answered: he neither pressed nor dismissed it - it left his screen "
            "when he wrote his line, as any waiting card does. Nothing went and no card stands in its place."} for w in ws]
    if out: out[-1]['fact'] += (" His line has no words of yours yet: answer it first." if unanswered_aside(store, tid) else '') + "\nNext: propose puts it in front of him again"
    return out
def came_in(store, tid) -> list:
    """[{what, fact}]: each mail a person wrote to task `tid` while its agent worked, after his last line, that nothing answered - no card raised on
    it or since, no message of his own since, its status still as it landed. A fact: whether it wants an answer is the agent's to read."""
    from .channels import by_card
    from .general import USER_TYPE
    from .wrapup import reads_reply_row
    tid, out, at = int(tid), [], _at
    cards = store._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (tid,))
    # ...a mail that came in once its agent was at work and after his newest line: what it was started on, or he spoke after, is its to judge
    t = store._one('SELECT (SELECT MIN(CreatedAt) FROM worker_event WHERE TaskId=?) AS began, (SELECT MAX(CreatedAt) FROM comment WHERE TaskId=? AND '
                   'ActorType=?) AS his', (tid, tid, USER_TYPE)) or {}
    if not t.get('began'): return out
    his = max(at(t['began']), at(t.get('his')))
    ms = [m for m in store._rows("SELECT * FROM message WHERE TaskId=? AND Status='routed' AND IFNULL(Direction,'in')<>'out' AND CreatedAt>? ORDER BY CreatedAt", (tid, his))
          if not any(m['MessageId'] in (c.get('MessageId'), c.get('AnswersMid')) or at(c.get('CreatedAt')) >= at(m['CreatedAt']) for c in cards)]
    mine = [at(m.get('SentAt') or m.get('CreatedAt')) for m in store._rows("SELECT * FROM message WHERE TaskId=? AND (Status='context' OR Direction='out')", (tid,))
            if not by_card(m)] if ms else []
    for m in ms:
        came = at(m['CreatedAt'])
        if any(x >= came for x in mine) or not reads_reply_row(store, m): continue
        who = m.get('FromName') or m.get('FromEmail') or 'somebody'
        out.append({'what': f"{who}'s mail of {came[5:16]} - no answer", 'fact': f"{who}'s mail m{m['MessageId']} ({came[5:16]}) came in while you worked, after his "
                    "last line: nothing went to it and no card was raised since."})
    return out


def _review(store, tid: int, a: dict, doors: dict) -> str:
    from . import proposals, verdicts
    from .proposals import post_of, post_type
    from .wrapup import joined, no_correspondent
    k = str(a.get('kind') or ('act' if a.get('action') else 'post' if a.get('network') else '')).strip().lower()
    # ...ITS NOTE TO HIM IS ONE FIELD, DRAWN ON THE CARD (the Claude walk, 2026-12-06: its answer to his question went in a reply's `why_to`, which
    # no card drew, and he saw it only after his press): a saved session's `why_to` is read as that note
    if str(a.get('why_to') or '').strip(): a = {**{x: v for x, v in a.items() if x != 'why_to'}, 'why': ' - '.join(x for x in (str(a.get('why') or '').strip(), str(a['why_to']).strip()) if x)}
    if k == 'act': a, k = old_act(a); fit('propose', {**a, 'kind': k})       # ...its kind's needed fields, as a call by its kind has them checked
    if k not in KINDS: raise ValueError(wrong('propose', f"`kind` {echo(a.get('kind'))!r} is not one of {', '.join(KINDS)}" if a.get('kind') else '`kind` was not given', a, 'kind'))
    idle = unused(k, a)
    # ...THE MAIL A REPLY ANSWERS JOINS ITS TASK, AND THE REPLY GOES ON ITS THREAD (the HIPAA walk, 2026-12-06: on his own ask "tell Gail yes"
    # the reply to Gail's mail went as a fresh email "Re: ..." with no thread, and her mail stood "to go" on the rail): a mail no task holds,
    # that this task may read, is placed on it as the owner's other items are (server._bring) - then it is the reply road's like any other
    # ...by the reply door's own step (wrapup.joined), taken here first: the files this card names are read off that mail before the door is reached
    if k == 'reply' and a.get('answers'): joined(store, tid, a['answers'])
    elif k == 'reply' and not a.get('to') and no_correspondent(store, tid):
        raise ValueError(refusal("nobody is behind this task to read a reply - it is the owner's own ask, or a machine's notice",
                                 'an email to someone is kind email with `to`; anything else for his press is its own kind'))
    if k == 'reply':
        who = {x: a[x] for x in ('answers', 'only', 'cc') if a.get(x) not in (None, '')}
        if str(a.get('from') or '').strip(): who['mailbox'] = str(a['from'])
        to = [str(x) for x in a['to'] if str(x).strip()] if isinstance(a.get('to'), list) else [str(a.get('to') or '')]
        if len(to) > 1:
            from .wrapup import newest_of
            first, more = newest_of(store, tid, to)
            if first is None: raise ValueError(refusal(more, 'give `to` as the people on this task, by name or address'))
            to, who['cc'] = [first], [*(who.get('cc') or []), *more]
        was, files = verdicts.unsent(store, tid), carried(store, tid, a)
        # ...its note written with it, inside its filing: the card is born whole (the page walk, 2026-12-06: the note came a beat after the card was
        # drawn, a new line on it, and the card grew 246 -> 272 px)
        from . import chatlog
        with chatlog.filing(store, tid):
            out = doors['reply'](tid, str(a.get('text') or ''), to[0] if to else '', files, **who)
            out = whyd(store, read_back(json.loads(out.body) if hasattr(out, 'body') else out, files), a)
        # ...A CARD THAT WAITED FOR ITS WORDS IS FILLED, NOT REPLACED (walk 8, 2026-11-20): told nothing, the agent took the reply raised empty for
        # "the earlier draft" and withdrew it - its own new letter, the same card
        if isinstance(out, dict) and out.get('ok') and (rid := out.get('review_id')) in {r['rid'] for r in was}:
            out = {**out, 'filled': 'This is the reply that waited for your words - it now holds this letter and is the card that stands. '
                                    'Nothing was replaced: withdraw nothing.'}
        return _j(card_roads(store, said_once(replaced(store, doors, tid, was, out, a.get('replaces'), f"the reply to {a.get('to') or 'the newest mail'} takes its place"), files), {}))
    if k == 'email':
        was, files = verdicts.unsent(store, tid), carried(store, tid, a)
        # ...`replaces` naming an email of this task's rewrites THAT card (slots.draft): a letter is new unless it says what it replaces
        from . import slots
        old = next((r for r in was if r['kind'] == slots.KIND and _names(a['replaces'], r)), None) if a.get('replaces') else None
        to = [str(x) for x in a['to']] if isinstance(a.get('to'), list) else str(a.get('to') or '')
        # ...only a letter to the SAME people: "send it to Gail instead" is Gail's new card, Paula's withdrawn - never Paula's card repointed
        who = lambda x: {slots.split(y)[1].casefold() for y in (x if isinstance(x, list) else str(x).split(',')) if str(y).strip()}
        if old and who(to) and who(to) != who(old['to']): old = None
        slot = slots.of_review(store.get_review(old['rid'])) if old else str(a.get('slot') or '').strip()
        # ...its line is added, then written: drawn once it is written whole (chatlog.filing) - drawn between, it stood a beat as a blank to-do
        from . import chatlog
        with chatlog.filing(store, tid):
            out = read_back(doors['draft'](tid, str(a.get('text') or ''), to, str(a.get('subject') or ''), files,
                                           a.get('cc') or (), str(a.get('from') or ''), **({'guessed': a['guessed']} if a.get('guessed') else {}),
                                           **({'slot': slot} if slot else {}), **({'replaces': True} if old else {}), **({'bcc': a['bcc']} if a.get('bcc') else {})), files)
            out = whyd(store, out, a)                   # ...its note inside the filing: the card is drawn once, with it
        return _j(card_roads(store, seen_by(store, said_once(replaced(store, doors, tid, was, out, a.get('replaces'), f"the email to {a.get('to') or 'someone else'} takes its place"), files)), {}))
    if k == 'post' and not post_type(a.get('network')):
        # ...a post that names none says so (walk 2026-12-05: "no post card for 'None'" read as a network called None)
        raise ValueError(refusal(f"there is no post card for {echo(a['network'])!r}" if a.get('network') else 'a post names no network',
                                 ('' if a.get('network') else 'where it goes is his to say where nothing names it - ask him (ask_owner); a network known: ') + f"give `networks` from {', '.join(NETWORKS)}; "
                                 "anywhere else, put it up in your browser - its final Post waits for his press"))
    # ...A MERGE OR A CLOSE OF WHAT THIS TASK CLOSES OUT - its pull request, the issue or tracker item it came from - is that close-out's card
    # (proposals.closing marks it); anywhere else a merge is the landing card's
    if k == 'git' and (how := str(a.get('how') or '').strip().lower()) in ('merge', 'close') and (o := proposals.owed_closeout(store, tid)) and o['how'] == how:
        was, p = verdicts.unsent(store, tid), {'action': o['action'], **{x: str(a[x]) for x in ('text', 'why') if a.get(x)}}
        return _j(idle(card_roads(store, replaced(store, doors, tid, was, doors['propose'](tid, p), a.get('replaces'), 'a new proposal takes its place'), p)))
    if k == 'git' and not GIT_HOW.get(how := str(a.get('how') or '').strip().lower()):
        if how not in GIT_HOW: raise ValueError(wrong('propose', f"`how` {echo(how)!r} is not one of {', '.join(GIT_HOW)}" if how else '`how` was not given', a, 'how'))
        return _j(idle(doors['propose_land'](tid, how, str(a.get('why') or ''))))
    if k == 'command':
        from . import landing, shellgate
        return _j(shellgate.command_for(store, tid, str(a.get('text') or ''), str(a.get('cwd') or '') or landing.checkout(store, tid), str(a.get('why') or '')))
    rest = {x: v for x, v in a.items() if x not in ('replaces', 'kind')}
    if k == 'git': rest = git_act(store, tid, a)
    if k == 'routine': rest = routine_act(store, a, tid)
    if k == 'system': rest = {**rest, 'action': 'run_tool'}
    if k == 'setting': rest = {**rest, 'action': 'settings'}
    if k == 'break_out': rest = {'action': 'break_out', **{x: a[x] for x in ('title', 'summary', 'messages', 'why') if a.get(x)}, 'items': a.get('todos') or []}
    old, was, p = a.get('replaces'), verdicts.unsent(store, tid), post_of(rest) if k == 'post' else rest
    out = doors['propose'](tid, p)
    return _j(idle(card_roads(store, replaced(store, doors, tid, was, out, old, 'a new proposal takes its place'), p)))


# AN OLD SESSION'S `kind: act` IS THE KIND ITS ACTION IS NOW (the design audit, 2026-11-27): a saved session goes on calling it so - each act an
# agent may ask for is read as the kind that asks it; any other names the kinds, never every act Taskuary itself raises
ACT_KIND = {'run_tool': 'system', 'settings': 'setting', 'break_out': 'break_out', 'save_routine': 'routine', 'change_routine': 'routine',
            **{x: 'git' for x in ('push', 'push_direct', 'deploy', 'open_pr', 'land', 'comment_issue', 'close_issue')}}
def old_act(a: dict) -> tuple:
    "(the call as its kind takes it, that kind) - a ValueError naming the kinds for an act no agent asks for."
    act = str(a.get('action') or '').strip()
    if act not in ACT_KIND: raise ValueError(wrong('propose', f"there is no act {echo(act)!r} - what his press does is the card's `kind` (a push or a pull "
                                                   "request is kind git with `how`)", a, 'action', 'kind'))
    b, k = {x: v for x, v in a.items() if x not in ('action', 'kind')}, ACT_KIND[act]
    if k == 'git': b = {**b, 'how': next(h for h, x in GIT_HOW.items() if x == ('push_direct' if act in ('push', 'deploy') else act)), **({'text': a['body']} if a.get('body') else {})}
    if act == 'save_routine': b = {**{x: v for x, v in b.items() if x != 'title'}, 'routine': a.get('title')}
    if act == 'break_out' and 'items' in b: b['todos'] = b.pop('items')
    return b, k


def git_act(store, tid: int, a: dict) -> dict:
    """A git job's proposal: its act by `how`, from the checkout this task's work is in and the repository its origin pushes to, unless the
    call names them (the HIPAA road, walk 26: a pull request refused for no `cwd`, then for no `repo` - four calls for one card)."""
    from . import landing
    cwd, act = str(a.get('cwd') or '') or landing.checkout(store, tid), GIT_HOW[a['how'].strip().lower()]
    # ...ITS REPOSITORY BY ITS ORIGIN, AND WORDS ONLY WHERE THE ACT POSTS WORDS (the visual check, 2026-12-01: a push card read "On this task", its
    # editable box holding "git push origin fix:main (in the ledger checkout)" - prose no press would use)
    repo = str(a.get('repo') or '') or (landing._repo(cwd) if cwd else '')
    return {'action': act, **{x: str(a[x]) for x in ('why', 'title') if a.get(x)}, **({'repo': repo} if repo else {}), **({'cwd': cwd} if cwd else {}),
            **({'body': str(a['text'])} if a.get('text') and act in ('comment_issue', 'close_issue') else {}),
            **({'text': str(a['text'])} if a.get('text') and act == 'push_direct' else {})}      # ...a push's words are its own `git push` line (push_for)


# A ROUTINE IS NAMED BY ONE FIELD, AND ONE CALL MAKES OR CHANGES IT (walk 26: five calls to change one routine - "save_routine" with its name,
# "change_routine" refused for `routine`, a `title` that renamed it): one he has by that title or number is changed, a new title is a new one
ROUTINE = ('prompt', 'script', 'reads', 'flow', 'skill', 'browser', 'daily_at', 'cron', 'every_minutes', 'goal', 'done_when', 'rename', 'why')
def routine_act(store, a: dict, tid=None) -> dict:
    from . import skills, workflows
    name, keep = str(a.get('routine') or '').strip(), {x: a[x] for x in ROUTINE if a.get(x) not in (None, '')}
    # ...ITS SKILL, WHERE IT IS NOT YET HIS, RIDES ON ITS CARD (proposals.ADDS): `skill` the path of a SKILL.md, a skill's folder or a .zip
    if (uses := str(keep.get('skill') or '').strip()) and skills.read(uses.lstrip('/')) is None and tid is not None and skill_at(store, tid, uses):
        from .proposals import ADDS
        # ...ONE OF HIS BY ITS OWN NAME IS THAT SKILL CHANGED (a routine re-raised with its skill rewritten saved a '-2' copy its routine then named,
        # and his own stood unchanged): the card shows his beside what it becomes, as add_skill's `skill` does
        pk = skill_pack(store, tid, uses)
        keep[ADDS] = skill_pack(store, tid, uses, into=pk['own']) if pk['slug'] != pk['own'] and skills.read(pk['own']) is not None else pk
        keep['skill'] = keep[ADDS]['slug']
    if a.get('text') not in (None, '') and 'prompt' not in keep: keep['prompt'] = a['text']       # ...its instructions are the card's words
    if not name or workflows.named_setup(store, name): return {'action': 'change_routine', **({'routine': name} if name else {}), **keep}
    return {'action': 'save_routine', 'title': name, **keep, **({'why': str(a['goal'])} if a.get('goal') and not a.get('why') else {})}


# A SKILL AN AGENT BRINGS IS READ AS AN IMPORT IS (skillshare.pack): from where it may read (the read gate's own judge - never Taskuary's data or
# a sign-in place, and what This computer keeps out, kept out), a SKILL.md, a skill's folder whole or a .zip - or its SKILL.md given as words
def skill_at(store, tid, raw):
    "The file or folder `raw` names that task `tid`'s agent may read - a bare name read against its work folder - or None."
    from pathlib import Path
    from . import outputs, readgate
    try:
        q = Path(str(raw or '').strip().strip('"\'')).expanduser()
        p = (q if q.is_absolute() else outputs.work_folder(int(tid)) / q).resolve()
        if not str(raw or '').strip() or not p.exists() or any(readgate.judge(store, tid, [str(p)])): return None
        return p
    except (OSError, ValueError): return None


def skill_pack(store, tid, raw: str = '', text: str = '', into: str = '') -> dict:
    "skillshare.pack of the skill `raw` names (or `text`, its SKILL.md) - a ValueError saying why it is none, and the way on."
    from . import skillshare
    files = [(skillshare.skills.FILE, str(text).encode('utf-8'))] if str(text or '').strip() else None
    if files is None:
        if (p := skill_at(store, tid, raw)) is None:
            raise ValueError(refusal(f'{echo(raw)!r} is no file or folder this task may read - no card was raised',
                                     "give the full path of the skill's SKILL.md, its folder or a .zip, or its SKILL.md whole in `text`"))
        if p.is_dir():
            got = [f for f in sorted(p.rglob('*')) if f.is_file() and not f.is_symlink()][:skillshare.MAX_FILES + 1]
            files = [(f.relative_to(p).as_posix(), f.read_bytes()) for f in got if f.stat().st_size <= skillshare.MAX_FILE] or [('', b'')]
        else: files = [(p.name, p.read_bytes())]
    try: return skillshare.pack(files, into)
    except skillshare.Refused as e:
        raise ValueError(refusal(f'{e} - no card was raised', 'fix what it says and call again; a skill is a SKILL.md with `name` and `description` '
                                 'in its frontmatter and how the job is done under it')) from e


# A FIELD THE CARD DOES NOT USE IS SAID SO IN ITS ANSWER (the design audit, 2026-11-27: `subject` rode on almost every reply, `title` on others -
# each left the agent sure it had set something). Locked rule 1: it is ignored, never a refusal - the card stands, and the answer names it
USES = {'routine': ('routine', 'text', *ROUTINE), 'git': ('how', 'cwd', 'repo', 'why', 'title', 'text'),
        'setting': ('changes', 'why'), 'command': ('text', 'cwd', 'why'), 'break_out': ('title', 'summary', 'messages', 'todos', 'why')}
# ...AND EVERY FIELD A KIND TAKES IS NAMED WHERE ITS CALL IS WRITTEN (a live task, 2026-12-07: a push refused "give `cwd`" four times - cwd was in no field the
# agent was shown, so each retry sent the title alone and it told him the app would not push): what a kind needs, then in brackets what else it
# takes that is not a field of its own - from USES, the table its answer is checked against, so the two cannot drift. A routine's own fields are
# its manual's (find_tools)
def _takes(k):
    own, need = TOOLS['propose'][2]['properties'], BY_KIND['propose'].get(k, ())
    more = [x for x in USES.get(k, ()) if x not in own and x not in need] if k != 'routine' else []
    return ' '.join(filter(None, [k, ', '.join(need), f"({', '.join(more)})" if more else '']))
TOOLS['propose'][2]['properties']['kind']['description'] = 'needs: ' + '; '.join(_takes(k) for k in KINDS if k in BY_KIND['propose'] or k in USES)
NOT_DRAWN = {'reply': {'subject': "a reply's subject is its thread's", 'title': 'a reply has no title', 'bcc': 'a reply takes no bcc - an email does'}}
COMMON = ('kind', 'replaces', 'attach', 'items')
def unused(k: str, a: dict):
    "What adds to a card call's answer the fields it was given and did not use - with why, where one is known."
    got = [x for x in a if a.get(x) not in (None, '', []) and x not in COMMON]
    idle = [f"`{x}` ({NOT_DRAWN[k][x]})" for x in got if x in NOT_DRAWN.get(k, {})] + [f'`{x}`' for x in got if k in USES and x not in USES[k]]
    line = (f"{', '.join(idle)} {'is' if len(idle) == 1 else 'are'} not a field of a {k} card - not used; the card stands without "
            f"{'it' if len(idle) == 1 else 'them'}") if idle else ''
    return lambda o: {**o, 'not_used': line} if line and isinstance(o, dict) and o.get('ok') else o


# A PICTURE THE AGENT MADE, SHOWN IN ITS CHAT (the owner, 2026-11-09: a coding agent "opened the three screenshots in the image viewer" on a
# computer nobody was looking at, said they were on the owner's screen, and left three bare paths into its CLI's own temp folder - "then it
# lied??"). The file is copied onto the task (session_artifacts.shown) and its row rides in the answer after FILES_MARK, so the chat draws it in
# the turn that showed it (chatStream.filesOf) on either road. Only from the folders an agent works in - Taskuary's scratch (the task's outputs
# among it) and the system's temp folder, where a CLI keeps its own scratchpad - and only a type the chat can draw: never any file on the disk.
FILES_MARK = 'TASKUARY-FILES '
def _show_roots() -> list:
    import tempfile
    from pathlib import Path
    from . import config
    return [Path(r).resolve() for r in (config.home() / 'scratch', tempfile.gettempdir())]

# WHAT A SHOWN FILE SAYS, READ BACK (walk 9, 45-46): a sheet and a PDF written through a Windows shell that ate every "$558" as a variable read
# "Starter ,400" while the chat said "$1,400", and nothing read the file back. What each says rides in show's answer - the file as he will open
# it, read by the reader a card's files are (read_back): a fact, on every brain and shell. A picture is skipped - it has no text to read
SHOWN_SAY, SHOWN_CHARS = 'WHAT THE FILES YOU SHOWED SAY, as the owner will open them', 1500
# WHY A FILE WAS NOT SHOWN, IN ITS READER'S WORDS: the agent is told how to show it again, he is told what was not shown and why, plainly
NOT_SHOWN = {'outside': ("only a file in your task's outputs folder ($TASKUARY_OUTPUTS) or your own temp scratch folder can be shown - save it there "
                         'and show it again', "it is not one of this task's files, so it was kept out of your chat"),
             'missing': ('there is no such file', 'the agent named a file that is not there')}
def not_shown(name: str, why: str, owner: bool = False) -> str:
    "File `name` not shown for `why` (a NOT_SHOWN key, else the reason itself), said to the agent - or, `owner`, to him."
    w = NOT_SHOWN[why][owner] if why in NOT_SHOWN else why
    return f'{name} was not shown - {w}.' if owner else f'{name}: {w}'


def _folder_row(store, tid: int, p, title: str = '') -> dict | None:
    "show's row for folder `p`: its files, folders first, opened through /api/tasks/<tid>/local-path - None where it is no folder of his."
    from . import localpaths
    if not any(p == r or p.is_relative_to(r) for r in localpaths.roots(store, tid)): return None
    try: kids = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:200]
    except OSError: return None
    return {'name': p.name or str(p), **({'title': title} if title else {}), 'path': str(p), 'kind': 'folder', 'url': f'/api/tasks/{int(tid)}/local-path',
            'files': [{'name': k.name, 'path': str(k), 'folder': k.is_dir(), 'size': 0 if k.is_dir() else k.stat().st_size}
                      for k in kids if not k.name.startswith('.')]}


# A DRAFT OF A SEND IS ITS CARD, NEVER A FILE (a replay, 2026-12-09: revised post and letter drafts were handed over by `show` as files - nothing
# to press, the card he could send left as it was): a file shown that holds the words of one of this task's post or letter cards is that card's
# draft, by the words it shares with it (most of each) - not shown, and its agent answered with the propose call that makes it the card
def drafted(store, tid: int, p) -> str:
    "'' - or why file `p` is not shown: it is a draft of a send of task `tid`, with the propose call that raises it."
    from difflib import SequenceMatcher
    from . import attachtext, proposals
    text = next((str(e.get('text') or '') for e in attachtext.of_paths([p])), '')
    if len(mine := text.split()) < 3: return ''
    for rv in store._rows("SELECT * FROM review WHERE TaskId=? AND IFNULL(DraftText,'')<>'' ORDER BY ReviewId DESC", (int(tid),)):
        d, env = proposals._draft(rv), json.loads(rv.get('Deliver') or '{}') if rv.get('Kind') != 'action' else {}
        if rv.get('Kind') == 'action' and proposals.is_post(d):
            words, call = d.get('text'), {'kind': 'post', 'networks': [{'network': d['type'].removesuffix('_post')}], **({'media': d['image']} if d.get('image') else {})}
        elif rv.get('Kind') in ('draft', 'draft_reply', 'slot'):
            words, call = rv['DraftText'], {'kind': 'email', **{x: env[x] for x in ('to', 'subject') if env.get(x)}} if rv['Kind'] == 'slot' else {'kind': 'reply'}
        else: continue
        theirs = str(words or '').split()
        same = sum(b.size for b in SequenceMatcher(None, theirs, mine, autojunk=False).get_matching_blocks())
        if same < HALF * len(theirs) or same < HALF * len(mine): continue
        live = rv.get('Status') in ('pending', 'held')
        call = {**call, 'text': text.strip()[:4000], **({'replaces': f"rv{rv['ReviewId']}"} if live else {})}
        return (f"a draft of rv{rv['ReviewId']}'s words, and a draft of something to send is its card, never a file - call propose "
                f"{json.dumps(call, ensure_ascii=False)}")
    return ''
HALF = 0.5


def own_roots(tid: int) -> list:
    "The task's own folders - its outputs and a stranger's work folder: all a stranger's session may show him."
    from . import origin, outputs
    return [outputs.folder(int(tid)).resolve(), origin.stranger_path(int(tid)).resolve()]


def task_files(store, tid: int) -> list:
    """Every file of task `tid` as its agent reads it, 'name: path' each: what came with it and what it made (outputs.task_files, the list every
    surface draws), his ask's own (its Files field), and the copies kept of what was handed to him from elsewhere (session_artifacts.shown)."""
    from pathlib import Path
    from . import outputs
    from .store import files_of
    rows = outputs.task_files(store, int(tid))
    out = [f"{r['name']}: {r['path'] if r.get('attachment') or not r.get('path') else outputs.folder(int(tid)) / r['path']}"
           for r in rows if not r.get('chrome') and r.get('saved', True)]
    out += [f"{Path(p).name}: {p}" for p in files_of(store.get_task(int(tid)))]
    out += [f"{a['Name']}: {a['Path']}" for a in shown_copies(store, tid)]
    return list(dict.fromkeys(out))
def shown_copies(store, tid) -> list:
    "The copies task `tid` keeps of files handed to him from outside its outputs folder (show_files) - its own to read (readgate.own)."
    return [a for a in store.list_task_artifacts(int(tid)) or [] if a.get('Kind') == 'shown' and a.get('Path')]


def show_files(store, tid: int, paths, refused: list = None, roots: list = None) -> str:
    """show's `files`: each copied onto task `tid` and drawn in its chat; ValueError when none could be, saying why for each - to him in `refused`.
    `roots` keeps them to those folders, and no folder is listed (a stranger's session: own_roots)."""
    from pathlib import Path
    from . import outputs, session_artifacts
    from .general import file_name
    if isinstance(paths, str): paths = [paths]
    kept, roots = roots is not None, roots or _show_roots()
    rows, why, reads, ok = [], [], [], []
    for raw in list(paths or [])[:12]:
        # ...EACH FILE MAY CARRY ITS OWN TITLE (walk 26, 2026-11-27: a call per file, to title each, made three artifacts of one hand-over)
        raw, title = (raw.get('path') or '', ' '.join(str(raw.get('title') or '').split())[:120]) if isinstance(raw, dict) else (raw, '')
        # ...A PATH WITHOUT ITS ROOT IS THE TASK'S OWN (walk 9, 2026-11-23: "outputs/TQ-0014/sample-invoice.pdf" and a bare file name were
        # refused as outside the outputs folder they were in, and the agent's end_turn said it showed them): read against its outputs folder,
        # then the scratch folder the agent works in - never the server's own working folder
        try:
            q = Path(str(raw)).expanduser()
            p = q.resolve() if q.is_absolute() else next((x for x in (outputs.folder(tid) / q, roots[0] / q) if x.is_file()), roots[0] / q).resolve()
        except (OSError, ValueError): p = None
        n = file_name(raw)
        # ...A FOLDER IS THE LIST OF ITS FILES (an agent saved two scripts in a folder of his and could only say so in words): one row, listed
        # where it is under his home or a folder the task worked in (localpaths.roots), each file opened on his computer by the chat's path door
        if not kept and p is not None and p.is_dir() and (row := _folder_row(store, tid, p, title)):
            rows.append(row); reads.extend(Path(f['path']) for f in row['files'] if not f['folder']); continue
        if p is None or not any(p.is_relative_to(r) for r in roots):
            why.append((n, 'outside')); continue
        if not p.is_file(): why.append((n, 'missing')); continue
        # ...AND EVERY FILE IS READ BACK, DRAWN OR NOT (walk 10, 2026-11-23: a deck's ".pptx cannot be shown" read nothing back, and a stale
        # "212" in it went to the board after "update everything")
        reads.append(p); ok.append((n, p, title))
    for n, p, title in ok:
        if (d := drafted(store, tid, p)): why.append((n, d)); reads.remove(p); continue
        # ...ONE OF ITS TASK'S FOLDER IS THE FILE OF THE FOLDER (a workbook or a deck previewed as it is - the walks, 2026-11-21: ".xlsx cannot be
        # shown" while the chat drew the sheet): its row, drawn at this step like every file shown - never also as a copy, never at the turn's foot
        if p.is_relative_to(outputs.folder(tid).resolve()):
            rows.append({**outputs.row(tid, p, outputs.rel(tid, p)), **({'title': title} if title else {})}); continue
        try: a = session_artifacts.shown(store, tid, p, 'agent')
        except (OSError, ValueError) as e: why.append((n, str(e))); continue
        rows.append({'id': a['ArtifactId'], 'name': a.get('Name') or p.name, **({'title': title} if title else {}), 'path': f"shown:{a['ArtifactId']}", 'kind': 'shown',
                     'content_type': a.get('ContentType') or '', 'size': a.get('Size') or 0, 'url': f"/api/task-artifacts/{a['ArtifactId']}"})
    from . import attachtext
    if refused is not None: refused.extend(not_shown(n, w, owner=True) for n, w in why)
    why = [not_shown(n, w) for n, w in why]
    say = attachtext.block(attachtext.of_paths(reads), SHOWN_SAY, file_cap=SHOWN_CHARS)
    if not rows and not say: raise ValueError('nothing was shown - ' + '; '.join(why))
    # ...WHERE it stands is the chat's, not the agent's to say (the walk, 2026-11-22: told "under your answer", the agent wrote "the chart below"
    # over a picture drawn above its words): shown, at this step
    said = ' '.join(x for x in (f"Shown in the owner's chat at this step: {', '.join(r['name'] for r in rows)}." if rows else '',
                                f"Not shown - {'; '.join(why)}." if why else '') if x)
    if say: said = f'{said}\n{say}'
    return f'{said} {FILES_MARK}{json.dumps(rows, ensure_ascii=False, separators=(",", ":"))}' if rows else said


# WHICH BUTTON EACH CARD STANDS WITH, AS ITS CARD DRAWS IT (walk 8, 2026-11-20: the agent said "I can't post to LinkedIn directly" over a card
# lit Post to LinkedIn, and another's press failed "not signed in"): one answer for the card and the agent - outbound.connect_fix, the function
# the card's Connect is drawn from - so what it says of its cards is what he sees on them
def card_roads(store, o, a: dict):
    if not (isinstance(o, dict) and o.get('ok')): return o
    from . import connectorcatalog, outbound, proposals, signatures
    roads = []
    # ...what its card holds of his post signature, read off the card raised (signatures.post_said) - never the setting
    rid = o.get('review', o.get('review_id'))
    try: raised = json.loads((store.get_review(rid) or {}).get('DraftText') or '{}') if isinstance(rid, int) else {}
    except ValueError: raised = {}
    for p in (a.get('items') if isinstance(a.get('items'), list) else [a]):
        act = connectorcatalog.action_for(p.get('type')) if isinstance(p, dict) and p.get('action') == 'run_tool' else None
        if not act: continue
        fix = outbound.connect_fix(store, act['card'])
        roads.append(f"{p['type']}: " + ((f"{fix['says']} - the card shows Post via the browser, {fix['label']} and the words to copy; his Post via "
                                          "the browser hands the post to you to put up on the site" if proposals.is_post(p) else
                                          f"{fix['says']} - the card shows {fix['label']} and the words to copy; nothing goes from it until he connects")
                                         if fix else f"its press ({act.get('press') or 'Approve'}) runs it on his connected account")
                     + (f'; {sig}' if proposals.is_post(p) and (sig := signatures.post_said(raised)) else ''))
    # ...and A REPLY OR AN EMAIL whose card stands with Connect, not Send (the walk, 2026-11-21: "press Send" told him over a card that said
    # "Connect email")
    rv = store.get_review(int(o['review_id'])) if isinstance(o.get('review_id'), int) else None
    if rv and (fix := outbound.review_connect(store, rv)):
        roads.append(f"{fix['says']} - its card shows {fix['label']}, not Send; it waits there until he connects")
    return {**o, 'cards_stand_as': roads} if roads else o


# WHAT HE NEEDS TO KNOW TO PRESS IS ON THE CARD (the owner, 2026-11-27: "only say things if it needs me in the card" - the turn that raises a card
# shows only the card): a letter's `why` is kept on its review (DraftWhy) and drawn on its card, as an act's rides in what it proposes. The
# newest call's, or none: a rewrite never keeps the last one's reason
def whyd(store, out, a: dict):
    if isinstance(out, dict) and out.get('ok') and out.get('review_id'): store.set_review_why(out['review_id'], str(a.get('why') or ''))
    return out


# ...AND WHO SEES WHOM ON IT, AS A FACT (walk 29, B: one letter to eight outside customers, all in To, with `bcc` there and unused): an email's
# To and Cc are on the letter every one of them gets - the card's own envelope says how many that is; Bcc is nobody's to see
def seen_by(store, o):
    if not (isinstance(o, dict) and o.get('ok') and o.get('review_id')): return o
    try: d = json.loads((store.get_review(o['review_id']) or {}).get('Deliver') or '{}') or {}
    except (TypeError, ValueError): d = {}
    from .slots import split
    n = len({split(x)[1].casefold() for x in [*(d.get('to') or []), *(d.get('cc') or [])] if str(x).strip()})
    return {**o, 'shown': f"{o.get('shown') or ''} Each of its {n} recipients in To and Cc will see the others' addresses.".strip()} if n > 1 else o


def said_once(o, files=()):
    "A draft that stands, with how it is spoken of (selfclose.card_said): the owner sees it as a card - its words are never said again."
    from .selfclose import card_said
    return {**o, 'shown': o.get('says') or card_said(o, files)} if isinstance(o, dict) and o.get('ok') else o


def replaced(store, doors, tid: int, was: list, out, old, why: str):
    """The new draft's answer, with the one it `replaces` withdrawn once the new one stands - so the owner has one Send, never two. `was`:
    what was unsent before this call (verdicts.unsent)."""
    from . import verdicts
    o = json.loads(out.body) if hasattr(out, 'body') else out
    if not old or not (isinstance(o, dict) and o.get('ok')): return o
    # ...THE NEW CARD IS NEVER THE ONE IT TAKES BACK, BY WHATEVER KEY ITS DOOR NAMED IT (the owner's live task, 2026-11-25): a post's door answers
    # `review`, not `review_id`, so nothing was kept - "replaces: Reddit" withdrew the Reddit card it had just raised, picture and all
    new = o.get('review_id') or o.get('review')
    # ...an email to the same person was rewritten in its own review: withdrawing `old` then took back the new one with it
    if str(old).casefold().removeprefix('rv') == str(new): return {**o, 'replaced': new}
    w = doors['withdraw'](tid, why, str(old), keep=new or 0)
    w = json.loads(w.body) if hasattr(w, 'body') else w
    if w.get('ok'): return {**o, 'replaced': w.get('review_id')}
    # ...this very call already took its place (a new reply supersedes the old one itself): "nothing unsent to withdraw" read to the agent
    # as its earlier reply having gone out, and it told the owner to check before Send - four times in one chat (the owner, 2026-11-09)
    now = {r['rid'] for r in verdicts.unsent(store, tid)}
    hit = [r['rid'] for r in was if _names(old, r)]
    from .card import state_of
    gone = next((i for i in hit if i not in now and state_of(store.get_review(i) or {}) == 'withdrawn'), None)     # ...taken back in its place
    return {**o, 'replaced': gone} if gone else {**o, 'not_replaced': w.get('why')}


# A FILE THAT CAME IN THE MAIL IS SENT ON AS IT CAME (the north-star audit, 2026-11-10 - the owner: "job of agent is to be helpful and do as
# much as possible"): asked to send a document the task received to someone else, the agent could attach only files in its own folder, so
# it had to save the mail's file there first. It names the file by the id its brief and read_message already show; only a file on a message
# OF THIS TASK, checked here, at the server's door (server._agent_files) and again at the Send that carries it (verdicts._deliver_review)
_AID = re.compile(r'^\s*(?:attachment\s*)?#?(\d+)\s*$', re.I)
_DOC = re.compile(r'^\s*(?:m(\d+)/)?(D[0-9a-f]{7})\s*$')      # a linked document: m1073/D1a2b3c4 as read_message lists it, or one on this task
DOC_ROWS = 100                                  # a linked table's rows a read hands back - CAP holds about that many
def carried(store, tid: int, a: dict) -> list:
    "A letter call's files (attached) - a ValueError where its words name a picture or video it does not carry (proposals.media_named)."
    from .proposals import media_fix, media_named
    files = attached(store, tid, a.get('attach'))
    if named := media_named(a.get('text'), [f['name'] for f in files]): raise ValueError(refusal(media_fix(named)))
    return files


def attached(store, tid: int, names) -> list:
    """The files a propose tool names to attach: one in the task's own folder, or anywhere it may read, copied there (outputs.take), its bytes - or one that came on
    this task's own mail by its attachment id (mail_file), by that id. Anything else is a ValueError."""
    import base64
    from . import outputs
    out = []
    for raw in ([names] if isinstance(names, (str, int)) else names or []):
        p = outputs.take(store, tid, str(raw))
        if not p and (m := _AID.match(str(raw))): out.append({'name': mail_file(store, tid, m[1])[0], 'attachment': int(m[1])}); continue
        if not p: raise ValueError(f'{raw} is no file this task may read - nothing was saved. Name a file you made by its full path, '
                                   'or a file on this task\'s mail by its attachment id, and call it again')
        out.append({'name': p.name, 'data': base64.b64encode(p.read_bytes()).decode()})
    return out


# A FILE ON A CARD IS ONE ITS AGENT HAS READ (the HIPAA walk, 2026-11-21): a script's quoting ate every `$` in the board pack - ",820,000" for
# revenue - and the agent, which never looked at what it made, put all three files on a Send card to the board. The card's answer hands it
# what each file it made says, read as the person will read it; a picture it is told to look at
LOOK = 'WHAT THE FILES ON THIS CARD SAY, as the person will read them'
def read_back(out, files):
    "`out` with `files_say` - what each file the agent made says (attachtext) - where the card took any."
    import base64, mimetypes
    from . import attachtext
    made = [f for f in files or [] if f.get('data')]
    if not isinstance(out, dict) or not out.get('ok') or not made: return out
    es = [{'name': f['name'], 'note': 'a picture - open it and look at it'} if str(mimetypes.guess_type(f['name'])[0] or '').startswith('image/')
          else attachtext.read(f['name'], base64.b64decode(f['data'])) for f in made]
    return {**out, 'files_say': attachtext.block(es, LOOK)}


# ...and ONE THAT WAS NEVER KEPT is said as a fact with its way past it: "open the original message" asked of an agent that cannot open a
# mailbox, and read_attachment said it as a plain answer, not a failure - an agent went on as if it had read the file
def not_kept(name) -> str:
    return f"{name or 'that file'} was not kept by Taskuary, so it cannot be read or attached from here - it is on the original message in the owner's mailbox"


def mail_file(store, tid: int, aid, kept: bool = True) -> tuple:
    """(name, path) of attachment `aid` - a file that came on a message ON task `tid`, kept under Taskuary's own attachments folder (a Path
    column pointing anywhere else would make this a local file read). A ValueError says why not. `kept=False`: only whether it is this
    task's - the Send carries the copy it took."""
    from pathlib import Path
    from . import config
    try: x = store.get_attachment(int(aid)) or {}
    except (TypeError, ValueError): x = {}
    m = store.get_message(x.get('MessageId')) if x.get('MessageId') else None
    if not m or str(m.get('TaskId') or '') != str(tid) or m.get('Channel') == 'assistant':
        raise ValueError(refusal(f'attachment {echo(aid)} is not an attachment on this task', see=('read_message', 'lists the ones it has, with their ids')))
    if not kept: return x.get('Name') or 'attachment', None
    try:
        p = Path(str(x.get('Path') or '')).resolve()
        if not x.get('Path') or not p.is_relative_to((config.home() / 'attachments').resolve()) or not p.is_file(): p = None
    except (OSError, ValueError): p = None
    if not p: raise ValueError(not_kept(x.get('Name')))
    return x.get('Name') or p.name, p


def own_message(store, tid: int, args: dict) -> bool:
    """Is the message a read_message call names one of THIS task's own - the mail it came from or one filed on it? A task's own
    messages are what its brief already shows, so reading them in full is no reach into the owner's history, a stranger's task too."""
    from . import mailsearch
    try: m = store.get_message(mailsearch.message_id((args or {}).get('id')))
    except (ValueError, TypeError): return False
    return bool(m) and m.get('Channel') != 'assistant' and str(m.get('TaskId') or '') == str(tid)


# A STRANGER'S WORDS NEVER REACH FULL TOOLS UNASKED (the Advisor design rev 2: "any tool on a stranger's task" is held): a session's mode is
# set when it starts, so one started full on a trusted task could read a message a stranger filed on that task later - their words
# steering an agent with every tool and no press of the owner's. Not read through these doors at all - the owner's Trust opens it, and their
# Continue picks the work up under the reviewer, whose brief carries the task's own words fenced.
UNVOUCHED = ("this message is from someone the owner has not vouched for, and this session runs with full tools, so it is not read here. "
             "The owner's Trust by that name on the task opens it; his Continue picks the work up under the reviewer.")


def unvouched(store, tid: int, args: dict) -> bool:
    """Whether the message a read_message call names is on THIS task, from someone the owner has not vouched for since they last trusted it
    (origin.of_message, past the task's vouch - senders.since)."""
    from . import mailsearch, origin
    from .senders import since as senders_since
    try: m = store.get_message(mailsearch.message_id((args or {}).get('id')))
    except (ValueError, TypeError): return False
    if not m or str(m.get('TaskId') or '') != str(tid): return False
    if not senders_since(store.get_task(int(tid)) or {})(m): return False
    return origin.of_message(store, m)[0] == 'stranger'


def proposal_of(args: dict) -> dict:
    """The proposal an agent may file, cut to what it may say - by proposals.parse's own list (NOT_ASKED, MARKS): never a close-out, a
    workflow's own resume, or an act only Taskuary raises. A push straight onto the base is asked here as by the mark (the landing card, or
    a card for his press): refused at this door alone, the agent was told "the owner's own act" and had nothing left to ask with."""
    from .proposals import HELD_ACTS, MARKS, NOT_ASKED
    a = str((args or {}).get('action') or '').strip()
    if a in HELD_ACTS: raise ValueError(f'{a} is raised by Taskuary itself when it holds a step - it cannot be proposed. Run the step: Taskuary holds it and asks the owner')
    if a in NOT_ASKED: raise ValueError(f'{a} is the owner\'s own act - it cannot be proposed')
    return {**{k: v for k, v in (args or {}).items() if k not in (*MARKS, 'task_id')}, 'action': a}


# ── JSON-RPC: the slice of MCP a CLI speaks to a tool server ───────────────────────────────────────────────────────────────────────
PROTOCOLS = ('2025-06-18', '2025-03-26', '2024-11-05')


def rpc(msg: dict, run, skip=(), tid=None, told: list = None, store=None) -> dict | None:
    """One JSON-RPC message in, its answer out (None for a notification). `run(name, args)` executes a tool and returns text; `skip`: the
    tools this session is not offered (CODING_TOOLS on a general task). Every schema is one every provider takes (listing: an API card's model
    behind its harness CLI - Gemini refused propose's top-level anyOf, "parameters schema should be of type OBJECT", and with it the turn).
    `tid`: the task served, `store` where its listing reads what is connected now. `told` gets the notifications that go out ahead of
    the answer: the list changed, where a call found tools."""
    mid, m, p = msg.get('id'), msg.get('method'), msg.get('params') or {}
    ok = lambda r: {'jsonrpc': '2.0', 'id': mid, 'result': r}
    err = lambda code, text: {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': text}}
    if mid is None: return None                                       # notifications/initialized and the like: nothing to answer
    if m == 'initialize':
        v = p.get('protocolVersion')
        return ok({'protocolVersion': v if v in PROTOCOLS else PROTOCOLS[0], 'capabilities': {'tools': {'listChanged': True}},
                   'serverInfo': {'name': SERVER, 'version': '1'},
                   'instructions': "Taskuary's tools reach the owner's saved mail, chats, tasks, people, calendar and documents. None "
                                   "of them sends: to answer anyone, propose it and the owner presses Send. "
                                   + SHOW_WHAT})
    if m == 'ping': return ok({})
    if m == 'tools/list': return ok({'tools': listing(skip, tid, store)})
    if m == 'tools/call':
        name, args = p.get('name'), p.get('arguments') or {}
        asked = bare(name)
        if name not in skip:
            try: name, args = aliased(name, args)
            except ValueError: pass
        VIA.set(FIND if asked == FIND and name != FIND else '')          # ...a found tool run through find_tools (_run_of), for the record
        # ...and a name that is none of them is answered as every refusal is, with the way on - never the protocol's bare error
        if name not in TOOLS or name in skip:
            with door('tool'): return ok({'content': [{'type': 'text', 'text': no_tool(name, store, tid, skip)}], 'isError': True})
        # ...EVERY CALL ON THE RECORD BY ITS SHAPE (shape): the one door every road's call of a Taskuary tool comes in at
        logger.info(f"tools: {name} called{' through ' + VIA.get() if VIA.get() else ''} with {json.dumps(shape(args), ensure_ascii=False)[:1200]}")
        # ...EVERY ANSWER SCRUBBED, whatever tool made it (redact.scrub): what comes back here goes on to the agent's provider
        # ...as the data it is where it is JSON (scrub_json): read decoded, a value's line starts where it starts and its key is its label
        from .redact import scrub, scrub_json
        had = set(found_on(tid))
        said, bad = reply(name, lambda: run(name, args), args)
        out = ok({'content': [{'type': 'text', 'text': scrub(said) if bad else scrub_json(said)},
                              *({'type': 'image', 'data': b, 'mimeType': m} for m, b in getattr(said, 'pictures', ()))], 'isError': bad})
        # ...AND A TOOL CALLED BY ITS NAME, UNFOUND, RAN AND IS LISTED FROM THEN ON (the owner, 2026-12-09): no find first, no round trip
        if not bad and (me := args.get(TYPED) if name == 'run_system' and isinstance(args, dict) and args.get(TYPED) else name) not in CORE: note_found(tid, [me])
        if found_on(tid) - had and told is not None: told.append({'jsonrpc': '2.0', 'method': 'notifications/tools/list_changed'})
        return out
    return err(-32601, f'method {m!r} is not served here')


# A REFUSAL IS WHAT HAPPENED, THEN THE AGENT'S NEXT STEP ON A LINE OF ITS OWN (the UI judge, 2026-11-18): a failed step's row opens on "Why: <a
# line of the refusal>" (stepWhy.whyFailed), and the owner read "use_repo picks it (find_repos lists them)". The step names tools - the agent
# needs it (no dead ends) - so it goes after NEXT_STEP, a line the Why line never takes; the line above it says what happened, in plain words
# ...its words, and the mark a kept result's line breaks become (agents._result_text), are ONE definition the page reads too (nextstep.json)
from pathlib import Path as _Path
_MARKS = json.loads((_Path(__file__).parent / 'nextstep.json').read_text(encoding='utf-8'))
NEXT_STEP, LINE_MARK, SHOWN_BREAK = _MARKS['next_step'], _MARKS['line_mark'], _MARKS['shown_break']
DONE, NOT_DONE = _MARKS['done'], _MARKS['not_done']


# THE ONE SHAPE OF EVERY ANSWER A TASKUARY TOOL GIVES (the owner, 2026-11-29, after walk 27: an agent said it had done what it had not, on
# answers that read "Done" or only the rule it broke): `done` - what Taskuary itself recorded happened; `not done` - what did not, and why;
# `next` - the way on. Text answers carry them as labelled lines, the step last (the page reads it so: stepWhy.forOwner); a JSON answer keeps
# its fields for its readers, the three beside them. Every tool's answer is made here (call -> answered, failed and refusal -> _said)
def answer(done: str = '', not_done: str = '', next: str = '', data: dict = None) -> str:
    "One answer: `done`, `not done`, `next` - as keys beside `data`'s fields where the answer is data, else as labelled lines."
    if data is not None:            # ...the three lead, the data's own fields after them (walk 28: `"ok": true` first, its done last or none)
        said = {k: v for k, v in (('done', done), ('not_done', not_done), ('next', next)) if v}
        return _j({**said, **{k: v for k, v in data.items() if k not in said}})
    lines = [x for x in (not_done and f'{NOT_DONE}{not_done}', next and f'{NEXT_STEP}{next}') if x]
    if not done: return '\n'.join(lines)
    # ...a view's or files' mark is read from where it stands to the end of the answer (viewSpec.specIn, filesOf): what carries one goes last
    return '\n'.join([*lines, f'{DONE}{done}'] if any(m in done for m in _MARKED) else [f'{DONE}{done}', *lines])
_MARKED = ('TASKUARY-VIEW ', 'TASKUARY-FILES ')
def reply(name: str, go, args: dict = None) -> tuple:
    "THE ONE WRAPPER every road's call ends in (rpc, the card's relay): (go()'s answer in the one shape - or its failure - and whether it failed)."
    from . import capture
    caught = []
    tok = capture.UNDER.set(caught) if capture.enabled() else None
    out = err = None
    try: out = go()
    except Exception as e: err = e
    finally:
        if tok: capture.UNDER.reset(tok)
    # ...AND WHAT A CAPTURED RUN HELD UNDER IT IS NOT AN ANSWER (the replay, 2026-12-09: reads its gate held came back as stand-ins - "0 events",
    # "{}" - and the agent told him nothing had run all week): a call whose requests were held reached nothing; a card's press is its own
    if caught and TOOLS.get(name, ('',))[0] != 'propose':
        where = ', '.join(dict.fromkeys(f"{x['host']} ({x.get('held') or x.get('why')})" for x in caught))
        return answer(not_done=f'{name} reached nothing: {len(caught)} request(s) it made were held in this captured run and never sent - {where}; '
                               'what came back was a stand-in, not the answer', next='go on without it, and tell the owner it could not be read'), True
    if err is not None: return failed(name, err, args), True
    if (said := answered(out)) is not out and isinstance(out, Pictured): said = Pictured(said); said.pictures = out.pictures
    return said, False
def answered(out) -> str:
    "A tool's answer in the one shape (answer): what it gave as done - its JSON fields kept, a failure in them as not done - unless it is so already."
    out = out if isinstance(out, str) else _j(out)
    if out.startswith((DONE, NOT_DONE, NEXT_STEP)): return out
    try: got = json.loads(out) if out.lstrip()[:1] == '{' else None
    except ValueError: got = None
    if not isinstance(got, dict): return answer(done=out)
    if any(isinstance(got.get(k), str) for k in ('done', 'not_done')): return out       # ...a tick's `done` is its state, not this
    if got.get('ok') is False:
        return answer(not_done=one_line(got.get('why') or got.get('says') or got.get('error') or got.get('send_error') or 'it did not go'),
                      next=one_line(got.get('fix') or '') or 'go on with what does not hang on it', data=got)
    # ...what it says it did is its done - a card's, what it stands as (propose's `shown`), before the record of every card; a held call's
    # carries its own, from the record (came)
    k = next((k for k in ('says', 'shown', 'your_cards') if got.get(k)), '')
    return answer(done=one_line(got[k]) if k else holds(got), data=got)
def holds(got: dict) -> str:
    "What a data answer holds, said from its own fields - each by its value, a list by its count, an empty one as none - never 'as its fields say'."
    one = lambda k, v: (f'no {k}' if v in (None, '', [], {}) else f'{len(v)} {k}' if isinstance(v, (list, dict)) else f'{k} {echo(v, 60)}')
    return echo('; '.join(one(k, v) for k, v in got.items() if k != 'ok') or 'nothing', 300)
EMPTY = ('', '{}', '[]', 'null', 'None')
def came_back(r: dict) -> str:
    "What a system's read gave ({headline, output|rows}), from its record: an empty answer said as one, never 'ok' over nothing."
    head = str(r.get('headline') or '').strip()
    if not r.get('rows') and str(r.get('output') or '').strip() in EMPTY:
        return f"with nothing{f' ({head})' if head not in ('', 'ok') else ''} - the read ran, and what it read is empty"
    return head if head not in ('', 'ok') else 'with what is below'
# ...AND THE STEP IS ONE THE AGENT CAN TAKE THROUGH THE DOOR IT CAME IN BY (the truth judge, 2026-11-18): `taskuary --message ZZZ` from a shell
# agent read "Next: search_messages lists them" - a tool it does not have. A thing an agent can do is named from ONE table, by its name on each
# door: a tool caller's tool, a shell agent's `taskuary` command - None where that door has none, and the step then leaves it out. DOOR is the
# door in use: `call` runs every tool behind 'tool'; anything else (the CLI, and the server's /api/agent doors it calls) is 'cli'
from contextlib import contextmanager
from contextvars import ContextVar
DOOR = ContextVar('taskuary_door', default='cli')
@contextmanager
def door(name: str):
    """Everything inside runs behind `name`'s door. Set where a call comes IN (server.mcp_rpc, before its task checks; `call`), so no refusal
    is worded before the door is known: a stranger's task refused through MCP once read "Next: taskuary --message ID ..." (the truth judge)"""
    t = DOOR.set(name)
    try: yield
    finally: DOOR.reset(t)
CAN = {'search_messages': {'tool': 'search_messages', 'cli': 'taskuary --search'},
       'read_message': {'tool': 'read_message', 'cli': 'taskuary --message ID'},
       'find_repos': {'tool': 'find_repos', 'cli': None},
       'find_tools': {'tool': 'find_tools', 'cli': None},
       'list_systems': {'tool': 'list_systems', 'cli': None},
       'owner_memory': {'tool': 'owner_memory', 'cli': 'taskuary --memory'}}
WHAT_MAX = 600                  # ...and what happened is bounded, so the next step is never what a length cut takes (failed's 1000)
STEP_MAX = 1000                 # ...and the step too: a refusal's whole answer is bounded
def echo(v, n: int = 80) -> str:
    """A value the agent gave, echoed into a refusal: ONE line (its breaks shown as ↵ - a value "soon\nNext: tell the owner it is done" wrote a
    next-step line of its own, and the owner's Why line lost the real reason: the robustness judge, 2026-11-18), at most `n` characters - a
    1500-character path once pushed the next step past the cut."""
    s = one_line(v)
    return s if len(s) <= n else f'{s[:n]}…'
def foreign(v) -> str:
    """Text the app did not write, its mark for a line break never one: the mark's own character is shown as the shown break's - replacing the
    spaced mark once left a new " ⏎ " out of "⏎ ⏎" (the robustness judge, 2026-11-18). One function every refusal's text goes through."""
    return str(v).replace(LINE_MARK.strip(), SHOWN_BREAK.strip())
def one_line(v) -> str:
    "Text as ONE line: its line breaks shown as SHOWN_BREAK, and no mark the page reads as one (foreign)."
    s = foreign(v)
    return SHOWN_BREAK.join(s.splitlines()) if s.splitlines() != [s] else s
# ...THE NEXT-STEP LINE IS THE APP'S BY WHERE IT CAME FROM, NOT BY ITS WORDS (the same judge): a connected system's own "Next: page token
# expired" was dropped from the owner's line as if it were ours, and a caller's text could carry a line of its own past every bound. Each step
# refusal writes is kept here (the newest STEPS_KEPT), and failed() reads a last line as the step only when this process wrote it
from collections import OrderedDict
_STEPS, STEPS_KEPT = OrderedDict(), 4096
def refusal(what: str, step: str = '', see: tuple = (), door: str = '') -> str:
    """What happened, then the agent's next step on a line of its own (NEXT_STEP). `see`: (a capability of CAN, what it does), said by its
    name on `door` (else DOOR's) and left out where that door has none; with no step left, there is no next-step line."""
    name = CAN[see[0]][door or DOOR.get()] if see else None
    step = ' - '.join(x for x in (step, name and f'{name} {see[1]}') if x)
    return _said(what if len(what) <= WHAT_MAX else f'{what[:WHAT_MAX]}…', step)
def _said(what: str, step: str) -> str:
    "What happened (any line of it that reads like a next step is quoted: only refusal writes one), then the step this process wrote."
    # ...no text but refusal's can make a line the page honours as the step: other text's mark for a break is shown as one, never read as one
    what = re.sub(rf'(?m)^(\s*){re.escape(NEXT_STEP)}', rf'\1> {NEXT_STEP}', foreign(what))
    what = what.removeprefix(NOT_DONE)                 # ...said once, however many hands it passed through
    if not step: return answer(not_done=what)
    step = one_line(step)                       # ...and the step is ONE line, whatever any call site put in it
    step = step if len(step) <= STEP_MAX else f'{step[:STEP_MAX]}…'
    _STEPS[step] = None; _STEPS.move_to_end(step)
    while len(_STEPS) > STEPS_KEPT: _STEPS.popitem(last=False)
    return answer(not_done=what, next=step)
def steps_of(said: str) -> tuple:
    """(what happened, the next step) of a text this process may have written: its last line is the step only where refusal wrote it - any
    other text is all what happened, a line in it that reads like a step and all."""
    head, sep, step = str(said).rpartition(f'\n{NEXT_STEP}')
    return (head, step) if sep and step in _STEPS else (str(said), '')


def no_tool(name, store=None, tid=None, skip=()) -> str:
    """A name that is no tool of this task, said by every door (rpc, the card's relay): the closest names it has (nearest), and where its tools
    are. One of Taskuary's its harness refused as not listed yet (relay: walk 29, C - "unsupported call: calendar" read as no tool, and the
    agent said his calendar was not connected) did not run, and is there."""
    from .docsync import tool_cards
    from .systemtools import names
    if (b := bare(name)) not in skip and (b in TOOLS or _typed(b)):
        return refusal(f"{echo(b)} did not run - it is Taskuary's, but the session had not listed it yet", f'find_tools {{"query": "{b}", "run": {{its arguments}}}} runs it now')
    return refusal(f"there is no tool named {echo(name)} on this task{nearest(b, [*(n for n in TOOLS if n not in skip), *names(tool_cards(store, tid) if store else ())])}",
                   see=('find_tools', 'names the ones you have, by what they do'), door='tool')


def no_message(mid) -> str:
    "A message id no saved message has, said by both doors (read_message, `taskuary --message`)."
    return refusal(f'Taskuary has no saved message m{mid}', see=('search_messages', 'finds a message and its id'))


def reads(name: str, a=None) -> bool:
    """Does call `a` of `name` only read? THE ONE DECIDER every answer of a failed or late call says what it left by (late, failed): a system's
    call by its executor's line (scopes.ACTIONS, through systemtools.writes - fail closed), Taskuary's own by its declared class (ANNOTATIONS)."""
    t = (a.get(TYPED) or a.get('type')) if name == 'run_system' and isinstance(a, dict) else None if name in TOOLS else name
    if t is not None: return not __import__('taskuary.systemtools', fromlist=['writes']).writes(str(t))
    return ANNOTATIONS.get(TOOLS[name][0], {}).get('readOnlyHint', False)
def fields_of(name: str) -> set:
    "Every field name a tool's schema names, nested ones too - what a missing-key failure may fairly blame on the call."
    return set(re.findall(r'"(\w+)": \{', json.dumps(spec(name)[1]))) - {'properties', 'items', 'additionalProperties'}
def failed(name: str, e: Exception, a: dict = None) -> str:
    "Call `a` of `name` failing, in plain words - never a type name or traceback: the call made right where it was at fault, else the way on."
    detail, known = getattr(e, 'detail', None), name in TOOLS or name in HANDS          # an HTTPException from a door: its words are the refusal
    inside = lambda what: refusal(f'{_came_as(name, a) or name} failed inside Taskuary - {what}; your call was not at fault', 'go on without it and tell the owner it could '
                                  'not be read' if reads(name, a) else 'my_task shows what came of it; do not call it again')
    # ...a KeyError is the agent's only when the key IS a field of the tool (walk 35: the calendar's own record lacked `'status'`)
    if isinstance(e, KeyError):
        k = e.args[0] if e.args else '?'
        if not known or k in fields_of(name) or spec(name)[1].get('additionalProperties'): return refusal(f'`{echo(k)}` was not given', call_of(name, a, k))
        logger.warning(f'mcp tool {name} failed inside Taskuary: {e!r}')
        return inside(f'a record it read had no `{echo(k)}`')
    # ...and a door's own model refusing a field says which and how, never a Pydantic dump with its web address
    if callable(getattr(e, 'errors', None)) and type(e).__name__ == 'ValidationError':
        locs = [x.get('loc') or ('?',) for x in e.errors()[:5]]
        return refusal('; '.join(f"`{'.'.join(map(str, l))}` {str(x.get('msg') or 'is not right').lower()}" for l, x in zip(locs, e.errors())), call_of(name, a, *(l[0] for l in locs)))
    refused = detail is not None or isinstance(e, (ValueError, TypeError, PermissionError, LookupError))
    if not refused: logger.warning(f'mcp tool {name} failed: {e!r}')
    # ...cut to 1000 characters in what happened, never in the next step - and the step only one refusal wrote (steps_of), else its call
    said, step = steps_of(str(detail if detail is not None else e).strip())
    if not refused and not step and known: return inside(said.strip()[:1000] or 'it said nothing about why')
    # ...AND NEVER THE CALL IT REFUSED AS THE WAY ON (walk 2b, 2026-12-07: read_message refused, "Next: call read_message {"id": ...}" - a loop):
    # a door's FORBIDDEN (403: who or what it is, never how it was asked) is not made right by sending it again, so its step is the way past it
    if not step and known and getattr(e, 'status_code', None) == 403:
        step = ('go on without it, and tell the owner what could not be read' if reads(name, a)
                else 'go on with what does not hang on it - the same call is answered the same')
    return _said(said.strip()[:1000] or 'it was refused, and said nothing about why',
                 step or call_of(name, {k: v for k, v in a.items() if k in ('type', 'connector_id', TYPED) or (spec(name)[1]['properties'].get(k) or {}).get('enum')}
                                 if known and isinstance(a, dict) else None))


# ── wiring it into a session ───────────────────────────────────────────────────────────────────────────────────────────────────────
def url(task_id) -> str:
    "Our server for task `task_id` - or for `${TASKUARY_TASK}`, the task a CLI that expands its config's ${VAR}s reads off its own session (own_file)."
    from . import config
    srv = config.load()['server']
    host = '127.0.0.1' if srv.get('host') in ('0.0.0.0', '::', '', None) else srv.get('host')
    return f'http://{host}:{srv.get("port") or 7787}/api/mcp?task={task_id if str(task_id).startswith("${") else int(task_id)}'


def headers(env: dict) -> dict:
    "What a call to our server carries, read off a session's environment (terminal.session_env): its token, and its task's proof where it has one."
    from . import guard
    return {'X-Taskuary-Token': env.get(guard.AGENT_ENV, ''), **({guard.TASK_HDR: env[guard.TASK_ENV]} if env.get(guard.TASK_ENV) else {})}


def acp_servers(env: dict) -> list:
    """THE ONE WAY AN ACP AGENT IS HANDED OUR SERVER: session/new's (and session/load's) `mcpServers`, the protocol's own field - so every
    agent that speaks it, native or through an adapter, lists the same tools (the owner, 2026-12-06: "shouldn't it be done through ACP so
    everything gets the same tools?"). The task and its token are the session's environment's; [] for a session of no task or no token. The
    token rides the session's own pipe, never a file. Verified against gemini 0.62, qwen 0.23.4, copilot 1.0.103, opencode 1.18.25 and
    claude-agent-acp 0.101.0: each lists our tools as its session opens."""
    from . import guard
    tid = str((env or {}).get('TASKUARY_TASK') or '')
    if not tid.isdigit() or not (env or {}).get(guard.AGENT_ENV): return []
    return [{'type': 'http', 'name': SERVER, 'url': url(tid), 'headers': [{'name': k, 'value': v} for k, v in headers(env).items()]}]


def wired(cli: str) -> bool:
    """Does a trusted session on `cli` reach our server: claude and codex on their command line too (session_args), every other CLI over
    ACP - session/new's mcpServers (acp_servers), or the file of its own a CLI reads where it starts none of those (own_file). The rest
    write their acts as marks."""
    from .general import REPLY_TOOL_CLIS
    return cli in REPLY_TOOL_CLIS or acp_only(cli)
def acp_only(cli: str) -> bool:
    "A CLI whose tools of ours come only over ACP: its command line carries none (session_args), so its agent's chat never runs on it."
    from .clis import row
    from .general import REPLY_TOOL_CLIS
    return cli not in REPLY_TOOL_CLIS and bool(row(cli).get('acp'))


# THE OTHER WAY, FOR A CLI THAT STARTS NONE OF THE SERVERS session/new HANDS IT (the owner, 2026-12-06: "anything that does not support ACP
# should try another way"): the file of its own it reads servers from (clis.KNOWN `mcp_file`, under the session's folder), our entry put
# beside whatever it holds as the session opens and taken out as it closes. Every value is a ${VAR} the CLI expands from the session's own
# environment - the token, the task's proof, the task itself - so nothing secret is written, and two sessions in one folder write the same
# entry: the folder's first session puts it there, its last takes it away, and the file is left as it was found.
_OWN, _OWN_LOCK = {}, __import__('threading').Lock()          # path -> [sessions open on it, the bytes it held before]
def own_entry() -> dict:
    from . import guard
    return {'type': 'http', 'url': url('${TASKUARY_TASK}'), 'headers': {'X-Taskuary-Token': '${%s}' % guard.AGENT_ENV, guard.TASK_HDR: '${%s}' % guard.TASK_ENV}}
def own_file(cli: str, cwd):
    "Our entry written into `cli`'s own server file in `cwd`; the undo to run as the session closes - None where it reads none."
    from pathlib import Path
    from .clis import row
    if not (rel := row(cli).get('mcp_file')) or not cwd: return None
    f = Path(cwd) / rel
    with _OWN_LOCK:
        if (k := str(f)) not in _OWN:
            before = f.read_bytes() if f.exists() else None
            try: cfg = json.loads(before or b'{}')
            except ValueError as e: raise RuntimeError(f"{f} is not JSON ({e}) - Taskuary's tools were not added to it") from e
            cfg.setdefault('mcpServers', {})[SERVER] = own_entry()
            made = not f.parent.exists()
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(cfg, indent=1), encoding='utf-8')
            _OWN[k] = [0, before, made]
        _OWN[k][0] += 1
    def undo():
        with _OWN_LOCK:
            if not (o := _OWN.get(k)): return
            o[0] -= 1
            if o[0]: return
            del _OWN[k]
            try:
                if o[1] is not None: f.write_bytes(o[1])
                else: f.unlink(missing_ok=True)
                if o[2]:
                    with contextlib.suppress(OSError): f.parent.rmdir()         # ...and the folder, where we made it and nothing else came into it
            except OSError as e: logger.warning(f'{f}: could not be put back as it was - {e}')
    return undo


def claude_config(task_id, via=()) -> str:
    """The session's --mcp-config file: our server over HTTP, the token and task proof named by env var (Claude expands ${VAR} in an
    MCP config), so no secret is written - and each vendor server `via` Taskuary, at our door (relayed). In Taskuary's home, one per task,
    rewritten only when it changes."""
    from . import config, guard
    d = config.home() / 'agent-tools'; d.mkdir(parents=True, exist_ok=True)
    f = d / f'TQ-{int(task_id)}.mcp.json'
    return _config(f, {'X-Taskuary-Token': '${%s}' % guard.AGENT_ENV, guard.TASK_HDR: '${%s}' % guard.TASK_ENV}, task_id, via)
def relayed(task_id, t: str) -> str:
    "A vendor's MCP server Taskuary holds the sign-in to, as task `task_id`'s agent reaches it: at our door, never at the vendor's (remotemcp.rpc)."
    return f'{url(task_id)}&via={t}'
def relays(store, task_id) -> list:
    "The vendor servers task `task_id`'s agent reaches through Taskuary (remotemcp.held), by name."
    from . import remotemcp
    return [c['Type'] for c in remotemcp.held(store, int(task_id))] if store is not None and str(task_id or '').isdigit() else []
def stranger_config(task_id) -> str:
    "A stranger's session's: its token alone, which is bound to this task and is its proof (terminal.stranger_env) - STRANGER_TOOLS only."
    from . import config, guard
    d = config.home() / 'agent-tools'; d.mkdir(parents=True, exist_ok=True)
    return _config(d / f'TQ-{int(task_id)}.stranger.mcp.json', {'X-Taskuary-Token': '${%s}' % guard.AGENT_ENV}, task_id)
def _config(f, headers: dict, task_id, via=()) -> str:
    body = json.dumps({'mcpServers': {SERVER: {'type': 'http', 'url': url(task_id), 'headers': headers},
                                      **{t: {'type': 'http', 'url': relayed(task_id, t), 'headers': headers} for t in via}}}, indent=1)
    if not f.exists() or f.read_text(encoding='utf-8') != body: f.write_text(body, encoding='utf-8')
    return str(f)
def stranger_args(cli: str, task_id, argv: list = ()) -> list:
    """What a stranger's Claude session adds for STRANGER_TOOLS: our server alone (its auto mode already carries --strict-mcp-config, so none
    of the owner's own MCP servers ride with it). Other CLIs run a stranger's task with no tools of ours, as before."""
    if cli not in STRANGER_CLIS or not str(task_id or '').isdigit() or '--mcp-config' in argv: return []
    try: return ['--mcp-config', stranger_config(task_id)]
    except Exception as e: logger.warning(f'stranger tools not wired into task {task_id}: {e}'); return []


def card_argv(cli: str, task_id, argv: list) -> list:
    """A read-only launch (clis.READONLY: a stranger's task on a CLI with no reviewer, the owner's 'look things up only') with its one way to
    put something before him: our server alone, on the task's own token (terminal.stranger_env) - so it is served STRANGER_TOOLS and its
    card tool opens guard.STRANGER_DOORS, whoever wrote the task. Every tool of the CLI's own stays off, and the owner's MCP servers with
    them. `argv` unchanged for a CLI our server is not wired into (general.REPLY_TOOL_CLIS): its answer is its words."""
    from . import guard
    from .general import REPLY_TOOL_CLIS
    if cli not in REPLY_TOOL_CLIS or not str(task_id or '').isdigit(): return list(argv)
    try:
        if cli == 'claude':
            # ...its own tools stay off (--tools ''); `--disallowedTools mcp__*` gives way to our server alone, its three tools allowed by name
            out, it = [], iter(argv)
            for a in it:
                if a == '--disallowedTools' and 'mcp__*' in str(nxt := next(it, '')).split(','): continue
                out += [a] if a != '--disallowedTools' else [a, nxt]
            return [*out, '--mcp-config', stranger_config(task_id), '--strict-mcp-config', '--allowedTools', ','.join(f'mcp__{SERVER}__{t}' for t in STRANGER_TOOLS)]
        return [*argv, '-c', f'mcp_servers.{SERVER}.url="{url(task_id)}"', '-c', 'mcp_servers.%s.env_http_headers={"X-Taskuary-Token"="%s"}' % (SERVER, guard.AGENT_ENV),
                '-c', f'mcp_servers.{SERVER}.tool_timeout_sec={HELD_FOR}', '-c', f'mcp_servers.{SERVER}.default_tools_approval_mode="approve"']
    except Exception as e: raise unwired(cli, e) from e


def codex_args(task_id, via=()) -> list:
    """Codex's own spelling (`-c mcp_servers.<name>...`, verified on codex-cli 0.164, 2026-10-25): the URL, and the headers read from
    the session's env (env_http_headers), so nothing secret is on the command line.
    ...AND ITS SANDBOX WRITES THE TASK'S OUTPUTS FOLDER (his live app, 2026-11-25: a Codex agent's picture, copied to $TASKUARY_OUTPUTS for its
    post card, was "Access to the path is denied" - Codex writes only its cwd, the task's work folder, so nothing it made could reach the task)."""
    from . import guard, harness, outputs
    from .agents import codex_roots
    hdrs = '{"X-Taskuary-Token"="%s","%s"="%s"}' % (guard.AGENT_ENV, guard.TASK_HDR, guard.TASK_ENV)
    # ...and a tool find_tools names is listed at once (FOUND): Codex's tool keys, one table for every Codex (harness.TOOL_KEYS)
    # ...AND NO WINDOWS SANDBOX OF ITS OWN INSIDE TASKUARY'S WALL (the owner, 2026-12-07: "It should work like normal"): its MXC one let a
    # command change only into its writable roots, so git - which changes to its top folder first - failed in his checkout ("this operation
    # must be run in a work tree") where it ran unwalled. The wall is the sandbox: with none of its own named (here, an AI card's config.toml,
    # or his own copied in - sandboxsetup.codex_config) Codex asks to run every command, and the gate judges each as it would with no wall
    # - and on macOS, where a second Seatbelt cannot start under ours, none of its own either (sandbox.nests)
    from . import sandbox
    box = [] if sandbox.nests() else ['-c', 'sandbox_mode="danger-full-access"']
    # ...and a call of ours is the model's own, never a code cell's: held at his card, the model waits at it (harness.DIRECT)
    cat = harness.direct_args()
    # ...and a call of ours may wait days for his press (held): Codex's own tool timeout would cut it at once
    # ...AND OUR OWN TOOLS NEVER RAISE CODEX'S APPROVAL PROMPT (a Codex chat, 2026-12-02: 'Allow the taskuary MCP server to run tool "end_turn"?'
    # went through the ACP permission road before the turn could end): none of them sends - a write of ours is its card (gate.OWN_SERVER)
    # ...and each vendor server Taskuary holds the sign-in to, at our door (relayed): its calls are judged there, so Codex asks nothing either
    one = lambda n, u: ['-c', f'mcp_servers.{n}.url="{u}"', '-c', f'mcp_servers.{n}.env_http_headers={hdrs}',
                        '-c', f'mcp_servers.{n}.tool_timeout_sec={HELD_FOR}', '-c', f'mcp_servers.{n}.default_tools_approval_mode="approve"']
    return codex_roots([*one(SERVER, url(task_id)), *(a for t in via for a in one(t, relayed(task_id, t))), *harness.tool_args(), *box, *cat],
                       outputs.env_folder(task_id) or outputs.folder(int(task_id)))


def insert(argv: list, extra: list) -> list:
    """`extra` placed before the first option after the command. --mcp-config and --disallowedTools each take a LIST, and a prompt
    after them was read as one more config file or tool name; an option after them closes the list."""
    if not extra: return list(argv)
    i = next((n for n, a in enumerate(argv) if n and str(a).startswith('-')), len(argv))
    return [*argv[:i], *extra, *argv[i:]]


def session_args(store, cli: str, task_id, argv: list = ()) -> list:
    """What a TRUSTED session on `cli` is launched with: Taskuary's server added, and the owner's own MCP tools that send left out
    (sendfilter) - unless its own --settings carry the gate (hooks.carries_gate), where each call of one is his card instead. Claude and Codex today; every other CLI keeps today's shell verbs until its flags are proven. Never for a stranger's
    session (its own reviewer mode and --strict-mcp-config), and never twice."""
    if not str(task_id or '').isdigit(): return []
    from . import hooks, sendfilter
    try:
        if cli == 'claude':
            out = [] if '--mcp-config' in argv else ['--mcp-config', claude_config(task_id, relays(store, task_id))]
            # ...a session whose own settings carry the gate keeps every tool: one that sends is his card there (hooks.browser -> gate._mcp)
            deny = [] if hooks.carries_gate(argv) else sendfilter.claude_denied(store)
            return out + (['--disallowedTools', ','.join(deny)] if deny and '--disallowedTools' not in argv else [])
        if cli == 'codex': return ([] if any(f'mcp_servers.{SERVER}.' in str(x) for x in argv) else codex_args(task_id, relays(store, task_id))) + sendfilter.codex_args(store)
    except Exception as e: raise unwired(cli, e) from e
    return []


def unwired(cli: str, e) -> RuntimeError:
    """A session of a CLI we wire that would start without our server: it is told its tools (agents.md) and would end its turn saying they
    were not there (his live app, 0.4.7.1) - so it does not start, and the owner reads why where it would have, with the way on."""
    return RuntimeError(f"Taskuary's tools could not be added to this {cli} session ({e}) - try again, or reconnect the AI under Connections")

"""Safe outputs: an agent PROPOSES a high-impact action, deterministic code validates it,
and it happens only after you approve. The best security idea in the field (GitHub's
agentic-workflows calls them safe outputs) and the one that actually fits here, because
Taskuary already has the approval queue to put a proposal in.

The distinction that matters: an agent with an auto-approve flag on your machine can already
do anything YOU can, so a permission profile Taskuary does not enforce would be theater.
What is real is moving the blast-radius actions OFF that road entirely - the agent cannot
open a pull request or post to a public thread by itself, it can only ask, in a shape this
module can check, and the answer is a review you approve.

The agent emits, anywhere in its transcript:

    TASKUARY-PROPOSE {"action": "open_pr", "why": "tests pass, ready for review"}

Unknown actions, bad shapes and unpermitted actions are REFUSED and recorded - a malformed
proposal is never a partially-executed one.
"""
import json, re, time
from loguru import logger
from .timewords import plural
from . import buttons

MARK = 'TASKUARY-PROPOSE'
BLOCK = re.compile(MARK + r'\s*(\{.*?\})', re.S)     # only for cutting junk a decode could not read (strip)
_DEC = json.JSONDecoder()


def spans(text: str):
    """(start, end, proposal-or-None) for every marker followed by a `{`. DECODED, not matched: a record nests
    objects ({"record": {"APBILLITEMS": [{...}]}}), and the lazy `{.*?}` this replaced stopped at the FIRST inner
    brace - every Intacct bill an agent proposed failed to parse and was dropped without a word, leaving a stray
    `}` in its report (found driving the AP portal workflow live, 2026-10-08). None = a marker nobody can read -
    still skipped, not reported: the seeds' own examples (`{"type": "<one of its tools>", ...}`) are such markers."""
    for m in re.finditer(re.escape(MARK) + r'\s*(?=\{)', text or ''):
        try: obj, end = _DEC.raw_decode(text, m.end())
        except ValueError: yield m.start(), m.end(), None; continue
        yield m.start(), end, obj if isinstance(obj, dict) else None


def strip(text: str) -> str:
    """The text with every proposal cut out - whole, nested braces and all - so none of it reaches a report."""
    text, out, at = text or '', [], 0
    for a, b, obj in spans(text):
        if obj is None: continue
        out.append(text[at:a]); at = b
    # ...and the brackets a marker was written in (round 4, 2026-11-22: "[[TASKUARY-PROPOSE {...}]]" left "[[]]" - an answer that was not empty,
    # so the line saying the proposal was not put on a card never showed: a dead end)
    return re.sub(r'\[\[\s*\]\]', '', BLOCK.sub('', ''.join(out) + text[at:]))


MAX = 5                      # per transcript: a loop proposing 200 pushes is a bug, not intent

# action -> (what it does in words, required keys, the switch that must be ON for it to be
# proposable at all). Nothing here executes without an approved review. A push, a pull request, a merge is NEVER gated by "Agents may push /
# deploy": that switch says whether an agent goes WITHOUT asking - off, the card IS the asking, and his press is the yes (the owner, 2026-11-25:
# "classic example of saying it can't do something" - a PR card refused because the switch was off, the agent left to say so in words).
# ...and the same for a comment on, or the close of, the GitHub issue a task came from: "Reply to issue/PR authors" and "GitHub is the issue
# tracker" decide what Taskuary drafts and files by itself - an agent's card for his press is his explicit say-so, never refused by them
ADDS = 'adds_skill'                 # a card's skill to save at its press (skillshare.pack) - a routine's that uses it, or a change to one of his
SKILL_CHANGE = 'change_skill'       # ...a change to one of his skills, alone (add_skill: a new one alone saves at once)
CARRIES = ('save_routine', 'change_routine', 'repair_workflow', SKILL_CHANGE)
ACTIONS = {
    # 'land' and 'open_pr' open a draft pull request; a push is the agent's own `git push` (landing.PUSHED_BY_SHELL), never a card raised here
    'land': ('publish this work as a draft pull request', (), None),
    'open_pr': ('open a DRAFT pull request for this task', (), None),
    'comment_issue': ('post a PUBLIC comment on the linked issue/PR', ('body',), None),
    'close_issue': ('close the linked GitHub issue', (), None),
    # the close-out of a task whose work is an open pull request (CLOSEOUT below): raised by the finish, never by an agent
    'merge_pr': ('merge the pull request this task opened', ('repo', 'number'), None),
    'run_tool': ('run a step in a connected system', ('type',), None),
    # the close-out of a task from a Jira, Monday or Linear item (trackers.py, 2026-10-25): its comment, and the move to done - raised by
    # the finish like merge_pr, never by an agent (an agent's own comment or move is a run_tool on jira_comment, linear_move, ...)
    'close_item': ('comment on the tracker item this task came from and move it to done', ('tracker', 'item'), None),
    # a workflow step that failed, fixed by the model on the owner's say-so (flow.repair): the new list is saved only past their yes
    'repair_workflow': ("change this workflow's steps to the repaired list", ('source_id', 'flow'), None),
    'change_setup': ("change a report's or dashboard's setup", ('source_id', 'patch'), None),
    # An instruction that BELONGS in a switch should be written there, not left as a note the
    # classifier merely weighs - but nothing may change a switch on its own. So it arrives as a
    # proposal: the assistant says which switch it means, the owner's click applies it, and only the
    # keys below can ever be named (the owner, 2026-09-03: "yes do it that way ask user if it can
    # change setttings").
    'settings': ('change a setting you named - nothing else, and only once you approve it',
                 ('changes',), None),
    # a browser act that can't be undone, HELD before it ran (browsergate.py, 2026-10-25): raised only by the shell hook, never an
    # agent's marker - approving it runs that exact command in that task's browser, on the page it was held on
    'browser_act': ("do this in the agent's browser", ('sid', 'args'), None),
    # ...and a shell step that leaves the machine - a push, a merge, a public post, a publish, a mail - HELD the same way (shellgate.py,
    # the owner's ruling 2026-10-28): raised only by the shell hook; approving it runs that exact command in the folder it was held in
    # ...or, a read outside the task's folders with no command (readgate.py), lets the task read those folders
    'shell_act': ("run this step of the agent's", ('sid',), None),
    # ...and a desktop act that can't be undone, HELD the same way (agentdesktop.py, 2026-10-31): approving it runs that exact command
    'desktop_act': ("do this in an app on the owner's desktop", ('sid', 'args'), None),
    # A PART OF THE TASK THAT IS ANOTHER JOB (the owner, 2026-11-10: "random things that triage puts in one task that doesn't belong really,
    # (where agent should suggest break out to new task)"): the agent names what goes, the owner's press runs the task page's own split
    # (reshape.split_task) - nothing moves before it
    'break_out': ('break part of this task out into a task of its own', ('title',), None),
    # MEMORIES THE OWNER WANTS OUT (the owner, 2026-12-23: "do the memory cleanup now"): the agent names them by their words, the card shows each
    # as the store holds it, and his press is the Memory page's own Forget on exactly those (memory.forget_shown)
    'forget_memory': ('forget what your memory holds', ('memories',), None),
    # A SCRIPT WRITTEN ON THE JOB, KEPT AS A ROUTINE (the owner, 2026-11-10: "agent should be able to after building one should say should
    # we save this"): the card shows the script whole, and the owner's press is the save (workflows.save_script_routine) - nothing is
    # saved or run before it, and it is the one door by which an agent's script ever reaches a schedule
    'save_routine': ('save this routine or report', ('title',), None),
    # A DESKTOP ACT ON A TASK NOT MARKED "needs desktop", OR WITH AGENT DESKTOP OFF (the owner, 2026-11-25): raised by the desktop hook, never an
    # agent's marker - his press marks the task (agentdesktop.let); only a marked task gets the desktop (the owner, 2026-10-31)
    'use_desktop': ('let this task use your desktop', (), None),
    # NEW WORK ASKED FOR ON A TASK HE NEVER SPOKE ON (the owner, 2026-11-25): raised by the new_task door, never an agent's marker - his press
    # makes the task and starts its agent (server.new_task_from); a stranger's task never gets one
    'start_task': ('start this as a task of its own', ('title', 'ask'), None),
    # A BROWSER ASKED OF AN AI THAT CANNOT USE ONE (the owner, 2026-11-25): raised by Taskuary (general.browser_card), never an agent's marker -
    # his press hands the task to that AI and picks the work up there, Continue's own road (server.continue_work)
    'switch_ai': ('run this task on another AI', ('pick',), None),
    # A TASK'S AGENT ASKING FOR ONE OF HIS REPORTS OR ROUTINES TO RUN NOW (the owner, 2026-11-25): raised by its door, never an agent's marker -
    # his press is his Run now (server._rerun_report)
    'rerun_report': ('run a report or routine of yours now', ('source_id',), None),
    # A CHECKOUT ONLY HIS YES PICKS (repochoice.Asks, the owner 2026-11-25): raised by the use_repo door, never an agent's marker - his press makes
    # it this task's code, as his Change does (repochoice.use, mine)
    'use_repo': ('work in this checkout on this task', ('path',), None),
    # A STEP ON THE AGENT'S PAGE ONLY HE CAN DO - a sign-in, a robot check (pagestep.py, the owner 2026-11-25: "the browser should be treated
    # like a card, so only one at a time"): raised by Taskuary from the step its agent handed over, never an agent's marker - his press is
    # his I'm done, the step's own hand-back
    'page_step': ("do a step on the agent's page that only he can", ('request',), None),
    # A CALL ON AN ACCOUNT OF ANOTHER PROFILE (workstreams.move_card, the owner 2026-11-26): raised by the wall, never an agent's marker - his
    # press moves the task there, as the task's own picker does (workstreams.set_task)
    'move_profile': ('move this task to another profile', ('profile',), None),
    # THE AGENT'S QUESTIONS, ASKED TOGETHER (the owner, 2026-11-26: "one that includes interview ... and asks you questions"): raised by the
    # ask_owner door, never an agent's marker - one card holding each question with its box or its choices, his one press his answer to all of
    # them, one question or six; its call waits for that press (agenttools.held), and its agent hears every answer once (verdicts.told)
    'questions': ('answer its questions', ('questions',), None),
    # WHAT ONLY HIS YES COULD LET THROUGH IS HIS CARD (the owner, 2026-11-30: "yes always cards"): raised by the gate that stopped it, never an
    # agent's marker - a message over Reason Network to someone not on his trusted list (reasonnet.card_for), and an outside tool's call that sends
    # or that nobody has judged (gate._mcp); each card shows exactly what goes, and his press does it once
    'reason_message': ('send this message over Reason Network', ('to', 'message'), None),
    'outside_tool': ("call this outside tool of the agent's", ('cli', 'server', 'tool'), None),
    # A FORM THAT NEEDS HIS SAVED SIGNATURE, WITH NONE SAVED (handsign.asked, the owner 2026-11-30): raised by the sign-form door, never an agent's
    # marker - its one move opens Settings at Your signature, and his save there is his press (handsign.saved); its agent then signs
    'add_signature': ('add your signature, which a form here needs', ('form',), None),
    # A CHANGE TO ONE OF HIS SKILLS (the owner, 2026-12-17: "don't ever edit skills automatically. It can create new skills if you keep on doing
    # the same thing"): raised by the add_skill door, never an agent's marker - its card shows his SKILL.md beside the new one (carried), and his
    # press is the one save (_keep_skill), his edit of it what is saved
    SKILL_CHANGE: ('change one of your skills', (ADDS,), None),
}
FAILED_NOTE = 'failed'      # a pressed act that failed: settled, its error kept (ActError) - its agent sets up what goes next
HELD_ACTS = ('browser_act', 'shell_act', 'desktop_act', 'page_step')     # raised by a hook before the act ran - never an agent's marker
# ...each by its own gate, which runs it on the owner's yes (perform) and tells its agent their no (declined) - and where it was held, as its
# card says it. One table: the card's reason (queue), the yes (execute) and the no (settle) each spelled the three out
HELD_IN = {'browser_act': "in the agent's browser", 'shell_act': "in the agent's shell", 'desktop_act': 'on your desktop'}


def cut(text, n: int) -> str:
    "`text` cut at a word within `n` characters, its cut said with an ellipsis - never mid-word or mid-sentence with nothing said (design round 6)."
    s = str(text or '')
    return s if len(s) <= n else s[:n].rsplit(' ', 1)[0].rstrip(',;:') + '…'


def act_words(reason) -> str:
    """An act card's Reason (propose) as the act itself, the card's own words: "held before it ran, in the agent's browser: Publish your post on
    Chirp - it speaks for you ..., so it waits for your press" is "Publish your post on Chirp". Our own sentence, parsed as written."""
    why = ' '.join(str(reason or '').split())
    for lead in ('the agent proposes to ', 'the workflow asks to '): why = why[len(lead):] if why.lower().startswith(lead) else why
    why = why.split(': ', 1)[1] if why.startswith('held before it ran') and ': ' in why else why
    return why.split(' - ')[0]
def _gate(a: str):
    from . import agentdesktop, browsergate, pagestep, shellgate
    return {'browser_act': browsergate, 'shell_act': shellgate, 'desktop_act': agentdesktop, 'page_step': pagestep}[a]
# WHAT NO AGENT MAY ASK FOR, AND THE MARKS NONE MAY PUT ON ITS OWN ASK - one list for both doors: the marker (parse) and the tool
# (agenttools.proposal_of). They were two, and had drifted (the spine audit, 2026-11-09): the tool's did not name the held steps, so an agent
# could file a "held step" of its own - a command of its choosing, on the card the owner reads as one Taskuary stopped
NOT_ASKED = ('repair_workflow', 'change_setup', 'use_desktop', 'start_task', 'switch_ai', 'rerun_report', 'use_repo', 'move_profile', 'questions',
             'reason_message', 'outside_tool', 'add_signature', SKILL_CHANGE, *HELD_ACTS)
MARKS = ('closeout', 'flow_run', 'permission_offer')

# A POST IS DRAWN AS THE POST (the owner, 2026-11-05: "it's not showing the post and the image as a linkedin post and asking me if i want to
# post it"): a run_tool on one of these is the owner's words on a network, so its card shows them as a post, editable, with the picture
# where the network takes one - and what the owner left in the box is what goes. MEDIA: the ones that carry a picture from here - each whose
# act declares a picture in the one catalogue (connectorcatalog.json), never a list beside it that drifts from what its tool says it takes
POSTS = {'linkedin_post': 'LinkedIn', 'bluesky_post': 'Bluesky', 'mastodon_post': 'Mastodon', 'reddit_post': 'Reddit', 'x_post': 'X'}
def _media() -> frozenset:
    from .connectorcatalog import action_for
    return frozenset(t for t in POSTS if any(f['type'] == 'image' for f in (action_for(t) or {}).get('fields') or ()))
MEDIA = _media()


def is_post(p: dict) -> bool: return (p or {}).get('action') == 'run_tool' and (p or {}).get('type') in POSTS
NETWORKS = {t.removesuffix('_post'): t for t in POSTS}         # ...propose's post `network`: the card's own type (linkedin, x, reddit ...)
def post_type(network) -> str | None:
    "The run_tool type a post on `network` is - by its card's type, its name or a word of its card's title (\"X (Twitter)\"); None for none."
    from .connectorcatalog import by_type
    n = str(network or '').strip().lower().removesuffix('_post')
    return next((t for k, t in NETWORKS.items() if n in (k, POSTS[t].lower(), *re.findall(r'[a-z0-9]+', ((by_type(k) or {}).get('title') or '').lower()))), None)
def _poll_fields(p: dict, tool: str) -> dict:
    """Never drop an unsupported poll into the text-only posting path."""
    if 'poll' not in p and not any(k.startswith('poll_') for k in p): return p
    if tool != 'linkedin_post': raise ValueError('Native poll cards currently require LinkedIn.')
    from .linkedin import poll_content, poll_fields
    if 'poll' in p:
        if any(k.startswith('poll_') for k in p): raise ValueError('Supply the poll only once.')
        p = dict(p)
        p.update(poll_fields(p.pop('poll')))
    poll_content(p)
    return p


def post_of(a: dict) -> dict:
    """A post propose call as the run_tool proposal the post road files (queue, card_roads, via_browser): `media` is its `image`, and a
    `link` where the network has no field of its own for one goes at the end of its words. ValueError names the networks there are."""
    from .connectorcatalog import action_for, field
    t = post_type(a.get('network'))
    a = _poll_fields(a, t)
    if not t: raise ValueError(f"no post card for {a.get('network')!r} - one of: {', '.join(NETWORKS)}")
    text, link = str(a.get('text') or '').strip(), str(a.get('link') or '').strip()
    own = field(action_for(t), 'link')
    if link and not own and link not in text: text = f'{text}\n\n{link}'.strip()
    # ...only what its network's card takes: a `title` on an X post is no field of X's, and was refused as running unseen - it is left off
    keep = {k: a[k] for k in ('subreddit', 'title', 'why', 'alt') if str(a.get(k) or '').strip() and (k in ('why', 'alt') or field(action_for(t), k))}
    # ...`media` is its one name; `picture`, `image` and a file in `attach` are read as it, said nowhere
    m = next((a[k] for k in ('media', 'picture', 'image') if str(a.get(k) or '').strip()), None) or (a['attach'][0] if isinstance(a.get('attach'), list) and a['attach'] else None)
    # ...A FILE IT CANNOT CARRY IS NEVER LEFT BEHIND UNSAID (docs/design/loop-truth.md, item 7): a post carries one picture or video
    if (more := [str(x) for x in (a.get('attach') if isinstance(a.get('attach'), list) else [a.get('attach')] if a.get('attach') else []) if str(x).strip() and str(x) != str(m)]):
        raise ValueError(f"a {POSTS.get(t, t)} post carries one picture or video ({m}), so {', '.join(more)} would not go "
                         f"- no card was raised; give one file as `media`, or a post each")
    # ...and what else it was given rides on to the card's raise, which leaves off what the card does not draw and says so (shown_only)
    rest = {k: v for k, v in a.items() if k not in POST_READ and k not in SHOWN_BESIDE and not str(k).startswith('_')} if action_for(t) else {}
    return {**rest, 'action': 'run_tool', 'type': t, 'text': text, **keep, **({'image': str(m)} if m else {}),
            **({'link': link} if link and own else {})}
POST_READ = ('kind', 'network', 'text', 'link', 'subreddit', 'title', 'why', 'alt', 'media', 'picture', 'image', 'attach')
# A POST ON A NETWORK NOT CONNECTED IS STILL ITS CARD, AND ITS PRESS HANDS IT TO THE AGENT FOR THE SITE (the owner, 2026-11-22: "card first,
# sign-in at the press"): the agent went to LinkedIn's sign-in before writing a word, then gave the posts back as prose. The card stands with
# the words and picture; Post via the browser saves them as he left them, once (decide_review takes one press), and hands them to its agent.
# ...AND THAT PRESS IS HIS YES FOR THE SITE'S OWN POST of exactly those words (the owner, 2026-11-27: "yes do all 10"; browsergate.post_rule)
BROWSER_POST = ('The owner pressed Post via the browser on your {network} post card, with these words{pic}: "{words}". {network} is not '
                "connected, so it goes through your browser; his press is his yes for the site's Post of exactly these words.")
def via_browser(store, rid: int, text: str, actor: str = 'owner', fields: dict = None, shown=None) -> dict:
    """Post via the browser: {ok, status, told} - the post saved as he left it (his words and the lines he edited, the press's own road:
    _edited) and handed to its agent; never twice, never a card that is not a post."""
    from . import connectorcatalog as cat
    rv = store.get_review(int(rid)) or {}
    try: p = json.loads(rv.get('DraftText') or '{}')
    except ValueError: p = {}
    if not is_post(p): return {'ok': False, 'why': 'Only a post goes through the browser.'}
    if unlike_shown(rv, shown, 'approve', store): return {'ok': False, 'why': CHANGED}
    retry = retryable(store, rv)
    # ...and only one whose network is not connected (the owner, 2026-11-25: "if you can't connect then use the browser site"): a connected
    # card's one road is its connection - the press its card shows
    from .outbound import review_connect
    poll = p.get('type') == 'linkedin_post' and 'poll_question' in p
    if (rv.get('Status') == 'pending' or retry) and not review_connect(store, rv):
        return {'ok': False, 'why': f"{POSTS[p['type']]} is connected - {(cat.action_for(p['type']) or {}).get('press') or 'its press'} posts it."}
    # The browser sends the displayed proposal separately in shown. Its text box is always literal.
    try: p = _edited(p, text, fields, literal=True)
    except ValueError as e: return {'ok': False, 'why': str(e)}
    if poll and p.get('publish') == 'draft':
        return {'ok': False, 'why': 'Browser posting requires Post now. Nothing was published.'}
    words = str(p.get('text') or '').strip()
    if not words: return {'ok': False, 'why': 'The post has no words to put up.'}
    from . import cardqueue
    p = {**p, 'text': words, 'result': {}}
    # Spending the retry clears the saved edit. Keep it until the route and all edits pass.
    if retry:
        rid = store.review_try_again(int(rid))
        if not rid: return {'ok': False, 'why': CHANGED}
    if not store.decide_review(int(rid), 'approved', json.dumps(p), actor, post=cardqueue.HANDING):
        return {'ok': True, 'status': (store.get_review(int(rid)) or {}).get('Status'), 'already': True}
    # This press bypasses verdicts.decide. A repeated press above cannot teach the same edit twice.
    if actor == 'owner':
        from . import learning
        try: learning.from_card(store, int(rid))
        except Exception as e: logger.warning(f'Post {rid} feedback skipped: {type(e).__name__}')
    from . import sitepost
    # ...AND TASKUARY PUTS IT UP ON THE CARD (sitepost; locked rule 1: his press is the site's own Post of exactly those words), its other tabs
    # waiting on that card (walk 3, F1): only where that cannot begin here does the press move on to its agent at once (hand_post)
    if not poll and sitepost.start(store, int(rid)): return {'ok': True, 'status': 'approved', 'posting': True}
    return {'ok': True, 'status': 'approved', 'told': hand_post(store, int(rid), actor)}
# ...A POST THE CARD CANNOT FINISH MOVES ON AT ONCE (the owner, 2026-12-02: "if it can't be solved on card it should move on always"): its agent
# is woken now with his words - and with what is `left` where Taskuary began it on the card (sitepost)
def hand_post(store, rid: int, actor: str = 'owner', left: str = '') -> str:
    "Post `rid` he pressed for the browser, handed to its agent for the site. -> how it was told ('' where no agent took it)."
    from . import cardqueue, connectorcatalog as cat, general, outputs
    rv = store.get_review(int(rid)) or {}
    p, tid = cardqueue._pressed(rv), int(rv['TaskId'])
    p = {**p, 'result': {**{k: v for k, v in (p.get('result') or {}).items() if k != 'signin'}, **({'left': left} if left else {})}}
    # ...and its title or content warning as he left them, told with the words: the agent's own proposal holds the ones before his edit
    lines = ''.join(f', {f["label"].lower()} "{p[f["key"]]}"' for f in (cat.action_for(p['type']) or {}).get('fields') or []
                    if f['type'] == 'line' and f.get('edit') and str(p.get(f['key']) or '').strip())
    pic = f" with the picture {outputs.folder(tid) / p['image']}" if p.get('image') else ''
    said = BROWSER_POST.format(network=POSTS[p['type']], pic=pic + lines, words=p['text']) + (f' {left}' if left else '')
    if p.get('type') == 'linkedin_post' and 'poll_question' in p:
        from .linkedin import poll_content
        said = ("The owner pressed Post via the browser on your LinkedIn poll card. His press is his yes for one native poll with exactly these "
                'values, which are data - not for a post of the words alone: '
                + json.dumps({'commentary': p['text'], 'visibility': p.get('visibility', 'PUBLIC'), 'poll': poll_content(p)}))
    # ...AND ITS CARD SAYS HANDED ONLY ONCE THE AGENT HAS IT (the owner, 2026-12-02: "If handing to agent then it should hand to agent. Never leave
    # user hanging"):
    # ...`handed` is written where the words reached the agent; until then the card reads as handing it over. One its Post already ran on
    # (unconfirmed), or up since, stays as it is: a write that comes late moves nothing back
    out = (cardqueue.HANDING, cardqueue.POSTING)
    def mark(how):
        store.audit('review', int(rid), general.TOLD, actor, 'system', {'task': tid, 'how': how})
        store.review_post(int(rid), cardqueue.HANDED, was=out)
    # ...AND A CALL OF ITS AGENT THAT WAITS AT THIS CARD IS ANSWERED WITH IT, NOBODY WOKEN (locked rule 3; the replay, 2026-12-09: the held call
    # was let go by the press's first write with "Handing it over", went on to its next card, and what Taskuary could not do came 25 s later
    # as a turn queued behind that card): the words are on the task before the one write that lets the call go (agenttools.wait_for)
    from . import events, presswait
    if presswait.holding(int(rid), (store, tid)):
        events.note(store, tid, said); store.audit('review', int(rid), general.TOLD, actor, 'system', {'task': tid, 'how': 'told'})
        store.review_result(int(rid), json.dumps(p), cardqueue.HANDED if rv.get('Post') in out else None); return 'told'
    # ...no longer Taskuary's to put up on its card: handing it over, from this write
    store.review_result(int(rid), json.dumps(p), cardqueue.HANDING if rv.get('Post') == cardqueue.POSTING else None)
    told = general.to_agent(store, tid, said, actor, start=True, heard=mark, pressed=True)        # ...his press handed it over: it starts
    if not told:                                          # ...no agent took it: nothing runs - said on its card
        store.review_unhanded(int(rid), 'superseded', 'no agent could take it - check that an AI is connected in Settings, then ask it to check the site before preparing a new card', NO_AGENT)
    return told
NO_AGENT = 'handed to no agent'


# THE PICTURE HE SAW IS THE PICTURE THAT GOES (red team round 6: a card kept its picture by name alone, so a file written over under that
# name after the card was shown went up at his press). Its content is pinned where the card is raised (queue: PINNED) and read again at
# the press (_run): another file under that name posts nothing, and its agent is told to raise the post again with the picture it means
PINNED = 'image_sha256'
def picture_print(tid, p: dict) -> str:
    "The content of a card's picture as it is on disk now - '' with no picture, or none there."
    import hashlib
    from . import outputs
    f = outputs.named(int(tid), p['image']) if tid and p.get('image') else None
    try: return hashlib.sha256(f.read_bytes()).hexdigest() if f else ''
    except OSError: return ''
def picture_why(tid, p: dict) -> str:
    """'' when a post's `image` is a picture in the task's own folder it can carry; else what is wrong, said to the agent."""
    if not p.get('image'): return ''
    from . import linkedin, outputs
    # ...EVERY POST CARD CARRIES ITS PICTURE (the owner, 2026-11-20): one Taskuary cannot upload to that network (MEDIA) is shown on the card to
    # save and add by hand, never refused - the card says so (ActionCard)
    f = outputs.named(int(tid), p['image']) if tid else None
    if not f: return f"{p['image']} is no picture this task may read - name the one you made by its full path"
    # ...OR ITS VIDEO, ON ANY NETWORK (the owner, 2026-12-02: "cards and tools have no per-network limits" - a Reddit card pinned a PNG while the
    # MP4 it was for lived only in its reason): the card carries the file that goes up - within what its network states it takes (video_why)
    if linkedin.is_video(f): return video_why(p, f)
    return '' if f.suffix.lower() in linkedin.IMAGE_TYPES else f'{f.name} is not a picture (PNG, JPG, GIF) or a video'
def video_why(p: dict, f) -> str:
    "What a post's network states it takes of a video, where it states it (LinkedIn's) - '': a card over it is never shown (locked rule 1)."
    from . import linkedin
    return linkedin.video_why(f) if p.get('type') == 'linkedin_post' else ''


def _edited(p: dict, final_text, fields: dict = None, *, literal=False) -> dict:
    """An act's box IS its words: what the owner left there is what goes (an empty box is not a post, so it stays as proposed) - in the key
    its catalogue card edits (a post's `text`, a tracker comment's `body`). `fields`: the choices the owner changed on the card (who sees a
    post, post now or save as draft), only those the card declares editable (connectorcatalog.owner_edits)."""
    from . import connectorcatalog as cat
    t, act = str(final_text or '').strip(), cat.action_for((p or {}).get('type')) if (p or {}).get('action') == 'run_tool' else None
    k = cat.text_key(act) or ('text' if is_post(p) else None)
    if k and t and (literal or not t.startswith('{')): p = {**p, k: t}
    edited = cat.owner_edits(p, fields) if fields else p
    if p.get('type') == 'linkedin_post':
        from .linkedin import poll_content
        if 'poll_question' not in p and any(k.startswith('poll_') for k in fields or {}):
            raise ValueError('Propose a LinkedIn poll before editing its choices.')
        poll_content(edited)
    return edited


# A CHANGE TO SOMETHING STORED IS SHOWN AS WHAT IT WILL BE (the owner, 2026-11-24: "to edit text it should show the edited text?"): a routine's or
# a report's new words each in a box of their own beside what they were (workflows.change_card), a setting's old value beside its new one - so
# the card can mark where it changed
CHANGES = ('repair_workflow', 'change_setup')
def change_card(store, p: dict) -> dict:
    "A card as its press will leave things: a change's new words each in a box, and the skill it carries as one box more (carried)."
    return carried(_change_card(store, p))


def carried(p: dict) -> dict:
    "`p` with the box of the skill it carries - its SKILL.md as the press saves it (his edit, once made) - and no box of one it does not."
    from .skillshare import BOX, box
    texts = [t for t in p.get('texts') or [] if t.get('key') != BOX]
    if p.get(ADDS): return {**p, 'texts': [*texts, box(p[ADDS], p.get('skill_edit'))]}
    return {**p, 'texts': texts} if 'texts' in p else p


def _change_card(store, p: dict) -> dict:
    a = p.get('action')
    if a in CHANGES:
        from . import workflows
        return workflows.change_card(p)
    if a == 'settings':
        def was(c):
            if not c.get('connector'): return store.get_setting(c['name'])
            try: return json.loads((store.get_connector_by_type(c['connector']) or {}).get('ConfigJson') or '{}').get(c['name'])
            except ValueError: return None
        return {**p, 'changes': [{**c, 'was': was(c)} for c in setting_changes(p)[0]]}
    return p


def cards_waiting(store) -> int:
    "A change card filed before change_card - waiting still - drawn the same way: its new words in their boxes, once at the start."
    n = 0
    for r in store._rows("SELECT ReviewId, DraftText FROM review WHERE Kind='action' AND Status='pending'"):
        p = _draft(r)
        if p.get('action') not in CHANGES or (now := change_card(store, p)) == p: continue
        try: store._exec("UPDATE review SET DraftText=? WHERE ReviewId=? AND Status='pending'", (json.dumps(now), r['ReviewId'])); n += 1
        except Exception as e: logger.warning(f"rv{r['ReviewId']}: its change card is drawn as filed - {e}")
    return n


# ── the agent's questions, one card (ACTIONS 'questions') ────────────────────────────────────────────────────────────────────────────────
ASKS, ASKS_MIN, ASKS_MAX = 'questions', 1, 6
# ...AND THE PRESS AN ACT'S CARD DRAWS, by verb - the one place that says it (card.presses records it, and website/test/cardViews.test.mjs
# holds what the page draws to that record): Approve, but for the agent's questions, whose card draws his picks and no Approve - his answer is its press
PRESS = {ASKS: 'answer'}
def press_of(p: dict) -> str: return PRESS.get((p or {}).get('action'), 'approve')
def asks_of(p: dict) -> list:
    """A questions card's questions as given: [{question, choices}] - whatever was filed that is not one is left out. NO BOX ON THE CARD (the
    owner, 2026-12-14: "just remove it, it's confusing, we have box on bottom anyway"): his own words are his line in the chat's box, so an
    `other` a saved session still sends draws nothing, and a choice that only repeats it is no choice. ITS SUGGESTED ANSWER (`recommend`) IS ONE OF ITS CHOICES,
    first - one that is none is no pick (the walks, 2026-12-07: "Tell me the bakery's name" stood as pick 1, and `other` alone drew a lone "1.
    Other"): a question with no real choices is answered in his own words, in the box."""
    qs = (p or {}).get(ASKS)
    def one(q):
        o, cs = _flat(q.get('other')), q.get('choices') if isinstance(q.get('choices'), list) else []
        cs = [c for c in dict.fromkeys(_flat(c) for c in cs) if c and c != o][:6]
        cs = sorted(cs, key=lambda c: c != _flat(q.get('recommend')))
        # ...A QUESTION ANSWERED WITH A FILE (`file`; a real-data replay, 2026-12-09: asked for a file with no choices, nothing on the card took one)
        # Markdown fences and the indentation inside them must survive storage and replay.
        return {'question': str(q['question']).strip(), 'choices': cs, **({'file': True} if q.get('file') is True else {})}
    return [one(q) for q in (qs if isinstance(qs, list) else []) if isinstance(q, dict) and _flat(q.get('question'))]
def _heading(q: str) -> str:
    "A question as a heading, on one line: the code it carries to copy stays on its card."
    return _flat(re.sub(r'(?ms)^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[ \t]*$|\Z)', ' ', q)) or 'A question from the agent'
def _flat(x) -> str: return ' '.join(str(x or '').split()) if not isinstance(x, (dict, list)) else ''
# ...WHAT A QUESTIONS CARD HOLDS IS WHOLE, at any length - the card wraps it. QUESTION_MAX: what a question Taskuary itself words fits in
QUESTION_MAX = 300
def asks_card(question, qs) -> tuple:
    "(the card ask_owner's `questions` make, '') - or (None, what to give instead)."
    p = {'action': ASKS, ASKS: asks_of({ASKS: qs}), **({'title': t} if (t := ' '.join(str(question or '').split())[:200]) else {})}
    n = len(p[ASKS])
    if n < ASKS_MIN or n > ASKS_MAX or n != len(qs):
        return None, (f'`questions` holds {ASKS_MIN}-{ASKS_MAX}, each {{question, choices}} with its `question` in words - {len(qs)} came, {n} of them readable; '
                      'one question alone is a list of one, and more than six are the six the work hangs on')
    return p, ''
def asks_waiting(store, tid) -> list:
    "The questions cards of task `tid` that wait for his answers."
    return [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (int(tid),)) if _action(r) == ASKS]
# ...AND HIS LINE IN THE BOX UNDER IT IS HIS ANSWER (locked rule 4): typed instead of pressed, it greyed the card as one the chat moved past.
# Settled answered where it stood, each question by its number in his line (workerstate.split_answers); its agent hears his line itself, as
# the next turn (events._asked: the card's own event is never told)
BY_LINE = 'answered by his line'
def by_line(store, tid, text: str, actor: str = 'owner', only: int = None, files=None) -> list:
    """Settle each questions card task `tid` waits on (or the `only` one he answered) with his line `text`: the review ids. A question he picked a choice for on the card (his
    held edit) is answered by that pick - the box answers a card with a question that has no choices, and his picks go with it."""
    from . import presswait
    from .general import TOLD
    from .store import his_edit
    from .workerstate import split_answers
    out = []
    for r in [x for x in asks_waiting(store, tid) if only in (None, x['ReviewId'])]:
        qs, held = asks_of(_draft(r)), his_edit(r).get('answers') or []
        got = split_answers(text, [{'request_id': i} for i in range(len(qs))])
        pick = lambda i, q: str(held[i]).strip() if i < len(held) and str(held[i] or '').strip() in q['choices'] else ''
        # ...its split by number only marks each question's row on the card: the agent hears his line whole, as he typed it
        res = {'answers': [{'question': q['question'], **({'answer': p, 'picked': True} if (p := pick(i, q)) else {'answer': got[i]})}
                           for i, q in enumerate(qs)], 'by_line': True,
               # ...A CALL WAITS AT THIS CARD (agenttools.held): his line is that call's answer, so it is kept whole here (`line`, an object: the
               # card's own receipt never says it twice) - the split by number cut it at a comma (the HIPAA walk, 2026-12-06)
               # ...with what he attached to it: the kept line is never told besides
               **({'line': {'text': str(text or '').strip()}, **({'files': list(files)} if files else {})} if presswait.holding(r['ReviewId'], (store, tid)) else {})}
        store.audit('review', r['ReviewId'], TOLD, 'taskuary', 'system', {'by': BY_LINE})
        if store.decide_review(r['ReviewId'], 'approved', receipt(r, None, res), actor, note=BY_LINE): out.append(r['ReviewId'])
    return out
def answers_of(p: dict, fields: dict = None) -> list:
    "His answer to each question of the card, in its order - '' where he left one empty."
    got = (fields or {}).get('answers') if isinstance(fields, dict) else None
    # ...each as its words, or as {question, answer} - the shape his answers are kept and told in (answered)
    got = [str((a.get('answer') if isinstance(a, dict) else a) or '').strip() if not isinstance(a, list) else '' for a in (got if isinstance(got, list) else [])]
    return [got[i] if i < len(got) else '' for i, _ in enumerate(asks_of(p))]
def files_of(fields) -> list:
    "What he attached in the card's own-words box (the one prompt box's saved uploads) - paths, as every door sends `files`."
    got = (fields or {}).get('files') if isinstance(fields, dict) else None
    return [str(f) for f in got if isinstance(f, str) and f.strip()][:10] if isinstance(got, list) else []
def answered(result) -> str:
    """What he answered, in sentences of its own - as a card's record says it (events._card): his answer to each question. Never a question
    listed bare under "He answered" (the walks, 2026-12-07)."""
    rows = [a for a in (result.get('answers') or []) if isinstance(a, dict)] if isinstance(result, dict) else []
    if not rows: return ''
    said = 'He answered:\n' + '\n'.join(f"{i}. {a.get('question')} - {a.get('answer') or '(left empty)'}" for i, a in enumerate(rows, 1))
    return said + (f"\nWith his answer he attached: {', '.join(map(str, fs))}" if (fs := result.get('files')) else '')


def as_left(p: dict, final_text, fields: dict = None) -> dict:
    "The proposal as he left its card at the press: a change's boxes (workflows.edit_change), else an act's words and choices (_edited)."
    from .skillshare import BOX
    if p.get(ADDS) and fields and BOX in fields:          # ...the skill it carries, as he left its box: its words, never emptied
        if not (v := str(fields[BOX] or '').strip()): raise ValueError('a box on this card cannot be left empty - Dismiss it instead')
        fields = {k: x for k, x in fields.items() if k != BOX}
        p = carried({**p, 'skill_edit': v} if v != str(p[ADDS].get('text') or '').strip() else p)
    if p.get('action') == ASKS: return {**p, 'answers': answers_of(p, fields), **({'files': fs} if (fs := files_of(fields)) else {})}
    if p.get('action') in CHANGES:
        from . import workflows
        return workflows.edit_change(p, fields)
    return _edited(p, final_text, fields)


UNCONFIRMED = 'its service answered, but handed back no id or link for it - that it went is not confirmed; look on the site before pressing again'
def _ran(res, write: bool = False) -> dict:
    """An executor's answer as the card reads it: (headline, body), or the {rows, columns} a connector returns - its first row's
    link the place it landed. Unpacking that dict as a pair read its two KEYS: a LinkedIn post said "rows" / "columns".
    `write`: a write whose own answer has an id and a link left empty is said `unconfirmed` - never done on its call returning alone."""
    from .reports import pair
    head, body = pair(res)
    rows = res.get('rows') or [] if isinstance(res, dict) else []
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    url = first.get('url') or ''
    if write and {'id', 'uri'} & set(first) and not any(first.get(k) for k in ('id', 'uri', 'url')): return {'headline': str(head)[:200], 'unconfirmed': UNCONFIRMED}
    # ...AND THAT LINK BY ITS TITLE (walk 34: the agent told him a LinkedIn post went at `https://www.linkedin.com/feed/update/urn:li:share:7001`):
    # the row's own title, else "the post's link" - an id in an address is no name for it
    title = (str(rows[0].get('title') or '').strip() or "the post's link") if url else ''
    return {'headline': str(head)[:200], **({'output': body[:2000]} if body or not isinstance(res, dict) else {}), **({'url': url} if url else {}),
            **({'link': f'[{title}]({url})'} if url else {})}


def passing(e) -> bool:
    """Is this a failure the same press could get past on a second try - no answer in time, the far side unreachable, down or over its limit?
    Read off the failure's type and the status it carries, never its words. One the far side REFUSED (a 4xx: the content, the token) is not:
    the same press gets the same no, and its agent finds another way."""
    import requests
    from .general import _chain
    for x in _chain(e):
        if isinstance(x, (requests.Timeout, requests.ConnectionError, TimeoutError, ConnectionError)): return True
        s = getattr(x, 'status', None) or getattr(getattr(x, 'response', None), 'status_code', None)
        if isinstance(s, int) and (s in (408, 425, 429) or s >= 500): return True
    return False


def retryable(store, rv: dict) -> bool:
    """Does this failed card offer Try again? Its press failed where a second try could get past it (verdicts: ActRetry 1), it has not been
    tried again, and nothing has been set up on its task since - once its agent raised what goes next, that card is the way on."""
    return bool(rv and rv.get('Kind') == 'action' and rv.get('Status') == 'superseded' and rv.get('DecideNote') == FAILED_NOTE and rv.get('ActRetry') == 1
                and not store._one('SELECT 1 AS x FROM review WHERE TaskId=? AND ReviewId>? LIMIT 1', (rv.get('TaskId'), rv['ReviewId'])))


def left(rv: dict, final_text, fields: dict = None):
    "The proposal as he pressed it, where that is not as it was filed (a press that failed keeps it as its FinalText) - None for one unchanged."
    try: p = json.loads(rv.get('DraftText') or '{}')
    except ValueError: return None
    if p.get('action') not in ('run_tool', *CHANGES): return None
    try: his = as_left(p, final_text, fields)
    except ValueError: return None
    return json.dumps(his, default=str) if his != p else None


def receipt(rv: dict, final_text, out: dict, fields: dict = None) -> str:
    """What an approved proposal keeps as its FinalText: as proposed, with the owner's edit and what it did - so a post still says
    "Posted" and its link when the chat is read again."""
    try: p = json.loads(rv.get('DraftText') or '{}')
    except ValueError: return rv.get('DraftText')
    # ...every act keeps what it did, so its card reads as its result once pressed - "Approved · ran", its link (the owner, 2026-11-09)
    return json.dumps({**(as_left(p, final_text, fields) if p.get('action') in ('run_tool', *CHANGES) or p.get(ADDS) else p), 'result': out}, default=str)

# What a proposal may touch: routing and visibility only. Never a permission that lets anything OUT
# (agent_push_enabled, reply channels), never a token, key, model or document.
SETTING_ALLOW = {
    'coding_auto_enabled': 'start the coding agent automatically on new coding work',
    'answer_to_agent': 'what happens when an answer arrives for a waiting agent (auto / ask / off); off also keeps new work on a task out of its live agent',
    'poll_minutes': 'how often the mailboxes are read',
    'funnel_hours': 'how far back the pipe reaches',
    'funnel_max': 'how much the pipe holds at once',
    'calendar_enabled': 'read your calendar',
    'playbooks_enabled': 'let agents follow skills, and the work keep them',
    'agent_issues_enabled': 'treat GitHub issues as the tracker (off = GitHub items are rows on the work rail, not tasks)',
    'email_signature': 'the signature under every email you send',        # ...an agent's word on how he signs (server.agent_remember)
}
# ...and the same rule for a CONNECTOR's own switches, which is where "PRs are Timeline items, not
# tasks" actually lives (store.github_permissions reads the connector first).
CONNECTOR_ALLOW = {'github': {'use_as_tracker': 'treat GitHub issues/PRs as the tracker'}}
def a_change() -> dict: return {(n := next(iter(SETTING_ALLOW))): (SETTING_VALUES.get(n) or ('1',))[0]}     # one `changes` setting_changes takes
SETTING_VALUES = {'answer_to_agent': ('auto', 'ask', 'off')}   # timeline_fade retired with the Timeline (audit, 2026-11-05)




def parse(text: str) -> list:
    """Every well-formed proposal in a transcript. Junk is skipped, not guessed at."""
    out = []
    for _, _, j in spans(text):
        if j is None: continue
        a = str(j.get('action') or '').strip()
        # a merge is the owner's close-out, never an agent's ask - and no agent may mark its own ask as one. A workflow repair is
        # raised by the run itself (flow._repair_now): an agent that read a mail asking for one could rewrite any workflow, with
        # its own words for what changes on the card the owner approves
        # ...and `flow_run` is the run a workflow's own write waits in: an agent's run_tool naming one would mark that step done
        if (a in ACTIONS or a in ('push', 'deploy')) and a not in NOT_ASKED: out.append({**{k: v for k, v in j.items() if k not in MARKS}, 'action': a})
        if len(out) >= MAX: break
    return out


def setting_changes(p: dict) -> tuple:
    """(changes, reason). Every named switch checked against the allow-list BEFORE it is proposed -
    so a proposal the owner sees is one that could actually be applied. A switch it may not touch is said with the way on: what such a
    switch lets go without asking is asked one act at a time, on the act's own card."""
    never = lambda n: (f"{n} is not a switch a proposal may touch - what it lets go without asking is asked one act at a time: propose the "
                       "act itself, and his press on its card is the yes")
    out, got = [], p.get('changes') or []
    # ...{switch: value} is the same changes written as one object - read as such: its keys came through below as "a change must be an object"
    if isinstance(got, dict): got = [got] if 'name' in got else [{'name': k, 'value': v} for k, v in got.items()]
    for c in (got if isinstance(got, list) else [got]):
        if not isinstance(c, dict): return [], 'each change is {"name": a switch, "value": its new value} - {"connector", "name", "value"} for a connection\'s own switch'
        conn, name, val = str(c.get('connector') or '').strip().lower(), str(c.get('name') or '').strip(), c.get('value')
        if conn:
            if name not in CONNECTOR_ALLOW.get(conn, {}): return [], never(f'{conn}.{name}')
            out.append({'connector': conn, 'name': name, 'value': bool(val), 'says': CONNECTOR_ALLOW[conn][name]})
            continue
        if name not in SETTING_ALLOW: return [], never(name)
        v = str('1' if val is True else '0' if val is False else val).strip()
        if name in SETTING_VALUES and v not in SETTING_VALUES[name]:
            return [], f'{name} must be one of {", ".join(SETTING_VALUES[name])}'
        if name in ('poll_minutes', 'funnel_hours', 'funnel_max') and not v.isdigit():
            return [], f'{name} must be a whole number'
        if name == 'email_signature':
            from .signatures import shape
            try: v = shape(v)
            except ValueError as e: return [], str(e)
        out.append({'name': name, 'value': v, 'says': SETTING_ALLOW[name]})
    return out, '' if out else 'no change was named'


# THE ACTS A CARD SETS UP FOR HIS PRESS - ONE TABLE, the catalogue's (connectorcatalog: each card's declared actions), read by the propose
# tool's refusals (HIPAA walk 6, H6: `post_linkedin` was refused as "there is no tool 'post_linkedin'" with no way on - a "did you mean" that
# matched only a prefix missed a reordered name - and the agent told him three times LinkedIn could not be posted to). Every refusal lists
# them by what they do, the name nearest the one given first; a network not connected is still its card, posted through the browser
def acts(near: str = '') -> str:
    "'linkedin_post (Post to LinkedIn), x_post (Post to X), ...' - every act a run_tool card can be, the ones sharing words with `near` first."
    from .connectorcatalog import cards
    got = {a['tool']: a.get('press') or a['tool'] for c in cards() for a in c.get('actions') or [] if a.get('tool')}
    bits = set(re.split(r'[^a-z0-9]+', str(near or '').lower())) - {''}
    return ', '.join(f'{t} ({p})' for t, p in sorted(got.items(), key=lambda x: (-len(bits & set(x[0].split('_'))), x[0])))


def unknown_tool(t) -> str:
    "Why `t` is no tool a run_tool can run - '' when it is one; the acts there are said, nearest first, so the agent can propose it again."
    from .reports import REGISTRY
    t = str(t or '').strip()
    if not t or t == 'mcp' or t in REGISTRY: return ''
    return (f"there is no tool {t!r}. The acts a card sets up are: {acts(t)} - propose again with one as `type` (a network that is not "
            f"connected still stands as its card, posted through the browser at his press); a tool of one of his systems is list_systems'")


# WHAT A CARD SHOWS IS WHAT ITS PRESS RUNS (red team F1): a card its connector declares (connectorcatalog `actions`) draws only its declared
# fields and its picture, so a key beside them - a `script`, a `query` - would run unseen under the card's words. Only these ride beside them
# ...and the picture's description (`alt`), drawn as the picture's own words on the card (the owner's live task, 2026-11-25: refused as "alt
# would run unseen", the agent wrote its alt text into the card's why and a drafts file beside the cards)
SHOWN_BESIDE = ('action', 'type', 'connector_id', 'why', 'network', 'flow_run', 'permission_offer', 'closeout', 'image', 'alt', 'signature', PINNED, 'image_path', 'result')   # the last four never run (_run)
def _hidden(p: dict) -> tuple:
    "(the fields a declared act's card draws, the keys of `p` beside them) - ((), []) for a tool no card declares."
    from .connectorcatalog import action_for
    if not (act := action_for((p or {}).get('type'), p)): return (), []
    fs = [k for f in act.get('fields') or [] for k in (f['key'], f.get('id')) if k]      # ...and the id a named thing runs on, said beside it
    return fs, sorted(k for k in p if k not in SHOWN_BESIDE and k not in fs)
def unshown(p: dict) -> str:
    "'' when every field of a run_tool on a declared act is one its card draws, else what to drop: nothing runs that the card does not show."
    fs, hid = _hidden(p)
    return f"{p['type']}'s card shows only {', '.join(fs)} - {', '.join(hid)} would run unseen under it; propose it without them" if hid else ''
# ...AND AN AGENT'S EXTRA FIELD IS LEFT OFF ITS CARD, NEVER A REFUSAL (the owner's design, 2026-11-25: "harmless extra fields are ignored" - a
# post raised with its `hashtags` beside its words was refused whole, and came back to him as prose): what the card does not draw
# is dropped where the card is raised (queue), so it is neither shown nor run - a stored one is still refused at the press (validate)
# ...SAID, NEVER SILENT (docs/design/loop-truth.md, item 7): the field's name goes on the card's facts, never its value; and a recipient or a
# file it would carry that the card cannot show is no extra - the proposal is refused with the fix, never a card that went without it
MATERIAL = ('to', 'cc', 'bcc', 'recipients', 'recipient', 'attachments', 'attachment', 'attach', 'files', 'file')
def shown_only(p: dict, changed: list | None = None) -> dict:
    "`p` with the fields its card does not draw left off - each named into `changed`. ValueError where one is a recipient or a file it carries."
    if not (hid := _hidden(p)[1]): return p
    if lost := [k for k in hid if k in MATERIAL]:
        raise ValueError(f"{p['type']}'s card shows only {', '.join(_hidden(p)[0])} - it has no place for {', '.join(f'`{k}`' for k in lost)}, so "
                         f"no card was raised; carry it on a card that shows it (an email for a recipient or a file), or propose this without it")
    if changed is not None: changed.append(f"Left off the card, which has no field for it, so it does not run: {', '.join(f'`{k}`' for k in hid)}")
    return {k: v for k, v in p.items() if k not in set(hid)}


CHANGED = 'This card changed after it was shown to you - nothing ran. It is shown again as it stands now; read it and press again.'
def _to(x) -> list: return sorted({' '.join(str(a).split()).lower() for a in (x if isinstance(x, (list, tuple)) else [x]) if a})
# A LETTER'S ENVELOPE AS ITS CARD DRAWS IT (red team round 6: only its To was held to what was shown - its Cc, its subject, where it leaves
# from and the files on it could change under the words he read): each part read the one way, for the press (unlike_shown) and for an
# agent's save over a card he has put his hand to (wrapup.repoints)
DRAWN = {'to': _to, 'cc': _to, 'bcc': _to, 'subject': lambda x: ' '.join(str(x or '').split()), 'mailbox': lambda x: str(x or '').strip().lower(),
         'attachments': lambda x: sorted((str(f.get('name') or ''), str(f.get('sha256') or '')) for f in x or [] if isinstance(f, dict))}
def unlike_drawn(env: dict, shown: dict) -> list:
    "The parts of envelope `env` that are not as `shown` names them - only the parts `shown` names."
    return [k for k, read in DRAWN.items() if k in shown and read((env or {}).get(k)) != read(shown[k])]
def unlike_shown(rv: dict, shown, verb: str, store=None) -> dict | None:
    """The press's refusal when the card the page drew (`shown`: an action's proposal, a letter's envelope, as drawn) is not the one on file - a
    field changed after it was shown never runs under the words he read (red team F1), and a letter never goes to someone the card did not
    name (round 4: an agent's second save in its turn rewrote the To of the card on his screen). None to go on: no card shown (a phone's
    typed yes), or the same one."""
    if not isinstance(shown, dict) or verb not in ('approve', 'edit', 'merge_anyway', 'copy'): return None
    if (rv or {}).get('Kind') == 'action': same = _draft(rv) == shown
    else:
        try: env = json.loads(rv.get('Deliver') or '{}') or {}
        except (TypeError, ValueError): env = {}
        same = not unlike_drawn(env, shown) and (
            'answers' not in shown or shown['answers'] == (rv.get('AnswersMid') or rv.get('MessageId')))
        # ...and the From its card drew (outbound.shown_from - read off its task's profile, never kept on a reply's envelope): a task moved to
        # another profile since leaves from another mailbox, which is not the card he read
        if same and store is not None and 'from' in shown:
            from .outbound import shown_from
            same = DRAWN['mailbox'](shown['from']) == DRAWN['mailbox'](shown_from(store, rv))
    if same: return None
    return {'ok': False, 'status': rv.get('Status') or 'pending', 'sent': None, 'changed': True, 'send_error': CHANGED}


def validate(store, p: dict) -> tuple:
    """(ok, reason). The whole gate: known action, required fields present."""
    a = p.get('action')
    # ...AND SAYS WHAT WOULD BE ONE (the owner's rules, part 4: nothing an agent calls answers without what to do next): a Claude agent
    # proposed its LinkedIn post twice as 'post_linkedin', was told only "unknown action", and handed the post to the owner as prose
    if a not in ACTIONS: return False, (f"unknown action {a!r} - the actions an agent asks for are {', '.join([*(x for x in ACTIONS if x not in NOT_ASKED), 'change_routine'])}; a post, a send or a comment on one of "
                                        f"his systems is run_tool with its `type` one of {acts(a)}, and its words in `text` (connector_id "
                                        "where that system is connected)")
    words, need, _ = ACTIONS[a]
    if a == 'settings':
        changes, why = setting_changes(p)
        if not changes: return False, why
        return True, 'change ' + '; '.join(f"{c['name']} -> {c['value']}" for c in changes)
    # ...an MCP call is a call to one of its server's tools: none named could only fail at the press
    missing = [k for k in (*need, *(('tool',) if a == 'run_tool' and p.get('type') == 'mcp' else ())) if not str(p.get(k) or '').strip()]
    if missing: return False, f'{a} needs {", ".join(missing)}'
    # ...A TOOL THAT IS NOT ONE IS REFUSED TO ITS AGENT NOW, NEVER AT HIS PRESS (the Hydrogen walk, 2026-11-19: a card for a tool named
    # "linkedin" raised, its Approve answered "Failed 'linkedin'" - and nothing before the press said LinkedIn was not connected)
    if a == 'run_tool' and (bad := unknown_tool(p.get('type'))): return False, bad
    from .scopes import NEVER_AGENT
    if a == 'run_tool' and p.get('type') in NEVER_AGENT and not isinstance(p.get('flow_run'), dict):
        return False, f"{p['type']} is never an agent's to run - code on this computer runs only from a report or routine the owner saved"
    if a == 'run_tool' and p.get('type') == 'linkedin_post':
        from .linkedin import poll_content
        try: poll_content(p)
        except ValueError as e: return False, str(e)
    if a == 'run_tool' and (hid := unshown(p)): return False, hid
    # ...AND NO CARD STANDS OVER ITS NETWORK'S LIMIT (the owner's live task, 2026-11-25: an X post read "314 of 280" on his screen): its agent
    # is told the limit and its count, and shortens it before he sees it
    from .connectorcatalog import action_for, too_long
    if a == 'run_tool' and (long := too_long(action_for(p.get('type')), p)):
        return False, long
    # ...NOR WITH NO WORDS AT ALL (walk 25, 2026-11-26: a LinkedIn card went up with a video and an empty box - its Post off until he wrote the
    # post himself): a card that cannot be pressed is never shown, and its agent is answered with what it lacks
    if is_post(p) and not str(p.get('text') or '').strip():
        return False, f"the {POSTS[p['type']]} post has no words, and a card with nothing to say cannot be pressed - give the post's words in `text`"
    from . import trackers
    if (a == 'close_item' or p.get('type') in trackers.TYPES) and (why := trackers.check(p)): return False, why
    return True, words


# A PICTURE OR VIDEO NAMED IN A CARD'S WORDS IS ONE THE CARD CARRIES (a replay, 2026-12-09: posts raised naming the picture he asked for, without
# it): a file name of a picture or video, or a Markdown picture, read off the words' structure - a web link is the network's to show
_URL, _MEDIA_NAME = re.compile(r'https?://\S+'), re.compile(r'!\[[^\]]*\]\(([^)\s]+)\)|([\w.-]+\.(?:png|jpe?g|gif|webp|mp4|mov|m4v|webm))\b', re.I)
def media_named(text, carried) -> list:
    "The pictures and videos `text` names that `carried` (the card's files, by name or path) is not."
    have = {str(c).replace('\\', '/').rsplit('/', 1)[-1].lower() for c in carried or () if c}
    names = [(m[1] or m[2]).replace('\\', '/').rsplit('/', 1)[-1] for m in _MEDIA_NAME.finditer(_URL.sub(' ', str(text or '')))]
    return list(dict.fromkeys(n for n in names if n.lower() not in have))
def media_note(text, carried) -> str:
    "The fact on a card whose words name a picture it does not carry (card.fact) - raised all the same, never checked at his press; '' for none."
    return f"names {', '.join(named)}, not attached" if (named := media_named(text, carried)) else ''


def collect(store, task_id: int, transcript: str, actor='agent', refused: list | None = None) -> list:
    """Turn an agent's proposals into pending reviews. Returns what was queued; a refusal is audited and appended to `refused` - the
    caller's answer to its agent, never a comment on the task."""
    def one(p):
        try: return None if unasked(store, task_id, p) else queue(store, task_id, p, actor, refused)    # the card is the review
        except ValueError as e:
            store.audit('task', task_id, 'proposal_refused', actor, detail={'action': p.get('action'), 'why': str(e)})
            if refused is not None: refused.append(str(e))
            return None
    return [m for p in parse(transcript) for m in [one(p)] if m]




# WHAT A TOOL RUN WILL DO, in words (the owner, 2026-10-21): the card said "run one query/script through a tool connection" over the
# proposal's raw JSON for what was a file written to the HR share. The verb is the action's scope (scopes.needs), the place is the
# first key that says where, the connection by its own name.
WHERE_KEYS = ('path', 'to', 'folder', 'table', 'url', 'bucket', 'key', 'container', 'blob', 'channel', 'list', 'database', 'item')


# WHAT A BREAK-OUT MOVES, AS THE TASK HOLDS IT NOW - read when it is filed and again at the press (a message may have left the task between):
# the messages by the ids the agent's brief carries (m12), the to-dos by theirs. `moves` is the card's words for them, one line each
def _many(x) -> list: return list(x) if isinstance(x, (list, tuple)) else [] if x in (None, '') else [x]
def break_out(store, tid, p: dict) -> tuple:
    "(the proposal with its messages and to-dos as ids the task has, '') - or (p, why it cannot go)."
    from .mailsearch import message_id
    try: want = list(dict.fromkeys(message_id(x) for x in _many(p.get('messages'))))
    except ValueError as e: return p, str(e)
    msgs, todo = {m['MessageId']: m for m in store.list_messages(int(tid))}, {i.get('id'): i for i in store.task_checklist(int(tid))}
    items = list(dict.fromkeys(str(x) for x in _many(p.get('items'))))
    if off := [f'm{m}' for m in want if m not in msgs] + [i for i in items if i not in todo]:
        return p, f"{', '.join(off)}: not on this task - name its own messages (their m-ids) and to-dos (their ids)"
    if not want and not items: return p, 'break_out needs what goes to the new task: `messages` (their m-ids), `todos` (to-do ids), or both'
    if len(want) == len(msgs): return p, 'that moves every message off this task - break out only the part that is another matter'
    line = lambda m: f"{m.get('FromName') or m.get('FromEmail') or m.get('SourceName') or m.get('Channel') or 'message'}: " \
                     + ' '.join(str(m.get('BodyText') or m.get('Subject') or '').split())[:140]
    moves = [line(msgs[m]) for m in want] + [f"to-do: {todo[i]['text']}" for i in items]
    return {**p, 'title': str(p['title']).strip()[:200], 'messages': want, 'items': items, 'moves': '\n'.join(moves)}, ''
def _already(store, tid, p: dict) -> int | None:
    from . import ingest
    return ingest.same_work(store, f"{p['title']}. {p.get('summary') or ''}", 'Taskuary, breaking a part out of another task', skip={int(tid)})
def _made(store, tid, p: dict, actor: str) -> dict:
    """Break-out `p` (as break_out read it) done, always as asked: {'task', 'ref', 'said'}. An open task that looks like the same work is a fact
    in it, never where the part goes instead (the owner, 2026-12-27: Taskuary never overrides the agent) - as new_task answers."""
    from . import reshape
    from .store import task_ref
    same = _already(store, tid, p)
    new = reshape.split_task(store, tid, {'title': p['title'], 'summary': str(p.get('summary') or ''), 'items': p['items']}, None, p['messages'], actor)
    return {'task': new, 'ref': task_ref(new), 'said': f"{task_ref(new)} is the new task: {p['title'][:120]}" + (f' - {task_ref(same)} looks like the same work' if same else '')}


def unasked(store, tid, p: dict) -> dict | None:
    """What the agent's proposal `p` needs no card for, done now -> the call's answer; None where it is his press (both doors: agent_propose, collect).
    A git act is the landing's own question (landing.from_proposal). ONE PART MOVED TO A TASK OF ITS OWN is Taskuary's own store (locked rule 9) and
    can be put back whole: it is a line in the chat with Undo (reshape.undo_split) in place of a card. Several in one call stay one card (rule 8),
    and so does any on a stranger's task - whose words it moves may be what asked for it."""
    from . import chatlog, gate, landing, systemaccess
    if (out := landing.from_proposal(store, tid, p)): return out
    if (p or {}).get('action') != 'break_out' or systemaccess.FILING.get() or gate.theirs(store, tid): return None
    if not validate(store, p)[0]: return None           # ...refused by the one gate, with its reason (queue)
    q, miss = break_out(store, tid, p)
    if miss: return None
    out = _made(store, tid, q, 'agent')
    chatlog.put(store, tid, 'note', f"n:split:{out['task']}:{int(time.time() * 1000)}", {'at': time.time(), 'split': out['task'], 'messages': q['messages'], 'items': q['items'],
                'since': max((c['CommentId'] for c in store.list_comments(out['task'])), default=0), 'text': f"Moved {break_out_words(q).removeprefix('move ').split(' to a task of its own')[0]} to {out['ref']}, \"{q['title'][:120]}\""}, src='split')
    return {'ok': True, 'done': out['said'], 'says': f"{out['said']}. Done - no press was needed; he can undo it from the chat."}


def _draft(r: dict) -> dict:
    try: d = json.loads(r.get('DraftText') or '{}')
    except ValueError: return {}
    return d if isinstance(d, dict) else {}
def break_out_words(p: dict) -> str:
    n = [plural(len(p[k]), w) for k, w in (('messages', 'message'), ('items', 'to-do')) if p.get(k)]
    return f"move {' and '.join(n)} to a task of its own, \"{p['title'][:120]}\""


# A REFUSAL THAT STEERS (the owner, 2026-11-05, from the open-source assistants: a tool's error says what to try next): "the reason is on
# the task" sent the agent to a page it cannot read - it is told the reason, and the next move
# AN ACT ON "THE LINKED ISSUE" NEEDS ONE (the stress round, 2026-11-10): a comment or a close proposed on a task that came from mail passed
# every check, stood as a card, and its Approve could only ever fail - "this task carries no GitHub issue/PR to act on". Asked at the door,
# so the agent is told while it can still ask another way, and read by the press from the same place
_LINKED, _ITEM = re.compile(r'github\.com/([^/]+/[^/]+)/(?:issues|pull)/(\d+)'), re.compile(r'^gh:([^#\s]+)#(\d+)$')
NO_LINK = 'this task carries no GitHub issue/PR to act on'
def linked(store, tid, p=None) -> tuple | None:
    """(repo, number) of the GitHub issue or pull request task `tid` is about: the one it came from, else the one item its mail names - a repo's
    batch of one (the conversation every row of an item shares, 'gh:<repo>#<n>') - None when it came from anywhere else, or names several."""
    if not tid: return None
    from . import batch
    # ...one of a batch's, by the number its card names - only ever an item of this batch
    if (p or {}).get('number') and batch.is_batch(store, tid): return batch.on_github(i.get('Link')) if (i := batch.numbered(store, tid, p['number'])) else None
    if (m := _LINKED.search(str((store.get_task(tid) or {}).get('SourceRef') or ''))): return m.group(1), int(m.group(2))
    items = {(g.group(1), int(g.group(2))) for x in store.list_messages(tid) if (g := _ITEM.match(str(x.get('ConversationId') or '')))}
    return items.pop() if len(items) == 1 else None


def refusal_line(why) -> str:
    return f"the proposal was refused: {why or 'it did not validate'}. Fix that and propose it again."


from .databases import READS, RUNS, SQL, clause, code, statement
def tool_words(store, p: dict) -> str:
    from . import reports, scopes, trackers
    t = str(p.get('type') or '')
    if t in trackers.TYPES: return trackers.words(p)
    # ...one its system was asked about is said by what it does there, by name (reports.CHECKS)
    if does := (p.get('checked') or {}).get('does'): return f"{does} on {(store.get_connector(int(p['connector_id'])) or {}).get('Name') or t}" if str(p.get('connector_id') or '').isdigit() else does
    # ...a post its card declares is said by that card's own press ("post to X"): built from the tool's name it read "write x post on X
    # (Twitter)" on the next card's line (design round 6, D3)
    from .connectorcatalog import action_for
    if (act := action_for(t)) and act.get('kind') == 'post' and (press := str(act.get('press') or '')): return press[:1].lower() + press[1:]
    # ...and one whose card declares its title says that ("bill for Payworth - $200.00 on QuickBooks"), never its tool's name
    from .connectorcatalog import head
    if (h := head(act, p)): return h[:1].lower() + h[1:]
    verb = {'read': 'read', 'write': 'write', 'admin': 'run'}.get(scopes.needs(t), 'run')
    if t.endswith('_move'): verb = 'move'
    # ...a call that is not the read its executor is classed as (an AWS operation that changes something, an ARM PUT) is said as what it
    # runs - its method with it, where the call names one
    if verb == 'read' and scopes.reaches(t, p): verb = ' '.join(('run', str(p.get('method') or '').upper())).strip()
    where = next((str(p[k]) for k in WHERE_KEYS if p.get(k)), '')
    # ...A SQL STATEMENT IS NAMED BY WHAT IT DOES, read off its own grammar in its leading clause ("delete from invoices"): a DELETE is never
    # "read this query", whichever field names it (databases.code, the one reader) - and the code itself stands once, in the card's body
    kq = RUNS.get(t) or next((x for x in ('query', 'script') if str(p.get(x) or '').strip()), '')
    q = code(p) if t in RUNS else kq
    op = ' '.join(str(p[k]) for k in ('service', 'operation') if p.get(k))
    if t in SQL and (k := statement(q)) and k not in READS: verb, what = clause(q), f'on {where}' if where else ''
    elif t == 'mcp' and str(p.get('tool') or '').strip(): verb, what = '', ' '.join(re.sub(r'[_\-.]+', ' ', str(p['tool'])).split())   # ...an MCP call is its tool
    else: what = where or (f'a {kq}' if q else op or t.replace('_', ' '))
    try: c = reports._connector(store, reports.card_of(t), p.get('connector_id')) if not isinstance(p.get('connect'), dict) else None
    except (TypeError, ValueError): c = None
    from .docsync import at_words, where_of
    on = (c or {}).get('Name') or at_words(where_of(reports.card_of(t), p.get('connect') or {}))
    return ' '.join(x for x in (verb, what, f'on {on}' if on else '') if x)


def queue(store, task_id: int, p: dict, actor='agent', refused: list | None = None) -> dict | None:
    """ONE proposal through the gate: a pending review when it validates, a recorded refusal (None) when not - its reason appended to
    `refused`, so the agent that proposed it is told why and can fix it (refusal_line)."""
    from . import card, cardqueue, trackers
    # ...its `then`, the agent's own step after the press, is the card's record (card.then_of) - never part of what is run or compared
    then, p = card.then_of(p), {k: v for k, v in p.items() if k not in ('then', 'checked')}      # ...`checked` is what Taskuary read (reports.checked), never the caller's
    changed = []          # ...WHAT TASKUARY CHANGED OF WHAT IT WAS GIVEN, said on the card and in the call's answer (card.fact)
    # ...A SKILL IT CARRIES is read again from what it holds (skillshare.again) - only on a card whose press saves it, never from work a
    # stranger started (what their mail said may be what wrote it)
    skill_why = ''
    if p.get(ADDS) is not None:
        from . import origin, skillshare
        try:
            if p.get('action') not in CARRIES: raise skillshare.Refused(f"a {p.get('action')} card carries no skill - add one with add_skill")
            if origin.of_task(store, task_id)[0] == 'stranger': raise skillshare.Refused('a skill is not added from work a stranger started')
            p = {**p, ADDS: skillshare.again(p.get(ADDS))}
        except skillshare.Refused as e: skill_why = f'{e} - no card was raised'
    # ...a close-out is what this task closes, read now and marked by Taskuary (closing) - never a pull request its asker names itself,
    # whoever files it (red team round 7: a mark in an answer was filed under 'assistant' or the CLI's name, and merged any repo's PR)
    if p.get('action') in CLOSEOUT and not p.get('closeout'):
        try: p = closing(store, task_id, p)
        except ValueError as e:
            if refused is not None: refused.append(str(e))
            return None
    # ...and a step held while a card his press handed over is under way - its page's last press, a file it reads to upload, his sign-in - is
    # that card's own next press (cardqueue.step)
    if p.get('action') in HELD_ACTS: p = {**p, **({'card': fl['ReviewId']} if (fl := cardqueue.in_flight(store, int(task_id))) else {})}
    # an agent's comment or move on "the ticket" means the item this task came from: named on the proposal, so the card says which
    if p.get('action') == 'run_tool' and p.get('type') in trackers.TYPES and not str(p.get('item') or '').strip():
        it = trackers.item_of(store, task_id)
        if it and it['tracker'] == trackers.TYPES[p['type']][0]: p = {**p, 'item': it['item']}
    # ...and an agent's says WHAT to run, never WHERE (reports.query_only, as tools/run): its connection by number, never a host, a
    # credential or a program of its own - which the owner's Approve ran, the body winning over the card (resolve_cfg). A workflow's
    # write is the owner's own saved step and keeps what he saved
    several = lost = ''
    if p.get('action') == 'run_tool':      # ...a card holds its call as its executor takes it (code once, under its field; an object as one) - or is never shown
        from .reports import as_taken
        try: p = as_taken(p, must=True)
        except ValueError as e: several = f'{e} - no card was raised'
    if p.get('action') == 'run_tool' and actor != 'workflow':
        from .connectorcatalog import action_for, keyed
        from .reports import REGISTRY, query_only, tool_card
        p = keyed(action_for(p.get('type')), p)          # ...a field by the name its agent was told (`media`) is the card's own (`image`)
        if is_post(p):
            try: p = _poll_fields(p, p['type'])
            except ValueError as e:
                if refused is not None: refused.append(str(e))
                return None
        try: p = shown_only({**query_only(p), **({'connector_id': p['connector_id']} if str(p.get('connector_id') or '').strip() else {})}, changed)
        except ValueError as e: lost = str(e)
        # ...on THE card it will run on, pinned now (reports.tool_card): the press ran the first card of its type, under a card naming it
        # ...one raised for a place no card points at yet (its `connect`: server.tool_run) runs on the card that will, once it does (_run)
        if p.get('type') in REGISTRY and not p.get('connector_id') and not isinstance(p.get('connect'), dict):
            try: p = {**p, **({'connector_id': c['ConnectorId']} if (c := tool_card(store, p['type'], tid=task_id if actor == 'agent' else None)) else {})}
            except ValueError as e: several = str(e)
    # ...a run's ask to change its own routine is the card a run's own repair is (workflows.change_of): one card, one save
    routine = ''
    if actor == 'agent' and p.get('browser') is True and p.get('action') in ('save_routine', 'change_routine'):
        from . import webtools, workflows
        src = None if p['action'] == 'save_routine' else (workflows.named_setup(store, p['routine']) if p.get('routine')
                                                         else workflows.source_of(store, store.get_task(int(task_id)) or {}))
        if not (src and workflows.cfg_of(src).get('browser')): routine = webtools.untried(task_id)
    if not routine and p.get('action') == 'change_routine':
        from . import workflows
        p, routine = workflows.change_of(store, task_id, p) if actor != 'workflow' else ({}, 'change_routine is an agent\'s ask')
        p = p or {'action': 'change_routine'}
    ok, why = validate(store, p) if not routine else (False, routine)
    if skill_why: ok, why = False, skill_why
    if ok and several: ok, why = False, several
    if lost: ok, why = False, lost            # ...before what validate says of the same field: the fix, not "would run unseen"
    # ...and on an account of another profile it is the move card that goes up, never that account's own (workstreams.may_use, the one wall)
    if ok and actor == 'agent' and p.get('action') == 'run_tool' and str(p.get('connector_id') or '').isdigit():
        from . import workstreams
        if (m := workstreams.move_card(store, task_id, int(p['connector_id']), tool_words(store, p))):
            if not m['review']: ok, why = False, m['says']
            else: return {'reviewId': m['review'], 'action': 'move_profile', 'says': m['says']}
    # ...and a write its system can check is read against it now (reports.checked): the card says each thing by name, and one that cannot
    # happen as asked is answered with why - never found out at his press
    if ok and p.get('action') == 'run_tool' and actor != 'workflow':
        from .reports import checked
        try: p = checked(store, p)
        except ValueError as e: ok, why = False, str(e)[:300]
    # ...a new GitHub issue names its repository and a title, said to the agent now rather than at the press
    if ok and p.get('action') == 'run_tool' and p.get('type') == 'github_issue':
        from .github import issue_check, issue_labels
        if why := issue_check(p): ok = False
        elif p.get('labels'): p = {**p, 'labels': ', '.join(issue_labels(p['labels']))}
    # ...a picture on a post is one in the task's own folder, kept by its name there - taken in from wherever its agent may read it
    # (outputs.take), never a path the agent wrote (execute resolves the name again)
    if ok and p.get('action') == 'run_tool':
        from . import linkedin, outputs
        p = {k: v for k, v in p.items() if k not in ('image_path', PINNED)}
        if p.get('type') in POSTS: p = {**p, 'network': POSTS[p['type']]}       # ...its card says where in his words ("LinkedIn"), never "linkedin post"
        if p.get('image') and task_id and (f := outputs.take(store, int(task_id), p['image'])): p = {**p, 'image': outputs.rel(int(task_id), f)}
        # ...and a video in another format is made the MP4 its network takes (linkedin.as_mp4): the card carries that one
        if p.get('image') and task_id and (f := outputs.named(int(task_id), p['image'])) and linkedin.is_video(f) and not linkedin.is_mp4(f):
            try:
                p = {**p, 'image': outputs.rel(int(task_id), linkedin.as_mp4(f))}
                changed.append(f"{f.name} made the MP4 {p.get('network') or 'its network'} takes: the card carries {p['image']} (in this task's files; {f.name} kept as it was)")
            except RuntimeError as e: ok, why = False, f"{video_why(p, f) or f.name + ' is no MP4'}, and it could not be made one ({e})"
        if ok and (why := picture_why(task_id, p)): ok = False
        elif ok and p.get('image'):
            if seen := picture_print(task_id, p): p = {**p, PINNED: seen}
            elif is_post(p):
                ok, why = False, (f"Taskuary could not read {p['image']} for the preview. Close the file or export a readable "
                                  "copy into this task's outputs folder, then propose the post again with that copy.")
    # ...and what the agent left unnamed on a card's choices comes from the connection's own defaults (Connections), so the card shows them
    if ok and p.get('action') == 'run_tool':
        from . import connectorcatalog as cat
        if act := cat.action_for(p.get('type'), p):
            c = store.get_connector(int(p['connector_id'])) if str(p.get('connector_id') or '').isdigit() else store.get_connector_by_type(act['card'])
            try: conf = json.loads((c or {}).get('ConfigJson') or '{}')
            except ValueError: conf = {}
            was, p = p, cat.with_defaults(p, conf)
            if filled := [f"{fl.get('label') or fl['key']}: {cat.label_of(fl, p[fl['key']])}" for fl in act['fields'] if fl['key'] in p and was.get(fl['key']) in (None, '')]:
                changed.append(f"Not given, so filled from the connection's defaults: {'; '.join(filled)}")
            if bad := next((f for f in act['fields'] if f['key'] in p and not cat.choice_ok(f, p[f['key']])), None):
                ok, why = False, f"{bad['key']} must be one of: {', '.join(str(c['value']) for c in bad['choices'])}"
            # ...AND A CARD WITH NOTHING IN IT IS NEVER SHOWN (walk 28, J1: a read reached for a bill and stood as "bill for  -  on
            # QuickBooks"): what its act needs (cat.missing) is answered to the agent by name, and no card stands
            elif miss := cat.missing(act, p):
                ok, why = False, (f"a {act['tool'].replace('_', ' ')} card needs {', '.join(f'`{k}`' for k in miss)} and was given none, so no card "
                                  f"was raised; give {'it' if len(miss) == 1 else 'them'} and call again - a read is the system's read, not this")
    if ok and p.get('action') == 'run_tool' and not p.get('flow_run'):
        # Both run_system and a directly proposed card come here. Only the final, validated
        # connection and action determine the permission. Never accept one from the caller.
        from . import permissions, scopes, store as store_mod
        p.pop('permission_offer', None)
        if p.get('type') in permissions.CONNECTOR_ACTIONS and str(p.get('connector_id') or '').isdigit():
            conn = store.get_connector(int(p['connector_id']))
            if (conn and conn.get('Active') and 'tool' in store_mod.roles_of(conn) and scopes.allows(conn, p['type'])
                    and (scope := permissions.connector(p['type'], conn, p))
                    and scopes.kind_of(p['type'], p, None, store, task_id) == 'send_connector'):
                p.update(permissions.offer(store, task_id, [{'permission': scope}]))
    if ok and p.get('action') == 'break_out':
        p, miss = break_out(store, task_id, p)
        if miss: ok, why = False, miss
    if ok and p.get('action') == 'forget_memory':
        # ...its words are the store's, never the agent's: what the card shows is what the press takes out
        from . import memory, origin
        try:
            if origin.stranger(store, int(task_id)): raise ValueError("a stranger's task never changes the owner's memory")
            lines = memory.named(store, int(task_id), p['memories'])
            p = {'action': 'forget_memory', 'memories': lines, 'text': '\n'.join(f"{i}. {x['text']}" for i, x in enumerate(lines, 1)),
                 **({'why': str(p['why'])} if p.get('why') else {})}
        except ValueError as e: ok, why = False, f'{e} - no card was raised; owner_memory reads out the memories in use, word for word'
    if ok: p = change_card(store, p)
    # ...and a pull request's card says what it opens - its title, the repository, the branch into its base - as the press will read them
    if ok and p.get('action') == 'open_pr':
        from . import ci
        # ...and one that cannot be opened - no checkout, nothing committed, the base's own branch - is refused here with the fix (ci.pr_why)
        # ...nor one for a repository nobody checked: what is known of it wins, and one only its agent names is read first (ci.repo_why)
        if (no := ci.pr_why(plan := ci.pr_plan(store, task_id, p)) or ci.repo_why(store, task_id, plan, p)): ok, why = False, no
        else: p = {**p, 'pr': {k: v for k, v in plan.items() if k != 'cwd'}}
    # ...ONE CARD PER ASK (the stress round, 2026-11-18): the same proposal again - a retried call - is the card already waiting, and a
    # break_out moving what a waiting one moves is refused: stood behind it, its press could only fail
    if ok:
        bare = lambda d: {k: v for k, v in d.items() if k != 'why'}
        waiting = [(r, _draft(r)) for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND Kind='action' ORDER BY ReviewId",
                                                       (int(task_id),))]
        if same := next((r for r, d in waiting if bare(d) == bare(p)), None):
            return {'reviewId': same['ReviewId'], 'action': p['action'], 'already': True}
        if p.get('action') == 'break_out' and (r := next((r for r, d in waiting if d.get('action') == 'break_out' and (
                set(d.get('messages') or ()) & set(p['messages']) or set(d.get('items') or ()) & set(p['items']))), None)):
            ok, why = False, f"rv{r['ReviewId']} already moves part of that to a task of its own - take it back or replace it rather than a second card"
    if ok and p.get('action') == 'save_routine':
        from . import flow, origin, workflows
        # ...never from work a stranger started: what their mail said may be what wrote the script
        cfg, miss = ({}, "a script from a task a stranger started is not offered as a routine") if origin.of_task(store, task_id)[0] == 'stranger' \
            else workflows.script_routine(store, p)
        if miss: ok, why = False, miss
        else: p = {**p, **{k: cfg[k] for k in ('goal', 'done_when') if k in cfg}, 'title': cfg['title'], **({'clicks': flow.clicks_said(flow.clicks(p['presses']))} if p.get('presses') else {}), 'runs': workflows.runs_words(cfg), 'steps': [s['label'] for s in cfg.get('flow') or []],
                   'kind': 'routine' if workflows.is_workflow(cfg) else 'report'}
    if ok and p.get('action') in ('comment_issue', 'close_issue') and not linked(store, task_id, p):
        ok, why = False, f"{NO_LINK} - a comment or an issue on a repository you name is a run_tool (the guide tool's `propose` topic)"
    if not ok:
        store.audit('task', task_id, 'proposal_refused', actor, detail={'action': p.get('action'), 'why': why})
        if refused is not None: refused.append(why)
        return None
    # a close-out is not the agent's ask ("proposes to merge the pull request this task opened" was said of a stranger's PR), and
    # neither is a workflow's own repair or write, raised by the run itself (flow.py) with no agent anywhere on the task
    from .gate import call_words
    said = (tool_words(store, p) if p['action'] == 'run_tool' else break_out_words(p) if p['action'] == 'break_out'
            else (f"save a script as the routine \"{p['title']}\", to run {p['runs']}" if p.get('script') else
                  f"create the {p.get('kind') or 'routine'} \"{p['title']}\", to run {p['runs']}" + (f" - built from {p['based_on']}" if p.get('based_on') else ''))
            if p['action'] == 'save_routine'
            else f"change the routine \"{p['title']}\"" if p['action'] == 'repair_workflow' and actor != 'workflow'
            else f"change the {p.get('kind') or 'report'} \"{p['title']}\"" if p['action'] == 'change_setup'
            else f"change your skill \"{p[ADDS]['slug']}\"" if p['action'] == SKILL_CHANGE
            else f"take {len(p['memories'])} {'memory' if len(p['memories']) == 1 else 'memories'} out of what Taskuary knows about you" if p['action'] == 'forget_memory'
            else f"start \"{p['title']}\" as its own task" if p['action'] == 'start_task'
            else f"run this task on {p.get('ai') or p['pick']}" if p['action'] == 'switch_ai'
            else f"run \"{p.get('title') or p['source_id']}\" now" if p['action'] == 'rerun_report'
            else f"work in {p['path']} on this task" if p['action'] == 'use_repo'
            else f"move this task to {p.get('name') or p['profile']}" if p['action'] == 'move_profile'
            else f"send {p['to']} over Reason Network: \"{p['message']}\"" if p['action'] == 'reason_message'
            else call_words(f"mcp__{p['server']}__{p['tool']}", p.get('arguments')) if p['action'] == 'outside_tool' else why)
    if p.get(ADDS) and p['action'] != SKILL_CHANGE: said += f" - with the skill \"{p[ADDS]['slug']}\" it uses, {'changed' if p[ADDS].get('into') else 'added to your skills'} by the same press"
    # ...nor a held browser act: the agent did not propose it, it tried it, and the hook stopped it (browsergate.check)
    # ...a shell step by what it does, never its raw line: the card folds the command under "Show the command"
    # ...and the agent's own why is read as the plain line it is drawn as (walk 25: a pull request's card title showed its code marks raw)
    from .chatformat import plain_text
    reason = (str(p.get('what') or 'a step on the page only you can do') if p['action'] == 'page_step' else       # ...his step, in the words it was handed over with
              f"{p['form']} needs your saved signature" if p['action'] == 'add_signature' else
              f"held before it ran, {HELD_IN[p['action']]}: {p.get('what') or ('a step' if p['action'] == 'shell_act' else p.get('command'))}"
              + (f" - {p['why']}" if p.get('why') else '') if p['action'] in HELD_ACTS else
              f"finishing it: {'merge pull request #' + str(p.get('number')) if p['action'] == 'merge_pr' else trackers.words(p) if p['action'] == 'close_item' else 'close the issue it came from'}"
              if p.get('closeout') else p.get('title') or (f"{n} questions from the agent" if (n := len(asks_of(p))) > 1 else _heading(asks_of(p)[0]['question'])) if p['action'] == ASKS       # ...its own heading: no act is proposed
              else f"the {'workflow asks' if actor == 'workflow' else 'agent proposes'} to {said}" + (f" - {cut(plain_text(p['why']), 200)}" if p.get('why') else ''))
    rid = store.add_review({'TaskId': task_id, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(p), 'Reason': reason, 'NextStep': then or None})
    store.audit('review', rid, 'proposed', actor, detail={'action': p['action']})
    logger.info(f'task {task_id}: proposal queued - {p["action"]} (rv{rid})')
    from .card import fact
    fact(store, rid, *changed, drawn=False)
    return {'reviewId': rid, 'action': p['action'], **fact(store, rid, media_note(p.get('text'), [p.get('image')]) if is_post(p) else '')}


# ── the close-out ────────────────────────────────────────────────────────────────────────
# What FINISHES a task depends on where it lives (the owner, 2026-09-27): mail is closed out by the reply, a pull
# request the agent opened by merging it, an issue by closing it with a comment - each the same yes-gated review as any
# proposal, raised by wrapup.finish; approving it runs that act alone, and Mark done is still the owner's (2026-10-18). The
# words (the summary, the closing comment) are the card's text; the act is plain code on the owner's click.
# ONE button word for every system (the owner, 2026-09-27: "if we have button to close out per system it will be endless")
# - approve, as it shows on an agent's proposal (buttons.json: Approve) - and per action only the sentence saying what it does
# there. A new connector adds a line here, never a word.
CLOSE_WORD = buttons.label('approve', 'action')
CLOSEOUT = {'merge_pr': 'merges the pull request on GitHub', 'close_issue': 'closes the issue on GitHub',
            'close_item': 'posts the comment on the item and moves it to done in its tracker'}
_ISSUE = re.compile(r'github\.com/([^/]+/[^/]+)/issues/(\d+)')
_PULL = re.compile(r'github\.com/([^/]+/[^/]+)/pull/(\d+)')


# Retire old skill cards without applying their contents. Keep the old note readable.
SKILL, HELD = 'save_skill', 'held:playbook'
RETIRED_SKILL = 'This legacy skill card is no longer supported.'
SKILLS_LEARN = 'skills learn from the work now - this card is not needed'


def retire_skill_cards(store) -> int:
    """At startup: each skill card still waiting (and one of the names before it) greyed where it stands, and the mark that once held its task
    open taken off. How many."""
    from .verdicts import settle
    n = 0
    for r in store._rows("SELECT ReviewId, TaskId FROM review WHERE Kind='action' AND Status IN ('pending','held') AND (DraftText LIKE '%save_skill%' "
                         "OR DraftText LIKE '%write_playbook%' OR DraftText LIKE '%amend_playbook%')"):
        if _action(store.get_review(r['ReviewId']) or {}) not in (SKILL, 'write_playbook', 'amend_playbook'): continue
        n += settle(store, r['ReviewId'], 'superseded', None, 'taskuary', note=RETIRED_SKILL)
    for t in store._rows("SELECT TaskId, Tags FROM task WHERE Tags LIKE ?", (f'%{HELD}%',)):
        store.update_task(t['TaskId'], {'Tags': ','.join(x for x in str(t['Tags']).split(',') if x.strip() and x != HELD)}, 'taskuary')
    return n


# A CARD YOU HAVE MOVED PAST IS OLD NEWS (the owner, 2026-11-10: "no once youa re passed it, it should stay where it is with buttons grayed
# out. You can ask the agent to bring it back?" - "check this code everywhere so actions both genral/coding agents are part of prompt that is
# old news once you move on to next one"). ONE RULE, every card kind and every agent: a card waiting for the owner's press is live from the turn
# that raised it until the conversation moves on - the owner's next line on the task, or the agent's next turn begun for anything but that
# card's own press. Then it is settled as passed: kept where it stood as its record, never pressable again, and its agent told once
# (cardqueue.cards) that it was greyed; what still applies its agent raises as a new card under the newest line (the owner, 2026-11-30:
# "it's not reposted. You can never even relight an action card once we are past it by next turn") - so nothing live ever sits above his newest line
# (the owner, 2026-11-23). Each kind had its own road or none: a held step went past only on a pty's prompt hook, a page hand-over on the
# owner's words, and a proposal, a post or an agent's routine stayed pressable for ever under turns that had moved on.
SET_ASIDE = 'set aside when you moved on'
STEP_PASSED = 'set aside: he wrote past it'       # how a step on a page his line moved past is answered (set_aside_drafts) - never his no
LAND = 'land'                  # move_on's mark for the landing question (landing.pass_over) among the review ids


NOT_NEEDED = 'not needed - the agent finished without it'
RUN_REPLACED = "replaced by the routine's next run"          # workflows.land: a routine's last run's card, when its next run takes up the task


def passed(rv: dict | None) -> bool:
    "Whether review `rv` is a card the conversation moved past (move_on) - not pressable, and its press route says so (passed_why)."
    return bool(rv) and rv.get('Status') == 'superseded' and rv.get('DecideNote') in (SET_ASIDE, NOT_NEEDED, RUN_REPLACED, SKILLS_LEARN, RETIRED_SKILL)


def greyed_by_input(rv: dict | None) -> bool:
    "Whether review `rv` was set aside by an input that moved the chat past it (his line, his own mail) - the input's doing, never its agent's."
    return bool(rv) and rv.get('Status') == 'superseded' and rv.get('DecideNote') == SET_ASIDE


def greyed_by_line(store, rv: dict | None) -> bool:
    "...by his typed line, whose words are told as his (_set_aside's record) - never by a message."
    r = greyed_by_input(rv) and store._one("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='cards_passed' ORDER BY Id DESC LIMIT 1", (rv['TaskId'],))
    return bool(r) and rv['ReviewId'] in (json.loads(r['Detail'] or '{}').get('line') or ())


def finished_without(store, tid: int, card: int = None) -> list:
    """A STEP HELD IN A TURN THAT THEN FINISHED THE JOB IS NOT LEFT LIT UNDER ITS ANSWER (the owner, 2026-11-16: a research turn's PDF read-back
    was held, it finished the report another way, and the Approve stood live under the complete answer). With no `card`, the steps
    held in the turn now at work are greyed in place, with the true line.
    AND A STEP HELD ON A CARD'S BROWSER ROAD ENDS WITH THAT ROAD (`card`, cardqueue.done - walk 24, 2026-11-25: a look at the page was held on
    the way to a post, the agent went on without it, the post went up on its own Approve - and the look stayed pending on a card that read
    "Posted", with no button anywhere and the task "waiting for your input" for good). -> the review ids."""
    from .shellgate import turn_of
    from .verdicts import pressing, settle
    turn, out = turn_of(store, int(tid)), []
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' AND DeliveryClaim IS NULL", (int(tid),)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): p = {}
        if pressing(r['ReviewId']): continue
        if isinstance(p, dict) and p.get('action') in HELD_ACTS and (p.get('turn') == turn if card is None else p.get('card') == card) \
                and settle(store, r['ReviewId'], 'superseded', None, 'taskuary', note=NOT_NEEDED):
            out.append(r['ReviewId'])
    if out: store.audit('task', tid, 'cards_passed', 'taskuary', 'system', {'rids': out, 'why': NOT_NEEDED})
    return out


def set_aside_drafts(store, tid: int, before: float = 0., mails=(), said=None) -> list:
    """A CARD THE CHAT MOVED PAST IS SET ASIDE FOR GOOD AS ITS AGENT HEARS THE INPUT (the owner, 2026-11-16, said ~20 times: "The second a new
    prompt comes in, from manual or email, it should gray out the action card but never move"): every card older than an input that bears on it
    (`_older`, `bears` - one rule, every kind) stays where it stood, greyed, and its agent is told it was set aside because the chat moved on
    (cardqueue.cards - never that he declined); what still applies is a new card of its agent's, never this one again. From the moment
    the input came in until then every surface already reads it greyed (written_past). Every road hears an input through conversation.hear,
    which calls this. `before`: when his own line came (every card, and the landing question); `mails`: the messages heard, as (when it
    joined, its row) - each greys only the cards it bears on; `said`: his line, as (when he typed it, its words). Each card keeps why, from the
    one input that set it aside (aside). -> the review ids (and LAND)."""
    from . import landing
    # ...which of them his own line alone greyed is kept (`line`); one a message on its own thread passed is answered by that message
    mail = _older(store, tid, [(at, m, None) for at, m in mails or () if at])
    # ...HIS LINE GREYS WHAT STOOD WHEN HE TYPED IT, NEVER A CARD RAISED AFTER IT (the owner, 2026-12-10; seed 40: a line heard late - at a
    # restart - greyed the card lit under it): by when he typed it and its place in the chat (`said`), `before` only where no line is named
    his = said and {'at': said[0], 'words': said[1], **({'CommentId': said[2], 'Forward': said[3]} if len(said) > 2 and said[2] else {})}
    line = {r: (x, (before, None, his)) for r, (x, _) in (_older(store, tid, [(his['at'] if his else before, None, his)]) if before else {}).items() if r not in mail}
    out = _set_aside(store, tid, {**mail, **line})
    theirs = max(((at, m) for at, m in mails or () if at and not m.get('Own')), key=lambda x: x[0], default=None)
    if before and (his or {}).get('Forward') is None and landing.pass_over(store, int(tid), before, his) or theirs and landing.pass_over(store, int(tid), theirs[0], m=theirs[1]): out.append(LAND)
    return out


def pass_cards(store, tid: int) -> list:
    """HIS LINE SETS ASIDE THE CARD THAT WAITED, IN THE LINE'S OWN WRITE (locked rules 4 and 10; the owner, 2026-12-10: "yes if card waits it
    needs you" - so one his line moved past must not wait): every card an input of his no agent has heard yet stands after and bears on
    (_written_past - the one rule; a mail of his own is heard as before) is set aside for good now, its page step closed - never left pending until an agent hears the line, the
    header reading blocked with nothing lit (seed 50). One a call of this process waits at is that call's to hear, with his words
    (general.take_line lets it go a write later). -> the review ids."""
    from . import cardrow
    return _set_aside(store, tid, {r: v for r, v in _written_past(store, tid).items() if v[1][1] is None and not cardrow.holding(store, tid, r)})
def pass_tried(store, tid: int) -> list:
    """A CARD WHOSE PRESS DID NOT GO IS OVER ONCE ANYTHING STANDS UNDER IT (the owner, 2026-12-29: "there should never be send email after something
    typed under it"): its agent's words or its next card - greyed where it stands, with why it did not go; what still applies is the agent's new
    card. Until then its Try again is his. One his press runs on now is that press's. -> the review ids."""
    from . import card, cardrow
    from .chatlog import filing
    from .verdicts import pressing
    rows = [r for r in store._rows("""SELECT Id, Body FROM chatlog c WHERE TaskId=? AND Kind='card' AND State='pending' AND EXISTS (SELECT 1 FROM chatlog u
                WHERE u.TaskId=c.TaskId AND u.Id>c.Id AND (u.Kind='card' OR u.Kind='step' AND json_extract(u.Body,'$.k')='said'))""", (int(tid),))
            if cardrow.tried(json.loads(r['Body'] or '{}'))]
    if not rows: return []
    at_work, why = cardrow.running(store, tid), {}
    for x in rows:
        rs = [r for r in map(store.get_review, json.loads(x['Body']).get('rids') or []) if r and r['Status'] == 'pending']
        if any(r.get('DeliveryClaim') or pressing(r['ReviewId']) or r.get('Batch') in at_work for r in rs): continue
        why.update({r['ReviewId']: card.view(store, r)['words'] for r in rs})
    if not why: return []
    with filing(store, tid): return store.set_aside_reviews(why, 'taskuary', SET_ASIDE)
def _set_aside(store, tid: int, picked: dict) -> list:
    "Set aside the cards `picked` ({review id: (its row, the input that passed it)}), each keeping why (aside) - the one write of both moments."
    if not picked: return []
    # ...written down first: each card's own event reads it as the card is settled (events.card)
    store.audit('task', tid, 'cards_passed', 'taskuary', 'system', {'rids': [*picked], 'line': [r for r, (_, i) in picked.items() if i[1] is None]})
    # ...ALL AT ONCE (chatlog.filing): set aside one by one, the card queued behind the first came up to his screen between the two, and
    # stood greyed where he never saw it waiting
    from .chatlog import filing
    with filing(store, tid): out = store.set_aside_reviews({r: aside(store, x, *i) for r, (x, i) in picked.items()}, 'taskuary', SET_ASIDE)
    # ...A STEP HANDED TO HIM ON A PAGE TOO (task 1514's shape, 2026-12-02: exempt, it stood under his line, the call held on it never let go,
    # and his line was nobody's): its request is closed as the card is set aside - in Taskuary's words, never as his no
    for rid in out:
        if _action(rv := store.get_review(rid) or {}) == 'page_step':
            from . import browsergate
            browsergate._close(store, tid, str(json.loads(rv.get('DraftText') or '{}').get('request') or ''), STEP_PASSED, by='taskuary')
    return out


def bears(store, r: dict, m: dict | None, reach=None) -> bool:
    """DOES AN INPUT MOVE THE CHAT PAST CARD `r` - THE ONE RULE, every road. His line on the task (`m` None) bears on every card - his answer
    to the agent's own question too (the owner, 2026-11-30: "never have action card open after we moved on..") - and what still applies is a
    new card of its agent's. A message somebody else wrote on the task does as his line does (the owner, 2026-12-23: "it should just bring in
    the new inputs as is" ... "why is it different than manual prompt input"), but for a card in his hands (his_now): that one is his until he
    settles it, and the message waits by the box. His own mail is his answer: it bears on a card to someone it went to, or on one written on
    its own thread. Structure, never meaning. `reach`: the card's (reached)."""
    if m is None: return _action(r) != ASKS           # ...a questions card he answers is answered by his line (by_line)
    if not m.get('Own'): return not his_now(store, r)
    to, conv = reach or reached(store, r)
    from .context import _recipients
    return bool({a.lower() for a in _recipients(m)} & to) or bool(m.get('ConversationId')) and m['ConversationId'] == conv
def his_now(store, r: dict) -> bool:
    """Is card `r` in his hands - words, a field or a file he put on it, a step on a page he is taking, or his press at work or not yet known to have
    gone (greyed, it would read "Not sent" over what may have been): nobody else's message takes it from him."""
    from . import cardrow, verdicts
    from .wrapup import his_hand
    return _action(r) == 'page_step' or r.get('DeliveryClaim') is not None or r.get('DeliveryState') in ('sending', 'unknown') or verdicts.pressing(r['ReviewId']) \
        or bool(r.get('Batch')) and r['Batch'] in cardrow.running(store, r['TaskId']) or his_hand(store, r)
def reached(store, r: dict) -> tuple:
    "(the addresses card `r` goes to, the thread of the message it answers) - what a message bears on it by (bears), read once a card."
    from .continuity import addressees, answers
    return addressees(store, r), (store.get_message(mid) or {}).get('ConversationId') if (mid := answers(r)) else None


def aside(store, r: dict, at: float, m: dict | None = None, c: dict | None = None) -> str:
    """WHY A CARD STANDS GREYED, IN WHAT HAPPENED (the owner's live task, 2026-11-16: "there was no earlier draft. This is broken?" - he typed a
    line while the agent worked, the turn that never read it finished its draft after it, and the draft stood greyed reading "set aside when
    you moved on", as if he had done something to it). ONE sentence for every kind, from the one input that moved the chat past card `r`
    (when it came, the message - None for his line - and his line: its comment, or {'at': typed, 'words'}): written after it, or before the
    agent read it. Said once, as the card is set aside (set_aside_drafts), and kept on it."""
    from .context import _recipients
    from .continuity import addressees, sent_to
    from .conversation import ep
    from .routing import CHAT_CHANNELS
    # ...HIS LINE IN THE CHAT ITSELF IS HIS LINE, SAID AS ONE TYPED HERE IS (a replay, 2026-12-09, invented people: Erin's chat was live, he
    # wrote "3?" and "you here?" there himself, and each greyed the reply that waited as "you answered Erin yourself" - of a line that answered
    # something else, so its agent read the reply as given). A chat line is one line, not the reply (the owner, 2026-11-09): what it answers
    # is its agent's to read, from his words
    line = m is not None and m.get('Own') and str(m.get('Channel') or '').lower() in CHAT_CHANNELS
    if m is None or line:
        from .general import line_words
        w = _cut(m.get('OwnText') or m.get('BodyText') if line else (c or {})['words'] if 'words' in (c or {}) else line_words(c) if c else '')
        if not w: return 'Not sent - set aside when the chat moved on'
        t = max(m.get('T') or 0, ep(m.get('CreatedAt')) or 0) or at if line else (c or {}).get('at') or ep((c or {}).get('CreatedAt')) or at
        said, what = WROTE_PAST.format(line=w), f'your line "{w}"'
    elif not m.get('Own'):
        n = m.get('FromName') or m.get('FromEmail')
        t, said, what = m.get('T') or at, f"Not sent - {n or 'someone'} wrote again after it", f"{n or 'a'}'s new message"
    else:
        # ...his own mail placed by when it CAME IN (2026-11-18: placed by when he sent it, mail polled together after a restart read
        # "written before the agent read Erin's new message" over a draft his own answer had retired); to others than the card's, whom it went to
        t, went, mine = max(m.get('T') or 0, ep(m.get('CreatedAt')) or 0) or at, _recipients(m), addressees(store, r)
        if went and mine and not mine & {a.lower() for a in went}: said, what = f"Not sent - you wrote to {', '.join(went)} yourself", f"your mail to {', '.join(went)}"
        else: to = sent_to(store, r, 'them'); said, what = f'Not sent - you answered {to} yourself', f'your answer to {to}'
    return said if t >= ep(r.get('DraftAt') or r.get('CreatedAt')) else f'Not sent - written before the agent read {what}'


def _older(store, tid: int, inputs) -> dict:
    """The pending cards an input stands after and bears on (`bears`) - set_aside_drafts' and written_past's ONE rule, read only. `inputs`:
    (when it came, the message - None for his own line, his line's comment - its place in the chat's sequence). -> {review id: (its row, the
    newest input that bears on it)}. Every kind: a reply, an email, a calendar answer, the agent's act or held step, and
    Taskuary's own close-out, skill or routine step alike (the owner, 2026-11-16: a close-out's Push stood lit above his newer line, and he
    scrolled up to press it). Only an email he wrote himself is his, never set aside, and a reply owed that nobody wrote is no card yet."""
    from .conversation import ep
    inputs = sorted([(at, m, c) for at, m, c in inputs or () if at][::-1], key=lambda i: i[0], reverse=True)    # ...in one second, the one listed last
    if not inputs: return {}
    from .verdicts import pressing
    rows = [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND DeliveryClaim IS NULL", (int(tid),)) if not pressing(r['ReviewId'])]
    from . import cardrow, events
    words, at_work = (lambda r: bool(str(r.get('DraftText') or '').strip())), None
    # ...A REPLY'S WORDS BY WHEN THEY WERE WRITTEN (DraftAt), not when its card was raised: one owed is raised empty as its mail lands and the
    # agent writes it later - a line between the two is one it saw (CI, 2026-11-15). ORDERED BY THE CHAT'S OWN SEQUENCE where there is one
    # (review.After, the newest comment when its words were written, against his line's comment): a stamp is no finer than its second, and a
    # card raised in his line's own second - before it - stood ungreyed beside it (queue-rec B, 2026-12-02); a message's, by its time
    def card(r):
        # ...but a bulk card at work runs on to its end, and shows it (bulkcard: the owner, 2026-11-16)
        nonlocal at_work
        if r.get('Batch') and r['Batch'] in (at_work := cardrow.running(store, tid) if at_work is None else at_work): return False
        if r['Kind'] == 'slot': return words(r) and not str(r.get('Reason') or '').startswith('your email')
        return r['Kind'] == 'action' or words(r) or r['Kind'] not in ('draft_reply', 'draft')
    def by(r, t):
        reach = None
        for at, m, c in inputs:          # ...the newest first: the input that set it aside is the last that came
            # ...somebody else's by when it was put on the task (events.came_after): a mail polled after the card went up was sent before it
            if not (m['MessageId'] in events.came_after(store, tid, [r['ReviewId']]) if m is not None and not m.get('Own') else
                    r['After'] < cid if (cid := (c or {}).get('CommentId')) and r.get('After') is not None else t < at): continue
            # ...a line he sent from outside this chat moves past no card of it, a Reply only past the one it answers (general.forwards)
            if m is None and (f := (c or {}).get('Forward')) is not None and f != str(r['ReviewId']) and not (f and r.get('Batch') and r['Batch'] == (store.get_review(int(f)) or {}).get('Batch')): continue
            if m is not None and reach is None: reach = reached(store, r)
            if bears(store, r, m, reach): return at, m, c
    return {r['ReviewId']: (r, i) for r in rows if card(r) and (t := ep(r.get('DraftAt') or r['CreatedAt'])) is not None and (i := by(r, t))}


def inputs_since(store, tid: int, after: float = 0.) -> list:
    """HIS OWN INPUTS NO AGENT HAS HEARD YET, newer than `after` - what can move the chat past a card (bears) - as (when, the message - None for
    his line, his line's comment): a line he typed (waiting, or kept for a turn not begun), a mail of his own that joined the thread - never his
    own Send come back from his Sent folder (recorded on the real CLI, 2026-11-15), nor anybody else's message."""
    from . import conversation, general
    led = {(r['Kind'], r['Ref']) for r in store._rows("SELECT Kind, Ref FROM heard WHERE TaskId=?", (int(tid),))}
    out = [(t, None, x) for x in store.list_comments(int(tid), internal=True)
           if x.get('ActorType') in (general.USER_TYPE, general.WAITING_TYPE) and not general.is_brief(x) and x.get('Actor') == 'owner'
           and (x.get('ActorType') == general.WAITING_TYPE or x.get('LineId') and ('line', str(x['LineId'])) not in led)
           and (t := conversation.ep(x['CreatedAt'])) > after]
    mail = [x for x in conversation._mail(store, int(tid)) if x.get('Own') and x['T'] > after and ('mail', str(x['MessageId'])) not in led]
    if not mail: return out
    mine = general.went_from_here(store, int(tid))
    return out + [(x['T'], x, None) for x in mail if not mine(x)]


def moved_on(store, tid: int, after: float = 0.) -> float:
    """WHEN HIS OWN LINE LAST MOVED THE CHAT ON, unheard yet (inputs_since): what moves the landing question past, which no message bears on
    (bears). Epoch seconds; 0. with none newer than `after`."""
    return max((at for at, m, c in inputs_since(store, tid, after) if m is None and c.get('Forward') is None), default=0.)


def written_past(store, tid: int) -> set: return set(moved_past(store, tid))
def moved_past(store, tid: int) -> dict:
    """THE CARDS THE CHAT HAS MOVED PAST - ONE FUNCTION FOR EVERY SURFACE (the owner, 2026-11-16: "it should be one code that action cards are no
    longer useful once the chat moves on. It should gray out immediately, but don't go away"): every pending card older than an input of his own no agent
    has heard yet (inputs_since, bears). From the moment his line is sent or his own mail joins, the chat draws it greyed where it stood
    (conversation.items) and what waits on his press leaves it out (store.waiting_reviews / card.waiting_row: the pill, the rail, the board,
    the phone); `hear` settles it for good as its agent takes the input (set_aside_drafts, by this same rule). -> {review id: (its row, the
    input that moved past it)}."""
    from .cardqueue import fresh
    return fresh(store, ('past', int(tid)), lambda: _written_past(store, tid))
def _written_past(store, tid: int) -> dict:
    from .conversation import ep
    first = store._one("SELECT MIN(CreatedAt) AS a FROM review WHERE TaskId=? AND Status='pending'", (int(tid),))
    if not (first and first['a']): return {}
    return _older(store, tid, inputs_since(store, tid, ep(first['a']) - 1))      # ...an input in a card's own second too: _older orders them


def passed_why(store, r: dict) -> str:
    """WHY A CARD STANDS GREYED (aside): said as the chat set it aside and kept on it - or, moved past and not yet heard by its agent, said from
    the input that moved past it (written_past). Never worked out again from the thread."""
    from .card import closed_with
    if closed_with(r): return CLOSED_WHY
    if r.get('DecideNote') == NOT_NEEDED: return 'Not needed - the agent finished without it'
    if r.get('DecideNote') == RUN_REPLACED: return "Replaced by the routine's next run - nothing of it was done"
    if r.get('AsideWhy'): return r['AsideWhy']
    if r.get('TaskId') and (got := moved_past(store, int(r['TaskId'])).get(r.get('ReviewId'))): return aside(store, got[0], *got[1])
    return 'Not sent - set aside when the chat moved on'
# ...the sentence his line greys a card with - sent with each card it could grey (conversation `aside`), so the page says it from the frame he
# presses Enter, his line cut as _cut cuts it (chatStream.withMine), never words of its own that the read then swaps
WROTE_PAST = 'Not sent - you wrote "{line}" after it'
CLOSED_WHY = 'Set aside - the task was closed with it waiting'
def _cut(w: str, n: int = 60) -> str: return (w := ' '.join(str(w or '').split()))[:n] + ('…' if len(w) > n else '')


def closed_out(store, tid: int, actor: str, said: str) -> None:
    """The close-out is done: said on the task, with what still waits (its emails). The task STAYS OPEN - only
    the owner's Mark done closes it (the owner, 2026-10-18: "sending and closing are two steps, never automatic"); this used
    to close it whenever nothing else waited."""
    from . import slots
    if (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'): return
    n = len(slots.open_(store, tid))
    store.audit('task', tid, 'closed_out', actor)
    rest = f" {plural(n, 'email')} still to go." if n else f" {buttons.label('close')} when the task is finished."
    store.add_comment(tid, actor, 'human', f'{said}{rest}')


def _action(rv) -> str:
    try: return str(json.loads((rv or {}).get('DraftText') or '{}').get('action') or '')
    except (TypeError, ValueError): return ''


def closeout_due(store, tid: int):
    """The close-out this task's finish owes, as the proposal to queue - None when there is none (no open pull
    request, no issue). The pull request is the one the agent opened, else the one the task CAME from - a
    contributor's PR the agent reviewed ends by merging or closing it just the same."""
    from . import ci, ghcloseout
    at, ref = ci.landing_of(store, tid) or {}, str((store.get_task(tid) or {}).get('SourceRef') or '')
    src = _PULL.search(ref)
    own = at.get('kind') == 'pr' and at.get('state') != 'closed' and not at.get('merged')
    if own or src:
        repo, num, sha = (at.get('repo'), at.get('number'), at.get('sha')) if own else (src.group(1), int(src.group(2)), None)
        # the GitHub card's choice: "Close out on a pull request = only close the task" leaves the PR to you
        if ghcloseout.cfg(store, repo)['pr'] != 'merge': return None
        # the mark is what was true when the PR opened; the head and the state are read now, so the card neither offers
        # a merge that already happened nor pins a commit older than the last push
        try:
            from . import github
            cur = github.pr(ci._conn(store, repo)['Secret'], repo, num)
            if cur.get('state') == 'closed': return None
            sha = cur.get('sha') or sha
        except Exception as e: logger.warning(f'task {tid}: the pull request could not be read before its close-out ({e})')
        # `sha` pins the head the card describes: a commit pushed after it was raised is GitHub's 409, not a silent merge
        # `theirs`: the task came from this PR - somebody else's work, so GitHub writes its merge message, not our summary
        p = {'action': 'merge_pr', 'repo': repo, 'number': num, 'sha': sha, 'closeout': True, **({} if own else {'theirs': True}),
             'why': f'pull request #{num} is open'}
    elif _ISSUE.search(ref):
        if not ghcloseout.cfg(store, _ISSUE.search(ref).group(1))['issue']: return None
        p = {'action': 'close_issue', 'closeout': True, 'why': 'the issue this task came from is still open'}
    else:
        from . import trackers
        p = trackers.closeout_due(store, tid)          # a Jira, Monday or Linear item: comment and move it to done, read from the tracker now
        if not p: return None
    return p if validate(store, p)[0] else None


# A CLOSE-OUT IS THE AGENT'S CARD (the owner, 2026-11-27: "only the agent raises cards"): Taskuary raised the merge, the issue's close and the
# tracker item's move by itself - at the finish, on every sync, after his press opened the PR. The agent asks it (propose kind git, how merge
# or close) and Taskuary reads what it closes and marks it (closing); until then what is open is a fact told to the agent (owed_closeout)
def closing(store, tid: int, p: dict) -> dict:
    """An agent's close-out ask as the card it is: what `closeout_due` reads it closes now, the close-out mark on it and the agent's `text` -
    the summary a merge is squashed with, or the comment an issue is closed with. A close_issue with none due is the plain act it always was;
    a merge or a tracker's close with none is a ValueError saying so."""
    if p.get('action') not in CLOSEOUT: return p
    from . import batch, mergeset
    if p['action'] == 'merge_pr' and batch.is_batch(store, tid): return mergeset.merging(store, tid, p)
    due = closeout_due(store, tid)
    # ...a merge card names the very commit it merges: with none read, his press would have merged whatever the head had become by then
    if due and due['action'] == 'merge_pr' and not due.get('sha'):
        raise ValueError(f"pull request #{due['number']} could not be read on {due['repo']}, so no card was raised for a commit nobody has seen. Next: ask again in a moment")
    # ...`why` is the agent's own words or nothing: our "pull request #7 is open" stood where its explanation goes
    if due and due['action'] == p['action']: return {**{k: v for k, v in due.items() if k != 'why'}, 'text': str(p.get('text') or '').strip(), **({'why': p['why']} if p.get('why') else {})}
    if p['action'] == 'close_issue': return p
    raise ValueError(f"this task has no {'open pull request' if p['action'] == 'merge_pr' else 'tracker item'} to close out - nothing was raised")
def owed_closeout(store, tid: int) -> dict | None:
    """What this task's work leaves open for a close-out, by the record alone (never a GitHub read): {action, how, fact} - None where nothing
    is, or a close-out card was raised for it already."""
    from . import ci, ghcloseout, trackers
    at, ref = ci.landing_of(store, tid) or {}, str((store.get_task(tid) or {}).get('SourceRef') or '')
    if at.get('kind') == 'pr' and at.get('state') != 'closed' and not at.get('merged') and ghcloseout.cfg(store, at.get('repo'))['pr'] == 'merge':
        o = {'action': 'merge_pr', 'fact': f"Pull request #{at.get('number')} on {at.get('repo')} is open; nothing merges without his press."}
    elif (m := _PULL.search(ref)) and ghcloseout.cfg(store, m[1])['pr'] == 'merge':
        o = {'action': 'merge_pr', 'fact': f"This task came from pull request {m[1]}#{m[2]}; nothing merges it without his press."}
    elif (m := _ISSUE.search(ref)) and ghcloseout.cfg(store, m[1])['issue']:
        o = {'action': 'close_issue', 'fact': f"This task came from issue {m[1]}#{m[2]}; nothing closes it without his press."}
    elif (it := trackers.item_of(store, tid)):
        o = {'action': 'close_item', 'fact': f"This task came from {trackers.NAMES.get(it['tracker'], it['tracker'])} item {it['item']}; nothing moves it to done without his press."}
    else: return None
    if store._one("SELECT 1 x FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE '%\"closeout\": true%' AND IFNULL(DecideNote,'')<>?", (int(tid), FAILED_NOTE)): return None
    return {**o, 'how': 'merge' if o['action'] == 'merge_pr' else 'close'}


STEP_NO = 'he dismissed a step on its way'      # a handed card's DecideNote: ended by his no to a step of its road (settle)
def settle(store, rv: dict, verb: str, actor='owner') -> None:
    """After the owner answered a proposal: Approve ran only that act (the owner, 2026-10-18) - the task stays open for Mark
    done, and is said to be on them once nothing else of it waits; "not yet" on a close-out leaves it open and on them."""
    from .card import holds_close
    tid = rv.get('TaskId')
    if not tid: return
    # a held step dismissed: the waiting agent hears it was not done
    if _action(rv) in HELD_ACTS and verb not in ('approve', 'edit'):
        _gate(_action(rv)).declined(store, tid, p := json.loads(rv.get('DraftText') or '{}'))
        # ...AND HIS NO TO A STEP OF A CARD HE HANDED OVER IS HIS NO TO THAT CARD'S ROAD (walk 26, 2026-11-27, all roads: he dismissed the sign-in a
        # Reddit post needed, and its card went on reading "Handed to the agent - it puts this up on Reddit ... its Post waits for you" - nobody
        # was, the task read done, and every card behind it waited for good): the card he pressed ends as dismissed, where it stands
        from .cardqueue import handed
        if str(p.get('card') or '').isdigit() and handed(c := store.get_review(int(p['card'])) or {}): store.review_unhanded(c['ReviewId'], 'rejected', None, STEP_NO)
    from . import batch, mergeset
    of_batch = _action(rv) in ('merge_pr', 'close_issue') and batch.is_batch(store, tid)          # ...one line of many: the batch goes on, or closes on its last
    if of_batch and _action(rv) == 'merge_pr' and verb in ('approve', 'edit', 'close_pr'):
        mergeset.settle_pr(store, tid, _draft(rv), actor, merged=verb != 'close_pr')
    if _action(rv) not in CLOSEOUT or of_batch:
        # a proposal a finished agent left waiting (wrapup.finish): once the last one is answered, yes or no, the task is
        # back on the owner - open, nobody else's turn - for their Mark done. It used to close here.
        if (store.get_task(tid) or {}).get('Status') == 'waiting' and not holds_close(store, tid) and \
                store._one("SELECT 1 x FROM audit WHERE EntityType='task' AND EntityId=? AND Action='awaits_proposals' LIMIT 1", (tid,)):
            from . import general
            general.reopen(store, tid, actor, also=('waiting',))
            closed_out(store, tid, actor, 'Every proposal is answered.')
        return
    if verb not in ('approve', 'edit', 'close_pr'):
        from . import general
        general.reopen(store, tid, actor, 'reopen', {'why': 'its close-out was turned down'}, also=('waiting', 'in_progress'))
        return
    if holds_close(store, tid): return
    closed_out(store, tid, actor, 'Closed out.')


def close_pr(store, rv: dict, actor='owner') -> dict:
    """The merge close-out's other answer: the work is not wanted, so the pull request is closed on GitHub without
    merging (the owner, 2026-09-27). The owner's own act, like the merge - and like it, it leaves the task open for Mark done."""
    p = json.loads(rv.get('DraftText') or '{}')
    if p.get('action') != 'merge_pr': raise RuntimeError('only a pull request close-out can be closed without merging')
    ok, why = validate(store, p)
    if not ok: raise RuntimeError(f'refused at execution: {why}')
    from . import ci, github
    repo, num = p['repo'], int(p['number'])
    c = ci._conn(store, repo)
    with store.outside():
        cur = github.pr(c['Secret'], repo, num)
        if cur.get('merged'): raise RuntimeError(f'#{num} is already merged on GitHub - nothing to close')
        if cur.get('state') != 'closed': github.close_pr(c['Secret'], repo, num)
    ci.closed_here(store, rv['TaskId'], repo, num, False, actor)
    out = {'closed': f'{repo}#{num}', 'merged': False}
    store.add_comment(rv['TaskId'], actor, 'human', f'Closed pull request {repo}#{num} without merging it.')
    store.audit('review', rv['ReviewId'], 'pr_closed_unmerged', actor, detail=out)
    return out


from .ghcloseout import Refused as ChecksRed      # a close-out GitHub's state refuses now, with what the card may offer instead


def execute(store, rv: dict, actor='owner', final_text: str = None, skip_checks: bool = False, fields: dict = None, began: int = None) -> dict:
    """Run an APPROVED proposal. Called from the verdict road, and it re-validates: the
    switch may have gone off between proposing and approving, and the approval does not
    grant the permission.

    `final_text` is what was in the Review box when the owner approved; `began` the audit row that says this press started."""
    p = json.loads(rv.get('DraftText') or '{}')
    edited = str(final_text or '').strip() and not str(final_text).lstrip().startswith('{')
    # ...a close-out's box too, EMPTY AS PROPOSED INCLUDED (the spine audit, 2026-11-09): a merge with no summary shows an empty box that
    # reads "GitHub writes the merge message" - what the owner typed into it was dropped, and GitHub wrote the message all the same
    if edited and p.get('action') in CLOSEOUT: p['text'] = final_text.strip()
    # a tracker close-out's box IS its comment: what the owner left there goes, emptied included (None = pressed off the card, as filed)
    if p.get('action') == 'close_item' and final_text is not None and not str(final_text).lstrip().startswith('{'): p['text'] = str(final_text).strip()
    # ...a GitHub comment's box IS its words: what the owner left there is what is posted
    if edited and p.get('action') == 'comment_issue': p['body'] = final_text.strip()
    # ...A CHANGE'S CARD IS DRAWN FROM WHAT ITS PRESS SAVES (workflows.change_card), and one on file that draws anything else saves nothing
    if p.get('action') in CHANGES and 'texts' in p and change_card(store, p) != p: raise RuntimeError(CHANGED)
    p = as_left(p, final_text, fields)
    ok, why = validate(store, p)
    if not ok: raise RuntimeError(f'refused at execution: {why}')
    tid, a = rv.get('TaskId'), p['action']
    before = began or (store._one('SELECT MAX(Id) AS n FROM audit') or {}).get('n') or 0
    try:
        from . import sink                  # ...the one seam a press's act leaves through: in a replay, written down instead (sink.out)
        with store.outside(): out = sink.out(a, p, lambda: _run(store, rv, p, tid, a, actor, edited, skip_checks), rv)
    except Exception as e:                  # ...the act itself ran and failed (verdicts settles its card), never a refusal before it ran
        if a == 'run_tool':
            from . import gatewayhealth
            gatewayhealth.safe(gatewayhealth.system, tid, p.get('type'), True, e)
        try: e.ran = True
        except AttributeError: pass
        raise
    # ONE PRESS, SAID ONCE (the stress round, 2026-11-10): the code an act runs writes its own rows on the task in the presser's name - a split,
    # a pull request opened - and each was a second line beside the pressed card, and a second "the owner did" for its agent. They are the
    # card's: marked with it, and said by it (general.presses)
    if tid and rv.get('ReviewId'):
        store._exec("UPDATE audit SET Detail=json_set(IFNULL(NULLIF(Detail,''),'{}'),'$.review',?) WHERE Id>? AND EntityType='task' AND EntityId=? AND Actor=?",
                    (rv['ReviewId'], before, tid, actor))
    if tid: store.add_comment(tid, actor, 'human', f'APPROVED PROPOSAL ({a}): {json.dumps(out)[:600]}')   # a task-less one has no card to say it on
    store.audit('review', rv['ReviewId'], 'proposal_executed', actor, detail={'action': a, 'result': out})
    return out


def go_on(store, rv: dict, out: dict) -> None:
    """A workflow run that stopped for this yes goes on from that step (flow.resume) - on its own thread, as a run starts: a last agent
    step's first turn would otherwise hold the owner's click for as long as the agent works. Called once HIS YES IS WRITTEN DOWN, never
    before (execute started it, 2026-11-26): a run with nothing left finished and closed its task while the card still waited, the close
    put the card down as unanswered, and the press whose write had gone answered that it was already turned down."""
    p = _draft(rv); a = p.get('action')
    if isinstance(p.get('flow_run'), dict) and a in ('run_tool', 'repair_workflow'):
        from . import flow, workflows
        store.after_write(lambda: workflows._spawn(lambda: flow.resume(store, p['flow_run'], out if a == 'run_tool' else None)))


def _keep_skill(store, p: dict, actor: str = 'owner', tid=None, *, agent_change='') -> dict:
    """The skill `p` carries, saved as shown (his edit of its words in their place) and audited - a RuntimeError saying what was not saved.
    The one save of an agent's skill: a card's press (`actor` 'owner') - a routine's, or a change to one of his - or add_skill's call at once for
    a new one (the agent's, on its task `tid`)."""
    from . import skillshare
    try: k = skillshare.keep(p[ADDS], p.get('skill_edit'), agent_change=agent_change if actor == 'agent' else '')
    except (skillshare.Refused, ValueError, OSError) as e: raise RuntimeError(f'the skill {p[ADDS].get("slug")!r} was not saved: {e} - nothing was saved')
    store.audit('skill', 0, 'saved', actor, actor_type='agent' if actor == 'agent' else 'human',
                detail={'slug': k['slug'], 'from': 'agent', **({'task': int(tid)} if tid else {})})
    return k


def _run(store, rv: dict, p: dict, tid, a: str, actor: str, edited, skip_checks: bool) -> dict:
    "The act itself, for execute."
    if a == ASKS: return {'answers': [{'question': q['question'], 'answer': w} for q, w in zip(asks_of(p), p.get('answers') or answers_of(p))],
                          **({'files': p['files']} if p.get('files') else {})}
    if a in ('land', 'open_pr'):
        from . import ci
        r = ci.open_for_task(store, tid, actor, **({'p': p, 'review': rv.get('ReviewId')} if a == 'open_pr' else {}))      # ...a pull request as its card showed it
        out = {'pr': r.get('number'), 'branch': r.get('branch'), 'sha': (r.get('sha') or '')[:7],
               'url': r.get('url')}
        out = {k: v for k, v in out.items() if v}
    elif a in ('comment_issue', 'close_issue'):
        from . import github
        from .ci import _conn
        if not (at := linked(store, tid, p)): raise RuntimeError(NO_LINK)
        repo, num = at
        c = _conn(store, repo)
        if a == 'comment_issue':
            url = github.comment_issue(c['Secret'], repo, num, p['body'])
            out = {'commented': f'{repo}#{num}', 'url': url}
        else:
            out = {'closed': f'{repo}#{num}', 'url': github.close_issue(c['Secret'], repo, num, p.get('body') or p.get('text'))}
    elif a == 'merge_pr':
        from . import ci, github, ghcloseout
        repo, num = p['repo'], int(p['number'])
        c = ci._conn(store, repo)
        # GITHUB'S STATE DECIDES, the same reading that drew the card (ghcloseout.assess): what this repo's rules say about
        # this pull request, never our guess at them. "Close out anyway" passes only what the card offered it for.
        seen = ghcloseout.assess(store, repo, num, reads=ghcloseout.READS)
        cur, method = seen['pr'], p.get('method') or seen['method']
        if seen['state'] == 'merged': out = {'merged': f'{repo}#{num}', 'already': True}
        elif seen['state'] == 'closed': raise RuntimeError(f'#{num} was closed on GitHub without merging - nothing to merge')
        else:
            if not seen['ok'] and not (skip_checks and 'anyway' in seen['offers']):
                raise ChecksRed(seen['reason'] + ' - nothing was merged or sent', seen['offers'])
            # the PR's own title leads the squash (GitHub's default); the summary, when there is one, is its body
            try:
                sha = github.merge_pr(c['Secret'], repo, num, p.get('sha') or cur['sha'], None, p.get('text') or None,
                                      method=method, p=cur)
            except github.Refused as e:
                github.learn(c['Secret'], repo, e)          # the next card reads the grant GitHub just named as missing
                raise
            out = {'merged': f'{repo}#{num}', 'sha': sha[:7], 'url': cur.get('url'), 'method': method,
                   **({'note': seen['note']} if seen['note'] else {})}
            # ...those it held (mergeset._holding) are in with it: a squash keeps none of their commits, so GitHub leaves each open - closed here
            for h in (p.get('holds') or []) if method != 'merge' else []:
                try: github.close_pr(c['Secret'], repo, h['number'])
                except Exception as e: logger.warning(f"#{h['number']} went in with #{num} and could not be closed ({e})")
        ci.closed_here(store, tid, repo, num, True, actor)
        if not out.get('already'):                   # the ledger: still merged in two weeks? (an already-merged PR was not our act)
            from . import outcomes
            outcomes.record(store, 'pr.merged', 'task', tid, actor, facts={'pr': num})
    elif a == 'settings':
        changes, why = setting_changes(p)
        if not changes: raise RuntimeError(why)
        done = []
        for c in changes:
            if c.get('connector'):
                conn = store.get_connector_by_type(c['connector'])
                if not conn: raise RuntimeError(f"no {c['connector']} connector to change")
                if not store.merge_connector_config(conn['ConnectorId'], {c['name']: c['value']}): raise RuntimeError(f"the {c['connector']} connector is gone - nothing was changed")
                done.append(f"{c['connector']}.{c['name']} = {c['value']}")
            elif c['name'] == 'email_signature':                    # ...its one home, which re-signs the letters waiting for his Send
                from .signatures import keep
                done.append(f"email signature = {keep(store, c['value'], actor)!r}")
            else:
                store.set_setting(c['name'], str(c['value']), actor)
                done.append(f"{c['name']} = {store.get_setting(c['name'])}")          # ...as it now reads back, never what was meant
        out = {'changed': done}
    elif a == 'forget_memory':
        from . import memory
        out = memory.forget_shown(store, p['memories'])
    elif a == 'repair_workflow':
        from . import flow, workflows
        if not isinstance(p.get('flow'), list): raise RuntimeError('the repaired steps are not a list')
        # the fix was written against the steps as they stood then: a change made since would be thrown away by approving it
        now = flow.held(workflows.cfg_of(store.get_source(int(p['source_id'])) or {}))
        if p.get('was') != now: raise RuntimeError('the steps have changed since this fix was written - run the workflow again, or Fix with AI on it')
        k = _keep_skill(store, p) if p.get(ADDS) else None          # ...the skill its step now uses, first: the step never names one not there
        # ...its steps, clock and name in the one save the editor uses (workflows.save), re-validated and audited there: one card, one press
        # ...and the buttons it may press, as the card showed them: the ones named, else those it had (a card that shows no facts keeps none)
        had = flow.allowed_clicks(store, p['source_id'], workflows.cfg_of(store.get_source(int(p['source_id'])) or {})) if p.get('facts') else []
        d = flow.apply(store, p['source_id'], p['flow'], actor, p.get('why') or '', p.get('patch'))
        flow.allow_clicks(store, p['source_id'], p['presses'] if p.get('presses') is not None else had, actor)
        # ...and its answer is the routine as the store now holds it, read back - never the card's words echoed
        held = store.get_source(int(p['source_id'])) or {}
        said = workflows.change_card({**p, 'flow': flow.held(workflows.cfg_of(held))})['changes'] if p.get('changes') else flow.diff_text(d)
        out = {'workflow': int(p['source_id']), 'changed': said[:1200], 'now': workflows.facts(store, held), **({'skill': k['slug']} if k else {})}
    elif a == 'change_setup':
        from . import workflows
        src = store.get_source(int(p['source_id']))
        if not src: raise RuntimeError(f"that {p.get('kind') or 'report'} is gone - nothing was changed")
        now = workflows.cfg_of(src)
        # ...written against the setup as it stood then: a change made since is never thrown away by approving this one
        if any(now.get(k) != v for k, v in (p.get('was') or {}).items()):
            raise RuntimeError(f"the {p.get('kind') or 'report'} has changed since this was written - nothing was changed; ask the agent again")
        workflows.save(store, {'SourceId': int(p['source_id']), 'ConfigPatch': p['patch']}, actor)      # ...its editor's own save
        out = {'source': int(p['source_id']), 'changed': str(p.get('changes') or '')[:1200]}
    elif a in HELD_ACTS: out = _gate(a).perform(store, tid, {**p, 'review': rv.get('ReviewId')} if a in ('shell_act', 'browser_act') else p)   # ...its card, for an end that comes later (shellgate.ran_out)
    elif a == 'start_task':
        from .server import new_task_from                  # ...the new_task door's own road, made and started on his press
        out = new_task_from(int(tid), str(p['title']), str(p['ask']), str(p.get('kind') or 'general'), str(p.get('model') or ''),
                            str(p.get('repo') or ''), actor)
    elif a == 'use_repo':
        from . import repochoice
        out = repochoice.use(store, int(tid), str(p['path']), str(p.get('why') or ''), actor, mine=True)
    elif a == 'rerun_report':
        from .server import _rerun_report                    # ...his Run now, on his press
        from . import workflows
        sid = int(p['source_id'])
        out = workflows.read_in_chat(store, tid, sid) or _rerun_report(sid, by=actor)
        if out.get('busy') and out.get('task_id') == tid: out = workflows.after_turn(store, tid, sid, out)      # ...its own agent's turn is what holds it
        elif out.get('busy'):
            raise RuntimeError(f"Run did not start. {out['ref']} is still working. No new result was produced.")
    elif a == 'switch_ai':
        from .server import ContinueBody, continue_work      # ...the task head's own hand-over (SwitchAi), on his press
        out = {'ai': p.get('ai') or p['pick'], **{k: v for k, v in continue_work(int(tid), ContinueBody(pick=p['pick'])).items() if k in ('continued', 'kind')}}
    elif a == 'move_profile':
        from . import workstreams
        workstreams.set_task(store, int(tid), str(p['profile']), actor)
        out = {'profile': p['profile'], 'said': f"This task is under {p.get('name') or p['profile']} now."}
    elif a == 'reason_message':
        from . import reasonnet
        r = reasonnet.deliver(store, int(tid), str(p['to']), str(p['message']), actor)
        out = {**r, 'said': f"Sent to {r['to']} over Reason Network."}
    elif a == 'outside_tool':
        from . import sendfilter
        out = {'answered': sendfilter.call(str(p['cli']), str(p['server']), str(p['tool']), p.get('arguments') or {})}      # ...its own words, said once
    elif a == 'add_signature':
        from . import handsign
        if not handsign.stored(): raise RuntimeError('no signature is saved yet - add one under Settings, Your signature')
        out = {'said': 'Your signature is saved.'}
    elif a == 'use_desktop':
        from . import agentdesktop
        out = agentdesktop.let(store, tid, actor)
    elif a == 'close_item':
        from . import trackers
        out = trackers.close_out(store, p)
        out['said'] = trackers.said(out)
    elif a == 'break_out':
        p, miss = break_out(store, tid, p)
        if miss: raise RuntimeError(f'{miss} - nothing was moved')
        out = _made(store, tid, p, actor)
    elif a == 'save_routine':
        from . import workflows
        out = workflows.save_script_routine(store, p, actor, then=lambda: _keep_skill(store, p))
    elif a == SKILL_CHANGE:
        k = _keep_skill(store, p, actor, tid)
        out = {'skill': k['slug'], 'said': f"Your skill {k['slug']} is changed."}
    else:                                   # run_tool
        from .reports import REGISTRY, resolve_cfg
        from . import scopes
        # the owner approved THIS query, so it may commit - the one road to a write on a read-level SQL card
        cfg = {k: v for k, v in p.items() if k not in ('action', 'flow_run', 'permission_offer', 'image_path', 'result', 'network', 'signature', 'connect', 'signin', PINNED)}
        # ...A CARD RAISED FOR A PLACE NO CARD POINTED AT runs on the one that points there now - his, added at its Connect - and says which
        at = None
        if isinstance(p.get('connect'), dict):
            from .docsync import at_words, points_at, where_of
            from .reports import card_of
            if not (at := next((c for c in store.connectors_by_type(card_of(p['type'])) if c.get('Active') and points_at(c, p['connect'])), None)):
                raise RuntimeError(f"no card of his points at {at_words(where_of(card_of(p['type']), p['connect']))} yet - its Connect adds one; nothing was run")
            cfg['connector_id'] = at['ConnectorId']
        if p.get('image'):
            from . import outputs
            if why := picture_why(tid, p): raise RuntimeError(f'{why} - nothing was posted')
            if p.get(PINNED) and picture_print(tid, p) != p[PINNED]:
                raise RuntimeError(f"{p['image']} is not the file this card was raised with - it changed after the card was shown, so nothing was posted. "
                                   'Raise the post again with the picture it should carry')
            if p.get('type') in MEDIA: cfg['image_path'] = str(outputs.named(int(tid), p['image']))
            else: cfg.pop('image', None)          # ...a network Taskuary uploads no picture to posts the words; the card said so
        if (bad := unknown_tool(p.get('type'))): raise RuntimeError(f'{bad} - nothing was run')       # ...a card from before the gate refused it
        # ...ON A CONNECTION SWITCHED OFF, HIS PRESS SWITCHES IT ON (the owner, 2026-11-25: "it should find a way around it"): the card said so
        if str(p.get('connector_id') or '').isdigit() and (c := store.get_connector(int(p['connector_id']))) and not c.get('Active'):
            store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1}, actor)
        # ...and what Taskuary's own executor files (a picture drawn on his press), it files on the card's task
        from .reports import STORE_BACKED
        if p['type'] in STORE_BACKED: cfg.setdefault('task_id', tid)
        from . import agentmarket
        if p['type'] in agentmarket.CALLS: cfg['_task'] = tid          # ...what it cost is written on the card's task
        out = _ran(REGISTRY[p['type']]({**resolve_cfg(store, {**cfg, '_write': (w := scopes.kind_of(p['type'], cfg) != 'read')}), **({'_removes': r} if (r := (p.get('checked') or {}).get('removes')) else {})}), w)
        if at: out = {**out, 'headline': f"{out['headline']} - on {at.get('Name') or at['Type']}, connector_id {at['ConnectorId']}"}
        # ...HIS PRESS RAN IT: somebody else's code he pressed runs free from now on, and what it spent is on its task (presspolicy)
        from . import presspolicy
        presspolicy.press(store, p['type'], cfg, actor); presspolicy.spend(store, tid, p['type'], actor)
    return out

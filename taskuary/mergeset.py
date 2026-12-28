"""The merge action's own part of a batch: what pull requests need to go in together - one branch that holds them (the owner, 2026-12-25: "merge
them all in one branch then run the tests fixes at one time"). It hangs off `propose` git/merge (proposals.closing, .settle), never off the input
the items came from: batch.py knows items, their states and their one card."""
import json
from . import batch
from .timewords import plural


# ONE CARD MERGES THEM (the owner, 2026-12-24: "any bulk processing at the end should use the bulk card we already have to do that where you can
# click merge all"), AND THEY GO IN AS ONE (2026-12-25: "merge them all in one branch then run the tests fixes at one time. it's one task of
# course"): each merged alone, the first press put the next nine in conflict and every one waited for its own checks. An outsider's stays its own
def _ready(store, tid) -> list:
    return [i for i in store.batch_items(tid) if i['State'] == 'needs_you' and i.get('Propose') == 'merge' and i.get('Sha')
            and batch.pull(i.get('Link')) and i.get('Fix') != 'done']


def as_one(store, its) -> list:
    "Those of `its` that go in as one pull request: the team's own, where there are two or more."
    own = [i for i in its if not i.get('Warn') and not batch.outside_row(store, store.get_message(i.get('MessageId')) or {})]
    return own if len(own) > 1 else []


# ...and every other one reviewed has its row on that card, by what its review proposes (the owner, 2026-12-26: "this has 3 items but only 2 on the
# bulk?"): one that needed a change was no merge, so no card held it and nothing said it waited
ELSE = {'changes': ('comment', '<what to change, to its author>'), 'close': ('close', '<why it is closed, to its author>')}
def to_end(store, tid, has=()) -> str:
    "Once nothing is left to review: the one card that ends every pull request by what its review proposes - '' before, or where each has its card (`has`)."
    if any(i['State'] in ('waiting', 'working') for i in store.batch_items(tid)): return ''
    waits = store._one("SELECT 1 x FROM review WHERE TaskId=? AND Status='pending' AND Kind='action' AND DraftText LIKE '%\"merge_pr\"%'", (tid,))
    its, num = [] if waits else _ready(store, tid), lambda i: batch.pull(i['Link'])[1]
    rest = [i for i in store.batch_items(tid) if i['State'] == 'needs_you' and i.get('Propose') in ELSE and batch.pull(i.get('Link'))
            and i['ItemId'] not in has and i.get('Fix') not in ('running', 'done')]
    if not its and not rest: return ''
    one = as_one(store, its)
    ask = [*([{'number': '<that pull request>'}] if one else []), *({'number': num(i)} for i in its if i not in one)]
    if rest: ask = [*({'how': 'merge', **a} for a in ask), *({'how': (e := ELSE[i['Propose']])[0], 'number': num(i), 'text': e[1]} for i in rest)]
    how = {} if rest else {'how': 'merge'}
    ask = 'propose ' + json.dumps({'kind': 'git', **how, **(ask[0] if len(ask) == 1 and (one or rest) else {'items': ask})})
    if not one: return f"every item is reviewed: one card {'ends each by its review' if rest else 'merges the ones to merge'} - {ask}"
    return (f"every item is reviewed: {', '.join(f'#{num(i)}' for i in one)} go in as one pull request. git merge each one's branch into one new "
            f'branch (its own commits kept, no squash), run the tests on it once, fix there what fails, push it and open its pull request - then {ask}')


def merging(store, tid, p: dict) -> dict:
    """The merge card of ONE pull request of this batch, or of the one that holds several (_holding): only what is reviewed, and pinned to the
    head that was read - so a commit pushed since is GitHub's refusal, never merged unread. A ValueError says what is in the way."""
    n = str(p.get('number') or '').lstrip('#')
    say = {'text': str(p.get('text') or '').strip(), 'why': str(p.get('why') or '').strip()}
    it = next((i for i in store.batch_items(tid) if (at := batch.pull(i.get('Link'))) and str(at[1]) == n), None)
    if not it: return _holding(store, tid, n, say)
    if it['State'] != 'needs_you' or not it.get('Sha'):
        raise ValueError(f"#{n} {'already ended' if it['State'] == 'ended' else 'is not reviewed as it stands now'} - no merge card was raised for it")
    if it.get('Fix') == 'done': raise ValueError(f"#{n} was fixed in a pull request of its own - it is merged from its line in the list")
    # ...and never one that can only be refused (the owner's live app, 2026-12-27: pinned to the commit before a push, his press met "Head branch was modified")
    if live := batch.moved(store, it):
        raise ValueError(f"#{n} has commits newer than the review on record - its head is {live[:7]} now - so no card was raised. Next: read what is new there, report item {it['Place']} again, then propose it")
    it = store.batch_item(tid, it['ConversationId']); repo, num = batch.pull(it['Link'])
    return {'action': 'merge_pr', 'repo': repo, 'number': num, 'sha': it['Sha'], 'closeout': True, 'theirs': True, 'title': it.get('Title') or f'#{num}',
            **say, 'why': say['why'] or it.get('Result') or ''}


def _holding(store, tid, n: str, say: dict) -> dict:
    """The merge card of the pull request `n` that holds this batch's own: read on GitHub, it has every one to merge at the head that was
    reviewed, and none he left out. It is merged with a merge commit where the repository allows one: GitHub then counts each of them merged."""
    from . import ci, github
    one = as_one(store, _ready(store, tid))
    if not n.isdigit() or not one:
        raise ValueError(f"{'#' + n if n else 'no `number`'} is not a pull request of this batch - name one of its own by `number`")
    repo, num = batch.pull(one[0]['Link'])[0], lambda i: f"#{batch.pull(i['Link'])[1]}"
    if left := [i for i in store.batch_items(tid) if i['State'] in ('waiting', 'working')]:
        raise ValueError(f"item {', '.join(str(i['Place']) for i in left)} is still to be reviewed, so no card was raised for #{n}. Next: report on it first")
    tok = batch._token(store, (repo, int(n)))
    if not tok: raise ValueError('the GitHub card has no token - connect it under Connections first')
    # ...its line opens again at the head that is there (batch.moved), as a single one's does: refused by a check that moved nothing, "report it again"
    # changed nothing, and the card could never be raised (the owner's live app, 2026-12-27)
    if new := [f'{num(i)} (item {i["Place"]}, its head is {live[:7]} now)' for i in one if (live := batch.moved(store, i))]:
        raise ValueError(f"{', '.join(new)} has commits newer than the review on record, so no card was raised. Next: read what is new there, report it again, then propose #{n}")
    one, ids = as_one(store, _ready(store, tid)), {i['ItemId'] for i in one}
    try:
        head = github.pr(tok, repo, int(n))
        held = {i['ItemId'] for i in store.batch_items(tid) if i['State'] != 'ended' and i.get('Sha') and batch.pull(i.get('Link'))
                and github.holds(tok, repo, head['sha'], i['Sha'])}
        methods = github.repo_info(tok, repo).get('methods') or []
    except Exception as e: raise ValueError(f'#{n} could not be read on GitHub ({str(e)[:200]}), so no card was raised. Next: ask again in a moment') from e
    if head.get('state') != 'open': raise ValueError(f'#{n} is not open on GitHub - no card was raised for it')
    if lack := [num(i) for i in one if i['ItemId'] not in held]:
        raise ValueError(f"#{n} does not hold {', '.join(lack)} as reviewed, so no card was raised. Next: merge it into that branch - or, where he left "
                         f"it out, report its item again without --propose")
    if more := [num(i) for i in store.batch_items(tid) if i['ItemId'] in held - ids]:
        raise ValueError(f"#{n} also holds {', '.join(more)}, which is not one to merge, so no card was raised. Next: make the branch again without it")
    # ...it is this task's own, so no poll brings it in as one more to review (ci.opened)
    if int(n) not in ci.opened(store, repo): store.audit('task', tid, 'pr_opened', 'agent', 'agent', {'repo': repo, 'number': int(n)})
    return {'action': 'merge_pr', 'repo': repo, 'number': int(n), 'sha': head['sha'], 'closeout': True, 'theirs': True,
            'title': f"{plural(len(one), 'pull request')} as one", **say,
            'why': ' '.join(x for x in (f"Merges {'; '.join(i.get('Title') or num(i) for i in one)}.",
                                       '' if 'merge' in methods else 'This repository allows no merge commits, so each is closed once it is in.', say['why']) if x),
            'holds': [{'number': batch.pull(i['Link'])[1], 'sha': i['Sha']} for i in one], **({'method': 'merge'} if 'merge' in methods else {})}


def settle_pr(store, tid, p: dict, actor: str, *, merged: bool) -> None:
    """Closing ends only the named PR. A merge also ends the unchanged sources it held."""
    n, held = int(p.get('number') or 0), {h['number']: h['sha'] for h in p.get('holds') or []}
    for it in store.batch_items(tid):
        repo, num = batch.pull(it.get('Link')) or (None, None)
        if repo != p.get('repo'): continue
        if num == n: batch.set_item(store, tid, it['ConversationId'], actor, State='ended', EndedWhy=batch.pr_outcome(merged))
        elif merged and it['State'] == 'needs_you' and it.get('Sha') and held.get(num) == it['Sha']:
            batch.set_item(store, tid, it['ConversationId'], actor, State='ended', EndedWhy=f'You merged it on GitHub, in #{n}.')


def his_merge(store, tid, p: dict, kinds=()) -> bool:
    """Is card `p` the merge a batch's review ends in - his to press on every task, one that runs without asking too: the review is what he
    asked for, and what to merge is his answer to it (the owner, 2026-12-24: "suggest review/changes", then he clicks "merge all")."""
    return (p.get('action') in ('merge_pr', 'close_issue') or 'ship' in (p.get('kinds') or kinds or ())) and batch.is_batch(store, tid)

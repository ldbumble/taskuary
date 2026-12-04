"""The decision models - TypeSafe's Jev and SubQ's Snap - through one client. Not brains.

Unstructured state in, typed answers with calibrated probabilities out, in one parallel forward
pass. They cannot emit text AT ALL, which is exactly why they suit a routing judge (four yes/nos
about a run) and exactly why they must never reach a brain picker: chosen as the Assistant's brain
one would have nothing to say. `llm.AI_TYPES` is what populates those pickers, and these card types
are kept out of it on purpose.

Both providers speak the same API (POST <api> with a Bearer key: {model, state, questions} in,
{answers} out), so a provider is a catalogue entry's `decision` block - its address, its default
model and its maker's name - and never a second client here. A new decision model is a card in
taskuary/connectorcatalog.json, nothing more.

Their training optimises CALIBRATION rather than agreement - a 0.7 is meant to be right seven times
in ten - so the probability is worth recording even though the judge only needs the boolean.
"""
import json

from . import llm as llm_mod, redact

YES = 0.5          # a probability is not a verdict until something picks a line; this is that line
# What "no" looks like, described rather than negated. The caller supplies the `true` criterion; this
# is the other side of it, and it has to describe a state the model can recognise on its own.
FALSE = 'Nothing in the state described above matches that.'


def provider(t: str) -> dict:
    "The catalogue's `decision` block for a card type: {api, model, maker, name}, or {} where the type is no decision model."
    from .connectorcatalog import by_type
    return dict((by_type(t) or {}).get('decision') or {})


def types() -> tuple:
    "Every card type that is a decision model, in the catalogue's order."
    from .connectorcatalog import cards
    return tuple(c['type'] for c in cards() if c.get('decision'))


def is_decision(t) -> bool: return bool(t) and t in types()


def cards(store, keyed: bool = False) -> list:
    "The active decision-model cards on this install (only those with a key saved, where `keyed`)."
    return [c for c in store.list_connectors()
            if is_decision(c['Type']) and c['Active'] and (c['HasSecret'] or not keyed)]


def picked(store):
    """The decision-model card Settings picked: the one chosen under Where reports go, where that is a decision model with a key,
    else the first active one with a key - or None. What every road that ranks or decides with a decision model asks."""
    from .reports import JUDGE_AI
    pick = str(store.get_setting(JUDGE_AI) or '')
    have = cards(store, keyed=True)
    return next((c for c in have if pick == f"connector:{c['ConnectorId']}"), None) or (have[0] if have else None)


def label(row) -> str:
    "A card's own name, else its provider's: what a picker or a test line calls it."
    return row.get('Name') or provider(row['Type']).get('name') or row['Type']


def _refusal(r) -> str:
    "The provider's own error, exactly: `{detail: {error_type, message}}` as `model_not_allowed: <message>`, else its raw text."
    try:
        d = (r.json() or {}).get('detail')
        if isinstance(d, dict) and (d.get('error_type') or d.get('message')):
            return ': '.join(str(x) for x in (d.get('error_type'), d.get('message')) if x)[:300]
        if isinstance(d, str) and d: return d[:300]
    except Exception:
        pass
    return str(getattr(r, 'text', '') or '')[:200]


def ask(key: str, state: str, questions: dict, timeout: int = 20, kind: str = 'typesafe', model: str = '') -> dict:
    """Answer every question about one state, in one call: {name: (chose_yes, probability)}.

    `questions` is {name: (instructions, criterion)}; `kind` is the card's type, which names the provider. RAISES on anything that
    is not a clean answer - a caller that wants a failure to mean something must say so itself, because the only honest
    alternative here is inventing an answer nobody gave.
    """
    if not questions: return {}
    p = provider(kind)
    if not p: raise RuntimeError(f'{kind!r} is not a decision model')
    who = p.get('maker') or kind
    if not key: raise RuntimeError(f'no {who} API key saved - paste one under Credentials')
    # Every OTHER hosted call in the app is scrubbed at one seam - llm.build_llm wraps the brain it
    # returns (_Scrubbed). This road does not go through it, so it scrubs at its own door: a report
    # that came back carrying a password must not post one to a third party just because the thing
    # reading it answers in probabilities rather than words.
    state = redact.scrub(state)
    body = {'model': model or p['model'], 'state': state,
            'questions': {n: {'type': 'noul', 'instructions': i,
                              # the owner's own sentence is the whole `true` criterion, word for word,
                              # so what the card shows is what is sent. `false` was once that sentence
                              # with "not this:" glued in front, which describes nothing - and a model
                              # asked to weigh a description against its own negation answers near 0.5
                              # whatever the state says (measured on real runs, 2026-09-17).
                              'criteria': {'true': redact.scrub(c), 'false': FALSE}}
                          for n, (i, c) in questions.items()}}
    r = llm_mod.post_retrying(p['api'], {'Authorization': f'Bearer {key}',
                                         'Content-Type': 'application/json'}, body, timeout)
    if r.status_code != 200:
        raise RuntimeError(f'{who} answered {r.status_code}{llm_mod.tried(r)}: {_refusal(r)}')
    try: answers = (r.json() or {}).get('answers') or {}
    except (ValueError, json.JSONDecodeError) as e:
        raise RuntimeError(f'{who} sent something that is not JSON: {e}')
    out = {}
    for name in questions:
        got = answers.get(name) or {}
        pr = got.get('noul')
        if not isinstance(pr, (int, float)) or isinstance(pr, bool):
            raise RuntimeError(f'{who} did not answer {name!r} - got {sorted(answers) or "nothing"}')
        out[name] = (float(pr) >= YES, float(pr))
    return out


def ask_card(row, state: str, questions: dict, timeout: int = 20) -> dict:
    """`ask` on a connector row (its type, its key and the decision model its box names, if any). Its own box, never `model`: on a card
    that also writes (SubQ) that is the chat model, and Snap's questions sent to Savant came back 422 Unknown model."""
    try: cfg = json.loads(row.get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    return ask(row['Secret'] or '', state, questions, timeout, kind=row['Type'], model=str((cfg or {}).get('decision_model') or '').strip())


def test(row) -> str:
    "Test connection: one tiny real question, and what came back - its probability and how long it took. Raises the exact error."
    import time
    t0 = time.monotonic()
    got = ask_card(row, 'A scheduled check ran and came back clean.', {'ok': ('is this a clean result?', 'nothing is wrong in it')})
    ms = int((time.monotonic() - t0) * 1000)
    return f"{provider(row['Type']).get('name') or row['Type']} answered: {got['ok'][1]:.2f} confident, in {ms} ms"


# One boolean per verdict, argmax'd: `noul` answers yes/no, triage has four intents and three kinds. Every question is asked
# OF THE OWNER'S OWN JUDGEMENT - the state carries their profile (SOUL), what was learned from their past verdicts (LEARNED) and
# the verdicts on related mail (PAST VERDICTS) - so "would you make this a task" is answered the way they would, not in general.
_OF = ' Judge as this owner would, using OWNER PROFILE, LEARNED and PAST VERDICTS in the state above: where a past verdict plainly fits, follow it.'
TRIAGE = {
    'task':       ('Would the owner make this message a task?' + _OF,
                   'Something must be done beyond writing back - a system to change, something to produce, chase or look up that takes more than a sentence - and the owner is the one it falls to.'),
    'reply_only': ('Would the owner answer this with a short reply and nothing more?' + _OF,
                   'The message asks the owner a question or a favour that one sentence from them settles - a yes, a no, a time, a name, a go-ahead - and nothing has to be looked up, changed or produced behind it.'),
    'watch':      ('Would the owner keep an eye on this while someone else handles it?' + _OF,
                   'Somebody else - a colleague on the mail, the person who usually answers asks like this - is the one to act, and the owner would still want to see how it ends.'),
    'fyi':        ('Would the owner file this as informational, with no action?' + _OF,
                   'The owner would file it without acting: a notice, report, thanks or thread between others, or something their past verdicts say is not theirs.'),
    'urgent':     ('Would the owner call this urgent?',
                   'It carries a deadline today or tomorrow, an event happening today, or somebody blocked right now until it is done.'),
}
# Asked only to say WHO does a task, so they are read only when intent is task.
KIND = {
    'coding':  ("If this is a task, would it need code changed in one of the owner's repositories?" + _OF,
                'The work is a bug fix, feature, script or pull request in a repository the owner holds; looking up, confirming or granting is not that.'),
    'general': ('If this is a task, would an assistant that can read, research and draft do it for the owner?' + _OF,
                'Thinking, reading, checking a value, chasing a person or drafting a reply would do it; nobody has to type at a system or act in the world.'),
    'manual':  ('If this is a task, would only the owner themselves be able to do it?' + _OF,
                'A person has to do it in the world - attend, sign, call, decide - and no amount of typing or thinking does it.'),
}


def triage(key: str, state: str, timeout: int = 20, kind: str = 'typesafe') -> dict:
    """{intent, kind, urgent, p} - a verdict with NO reason; the words are not this model's to write. `kind` is None unless intent is task."""
    got = ask(key, state, {**TRIAGE, **KIND}, timeout, kind=kind)
    p = {k: v[1] for k, v in got.items()}
    intent = max(('task', 'reply_only', 'watch', 'fyi'), key=p.get)
    kind_ = max(('coding', 'general', 'manual'), key=p.get) if intent == 'task' else None
    return {'intent': intent, 'kind': {'manual': 'task'}.get(kind_, kind_), 'urgent': got['urgent'][0], 'p': p}

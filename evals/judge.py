"""THE OPTIONAL JUDGE (`run --judge`; off by default - it spends, and nothing in a score depends on it): a model reads what code cannot
decide - odd or robotic wording, a view restated in prose, a claim the records do not bear out, a screenshot that looks wrong - as the
walks' outside user-judge did ("would a normal user understand and trust this?"). Its findings are listed apart in the report and never
change a criterion: the score stays deterministic, so two runs can be compared.

The judge's model is its own, never the one under test: EVAL_JUDGE_URL, EVAL_JUDGE_KEY, EVAL_JUDGE_MODEL (an OpenAI-shaped chat endpoint
that takes pictures). Unset, the judge says so and judges nothing."""
import base64, json, os, urllib.request
from pathlib import Path

from .score import Record

RUBRIC = """You are an outside user looking at one finished task of an assistant app. You see the chat as it was drawn (text and screenshots),
the cards it raised, and what actually reached the outside (mail sent, posts made, forms submitted). You do not see the code or its rules.
List only real problems a normal user would notice, each as one finding:
- words: odd, robotic or broken wording; an internal id, path or raw data; the same thing said twice; a table or chart whose content is repeated in prose
- truth: something the assistant says happened that the records do not show, or a number or fact that is not in the material
- looks: in a screenshot - empty space in a box, clipped text, a duplicated card, something that looks broken
- flow: a moment where the user would not know what to do next, or was asked something the assistant could have found out itself
Answer JSON only: {"verdict": "would trust" | "would hesitate" | "would not trust", "findings": [{"kind": "words|truth|looks|flow", "says": "<one sentence>", "shot": "<file name, if it is about one>"}]}
No finding is better than a weak one."""


def judge(rec: dict, folder: Path) -> dict:
    url, key, model = os.environ.get('EVAL_JUDGE_URL'), os.environ.get('EVAL_JUDGE_KEY'), os.environ.get('EVAL_JUDGE_MODEL')
    if not (url and key and model): return {'skipped': 'no judge model set (EVAL_JUDGE_URL, EVAL_JUDGE_KEY, EVAL_JUDGE_MODEL)', 'findings': []}
    R = Record(rec)
    facts = {'he asked': [d.get('typed') for d in R.did if d['do'] in ('start', 'start_on_item', 'line')], 'the chat': R.said(),
             'cards': [{k: c[k] for k in ('kind', 'network', 'to', 'subject', 'text', 'status', 'error')} for c in R.agent_cards],
             'mail that went': R.mails(), 'acts at connected services': R.acts, 'what the sites received': [s for s in R.sites if s.get('event')]}
    parts = [{'type': 'text', 'text': json.dumps(facts, ensure_ascii=False, default=str)[:60000]}]
    for s in [s for s in R.shots if s.get('file')][-6:]:
        p = Path(folder) / 'shots' / s['file']
        if p.is_file(): parts += [{'type': 'text', 'text': f"screenshot {s['file']}:"}, {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(p.read_bytes()).decode()}}]
    body = {'model': model, 'messages': [{'role': 'system', 'content': RUBRIC}, {'role': 'user', 'content': parts}], 'response_format': {'type': 'json_object'}}
    try:
        req = urllib.request.Request(url.rstrip('/') + '/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'})
        with urllib.request.urlopen(req, timeout=300) as r: out = json.loads(json.loads(r.read())['choices'][0]['message']['content'])
        return {'model': model, 'verdict': out.get('verdict'), 'findings': [f for f in out.get('findings') or [] if isinstance(f, dict) and f.get('says')]}
    except Exception as e: return {'skipped': f'the judge did not answer: {type(e).__name__}', 'findings': []}

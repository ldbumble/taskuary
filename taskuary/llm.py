"""The triage brain -> one provider-agnostic llm(system, user) -> str callable, the shape
triage.classify_intent expects. Which brain is the owner's choice (setting `triage_ai`):

    ''                  first ACTIVE AI connector with a key (anthropic/openai/azure_openai/
                        openrouter) - or keyless ollama, for a local model

    connector:<id>      that specific AI connector instance
    connector:<type>    legacy/default form - first active instance of that type
    cli:<agent>         your CODING CLI does the triage too - one headless run per message,
                        same brain that works the tasks, no second API key to buy

Cloud keys are cheap and instant per message; a CLI run is slower and heavier but keeps
everything on one model (and one bill). Choose it in Settings -> Which AI does what.
"""
import base64, contextvars, hashlib, json, mimetypes, re, requests, threading
from contextlib import contextmanager
from pathlib import Path
from time import sleep
import time
from typing import NamedTuple
from urllib.parse import urlsplit

from . import aiusage, redact

# Everything that can answer a PROMPT. This list is what populates every brain picker, so a model
# that cannot emit text does not belong in it however good it is: `typesafe` (Jev) answers typed
# questions and would have nothing to say as the Assistant's brain. It is chosen on its own card.
# Providers that speak the OpenAI chat-completions schema exactly. A base url, a default model
# and a bearer key is the WHOLE integration, so they are data rather than nine near-identical
# branches - the tenth is a row here, not a code change. Every one was verified to exist by an
# unauthenticated POST returning 401/400 (a wrong path returns 404). base_url stays overridable
# for the same reason ollama's is: a gateway in front of any of them still speaks this surface.
# No model is named here (the owner, 2026-12-02: "never name models"): he picks one from what his provider lists (NO_MODEL).
# HIPAA AI's names are the gateway's own aliases, not models (HIPAA_AI_LEVELS).
HIPAA_AI_URL = ''           # the HIPAA AI gateway's OpenAI-compatible address (https://<gateway>/v1) - blank until it is deployed
OPENAI_COMPATIBLE = {
    'groq':       ('https://api.groq.com/openai/v1', ''),
    'mistral':    ('https://api.mistral.ai/v1', ''),
    'together':   ('https://api.together.xyz/v1', ''),
    'cerebras':   ('https://api.cerebras.ai/v1', ''),
    'xai':        ('https://api.x.ai/v1', ''),
    'gemini':     ('https://generativelanguage.googleapis.com/v1beta/openai', ''),
    'cohere':     ('https://api.cohere.ai/compatibility/v1', ''),
    'deepseek':   ('https://api.deepseek.com/v1', ''),
    'perplexity': ('https://api.perplexity.ai', ''),
    # (the owner, 2026-11-08: "all the ones that say coming soon just add them now") - each base read off the vendor's own
    # OpenAI-compatibility page that day, not probed: Fireworks' is /inference/v1 (the /v1 once probed was a 404), Bedrock's
    # is us-east-1's - another region is its base_url - and takes a Bedrock API key as the bearer
    'fireworks_ai': ('https://api.fireworks.ai/inference/v1', ''),
    'nvidia_nim': ('https://integrate.api.nvidia.com/v1', ''),
    'sambanova':  ('https://api.sambanova.ai/v1', ''),
    'deepinfra':  ('https://api.deepinfra.com/v1/openai', ''),
    # SubQ: its chat model on the OpenAI shape (docs.subq.ai, Chat Completions, preview); the same card also decides (decide.py)
    'subq':       ('https://api.subq.ai/v1', ''),
    'novita':     ('https://api.novita.ai/openai', ''),
    'hyperbolic': ('https://api.hyperbolic.ai/inference/v1', ''),
    'bedrock':    ('https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1', ''),
    # HIPAA AI: an organisation's own AI (Vertex behind its gateway), switched on with an ACCESS CODE - the person's own gateway
    # key, so usage is metered per person and one code is revoked alone (the owner, 2026-10-16). The app ships no key; the address
    # is the gateway's, filled in here once it is deployed (HIPAA_AI_URL), and `hipaa-ai` is the alias the gateway maps to its model.
    'hipaa_ai':   (HIPAA_AI_URL, 'hipaa-ai'),
}
# HIPAA AI HAS DEFAULTS (the owner, 2026-12-02: "hipaa ai should have a default and not claude"): the gateway is ours and serves its users
# one alias per level - `hipaa-ai` for quick and normal work, `hipaa-ai-hard` for hard - so a blank pick on its card runs these, never a
# model name. What he picks wins. HIPAA_AI_WORDS is how every surface says them.
HIPAA_AI_LEVELS = {'quick': 'hipaa-ai', 'normal': 'hipaa-ai', 'hard': 'hipaa-ai-hard'}
HIPAA_AI_WORDS = {'hipaa-ai': 'HIPAA AI quick', 'hipaa-ai-hard': 'HIPAA AI hard'}
def level_default(t: str, level: str = 'normal', served=()) -> str:
    """The model a blank pick on a card of type `t` runs at `level`: HIPAA AI's alias for it, else the provider row's (none). `served`: the
    models the card's access code may use, as its gateway listed them at connect (a client's code that had no `hipaa-ai` on its plan was
    refused at setup, 2026-12-17) - an alias not on it is never asked: the quick alias where that is, else the first the gateway lists."""
    if t != 'hipaa_ai': return (OPENAI_COMPATIBLE.get(t) or ('', ''))[1]
    served = [m for m in served or () if m]
    return next((m for m in (HIPAA_AI_LEVELS[level], HIPAA_AI_LEVELS['normal']) if not served or m in served), served[0] if served else '')
def served(cfg: dict) -> list:
    "The models a card's access code may use, as its gateway listed them when it connected ([] where never read)."
    return [m for m in (cfg or {}).get('served') or () if isinstance(m, str)]

# THE GATEWAY ADDRESS IS THE CARD'S when the build ships none (HIPAA_AI_URL blank, as this public repo is): it comes with the access
# code, so the card asks for it - the card that only asked for the code could never connect (the owner, 2026-10-20). Pasted as sent,
# with or without its /v1; https, since the access code rides it - plain http only to this computer. The lines name no button: Setup's
# AI step says them under Connect, the card under Connections under Test (one said "press Connect" there, over a card with none).
GATEWAY_MISSING = 'Add the gateway address you were sent, then try again.'
GATEWAY_NOT_HTTPS = 'The gateway address has to start with https:// - copy it again from the message your access code came in.'
GATEWAY_SILENT = "Couldn't reach that address - check it and your connection, then try again."
GATEWAY_NOT_GATEWAY = ('That address answered with a web page, not the AI gateway - check you pasted the gateway address you were sent, '
                       'not the admin site.')
GATEWAY_CODE = "The access code didn't work - copy all of it once more, then try again."
# ...A CODE THE GATEWAY LETS USE NO MODEL, OR NOT THE ONE ASKED (a new client's code, 2026-12-17: its team on the gateway had no models, and setup
# said only "error 403"): the code is right, its plan is not - said so, with who can change it
GATEWAY_NO_MODELS = ("The access code works, but the gateway lets it use no AI models - its team or key has none. Ask whoever sent "
                     "the code to give it models (on the gateway: the team's models set to all), then press Connect again.")
GATEWAY_MODEL_REFUSED = ("The access code works, but the gateway does not let it use the model {model}. Ask whoever sent the code to add "
                         "{model} to it (on the gateway: the team's or key's models), or pick one of its models on the card.")
GATEWAY_FAULT = 'The gateway answered with an error of its own - try again in a minute, or ask whoever sent your access code.'
LOCAL_HOSTS = ('localhost', '127.0.0.1', '::1')
# A GATEWAY THAT SCALES TO ZERO (Cloud Run) answers its first request only once it has started, which took past the 15 s every other
# provider's list gets: Connect said "Couldn't reach that address" about a gateway that was booting, and the model list came back empty,
# so no job got its model. Quick to give up on an address that is not there, patient with one that is.
GATEWAY_WAIT = (15, 90)
# A SPENT BUDGET IS NOT A BROKEN AI (the owner's gateway, 2026-11-06): LiteLLM answers 422 {"error": {"type": "budget_exceeded", "message":
# "Budget has been exceeded! Team=<id> Current cost: ..."}} once a team's budget is used. Read as an effort or a format refusal it was asked
# twice more, and shown raw - a team id and a cost the person cannot act on. It is said in one line, and the card rests (brainroute.spend).
BUDGET_LINE = "{name}'s monthly budget is used up - it answers again when the budget resets or is raised"
BUDGET_REST = 3600         # seconds before a spent card is asked again: a budget raised comes back within the hour, and no poll hammers it
_BUDGET = re.compile(r'budget_exceeded|budget has been exceeded|exceeded budget', re.I)


class BudgetSpent(RuntimeError):
    "The gateway turned the call away on its budget. `until` is when the router asks it again; `unavailable` lets a backup take the call."
    unavailable = True
    def __init__(self, line: str, rest: int = BUDGET_REST):
        from datetime import datetime, timedelta
        super().__init__(line); self.until = datetime.now() + timedelta(seconds=rest)


# A MODEL THAT DID NOT ANSWER IS SAID, NOT HIDDEN (the owner, 2026-11-15: "it should tell the user as well that the model did not work because
# of quota so we know what it's doing"). A gateway asked for one model may answer with another - LiteLLM's `fallbacks` put Gemini 2.5 Pro on
# every Claude call while Claude's quota was 0, and the owner believed he was on Claude. The answer names who answered (its `model`), and
# LiteLLM counts its fallbacks in a header; where one of them shows another model answered, the call says so (fell_back) and the router
# keeps it as the card's episode (brainroute.heard) - the card, the bell and the task's "AI used" read one line (fallback_line). A call
# turned down outright on a quota (429, every retry spent) is the provider's quota, in those words, with the way on (QuotaSpent).
QUOTA_LINE = "{name}: {model} is over its quota at the provider - raise the quota there, or pick another model on its card"
# ...and A MODEL THAT THOUGHT PAST ITS ROOM, in the same words (the gateway walk, 2026-11-19: "hipaa_ai: ... (finish_reason length)" stood in the log
# and he read "The AI stopped on an error")
ROOM_LINE = "The AI stopped before it answered: {name}'s {model} ran out of room, even with {room:,} tokens - pick a model that thinks less on its card"
def card_name(t: str) -> str: return 'HIPAA AI' if t == 'hipaa_ai' else t
QUOTA_REST = 600           # seconds before a card over its quota is asked again: a per-minute quota is back by then, a raised one too
_FAMILY = re.compile(r'claude|gemini|gpt|o\d|llama|mistral|grok|deepseek|qwen|command|sonar|kimi', re.I)
_FELL = contextvars.ContextVar('tq_llm_fell', default=None)


class QuotaSpent(BudgetSpent):
    "The provider turned the call away on its quota (429 after every retry): said as that, and the card rests (brainroute.spend) for QUOTA_REST."
    def __init__(self, line: str): super().__init__(line, QUOTA_REST)


# ...AND A PROVIDER THAT COULD NOT ANSWER NOW IS KNOWN BY ITS TYPE (design round 4, H3): down after every retry (5xx), or a model that stopped
# before it answered - their words unchanged, so every reading of them stands; general.provider_down reads the type and queues the turn again
class ProviderDown(RuntimeError): "The endpoint itself failed (a 5xx after every retry)."
class NoAnswer(RuntimeError): "The model stopped before it answered: out of room, or nothing sent back."
class OutOfRoom(NoAnswer): "The model spent its room thinking and wrote nothing: its card's model is his to change - trying again cannot help."


def words(model: str) -> str:
    "A model id as a person says it: 'vertex_ai/claude-sonnet-5-5@2026' -> 'Claude Sonnet 5.5', 'gemini-2.5-pro' -> 'Gemini 2.5 Pro'."
    if (h := HIPAA_AI_WORDS.get(str(model or '').split('@')[0])): return h
    out = []
    for w in re.split(r'[-_ ]+', str(model or '').rsplit('/', 1)[-1].split('@')[0]):
        if not w: continue
        if out and w.isdigit() and re.fullmatch(r'[\d.]+', out[-1]): out[-1] += f'.{w}'
        else: out.append(w.upper() if w.lower() == 'gpt' else w[:1].upper() + w[1:])
    return ' '.join(out) or str(model or '')


def _model_id(m: str) -> str:
    "A model id with its provider, its pinned version and its date stamp off: 'vertex_ai/claude-sonnet-5-5@2026' and 'claude-sonnet-5-5-20261001' are one."
    return re.sub(r'[-_]?(\d{4}-?\d{2}-?\d{2}|latest)$', '', str(m or '').strip().lower().rsplit('/', 1)[-1].split('@')[0])


def fell_back(asked: str, answered: str, headers=None) -> bool:
    """Did another model answer than the one asked for? LiteLLM's own count where it sent one; else the answer's own `model` names another
    model than a model asked by its name (the HIPAA walk, 2026-12-04: gemini-4-neon asked, gemini-4-hydrogen answered - one family, another
    model). An alias the gateway resolves (no family in it) is answered by whichever model it names: only the count says that one fell back."""
    n = str((headers or {}).get('x-litellm-attempted-fallbacks') or '').strip()
    if n.isdigit(): return int(n) > 0
    a, b = _model_id(asked), _model_id(answered)
    return bool(_FAMILY.search(a) and _FAMILY.search(b) and a != b and not a.startswith(b + '-') and not b.startswith(a + '-'))


def took_line(usual: str, answered: str) -> str:
    """The working line's words for a step another model took (aiusage.pace): "Neon did not answer - Hydrogen took this step" - the two models
    by what tells them apart, the words they share left out."""
    u, a = words(usual).split(), words(answered).split()
    n = next((i for i, (x, y) in enumerate(zip(u, a)) if x != y), min(len(u), len(a)))
    u, a = (u[n:], a[n:]) if u[n:] and a[n:] else (u, a)
    return f"{' '.join(u)} did not answer - {' '.join(a)} took this step"


def fallback_line(asked: str, answered: str) -> str:
    "The one line every surface says a fallback in."
    fam = (_FAMILY.search(str(asked or '')) or [words(asked)])[0]
    return (f'Asked for {words(asked)} - answered by {words(answered)}: the gateway fell back '
            f'({fam[:1].upper() + fam[1:]} not available - e.g. its quota)')


def heard_from() -> dict | None:
    "What the calls made inside `hearing` were answered by: {'asked', 'answered', 'fell'} of the last one, None when none answered."
    return _FELL.get()


@contextmanager
def hearing():
    box = {}
    tok = _FELL.set(box)
    try: yield box
    finally: _FELL.reset(tok)


# A QUESTION ASKED ONLY TO SEE WHETHER A MODEL ANSWERS WAITS SO LONG, NO LONGER (walk 36: a connect waited out a strong model's whole 180 s read
# timeout while the quick one had answered in a second): inside `waiting_at_most`, a call's read gives up after `secs`
_WAIT = contextvars.ContextVar('tq_llm_wait', default=None)
_BEFORE_POST = contextvars.ContextVar('tq_before_post', default=None)


@contextmanager
def before_post(check):
    """Let the owning turn stop new HTTP calls, including internal retries."""
    tok = _BEFORE_POST.set(check)
    try: yield
    finally: _BEFORE_POST.reset(tok)


@contextmanager
def waiting_at_most(secs: float):
    tok = _WAIT.set(secs)
    try: yield
    finally: _WAIT.reset(tok)
# A HUNG CALL IS ASKED AGAIN, ONCE (2026-12-29: eleven triage calls sat out the whole 180 s in one day and failed, where a good one answers in 8):
# inside `asking_again` the first read gives up after `secs` and the same question goes once more with its full wait. Never through a gateway,
# whose own router is still at it, nor a model on this computer, which is only slow
_AGAIN = contextvars.ContextVar('tq_llm_again', default=None)
@contextmanager
def asking_again(secs: float):
    tok = _AGAIN.set(secs)
    try: yield
    finally: _AGAIN.reset(tok)


def _capped(timeout):
    "`timeout` with its read cut to the wait `waiting_at_most` set, where one is."
    if (w := _WAIT.get()) is None: return timeout
    return (timeout[0], min(timeout[1], w)) if isinstance(timeout, tuple) else min(timeout, w)


def refused(t: str, r, url: str, model: str) -> Exception:
    "The error a refused call raises: a quota in plain words with the way on (QuotaSpent), else the provider's own."
    if r.status_code == 429:
        return QuotaSpent(QUOTA_LINE.format(name='HIPAA AI' if t == 'hipaa_ai' else t, model=words(model) or 'its model'))
    # ...with room for the provider's own reason, which a gateway nests inside its own wrapper (failures.refused reads the innermost)
    e = (ProviderDown if r.status_code >= 500 else RuntimeError)(f'{t} error {r.status_code} at {url.split("?")[0]}{tried(r)}: {r.text[:1200]}')
    # ...carrying its status, so every reader words it from the code (say.plain_failure; walk 5, 2026-11-22: a connection's Test printed "openrouter
    # error 401 at https://... {"error": ...}" where "the key was turned down" was meant)
    e.status_code = r.status_code
    return e


def refusal(t: str, r, url: str, model: str) -> Exception:
    "What an endpoint's refused answer (status >= 400) is, typed: a spent budget (BudgetSpent), else refused's - read the same on every road."
    return BudgetSpent(BUDGET_LINE.format(name=card_name(t))) if budget_spent(r) else refused(t, r, url, model)


def rest(store, pick: str, e: Exception = None) -> None:
    """What one call's outcome means for the card's rest (brainroute), on every road that calls it - a one-shot call (_Cooling) and the
    harness's own calls through the relay: spent, over a limit with its time, out of reach, or - e None - answered, so any rest is over."""
    from . import brainroute
    from datetime import datetime, timedelta
    if e is None: return brainroute.unspend(store, pick)
    if isinstance(e, BudgetSpent): brainroute.spend(store, pick, str(e), e.until)
    elif getattr(e, 'until', None): brainroute.cool(store, pick, e.until)
    # ...and one whose address did not answer rests a few minutes too: the router hands its calls to the next ready AI meanwhile
    elif isinstance(e, requests.ConnectionError):
        brainroute.spend(store, pick, str(e), datetime.now() + timedelta(seconds=brainroute.UNREACHED_REST), brainroute.UNREACHED)


def budget_said(text) -> str:
    "The spent-budget line inside an error however it was wrapped ('AI triage failed (...)'), else ''."
    m = re.search(r"[A-Za-z][\w .-]{0,40}?" + re.escape(BUDGET_LINE.split('{name}')[1]), str(text or ''))
    return m.group(0) if m else ''


def budget_spent(r) -> bool:
    "Did the gateway refuse on its budget? Its error's type, else its words - never a status alone: a 422 is also a refused effort or format."
    st, text = getattr(r, 'status_code', 200), getattr(r, 'text', '')
    if not isinstance(st, int) or st < 400 or not isinstance(text, str): return False
    try: e = json.loads(text).get('error')
    except (ValueError, AttributeError): e = None
    return (isinstance(e, dict) and str(e.get('type') or '') == 'budget_exceeded') or bool(_BUDGET.search(text))


def gateway_url(raw) -> str:
    """A gateway address as pasted -> its OpenAI-compatible base (https://host/v1); '' when blank. ValueError (GATEWAY_NOT_HTTPS)
    on one that is not https, or plain http anywhere but this computer."""
    s = str(raw or '').strip().rstrip('/')
    if not s: return ''
    if '://' not in s: s = f'https://{s}'
    u = urlsplit(s)
    if not u.hostname or u.scheme not in ('https', 'http') or (u.scheme == 'http' and u.hostname not in LOCAL_HOSTS):
        raise ValueError(GATEWAY_NOT_HTTPS)
    path = re.sub(r'/(chat/completions|models)$', '', u.path.rstrip('/'))
    return f"{u.scheme}://{u.netloc}{path if path.endswith('/v1') else path + '/v1'}"


def gateway_base(cfg: dict) -> str:
    """The card's own address, else the one the build ships; '' when neither."""
    return gateway_url((cfg or {}).get('base_url') or OPENAI_COMPATIBLE['hipaa_ai'][0])


def compat_base(t, cfg: dict) -> str:
    "An OPENAI_COMPATIBLE card's address: the gateway's for hipaa_ai (gateway_base), else its own base_url over the provider's."
    return gateway_base(cfg) if t == 'hipaa_ai' else ((cfg or {}).get('base_url') or OPENAI_COMPATIBLE[t][0]).rstrip('/')


def gateway_problem(cfg: dict, key: str) -> str:
    """'' when the gateway answers this access code on its model list, else the one thing to fix, in the owner's words:
    no address, an address that does not answer, an address that is not the gateway, or a code the gateway turned away.
    An admin site pasted in its place answered with its page or a sign-in redirect, and a 401 from that blamed a good code: only
    the gateway's own JSON turns a code away, so redirects are not followed and anything but JSON is the wrong address."""
    try: base = gateway_base(cfg)
    except ValueError as e: return str(e)
    if not base: return GATEWAY_MISSING
    try: r = requests.get(f'{base}/models', headers={'Authorization': f'Bearer {key}'}, timeout=GATEWAY_WAIT, allow_redirects=False)
    except requests.RequestException: return GATEWAY_SILENT
    body = _json(r)
    # ...ITS OWN ERROR, READ FROM ITS STATUS AND ITS ERROR'S TYPE (walk 36: a 422 budget_exceeded was told to a new owner as "That address answered
    # with a web page"): only an answer that is no JSON at all is the wrong address
    err = (body or {}).get('error') if isinstance((body or {}).get('error'), dict) else {}
    if str(err.get('type') or '') == 'budget_exceeded': return BUDGET_LINE.format(name=card_name('hipaa_ai')) + '.'
    if r.status_code >= 500: return GATEWAY_FAULT
    if body is None: return GATEWAY_NOT_GATEWAY
    if r.status_code in (401, 403): return GATEWAY_CODE
    if r.status_code == 200: return (GATEWAY_NO_MODELS if not body['data'] else '') if isinstance(body.get('data'), list) else GATEWAY_NOT_GATEWAY
    if r.status_code == 429: return 'The gateway asked for fewer requests at once (429) - try again in a minute.'
    if not err: return GATEWAY_NOT_GATEWAY                  # ...no error object of a gateway's own: some other JSON service at that address
    said = ' '.join(str(err.get('message') or '').split())[:200]
    return f"The gateway turned the request down ({r.status_code}{', ' + str(err['type']) if err.get('type') else ''})" + \
        (f': {said}' if said else '') + ' - ask whoever sent your access code.'


def _json(r):
    """The answer's JSON object, or None when it is a page, a redirect or anything else that is not."""
    if 'json' not in (r.headers.get('Content-Type') or '').lower(): return None
    try: o = r.json()
    except ValueError: return None
    return o if isinstance(o, dict) else None

# `chatgpt` is the owner's ChatGPT plan through Sign in with ChatGPT (chatgptauth.py): no key, a signed-in account
AI_TYPES = ('anthropic', 'openai', 'azure_openai', 'vertex_ai', 'openrouter', 'ollama', 'meta', 'chatgpt') + tuple(OPENAI_COMPATIBLE)

# What a vision model will look at. "See below." is half the mail this app reads, and below was
# a screenshot - a text-only funnel filed the sentence and threw the actual ask away.
VISION_TYPES = ('image/png', 'image/jpeg', 'image/gif', 'image/webp')
VISION_MAX, VISION_BYTES = 4, 5 * 1024 * 1024      # per call: how many images, and how big each


def _jpeg_parts(b: bytes):
    "A JPEG's header segments [(marker, bytes)] and the rest from its first scan on, or None when it is not one we can walk."
    if b[:2] != b'\xff\xd8': return None
    out, i = [], 2
    while i + 4 <= len(b) and b[i] == 0xFF:
        m, n = b[i + 1], int.from_bytes(b[i + 2:i + 4], 'big')
        if m == 0xDA: return out, b[i:]
        out.append((m, b[i:i + 2 + n])); i += 2 + n
    return None


def vision_safe(ct: str, b64: str) -> str:
    """A GRAYSCALE JPEG WITH AN ADOBE MARKER IS REFUSED BY GOOGLE: Vertex answers "The provided file is malformed or corrupted and could
    not be decoded" (400) for a one-channel JPEG carrying Photoshop's APP14 segment - a signature logo saved from Photoshop, on every mail
    of a thread, so a HIPAA AI agent could never start on it (2026-11-09). APP14 only says how to read 3- or 4-channel colour; on one channel
    it means nothing, so it is dropped and every decoder reads the same picture. Anything else goes as it came."""
    if ct != 'image/jpeg': return b64
    try: b = base64.b64decode(b64)
    except ValueError: return b64
    got = _jpeg_parts(b)
    if not got: return b64
    segs, rest = got
    sof = next((s for m, s in segs if m in (0xC0, 0xC1, 0xC2)), None)
    if not sof or len(sof) < 10 or sof[9] != 1 or not any(m == 0xEE for m, _ in segs): return b64
    return base64.b64encode(b'\xff\xd8' + b''.join(s for m, s in segs if m != 0xEE) + rest).decode()
# ...and a picture the model still cannot open costs the image, never the turn: the question is asked again without it (llm._build)
_IMAGE_REFUSED = re.compile(r'could not be decoded|malformed or corrupted|invalid image|unable to process (input )?image|image.{0,30}(not supported|unsupported)', re.I)


def readable_images(store, message_ids, cap: int = VISION_MAX) -> list:
    """[(media_type, base64)] for the images on these messages, or [] when the owner has vision
    switched off. SVG and PDF are skipped: no provider takes them as image input."""
    if str(store.get_setting('vision_enabled') or '1') != '1': return []
    out = []
    for mid in message_ids or []:
        for a in store.list_attachments(mid):
            if len(out) >= cap: return out
            ct = str(a.get('ContentType') or '').split(';')[0].lower()
            path = a.get('Path')
            if not path: continue
            if ct not in VISION_TYPES:
                ct = mimetypes.guess_type(path)[0] or ''
                if ct not in VISION_TYPES: continue
            f = Path(path)
            try:
                if not f.is_file() or f.stat().st_size > VISION_BYTES: continue
                out.append((ct, base64.b64encode(f.read_bytes()).decode()))
            except OSError:
                continue
    return out
# Triage answers with a one-line JSON object, so it needs almost nothing. A report SUMMARY
# needs room - and on a reasoning model a small budget is spent thinking and the visible
# answer comes back EMPTY, which is how reports ended up filing raw data with no summary.
MAX_TOKENS = 400
# A BLANK MODEL BOX ON A PROVIDER THAT NEEDS ONE IS NO MODEL (the owner, 2026-12-02: "never name models .. just ask user to set it based on
# what they have available"): setup asks him from his provider's own list, and a call on a card with none says so, never a guessed name.
NO_MODEL = 'no model is chosen on its card - pick one of the models it lists under Connections'
def named(cfg: dict, t: str = '') -> str:
    "The model a card's box names - HIPAA AI's gateway alias where its box is blank - else NO_MODEL is raised."
    if m := str((cfg or {}).get('model') or '').strip() or level_default(t, served=served(cfg)): return m
    raise RuntimeError(NO_MODEL)
def needs_model(t: str) -> bool:
    "Does an AI card of this type need its model named? Not HIPAA AI (its gateway's alias), ChatGPT (its plan's first), Azure (the deployment)."
    return t in AI_TYPES and not (OPENAI_COMPATIBLE.get(t) or ('', ''))[1] and t not in ('chatgpt', 'azure_openai', 'typesafe')
# AN ANSWER CUT OFF BY THE LIMIT IS ASKED AGAIN WITH ROOM. A thinking model (Gemini 2.5+, the reasoning GPTs) spends its token budget
# thinking before it writes, so a 400-token triage came back with no message at all - read as a refused format, then as an error with
# no reason, and a connected Vertex AI sorted no mail (2026-10-15). Once more with this much room; empty after that says so.
ROOM = 8000
# ...and more where a card's models all write that much: HIPAA AI's gateway models think inside the same limit, and Advisor ideas, report summaries and
# routine checks were cut at 8,000 with the answer half written (the owner, 2026-12-28: "why is long hipaa ai answer being cut off"). A limit, never a
# spend: only what is written is paid for, and what a call can write before it times out (READ_TIMEOUT). Other providers have models that refuse a limit above their own 8k
GATEWAY_ROOM = 16000
def room_of(t: str) -> int: return GATEWAY_ROOM if t == 'hipaa_ai' else ROOM
# ...and an answer CUT SHORT by its thinking is no answer either: the HIPAA AI gateway's Gemini spent 360 of the Assistant's 380 tokens
# reasoning and handed back 16 words with finish_reason 'length' - "Tell me what you'd like the routine to do-what", a CALL cut at
# `{"params` - and the chat showed the stub (the owner, 2026-11-09). A route seen thinking is asked with ROOM from then on.
# ...and a card whose own search came back empty or refused is not asked again: a HIPAA AI card's model spent ~35 s on each search that
# returned nothing before the results page was read (the owner, 2026-11-20: "it should be a quick tool call")
_NO_SEARCH = set()
_THINKS = set()            # routes whose answers were cut by reasoning, scoped by feature on HIPAA AI
_LOW_UNTIL = {}
_ADAPT_AFTER_CUT = {'judge', 'advisor.think', 'advisor.lookout', 'advisor.idea', 'sent.judge', 'reports.summary', 'triage.classify'}
# Hydrogen counts reasoning against the visible answer's budget. These three
# short calls exhausted 60, 380 and 900 tokens respectively before writing a
# single word. Leave room on the first attempt without raising unrelated jobs.
_REASONING_ROOM = {'reports.judge': 512, 'assistant': 1600, 'advisor.think': 4000}
_SAID = {}                 # a CLI conversation's id -> the hash of the instructions it was last typed (make_cli_llm: said once)
# ...KEPT ON DISK BESIDE THE PROMPT FILES (the review, 2026-11-23): held in this process alone, a Codex conversation picked up after a restart
# was typed its whole system (~2.6k on a bare install, the owner block and all) above his Continue or a press told back - one it already held
def said_to(sid: str) -> str:
    "The hash of the instructions conversation `sid` was last typed, '' for none."
    if not sid: return ''
    if sid not in _SAID:
        from . import config
        try: _SAID[sid] = (config.home() / 'prompts' / 'said' / hashlib.sha1(str(sid).encode()).hexdigest()[:20]).read_text(encoding='utf-8').strip()
        except OSError: return ''
    return _SAID[sid]
def say_to(sid: str, said: str) -> None:
    if not sid or _SAID.get(sid) == said: return
    _SAID[sid] = said
    from . import config
    d = config.home() / 'prompts' / 'said'
    try: d.mkdir(parents=True, exist_ok=True); (d / hashlib.sha1(str(sid).encode()).hexdigest()[:20]).write_text(said, encoding='utf-8')
    except OSError as e: __import__('loguru').logger.debug(f'what conversation {sid} was told is not kept on disk - {e}')
def cut_by_thinking(j: dict) -> bool:
    "A 'length' finish whose budget went mostly to reasoning: the visible words are a stub, not the answer the cap allowed."
    ch, u = (j.get('choices') or [{}])[0], j.get('usage') or {}
    r = ((u.get('completion_tokens_details') or {}).get('reasoning_tokens')) or 0
    return ch.get('finish_reason') == 'length' and r > 0 and r * 2 >= (u.get('completion_tokens') or r)


class _ImageRefused(Exception): "A 400 that is the picture, not the question (_IMAGE_REFUSED)."


class _Empty(Exception):
    """A 200 with no answer in it - why, in the provider's own word (finish_reason)."""


# The EFFORT a CLI runs its light jobs at when nobody named a model - triage, drafts, summaries - and the Assistant's, one step up. No
# model is named: a blank box is the CLI's own default model (the owner, 2026-12-02: "never name models").
LIGHT_DEFAULT = {'codex': 'effort:low'}
ASSISTANT_DEFAULT = {'codex': 'effort:medium'}
# ...and its EFFORT when the pick names none: a turn is a short answer, and sonnet's own default is high - a plain
# "next" on the phone waited on a model thinking hard about nothing (the owner, 2026-09-25: "change assistant to
# effort level of low so it goes faster"). Codex's is already in ASSISTANT_DEFAULT as its gear.
ASSISTANT_EFFORT = {'claude': 'low'}


FAST_DEFAULT = {'codex': True}     # auto: Codex's fast tier rides the plan; Claude's fast mode is billed as extra usage


def fast_on(store, cli: str) -> bool:
    """The Assistant's fast mode for this CLI: the owner's on/off, else FAST_DEFAULT (the owner, 2026-10-13: "on by default
    if you choose codex but not for claude")."""
    v = str(store.get_setting('concierge_fast') or 'auto').strip().lower()
    return v == 'on' or (v != 'off' and FAST_DEFAULT.get(cli, False))


def fast_args(cli: str) -> list:
    """The CLI's own words for its fast tier. Claude's comes as a settings FILE: inline JSON through Windows' claude.cmd shim
    is quoted by cmd.exe. Codex parses a -c value as TOML and keeps a bare word as a string, so no quotes either."""
    if cli == 'codex': return ['-c', 'service_tier=fast']
    if cli == 'claude':
        from . import config
        f = config.home() / 'assistant' / 'fast-settings.json'
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists() or f.read_text(encoding='utf-8') != '{"fastMode": true}': f.write_text('{"fastMode": true}', encoding='utf-8')
        return ['--settings', str(f)]
    return []


ONE_SHOT = 1500        # seconds a one-shot look-up through a CLI may run (make_cli_llm); an agent run has no such limit

# the CLIs whose PreToolUse hook can REFUSE a shell call, so a browser act can be held (browsergate.py's header says why the rest can't)
HOLDS_CLI = frozenset({'claude'})

def _general(store, task_id) -> bool:
    try: return str((store.get_task(int(task_id)) or {}).get('Kind') or '') != 'coding'
    except (TypeError, ValueError): return False


# THE CLIS WHOSE INSTRUCTIONS RIDE THEIR OWN SYSTEM CHANNEL on every call (make_cli_llm.shaped) - every other CLI hears them typed once per
# conversation, above its first turn
SYSTEM_CHANNEL = ('claude', 'codex')
def toml_str(text) -> str:
    "`text` as a TOML basic string: JSON's escapes, every character as itself (a \\u escape of half an emoji is no TOML)."
    return json.dumps(str(text), ensure_ascii=False).replace('\x7f', '\\u007f')


def codex_layer(prof: dict, args: list, system: str) -> list | None:
    """Codex's argv with `system` as its developer instructions, from a FILE: a profile `$CODEX_HOME/<name>.config.toml` that `-p <name>`
    layers on his config (codex 0.177 `exec --help`). On argv as `-c developer_instructions=` the ~30-40K-character system broke Windows'
    32,767-character command line, and CODEX_CONFIG's one env value on the ACP road (agents.codex_instructions reads the file there, and
    session/new carries it). A profile his argv already names is kept inside it; files no launch used for a week go."""
    from .climodels import tomllib     # ...3.10 has none: tomli, as every other reader takes it
    from .agents import codex_home, codex_profile
    from .agenttools import insert
    from .harness import _toml
    home, theirs = codex_home(prof), codex_profile(args)
    cfg = {}
    if theirs:
        try: cfg = tomllib.loads((home / f'{theirs}.config.toml').read_text(encoding='utf-8'))
        except (OSError, ValueError): cfg = {}
        args = [a for i, a in enumerate(args) if not (a in ('-p', '--profile') or (i and args[i - 1] in ('-p', '--profile')))]
    if cfg.get('developer_instructions'): system = f"{cfg['developer_instructions']}\n\n{system}"
    text = ''.join(f'{json.dumps(k)} = {toml_str(v) if isinstance(v, str) else _toml(v)}\n' for k, v in {**cfg, 'developer_instructions': str(system)}.items())
    name = f"taskuary-{hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]}"
    try:
        home.mkdir(parents=True, exist_ok=True)
        f = home / f'{name}.config.toml'
        if f.exists(): f.touch()
        else: f.write_text(text, encoding='utf-8')
        for old in home.glob('taskuary-*.config.toml'):
            if time.time() - old.stat().st_mtime > 7 * 86400: old.unlink(missing_ok=True)
    except OSError as e:
        __import__('loguru').logger.warning(f'codex: its instructions file was not written ({e}) - they are typed above the turn instead'); return None
    return insert(args, ['-p', name])


def make_cli_llm(store, agent_name: str, model: str = None, cwd: str = None, trace=None, cancel=None,
                 resume=None, cli_tools: bool = False, extra_env: dict = None, read_only: bool = None,
                 research: bool = False, gear: str = 'light', keep: str = None, extra_args: list = None, task_id=None,
                 user_settings: bool = True, hold_sid: str = None, reads: dict = None):
    """A CLI agent as the classifier: prompt in on stdin, JSON out. The repo working dir
    is dropped - triage is about the message, not about any checkout.

    And the MODEL drops a tier: `light_model` on the agent profile (Connections > AI CLI
    agents) is what runs here - triage, drafts, summaries, the digest - while the profile's
    main `model` stays reserved for the coding sessions. One brain, two gears: the classifier
    reads one email; it does not need the model that rewrites your codebase."""
    from . import agents as hub_agents
    row = hub_agents.agent_row(store, agent_name, model)         # ...a card's harness lists the model picked for this run (harness.row)
    if not row: return None
    prof = {k: v for k, v in json.loads(row.get('Config') or '{}').items() if k not in ('cwd', 'cwd_map', 'acp_ok', 'held_only')}
    # A ROLE'S ROW THAT NAMES NO CLI (synced before any brain was chosen) runs on the brain chosen for it, else on a ready one - it
    # used to run `claude` by default, on a machine where the person had only set up Codex (2026-10-21). No brain: no CLI brain.
    if not prof.get('cmd'): prof = {**prof, **hub_agents.brain_command(store)}
    prof = hub_agents.with_cmd(prof, store)            # ...else the one resolver's; NoAI when nothing is connected
    # a CONVERSATION that stays open between turns (clipool) - the Assistant's chat, a general agent's task
    if keep: prof['keep_alive'] = keep
    # ...and without the owner's user-level CLI settings and hooks, for the brain that asks (the Assistant's: agents._own_settings)
    if not user_settings: prof['user_settings'] = False
    # `read_only` is explicit for scheduled reports: a folder tells the agent where it may READ,
    # not whether it may write. None preserves the older caller contract where a cwd meant hands.
    no_hands = read_only if read_only is not None else not (cwd or cli_tools)
    # A ONE-SHOT WITH NO HANDS READS NONE OF THE OWNER'S OWN CLI SETUP either (agents._own_settings, as the Assistant and a general task):
    # their CLAUDE.md, skills and plugins rode every verdict, after the cached instructions and so billed whole each time - 5,624 tokens
    # written a call against 865 without them, measured on the real CLI (2026-11-11). A classifier has no use for a coding style guide
    if no_hands and not keep: prof['user_settings'] = False
    raw_args = prof.get('args')          # the profile's own, before any road below restricts them
    # AN AGENT'S CHAT, never a headless one-shot: it is told its card tool (general `carded`), so it is launched with it. Its look is passed as
    # `research` too (general: research=not hands), which once read as "a report" and left the chat with no server of ours at all (his live
    # app, 0.4.7.1: a stranger's task on Codex ended "Taskuary's controls were unavailable in this session")
    chat = str(keep or '').startswith('general:') and str(task_id or '').isdigit()
    if not no_hands and cwd: prof['cwd'] = cwd
    elif not no_hands and cli_tools:
        # An owner-requested setup walkthrough needs the CLI's browser tool, but it still has no
        # business in a checkout. Keep its capable process in Taskuary's scratch directory.
        # ...and a task's in a folder of its own (outputs.work_folder): the shared scratch listed every task's files to every agent
        from . import config, outputs
        scratch = outputs.work_folder(int(task_id)) if str(task_id or '').isdigit() else config.home() / 'scratch'
        scratch.mkdir(parents=True, exist_ok=True); prof['cwd'] = str(scratch)
    else:
        # The classifier reads untrusted text with every tool off. A report is different: it may
        # safely read files and the web, but never gets command, edit, write, or connector tools.
        from .clis import preset_args, readonly_args, report_read_args
        from . import config
        # ...and one that can reach the web as well reads only the files its report names (`reads`: reports.web_reads, clis.CONFINE)
        from .clis import confines
        reads = reads if research and reads and confines(prof['cmd']) else None        # ...where this CLI can be kept to them
        restrict = (lambda c, a: report_read_args(c, a, reads)) if research else readonly_args
        prof['args'] = restrict(prof['cmd'], list(prof.get('args') or preset_args(prof['cmd']) or ['-p']))
        # ...from a folder of its own outside Taskuary's home when it names none: the scratch folder is inside what it may not read
        scratch = reads['folder'] if reads else config.home() / 'scratch'
        scratch.mkdir(parents=True, exist_ok=True)
        prof['cwd'] = cwd or str(scratch)
        # ...and AN AGENT'S CHAT SET TO LOOK THINGS UP ONLY keeps its one card tool (agenttools.card_argv; the owner, 2026-12-03: "All cards
        # should work the same") on its task's own token - never the classifier, whose message is its prompt
        if chat:
            from . import agenttools, terminal
            prof['args'] = agenttools.card_argv(hub_agents.cli_of(prof, agent_name), task_id, prof['args'])
            extra_env = terminal.stranger_env({**terminal.session_env(agent_name, task_id), **(extra_env or {})}, task_id)
    # The ACP road is for the general agent's tool-using runs only. `no_hands` is exactly the
    # classifier - triage and the drafter, one verdict with every tool off - and it keeps argv.
    # WHO WROTE THE TASK decides the flags (origin.py), here as in a pane: a stranger's run has the CLI's own reviewer, its
    # session hooks, a trimmed environment and a folder outside Taskuary's home - or it does not run.
    stranger_mode = ''
    if task_id:
        from . import origin, clis
        try:
            if not no_hands: stranger_mode = origin.launch_mode(store, task_id, hub_agents.cli_of(prof, agent_name), str(prof.get('cmd') or ''))
            # ...and a run that would LOOK (research: Read, WebFetch) gets no tools at all: the floor is a hook, and a
            # headless look has none, so a stranger's mail could read a key and fetch it out
            elif research and origin.stranger(store, task_id):
                stranger_mode = 'look'
            if stranger_mode in ('auto', 'look'): sd = str(origin.stranger_dir(task_id))
        except origin.Refusal as e: raise origin.refused(e)
        from .clis import preset_args
        c = prof['cmd']; args = list(raw_args or preset_args(c) or ['-p'])
        if stranger_mode == 'auto':
            # its folder is its cwd already; --add-dir says so to Claude whatever cwd a resume or a profile brings (R25)
            prof['args'] = clis.auto_args(c, args) + ['--add-dir', sd, '--settings', origin.session_settings(store, task_id)]
            from . import agenttools                    # ...and the owner's harmless tools, Remind me's among them (agenttools.STRANGER_TOOLS)
            prof['args'] = agenttools.insert(['', *prof['args']], agenttools.stranger_args(hub_agents.cli_of(prof, agent_name), task_id, prof['args']))[1:]
            # ...over ACP where its adapter's session carries that reviewer (clis.ADAPTERS `reviewer`; the floor there: gate._floor) - these same
            # flags are what the adapter is handed
            prof['acp_ok'] = bool(clis.acp_adapter(c).get('reviewer'))
        elif stranger_mode == 'look':                                  # its floor is argv's alone (the CLI's own sandbox, or no tools), and its card tool rides it (agenttools.card_argv)
            from . import agenttools                                   # ...an agent's chat only: a headless research run gets no tools at all
            floor = clis.readonly_args(c, args)
            prof['args'], prof['acp_ok'] = (agenttools.card_argv(hub_agents.cli_of(prof, agent_name), task_id, floor) if chat else floor), False
        if stranger_mode in ('auto', 'look'):
            prof['strict_env'], prof['cwd'] = True, sd
            # ...and its token is bound to this task, never the shared one a caller's session env carried (R28)
            from . import terminal
            extra_env = terminal.stranger_env({**terminal.session_env(agent_name, task_id), **(extra_env or {})}, task_id)
            # a conversation is kept in the folder it ran in: one from before the move cannot be picked up from here
            if resume and resume != store.get_setting(f'stranger_sid:{task_id}'): resume = None
    # EVERY RUN WITH HANDS GOES OVER ACP, whatever a saved profile says (a stranger's auto only where its adapter carries the reviewer, above);
    # a run with every tool off has nothing to permit
    # ...but THE ASSISTANT'S OWN CONVERSATION ON CODEX (`keep`, no hands) is held open there too, `bare` (the owner, 2026-12-30: "build in way that we
    # could use live voice to talk to it. that's how fast it should be"): `codex exec` started a process for every answer and said nothing till it was
    # whole. Its floor is the one it has there - Codex's read-only sandbox, no network - held to it for as long as it is open, and every ask refused
    prof['bare'] = bool(no_hands and keep and not chat and not stranger_mode and hub_agents.cli_of(prof, agent_name) == 'codex')
    prof['acp_ok'] = prof['bare'] or not no_hands and prof.get('acp_ok', True)
    # AN AGENT'S CHAT ON A CLI WHOSE READS NO COMMAND LINE CAN KEEP (clis.confines - codex: even its read-only sandbox reads the whole disk,
    # and its only way to act alone is the bypass) works on the held road, its look and its hands alike (the owner, 2026-11-16: Codex quick
    # work listed his Documents folder without asking): over ACP every read outside the task asks and every gated act holds (gate), and
    # where that road cannot start nothing runs (agents.run_cli)
    # ...AND ONE WHOSE TOOLS OF OURS COME ONLY OVER ACP (agenttools.acp_servers): its command line would run it told of tools it does not have
    from . import clis as clis_mod, agenttools
    held = not clis_mod.confines(prof['cmd']) and clis_mod.acp_adapter(prof['cmd']) or agenttools.acp_only(hub_agents.cli_of(prof, agent_name))
    if task_id and keep and stranger_mode not in ('auto', 'look') and held: prof['acp_ok'] = True
    if extra_args:
        from .clis import preset_args
        prof['args'] = list(prof.get('args') or preset_args(prof['cmd']) or ['-p']) + list(extra_args)
    # ...and a general chat with a browser gets the browser hold as its own hook (hooks.browser_settings): only Claude's hook can refuse
    # a call (browsergate.HOLDS), and a stranger's run already carries its one --settings file
    # ...and A GENERAL TASK'S CLAUDE READS NONE OF THE OWNER'S OWN SETUP (hooks.general_settings): no user settings, plugins or MCP
    # servers but Taskuary's, their own CLAUDE.md left out. A coding task keeps it all - it works in their code, as they would
    trusted = task_id and not no_hands and stranger_mode not in ('auto', 'look')
    cli = hub_agents.cli_of(prof, agent_name)
    if trusted:
        from .clis import preset_args
        prof['args'] = list(prof.get('args') or preset_args(prof['cmd']) or ['-p'])
    if trusted and cli == 'claude' and _general(store, task_id) and hub_agents.cli_has_flag(prof['cmd'], '--setting-sources'):
        from . import hooks
        if (f := hooks.general_settings(task_id, hold_sid or '')):
            prof['args'] = list(prof.get('args') or []) + ['--setting-sources', 'project,local', '--strict-mcp-config', '--settings', f]
    elif hold_sid and trusted and cli in HOLDS_CLI:
        from . import hooks
        if (f := hooks.browser_settings(hold_sid)): prof['args'] = list(prof.get('args') or []) + ['--settings', f]
    # a trusted run with hands gets Taskuary's own tools, and the owner's send tools are his cards where its settings above carry the gate - else
    # they are left out, as a pane's are (agenttools.session_args)
    if trusted:
        from . import agenttools
        args = prof['args']
        prof['args'] = agenttools.insert(['', *args], agenttools.session_args(store, cli, task_id, args))[1:]
    # WHICH GEAR this job rides. Session work - coding and general alike - takes the MAIN model;
    # the light gear is for the one-message jobs (triage, drafts, summaries, the digest). A
    # general worker session used to fall through to light whenever no main model was set, so
    # the analyst answered on the classifier's cheap model (the owner, 2026-09-16: general agents
    # use the same brain on high level like coding by default).
    light = str(prof.get('light_model') or '') if gear == 'light' else ''
    # a profile that names no light model still gets the CLI's small one: blank used to mean the MAIN model, so triage,
    # drafts and summaries ran on the coding tier (the owner, 2026-09-24: "lower model for triage/assistant")
    cli = hub_agents.cli_of(prof, agent_name)
    if gear == 'light' and not light and not model: light = LIGHT_DEFAULT.get(cli, '')
    if light.startswith('effort:'):
        # codex on a ChatGPT plan serves ONLY the plan's models - no mini/nano tier exists -
        # so its cheap gear is reasoning effort on the same model (verified: -c
        # model_reasoning_effort=low answers in a fraction of the tokens)
        prof['args'] = list(prof.get('args') or []) + ['-c', f"model_reasoning_effort={light.split(':', 1)[1].strip()}"]
    elif light:
        # 'gpt-5.4-mini@low' - a model from codex's own /model list and one of its reasoning levels
        from .climodels import split_pick
        m, eff = split_pick(light)
        prof['model'] = f'{m}@{eff}' if eff else m      # agents.run_cli spells the effort in this CLI's own flag
    # ...and the STRONG gear is what hard work steps up to (brainroute): the owner's own strong_model on this brain. Blank is
    # no strong tier - the router never asks for one then, and a caller that does gets the main model, never a guessed one.
    if gear == 'strong' and str(prof.get('strong_model') or '').strip():
        from .climodels import split_pick
        m, eff = split_pick(str(prof['strong_model']).strip())
        prof['model'] = f'{m}@{eff}' if eff else m
    if model: prof['model'] = model     # an explicit per-job model outranks the light gear
    # 300s is the CLASSIFIER's leash - one message, one verdict, and a brain that hangs for twenty
    # minutes on a mail run is a bug. An agent the owner scheduled INTO a repo (cwd) is not
    # classifying: it researches, reads the systems it has tools for and writes a document. Same
    # rule as the flags above - the classifier gets the short leash, the owner's agent keeps its
    # profile. The cap cut two of one report's four runs off at exactly "timed out after 300s" (2026-09-03).
    # ...and AN AGENT RUN IS NEVER KILLED FOR RUNNING LONG (the owner, 2026-11-04: "we can't have timeout as it's an active agent"): a
    # general agent's turn, or a run with hands, ends when the agent finishes or the owner presses Stop. The CLI profiles' 1500 s killed a
    # marketing plan, a site and a zip of materials mid-build - a saved profile may still carry it, so it is dropped here, not just unset
    if str(keep or '').startswith('general:') or cwd or cli_tools: prof.pop('timeout', None)
    elif not research: prof['timeout'] = min(int(prof.get('timeout') or 300), 300)
    else: prof['timeout'] = int(prof.get('timeout') or ONE_SHOT)     # a look-up is one-shot: it keeps a leash
    def llm(system, user, max_tokens=MAX_TOKENS, images=None, want=None):
        """max_tokens is advisory here - a CLI has no such flag; the system prompt already says
        how long the answer should be. `images` go to a one-shot claude or codex exec (agents.sees_images: triage has no tools to
        open a file, 2026-11-09); any other CLI drops them and reads files off disk itself, by the paths the prompt names. `want` is accepted and dropped
        too, and takes_want is never set: there is no wire to put a schema on, so the prompt and
        the caller's recheck (ask_json) are the whole contract here."""
        from .agents import run_cli, run_context
        kwargs = {'cancel': cancel} if cancel is not None else {}
        if extra_env: kwargs['extra_env'] = extra_env
        run_prof, prompt = shaped(system, user)
        # ...A CLI WITH NO SYSTEM CHANNEL HEARS ITS INSTRUCTIONS ONCE PER CONVERSATION (the cache audit, 2026-11-14): codex and gemini had the
        # whole ~30K-character system typed above every resumed turn, ~7.5K tokens more history each turn. A changed system is said again
        sid0, said = (llm.session_id if keep else resume), hashlib.sha1(str(system).encode('utf-8')).hexdigest()
        if system and cli not in SYSTEM_CHANNEL and sid0 and said_to(sid0) == said: prompt = user
        if run_prof.get('model'): aiusage.note(str(run_prof['model']).split('@')[0])
        # A KEPT conversation goes on with the session its last call was on, not the id this brain was built with: a new
        # chat's second round (a look-up, the gate's retry) went out with no id, which clipool reads as New chat - so it
        # killed the live CLI and started another, 15 s against 2.6 s warm, and the round lost the turn it was answering.
        # A chat already under way did this all along: its rounds resume one session. One-shot brains keep their own id.
        # ...and the store and task the ACP road's permission answers read (gate: the send filter, a step held on THIS task)
        with run_context(store, task_id if not no_hands else None):
            out, sid, _diff = run_cli(run_prof, prompt, trace or (lambda *a: None),
                                      resume=llm.session_id if keep else resume, **({'images': images} if images else {}), **kwargs)
        # what the caller needs to CONTINUE this conversation instead of starting another one
        llm.session_id = sid or resume
        if system and cli not in SYSTEM_CHANNEL and llm.session_id: say_to(llm.session_id, said)
        if stranger_mode in ('auto', 'look') and sid: store.set_setting(f'stranger_sid:{task_id}', sid, 'router')   # born in the stranger's folder
        return out
    def shaped(system, user):
        """The profile a call runs on and the prompt it sends - one answer for a call and for warm(), so the process warmed is
        the one the call takes."""
        run_prof, prompt = prof, f'{system}\n\n{user}'
        if system and cli == 'claude':
            # THE INSTRUCTIONS AS A SYSTEM PROMPT, not pasted above the owner's words: Claude read a persona in the user
            # turn as a prompt injection once, and said so to the owner (the 2026-09-24 audit). A file, because the
            # Assistant's is ~27K characters against Windows' 32K command line; named by its content, so a live
            # conversation (clipool keys on the command) stays warm until the instructions actually change. Without
            # hands it REPLACES Claude Code's own coding prompt; with tools it is appended to it.
            from . import config
            # ...and ONLY WHAT EVERY CALL SHARES is in that file (stable()'s blocks): Claude Code caches its system prompt as one piece,
            # so this call's own part at its end - the evidence picked for one sender - re-billed the whole guide on every mail (23,376
            # tokens written, none read, against 17,720 read with it under the instructions; measured on the real CLI, 2026-11-11).
            # It leads the turn instead, above the message it is about
            if getattr(system, 'blocks', None) and system.rest.strip(): system, user = ''.join(system.blocks), f'{system.rest.strip()}\n\n{user}'
            folder = config.home() / 'prompts'; folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"system-{hashlib.sha1(system.encode('utf-8')).hexdigest()[:16]}.md"
            if not path.exists(): path.write_text(system, encoding='utf-8')
            flag = '--system-prompt-file' if no_hands else '--append-system-prompt-file'
            # ON TOP of the args run_cli would have used - a profile with none gets the preset there, hands and all,
            # and a bare [flag, path] would have replaced it (no -p, no stream-json)
            from .clis import preset_args
            base = list(prof.get('args') or preset_args(prof['cmd']) or ['-p'])
            run_prof, prompt = {**prof, 'args': base + [flag, str(path)]}, user
        elif system and cli == 'codex':
            # ...AND CODEX'S AS ITS DEVELOPER INSTRUCTIONS, on every launch - a resume's and the ACP road's alike (agents.codex_instructions):
            # typed above a first turn, who the owner is (SOUL.md, JOB.md) went when Codex compacted a long conversation and its agent
            # wrote as someone he is not (a replay, 2026-12-11). Codex keeps these through a resume and says them again after it compacts
            from .clis import preset_args
            from .agenttools import insert
            if getattr(system, 'blocks', None) and system.rest.strip(): system, user = ''.join(system.blocks), f'{system.rest.strip()}\n\n{user}'
            base = list(prof.get('args') or preset_args(prof['cmd']) or ['exec'])
            if (layered := codex_layer(prof, base, system)) is not None: run_prof, prompt = {**prof, 'args': layered}, user
        return run_prof, prompt
    def warm(system, swap: bool = False) -> bool:
        """A kept conversation's process started before its first call, on these instructions (agents.warm_cli). False when
        nothing keeps: a one-shot brain starts its CLI per call, as it always has. `swap`: only a live one launched otherwise is replaced."""
        if not keep: return False
        from .agents import warm_cli, run_context
        with run_context(store, task_id if not no_hands else None):
            return warm_cli(shaped(system, '')[0], resume=llm.session_id, extra_env=extra_env, swap=swap)
    llm.session_id, llm.warm = resume, warm
    # said out loud, not merely absent: a brain that CANNOT carry a schema is the one whose answer
    # is worth rechecking in code (llm.ask_json). Silence means "do not second-guess me".
    llm.takes_want = False
    llm.kept_to = reads if no_hands else None      # the files this run was kept to, for the caller to say (reports.reads_said)
    return llm


def build_llm(store, pick=None, model=None, trace=None, cancel=None, resume=None,
              cli_tools: bool = False, extra_env: dict = None, research: bool = False, fallback_user=None,
              gear: str = 'light', keep: str = None, task_id=None, job: str = None, hold_sid: str = None, pinned=False, verify_pick=False):
    """The brain, or the demo's script. Everything in the app asks for its brain here, which is
    the one place a demo can be told to answer without a key, a CLI, or a request that leaves
    the machine (demo.py).

    `job` says what the call is FOR (brainroute.JOBS) and brainroute.choose says which brain runs it. Every call
    site in taskuary/ names one (tests/test_brainroute.py); a caller that does not is triage, as it always was."""
    from . import demo, brainroute, origin, aiusage
    r = brainroute.choose(store, job or 'triage', task=task_id, want_pick=pick, want_model=model, gear=gear)
    if verify_pick:
        if not pick or r.pick != pick or r.tier == 'held' or r.off:
            raise ValueError('The selected AI cannot run this check.')
        r = r._replace(chain=[], escalate='')
    if pinned:
        if not pick or not model or r.pick != pick or r.tier == 'held' or r.off:
            raise ValueError('The selected agent is unavailable or restricted for this task.')
        r = r._replace(model=model, chain=[], escalate='')
        if job == 'general' and task_id and (store.get_task(task_id) or {}).get('Source') == 'workflow':
            r = r._replace(rule='routine', tier='fixed', gear='main', level='',
                           why=f"Routine run on {brainroute._said(store, pick)}, {brainroute.spell(model)}. Provider and model locked for this run.")
    # the demo answers from a script: no key, no CLI, no request leaving the machine - and its route is logged, so its reason shows
    if demo.enabled(): return aiusage.metered(store, brainroute.Lazy(store, r, task_id, pick='demo'), demo.brain())
    rid = brainroute.Lazy(store, r, task_id)          # written on the brain's first call, or by a build that ends here refused (outcome)
    # held by the owner's data rule: no AI here may read it, so it waits - never what blank means, which would be one the rule keeps out
    if r.tier == 'held': brainroute.outcome(store, rid, 'refused:sensitive'); return None
    try: brain = _build_llm(store, r.pick, r.model or None, trace, cancel, resume, cli_tools, extra_env, research, fallback_user, r.gear, keep, task_id,
                            backups=r.chain, hold_sid=hold_sid)
    except Exception as e:
        brainroute.outcome(store, rid, f'refused:{type(e).__name__}' if isinstance(e, (origin.RefusedForStranger, origin.Refusal)) else 'error'); raise
    if brain is None: brainroute.outcome(store, rid, 'error' if r.pick else 'refused:no AI')
    elif getattr(brain, 'is_failover', False): brain.route = (store, rid)
    brain = aiusage.metered(store, rid, brain)       # what each call used - model, tokens, time - on this route row
    # Auto mode: a one-shot job whose answer comes back unreadable or unsure may ask a strong model ONCE (brainroute.step_up)
    if brain and r.escalate:
        brain = _StepUp(brain, lambda why: brainroute.step_up(store, r, rid, task_id, why, lambda p, m: _scrub(_build_llm(
            store, p, m or None, trace, cancel, None, cli_tools, extra_env, research, fallback_user, 'strong', None, task_id, backups=[]))))
    return _Scrubbed(brain) if brain else brain


def effective_pick(store, pick=None) -> str:
    """The pick a brain setting resolves to - the slot's own value (`triage_ai` unless `pick` names one), else
    what blank means (agents.default_pick). '' = no brain: build_llm returns None and mail files untriaged.
    ONE answer for the brain that runs and for every surface that says which one does (setup.state)."""
    from . import agents
    # the slot's own reading is the one resolver's (agents.resolve_brain) - it read the setting raw, so a CLI an update saved FOR him that no
    # longer starts kept reading his mail while every other job had set it aside
    if pick is None: return agents.resolve_brain(store, 'triage')
    return str(pick).strip() or agents.default_pick(store)


def pick_card(store, pick: str):
    "The AI card a `connector:<id>` or `connector:<type>` pick names, else None - ONE reading for the router and every surface."
    want = str(pick or '')[10:]
    return next((c for c in store.list_connectors() if c['Type'] in AI_TYPES and want
                 and (c['ConnectorId'] == int(want) if want.isdigit() else c['Type'] == want)), None)


def brain_status(store, pick=None) -> dict:
    """What `effective_pick` names and whether it can answer: {pick, Name, Type, ready, why}. A chosen brain that
    cannot start stays the answer - with `ready` False and `why` saying so - rather than reading as set up."""
    from . import agents as hub_agents
    primary = effective_pick(store, pick)
    out = {'pick': primary, 'Name': '', 'Type': '', 'ready': False, 'why': ''}
    if not primary:                                    # build_llm reads '' as the first connector that can answer
        c = hub_agents.ready_connector(store)
        if not c: return {**out, 'why': 'no CLI agent runs on this machine and no AI connector holds a key'}
        primary = f"connector:{c['ConnectorId']}"
    if primary.startswith('cli:'):
        # the SAME lookup the brain is built with (agents.agent_row): a connected CLI with no worker profile is a
        # brain too, and store.get_agent alone called it "not set up" while triage ran on it (2026-09-24)
        row = hub_agents.agent_row(store, primary[4:])
        if not row: return {**out, 'why': f'{primary[4:]} is chosen, but no CLI agent of that name is set up here'}
        try: prof = json.loads(row.get('Config') or '{}')
        except ValueError: prof = {}
        ok, cli = hub_agents.runs_here(prof), hub_agents.cli_of(prof, row['Name'])
        return {**out, 'Name': f"{row['Name']} (CLI)", 'Type': 'cli', 'ready': ok,
                'why': '' if ok else f"{row['Name']} is chosen, but '{cli}' is not installed on this machine"}
    c = pick_card(store, primary if primary.startswith('connector:') else f'connector:{primary}')
    if not c: return {**out, 'why': f'{primary} is chosen, but no such AI connector exists'}
    ok = bool(c['Active'] and (c['HasSecret'] or c['Type'] == 'ollama'))
    return {**out, **c, 'ready': ok, 'why': '' if ok else f"{c['Name'] or c['Type']} is chosen, but it is switched off or has no key"}


class _Scrubbed:
    """A brain with the credentials taken out of what it is asked.

    Wrapping HERE is the point: `build_llm` is the one door every hosted call in the app goes
    through, so triage, the assistant, the concierge, the drafter and the digest are all covered
    by one seam instead of each remembering. See redact.py for what is taken and what is not.

    It proxies attributes rather than copying them because `failover` sets `.session_id` and
    `.last_pick` DURING a call, and a resumed CLI thread is carried on exactly those.
    """
    def __init__(self, brain): object.__setattr__(self, '_brain', brain)
    def __call__(self, system, user, *a, **kw): return self._brain(_scrubbed(system), redact.scrub(user), *a, **kw)
    # ...AND ITS OTHER WAYS OUT, the same: its own web search, and a CLI's instructions warmed before the first call - each went past __call__ through __getattr__ as it was.
    # Only where the brain has one: what it can do is read off it by name (concierge's warm)
    def __getattr__(self, k):
        f = getattr(object.__getattribute__(self, '_brain'), k)
        if k not in _OUT or not callable(f): return f
        def out(first, *a, **kw): return f(_OUT[k](first), *a, **kw)
        return out
    def __setattr__(self, k, v): setattr(object.__getattribute__(self, '_brain'), k, v)


def _scrub(brain): return _Scrubbed(brain) if brain else brain
def _scrubbed(system): return system.map(redact.scrub) if isinstance(system, Stable) else redact.scrub(system)


_OUT = {'search': redact.scrub, 'warm': _scrubbed}


class _Cooling:
    """A CLI brain that, refused on its usage allowance with a time it comes back, says so to the router (brainroute.cool): the
    next call goes to a backup until then, instead of to the brain that will refuse it again. The refusal itself still raises.
    ...and an AI card whose budget is spent (BudgetSpent) rests the same way - and while it rests it is not asked at all: the call
    raises the same line at once, so a poll with no backup holds its mail without a request per message (brainroute.spend)."""
    def __init__(self, store, pick, brain):
        for k, v in (('_store', store), ('_pick', pick), ('_brain', brain)): object.__setattr__(self, k, v)
    def __call__(self, *a, **kw): return self._asked(self._brain, a, kw)
    def _asked(self, f, a, kw):
        from . import brainroute
        if (line := brainroute.spent(self._store, self._pick)): raise BudgetSpent(line)
        try:
            with hearing() as box: out = f(*a, **kw)
        except Exception as e: rest(self._store, self._pick, e); raise
        rest(self._store, self._pick)
        brainroute.heard(self._store, self._pick, box)
        from . import agents
        agents.answered(self._store, self._pick)
        return out
    def __bool__(self): return bool(object.__getattribute__(self, '_brain'))
    def __getattr__(self, k):
        v = getattr(object.__getattribute__(self, '_brain'), k)
        return v
    def __setattr__(self, k, v): setattr(object.__getattribute__(self, '_brain'), k, v)


class _StepUp:
    """A one-shot brain that may ask a stronger one once (the router's escalation, Auto mode only). It answers exactly as the brain
    it wraps; `step_up(why)` is what ask_json calls when the answer could not be used - it returns the strong brain, or None when
    there is none, the day's cap is spent, or this item already stepped up once."""
    is_step_up = True
    def __init__(self, brain, up): object.__setattr__(self, '_brain', brain); object.__setattr__(self, '_up', up)
    def __call__(self, *a, **kw): return self._brain(*a, **kw)
    def step_up(self, why: str):
        up = object.__getattribute__(self, '_up'); object.__setattr__(self, '_up', lambda why: None)    # once per brain built
        return up(why)
    def __getattr__(self, k): return getattr(object.__getattribute__(self, '_brain'), k)
    def __setattr__(self, k, v): setattr(object.__getattribute__(self, '_brain'), k, v)


def _build_llm(store, pick=None, model=None, trace=None, cancel=None, resume=None,
               cli_tools: bool = False, extra_env: dict = None, research: bool = False, fallback_user=None,
               gear: str = 'light', keep: str = None, task_id=None, backups: list = None, hold_sid: str = None):
    """The brain named by `pick` ('' = first active AI connector, 'connector:<id>',
    'cli:<agent>'), defaulting to the triage_ai setting - callers like reports may name
    their OWN brain and model per job instead of riding the triage tier. The owner's ordered
    backup-brain setting applies to both cases, but a fallback uses its own model and starts a
    fresh conversation - provider-specific model/session identifiers never cross that line."""
    primary = effective_pick(store, pick if pick is not None else store.get_setting('triage_ai') or '')   # blank = the default brain
    # the route's chain (brainroute.Route.chain) is the one list a failover walks; read here only for a caller that has none
    if backups is None:
        from .brainroute import GEAR_LEVEL, backups as level_backups
        backups = level_backups(store, GEAR_LEVEL.get(gear, 'normal'))
    # This dedupe SURVIVES the role/brain split, unlike its twin in agent_chain. A session's chain
    # is of brains now, so that one went; but `triage_ai` and a level's backups still spell a
    # brain as `cli:<agent>` - the classifier is built from an agent ROW (make_cli_llm) - so two
    # settings can still name two profiles backed by one executable, and trying claude twice is
    # not failover: it repeats the same paid failure. It can go when the brain settings name
    # brains, which is a change beyond the 2026-09-16 spec. Still true on 2026-10-25: brain VALUES
    # became connection keys, but make_cli_llm resolves `cli:<x>` through an agent row, and an
    # install saved before then still holds a profile name here - so the router keeps it.
    from .brainroute import handed, subscription
    if subscription(store, primary): primary = primary.split(',', 1)[0]
    picks, identities = [], set()
    for candidate in handed(store, [primary, *backups]):
        identity = candidate
        if candidate.startswith('cli:'):
            from . import agents as hub_agents
            row = hub_agents.agent_row(store, candidate[4:])
            try: prof = json.loads((row or {}).get('Config') or '{}')
            except ValueError: prof = {}
            identity = f"cli:{hub_agents.cli_of(prof, candidate[4:])}"
        if identity not in identities:
            picks.append(candidate); identities.add(identity)

    from . import origin as origin_mod, harness, clis
    # AN AGENT'S TURN - a task's (`general:`) or the Assistant's chat (`dock:`) - on an AI card runs on that card's harness, its backups' too (a
    # backup starts no conversation of its own, so it carries none of `keep`): never the card's endpoint directly (the owner, 2026-12-01)
    agent = str(keep or '').startswith(('general:', 'dock:'))

    def one(candidate, first=False):
        # the conversation - its resume id and its live process - belongs to the FIRST brain only; a failover
        # brain starts its own
        chosen_model, chosen_resume, chosen_keep = (model, resume, keep) if first else (None, None, None)
        # ...AN AI CARD'S AGENT RUNS ON ITS HARNESS OR WAITS FOR IT (harness.ensure): never on the card's endpoint directly
        if candidate.startswith('cli:') or agent:
            try: harness.ensure(store, candidate)
            except harness.NotReady:
                if first: raise
                return None
        if candidate.startswith('cli:'):
            try:
                return _Cooling(store, candidate, make_cli_llm(store, candidate[4:], chosen_model, trace=trace, cancel=cancel,
                                    resume=chosen_resume, cli_tools=cli_tools, extra_env=extra_env,
                                    research=research, gear=gear, keep=chosen_keep, task_id=task_id, hold_sid=hold_sid))
            # a BACKUP that cannot run a stranger's task is no backup for it; the first brain's refusal is the answer
            except origin_mod.RefusedForStranger:
                if first: raise
                return None
            # ...nor is a backup with no CLI to run on (agents.NoAI)
            except hub_agents.NoAI:
                if first: raise
                return None
            # ...and ONE THAT MAY NOT READ THIS TEXT is passed by, the first too: the next that may does the job (his live log, 2026-12-08: the
            # Advisor's chain held copilot, and its refusal ended every pass "lookout: no brain"). Said only when no brain here may
            except clis.NotForReading as e:
                unfit.append(e); return None
        # AN API CARD'S AGENT WORK RUNS ON ITS HARNESS CLI (harness.py): the Codex road, pointed at the card - its gear in the card's own models
        if agent and (to := harness.road(store, candidate)) != candidate:
            return _Cooling(store, candidate, make_cli_llm(
                store, to[4:], harness.spell(store, to, chosen_model) or None, trace=trace, cancel=cancel, resume=chosen_resume, cli_tools=cli_tools,
                extra_env=extra_env, research=research, gear=gear, keep=chosen_keep, task_id=task_id, hold_sid=hold_sid))
        want = candidate[10:] if candidate.startswith('connector:') else None
        want_id = int(want) if want and want.isdigit() else None
        from .agents import PICKED_ONLY
        for c in store.list_connectors():
            # a local model server (ollama) is the one brain that needs no key to be real
            ready = c['Active'] and (c['HasSecret'] or c['Type'] == 'ollama')
            selected = (c['Type'] not in PICKED_ONLY) if not want else (c['ConnectorId'] == want_id if want_id is not None else c['Type'] == want)
            if c['Type'] in AI_TYPES and ready and selected:
                full = store.get_connector(c['ConnectorId'], with_secret=True)
                config = {**json.loads(full.get('ConfigJson') or '{}'), '_cid': full['ConnectorId']}   # a rotated sign-in token is saved back to its card
                # an API key's light gear is the card's own light_model, swapped in for the call (blank: no such tier) - into the box its
                # requests name, Azure's deployment (firstrun.TIER_BOX). One the card no longer lists is not asked for: that work runs on
                # the card's own model, never a failed call (Settings says it is not available). Hard work's model comes named (brainroute)
                box, tier = ('deployment' if full['Type'] == 'azure_openai' else 'model'), {'light': 'light_model'}.get(gear)
                if tier and not chosen_model and (want_m := str(config.get(tier) or '').strip()) and listed(store, full['ConnectorId'], want_m):
                    config = {**config, box: want_m}
                elif tier and not chosen_model and want_m: config = {k: v for k, v in config.items() if k != tier}
                # ...and the light gear THINKS LITTLE where its box names no effort: a gateway's quick model, thinking as it would, took up to 169 s
                # to sort one mail (the owner, 2026-11-20: "it can't be 169 seconds, that's broken")
                # ...a HIPAA AI card's too with no quick model it still lists: the name its card kept was gone from the gateway, so its own model sorted
                # each mail thinking as it would - 2,200 tokens written for 900, one mail in six cut and paid for again (measured 2026-12-30)
                quick = str(config.get('light_model') or '').strip() or full['Type'] == 'hipaa_ai'
                if gear == 'light' and not chosen_model and quick and full['Type'] in EFFORT_TAKERS and not split_effort(config.get(box))[1]:
                    config = {**config, box: f"{config.get(box) or named(config, full['Type'])}@low"}
                if chosen_model: config = {**config, 'model': chosen_model}
                return _Cooling(store, candidate, make_llm(full['Type'], config, full.get('Secret')))
        return None

    unfit = []
    brains = [(candidate, one(candidate, i == 0)) for i, candidate in enumerate(picks)]
    brains = [(candidate, brain) for candidate, brain in brains if brain]
    if not brains and unfit: raise unfit[0]
    if not brains: return None
    if len(brains) == 1 and brains[0][0] == primary: return brains[0][1]

    def failover(system, user, **kwargs):
        from .agents import availability_failure
        last = None
        for i, (candidate, brain) in enumerate(brains):
            try:
                # A backup has no access to the primary CLI's native conversation.
                # ...scrubbed here, as `user` was at the door (_Scrubbed): it was handed to an API backup as it came
                context = redact.scrub_parts(fallback_user) if candidate != primary and fallback_user is not None else user
                # ...and a schema is dropped for the brain that cannot carry one - per brain, so a
                # CLI backup does not take the schema away from the API brain behind it
                kw = {k: v for k, v in kwargs.items()
                      if not (k == 'want' and not getattr(brain, 'takes_want', False))
                      and not (k == 'web' and not getattr(brain, 'takes_web', False))}
                out = brain(system, context, **kw)
                failover.last_pick = candidate
                failover.session_id = getattr(brain, 'session_id', None)
                if candidate != primary and failover.route:
                    from . import brainroute
                    brainroute.outcome(*failover.route, f'fallback:{candidate}')
                return out
            except Exception as e:
                last = e
                if i == len(brains) - 1 or not availability_failure(e): raise
                if trace: trace('progress', 'fallback',
                                f'{candidate or "automatic AI"} is unavailable; trying {brains[i + 1][0]}')
        raise last
    failover.last_pick, failover.session_id = primary, resume
    failover.is_failover, failover.route = True, None     # build_llm hands it its route row, for a backup to be written on
    failover.takes_want = True          # it forwards one to each brain that can carry it, and drops it for the rest
    failover.takes_web = any(getattr(b, 'takes_web', False) for _, b in brains)
    return failover


# A cloud brain answers 500 for reasons that have nothing to do with what you asked, and every
# caller here read the first answer as the verdict. On 2026-09-15 one Azure endpoint failed from
# 01:55 to 04:25 and triage filed five messages unjudged, then failed again at 07:28 and the
# Morning digest and Process Error Check went out carrying '(AI summary failed: azure_openai
# error 500)' where their summary belonged. A scheduled report gets no second chance, so the blip
# is ridden out here, in the one place every cloud brain passes through.
RETRY_STATUS = (429, 500, 502, 503, 504)   # the ENDPOINT's problem; a 4xx is the request's own
RETRY_TRIES = 3                            # attempts per call - bounded: a poll thread waits on this
RETRY_WAIT = (1, 4)                        # seconds before attempt 2, then before attempt 3
RETRY_WAIT_MAX = 30                        # a longer Retry-After is an outage, not a pause
# a reasoning deployment on a report's prompt answered past 60s, and every such report failed "Read timed out" (2026-10-16)
CONNECT_TIMEOUT, READ_TIMEOUT = 15, 180


class JsonAnswer(NamedTuple):
    """What the model said: the parsed object (None when it was not JSON), the text it actually
    sent - which the Triage tab shows when a verdict cannot be read - and why parsing failed."""
    data: dict
    raw: str
    error: str


def ask_json(brain, system: str, user: str, want: dict = None, need=(), **kw) -> JsonAnswer:
    """Ask for a JSON object of a known shape, and get one - or get back what the model did say.

    Three layers, because no single one reaches every brain (TQ-0665):
      - `want` is a JSON schema, handed to the provider when the provider can enforce it
        (takes_want is True). That is the only layer the model cannot talk its way out of.
      - `need` names the keys the caller cannot do without, and is asked for a second time ONLY
        of a brain that has said it cannot carry a schema (takes_want is False - a CLI, which is
        a prompt in and text out). A brain that says nothing either way is left alone: a second
        call is the owner's money, and it is worth spending only where we know the first one had
        no schema behind it. Where the provider enforced the shape, a missing key is the model's
        considered answer and asking again buys nothing.
      - What comes back is parsed here, once, so a caller never re-implements the fence-stripping.

    Never more than one retry: the caller's fallback is what a missing key has always meant, and a
    model that ignored the shape twice will ignore it a third time at the owner's expense.
    """
    def ask(text):
        raw = str(brain(system, text, **kw) or '')
        try: return JsonAnswer(json_of(raw), raw, '')
        except ValueError: return JsonAnswer(None, raw, unreadable(raw))

    carries = getattr(brain, 'takes_want', None)
    if want is not None and carries: kw['want'] = want
    # `false` and 0 are answers: reading them as left out asked every "no" a second time, and the second time it said yes
    blank = _blank
    def short(a): return [k for k in need if blank((a.data or {}).get(k))] if carries is False else []
    first = ask(user)
    if first.data is not None and not short(first): return _stepped(brain, system, user, want, need, kw, first)
    again = (f"\n\nYour last answer left out: {', '.join(short(first))}. Answer the whole JSON object "
             'again, including those.' if first.data is not None
             else '\n\nAnswer with the JSON object only - no prose, no code fence.')
    second = ask(user + again)
    out = second if second.data is not None and not short(second) else (second if second.data is not None else first)
    return _stepped(brain, system, user, want, need, kw, out)


# lines new + gone that one short call weighs against the last answer. One new mail shows on 3-4 lines of an Advisor payload (its arrival,
# its thread, the threads list, a capped list's last line falling off): 12 is two or three mails - past that the picture itself has moved
SMALL_FACTS = 12
MAX_RECHECKS = 3    # small checks stacked on one full answer before it is asked again whole, however small each was - so it never drifts
NO_CHANGE = 'NO CHANGE'
RECHECK_ASK = (f"Would anything in your last answer change because of these? If nothing would, answer exactly {NO_CHANGE}. If something "
               'would, answer again in the same format as your last answer, as it should now stand.')
# the app's own clock words in a payload (timewords.span's '5m' / '3 hours' / '1h05m' and 'just now', and the clock line a payload opens
# with): a fact is what it is, not how long ago it was looked at - half an hour later "4h since" reads "5h since" and nothing happened.
# And a list's own position number (assistant.connect_text's [T3], newest first): one new mail renumbers every line under it
_CLOCK = re.compile(r'^NOW: .*$|^\[[TN]\d+\]|-?\b\d+h\d\dm\b|-?\b\d+[mhd]\b|\b\d+ (?:minute|hour|day)s?\b|\bjust now\b')


def fact(line) -> str: return _CLOCK.sub('~', str(line)).strip()
def facts(text) -> list: return [l.strip() for l in str(text or '').splitlines() if fact(l).strip('~ ')]


def standing(store, key: str, system: str, user: str, ask, small: bool = True, now=None) -> tuple:
    """(answer, what this run was) for a question a clock asks, decided on its facts (the owner, 2026-11-12: "if it only changes a little
    take the past result and say would anything change based off of this small change"). `ask(user)` asks the model; `key` is the setting
    the last answer stands under. Three cases, by plain code:
      - the same facts, only clocks moved: nothing is asked, the last answer stands ('nothing changed');
      - a few facts new or gone (SMALL_FACTS, at most MAX_RECHECKS times): one short call - the last answer and only those facts
        (`small=False`: a question that cannot be asked that way, asked whole instead);
      - many, a changed instruction, nothing kept or a new day: asked whole ('rebuilt').
    An answer of None (the model did not answer) is never kept. Never for what the owner asks again on purpose (Run now, a redraft)."""
    from collections import Counter
    from datetime import datetime
    day, sh, now_f = (now or datetime.now()).strftime('%Y-%m-%d'), hashlib.sha1(str(system).encode('utf-8', 'replace')).hexdigest(), facts(user)
    try: had = json.loads(store.get_setting(key) or '{}')
    except ValueError: had = {}
    def keep(out, n, said):
        if out is not None: store.set_setting(key, json.dumps({'sys': sh, 'facts': now_f, 'out': out, 'day': day, 'n': n}), 'router')
        return out, said
    ok = isinstance(had, dict) and had.get('sys') == sh and had.get('day') == day and 'out' in had
    if not ok: return keep(ask(user), 0, 'asked' if not had else 'rebuilt: a new day' if had.get('day') != day else 'rebuilt: its instruction changed')
    was = had.get('facts') or []
    old, new = Counter(map(fact, was)), Counter(map(fact, now_f))
    plus, minus = new - old, old - new
    def pick(ls, c):                                    # the lines as they were written, each one as often as it changed
        out = []
        for l in ls:
            if c[fact(l)] > 0: c[fact(l)] -= 1; out.append(l)
        return out
    added, gone = pick(now_f, plus), pick(was, minus)
    n = len(added) + len(gone)
    if not n: return had['out'], 'nothing changed'
    if not small or n > SMALL_FACTS or int(had.get('n') or 0) >= MAX_RECHECKS: return keep(ask(user), 0, f'rebuilt: {n} facts changed')
    said = '\n'.join([f'new: {l[:600]}' for l in added] + [f'gone: {l[:600]}' for l in gone])
    got = ask(f"YOUR LAST ANSWER:\n{had['out']}\n\nSINCE IT, ONLY THESE FACTS CHANGED (everything else you were shown is the same):\n{said}\n\n{RECHECK_ASK}")
    if got is None: return keep(ask(user), 0, f'rebuilt: {n} facts changed')
    same = str(got).strip().strip('.').upper() == NO_CHANGE
    return keep(had['out'] if same else got, int(had.get('n') or 0) + 1, f"checked {n} changed facts - {'no change' if same else 'updated'}")


_FENCE = re.compile(r'```[a-zA-Z]*\s*\n?(.*?)```', re.S)


def json_of(raw: str) -> dict:
    """The JSON object in a model's answer, however it came wrapped: bare, in a code fence (any language tag, prose around it), or
    after a sentence of its own - a proxy in front of another model hands back all three. ValueError when there is none."""
    s = str(raw or '').strip().lstrip('﻿')
    for t in (s, *(m.strip() for m in _FENCE.findall(s))):
        try: o = json.loads(t)
        except ValueError: continue
        if isinstance(o, dict): return o
        raise ValueError(f'a JSON {type(o).__name__}, not an object')
    if (i := s.find('{')) >= 0:
        o, _end = json.JSONDecoder().raw_decode(s[i:])
        if isinstance(o, dict): return o
    raise ValueError('no JSON object')


def unreadable(raw: str) -> str:
    """What came back instead of a JSON object, in words a person can act on - "JSONDecodeError: Expecting value" was all a
    first run's failed test email said (2026-11-03)."""
    s = ' '.join(str(raw or '').split())
    if not s: return 'the AI sent back an empty answer'
    q = f'"{s[:160]}{"…" if len(s) > 160 else ""}"'
    if s.lower().startswith(('<!doctype', '<html')): return f'the AI sent back a web page, not an answer: {q}'
    if s.startswith('['): return f'the AI sent back a list, not the JSON object it was asked for: {q}'
    if '{' not in s: return f'the AI answered in plain words instead of the JSON it was asked for: {q}'
    return f'the AI sent back JSON that was cut off or broken: {q}'


def _blank(v) -> bool:
    "A field the answer left out: missing or empty - never False or 0, which are answers (round 4, 2026-11-22: unfinished: false asked again)."
    return v is None or (not v and not isinstance(v, (bool, int, float)))


def _stepped(brain, system, user, want, need, kw, out: JsonAnswer) -> JsonAnswer:
    """An answer still unreadable after its own retry, or one the model said it was not sure of, is asked ONCE of a strong model -
    where the owner turned that on (brainroute's 'unsure' rule, Auto mode). These jobs only read and write, so asking again cannot
    act twice; a strong answer that is no better leaves the first one standing."""
    if getattr(brain, 'is_step_up', False) is not True: return out      # said out loud: a stand-in brain answers any attribute
    up = brain.step_up
    bad = out.data is None or any(_blank(out.data.get(k)) for k in need)
    unsure = not bad and out.data.get('sure') is False
    if not (bad or unsure): return out
    strong = up('unsure' if unsure else 'unreadable')
    if strong is None: return out
    again = ask_json(strong, system, user, want=want, need=need, **{k: v for k, v in kw.items() if k != 'want'})
    return again if again.data is not None and not any(_blank(again.data.get(k)) for k in need) else out


def retry_wait(last, attempt: int) -> float:
    """Our own spacing, unless the endpoint said when to come back - a 429 always does."""
    w = RETRY_WAIT[min(attempt, len(RETRY_WAIT)) - 1]
    after = str((getattr(last, 'headers', None) or {}).get('Retry-After') or '').strip()
    return max(w, min(int(after), RETRY_WAIT_MAX)) if after.isdigit() else w


def post_retrying(url, headers, body, timeout, *, gateway=None, reason='compatibility'):
    """Send one request at a time. A slow gateway may still be generating a paid
    answer. Its own router handles model fallback. Never race it with a copy.
    gateway() labels each physical attempt, including format and effort retries."""
    last = None
    hung = None if gateway or urlsplit(url).hostname in LOCAL_HOSTS else _AGAIN.get()
    for attempt in range(RETRY_TRIES):
        check = _BEFORE_POST.get()
        if check: check()
        if attempt:
            sleep(retry_wait(last, attempt))
            if check: check()
        try:
            r = requests.post(url, headers=gateway(reason) if gateway else headers, json=body, timeout=_capped((timeout[0], hung) if hung else timeout))
            aiusage.called(r, str((body or {}).get('model') or ''))
        # an answer that is slow is not a blip: asking again queues the same work, and tripled the wait (2026-10-16)
        except requests.ReadTimeout as e:
            if not hung: raise
            hung, last = None, e; continue
        except requests.RequestException as e:
            # A broken response may already have been billed. A connect timeout happened before sending.
            if gateway and not isinstance(e, requests.ConnectTimeout): raise
            reason = 'connect'
            last = e; continue
        if r.status_code not in RETRY_STATUS: return r
        if gateway and (r.status_code == 504 or budget_spent(r)):
            r._taskuary_tries = attempt + 1
            return r
        reason = 'transient'
        last = r
    if isinstance(last, Exception): raise last
    return last


def tried(r) -> str:
    """So the row the owner reads says we rode it out and it stayed down, not that we gave up."""
    n = vars(r).get('_taskuary_tries', RETRY_TRIES) if hasattr(r, '__dict__') else RETRY_TRIES
    return f' after {n} tries' if r.status_code in RETRY_STATUS and n > 1 else ''


def _chatgpt_llm(cfg: dict, refresh_token: str):
    """The owner's ChatGPT plan as a brain. `key` is the sign-in's refresh token, not an API key; the model is the card's,
    else the first one the plan lists. Images and web search go along when the plan's model accepts them."""
    from . import chatgptauth as ca
    if not refresh_token: raise RuntimeError('not signed in - click "Sign in with ChatGPT" on the ChatGPT card')
    picked = {}
    def llm(system, user, max_tokens=MAX_TOKENS, images=None, want=None, web=False):
        tok = ca.access_token(cfg, refresh_token); model_of(tok)
        # images and web search are both in the plan preview "when the model accepts them" - asked for, and dropped
        # one at a time only when the plan answers that it cannot serve them
        try: return ca.complete(tok, picked['model'], system, user, max_tokens, want, images=images, web=web)
        except ca.Unsupported:
            if web:
                try: return ca.complete(tok, picked['model'], system, user, max_tokens, want, images=images)
                except ca.Unsupported:
                    if not images: raise
            if not images: raise
            note = f'[{len(images)} attached image(s) not shown - this model reads text only]\n\n{user}'
            return ca.complete(tok, picked['model'], system, note, max_tokens, want)
    def model_of(tok):
        if 'model' not in picked:
            listed = [s for s, _ in ca.models(tok)] if not cfg.get('model') else []
            picked['model'] = cfg.get('model') or (listed[0] if listed else '')
            if not picked['model']: raise RuntimeError('the ChatGPT plan lists no models this account can use')
        return picked['model']
    def search(question, max_tokens=2000):
        tok = ca.access_token(cfg, refresh_token)
        return ca.complete(tok, model_of(tok), SEARCH_ASK, question, max_tokens, web=True)
    llm.search = search
    llm.takes_want = llm.takes_web = True
    return llm


# a model that cannot answer a prompt is no brain: Azure lists an embedding deployment beside the chat ones, and the picker offered it
_NOT_A_BRAIN = re.compile(r'embed|whisper|tts|transcri|dall-e|image|moderation|realtime|audio', re.I)


def list_models(t, cfg: dict, key: str, sizes: dict = None) -> list:
    "The models this key can call with a prompt; into `sizes`, where given, what the same list says of how much each takes (_size)."
    return [m for m in _list_models(t, cfg, key, sizes) if m != 'hipaa-voice' and not _NOT_A_BRAIN.search(m)]


def info_models(t, cfg: dict, key: str, has) -> list:
    """The models an OpenAI-compatible endpoint serves whose own model list says `has(model_info)` (a LiteLLM gateway's /model/info) -
    never read off a model's name. [] for an endpoint that keeps no such list or answers nothing."""
    return sorted({m['model_name'] for m in _model_rows(t, cfg, key) if m.get('model_name') and has(m.get('model_info') or {})})


def _model_rows(t, cfg: dict, key: str) -> list:
    "What an OpenAI-compatible endpoint's own model list says of each model (a LiteLLM gateway's /model/info) - [] where it keeps none."
    if t not in OPENAI_COMPATIBLE: return []
    try:
        r = requests.get(f'{compat_base(t, cfg)}/model/info', headers={'Authorization': f'Bearer {key}'} if key else {},
                         timeout=GATEWAY_WAIT if t == 'hipaa_ai' else 15, allow_redirects=False)
        rows = (_json(r) or {}).get('data') if r.status_code == 200 else None
    except Exception: return []
    return [m for m in rows or () if isinstance(m, dict)]


# WHAT A MODEL COSTS, AS ITS GATEWAY PUBLISHES IT (walk 29: a streamed answer carries no x-litellm-response-cost, so 73 of a card's calls kept no
# cost and its line read $0.05): each model's price per token from /model/info, read once per card per MODELS_TTL - never a model call
_price_cache: dict = {}
def published(store, cid: int) -> dict:
    "{model: its model_info} card `cid`'s endpoint publishes (_model_rows) - {} where it publishes none."
    import time
    hit = _price_cache.get(int(cid))
    if hit and time.time() - hit[0] < MODELS_TTL: return hit[1]
    full = store.get_connector(int(cid), with_secret=True) or {}
    try: conf = json.loads(full.get('ConfigJson') or '{}')
    except ValueError: conf = {}
    out = {m['model_name']: m.get('model_info') or {} for m in (_model_rows(full.get('Type'), conf, full.get('Secret') or '') if full else ()) if m.get('model_name')}
    _price_cache[int(cid)] = (time.time(), out)
    return out


def prices(store, cid: int) -> dict:
    "{model: (input, cached input, output) dollars per token} card `cid`'s endpoint publishes."
    from .aiusage import _usd
    return {m: (p_in, _usd(i.get('cache_read_input_token_cost')) or p_in, p_out) for m, i in published(store, cid).items()
            if (p_in := _usd(i.get('input_cost_per_token'))) is not None and (p_out := _usd(i.get('output_cost_per_token'))) is not None}


def _size(m: dict) -> tuple:
    """(context, output) tokens a provider's own list or a gateway's model_info states for one model, 0 for one it does not say - by the field each
    documents: Anthropic and LiteLLM max_input_tokens, OpenRouter context_length and top_provider, Groq context_window, vLLM max_model_len."""
    top = m.get('top_provider') if isinstance(m.get('top_provider'), dict) else {}
    n = lambda d, *ks: next((int(d[k]) for k in ks if isinstance(d.get(k), (int, float)) and d[k] > 0), 0)
    return (n(m, 'max_input_tokens') or n(top, 'context_length') or n(m, 'context_length', 'context_window', 'max_model_len'),
            n(m, 'max_output_tokens', 'max_completion_tokens') or n(top, 'max_completion_tokens') or (n(m, 'max_tokens') if m.get('type') == 'model' else 0))
def sizes(store, cid: int, ask: bool = True) -> dict:
    "{model: (context, output) tokens} card `cid`'s provider states: its list as last read (refresh_models), else (`ask`) what its gateway publishes."
    if kept := (_models_cache.get(int(cid)) or (0, {}))[1].get('sizes'): return kept
    return {m: _size(i) for m, i in published(store, cid).items()} if ask else {}


def priced(store, cid: int, model: str, usage: dict):
    """What one call of card `cid` cost, from its own token counts (a Responses or chat answer's `usage`) and its model's published price -
    None where either is missing."""
    if not isinstance(usage, dict) or not (p := prices(store, cid).get(str(model or ''))): return None
    n = lambda *ks: next((int(v) for k in ks if isinstance(v := usage.get(k), (int, float))), 0)
    det = usage.get('input_tokens_details') or usage.get('prompt_tokens_details') or {}
    i, o, c = n('input_tokens', 'prompt_tokens'), n('output_tokens', 'completion_tokens'), int((det if isinstance(det, dict) else {}).get('cached_tokens') or 0)
    return max(i - c, 0) * p[0] + min(c, i) * p[1] + o * p[2]


def image_models(t, cfg: dict, key: str) -> list: return info_models(t, cfg, key, lambda i: i.get('mode') == 'image_generation')
def audio_models(t, cfg: dict, key: str) -> list: return info_models(t, cfg, key, lambda i: i.get('mode') == 'chat' and i.get('supports_audio_input'))


MODELS_TTL, _models_cache = 600, {}      # a provider's list, per connector, for ten minutes - a cache, not a setting
NOT_READ = 'its list has not been read yet'
class NotAsked(RuntimeError): "The provider could not be asked without an act of its own (a sign-in renewed): what is kept stays as last read."


# WHAT THE CARD'S OWN ACCESS CODE HAS SPENT, ON ITS CARD (the owner, 2026-11-29: "yes show spend on the card" - a walk's code ran into its cap
# and nothing on the card had said it was near): what a LiteLLM gateway's /key/info says of the key the card holds. Never read on a request
# that waits: the card list reads what is kept, and a stale entry is read again behind it, at most once per MODELS_TTL
_spend_cache: dict = {}


def _cash(v) -> str: return f'${float(v):,.2f}'


def spend_said(info: dict) -> str:
    "One line for the card from a /key/info `info` - '' where it states no spend."
    if not isinstance(info, dict) or info.get('spend') is None: return ''
    cap, at = info.get('max_budget'), str(info.get('budget_reset_at') or '')[:10]
    return f"Spent {_cash(info['spend'])}" + (f" of {_cash(cap)}" if cap else '') + (f" - resets {at}" if cap and at else '')


def _read_spend(cid: int, t: str, cfg: dict, key: str, store=None):
    try:
        r = requests.get(f'{compat_base(t, cfg)}/key/info', headers={'Authorization': f'Bearer {key}'}, timeout=15, allow_redirects=False)
        said = spend_said((_json(r) or {}).get('info')) if r.status_code == 200 else ''
    except Exception: said = ''
    # ...A GATEWAY THAT KEEPS ITS KEY'S TOTAL FROM IT (walk 28: /key/info is 403 to a virtual key, so the card said nothing and a cap could
    # still surprise him): what its own answers said each call cost, as Taskuary kept it - the relay's calls and the card's one-shot ones
    if not said and store is not None:
        try: said = counted(store, cid)
        except Exception: said = ''
    _spend_cache[cid] = (time.time(), said)


SPENT = 'relay_spend:{}'                # setting: {"usd": what card N's relay calls cost, "since": the first one's day, "unpriced": calls with no price}
def counted(store, cid: int) -> str:
    """'Spent $x here since <day>' - what card `cid`'s calls cost, by Taskuary's own records - '' where none said a cost. Calls nothing could
    price are said as such, never left out of a total that then reads as all of it."""
    try: kept = json.loads(store.get_setting(SPENT.format(int(cid))) or '{}') or {}
    except ValueError: kept = {}
    row = store._one("SELECT SUM(Cost) AS usd, MIN(At) AS since FROM brainroute WHERE Cost IS NOT NULL AND Pick IN (?, ?)",
                     (f'connector:{int(cid)}', f'cli:card-{int(cid)}')) or {}
    usd, blind = float(kept.get('usd') or 0) + float(row.get('usd') or 0), int(kept.get('unpriced') or 0)
    since = min(filter(None, (str(kept.get('since') or ''), str(row.get('since') or '')[:10])), default='')
    from .timewords import plural; calls = plural(blind, 'call')
    if blind and usd > 0: return f'Spent over {_cash(usd)} here since {since} - {calls} came with no price'
    if blind: return f'{calls} here since {since} - the AI gives no price for them'
    return f'Spent {_cash(usd)} here since {since}' if usd > 0 else ''


def spend_line(store, c: dict) -> str:
    "The kept line for AI card `c` ('' until read, or where its endpoint keeps no spend) - a read: the kept lists' clock reads it (refresh_spend)."
    hit = _spend_cache.get(int(c['ConnectorId']))
    return hit[1] if hit else ''


def refresh_spend(store, cid: int) -> None:
    "What card `cid`'s access code has spent, asked of its gateway - on the kept lists' clock (keptlists), never on the card list's read."
    full = store.get_connector(int(cid), with_secret=True) or {}
    if full.get('Type') not in OPENAI_COMPATIBLE or not full.get('Active') or not full.get('Secret'): return
    try: conf = json.loads(full.get('ConfigJson') or '{}')
    except ValueError: conf = {}
    _read_spend(int(cid), full['Type'], conf, full['Secret'], store)


def refresh_models(store, cid: int) -> dict | None:
    """Ask card `cid`'s provider what its key can call (and draw with), and keep it for connector_models - THE ONLY ROAD TO THE NETWORK for a
    model list: the kept lists' clock (keptlists), and Connect and Test, which talk to the provider anyway. A failed ask is kept too, as
    {'models': [], 'error': ...}, so every picker falls back to its typed box. A provider that could not be asked (NotAsked: a ChatGPT
    sign-in no call has renewed) leaves what is kept as it was. None for no such AI connector."""
    c = store.get_connector(int(cid), with_secret=True)
    if not c or c['Type'] not in AI_TYPES: return None
    try: conf = json.loads(c.get('ConfigJson') or '{}')
    except ValueError: conf = {}
    try:
        out = {'models': list_models(c['Type'], conf, c.get('Secret') or '', said := {})}
        # ...how much each takes, by the same list or its gateway's own: what a harness is told of the model it runs (harness.row)
        if said := {**said, **{m: z for m, i in published(store, cid).items() if any(z := _size(i))}}: out['sizes'] = said
        # ...and what it can DRAW with, beside what it can chat with: images.pick draws through an AI card whose list has an image model
        if ims := image_models(c['Type'], conf, c.get('Secret') or ''): out['images'] = ims
    except NotAsked: return connector_models(store, cid)
    except Exception as e: out = {'models': [], 'error': str(e)[:200]}
    _models_cache[int(cid)] = (time.time(), out)
    return out


def is_claude_model(model: str) -> bool:
    return _model_id(model).startswith('claude')


def connector_models(store, cid: int, *, for_picker: bool = False) -> dict | None:
    """{'models': [...]} this connector's own key can call, AS LAST ASKED (refresh_models) - a read, never a call to the provider: a task open
    and the Assistant's chat each listed a card's models over the network (and refreshed a ChatGPT sign-in to do it) inside the owner's click
    (2026-12-08). Not asked yet: {'models': [], 'error': ...}, the typed box. None for no such AI connector. The one list the AI cards, the
    workflow editor and the strong box offer - no model id is typed into the app for them (the router, 2026-10-25)."""
    from .readonce import connector
    c = connector(store, int(cid))
    if not c or c['Type'] not in AI_TYPES: return None
    if not (hit := _models_cache.get(int(cid))): return {'models': [], 'error': NOT_READ}
    try: conf = json.loads(c.get('ConfigJson') or '{}')
    except ValueError: conf = {}
    # ...THE CARD'S OWN MODELS LEAD (walk 32: the chooser showed the gateway's claude and deepseek first, and the card's own strong model under
    # "More (5)"): the ones its boxes name - its model, strong and quick tiers, as setup filled them or he chose - then the rest, as listed
    ms = hit[1]['models']
    # The gateway catalogue can advertise Claude outside the HIPAA AI plan.
    # Keep the raw list for diagnostics and existing explicit configurations.
    if for_picker and c['Type'] == 'hipaa_ai':
        ms = [m for m in ms if not is_claude_model(m)]
    own = [m for m in dict.fromkeys(str(conf.get(k) or '').strip() for k in ('model', 'deployment', 'light_model')) if m in ms]
    return {**{k: v for k, v in hit[1].items() if k != 'sizes'}, 'models': [*own, *(m for m in ms if m not in own)]}


def listed(store, cid: int, model: str) -> bool:
    "Does card `cid` still list `model` (its effort aside)? True where no list could be read: a provider with no list is taken at its word."
    ms = (connector_models(store, cid) or {}).get('models') or []
    return not ms or split_effort(model)[0] in ms


def _list_models(t, cfg: dict, key: str, sizes: dict = None) -> list:
    """The model ids this key can actually call, from the provider's own list endpoint - so the picker never offers a name the
    account does not have. Azure names what you DEPLOYED (that is what a request carries), so it is its deployments, or the resource's base models when the
    deployments list is closed to this key. RAISES on a provider that answers with an error: an empty list would read as "none exist"."""
    if t == 'chatgpt':
        from . import chatgptauth as ca
        if not key: return []
        if not (tok := ca.live_token(key)): raise NotAsked(NOT_READ)      # a list is a read: it never renews his sign-in to be told
        return [s for s, _ in ca.models(tok)]
    if t == 'anthropic': url, h, k = 'https://api.anthropic.com/v1/models?limit=100', {'x-api-key': key, 'anthropic-version': '2023-06-01'}, 'data'
    elif t == 'azure_openai':
        ep, ids = (cfg.get('endpoint') or '').rstrip('/'), []
        if not ep: return []
        for u, k in ((f'{ep}/openai/deployments?api-version=2023-03-15-preview', 'data'), (f'{ep}/openai/v1/models', 'data')):
            try: r = requests.get(u, headers={'api-key': key}, timeout=15)
            except requests.RequestException: continue
            if r.status_code == 200: ids += [m.get('id') for m in (r.json().get(k) or []) if m.get('id')]
            if ids: break          # deployments are what a request can name; the base-model catalogue is only the fallback
        if not ids: raise RuntimeError('Azure listed no deployments or models for this key')
        return list(dict.fromkeys(ids))
    else:
        base = {'openai': 'https://api.openai.com/v1', 'openrouter': 'https://openrouter.ai/api/v1', 'meta': 'https://api.meta.ai/v1',
                'ollama': 'http://127.0.0.1:11434/v1'}.get(t) or (OPENAI_COMPATIBLE.get(t) or ('',))[0]
        base = compat_base(t, cfg) if t in OPENAI_COMPATIBLE else (cfg.get('base_url') or base).rstrip('/')
        if t == 'ollama' and base.endswith('11434'): base += '/v1'
        if not base: return []
        url, h, k = f'{base}/models', ({'Authorization': f'Bearer {key}'} if key else {}), 'data'
    r = requests.get(url, headers=h, timeout=GATEWAY_WAIT if t == 'hipaa_ai' else 15)
    if r.status_code != 200: raise RuntimeError(f'{t} answered {r.status_code}: {str(r.text)[:160]}')
    rows = [m for m in r.json().get(k) or [] if m.get('id')]
    if sizes is not None: sizes.update({m['id']: z for m in rows if any(z := _size(m))})
    return sorted({m['id'] for m in rows})


# AN OPENAI-COMPATIBLE PROXY IN FRONT OF ANOTHER MODEL (an access-code card, any proxy that routes to several models) speaks the schema loosely: it
# may refuse json_schema with a 422 or a 500 of its own rather than a 400, hand `content` back as a list of parts, or turn the schema
# into a forced tool call and answer in its arguments. A first run's test email failed on that as "wrong format" (2026-11-03).
# EFFORT ON AN API CARD (the owner, 2026-11-06: "if it's api or something that only has one model use effort instead if they support
# it"). The router spells it the way a CLI pick does - 'gpt-5@high', '@low' for the card's own model - and make_llm splits it off:
# Anthropic takes output_config.effort, OpenAI and Azure OpenAI reasoning_effort (the Responses API reasoning.effort). A model that
# turns it down is asked once more without it, and is not offered it again in this process. Every other provider never sees it.
# ...and the HIPAA AI card: its gateway (LiteLLM) carries reasoning_effort on to the Gemini and Claude models behind it (2026-11-06)
EFFORT_TAKERS = ('anthropic', 'openai', 'azure_openai', 'hipaa_ai')
EFFORT_WORDS = ('minimal', 'low', 'medium', 'high', 'xhigh', 'max')
_NO_EFFORT = set()         # (type, endpoint, model) that refused an effort - asked plainly from then on
_EFFORT_REFUSED = re.compile(r'reasoning_effort|reasoning\.effort|\beffort\b|output_config|thinking', re.I)
# A GATEWAY TURNS AN EFFORT INTO A THINKING BUDGET for a Claude model behind it (LiteLLM: low 1024, high 4096 tokens), and Claude
# refuses a budget that is not under max_tokens, or thinking beside the forced tool a json_schema becomes - in words that never say
# "effort". THIS call is asked again without it; the model is not written off, since a call with more room takes it.
_THINK_REFUSED = re.compile(r'budget_tokens|thinking may not be enabled', re.I)


def split_effort(model: str) -> tuple:
    "'gpt-5@high' -> ('gpt-5', 'high'). Only a known level is split off: a Vertex id like 'claude-x@20251101' stays whole."
    m, at, e = str(model or '').rpartition('@')
    return (m, e) if at and e in EFFORT_WORDS else (str(model or ''), '')


def _no_effort(key, why) -> None:
    from loguru import logger
    _NO_EFFORT.add(key); logger.info(f'{key[0]}: {key[2] or "this model"} takes no effort setting, asking without it - {str(why)[:200]}')


# ...PER SCHEMA, never per card (the owner's live app, 2026-12-13: the Advisor's look came back with no reads and a part of every idea empty):
# a schema one job sent wrong (no name, not strict-shaped) was refused, and the card was asked json_object for every job after it - the
# look's own schema, which the endpoint takes, never went out again until a restart
_FORMAT_FROM = {}          # (url, model, the schema) -> the first of json_schema, json_object, prompt-only that the endpoint has not refused
_FORMAT_WORDS = re.compile(r'response_format|json_schema|json_object|structured output|response.?schema|strict', re.I)


def _strict(s) -> bool:
    "Can a schema be held strictly (OpenAI's structured outputs): every object closed (additionalProperties false) and every key required."
    if isinstance(s, list): return all(map(_strict, s))
    if not isinstance(s, dict): return True
    ts = s.get('type') if isinstance(s.get('type'), list) else [s.get('type')]
    props = s.get('properties') or {}
    if 'object' in ts and (s.get('additionalProperties') is not False or set(s.get('required') or ()) != set(props)): return False
    return all(_strict(v) for v in props.values()) and _strict(s.get('items')) and _strict(s.get('anyOf') or [])


def json_schema(want: dict) -> dict:
    """`want` as every structured-output wire takes it - {name, schema, strict} - whether a caller wrote it named ({'name', 'schema'}) or bare
    (the schema itself). Strict only where the schema can be held strictly: a strict ask of one that cannot is refused outright."""
    schema = want['schema'] if isinstance(want.get('schema'), dict) else want
    return {'name': str(want.get('name') or 'answer') if 'schema' in want else 'answer', 'schema': schema, 'strict': _strict(schema)}


def refused_format(r) -> bool:
    "Did the endpoint turn the response_format down, rather than the call? A 400-class answer, or any error that names the format."
    return r.status_code in (400, 415, 422) or bool(_FORMAT_WORDS.search(str(getattr(r, 'text', '') or '')))


def said_text(msg: dict) -> str:
    "A chat-completions message as text: its content, the text of its parts when content is a list, else a tool call's arguments."
    c = msg.get('content')
    if isinstance(c, list): c = ''.join(p.get('text') or '' if isinstance(p, dict) else str(p) for p in c)
    if str(c or '').strip(): return str(c)
    calls = msg.get('tool_calls') or ([{'function': msg['function_call']}] if msg.get('function_call') else [])
    return next((str((x.get('function') or {}).get('arguments') or '') for x in calls if (x.get('function') or {}).get('arguments')), '')


# THE STABLE PART OF A CALL IS READ FROM THE PROVIDER'S CACHE (the owner, 2026-11-10: "32 million tokens? sounds very expensive" ... "keep the
# triage context cached and then just the new info should query it"). Triage's guide is the same on every mail, an agent's system, tools and
# conversation the same on every step. A prompt builder says which part is stable with stable(): its blocks, least often changing first, then
# what is this call's own. Each card turns that into what its provider needs:
# - the Messages API caches only what is marked (cache_control on each stable block; '1h' for a guide that stays the same for hours - a write
#   costs 2x then, a read 0.1x; the default 5 minutes for an agent's steps seconds apart);
# - OpenAI, and Gemini 2.5+ behind a gateway, cache a repeated prefix by themselves (OpenAI from 1,024 tokens; Gemini Flash from 4,096) - there
#   the order alone hits. A LiteLLM gateway also takes cache_control and makes a Vertex cachedContent of the marked part, but on Gemini that
#   turns the free implicit cache off for it and bills storage, so it is the card's choice (`cache: explicit` in its settings), not the default;
# - CLAUDE BEHIND A GATEWAY caches only what is marked, as on the Messages API (the HIPAA AI card, 2026-11-15: Vertex caching turned on, and a
#   Claude model on it was never marked - every step of an agent's turn paid its whole prefix again). So the MODEL decides, not the card: the
#   one the call goes to, and once one has answered, the one that did (a gateway that falls back to Gemini for a Claude name says so in its
#   answer's `model`). Marked there: the stable system and the conversation's last message, in the Messages API's own shape (LiteLLM hands
#   cache_control on to Vertex's and Bedrock's Claude, and OpenRouter to Anthropic's);
# - a card that refuses the marker (a 400 naming it) is asked again without it, and never marked again (_NO_CACHE).
# Whatever reads it as text - a CLI's prompt file, a log - reads the same words: Stable is a str.
EPHEMERAL, CACHE_FROM = {'type': 'ephemeral'}, 2_000      # characters: under ~512 tokens no provider caches at all
_NO_CACHE = set()          # (type, endpoint, model) that refused a cache marker
_ANSWERED = {}             # (type, endpoint, model) -> the model that last answered it, as its answer named it
_CLAUDE = re.compile(r'claude|anthropic', re.I)          # a model id's own family name: Vertex's, Bedrock's and OpenRouter's all carry it


def cache_mode(cfg: dict, model: str, answered: str = '') -> str:
    "'explicit' where the model the call reaches caches only what is marked (Claude), else 'implicit'; a card's `cache` setting overrides."
    return cfg.get('cache') or ('explicit' if _CLAUDE.search(str(answered or model or '')) else 'implicit')


def unmark(msgs: list) -> bool:
    "Every cache marker taken out of `msgs`, in place - a system of blocks back to its words. Whether there was one."
    had = False
    for i, m in enumerate(msgs):
        c = m.get('content')
        if 'cache_control' in m: had, m = True, {k: v for k, v in m.items() if k != 'cache_control'}
        if isinstance(c, list) and any(isinstance(b, dict) and 'cache_control' in b for b in c):
            had, c = True, [{k: v for k, v in b.items() if k != 'cache_control'} for b in c]
            m = {**m, 'content': ''.join(b.get('text') or '' for b in c) if m.get('role') == 'system' else c}
        msgs[i] = m
    return had
_CACHE_REFUSED = re.compile(r'cache_control|cached_?content|cache', re.I)


class Stable(str):
    "A system prompt as its stable blocks then this call's own `rest` - the same words as ''.join(blocks) + rest wherever it is read as text."
    def __new__(cls, blocks, rest: str = '', ttl: str = None):
        bs = [str(b) for b in blocks if b]
        s = super().__new__(cls, ''.join(bs) + str(rest or '')); s.blocks, s.rest, s.ttl = bs, str(rest or ''), ttl
        return s
    def map(self, f): return Stable([f(b) for b in self.blocks], f(self.rest) if self.rest else '', self.ttl)


def stable(*blocks, rest: str = '', ttl: str = None) -> Stable: return Stable(blocks, rest, ttl)


def blocks(system, marks: int = 4, ttl: bool = True, seconds: bool = False):
    """`system` as content blocks with cache_control on its stable blocks (the last `marks` of them, each long enough to cache); a plain
    string long enough is one marked block; None when nothing is worth marking. `seconds`: the TTL as LiteLLM's Gemini wants it ('3600s')."""
    parts = getattr(system, 'blocks', None)
    if parts is None: parts, rest, life = ([str(system)], '', None) if len(system or '') >= CACHE_FROM else (None, '', None)
    else: rest, life = system.rest, system.ttl
    if not parts: return None
    life = life and ttl and ({'1h': '3600s', '5m': '300s'}.get(life, life) if seconds else life)
    mark = {**EPHEMERAL, **({'ttl': life} if life else {})}
    out = [{'type': 'text', 'text': b, **({'cache_control': mark} if k >= len(parts) - marks and len(''.join(parts[:k + 1])) >= CACHE_FROM else {})}
           for k, b in enumerate(parts)]
    return out + ([{'type': 'text', 'text': rest}] if rest.strip() else [])


def cached(system, marks: int = 4): return blocks(system, marks) or str(system)

# ...AND GEMINI REUSES A CALL IT CAN CONTINUE, not a beginning two calls share: with the same 15,000 tokens first and another mail after them, 0 of 9 calls
# reused a word of it; as the next line of one short opening call, 9 of 9 reused 84% (HIPAA AI, 2026-12-31 - triage was $43 of $71 there, 14% of it reused, where an agent's
# turns, each the last one gone on, reused 95%). So a job with a long stable part is asked as that conversation's next line, and the opening is made where a call
# finds none and others came shortly before it. Nothing is kept at Google that was not: it is its own memory of a prompt, as before
_GEMINI, READY, OPEN_FROM = re.compile(r'gemini', re.I), ('Ready?', 'Ready.'), 16_000          # characters: Gemini reuses nothing under 4,096 tokens
_OPENED, _OPENED_LOCK = {}, threading.Lock()          # (card, stable part, format) -> {asked, opened, opening, within}

def continues(system, model: str, answered: str = '', mode: str = 'implicit') -> bool:
    "Whether this call is asked as an opened conversation's next line: a long stable part, on a Gemini that caches by itself."
    return mode == 'implicit' and bool(_GEMINI.search(str(answered or model or ''))) and len(''.join(getattr(system, 'blocks', None) or [])) >= OPEN_FROM

def opening_due(key, began: float, reused: bool) -> bool:
    """Whether the opening is made now, after a call that began at `began`: it found none, another came within `within` before it, and none was made since. One made and
    gone again by the next call was made for nothing: the wait it is good for is halved, so mails far apart never pay for both."""
    with _OPENED_LOCK:
        r = _OPENED.setdefault(key, {'asked': None, 'opened': None, 'opening': False, 'within': 3600.}); was, r['asked'] = r['asked'], max(began, r['asked'] or began)
        if reused or r['opening'] or was is None: return False
        if r['opened'] is not None:
            if began < r['opened']: return False
            r['within'] = min(r['within'], max(60., (began - r['opened']) / 2)); r['opened'] = None
        if abs(began - was) > r['within']: return False
        r['opening'] = True; return True
def opened(key, ok: bool) -> None:
    with _OPENED_LOCK: _OPENED[key].update(opening=False, opened=time.monotonic() if ok else None)


# OPENAI'S OWN TWO CACHE FIELDS (cost, 2026-11-24): its cache is a prefix on the machine a request is routed to, by a hash of the prompt's first
# tokens - and a 30-minute clock or a mail an hour after the last outlives the in-memory cache (5-10 minutes idle). `prompt_cache_key` routes
# the calls that share a stable head to one place, named by that head's own bytes (no caller says what job it is); `prompt_cache_retention`
# keeps it a day. A model that refuses either (a 400 naming it) is asked again without them, and never sent them again (_NO_CACHE_KW).
CACHE_HEAD = 2_000         # characters of the stable head the key is named by
_NO_CACHE_KW = set()


def cache_fields(t: str, ek: tuple, system) -> dict:
    "The two fields for an OpenAI call whose system has a head worth caching; {} for any other card or one that refused them."
    if t != 'openai' or ek in _NO_CACHE_KW: return {}
    head = ''.join(getattr(system, 'blocks', None) or [str(system or '')])[:CACHE_HEAD]
    if len(head) < CACHE_FROM: return {}
    return {'prompt_cache_key': 'tq-' + hashlib.sha1(head.encode('utf-8', 'replace')).hexdigest()[:16], 'prompt_cache_retention': '24h'}


def endpoint(t, cfg: dict, key: str) -> tuple:
    """(urls, headers, model) an OpenAI-shaped card is asked at - its chat completions address(es), its auth header and its model. ONE
    ANSWER for make_llm's own calls and for the CLI harness its agent runs on (harness.py), so the two never reach different hosts."""
    if t == 'openai':
        urls = ['https://api.openai.com/v1/chat/completions']
        headers, model = {'Authorization': f'Bearer {key}'}, named(cfg)
    elif t == 'openrouter':
        # one key, the whole catalog behind the OpenAI schema - open-weights models included.
        # its model is one of OpenRouter's own names, picked from what it lists
        urls = ['https://openrouter.ai/api/v1/chat/completions']
        headers, model = {'Authorization': f'Bearer {key}', 'X-Title': 'Taskuary'}, named(cfg)
    elif t == 'meta':
        # Meta Model API - Muse Spark behind the OpenAI chat-completions schema, so it needs no
        # branch of its own beyond the base url. This is the road to Muse Spark on a machine that
        # cannot run the muse CLI at all (its installer is posix-only), and it is a triage brain
        # only: the CODING side is the CLI. base_url is overridable for the same reason ollama's
        # is - the surface is standard, so a gateway or proxy in front of it still speaks it.
        base = (cfg.get('base_url') or 'https://api.meta.ai/v1').rstrip('/')
        urls = [f'{base}/chat/completions']
        headers, model = {'Authorization': f'Bearer {key}'}, named(cfg)
    elif t == 'ollama':
        # a LOCAL server speaking the OpenAI surface. Ollama's port out of the box, but base_url
        # reaches LM Studio (:1234), llama.cpp, vLLM - anything /v1-compatible - so open-source
        # models triage your mail without a byte leaving the machine. No key unless the server
        # demands one; the model must be named because only `ollama list` knows what's pulled.
        base = (cfg.get('base_url') or 'http://127.0.0.1:11434').rstrip('/')
        if not cfg.get('model'): raise RuntimeError('a local brain needs its model named - `ollama list` shows what is installed')
        urls, model = [f'{base}/v1/chat/completions'], cfg['model']
        headers = {'Authorization': f'Bearer {key}'} if key else {}
    elif t in OPENAI_COMPATIBLE:
        base = compat_base(t, cfg)
        if not base: raise RuntimeError('no gateway address on its card - add the one you were sent with your access code')
        urls = [f'{base}/chat/completions']
        headers, model = {'Authorization': f'Bearer {key}'}, named(cfg, t)
    elif t == 'vertex_ai':
        # Google's Agent Platform (Vertex AI): the same chat completions, under a project and a location. Its API key rides
        # x-goog-api-key - Bearer there wants an OAuth token - and its models are named by publisher (google/, meta/ ...)
        if not cfg.get('project'): raise RuntimeError('vertex_ai needs its Google Cloud project id')
        loc = (cfg.get('location') or 'global').strip()
        host = 'aiplatform.googleapis.com' if loc == 'global' else f'{loc}-aiplatform.googleapis.com'
        urls = [f"https://{host}/v1/projects/{cfg['project'].strip()}/locations/{loc}/endpoints/openapi/chat/completions"]
        model = named(cfg)
        headers, model = {'x-goog-api-key': key}, model if '/' in model else f'google/{model}'
    elif t == 'azure_openai':
        ep = (cfg.get('endpoint') or '').rstrip('/')
        if not (ep and cfg.get('deployment')): raise RuntimeError('azure_openai needs endpoint + deployment')
        # Azure's v1 surface first (no api-version, OpenAI-compatible, all params work);
        # legacy deployments URL as fallback for resources without it. An explicit
        # api_version in the config skips straight to legacy with that version.
        legacy = f"{ep}/openai/deployments/{cfg['deployment']}/chat/completions?api-version={cfg.get('api_version') or '2024-12-01-preview'}"
        urls = [legacy] if cfg.get('api_version') else [f'{ep}/openai/v1/chat/completions', legacy]
        headers, model = {'api-key': key}, cfg['deployment']
    else:
        raise RuntimeError(f'unknown AI connector type: {t}')
    return urls, headers, model


def make_llm(t, cfg: dict, key: str):
    m, effort = split_effort(cfg.get('model'))
    if effort: cfg = {**cfg, 'model': m}
    if t not in EFFORT_TAKERS: effort = ''
    if t == 'chatgpt': return _chatgpt_llm(cfg, key)
    if not key and t != 'ollama': raise RuntimeError('no API key saved - paste one under Sign-in')
    if t == 'anthropic':
        import anthropic
        cli = anthropic.Anthropic(api_key=key)
        model = named(cfg)
        ek = ('anthropic', '', model)
        def asked(**kw):
            if effort and ek not in _NO_EFFORT:
                try: return cli.messages.create(**kw, output_config={'effort': effort})
                except anthropic.BadRequestError as e:
                    if not _EFFORT_REFUSED.search(str(e)): raise
                    _no_effort(ek, e)
            return cli.messages.create(**kw)
        def ask(**kw):
            r = asked(**kw); aiusage.anthropic(r); return r       # a paused web turn's every leg is counted
        def llm(system, user, max_tokens=MAX_TOKENS, images=None, want=None, web=False):
            # images FIRST: every provider reads a picture better when the question follows it
            content = ([{'type': 'image', 'source': {'type': 'base64', 'media_type': ct, 'data': b64}}
                        for ct, b64 in (images or [])] + [{'type': 'text', 'text': user}]) if images else user
            if web and not want:
                got = _anthropic_web(ask, model, system, content, max_tokens)
                if got is not None: return got
            # `want` is a schema the answer MUST fit. Anthropic has no response_format; a tool the
            # model is forced to call is the same thing - the tool's input schema is the answer's,
            # and what comes back is the tool call's arguments rather than prose.
            forced = ({'tools': [{'name': (js := json_schema(want))['name'], 'description': 'Answer with these fields.', 'input_schema': js['schema']}],
                       'tool_choice': {'type': 'tool', 'name': js['name']}} if want else {})
            r = ask(model=model, max_tokens=max_tokens, system=cached(system), messages=[{'role': 'user', 'content': content}], **forced)
            if r.stop_reason == 'refusal': raise RuntimeError('model refused the request')
            if want:
                call = next((b for b in r.content if b.type == 'tool_use'), None)
                if call is not None: return json.dumps(call.input)
            return next((b.text for b in r.content if b.type == 'text'), '')
        # ...and its OWN web search: Anthropic's server tools, on a call of its own as on every card (the CLI's WebSearch)
        def search(question, max_tokens=2000):
            got = _anthropic_web(ask, model, SEARCH_ASK, [{'type': 'text', 'text': question}], max_tokens)
            if not (got or '').strip(): raise RuntimeError('anthropic: web search is not available on this model')
            return got
        llm.search = search
        llm.takes_want = llm.takes_web = True
        return llm
    urls, headers, model = endpoint(t, cfg, key)
    ek = (t, urls[0], model)
    # ...marked as the model it reaches caches (cache_mode): Claude's TTL in its own words, Gemini's cachedContent in seconds
    claude = lambda: bool(_CLAUDE.search(str(_ANSWERED.get(ek) or model or '')))
    marking = lambda: cache_mode(cfg, model, _ANSWERED.get(ek)) == 'explicit' and ek not in _NO_CACHE
    marked = lambda system, marks=4: (marking() and blocks(system, marks, seconds=not claude())) or str(system)
    def heard(r):
        """The model that answered, as the answer names it: a gateway that put a Claude name on Gemini is marked as Gemini from the next call,
        and the call says whether it fell back (hearing)."""
        said = str((r.json() or {}).get('model') or '') if isinstance(r.json(), dict) else ''
        if said: _ANSWERED[ek] = said
        if (box := _FELL.get()) is not None and said and model:
            box.update(asked=model, answered=said, fell=fell_back(model, said, getattr(r, 'headers', None)))
        if said and model and fell_back(model, said, getattr(r, 'headers', None)): aiusage.fell(model)
    def unmarked(r, msgs) -> bool:
        "A refused cache marker (a 400 naming it): taken off this request and never put on this card again."
        if r.status_code not in (400, 422) or not msgs or not _CACHE_REFUSED.search(r.text or '') or not unmark(msgs): return False
        _NO_CACHE.add(ek)
        from loguru import logger
        logger.info(f'{t}: the card refused a cache marker - asked without one from now on'); return True

    def llm(system, user, max_tokens=MAX_TOKENS, images=None, want=None, web=False):
        if web and not want and t in ('openai', 'azure_openai'):
            got = _responses_web(t, cfg, headers, model, system, user, images, max_tokens, effort if ek not in _NO_EFFORT else '')
            if got is not None: return got
        # three independent compat axes: newer models reject max_tokens ("use
        # max_completion_tokens"), older Azure api-versions reject max_completion_tokens,
        # older Azure resources 404 the v1 url - and not every model behind this one schema can
        # be handed a response_format. Walk the grid until one works.
        content = ([{'type': 'image_url', 'image_url': {'url': f'data:{ct};base64,{vision_safe(ct, b64)}'}}
                    for ct, b64 in (images or [])] + [{'type': 'text', 'text': user}]) if images else user
        # AN EMPTY TURN IS NO TURN: Gemini and Claude behind a gateway both refuse one ("contents.parts must not be empty", "text content
        # blocks must be non-empty") where OpenAI let it by - a blank system is left out, and a blank ask is the system's words
        if not str(user or '').strip() and not images: system, content = '', system
        msgs = ([{'role': 'system', 'content': marked(system)}] if str(system or '').strip() else []) + [{'role': 'user', 'content': content}]
        line = continues(system, model, _ANSWERED.get(ek), cache_mode(cfg, model, _ANSWERED.get(ek)))
        if line:
            user = '\n\n'.join(x for x in (system.rest.strip(), str(user)) if x); content = [*content[:-1], {'type': 'text', 'text': user}] if images else user
            msgs = [{'role': 'system', 'content': ''.join(system.blocks)}, {'role': 'user', 'content': READY[0]}, {'role': 'assistant', 'content': READY[1]}, {'role': 'user', 'content': content}]
        def open_line(url, body, began, j):
            "The opening the next call goes on from, made off this one's thread, where it is due."
            n = int(((j.get('usage') or {}).get('prompt_tokens_details') or {}).get('cached_tokens') or 0); key = (ek, hash(msgs[0]['content']), json.dumps(body.get('response_format'), sort_keys=True))
            if not opening_due(key, began, n * 8 > len(msgs[0]['content'])): return
            first = {**{k: v for k, v in body.items() if k not in ('max_tokens', 'max_completion_tokens')}, 'messages': msgs[:2], 'max_tokens': 16}
            tags = {'gateway': aiusage.gateway_headers(headers, version=cfg.get('gateway_health', True) is True)} if t == 'hipaa_ai' else {}
            def go():
                ok = False
                try:
                    r = post_retrying(url, headers, first, (CONNECT_TIMEOUT, READ_TIMEOUT), **tags); ok = r.status_code == 200
                    if ok: aiusage.openai(r.json(), getattr(r, 'headers', None))
                except Exception as e:
                    from loguru import logger
                    logger.debug(f'{t}: the opening its next calls go on from was not made - {e}')
                finally: opened(key, ok)
            threading.Thread(target=contextvars.copy_context().run, args=(go,), daemon=True, name='llm-opening').start()
        last = None
        tracking = {}
        adapt = adapted = False
        thinking_key = ek
        if t == 'hipaa_ai':
            feature = aiusage.gateway_feature()
            thinking_key = (*ek, feature, effort)
            # Remember a successful recovery for this background job only. Periodically
            # try the default again, and respect an explicitly chosen reasoning level.
            adapt = model == 'hipaa-ai' and feature in _ADAPT_AFTER_CUT and not effort and ek not in _NO_EFFORT
            adapted = adapt and thinking_key in _THINKS and _LOW_UNTIL.get(thinking_key, 0) > time.monotonic()
            tracking['gateway'] = aiusage.gateway_headers(headers, adapted=adapted, version=cfg.get('gateway_health', True) is True)
            if model in ('hipaa-ai', 'gemini-4-hydrogen'):
                max_tokens = max(max_tokens, _REASONING_ROOM.get(feature, 0))

        def once(fmt):
            """The url x token-parameter grid with this response_format. The answer, or None when
            the endpoint refused the FORMAT and the same question is worth asking without it."""
            nonlocal last
            for url in urls:
                for tok_param in ('max_completion_tokens', 'max_tokens'):
                    body = {'messages': msgs, tok_param: max_tokens, **({'model': model} if model else {}), **cache_fields(t, ek, system),
                            **({'response_format': fmt} if fmt else {}), **({'reasoning_effort': thin or effort} if (thin or effort) and ek not in _NO_EFFORT else {})}
                    # a local model may spend its first call loading weights off disk, a reasoning deployment its time on a long
                    # prompt - room to answer, and a quick give-up on an endpoint that is not there
                    began = time.monotonic(); r = post_retrying(url, headers, body, (CONNECT_TIMEOUT, READ_TIMEOUT), **tracking)
                    tracking.pop('reason', None)
                    if unmarked(r, msgs): r = post_retrying(url, headers, body, (CONNECT_TIMEOUT, READ_TIMEOUT), **tracking)
                    if r.status_code in (400, 422) and 'prompt_cache' in (r.text or '') and body.pop('prompt_cache_key', None):
                        body.pop('prompt_cache_retention', None); _NO_CACHE_KW.add(ek)
                        r = post_retrying(url, headers, body, (CONNECT_TIMEOUT, READ_TIMEOUT), **tracking)
                    # a spent budget first: it is no refused effort or format, and asking again in another shape only spends a request
                    if budget_spent(r): raise BudgetSpent(BUDGET_LINE.format(name='HIPAA AI' if t == 'hipaa_ai' else t))
                    # ...a proxy may turn it down with a 422 of its own (the gateway in front of another provider's model)
                    said = r.text or ''
                    if r.status_code in (400, 422) and body.pop('reasoning_effort', None) and _EFFORT_REFUSED.search(said):
                        if not _THINK_REFUSED.search(said): _no_effort(ek, said)
                        r = post_retrying(url, headers, body, (CONNECT_TIMEOUT, READ_TIMEOUT), **tracking)
                    if r.status_code == 200:
                        aiusage.openai(r.json(), getattr(r, 'headers', None)); heard(r)
                        if line: open_line(url, body, began, r.json())
                        ch = (r.json().get('choices') or [{}])[0]
                        said = said_text(ch.get('message') or {})
                        if cut_by_thinking(r.json()): _THINKS.add(thinking_key); raise _Empty('length')
                        if said.strip():
                            if adapt and not adapted and recovered and body.get('reasoning_effort') == 'low' and ch.get('finish_reason') == 'stop':
                                _LOW_UNTIL[thinking_key] = time.monotonic() + 6 * 3600
                            return said
                        raise _Empty(ch.get('finish_reason') or 'none given')
                    last = r
                    if r.status_code == 404: break                      # wrong surface -> next url
                    if r.status_code == 400 and images and _IMAGE_REFUSED.search(r.text): raise _ImageRefused(r.text[:300])
                    if r.status_code == 400 and 'max_completion_tokens' in r.text: continue
                    if fmt and refused_format(r): return None           # cannot carry this format -> ask with the next one
                    raise refused(t, r, url, model)
            return None

        # `want` is a JSON schema the answer MUST fit, and the strongest form is worth asking for:
        # a strict schema is obeyed even when the prose contract in the prompt says something
        # narrower (verified against gpt-5.4, TQ-0665). A route that cannot carry it may still take
        # json_object - valid JSON, any shape - and below that the prompt is all there is. Where an
        # endpoint refused a format is remembered, so every mail after the first asks only what it takes.
        fmts = [{'type': 'json_schema', 'json_schema': json_schema(want)}, {'type': 'json_object'}] if want else []
        where = (urls[0], model, json.dumps(want, sort_keys=True) if want else '')
        if thinking_key in _THINKS: max_tokens = max(max_tokens, room_of(t))
        def ask():
            try: return asked()
            except _ImageRefused:
                msgs[-1]['content'] = f'{user}\n\n({len(images)} attached image(s) could not be opened by this AI and were left out.)'
                return asked()
        def asked():
            for i, fmt in enumerate(fmts + [None]):
                if fmt and i < _FORMAT_FROM.get(where, 0): continue
                out = once(fmt)
                if out is not None:
                    if fmt or want: _FORMAT_FROM[where] = i
                    return out
            raise refused(t, last, urls[-1], model)
        # ...and an empty 'stop' is asked once more as it was: Gemini behind the HIPAA AI gateway now and then thinks and writes nothing
        # ...and a model that spends even ROOM thinking is asked once more told to think less, before anyone is asked to change its card: a
        # HIPAA AI quick model ran out of room on a one-shot job and the owner was told to pick another model (2026-11-20)
        spent, thin = 0, 'low' if adapted else ''
        recovered = False
        while True:
            try: return ask()
            except _Empty as e:
                spent += 1
                if tracking: tracking['reason'] = 'length' if str(e) == 'length' else 'empty'
                if adapted and thin:
                    _LOW_UNTIL.pop(thinking_key, None)
                    thin = ''
                    continue
                if str(e) == 'length' and max_tokens < room_of(t): max_tokens = room_of(t); continue
                if str(e) == 'length' and not adapted and not thin and ek not in _NO_EFFORT and str(effort or '').lower() not in ('low', 'minimal', 'none'):
                    recovered = thinking_key in _THINKS
                    thin = 'low'; continue
                if str(e) != 'length' and spent < 3: continue
                if str(e) == 'length':
                    raise OutOfRoom(ROOM_LINE.format(name=card_name(t), model=words(model) or 'model', room=room_of(t))) from None
                raise NoAnswer(f"The AI stopped before it answered: {card_name(t)}'s {words(model) or 'model'} sent back nothing (it stopped on '{e}') - "
                               "pick another model on its card") from None
    # THE MODEL'S OWN WEB SEARCH, through the gateway (the owner, 2026-11-09: "why can't the model itself do web search?"): LiteLLM's
    # web_search_options is Google Search grounding for a Gemini model and Anthropic's web search for a Claude one. Asked on a call of its
    # own - beside function tools it is ignored (Gemini called the other tool, Claude said it could not search; verified live 2026-11-09)
    def search(question, max_tokens=2000):
        # each provider's own search where it has one: OpenAI's and Azure's Responses `web_search` (what a plain question already used,
        # LOOKING THINGS UP below), Google Search grounding on Google's own Gemini API - the gateway's web_search_options otherwise
        if t in ('openai', 'azure_openai'):
            got = _responses_web(t, cfg, headers, model, SEARCH_ASK, question, None, max(max_tokens, 4000), effort if ek not in _NO_EFFORT else '')
            if (got or '').strip(): return got
        if g := _google_url(t, cfg, model): return _google_search(g, headers, question)
        if ek in _NO_SEARCH: raise RuntimeError('this card answered no search before')
        body = {'messages': [{'role': 'user', 'content': f'{SEARCH_ASK} {question}'}],
                # ...with room and told to think little: a gateway model given 2,000 tokens thought 3,000 and came back empty after 35 s; at low it
                # answers with sources in ~5 s (the HIPAA AI gateway, 2026-11-20)
                'max_tokens': max(max_tokens, ROOM), 'web_search_options': {'search_context_size': 'low'}, **({'model': model} if model else {}),
                **({'reasoning_effort': 'low'} if t in EFFORT_TAKERS and ek not in _NO_EFFORT else {})}
        tracking = {'gateway': aiusage.gateway_headers(headers, 'search')} if t == 'hipaa_ai' else {}
        r = post_retrying(urls[0], headers, body, (CONNECT_TIMEOUT, READ_TIMEOUT), **tracking)
        if budget_spent(r): raise BudgetSpent(BUDGET_LINE.format(name='HIPAA AI' if t == 'hipaa_ai' else t))
        if r.status_code != 200: _NO_SEARCH.add(ek); raise refused(t, r, urls[0], model)
        aiusage.openai(r.json(), getattr(r, 'headers', None))
        m = (r.json().get('choices') or [{}])[0].get('message') or {}
        cites = list(dict.fromkeys(str((a.get('url_citation') or a).get('url') or '') for a in m.get('annotations') or [] if isinstance(a, dict)))
        said = said_text(m).strip()
        if not said: _NO_SEARCH.add(ek); raise RuntimeError('the search came back empty')
        return said + ('\n\nSOURCES\n' + '\n'.join(c for c in cites if c) if any(cites) else '')
    # ...only where the card HAS a search of its own: a model asked with an option it ignores answers from memory as if it had looked
    # (groq, mistral, a local model); without one web_search goes to a connected search card and says when there is none
    if t in NATIVE_SEARCH: llm.search = search
    llm.takes_want = True
    llm.takes_web = t in ('openai', 'azure_openai')
    return llm


# LOOKING THINGS UP ON AN API BRAIN. Every provider here can search the web itself inside the one call - Anthropic's
# server tools, OpenAI's and Azure's Responses API web_search - and Taskuary used to ask none of them, so a general
# agent on an API key answered "research this vendor" from memory while the same agent on a CLI searched (the owner,
# 2026-09-30: "even plain api can look things up before answering"). Asked only where the job is research - the
# general agent - never for triage, which reads one message and would pay for a search on every mail. A provider,
# model or account that refuses the tool answers the same question without it: None here means "ask it plainly".
# WHAT IT LOOKED UP, for whoever is watching the call (general.send_prompt): an API brain's searches run inside the provider and
# came back as prose only, so its canvas showed nothing between the question and the answer while a CLI's showed every search
# (2026-10-21). The same tool_call/tool_result events a CLI emits, so both read the same.
_WATCH = contextvars.ContextVar('tq_llm_watch', default=None)


@contextmanager
def watching(trace):
    tok = _WATCH.set(trace)
    try: yield
    finally: _WATCH.reset(tok)


def _saw(kind, name, detail):
    t = _WATCH.get()
    if not t: return
    try: t(kind, name, detail)
    except Exception: pass                      # a watcher that fails never fails the answer


SEARCH_ASK = 'Search the web and answer, naming each source with its address:'
# the cards whose model searches the web itself (llm.search): the Responses API's web_search, Google Search grounding, Anthropic's server
# tool, LiteLLM's web_search_options on a gateway (HIPAA AI, OpenRouter), and Perplexity, whose every answer is a search
NATIVE_SEARCH = ('openai', 'azure_openai', 'hipaa_ai', 'openrouter', 'perplexity', 'gemini', 'vertex_ai')


def _args(a) -> dict:
    if isinstance(a, dict): return a
    try: return json.loads(a or '{}') or {}
    except ValueError: return {}


def _google_url(t, cfg, model) -> str:
    """Google's own generateContent for a Gemini model on Google's API - where Google Search grounding lives; the OpenAI-compatible surface
    has no search. '' for a card that reaches Gemini some other way (a gateway in front of it keeps web_search_options)."""
    if t == 'gemini' and not (cfg.get('base_url') or '').strip():
        return f"https://generativelanguage.googleapis.com/v1beta/models/{(model or '').removeprefix('models/')}:generateContent"
    if t == 'vertex_ai' and model.startswith('google/'):
        loc = (cfg.get('location') or 'global').strip()
        host = 'aiplatform.googleapis.com' if loc == 'global' else f'{loc}-aiplatform.googleapis.com'
        return f"https://{host}/v1/projects/{cfg['project'].strip()}/locations/{loc}/publishers/{model.replace('/', '/models/', 1)}:generateContent"
    return ''


def _google_search(url, headers, question) -> str:
    h = {'x-goog-api-key': headers.get('x-goog-api-key') or headers.get('Authorization', '').removeprefix('Bearer ')}
    body = {'contents': [{'role': 'user', 'parts': [{'text': f'{SEARCH_ASK} {question}'}]}], 'tools': [{'google_search': {}}]}
    r = post_retrying(url, h, body, (CONNECT_TIMEOUT, READ_TIMEOUT))
    if r.status_code != 200: raise RuntimeError(f'google search error {r.status_code}: {r.text[:300]}')
    c = (r.json().get('candidates') or [{}])[0]
    said = ''.join(p.get('text') or '' for p in (c.get('content') or {}).get('parts') or []).strip()
    cites = list(dict.fromkeys(str((g.get('web') or {}).get('uri') or '') for g in (c.get('groundingMetadata') or {}).get('groundingChunks') or []))
    if not said: raise RuntimeError('the search came back empty')
    return said + ('\n\nSOURCES\n' + '\n'.join(x for x in cites if x) if any(cites) else '')


ANTHROPIC_WEB = ([{'type': 'web_search_20260209', 'name': 'web_search', 'max_uses': 5},
                  {'type': 'web_fetch_20260209', 'name': 'web_fetch', 'max_uses': 5}],
                 [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': 5},      # models before 4.6
                  {'type': 'web_fetch_20250910', 'name': 'web_fetch', 'max_uses': 5}])


def _anthropic_web(create, model, system, content, max_tokens):
    "`create` is make_llm's ask (it carries the effort), or a client, whose messages.create is asked plainly."
    import anthropic
    if hasattr(create, 'messages'): create = create.messages.create
    for tools in ANTHROPIC_WEB:
        msgs = [{'role': 'user', 'content': content}]
        try:
            for _ in range(5):          # a long search pauses the turn; it is continued, not restarted
                r = create(model=model, max_tokens=max_tokens, system=system, messages=msgs, tools=tools)
                if r.stop_reason != 'pause_turn': break
                msgs = msgs + [{'role': 'assistant', 'content': r.content}]
        except anthropic.BadRequestError as e:
            _log_web('anthropic', e); continue
        if r.stop_reason == 'refusal': raise RuntimeError('model refused the request')
        for m in msgs[1:] + [{'content': r.content}]: _saw_anthropic(m['content'])      # a paused turn's searches, then the last
        return '\n\n'.join(b.text for b in r.content if b.type == 'text').strip()
    return None


def _saw_anthropic(blocks):
    """Each search or page the provider's server tools ran inside the call, as a step on the canvas (watching)."""
    for b in blocks or []:
        typ = getattr(b, 'type', '')
        if typ == 'server_tool_use':
            _saw('tool_call', getattr(b, 'name', '') or 'tool', {'tool_call_id': getattr(b, 'id', ''), 'args': dict(getattr(b, 'input', None) or {})})
        elif typ.endswith('_tool_result'):
            got = getattr(b, 'content', None)
            failed = 'error' in str(getattr(got, 'type', '') or (got.get('type') if isinstance(got, dict) else ''))
            _saw('tool_result', getattr(b, 'tool_use_id', ''), {'result': f'{len(got)} results' if isinstance(got, list) else '', 'is_error': failed})


def _responses_web(t, cfg, headers, model, system, user, images, max_tokens, effort=''):
    url = f"{(cfg.get('endpoint') or '').rstrip('/')}/openai/v1/responses" if t == 'azure_openai' else 'https://api.openai.com/v1/responses'
    content = [{'type': 'input_image', 'image_url': f'data:{ct};base64,{b64}'} for ct, b64 in (images or [])] + [{'type': 'input_text', 'text': user}]
    body = {'model': model, 'instructions': system, 'input': [{'role': 'user', 'content': content}],
            'tools': [{'type': 'web_search'}], 'max_output_tokens': max_tokens, **({'reasoning': {'effort': effort}} if effort else {})}
    try:
        r = post_retrying(url, headers, body, 180)
        if r.status_code == 400 and body.pop('reasoning', None) and _EFFORT_REFUSED.search(r.text or ''):
            _no_effort((t, url, model), r.text); r = post_retrying(url, headers, body, 180)
    except requests.RequestException as e: _log_web(t, e); return None
    if r.status_code != 200: _log_web(t, f'{r.status_code} {r.text[:200]}'); return None
    out = r.json(); aiusage.openai(out, getattr(r, 'headers', None))
    for o in out.get('output') or []:
        if o.get('type') != 'web_search_call': continue
        act = o.get('action') or {}
        name, args = (('web_search', {'query': act.get('query') or ''}) if act.get('type', 'search') == 'search'
                      else ('web_fetch', {'url': act.get('url') or ''}))
        _saw('tool_call', name, {'tool_call_id': o.get('id') or name, 'args': args})
        _saw('tool_result', o.get('id') or name, {'result': o.get('status') or '', 'is_error': o.get('status') == 'failed'})
    return out.get('output_text') or '\n\n'.join(c.get('text', '') for o in out.get('output') or [] if o.get('type') == 'message'
                                                  for c in o.get('content') or [] if c.get('type') == 'output_text').strip()


def _log_web(t, why):
    from loguru import logger
    logger.info(f'{t}: web search not available on this brain, answering without it - {str(why)[:200]}')


def test_ai(store, cid: int) -> str:
    """Real round trip through the configured model; returns a detail string or raises."""
    c = store.get_connector(cid, with_secret=True)
    # the organisation's gateway says first whether its address and the code are right, in words a person can act on
    if c['Type'] == 'hipaa_ai' and (why := gateway_problem(json.loads(c.get('ConfigJson') or '{}'), c.get('Secret') or '')):
        raise RuntimeError(why)
    # ...and it works once ONE of its models answers (walk 36: a strong model slower than its read timeout failed the whole connect while the
    # quick one had answered in a second) - each asked once, at once (firstrun.first_answer)
    from . import firstrun
    conf = json.loads(c.get('ConfigJson') or '{}')
    # ...ITS CODE'S OWN MODELS, KEPT ON THE CARD: every blank pick runs one its gateway serves this code (level_default)
    if c['Type'] == 'hipaa_ai' and (got := list_models('hipaa_ai', conf, c.get('Secret') or '')) and got != served(conf):
        store.merge_connector_config(cid, {'served': got}); conf = {**conf, 'served': got}
    try: firstrun.first_answer(c, conf, (OPENAI_COMPATIBLE.get(c['Type']) or ('', ''))[1])
    except Exception as e:
        if c['Type'] == 'hipaa_ai' and (m := re.search(r"model '([^']+)' is not available for this API key", str(e))):
            raise RuntimeError(GATEWAY_MODEL_REFUSED.format(model=m.group(1))) from e
        raise
    return 'The AI answered - it is ready to use.'

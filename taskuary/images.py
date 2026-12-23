"""Image models as a connector card: a prompt in, a picture out, filed on the task.

Same shape of problem as voice.py - several vendors, one thing wanted, and the owner picking
whichever they already pay for - so it is built the same way: a types tuple, labels, one table
per wire shape, and `pick()` taking the first active card that can actually run.

Eight cards on FIVE wire shapes, which is the whole design. Four of them speak OpenAI's
/v1/images/generations and share one function; Replicate reaches the long tail - FLUX, SDXL,
Ideogram, hundreds more - through a single async poll rather than eight hand-written vendors.
Adding a card that speaks one of these shapes is a row in a table, not a new code path.

The picture is fetched, never handed back as a link: a DALL-E-style answer points at a signed URL
that expires within the hour, and the owner wants the image on the task, not a dead link.
"""
import base64, json, time
import requests
from loguru import logger
from . import words

IMAGE_TYPES = ('openai_image', 'azure_openai_image', 'xai_image', 'image_server',
               'gemini_image', 'stability_image', 'openrouter_image', 'replicate_image', 'runway_image')
NEEDS_KEY = set(IMAGE_TYPES) - {'image_server'}
LABELS = {'openai_image': 'OpenAI images (gpt-image-1)', 'azure_openai_image': 'Azure OpenAI images',
          'xai_image': 'xAI Grok images', 'image_server': 'Any OpenAI-compatible image server',
          'gemini_image': 'Google Gemini images', 'stability_image': 'Stability AI',
          'openrouter_image': 'OpenRouter images', 'replicate_image': 'Replicate (FLUX, SDXL, and more)', 'runway_image': 'Runway (Gen-4 images)'}
# the OpenAI-compatible four: (base url, default model). azure builds its own URL from the card.
COMPAT = {'openai_image': ('https://api.openai.com/v1', 'gpt-image-1'),
          'xai_image': ('https://api.x.ai/v1', 'grok-2-image'),
          'image_server': ('http://127.0.0.1:7860/v1', 'stable-diffusion-xl'),
          'azure_openai_image': ('', 'gpt-image-1')}
SHAPES = {**{t: 'openai' for t in COMPAT}, 'gemini_image': 'gemini', 'stability_image': 'stability',
          'openrouter_image': 'openrouter', 'replicate_image': 'replicate', 'runway_image': 'runway'}
DEFAULT_MODEL = {'gemini_image': 'gemini-3-flash-image', 'stability_image': 'core',
                 'openrouter_image': 'google/gemini-3-flash-image', 'replicate_image': 'black-forest-labs/flux-schnell', 'runway_image': 'gen4_image'}
NO_CONNECTOR = (f"no image model is set up - add one under {words.name('images')} "
                '(OpenAI, Azure, Gemini, Stability, OpenRouter, Replicate, Runway, xAI, or any '
                'OpenAI-compatible server running on this machine)')
SIZES = ('1024x1024', '1024x1536', '1536x1024')
POLL_S, POLL_EVERY = 180, 2          # replicate and friends: how long to wait, how often to ask
MAX_PROMPT = 4000


def shape_of(t) -> str: return SHAPES.get(t, '')
def _cfg(c) -> dict: return json.loads(c.get('ConfigJson') or '{}')


def pick(store):
    """The first active image card that can actually run - a key where one is needed - else an AI card that can draw (_drawing_ai)."""
    cs = store.list_connectors()
    for c in cs:
        if c['Type'] in IMAGE_TYPES and c['Active'] and (c['HasSecret'] or c['Type'] not in NEEDS_KEY):
            return store.get_connector(c['ConnectorId'], with_secret=True)
    return _drawing_ai(store, cs)


# AN AI CARD WHOSE MODELS INCLUDE AN IMAGE MODEL DRAWS (the owner, 2026-11-25: on an install with only an access-code gateway, a picture asked
# for ended "no image-generation service is connected - paste this prompt into another app", while his gateway served one): any OpenAI-compatible
# AI card whose own model list gives a model the image-generation mode (llm.connector_models, the list Settings and the chooser read) is drawn
# through as an OpenAI-compatible image server, on its own address and key - by the mode its endpoint states, never a model's name or a provider
def _drawing_ai(store, cs):
    from . import llm
    for c in cs:
        if c['Type'] not in llm.OPENAI_COMPATIBLE or not (c['Active'] and c['HasSecret']): continue
        if not (ms := (llm.connector_models(store, c['ConnectorId']) or {}).get('images')): continue
        full = store.get_connector(c['ConnectorId'], with_secret=True)
        try: base = llm.compat_base(full['Type'], _cfg(full))
        except ValueError: continue
        label = f"{full.get('Name') or full['Type']} · {ms[0]}"
        return {**full, 'Type': 'image_server', 'Label': label, 'ConfigJson': json.dumps({
            'base_url': base, 'model': ms[0], 'label': label, 'gateway': full['Type'] == 'hipaa_ai'})}
    return None


def label_of(c) -> str: return c.get('Label') or LABELS.get(c['Type'], c['Type'])


def ready(store) -> dict:
    c = pick(store)
    return {'ready': bool(c), 'provider': c['Type'] if c else None, 'label': label_of(c) if c else None}


def generate(store, prompt: str, size: str = '1024x1024', c: dict = None) -> dict:
    """Prompt in, {data, mime, provider, model} out. Raises RuntimeError with something the owner
    can act on - never an empty image, which reads downstream as a picture nobody can see."""
    from .redact import scrub
    prompt = scrub(str(prompt or '').strip())[:MAX_PROMPT]
    if not prompt: raise RuntimeError('nothing to draw - an image needs a prompt')
    c = c or pick(store)
    if not c: raise RuntimeError(NO_CONNECTOR)
    t, cfg, key = c['Type'], _cfg(c), c.get('Secret') or ''
    if t in NEEDS_KEY and not key: raise RuntimeError(f'{label_of(c)}: no API key saved')
    size = size if size in SIZES else '1024x1024'
    shape = shape_of(t)
    if not shape: raise RuntimeError(f'unknown image connector type {t!r}')
    data, mime, model = globals()[f'_{shape}'](t, cfg, key, prompt, size)
    if not data: raise RuntimeError(f'{label_of(c)} returned no image')
    return {'data': data, 'mime': mime or 'image/png', 'provider': t, 'label': label_of(c), 'model': model, 'prompt': prompt}


def _fail(r, who):
    hint = (' - the key was refused' if r.status_code in (401, 403) else
            ' - unknown model?' if r.status_code == 404 else
            ' - the vendor is rate limiting' if r.status_code == 429 else '')
    raise RuntimeError(f'{who} {r.status_code}{hint}: {str(r.text)[:200]}')


def _bytes_from(item) -> tuple:
    """A vendor hands back base64 or a URL. Both end as bytes here."""
    if isinstance(item, str) and item.startswith('data:'):
        head, _, b64 = item.partition(',')
        return base64.b64decode(b64), head[5:].split(';')[0] or 'image/png'
    if isinstance(item, str) and item.startswith('http'):
        r = requests.get(item, timeout=120)
        if r.status_code >= 300: _fail(r, 'fetching the generated image')
        return r.content, 'image/png'
    if isinstance(item, str) and item:
        return base64.b64decode(item), 'image/png'
    return b'', ''


# ── the shapes ──────────────────────────────────────────────────────────────────────────────
def _openai(t, cfg, key, prompt, size):
    """OpenAI /v1/images/generations, and the three cards that speak it. Azure is the same BODY
    with its own URL and an api-key header instead of a bearer token."""
    model = cfg.get('model') or COMPAT[t][1]
    body = {'model': model, 'prompt': prompt, 'n': 1, 'size': size}
    if t == 'azure_openai_image':
        endpoint = str(cfg.get('endpoint') or '').rstrip('/')
        if not endpoint: raise RuntimeError('Azure OpenAI images: no endpoint saved (https://<name>.openai.azure.com)')
        deployment = cfg.get('deployment') or model
        url = f"{endpoint}/openai/deployments/{deployment}/images/generations?api-version={cfg.get('api_version') or '2025-04-01-preview'}"
        headers = {'api-key': key}
        body.pop('model', None)                      # the deployment IS the model on Azure
    else:
        base = (cfg.get('base_url') or COMPAT[t][0]).rstrip('/')
        url, headers = f'{base}/images/generations', ({'Authorization': f'Bearer {key}'} if key else {})
        if t == 'image_server' and cfg.get('gateway'):
            from .aiusage import gateway_headers
            headers = gateway_headers(headers, 'image')()
    r = requests.post(url, headers=headers, json=body, timeout=300)
    if r.status_code >= 300: _fail(r, cfg.get('label') or LABELS.get(t, t))
    items = (r.json() or {}).get('data') or []
    if not items: return b'', '', model
    first = items[0]
    data, mime = _bytes_from(first.get('b64_json') or first.get('url') or '')
    return data, mime, model


def _gemini(t, cfg, key, prompt, size):
    model = cfg.get('model') or DEFAULT_MODEL[t]
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    r = requests.post(url, headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                      json={'contents': [{'parts': [{'text': prompt}]}]}, timeout=300)
    if r.status_code >= 300: _fail(r, LABELS[t])
    for cand in (r.json() or {}).get('candidates') or []:
        for part in ((cand.get('content') or {}).get('parts') or []):
            inline = part.get('inlineData') or part.get('inline_data') or {}
            if inline.get('data'):
                return base64.b64decode(inline['data']), inline.get('mimeType') or 'image/png', model
    return b'', '', model


def _stability(t, cfg, key, prompt, size):
    model = cfg.get('model') or DEFAULT_MODEL[t]
    w, h = size.split('x')
    r = requests.post(f'https://api.stability.ai/v2beta/stable-image/generate/{model}',
                      headers={'Authorization': f'Bearer {key}', 'Accept': 'application/json'},
                      files={'none': ''},          # the API insists on multipart, even with no image in
                      data={'prompt': prompt, 'output_format': 'png',
                            'aspect_ratio': '1:1' if w == h else ('2:3' if int(w) < int(h) else '3:2')},
                      timeout=300)
    if r.status_code >= 300: _fail(r, LABELS[t])
    return base64.b64decode((r.json() or {}).get('image') or '' or ''), 'image/png', model


def _openrouter(t, cfg, key, prompt, size):
    """OpenRouter returns images on a CHAT answer rather than an images endpoint."""
    model = cfg.get('model') or DEFAULT_MODEL[t]
    r = requests.post('https://openrouter.ai/api/v1/chat/completions',
                      headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                      json={'model': model, 'messages': [{'role': 'user', 'content': prompt}],
                            'modalities': ['image', 'text']}, timeout=300)
    if r.status_code >= 300: _fail(r, LABELS[t])
    for ch in (r.json() or {}).get('choices') or []:
        for img in ((ch.get('message') or {}).get('images') or []):
            url = (img.get('image_url') or {}).get('url') or ''
            if url:
                data, mime = _bytes_from(url)
                return data, mime, model
    return b'', '', model


def _replicate(t, cfg, key, prompt, size):
    """Start a prediction, then wait for it. This one path is how FLUX, SDXL, Ideogram, Recraft
    and the rest arrive without a card each."""
    model = cfg.get('model') or DEFAULT_MODEL[t]
    headers = {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}
    w, h = size.split('x')
    r = requests.post(f'https://api.replicate.com/v1/models/{model}/predictions', headers=headers,
                      json={'input': {'prompt': prompt, 'aspect_ratio': '1:1' if w == h else ('2:3' if int(w) < int(h) else '3:2')}},
                      timeout=120)
    if r.status_code >= 300: _fail(r, LABELS[t])
    job = r.json() or {}
    poll = (job.get('urls') or {}).get('get') or f"https://api.replicate.com/v1/predictions/{job.get('id')}"
    deadline = time.time() + POLL_S
    while job.get('status') in ('starting', 'processing') and time.time() < deadline:
        time.sleep(POLL_EVERY)
        g = requests.get(poll, headers=headers, timeout=60)
        if g.status_code >= 300: _fail(g, LABELS[t])
        job = g.json() or {}
    if job.get('status') == 'failed':
        raise RuntimeError(f"{LABELS[t]}: {job.get('error') or 'the model refused the prompt'}")
    if job.get('status') != 'succeeded':
        raise RuntimeError(f'{LABELS[t]}: the image was still not ready after {POLL_S}s')
    out = job.get('output')
    first = out[0] if isinstance(out, list) and out else out
    data, mime = _bytes_from(first if isinstance(first, str) else '')
    return data, mime, model


RUNWAY, RUNWAY_VERSION = 'https://api.dev.runwayml.com/v1', '2024-11-06'
RUNWAY_RATIO = {'1024x1024': '1024:1024', '1024x1536': '1080:1440', '1536x1024': '1440:1080'}


def _runway(t, cfg, key, prompt, size):
    """Runway runs every generation as a task: start it, then ask until it has an output URL (docs.dev.runwayml.com)."""
    model = cfg.get('model') or DEFAULT_MODEL[t]
    headers = {'Authorization': f'Bearer {key}', 'X-Runway-Version': RUNWAY_VERSION, 'Content-Type': 'application/json'}
    r = requests.post(f'{RUNWAY}/text_to_image', headers=headers,
                      json={'model': model, 'promptText': prompt[:1000], 'ratio': RUNWAY_RATIO[size]}, timeout=120)
    if r.status_code >= 300: _fail(r, LABELS[t])
    tid, job, deadline = (r.json() or {}).get('id'), {}, time.time() + POLL_S
    if not tid: raise RuntimeError(f'{LABELS[t]}: no task came back')
    while job.get('status') not in ('SUCCEEDED', 'FAILED', 'CANCELLED') and time.time() < deadline:
        time.sleep(POLL_EVERY)
        g = requests.get(f'{RUNWAY}/tasks/{tid}', headers=headers, timeout=60)
        if g.status_code >= 300: _fail(g, LABELS[t])
        job = g.json() or {}
    if job.get('status') in ('FAILED', 'CANCELLED'):
        raise RuntimeError(f"{LABELS[t]}: {job.get('failure') or 'the model refused the prompt'}")
    if job.get('status') != 'SUCCEEDED':
        raise RuntimeError(f'{LABELS[t]}: the image was still not ready after {POLL_S}s')
    out = job.get('output') or []
    data, mime = _bytes_from(out[0] if out and isinstance(out[0], str) else '')
    return data, mime, model


# ── the card's Test button, and the tool agents call ────────────────────────────────────────
def test(store, c) -> str:
    """Generate the smallest thing that proves the key works, and keep nothing."""
    out = generate(store, 'a single small grey square on a white background', c=c)
    return f"{out['label']} drew a {len(out['data']):,}-byte image with {out['model']}"


def run_image_generate(store, args: dict, message_id: int = None, task_id: int = None, **_) -> dict:
    """The tool. Draws the picture and FILES it as an attachment on the message, which is what
    puts it in front of the owner - the timeline already shows images inline (artifacts.py).
    Returning bytes to an agent instead would leave the owner with nothing to look at."""
    from . import artifacts
    mid, tid = message_id or (args or {}).get('message_id'), task_id or (args or {}).get('task_id')
    # NOWHERE TO LAND IS REFUSED BEFORE ANYTHING IS DRAWN: with no message it drew, said how many bytes, and kept nothing - "image created",
    # and the owner never saw it (TQ-1251)
    if not (mid or tid): raise RuntimeError('a picture needs a task to land on - pass task_id; nothing was drawn')
    out = generate(store, (args or {}).get('prompt'), size=(args or {}).get('size') or '1024x1024')
    ext = {'image/jpeg': 'jpg', 'image/webp': 'webp'}.get(out['mime'], 'png')
    name = f"image-{int(time.time())}.{ext}"
    if tid and not mid:
        # ...an agent's picture lands in its task's outputs, the folder the task page offers to open and download (outputs.folder)
        from . import outputs
        d = outputs.folder(int(tid)); d.mkdir(parents=True, exist_ok=True)
        # ...EACH PICTURE ITS OWN FILE (the re-walk, 2026-11-25: two pictures drawn in one second - one for each post - took one name, and the
        # second was written over the first): a stamp is a whole second, so one taken already is counted on from
        name = next(n for n in (f"{name[:-len(ext) - 1]}{f'-{i + 1}' if i else ''}.{ext}" for i in range(1000)) if not (d / n).exists())
        (d / name).write_bytes(out['data'])
        logger.info(f"images: {out['provider']} drew {len(out['data']):,} bytes into task {tid}'s outputs")
        return {'file': str(d / name), 'name': name, 'provider': out['provider'], 'label': out['label'], 'model': out['model'],
                'bytes': len(out['data']), 'prompt': out['prompt']}
    path = artifacts.attachment_dir(int(mid)) / name
    path.write_bytes(out['data'])
    aid = store.add_attachment({'MessageId': int(mid), 'Name': name, 'ContentType': out['mime'],
                                'Size': len(out['data']), 'Inline': 1, 'Path': str(path)})
    logger.info(f"images: {out['provider']} drew {len(out['data']):,} bytes for message {mid}")
    return {'attachment_id': aid, 'name': name, 'provider': out['provider'], 'label': out['label'], 'model': out['model'],
            'bytes': len(out['data']), 'prompt': out['prompt']}


def run_image_tool(cfg: dict) -> tuple:
    """{"prompt": "...", "size": "1024x1024", "task_id": N} - draws a picture with the owner's image card and files it where they see it: in the
    task's outputs (task_id), or on a message (message_id). As the tools endpoint calls it (reports.REGISTRY): it was handed run_image_generate,
    which takes the store first, so every agent's call failed on a missing argument and no picture was ever drawn (TQ-1251)."""
    out = run_image_generate(cfg['store'], cfg, message_id=cfg.get('message_id'), task_id=cfg.get('task_id'))
    where = f"TQ-{int(cfg['task_id']):04d}'s outputs" if out.get('file') else f"message {cfg.get('message_id')}"
    return f"drew {out['name']} with {out['label']} into {where}", json.dumps(out)

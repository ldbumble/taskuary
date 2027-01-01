"""LIVE VOICE: he talks to MetaChat's coordinator and it talks back. There is one coordinator (metachat.py, metawalk.py): the live model here is its ears and its mouth,
with one tool and none of its rules, memory or tools. WHAT GOES TO IT IS WHAT HE SAID, as the provider wrote it down - never the live model's account of it, as his words
can press a card (locked rule 2) - through metachat.turn, as a typed line does, whether the model called its tool or not. What it says and brings up is read off the same
conversation the page reads, whoever asked, and said as it is written.

One websocket to the page (PCM16 at 24 kHz both ways, as binary), one to the provider, whose key never leaves this process. Every provider is spoken to through one shape,
OpenAI Realtime's events (Realtime): another is a class that turns its own frames into those, and a compatible server is an address."""
import asyncio, base64, collections, contextlib, ipaddress, json, re, time
from urllib.parse import quote, urlsplit, urlunsplit

from loguru import logger

RATE = 24000
CHOSEN, MODEL = 'live_voice_ai', 'live_voice_model'          # connector:<id>, or server:<address>; blank is none - talking costs by the minute, so none is ever picked for him
TOOL = {'name': 'assistant', 'description': "Hands what the owner just said to their assistant, word for word. Its answer is given to you to say aloud as it comes.", 'parameters': {'type': 'object', 'properties': {}}}
HAS_IT = 'The assistant has it and is on it. Tell them so in a few words; its answer comes next.'
SAY = 'Say this aloud to them exactly as it is written, and nothing else:\n\n'


class Trouble(Exception):
    "Why there is no voice, in one line, with the way on: (its words, where it leads)."
    def __init__(self, line: str, label: str = '', href: str = ''): super().__init__(line); self.fix = {'label': label, 'href': href} if href else None


class Realtime:
    "OpenAI Realtime, and whatever speaks as it does. https://developers.openai.com/api/docs/guides/realtime-conversations.md"
    label, model, turns = 'OpenAI Realtime', 'gpt-realtime-2.1', 'semantic_vad'          # .../docs/models/gpt-realtime-2.1.md
    hears = {'model': 'gpt-transcribe'}          # .../docs/models/gpt-transcribe.md: his words, written down beside the voice model
    greets, card = None, ()          # ...the type of frame that comes before ours may; and where its key is
    def __init__(self, cfg: dict, key: str, model: str, terms: list):
        self.cfg, self.key, self.terms = cfg, key, terms; self.model = model or self.model
    def url(self) -> str: return f'wss://api.openai.com/v1/realtime?model={quote(self.model)}'
    def headers(self) -> dict: return {'Authorization': f'Bearer {self.key}'} if self.key else {}
    def setup(self, how: str) -> dict:
        pcm = {'type': 'audio/pcm', 'rate': RATE}
        # ...`required`: every thing he says goes to the coordinator, and only what it says is answered (say, has: none)
        return {'type': 'session.update', 'session': {'type': 'realtime', 'output_modalities': ['audio'], 'instructions': how, 'tools': [{'type': 'function', **TOOL}], 'tool_choice': 'required',
                'audio': {'input': {'format': pcm, 'turn_detection': {'type': self.turns}, 'transcription': {**self.hears, **({'keywords': self.terms} if self.hears and self.terms else {})}}, 'output': {'format': pcm}}}}
    def ready(self, m) -> bool: return m.get('type') == 'session.updated'
    def refuses(self, m) -> str: return str((m.get('error') or {}).get('message') or 'it gave no reason') if m.get('type') == 'error' else ''
    def resumes(self) -> bool: return False          # ...does the next connection go on with this one's conversation
    def audio(self, pcm: bytes): return {'type': 'input_audio_buffer.append', 'audio': base64.b64encode(pcm).decode()}
    def say(self, text: str) -> list: return [{'type': 'response.create', 'response': {'instructions': SAY + text, 'tool_choice': 'none'}}]
    def has(self, calls) -> list:
        "Its call is answered at once: what comes of it is said as it comes, and it may say it is on it."
        return [*({'type': 'conversation.item.create', 'item': {'type': 'function_call_output', 'call_id': c, 'output': HAS_IT}} for c, _ in calls), {'type': 'response.create', 'response': {'instructions': HAS_IT, 'tool_choice': 'none'}}]
    def cut(self, item: str, ms: int) -> list: return [{'type': 'conversation.item.truncate', 'item_id': item, 'content_index': 0, 'audio_end_ms': ms}]
    def events(self, m) -> list: return [m]


class Server(Realtime):
    """A server of his own that speaks those events, by its address alone: Hugging Face speech-to-speech is ws://127.0.0.1:8765/v1/realtime.
    https://github.com/huggingface/speech-to-speech/blob/main/src/speech_to_speech/api/openai_realtime/README.md"""
    label, model, turns, hears = 'Your own voice server', '', 'server_vad', {}
    def url(self) -> str: return self.cfg['address'] + (f'?model={quote(self.model)}' if self.model else '')


class Gemini(Realtime):
    "Google Gemini Live. https://aistudio.google.com/api-reference/live - its asynchronous calls: https://aistudio.google.com/docs/live-api/tools"
    label, model = 'Google Gemini Live', 'gemini-live-1'          # https://aistudio.google.com/docs/models/gemini-live-1
    def __init__(self, *a): super().__init__(*a); self.n, self.heard, self.speaks, self.handle = 0, '', False, ''
    def url(self) -> str: return 'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent'
    def headers(self) -> dict: return {'x-goog-api-key': self.key}
    def named(self) -> str: return f'models/{self.model}'
    def setup(self, how: str) -> dict:
        self.heard, self.speaks = '', False
        return {'setup': {'model': self.named(), 'generationConfig': {'responseModalities': ['AUDIO']}, 'systemInstruction': {'parts': [{'text': how}]}, 'tools': [{'functionDeclarations': [TOOL]}],
                          'inputAudioTranscription': self.words(), 'outputAudioTranscription': {}, 'contextWindowCompression': {'slidingWindow': {}}, 'sessionResumption': {'handle': self.handle} if self.handle else {}}}
    def words(self) -> dict: return {'customVocabulary': self.terms} if self.terms else {}
    def ready(self, m) -> bool: return 'setupComplete' in m
    def refuses(self, m) -> str: return ''          # ...it closes the connection, with why
    def resumes(self) -> bool: return bool(self.handle)          # ...a connection lasts about ten minutes, and a conversation goes on
    def audio(self, pcm: bytes): return {'realtimeInput': {'audio': {'data': base64.b64encode(pcm).decode(), 'mimeType': f'audio/pcm;rate={RATE}'}}}
    def say(self, text: str) -> list: return [{'clientContent': {'turns': [{'role': 'user', 'parts': [{'text': SAY + text}]}], 'turnComplete': True}}]
    def has(self, calls) -> list: return [{'toolResponse': {'functionResponses': [{'id': c, 'name': name, 'response': {'result': HAS_IT}} for c, name in calls]}}]
    def cut(self, item: str, ms: int) -> list: return []          # ...it keeps what it sent, and cuts it itself
    def events(self, m) -> list:
        out, c = [], m.get('serverContent') or {}
        if (m.get('sessionResumptionUpdate') or {}).get('resumable'): self.handle = m['sessionResumptionUpdate'].get('newHandle') or self.handle
        if c.get('interrupted') or (m.get('voiceActivity') or {}).get('type') == 'ACTIVITY_START': out.append({'type': 'input_audio_buffer.speech_started'})
        if c.get('interrupted') and self.speaks: self.speaks = False; out.append({'type': 'response.done'})
        if (m.get('voiceActivity') or {}).get('type') == 'ACTIVITY_END': out.append({'type': 'input_audio_buffer.speech_stopped'})
        # ...his words come in pieces with no last one: each says the whole so far, under the one name until the model speaks
        if t := (c.get('inputTranscription') or {}).get('text'): self.heard += t; out.append({'type': 'input_audio_buffer.speech_stopped'}); out.append({'type': 'conversation.item.input_audio_transcription.completed', 'item_id': f'g{self.n}', 'transcript': self.heard})
        if t := (c.get('outputTranscription') or {}).get('text'): out.append({'type': 'response.output_audio_transcript.done', 'transcript': t})
        for p in (c.get('modelTurn') or {}).get('parts') or ():
            if (d := p.get('inlineData') or {}).get('data'): out += self._speaks(); out.append({'type': 'response.output_audio.delta', 'delta': d['data']})
        if calls := (m.get('toolCall') or {}).get('functionCalls'):
            out += [{'type': 'response.function_call_arguments.done', 'call_id': f.get('id'), 'name': f.get('name')} for f in calls]; self.speaks = True
        if calls or (c.get('turnComplete') and self.speaks): self.speaks = False; out.append({'type': 'response.done'})
        return out
    def _speaks(self) -> list:
        if self.heard: self.n += 1; self.heard = ''
        was, self.speaks = self.speaks, True; return [] if was else [{'type': 'input_audio_buffer.speech_stopped'}]          # ...it answers, so he is done


class Vertex(Gemini):
    "...the same under his own Google Cloud project. https://docs.cloud.google.com/gemini/platform/models/live-api/start-manage-session"
    label, model = 'Google Gemini Live on Vertex AI', 'gemini-3.8-live'          # https://docs.cloud.google.com/gemini/platform/models/live-api
    def where(self) -> str: return at if (at := str(self.cfg.get('location') or '').strip()) and at != 'global' else 'us-central1'          # ...its live address is a region's
    def url(self) -> str: return f'wss://{self.where()}-aiplatform.googleapis.com/ws/google.cloud.aiplatform.v1.LlmBidiService/BidiGenerateContent'
    def named(self) -> str: return f"projects/{self.cfg['project'].strip()}/locations/{self.where()}/publishers/google/models/{self.model.removeprefix('google/')}"
    def words(self) -> dict: return {}
    def headers(self) -> dict:
        # ...its page signs in with an OAuth token, which a service account's key file is swapped for. The API key the card has rides as on the card's own calls
        # (llm), and as Google's SDK sends one here: https://github.com/googleapis/python-genai/blob/main/google/genai/live.py
        if not self.key.lstrip().startswith('{'): return super().headers()
        from . import deps
        deps.need('google.auth', 'Google Cloud')
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        c = service_account.Credentials.from_service_account_info(json.loads(self.key), scopes=['https://www.googleapis.com/auth/cloud-platform']); c.refresh(Request())
        return {'Authorization': f'Bearer {c.token}'}


class Deepgram(Realtime):
    """Deepgram Voice Agent: it says what it is handed word for word. https://developers.deepgram.com/docs/configure-voice-agent.md and .../docs/voice-agent-message-flow.md;
    what comes of a call is said by InjectAgentMessage, `queue`: .../docs/voice-agent-inject-agent-message.md"""
    label, model, greets = 'Deepgram Voice Agent', 'gpt-6-luna', 'Welcome'          # ...the model that listens for it: https://developers.deepgram.com/docs/voice-agent-llm-models.md
    def __init__(self, *a): super().__init__(*a); self.n, self.speaks = 0, False
    def url(self) -> str: return 'wss://agent.deepgram.com/v1/agent/converse'
    def headers(self) -> dict: return {'Authorization': f'Token {self.key}'}
    def setup(self, how: str) -> dict:
        pcm = {'encoding': 'linear16', 'sample_rate': RATE}
        # ...`defer_until_eot`: he has finished the sentence before it is handed on. `mip_opt_out`: what he says trains nobody's model
        return {'type': 'Settings', 'mip_opt_out': True, 'audio': {'input': pcm, 'output': {**pcm, 'container': 'none'}}, 'agent': {
            'listen': {'provider': {'type': 'deepgram', 'model': 'flux-general-en', 'version': 'v2', **({'keyterms': self.terms} if self.terms else {})}},
            'think': {'provider': {'type': 'open_ai', 'model': self.model}, 'prompt': how, 'functions': [{**TOOL, 'defer_until_eot': True}]},
            'speak': {'provider': {'type': 'deepgram', 'version': 'v2', 'model': 'flux-kit-en'}}}}
    def ready(self, m) -> bool: return m.get('type') == 'SettingsApplied'
    def refuses(self, m) -> str: return str(m.get('description') or m.get('code') or 'it gave no reason') if m.get('type') == 'Error' else ''
    def audio(self, pcm: bytes): return pcm
    def say(self, text: str) -> list: return [{'type': 'InjectAgentMessage', 'behavior': 'queue', 'message': text}]
    def has(self, calls) -> list: return [{'type': 'FunctionCallResponse', 'id': c, 'name': name, 'content': HAS_IT} for c, name in calls]
    def cut(self, item: str, ms: int) -> list: return []
    def events(self, m) -> list:
        if isinstance(m, bytes): self.speaks = True; return [{'type': 'response.output_audio.delta', 'delta': m}]
        t, done = m.get('type'), {'type': 'response.done'}
        if t == 'UserStartedSpeaking': was, self.speaks = self.speaks, False; return [{'type': 'input_audio_buffer.speech_started'}, *([done] if was else [])]
        if t == 'ConversationText' and m.get('role') == 'user':
            self.n += 1; return [{'type': 'input_audio_buffer.speech_stopped'}, {'type': 'conversation.item.input_audio_transcription.completed', 'item_id': f'd{self.n}', 'transcript': m.get('content') or ''}]
        if t == 'ConversationText': return [{'type': 'response.output_audio_transcript.done', 'transcript': m.get('content') or ''}]
        if t == 'AgentAudioDone': self.speaks = False; return [done]
        if t == 'FunctionCallRequest': return [*({'type': 'response.function_call_arguments.done', 'call_id': f['id'], 'name': f['name']} for f in m.get('functions') or () if f.get('client_side')), done]
        if t == 'InjectionRefused': return [{'type': 'error', 'error': {'code': BUSY, 'message': m.get('message') or ''}}]
        return [{'type': 'error', 'error': {'code': m.get('code'), 'message': m.get('description') or ''}}] if t == 'Error' else []


BUSY = 'conversation_already_has_active_response'          # ...what was to be said waits for its turn
KINDS = {'openai': Realtime, 'openai_stt': Realtime, 'gemini': Gemini, 'gemini_stt': Gemini, 'vertex_ai': Vertex, 'deepgram': Deepgram}          # a card's type -> who speaks with its key
OWN = 'server:'


# HIS CHOICE, under Which AI does what (aidefaults): a card he has the key on already, or the address of a server of his own
def _cards(store) -> list: return [c for c in store.list_connectors() if c['Active'] and c['Type'] in KINDS]
def address(text: str) -> str:
    "A server's address as it is opened: http is ws, and one with no path is the one OpenAI's has. His voice goes in the clear to this computer or his own network, and nowhere else."
    a = urlsplit(t if '://' in (t := str(text or '').strip()) else f'ws://{t}'); scheme = {'http': 'ws', 'https': 'wss'}.get(a.scheme, a.scheme)
    if scheme not in ('ws', 'wss') or not a.hostname: raise ValueError('That is not an address. One looks like ws://127.0.0.1:8765/v1/realtime')
    try: near = ipaddress.ip_address(a.hostname).is_private
    except ValueError: near = a.hostname == 'localhost'
    if scheme == 'ws' and not near: raise ValueError('An address outside your own network has to start with wss://')
    return urlunsplit((scheme, a.netloc, a.path if a.path.strip('/') else '/v1/realtime', a.query, ''))
def slot(store) -> dict:
    "Its row of Which AI does what: what he chose, every card that is on and can, the model it runs, and who speaks now."
    from . import aidefaults
    now, cs = str(store.get_setting(CHOSEN) or ''), _cards(store)
    opts = [{'value': f"connector:{c['ConnectorId']}", 'label': f"{KINDS[c['Type']].label} ({c.get('Name') or c['Type']})", 'ready': bool(c['HasSecret'])} for c in cs]
    kind = Server if now.startswith(OWN) else next((KINDS[c['Type']] for c in cs if now == f"connector:{c['ConnectorId']}"), None)
    return {'value': OWN if kind is Server else now if kind else '', 'address': now[len(OWN):] if kind is Server else '', 'options': [*opts, {'value': OWN, 'label': f'{Server.label}, by its address', 'ready': True}],
            'model': aidefaults.model_on(store, MODEL, now) if kind else '', 'default_model': kind.model if kind else '', 'runs': kind.label if kind else ''}
def choose(store, value=None, model=None, actor: str = 'owner') -> dict:
    from . import aidefaults
    if value is not None:
        v = str(value).strip()
        if v.startswith(OWN): v = OWN + (address(v[len(OWN):]) if v[len(OWN):].strip() else '')
        elif v and v not in [f"connector:{c['ConnectorId']}" for c in _cards(store)]: raise ValueError('That card is not on.')
        store.set_setting(CHOSEN, v, actor)
    if model is not None: aidefaults.keep_model(store, MODEL, str(model).strip(), actor, str(store.get_setting(CHOSEN) or ''))
    return slot(store)
def chosen(store) -> Realtime:
    from . import aidefaults, settings_schema, voice
    here = 'Choose the voice', settings_schema.href(CHOSEN, 'Which AI does what')
    v, model = str(store.get_setting(CHOSEN) or ''), ''
    if not v: raise Trouble('No voice is chosen to talk with yet.', *here)
    model = aidefaults.model_on(store, MODEL, v)
    if v.startswith(OWN):
        if not v[len(OWN):]: raise Trouble('Your own voice server has no address yet.', *here)
        p = Server({'address': v[len(OWN):]}, '', model, []); p.card = here; return p
    c = store.get_connector(int(v[10:]), with_secret=True) if v[10:].isdigit() else None
    if not c or not c['Active'] or c['Type'] not in KINDS: raise Trouble('The voice you chose is switched off.', *here)
    cfg, card = json.loads(c.get('ConfigJson') or '{}'), ('Open its card', f"#connector={c['ConnectorId']}")
    if not c.get('Secret'): raise Trouble(f"{c.get('Name') or c['Type']} has no key on its card.", *card)
    if c['Type'] == 'vertex_ai' and not str(cfg.get('project') or '').strip(): raise Trouble('The Vertex AI card has no Google Cloud project on it.', *card)
    p = KINDS[c['Type']](cfg, c['Secret'], model, voice.vocabulary(store)); p.card = card
    return p


# WHAT IS SAID ALOUD of what stands in his conversation
def aloud(text: str) -> str:
    "Words as they are said: no marks, a link by the words on it."
    t = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', str(text or '')); t = re.sub(r'(?m)^\s*(?:[-*•]|#{1,6}|>)\s+', '', t)
    return re.sub(r'[*`]+|(?<!\w)_+|_+(?!\w)', '', t).strip()
def sentences(text: str) -> list: return [s for s in (' '.join(x.split()) for x in re.split(r'(?<=[.!?:])\s+|\n+', text)) if s]
def echoes(words: str, said: str) -> bool:
    "Is what was heard only the voice itself, come back through the microphone? A mail it reads out that says \"send that one\" is no word of his."
    flat = lambda t: ' ' + ' '.join(re.findall(r'\w+', t.lower())) + ' '
    return bool(said) and flat(words) in flat(said)
def brought(r: dict) -> str:
    "One thing it brought up, as somebody says it who sees the card: its words, then what stands there for him."
    d, x = r.get('d'), lambda rows, n=6: '. '.join(str(i.get('title') or '') for i in rows[:n]) + (f'. And {len(rows) - n} more' if len(rows) > n else '')
    what = (f"{d['title']}: {d['what']}" if d['kind'] == 'question' else f"On your screen, for your press: {d['title']}, {d['what']}") if d else '' if r.get('why') and not r.get('old') \
        else r['item'].get('title') if r.get('item') else x(r.get('sweep') or r.get('news') or [{'title': t} for t in (r.get('old') or {}).get('named') or ()])
    return '\n'.join(t for t in (aloud(r.get('why')), what and aloud(what).rstrip('.') + '.') if t)
# ...what it looks at while it works, by the first word of the tool it reads with (metachat.MAY)
LOOKS = {'task': 'that task', 'tasks': 'your tasks', 'calendar': 'your calendar', 'timeline': 'your messages', 'message': 'that message', 'mailbox': 'your mailbox', 'sender': 'who wrote', 'agents': 'what your agents are doing',
         'approvals': 'what waits for you', 'asks': 'what you asked for', 'pipe': 'your inbox', 'report': 'that report', 'reports': 'your reports', 'memory': 'what it remembers', 'outputs': 'the files your agents made',
         'knowledge': 'your knowledge base', 'docs': 'the help pages', 'connection': 'that connection', 'connections': 'your connections', 'setting': 'your settings', 'settings': 'your settings', 'chat': 'what was said before'}

HOLD, LATE, SETTLE, ONCE = 8., 8., .35, 600          # seconds a provider has to begin what it was asked; his words have to be written down; they are still coming; and how much is said in one go
TAIL = 1.          # its voice reaches him, and the microphone, later than it was sent: for this long after it, its own words heard are still its own
MISSED = 'I did not catch that. Say it once more.'
SLOW, LONG = 6., 60.          # ...with nothing said for so long, he hears what it is doing; and a provider that heard him begin and never said he was done is not waited for
_ON = {}          # the one talk there is: a second page takes it over, or two voices answer him


class Talk:
    "One spoken conversation: `page` takes bytes (sound) or a dict, and `hear` is given what the page sends."
    def __init__(self, store, page):
        self.store, self._page, self.door = store, page, asyncio.Lock()
        self.voice = self.up = None
        self.said, self.waiting, self.heard_at, self.at, self.hearing, self.sounds = {}, {}, 0., None, 0., 0.          # ...`hearing`: since when he speaks; `sounds`: until when he hears it; his words by their item, those not written down yet
        self.queue, self.streamed, self.told, self.hushed = collections.deque(), collections.Counter(), set(), set()          # (whose, a sentence) to say; what was said as it was written
        self.busy = self.owed = 0.; self.ours, self.calls, self.own, self.line, self.item = False, [], [], None, None
        self.works, self.look, self.quiet, self.last, self.spoke, self.state, self.trouble, self.over = [], '', 0., '', '', '', '', ''          # ...`spoke`: all it said since it was last quiet; `over`: that, as he began
        self.handing, self.fresh, self.jobs, self.dock = asyncio.Lock(), asyncio.Event(), set(), 0

    async def page(self, m):
        async with self.door: await self._page(m)
    async def send(self, frames):
        for f in frames if isinstance(frames, list) else [frames]: await self.up.send(f if isinstance(f, bytes) else json.dumps(f))
    def go(self, job):
        "Work of its own, kept until it is over: nothing he says waits for it."
        t = asyncio.ensure_future(job); self.jobs.add(t); t.add_done_callback(self._over)
    def _over(self, t):
        self.jobs.discard(t)
        if not t.cancelled() and t.exception(): logger.warning(f'live voice: {t.exception()}')

    # ── the provider ──
    async def run(self):
        from . import live, metachat, shipped
        self.voice = await asyncio.to_thread(chosen, self.store); await self.page({'type': 'opening'})
        self.told = {r['id'] for r in await asyncio.to_thread(self._rows)}; how, again = shipped.prompt('livevoice'), False
        live.bind(asyncio.get_running_loop()); live.attach(self); self.go(self._ticks()); self.go(self._reads())
        try:
            while True:
                async with self._open(how) as self.up:
                    if not again: await self.page({'type': 'ready', 'by': self.voice.label})
                    await self._pump()
                # ...its connection is over and the conversation is not: the next one goes on with it
                self.up = None
                if not self.voice.resumes(): raise Trouble(f"The voice connection to {self.voice.label} was lost{f': {self.trouble}' if self.trouble else ''}. What you asked goes on in the chat. Press the button to talk again.")
                again = True; self.busy = self.owed = 0.
        finally: live.detach(self)
    @contextlib.asynccontextmanager
    async def _open(self, how: str):
        import websockets
        from websockets.asyncio.client import connect
        from .redact import scrub
        v, card = self.voice, self.voice.card
        def no(why): return Trouble(f"{v.label} did not open: {scrub(str(why)).rstrip('.')[:200]}.", *card)
        try:
            url = v.url(); near = urlsplit(url).hostname in ('localhost', '127.0.0.1', '::1')
            up = await connect(url, additional_headers=await asyncio.to_thread(v.headers), open_timeout=12, max_size=None, **({'proxy': None} if near else {}))
        except websockets.InvalidStatus as e:
            if v.key and e.response.status_code in (401, 403): raise Trouble(f'{v.label} refused the key on its card.', *card)
            raise no(f'it answered with error {e.response.status_code}')
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as e: logger.info(f'live voice: {v.label} - {e}'); raise Trouble(f'{v.label} could not be reached.', *card)
        except Exception as e: raise no(e)
        try:
            try:
                async def hello():
                    if v.greets:
                        while json.loads(await up.recv()).get('type') != v.greets: pass
                    await up.send(json.dumps(v.setup(how)))
                    while not v.ready(m := json.loads(await up.recv())):
                        if why := v.refuses(m): raise no(why)
                await asyncio.wait_for(hello(), 15)
            except websockets.ConnectionClosed as e: raise no(e.rcvd and e.rcvd.reason or 'it closed the connection')
            except asyncio.TimeoutError: raise no('it did not answer')
            yield up
        finally:
            with contextlib.suppress(Exception): await up.close()
    async def _pump(self):
        import websockets
        try:
            async for raw in self.up:
                m = json.loads(raw) if isinstance(raw, str) or raw[:1] == b'{' and not isinstance(self.voice, Deepgram) else raw          # ...Google's JSON comes as bytes; Deepgram's bytes are sound
                for e in self.voice.events(m): await self.on(e)
        except websockets.ConnectionClosed as e: logger.info(f'live voice: {self.voice.label} closed - {e}')

    async def on(self, e: dict):
        "One event of the provider's, in OpenAI Realtime's words."
        t, now = e.get('type'), time.monotonic()
        if t == 'input_audio_buffer.speech_started':
            # ...he speaks: it is quiet at once, and what it was in the middle of saying is in the chat to read
            self.hearing, self.owed = now, 0.; await self.page({'type': 'stop'})
            if e.get('item_id'): self.waiting[e['item_id']] = now
            if self.line and now < self.sounds: self.hushed.add(self.line); self.queue = collections.deque(q for q in self.queue if q[0] != self.line)
            self.over = self.spoke if self._ours(now) else ''; self.line, self.sounds = None, 0.
            await self._stood()
        elif t == 'input_audio_buffer.speech_stopped': self.hearing, self.owed, self.ours = 0., now + HOLD, self.ours and now < self.busy
        elif t == 'conversation.item.input_audio_transcription.completed':
            self.waiting.pop(e.get('item_id'), None); self.heard_at = now
            if self._ours(now): self.over = self.spoke
            if not (words := str(e.get('transcript') or '').strip()) or echoes(words, self.over):
                self.said.pop(e.get('item_id'), None)
                if not self.said: self.at = None          # ...he said nothing then: what stood before him is read as he does
            else: await self._stood(); self.said[e.get('item_id')] = words
        elif t == 'conversation.item.input_audio_transcription.failed': self.waiting.pop(e.get('item_id'), None)
        elif t == 'response.created': self.busy = now + HOLD
        elif t == 'response.output_audio.delta':
            self.busy = self.quiet = now + HOLD
            if self.hearing and not e.get('item_id'): return          # ...sent before it heard him
            if e.get('item_id') != self.item: self.item = e.get('item_id'); await self.page({'type': 'item', 'id': self.item})
            d = e['delta'] if isinstance(e['delta'], bytes) else base64.b64decode(e['delta'])
            self.sounds = max(now, self.sounds) + len(d) / 2 / RATE; await self.page(d)
        elif t == 'response.output_audio_transcript.done' and not self.ours: self.own.append(str(e.get('transcript') or ''))
        elif t == 'response.function_call_arguments.done': self.calls.append((e.get('call_id'), e.get('name') or TOOL['name']))
        elif t == 'response.done':
            calls, own, ours = self.calls, ''.join(self.own).strip(), self.ours; self.calls, self.own, self.ours, self.busy, self.owed = [], [], False, 0., 0.
            # ...called or not, what he said is the coordinator's
            if calls or not ours and (self.said or self.waiting): self.go(self._hand(bool(calls) and not ours, own))
            if calls: self.ours, self.busy = True, now + HOLD; await self.send(self.voice.has(calls))
            await self._speak()
        elif t == 'error':
            err = e.get('error') or {}
            if err.get('code') == BUSY:
                if self.last: self.queue.appendleft((self.line, self.last)); self.last = ''
                self.ours, self.busy = False, now + 1
            else: self.trouble = str(err.get('message') or '')[:200]; logger.warning(f'live voice: {self.voice.label} - {self.trouble}')

    def _ours(self, now) -> bool:
        "May what is heard now be the voice itself: asked to speak, speaking, or only just done? (CI on a slow Mac, 2027-01-01: its own \"send that one\" pressed a card.)"
        return now < self.sounds + TAIL or self.ours and now < self.busy

    # ── what he says ──
    async def _stood(self):
        "What stood before him as he began to speak: what his \"that\" is."
        from . import metawalk
        if self.at is None: self.at = (await asyncio.to_thread(metawalk.state, self.store))['focus'] or ''
    async def _hand(self, asked: bool, own: str = ''):
        "His words to the coordinator, as he said them - once they are written down, for the model may call before they are. `own`: what the live model answered by itself, kept as said too."
        from . import general
        async with self.handing:
            end = time.monotonic() + LATE
            while (now := time.monotonic()) < end and (self.waiting or self.hearing or asked and not self.said or now - self.heard_at < SETTLE): await asyncio.sleep(.05)
            words, at = ' '.join(self.said.values()).strip(), self.at; self.said, self.at, self.over = {}, None, ''
            if now >= end: self.waiting.clear()
        if not words: return self._add(None, MISSED) if asked and self.last != MISSED else None          # ...of no line of his: nothing he says next puts it down
        lid = general.new_line_id(); self.works.append(lid); self.look, self.quiet = '', time.monotonic()
        turn = asyncio.ensure_future(asyncio.to_thread(self._turn, lid, words, at))
        try:
            if own: await asyncio.to_thread(self._keep, lid, own)
            went = await asyncio.shield(turn); self._tell(await asyncio.to_thread(self._new))
            for s in sentences(aloud(went)): self._add(lid, s)
        finally:
            self.works.remove(lid)
            if not self.works: self.streamed.clear()
    def _turn(self, lid: str, words: str, at) -> str:
        "His line, by the road a typed one takes. -> what is to be said of where it went"
        from . import metachat, remote_assistant, say
        if on := remote_assistant.elsewhere(self.store): return f"You are talking on {on['label']}, so nothing was done here."
        try: return remote_assistant._line_went(self.store, metachat.turn(self.store, lid, words, at=at or None))
        except Exception as e: logger.warning(f'live voice: a line was not taken - {e}'); return say.plain(e) or 'That was not taken. Say it once more.'
    def _keep(self, lid: str, own: str):
        from . import concierge, metachat
        end = time.monotonic() + 5
        while not self.store.get_operation(lid) and time.monotonic() < end: time.sleep(.05)          # ...under his line, which is there first
        self.told.add(f"c{concierge.record(self.store, metachat._dock(self.store), 'assistant', own)}")

    # ── what it says ──
    async def send_json(self, m: dict):
        "...one more tab of the live bus (live.attach): its words as they are written, and that something was written."
        if m.get('type') == 'words' and m.get('look'): self.look = m['look']
        if m.get('type') == 'words' and m.get('text'):
            for s in sentences(aloud(m['text']))[:-1]:
                if s not in self.streamed: self.streamed[s] = 1; self._add(m.get('line'), s)          # ...the last may still be growing
        elif m.get('type') == 'task-changed' and (not (ids := m.get('task_ids') or [i for i in [m.get('task_id')] if i]) or self.dock in ids): self.fresh.set()
    async def close(self): pass
    async def _reads(self):
        while True:
            await self.fresh.wait(); self.fresh.clear(); await asyncio.sleep(.1)
            self._tell(await asyncio.to_thread(self._new))
    def _rows(self) -> list:
        from . import general, metachat, railwalk
        with railwalk.seated(metachat.SEAT): self.dock = (general.dock_of(self.store) or {}).get('TaskId') or 0
        return metachat.talk(self.store)[0]
    def _new(self) -> list: return [r for r in self._rows() if r['id'] not in self.told]
    def _tell(self, rows):
        for r in rows:
            if r['id'] in self.told: continue
            self.told.add(r['id'])
            if r['role'] == 'user' or r.get('came'): continue
            whose = r.get('for') or (self.works or [r['id']])[0]
            for s in sentences(brought(r) if r['role'] == 'shown' else aloud(r.get('text'))):
                if self.streamed.pop(s, 0): continue          # ...said as it was written
                self._add(whose, s)
    def _add(self, whose, s: str):
        if whose not in self.hushed: self.queue.append((whose, s))
    async def _speak(self):
        "What waits to be said, in one breath, where nobody is speaking."
        now = time.monotonic()
        if not self.queue or self.hearing or not self.up or now < self.busy or now < self.owed: return
        whose, out = self.queue[0][0], []
        while self.queue and self.queue[0][0] == whose and (not out or sum(map(len, out)) < ONCE): out.append(self.queue.popleft()[1])
        self.line, self.last, self.ours, self.busy = whose, ' '.join(out), True, now + HOLD; self.spoke += ' ' + self.last
        await self.send(self.voice.say(self.last))
    async def _ticks(self):
        "...and where no event of the provider's says it may: one that never began what it was asked holds nothing up."
        import websockets
        while True:
            await asyncio.sleep(.1); now = time.monotonic()
            # ...quiet, and nothing heard is still being written down: what is heard from here on is his, the very same words too
            if not (self._ours(now) or self.hearing or self.waiting or now < self.heard_at + TAIL): self.spoke = self.over = ''
            if self.works and not self.queue and now > max(self.quiet, self.busy) + SLOW:
                self.quiet = now + 3 * SLOW; self._add(None, f'Still on it. I am looking at {at}.' if (at := LOOKS.get(self.look.split('.')[0])) else 'Still on it.')
            with contextlib.suppress(websockets.ConnectionClosed): await self._speak()
            if self.hearing and now > self.hearing + LONG: self.hearing = 0.
            if (is_ := 'hearing' if self.hearing else 'working' if self.works else 'listening') != self.state: self.state = is_; await self.page({'type': 'state', 'state': is_})

    async def hear(self, m):
        "From his page: his microphone, or how much of what was being said he heard before he spoke."
        import websockets
        if not self.up: return
        with contextlib.suppress(websockets.ConnectionClosed):
            if isinstance(m, bytes): await self.send(self.voice.audio(m))
            elif (d := json.loads(m)).get('type') == 'heard' and d.get('item'): await self.send(self.voice.cut(str(d['item']), max(0, int(d.get('ms') or 0))))


async def serve(ws, store):
    "His page's socket, from his press until either end is gone. Why there is no voice, or no more of it, is the last thing it is told."
    from starlette.websockets import WebSocketDisconnect
    talk = Talk(store, lambda m: ws.send_bytes(m) if isinstance(m, bytes) else ws.send_json(m))
    async def hears():
        while True:
            m = await ws.receive()
            if m['type'] == 'websocket.disconnect': return
            await talk.hear(m['bytes'] if m.get('bytes') is not None else m['text'])
    over = asyncio.get_running_loop().create_future()
    if (was := _ON.get('over')) and not was.done() and was.get_loop() is over.get_loop(): was.set_result(Trouble('You are talking in another window now.'))
    _ON['over'] = over; jobs = [asyncio.ensure_future(hears()), asyncio.ensure_future(talk.run()), over]
    try:
        done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        end = next((d.result() if d is over else d.exception() for d in done if d is over or d.exception()), None)
        if end and not isinstance(end, (WebSocketDisconnect, RuntimeError)):
            if not isinstance(end, Trouble): logger.warning(f'live voice: {end!r}'); end = Trouble('The voice stopped. Press the button to talk again.')
            with contextlib.suppress(WebSocketDisconnect, RuntimeError): await talk.page({'type': 'error', 'line': str(end), 'fix': end.fix}); await ws.close()
    finally:
        for j in (*jobs, *talk.jobs): j.cancel()
        await asyncio.gather(*jobs, *talk.jobs, return_exceptions=True)
        if _ON.get('over') is over: _ON.pop('over')

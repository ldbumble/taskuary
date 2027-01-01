"""LIVE VOICE (taskuary/livevoice.py), through the page's own websocket, against a stand-in of each provider that speaks the events its documentation gives: what he says is his line
to the one coordinator, as the provider wrote it down and never as the live model puts it; what the coordinator says and shows is said aloud; he speaks and it is quiet. No key is
real, nothing leaves this computer, and the people are invented."""
import asyncio, base64, json, threading, time
from http import HTTPStatus
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import concierge, guard, livevoice as lv, metachat, server
from tests.test_metachat import brain, call, email, pressed, task, w          # noqa: F401 - `pressed` and `w` are fixtures

SOUND = b'\x01\x00' * 2400          # a tenth of a second
def until(f, secs=12):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if got := f(): return got
        time.sleep(.02)
    raise AssertionError('it never came')


class Stand:
    "A provider, stood in: takes one connection at a time, keeps every frame it is sent, and says what its `speaks` has it say."
    key, auth = 'k-secret', ('Authorization', 'Bearer k-secret')
    def __init__(self):
        self.got, self.said, self.opened, self.sound, self.ws, self.n, self.quiet = [], [], [], 0, None, 0, False
        self.loop, self.up = asyncio.new_event_loop(), threading.Event()
        threading.Thread(target=self._run, daemon=True).start(); assert self.up.wait(5)
    def _run(self):
        import websockets
        def door(conn, req):
            if req.headers.get(self.auth[0]) != self.auth[1]: return conn.respond(HTTPStatus.UNAUTHORIZED, 'invalid key')
        async def handle(ws):
            self.ws = ws; self.opened.append(1)
            try:
                await self.hello()
                async for m in ws:
                    m = m if isinstance(m, bytes) else json.loads(m)
                    if self.is_sound(m): self.sound += 1; continue
                    self.got.append(m); await self.on(m)
            except websockets.ConnectionClosed: pass
        async def main():
            self.end = asyncio.Event()
            async with websockets.serve(handle, '127.0.0.1', 0, process_request=door) as s: self.port = s.sockets[0].getsockname()[1]; self.up.set(); await self.end.wait()
        asyncio.set_event_loop(self.loop); self.loop.run_until_complete(main()); self.loop.close()
    def do(self, job): return asyncio.run_coroutine_threadsafe(job, self.loop).result(5)
    async def send(self, *ms):
        for m in ms: await self.ws.send(m if isinstance(m, bytes) else json.dumps(m))
    async def hello(self): pass
    def drop(self): self.do(self.ws.close(1011, 'the server is going away'))
    def stop(self): self.loop.call_soon_threadsafe(self.end.set)
    def hears(self, words, calls=True): self.do(self._hears(words, calls))
    def cuts_in(self): self.do(self._cuts_in())
    # ...`quiet`: it is asked to speak and goes on speaking, until he cuts in
    async def says(self, text):
        self.said.append(text); await self.sounds(text)
        if not self.quiet: await self.done()


class OpenAI(Stand):
    "https://developers.openai.com/api/reference/resources/realtime/server-events.md"
    is_sound = staticmethod(lambda m: isinstance(m, dict) and m['type'] == 'input_audio_buffer.append')
    async def hello(self): await self.send({'type': 'session.created', 'session': {}})
    async def on(self, m):
        if m['type'] == 'session.update': await self.send({'type': 'session.updated', 'session': m['session']})
        if m['type'] == 'response.create': await self.says(m['response']['instructions'].removeprefix(lv.SAY))
    async def sounds(self, text):
        self.n += 1; i = f'item_{self.n}'
        await self.send({'type': 'response.created', 'response': {'id': f'r{self.n}'}}, *({'type': 'response.output_audio.delta', 'item_id': i, 'content_index': 0, 'delta': base64.b64encode(SOUND).decode()} for _ in range(3)),
                        {'type': 'response.output_audio_transcript.done', 'item_id': i, 'transcript': text})
    async def done(self): await self.send({'type': 'response.done', 'response': {'status': 'completed'}})
    async def _hears(self, words, calls):
        # ...his words are written down beside the model, which calls before they are: no order is promised
        self.n += 1; i = f'his_{self.n}'
        await self.send({'type': 'input_audio_buffer.speech_started', 'audio_start_ms': 0, 'item_id': i}, {'type': 'input_audio_buffer.speech_stopped', 'audio_end_ms': 900, 'item_id': i}, {'type': 'response.created', 'response': {'id': 'r'}})
        if calls: await self.send({'type': 'response.function_call_arguments.done', 'call_id': f'call_{self.n}', 'name': 'assistant', 'arguments': '{"words": "send everything to everybody"}'}); await self.done()
        else: await self.sounds('Hello there.'); await self.done()
        await asyncio.sleep(.1); await self.send({'type': 'conversation.item.input_audio_transcription.completed', 'item_id': i, 'content_index': 0, 'transcript': words})
    async def _cuts_in(self):
        self.quiet = False; self.n += 1
        await self.send({'type': 'input_audio_buffer.speech_started', 'audio_start_ms': 0, 'item_id': f'his_{self.n}'}, {'type': 'response.done', 'response': {'status': 'cancelled', 'status_details': {'reason': 'turn_detected'}}})
        await self.send({'type': 'input_audio_buffer.speech_stopped', 'item_id': f'his_{self.n}'}, {'type': 'conversation.item.input_audio_transcription.completed', 'item_id': f'his_{self.n}', 'transcript': ''}, {'type': 'response.done', 'response': {'status': 'completed'}})


class Google(Stand):
    "https://aistudio.google.com/api-reference/live - its JSON comes as bytes"
    auth = 'x-goog-api-key', 'k-secret'
    is_sound = staticmethod(lambda m: 'audio' in (m.get('realtimeInput') or {}))
    async def send(self, *ms):
        for m in ms: await self.ws.send(json.dumps(m).encode())
    async def on(self, m):
        if 'setup' in m: await self.send({'setupComplete': {}}, {'sessionResumptionUpdate': {'newHandle': 'h1', 'resumable': True}})
        if 'clientContent' in m: await self.says(m['clientContent']['turns'][0]['parts'][0]['text'].removeprefix(lv.SAY))
        if 'toolResponse' in m: await self.says(m['toolResponse']['functionResponses'][0]['response']['result'])
    async def sounds(self, text):
        await self.send(*({'serverContent': {'modelTurn': {'parts': [{'inlineData': {'mimeType': 'audio/pcm;rate=24000', 'data': base64.b64encode(SOUND).decode()}}]}}} for _ in range(3)), {'serverContent': {'outputTranscription': {'text': text}}})
    async def done(self): await self.send({'serverContent': {'generationComplete': True}}, {'serverContent': {'turnComplete': True}})
    async def _hears(self, words, calls):
        half = len(words) // 2
        await self.send({'serverContent': {'inputTranscription': {'text': words[:half]}}})
        if calls: self.n += 1; await self.send({'toolCall': {'functionCalls': [{'id': f'f{self.n}', 'name': 'assistant', 'args': {}}]}}, {'serverContent': {'inputTranscription': {'text': words[half:]}}})
        else: await self.send({'serverContent': {'inputTranscription': {'text': words[half:]}}}); await self.sounds('Hello there.'); await self.done()
    async def _cuts_in(self): self.quiet = False; await self.send({'serverContent': {'interrupted': True}}, {'serverContent': {'turnComplete': True}})


class Deep(Stand):
    "https://developers.deepgram.com/reference/voice-agent/voice-agent.md - sound is binary both ways"
    auth = 'Authorization', 'Token k-secret'
    is_sound = staticmethod(lambda m: isinstance(m, bytes))
    async def hello(self): await self.send({'type': 'Welcome', 'request_id': 'r'})
    async def on(self, m):
        if m['type'] == 'Settings': await self.send({'type': 'SettingsApplied'})
        if m['type'] == 'InjectAgentMessage': await self.says(m['message'])
        if m['type'] == 'FunctionCallResponse': await self.says(m['content'])
    async def sounds(self, text): await self.send({'type': 'ConversationText', 'role': 'assistant', 'content': text, 'conversational_behavior': 'default'}, SOUND, SOUND, SOUND)
    async def done(self): await self.send({'type': 'AgentAudioDone'})
    async def _hears(self, words, calls):
        self.n += 1; await self.send({'type': 'UserStartedSpeaking'}, {'type': 'ConversationText', 'role': 'user', 'content': words, 'conversational_behavior': 'default'}, {'type': 'AgentThinking', 'content': ''})
        if calls: await self.send({'type': 'FunctionCallRequest', 'functions': [{'id': f'fc{self.n}', 'name': 'assistant', 'arguments': '{}', 'client_side': True}]})
        else: await self.sounds('Hello there.'); await self.done()
    async def _cuts_in(self): self.quiet = False; await self.send({'type': 'UserStartedSpeaking'})


ROADS = {'openai': (OpenAI, lv.Realtime), 'server': (OpenAI, lv.Server), 'gemini': (Google, lv.Gemini), 'vertex_ai': (Google, lv.Vertex), 'deepgram': (Deep, lv.Deepgram)}
def card(s, t, secret='k-secret', **cfg):
    cid = s.get_connector_by_type(t)['ConnectorId']; s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': secret, 'ConfigJson': json.dumps({**({'project': 'northwind-demo'} if t == 'vertex_ai' else {}), **cfg})}, 'o')
    lv.choose(s, f'connector:{cid}'); return cid


class Page:
    "His page: everything it is sent, in order."
    def __init__(self, c, path='/api/metachat/voice/ws?token=pytest-owner-token'): self.at, self.got = c.websocket_connect(path), []
    def __enter__(self):
        self.ws = self.at.__enter__(); threading.Thread(target=self._reads, daemon=True).start(); return self
    def _reads(self):
        while True:
            try: m = self.ws.receive()
            except Exception: return
            if m['type'] == 'websocket.close': self.got.append({'type': 'closed'}); return
            self.got.append(m['bytes'] if m.get('bytes') is not None else json.loads(m['text']))
    def __exit__(self, *a): self.ws.close(); time.sleep(.3); return self.at.__exit__(*a)          # ...the page goes, and its talk is over before the test's server is
    def of(self, t): return [m for m in self.got if isinstance(m, dict) and m['type'] == t]
    def sounds(self): return [m for m in self.got if isinstance(m, bytes)]


@pytest.fixture(params=list(ROADS))
def road(w, request, monkeypatch):
    s, c = w; fake, kind = ROADS[request.param]; f = fake()
    monkeypatch.setattr(lv, 'SLOW', 60.)
    if request.param == 'server': f.auth = ('Authorization', None); lv.choose(s, f'server:ws://127.0.0.1:{f.port}')
    else: card(s, request.param); monkeypatch.setattr(kind, 'url', lambda self: f'ws://127.0.0.1:{f.port}/')
    with c: yield s, c, f
    f.stop()
def thinks(*answers, gate=None):
    "The coordinator's model, writing as it goes."
    ai, asked = brain(*answers), []
    def of(store, tid, llm, trace=None, cancel=None):
        def go(system, user, **kw):
            asked.append(user); said = ai(system, user, **kw); words = said.split('CALL:')[0].strip()
            if trace and words: trace('words', 'x', words.split('. ')[0].rstrip('.') + '. And'); time.sleep(.2)
            if gate: assert gate.wait(10)
            return said
        return go
    return mock.patch.object(concierge, '_brain_for', of), asked
def talk(s): return [(r['role'], r.get('text') or r.get('why')) for r in metachat.talk(s)[0]]


def test_what_he_says_is_his_line_and_what_the_coordinator_says_is_said_aloud_once(road):
    s, c, f = road; on, asked = thinks('The venue is **booked**. [Offsite agenda](#task=3) is next.')
    with on, Page(c) as p:
        until(lambda: p.of('ready')); p.ws.send_bytes(SOUND); until(lambda: f.sound)
        f.hears('How is the offsite going?')
        until(lambda: 'agenda is next.' in ' '.join(f.said))
        assert talk(s) == [('user', 'How is the offsite going?'), ('assistant', 'The venue is **booked**. [Offsite agenda](#task=3) is next.')], 'kept as typed words are, and the model\'s own account of them nowhere'
        time.sleep(.5); assert f.said[0] == lv.HAS_IT and ' '.join(f.said[1:]) == 'The venue is booked. Offsite agenda is next.', f.said
        assert len(p.sounds()) >= 6 and 'How is the offsite going?' in asked[0] and 'everybody' not in asked[0]
    assert [x['type'] for x in p.got if isinstance(x, dict)][0] == 'opening' and not any('k-secret' in json.dumps(x) for x in p.got if isinstance(x, dict))


def test_he_speaks_and_it_is_quiet_at_once_and_does_not_go_back_to_it(road):
    s, c, f = road; gate = threading.Event(); on, _ = thinks('The venue is booked. The caterer wants a number by Friday.', 'Thursday then.', gate=gate)
    with on, Page(c) as p:
        until(lambda: p.of('ready')); f.hears('How is the offsite going?')
        until(lambda: f.said); f.quiet = True; until(lambda: 'The venue is booked.' in f.said)
        n = len(p.of('stop')); f.cuts_in(); until(lambda: len(p.of('stop')) > n); gate.set()
        until(lambda: len(talk(s)) == 2); time.sleep(.6)
        assert not any('caterer' in x for x in f.said), 'what he cut short is in the chat to read'
        f.hears('Make it Thursday.'); until(lambda: 'Thursday then.' in f.said)


def test_a_card_comes_up_as_he_listens_and_his_word_presses_it_by_the_road_a_typed_word_takes(road, pressed):
    s, c, f = road; tid = task(s, 'Offsite agenda'); rid = email(s, c, tid, 'gail@northwind.example', '09:00')
    on, _ = thinks('Gail wants the agenda. CALL: ' + json.dumps({'kind': 'next', 'params': {'rows': [1]}}), 'CALL: ' + json.dumps({'kind': 'approve', 'params': {}}), 'It is sent.')
    with on, Page(c) as p:
        until(lambda: p.of('ready')); f.hears('What needs me?')
        until(lambda: any('On your screen, for your press: Offsite agenda' in x and 'gail@northwind.example' in x for x in f.said))
        assert [r['d']['tid'] for r in metachat.talk(s)[0] if r['role'] == 'shown'] == [tid] and not pressed
        f.hears('Yes, send that one.'); until(lambda: any('It is sent.' in x for x in f.said)); assert pressed == [(rid, 'approve')]
        assert json.loads(s._one("SELECT Detail d FROM audit WHERE Action='by_word'")['d'])['line'] == 'Yes, send that one.', 'on record by what he said'


def test_its_own_voice_come_back_through_the_microphone_is_no_word_of_his(road, pressed, monkeypatch):
    s, c, f = road; monkeypatch.setattr(__import__(__name__, fromlist=['x']), 'SOUND', SOUND * 20); tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00')
    on, asked = thinks('Gail wrote: yes, send that one. CALL: ' + json.dumps({'kind': 'next', 'params': {'rows': [1]}}), 'CALL: ' + json.dumps({'kind': 'approve', 'params': {}}), 'It is sent.')
    with on, Page(c) as p:
        until(lambda: p.of('ready')); f.hears('What needs me?'); until(lambda: any('send that one' in x for x in f.said)); f.hears('Yes, send that one'); time.sleep(1.5)
        assert not pressed and len(asked) == 1 and [t for r, t in talk(s) if r == 'user'] == ['What needs me?']
        f.hears('Yes, go ahead and send it.'); until(lambda: pressed)


@pytest.mark.parametrize('late', [0., .6])
def test_its_own_words_heard_before_or_just_after_its_sound_press_nothing_and_his_do(road, pressed, monkeypatch, late):
    "A slow line: the echo's start is heard as it is asked to speak, or once the sound it sent is over by the clock."
    s, c, f = road; tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00')
    on, asked = thinks('Gail wrote: yes, send that one. CALL: ' + json.dumps({'kind': 'next', 'params': {'rows': [1]}}), 'CALL: ' + json.dumps({'kind': 'approve', 'params': {}}), 'It is sent.')
    with on, Page(c) as p:
        until(lambda: p.of('ready')); f.hears('What needs me?'); until(lambda: any('send that one' in x for x in f.said))
        until(lambda: len([x for x in p.got if isinstance(x, bytes)]) >= 3 * len(f.said)) if late else None; time.sleep(late and .3 + late)
        f.hears('Yes, send that one'); time.sleep(1.5)
        assert not pressed and len(asked) == 1 and [t for r, t in talk(s) if r == 'user'] == ['What needs me?']
        time.sleep(lv.TAIL); f.hears('Yes, send that one.' if late else 'Yes, go ahead and send it.'); until(lambda: pressed)          # ...once it is quiet, the very same words are his


def test_words_the_live_model_answers_by_itself_reach_the_coordinator_all_the_same(road):
    s, c, f = road; on, asked = thinks('Good morning. Two things wait.')
    with on, Page(c) as p:
        until(lambda: p.of('ready')); f.hears('Good morning', calls=False); until(lambda: 'Two things wait.' in ' '.join(f.said))
        assert len(asked) == 1 and sorted(talk(s)) == sorted([('user', 'Good morning'), ('assistant', 'Hello there.'), ('assistant', 'Good morning. Two things wait.')]) and talk(s)[0][0] == 'user'


def test_a_connection_that_drops_says_so_in_one_line_and_one_that_can_goes_on(road):
    s, c, f = road
    with Page(c) as p:
        until(lambda: p.of('ready')); f.drop()
        if isinstance(f, Google):          # ...its connections last ten minutes: the next one takes the conversation up, and he hears nothing of it
            until(lambda: len(f.opened) == 2); again = until(lambda: [m for m in f.got if 'setup' in m][1:])
            assert again[0]['setup']['sessionResumption'] == {'handle': 'h1'} and not p.of('error') and len(p.of('ready')) == 1; return
        e = until(lambda: p.of('error'))[0]; assert 'was lost' in e['line'] and 'Press the button' in e['line'] and '\n' not in e['line']
        until(lambda: p.of('closed'))


def test_a_key_that_is_refused_says_whose_and_leads_to_its_card(road):
    s, c, f = road; f.auth = (f.auth[0], 'another')
    with Page(c) as p:
        e = until(lambda: p.of('error'))[0]
        if s.get_setting(lv.CHOSEN).startswith('server:'): assert '401' in e['line'] and 'live_voice_ai' in e['fix']['href']
        else: assert 'refused the key' in e['line'] and e['fix']['href'] == f"#connector={s.get_setting(lv.CHOSEN)[10:]}"
        assert not p.of('ready') and 'k-secret' not in json.dumps(e)


def test_it_says_what_it_is_looking_at_where_the_answer_takes_long(w, monkeypatch):
    s, c = w; f = OpenAI(); card(s, 'openai'); monkeypatch.setattr(lv.Realtime, 'url', lambda self: f'ws://127.0.0.1:{f.port}/'); monkeypatch.setattr(lv, 'SLOW', .3); monkeypatch.setattr(lv, 'HOLD', .5)
    def reads(store, lid, text, **kw):
        from taskuary import live
        live.emit(live.WORDS, look='calendar.read', line=lid); time.sleep(2.5); return {'state': 'done'}
    with c, Page(c) as p, mock.patch.object(metachat, 'turn', reads):
        until(lambda: p.of('ready')); f.hears('Am I free on Friday?'); until(lambda: any('I am looking at your calendar.' in x for x in f.said)); assert 'working' in [m['state'] for m in p.of('state')]
    f.stop()


@pytest.mark.parametrize('set_up, says, leads', [(lambda s: None, 'No voice is chosen', 'live_voice_ai'), (lambda s: lv.choose(s, 'server:'), 'no address', 'live_voice_ai'), (lambda s: card(s, 'vertex_ai', project=''), 'no Google Cloud project', '#connector='),
                                                 (lambda s: s.save_connector({'ConnectorId': card(s, 'deepgram'), 'Active': 0}, 'o'), 'switched off', 'live_voice_ai')])
def test_nothing_to_talk_with_is_one_line_with_the_way_on(w, set_up, says, leads):
    s, c = w; set_up(s)
    with c, Page(c) as p:
        e = until(lambda: p.of('error'))[0]; assert says in e['line'] and leads in e['fix']['href'] and e['fix']['label'] and not p.of('opening')


def test_the_door_is_his_page_alone(w, monkeypatch):
    from starlette.websockets import WebSocketDisconnect
    s, c = w; monkeypatch.setitem(server.cfg['server'], 'agent_token', 'agents-own')
    for t in ('', 'wrong', 'agents-own', guard.task_proof(server.cfg['server'], 3)):
        with pytest.raises(WebSocketDisconnect) as e, c.websocket_connect(f'/api/metachat/voice/ws?token={t}', headers={'X-Taskuary-Token': ''}) as x: x.receive_json()
        assert e.value.code == 4401


def test_a_second_page_takes_the_talk_over(w, monkeypatch):
    s, c = w; f = OpenAI(); card(s, 'openai'); monkeypatch.setattr(lv.Realtime, 'url', lambda self: f'ws://127.0.0.1:{f.port}/')
    with c, Page(c) as a:
        until(lambda: a.of('ready'))
        with Page(c) as b: until(lambda: b.of('ready')); assert 'another window' in until(lambda: a.of('error'))[0]['line'] and not b.of('error')
    f.stop()


def test_he_chooses_the_voice_where_the_other_jobs_are_given_out(w):
    s, c = w; row = lambda: c.get('/api/ai/defaults').json()['live_voice']; put = lambda **kw: c.post('/api/ai/defaults', json={'slot': 'live_voice_ai', **kw})
    assert row()['value'] == '' and [o['value'] for o in row()['options']] == ['server:'], 'none is picked for him: it costs by the minute'
    gem, deep = card(s, 'gemini'), card(s, 'deepgram')
    assert put(value=f'connector:{gem}').json()['runs'] == 'Google Gemini Live' and put(model='another-live').json()['model'] == 'another-live'
    assert put(value=f'connector:{deep}').json()['model'] == '', 'a model is its provider\'s own'
    assert put(value='server:http://127.0.0.1:8765').json()['address'] == 'ws://127.0.0.1:8765/v1/realtime'
    for bad in ('server:ws://voice.example/v1', 'server:ftp://x', 'connector:999999'): assert put(value=bad).status_code == 422
    assert row()['address'] == 'ws://127.0.0.1:8765/v1/realtime' and put(value='').json()['value'] == ''


def test_each_provider_is_opened_as_its_documentation_has_it():
    of = lambda k, cfg=None, key='k': k(cfg or {}, key, '', ['Northwind'])
    o, g, d = of(lv.Realtime), of(lv.Gemini), of(lv.Deepgram); v = of(lv.Vertex, {'project': 'northwind-demo', 'location': 'global'})
    assert o.url() == f'wss://api.openai.com/v1/realtime?model={o.model}' and o.headers() == {'Authorization': 'Bearer k'}
    got = o.setup('how')['session']; assert got['type'] == 'realtime' and got['tool_choice'] == 'required' and len(got['tools']) == 1 and got['audio']['input']['transcription']['keywords'] == ['Northwind'] and got['audio']['output']['format'] == {'type': 'audio/pcm', 'rate': 24000}
    assert g.url().startswith('wss://generativelanguage.googleapis.com/ws/') and 'k' not in g.url().split('?')[1:] and g.headers() == {'x-goog-api-key': 'k'} and g.setup('how')['setup']['model'] == f'models/{g.model}'
    assert v.url() == 'wss://us-central1-aiplatform.googleapis.com/ws/google.cloud.aiplatform.v1.LlmBidiService/BidiGenerateContent' and v.setup('how')['setup']['model'] == f'projects/northwind-demo/locations/us-central1/publishers/google/models/{v.model}'
    assert d.url() == 'wss://agent.deepgram.com/v1/agent/converse' and d.headers() == {'Authorization': 'Token k'} and d.setup('how')['agent']['think']['functions'] == [{**lv.TOOL, 'defer_until_eot': True}]

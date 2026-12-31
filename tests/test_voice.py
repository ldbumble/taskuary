"""Voice (voice.py): a voice note always lands - transcribed when an AI voice connector exists,
filed with the reason and the audio attached when not - and the same road serves the mic."""
import base64, json, os, sys, tempfile, types, unittest
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import messengers, server, voice, words
from taskuary.store import MemoryStore
VOICE = words.name('voice')      # the voice shelf, by its one name (words.json)

c_api = TestClient(server.app)


class R:
    def __init__(self, code, body, headers=None): self.status_code, self._b, self.text, self.headers = code, body, json.dumps(body), headers or {}
    def json(self): return self._b


def _voice_store(t='groq_stt', secret='k1'):
    s = MemoryStore()
    cid = s.get_connector_by_type(t)['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, **({'Secret': secret} if secret else {})}, 'o')
    return s


class FourAddedOn2026_11_08(unittest.TestCase):
    "AssemblyAI, Speechmatics and Gladia upload, submit and poll; Azure answers in one call - each fed the answers its docs show."
    def run_one(self, t, posts, gets, cfg=None):
        s = _voice_store(t)
        if cfg: s.save_connector({'ConnectorId': s.get_connector_by_type(t)['ConnectorId'], 'ConfigJson': json.dumps(cfg)}, 'o')
        with mock.patch.object(voice.requests, 'post', side_effect=posts) as p, mock.patch.object(voice.requests, 'get', side_effect=gets) as g,                 mock.patch.object(voice.time, 'sleep'):
            out = voice.transcribe(s, b'RIFF', 'audio/wav', 'a.wav')
        return out, p, g

    def test_assemblyai(self):
        out, p, g = self.run_one('assemblyai', [R(200, {'upload_url': 'https://cdn.assemblyai.com/upload/u1'}), R(200, {'id': 't1', 'status': 'queued'})],
                                 [R(200, {'id': 't1', 'status': 'processing'}), R(200, {'id': 't1', 'status': 'completed', 'text': 'aai text'})])
        self.assertEqual(out['text'], 'aai text')
        self.assertEqual(p.call_args_list[0][0][0], 'https://api.assemblyai.com/v2/upload'); self.assertEqual(p.call_args[1]['headers'], {'authorization': 'k1'})
        self.assertEqual(p.call_args[1]['json']['audio_url'], 'https://cdn.assemblyai.com/upload/u1')
        self.assertEqual(g.call_args[0][0], 'https://api.assemblyai.com/v2/transcript/t1')

    def test_speechmatics(self):
        txt = R(200, {}); txt.text = 'sm text'
        out, p, g = self.run_one('speechmatics', [R(201, {'id': 'j1'})], [R(200, {'job': {'id': 'j1', 'status': 'running'}}),
                                 R(200, {'job': {'id': 'j1', 'status': 'done'}}), txt], cfg={'region': 'us1'})
        self.assertEqual(out['text'], 'sm text')
        self.assertEqual(p.call_args[0][0], 'https://us1.asr.api.speechmatics.com/v2/jobs')
        self.assertEqual(json.loads(p.call_args[1]['data']['config'])['type'], 'transcription')
        self.assertEqual((g.call_args[0][0], g.call_args[1]['params']), ('https://us1.asr.api.speechmatics.com/v2/jobs/j1/transcript', {'format': 'txt'}))

    def test_gladia(self):
        out, p, g = self.run_one('gladia', [R(200, {'audio_url': 'https://api.gladia.io/file/f1'}), R(201, {'id': 'g1', 'result_url': 'x'})],
                                 [R(200, {'status': 'processing'}), R(200, {'status': 'done', 'result': {'transcription': {'full_transcript': 'gl text'}}})])
        self.assertEqual(out['text'], 'gl text'); self.assertEqual(p.call_args[1]['headers'], {'x-gladia-key': 'k1'})
        self.assertEqual(g.call_args[0][0], 'https://api.gladia.io/v2/pre-recorded/g1')

    def test_azure_one_call_and_it_needs_an_endpoint(self):
        out, p, _g = self.run_one('azure_speech', [R(200, {'durationMilliseconds': 900, 'combinedPhrases': [{'text': 'az text'}], 'phrases': []})], [],
                                  cfg={'endpoint': 'https://speech-nw.cognitiveservices.azure.com/'})
        self.assertEqual(out['text'], 'az text')
        self.assertEqual(p.call_args[0][0], 'https://speech-nw.cognitiveservices.azure.com/speechtotext/transcriptions:transcribe')
        self.assertEqual(p.call_args[1]['headers'], {'Ocp-Apim-Subscription-Key': 'k1'})
        with self.assertRaisesRegex(RuntimeError, 'endpoint or region'): self.run_one('azure_speech', [], [])

    def test_a_failed_job_says_why(self):
        with self.assertRaisesRegex(RuntimeError, 'AssemblyAI: bad audio'):
            self.run_one('assemblyai', [R(200, {'upload_url': 'u'}), R(200, {'id': 't'})], [R(200, {'status': 'error', 'error': 'bad audio'})])


class AmazonTranscribe(unittest.TestCase):
    "The clip goes to the owner's own bucket, a job reads it, the transcript JSON is read back - and both objects are deleted. boto3 faked."
    def run_one(self, statuses, cfg=None):
        s = _voice_store('amazon_transcribe', 'sk')
        s.save_connector({'ConnectorId': s.get_connector_by_type('amazon_transcribe')['ConnectorId'],
                          'ConfigJson': json.dumps(cfg if cfg is not None else {'bucket': 'northwind-audio', 'region': 'us-east-1', 'access_key_id': 'AKIA1'})}, 'o')
        s3, tr = mock.Mock(), mock.Mock()
        s3.get_object.return_value = {'Body': mock.Mock(read=lambda: json.dumps({'results': {'transcripts': [{'transcript': 'aws text'}]}}).encode())}
        tr.get_transcription_job.side_effect = [{'TranscriptionJob': {'TranscriptionJobStatus': x, 'FailureReason': 'bad audio'}} for x in statuses]
        with mock.patch('taskuary.aws.client', side_effect=lambda c, svc, region=None: {'s3': s3, 'transcribe': tr}[svc]) as cl, mock.patch.object(voice.time, 'sleep'):
            out = voice.transcribe(s, b'RIFF', 'audio/wav', 'a.wav')
        return out, s3, tr, cl

    def test_upload_job_poll_read_and_clean_up(self):
        out, s3, tr, cl = self.run_one(['IN_PROGRESS', 'COMPLETED'])
        self.assertEqual((out['text'], out['provider']), ('aws text', 'amazon_transcribe'))
        self.assertEqual(cl.call_args.args[0]['secret_access_key'], 'sk')
        put = s3.put_object.call_args.kwargs
        job = tr.start_transcription_job.call_args.kwargs
        self.assertEqual((put['Bucket'], job['Media']['MediaFileUri'], job['MediaFormat'], job['OutputBucketName'], job['IdentifyLanguage']),
                         ('northwind-audio', f"s3://northwind-audio/{put['Key']}", 'wav', 'northwind-audio', True))
        self.assertEqual(s3.get_object.call_args.kwargs['Key'], job['OutputKey'])
        self.assertEqual({c.kwargs['Key'] for c in s3.delete_object.call_args_list}, {put['Key'], job['OutputKey']})

    def test_a_failed_job_says_why_and_a_bucket_is_needed(self):
        with self.assertRaisesRegex(RuntimeError, 'Amazon Transcribe: bad audio'): self.run_one(['FAILED'])
        with self.assertRaisesRegex(RuntimeError, 'S3 bucket'): self.run_one([], cfg={'region': 'us-east-1'})


class ProviderTests(unittest.TestCase):
    def test_no_connector_is_said_the_way_the_owner_can_fix_it(self):
        s = MemoryStore()
        with mock.patch.object(voice, 'builtin', return_value=None):
            self.assertEqual(voice.ready(s), {'ready': False, 'cid': None, 'provider': None, 'label': None, 'vocabulary': [], 'builtin': None})
            with self.assertRaises(RuntimeError) as e: voice.transcribe(s, b'x', 'audio/ogg', mic=True)
        self.assertIn(VOICE, str(e.exception)); self.assertIn('Groq', str(e.exception))


class BuiltinVoiceTests(unittest.TestCase):
    """The computer's own voice: Windows voice typing, as every other app gets it (the owner, 2026-11-16: "I don't want Local Whisper. Use
    the Windows voice rec"). The mic's press toggles it with Win+H on the box the page focused; nothing here listens, records or transcribes."""
    def test_no_mic_clip_is_heard_by_anything_but_a_card(self):
        s = MemoryStore()
        with mock.patch.object(voice, 'builtin', return_value=voice.WINDOWS):
            self.assertEqual(voice.ready(s)['builtin'], voice.WINDOWS); self.assertFalse(voice.ready(s)['ready'])
            with self.assertRaises(RuntimeError) as e: voice.transcribe(s, b'RIFF', 'audio/wav', 'clip.wav', mic=True)
            self.assertIn(VOICE, str(e.exception))

    def test_a_card_still_wins(self):
        s = _voice_store('groq_stt')
        with mock.patch.object(voice, 'builtin', return_value=voice.WINDOWS), mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'from groq'})):
            self.assertEqual(voice.ready(s)['builtin'], None)
            self.assertEqual(voice.transcribe(s, b'RIFF', 'audio/wav', mic=True)['provider'], 'groq_stt')

    def test_windows_voice_typing_is_found_on_windows_only(self):
        with mock.patch.object(voice.sys, 'platform', 'win32'): self.assertEqual(voice.builtin(), voice.WINDOWS)
        with mock.patch.object(voice.sys, 'platform', 'linux'): self.assertIsNone(voice.builtin())
        with mock.patch.object(voice.sys, 'platform', 'darwin'): self.assertIsNone(voice.builtin())

    def test_the_press_sends_win_h_as_the_keyboard_would(self):
        sent = []
        class User32:
            def SendInput(self, n, keys, size):
                sent.extend((k.type, k.u.ki.wVk, k.u.ki.dwFlags) for k in keys[:n]); self.size = size; return n
        u = User32(); voice.toggle_voice_typing(user32=u)
        self.assertEqual(sent, [(1, 0x5B, 0), (1, 0x48, 0), (1, 0x48, 2), (1, 0x5B, 2)], 'Win down, H down, H up, Win up')
        import ctypes
        self.assertEqual(u.size, 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28, "INPUT as Windows sizes it - a wrong size and SendInput takes nothing")

    def test_a_chord_windows_refuses_says_so_in_one_line(self):
        refused = types.SimpleNamespace(SendInput=lambda n, keys, size: 0)
        with self.assertRaises(RuntimeError) as e: voice.toggle_voice_typing(user32=refused)
        self.assertEqual(str(e.exception), voice.CHORD_FAILED); self.assertIn('Win+H yourself', voice.CHORD_FAILED)
        with mock.patch.object(voice.sys, 'platform', 'linux'), self.assertRaises(RuntimeError): voice.toggle_voice_typing()

    def test_the_keys_are_pressed_only_for_a_page_on_this_computer(self):
        here, there = TestClient(server.app, client=('127.0.0.1', 5000)), TestClient(server.app, client=('192.168.1.20', 5000))
        with mock.patch.object(voice, 'builtin', return_value=voice.WINDOWS), mock.patch.object(server, 'store', MemoryStore()),              mock.patch.object(voice, 'toggle_voice_typing') as press:
            self.assertEqual(here.get('/api/voice/status').json()['builtin'], voice.WINDOWS)
            self.assertIsNone(there.get('/api/voice/status').json()['builtin'])
            self.assertEqual(there.post('/api/voice/keys').status_code, 409); press.assert_not_called()
            self.assertEqual(here.post('/api/voice/keys').json(), {'toggled': True}); press.assert_called_once_with()
            press.side_effect = RuntimeError(voice.CHORD_FAILED)
            r = here.post('/api/voice/keys'); self.assertEqual((r.status_code, r.json()['detail']), (409, voice.CHORD_FAILED))
        with mock.patch.object(voice, 'builtin', return_value=None), mock.patch.object(server, 'store', MemoryStore()):
            self.assertEqual(here.post('/api/voice/keys').status_code, 409, 'off Windows: no chord to send')
        from taskuary import guard
        self.assertEqual(guard.classify('POST', '/api/voice/keys')[0], 'owner')
        for gone in ('/api/voice/listen', '/api/voice/speech-on', '/api/deps/local-whisper'):
            self.assertEqual(here.post(gone).status_code in (404, 405), True, gone)

    def test_groq_and_openai_ride_the_openai_shape_with_their_own_defaults(self):
        for t, host, model in (('groq_stt', 'api.groq.com/openai/v1', 'whisper-large-v3-turbo'),
                               ('openai_stt', 'api.openai.com/v1', 'gpt-4o-mini-transcribe')):
            s = _voice_store(t)
            with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': ' hello there '})) as p:
                out = voice.transcribe(s, b'OggS...', 'audio/ogg; codecs=opus', 'note.ogg')
            self.assertEqual(out, {'text': 'hello there', 'provider': t, 'model': model})
            self.assertIn(f'{host}/audio/transcriptions', p.call_args[0][0])
            self.assertEqual(p.call_args[1]['headers'], {'Authorization': 'Bearer k1'})
            self.assertEqual(p.call_args[1]['data']['model'], model)
            self.assertEqual(p.call_args[1]['files']['file'][2], 'audio/ogg')             # the codec suffix never reaches the API

    def test_a_local_server_needs_no_key_and_a_refused_key_says_so(self):
        s = _voice_store('stt_server', secret=None)
        s.save_connector({'ConnectorId': s.get_connector_by_type('stt_server')['ConnectorId'],
                          'ConfigJson': json.dumps({'base_url': 'http://127.0.0.1:8000/v1/', 'model': 'small'})}, 'o')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'local'})) as p:
            self.assertEqual(voice.transcribe(s, b'x', 'audio/wav')['text'], 'local')
        self.assertEqual(p.call_args[0][0], 'http://127.0.0.1:8000/v1/audio/transcriptions'); self.assertEqual(p.call_args[1]['headers'], {})
        s2 = _voice_store('groq_stt')
        with mock.patch.object(voice.requests, 'post', return_value=R(401, {'error': 'bad key'})):
            with self.assertRaises(RuntimeError) as e: voice.transcribe(s2, b'x')
        self.assertIn('key was refused', str(e.exception))

    def test_deepgram_and_elevenlabs_have_their_own_shapes(self):
        s = _voice_store('deepgram')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'results': {'channels': [{'alternatives': [{'transcript': 'dg text'}]}]}})) as p:
            out = voice.transcribe(s, b'x', 'audio/ogg')
        self.assertEqual((out['text'], out['model']), ('dg text', 'nova-3'))
        self.assertEqual(p.call_args[1]['headers']['Authorization'], 'Token k1'); self.assertEqual(p.call_args[1]['params']['model'], 'nova-3')
        s = _voice_store('elevenlabs_stt')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'el text'})) as p:
            self.assertEqual(voice.transcribe(s, b'x', 'audio/ogg')['text'], 'el text')
        self.assertEqual(p.call_args[1]['headers'], {'xi-api-key': 'k1'}); self.assertEqual(p.call_args[1]['data']['model_id'], 'scribe_v2')

    def test_one_shared_vocabulary_reaches_every_existing_provider_shape(self):
        terms = ['Taskuary', 'Payworth']
        for t in ('groq_stt', 'openai_stt', 'stt_server'):
            s = _voice_store(t, secret=None if t == 'stt_server' else 'k1'); voice.save_vocabulary(s, terms)
            with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'ok'})) as p:
                voice.transcribe(s, b'x', 'audio/wav')
            self.assertEqual(p.call_args[1]['data']['prompt'], 'Taskuary, Payworth')
        s = _voice_store('deepgram'); voice.save_vocabulary(s, terms)
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'results': {'channels': [{'alternatives': [{'transcript': 'ok'}]}]}})) as p:
            voice.transcribe(s, b'x', 'audio/wav')
        self.assertEqual(p.call_args[1]['params']['keyterm'], terms)
        s = _voice_store('elevenlabs_stt'); voice.save_vocabulary(s, terms)
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'ok'})) as p:
            voice.transcribe(s, b'x', 'audio/wav')
        self.assertEqual(p.call_args[1]['data']['keyterms'], terms)

    def test_gpt_transcribe_receives_native_keywords_and_language(self):
        s = _voice_store('openai_stt'); cid = s.get_connector_by_type('openai_stt')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'ConfigJson': json.dumps({'model': 'gpt-transcribe', 'language': 'en'})}, 'o')
        voice.save_vocabulary(s, ['Taskuary', 'Payworth'])
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'ok'})) as p:
            voice.transcribe(s, b'x', 'audio/wav')
        self.assertEqual(p.call_args[1]['data']['keywords[]'], ['Taskuary', 'Payworth'])
        self.assertEqual(p.call_args[1]['data']['languages[]'], ['en'])

    def test_local_whisper_receives_the_shared_vocabulary_as_its_initial_prompt(self):
        calls = []
        class FakeModel:
            def __init__(self, *a, **kw): pass
            def transcribe(self, path, **kw): calls.append(kw); return [types.SimpleNamespace(text=' local text ')], None
        s = _voice_store('local_whisper', secret=None); voice.save_vocabulary(s, ['Taskuary', 'Spendly Card']); voice._LOCAL.clear()
        with mock.patch.dict(sys.modules, {'faster_whisper': types.SimpleNamespace(WhisperModel=FakeModel)}):
            self.assertEqual(voice.transcribe(s, b'wav', 'audio/wav')['text'], 'local text')
        self.assertEqual(calls[0]['initial_prompt'], 'Taskuary, Spendly Card')

    def test_local_whisper_retries_only_the_removed_pyav_keyword(self):
        model, samples = mock.Mock(), object()
        model.transcribe.side_effect = [
            TypeError("open() got an unexpected keyword argument 'metadata_errors'"),
            ([types.SimpleNamespace(text='Friday at ten')], None),
            TypeError('unrelated failure'),
        ]
        with mock.patch.dict(sys.modules, {'faster_whisper': types.SimpleNamespace(WhisperModel=mock.Mock())}), \
             mock.patch.dict(voice._LOCAL, {'small': model}), \
             mock.patch.object(voice, '_whisper_samples', return_value=samples) as decode:
            self.assertEqual(voice._local({'language': 'en'}, b'clip', 'clip.webm', ['Alex'])[0], 'Friday at ten')
            model.transcribe.assert_called_with(samples, vad_filter=True, language='en', initial_prompt='Alex')
            with self.assertRaisesRegex(TypeError, 'unrelated failure'):
                voice._local({}, b'clip', 'clip.webm')
            decode.assert_called_once_with(b'clip')

    def test_gemini_uploads_transcribes_with_vocabulary_and_deletes_the_clip(self):
        s = _voice_store('gemini_stt'); voice.save_vocabulary(s, ['Taskuary', 'Payworth'])
        replies = [R(200, {}, {'X-Goog-Upload-URL': 'https://upload.example/one'}),
                   R(200, {'file': {'name': 'files/one', 'uri': 'https://files.example/one', 'state': 'ACTIVE'}}),
                   R(200, {'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': 'queue TQ-0243'}]}]})]
        with mock.patch.object(voice.requests, 'post', side_effect=replies) as p, mock.patch.object(voice.requests, 'delete') as d:
            out = voice.transcribe(s, b'webm', 'audio/webm', 'clip.webm')
        self.assertEqual(out, {'text': 'queue TQ-0243', 'provider': 'gemini_stt', 'model': 'gemini-3.5-transcribe'})
        payload = p.call_args_list[2].kwargs['json']
        self.assertEqual(payload['generation_config']['transcription_config']['custom_vocabulary'], ['Taskuary', 'Payworth'])
        self.assertEqual(payload['input'][0]['mime_type'], 'audio/webm')
        self.assertEqual(payload['input'][0]['uri'], 'https://files.example/one')   # Gemini's own field name
        d.assert_called_once_with('https://generativelanguage.googleapis.com/v1beta/files/one', headers={'x-goog-api-key': 'k1'}, timeout=30)

    def test_vocabulary_is_normalized_validated_and_persisted_once_for_the_system(self):
        s = MemoryStore()
        self.assertEqual(voice.save_vocabulary(s, [' Taskuary ', 'taskuary', 'Payworth']), ['Taskuary', 'Payworth'])
        self.assertEqual(voice.vocabulary(s), ['Taskuary', 'Payworth'])
        with self.assertRaises(ValueError): voice.save_vocabulary(s, ['six word phrases are not accepted here'])
        with self.assertRaises(ValueError): voice.save_vocabulary(s, ['x' * 51])
        with self.assertRaises(ValueError): voice.save_vocabulary(s, [f'term {i}' for i in range(101)])

    def test_the_test_clip_is_a_second_of_silence_through_the_real_endpoint(self):
        s = _voice_store('groq_stt')
        wav = voice.silence_wav()
        self.assertEqual(wav[:4], b'RIFF'); self.assertGreater(len(wav), 30000)
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': ''})):
            self.assertIn('transcription works', voice.test(s, s.get_connector_by_type('groq_stt', with_secret=True)))

    def test_note_body_is_the_transcript_or_the_honest_placeholder(self):
        s = MemoryStore()
        body, ok, why = voice.note_body(s, b'x', 'audio/ogg', 'v.ogg', 7, 'WhatsApp')
        self.assertFalse(ok); self.assertTrue(voice.is_placeholder(body)); self.assertIn('(7s) from WhatsApp', body); self.assertIn(VOICE, body)
        s = _voice_store('groq_stt')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'please call the vendor back'})):
            body, ok, _ = voice.note_body(s, b'x', 'audio/ogg', 'v.ogg', 7, 'WhatsApp')
        self.assertTrue(ok); self.assertTrue(body.startswith('please call the vendor back')); self.assertIn('transcribed by Groq (Whisper)', body)
        self.assertFalse(voice.is_placeholder(body))


class FunnelTests(unittest.TestCase):
    def _wa(self, s):
        cid = s.get_connector_by_type('whatsapp')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1}, 'o')
        # WhatsApp has no catch-all - a paired account sees every chat its owner is in - so the
        # chat this test feeds is named, the way a real install names one (2026-09-17)
        s.save_source({'Channel': 'whatsapp', 'Address': '155@s.whatsapp.net', 'ConnectorId': cid, 'Active': 1}, 'o')
        return s.get_connector_by_type('whatsapp', with_secret=True)

    def test_a_whatsapp_voice_note_lands_even_with_nothing_to_transcribe_it(self):
        s = MemoryStore(); c = self._wa(s)
        with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as f: f.write(b'OggS voice bytes'); path = f.name
        try:
            feed = {'seq': 1, 'messages': [{'seq': 1, 'id': 'v1', 'jid': '155@s.whatsapp.net', 'name': 'Marcus', 'text': '',
                                            'audio': path, 'mime': 'audio/ogg; codecs=opus', 'seconds': 9, 'voice': True, 'ts': 1755700000}]}
            with mock.patch.object(messengers, '_wa', lambda c_, p, body=None: feed):
                n = messengers.poll_whatsapp(s, c, s.list_sources(), llm=lambda *a: '{"intent": "task", "why": "t"}')
        finally: os.unlink(path)
        self.assertEqual(n, 1)
        m = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]
        self.assertTrue(voice.is_placeholder(m['BodyText'])); self.assertEqual(m['Status'], 'feed')   # shown, not a task, never skipped
        self.assertIn('voice note - not transcribed', s._rows('SELECT * FROM route ORDER BY RouteId DESC')[0]['Reason'])
        atts = s.list_attachments(m['MessageId'])
        self.assertEqual((len(atts), atts[0]['ContentType']), (1, 'audio/ogg')); self.assertTrue(atts[0]['Path'])
        # a connector arrives later: one click transcribes what was kept
        s.save_connector({'ConnectorId': s.get_connector_by_type('groq_stt')['ConnectorId'], 'Active': 1, 'Secret': 'k'}, 'o')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'the export is broken again'})):
            out = voice.transcribe_message(s, m['MessageId'])
        self.assertEqual(out['text'], 'the export is broken again')
        self.assertTrue(s.get_message(m['MessageId'])['BodyText'].startswith('the export is broken again'))

    def test_a_transcribed_voice_note_goes_through_triage_like_text(self):
        s = _voice_store('groq_stt'); c = self._wa(s)
        with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as f: f.write(b'OggS'); path = f.name
        try:
            feed = {'seq': 1, 'messages': [{'seq': 1, 'id': 'v2', 'jid': '155@s.whatsapp.net', 'name': 'Marcus', 'text': '',
                                            'audio': path, 'mime': 'audio/ogg', 'seconds': 4, 'ts': 1755700000}]}
            with mock.patch.object(messengers, '_wa', lambda c_, p, body=None: feed), \
                 mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'the importer crashes on the payroll file'})):
                messengers.poll_whatsapp(s, c, s.list_sources(), llm=lambda *a: '{"intent": "task", "kind": "coding", "why": "t"}')
        finally: os.unlink(path)
        m = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]
        self.assertTrue(m['BodyText'].startswith('the importer crashes')); self.assertEqual(m['Status'], 'routed'); self.assertTrue(m['TaskId'])

    def test_the_mic_posts_raw_bytes_and_gets_text(self):
        with mock.patch.object(voice, 'transcribe', return_value={'text': 'queue the payroll fix', 'provider': 'groq_stt', 'model': 'w'}) as t:
            r = c_api.post('/api/voice/transcribe', content=b'webm bytes', headers={'content-type': 'audio/webm;codecs=opus'})
        self.assertEqual((r.status_code, r.json()['text']), (200, 'queue the payroll fix'))
        self.assertEqual((t.call_args[0][2], t.call_args[0][3]), ('audio/webm', 'clip.webm'))
        self.assertIs(t.call_args[1].get('mic'), True)        # the mic's clip may fall to the computer's own recogniser
        self.assertEqual(c_api.post('/api/voice/transcribe', content=b'').status_code, 422)
        with mock.patch.object(voice, 'transcribe', side_effect=RuntimeError(voice.NO_CONNECTOR)):
            r = c_api.post('/api/voice/transcribe', content=b'x', headers={'content-type': 'audio/webm'})
        self.assertEqual(r.status_code, 409); self.assertIn(VOICE, r.json()['detail'])
        self.assertIn('ready', c_api.get('/api/voice/status').json())

    def test_voice_vocabulary_api_is_shared_validated_and_audited(self):
        s = MemoryStore()
        with mock.patch.object(server, 'store', s):
            r = c_api.put('/api/voice/vocabulary', json={'terms': [' Taskuary ', 'Payworth', 'taskuary']})
            self.assertEqual(r.json(), {'terms': ['Taskuary', 'Payworth'], 'limit': 100})
            self.assertEqual(c_api.get('/api/voice/vocabulary').json()['terms'], ['Taskuary', 'Payworth'])
            self.assertEqual(c_api.get('/api/voice/status').json()['vocabulary'], ['Taskuary', 'Payworth'])
            self.assertEqual(s._rows("SELECT Action FROM audit WHERE Action='voice_vocabulary'")[0]['Action'], 'voice_vocabulary')
            self.assertEqual(c_api.put('/api/voice/vocabulary', json={'terms': ['x' * 51]}).status_code, 422)


class VoiceToTheAssistantTests(unittest.TestCase):
    """The owner, 2026-09-24: "i sent whatsapp voice note to taskuary ... nothing came through to the assistant".
    A note in the Assistant's own chat had no text for the interceptors and was not an inbound source, so it was
    dropped without a trace. It is heard first now, and the words reach the Assistant as if typed."""
    ME = '15550100100@s.whatsapp.net'

    def _setup(self, s):
        cid = s.get_connector_by_type('whatsapp')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'ConfigJson': json.dumps({'assistant_chat': self.ME})}, 'o')
        return s.get_connector_by_type('whatsapp', with_secret=True)

    def _feed(self, path):
        return {'seq': 1, 'messages': [{'seq': 1, 'id': 'v9', 'jid': self.ME, 'fromMe': True, 'text': '', 'audio': path,
                                        'mime': 'audio/ogg', 'seconds': 17, 'ptt': True, 'ts': 1755700000}]}

    def test_a_voice_note_in_the_assistant_chat_reaches_the_assistant_as_words(self):
        from taskuary import remote_assistant
        s = _voice_store('groq_stt'); c = self._setup(s)
        with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as f: f.write(b'OggS'); path = f.name
        heard = []
        try:
            with mock.patch.object(messengers, '_wa', lambda c_, p, body=None: self._feed(path)), \
                 mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'walk me through my tasks'})), \
                 mock.patch.object(remote_assistant, 'intercept', lambda store, ch, jid, text, **kw: heard.append((jid, text)) or True):
                messengers.poll_whatsapp(s, c, s.list_sources())
        finally: os.unlink(path)
        self.assertEqual(heard, [(self.ME, 'walk me through my tasks')])

    def test_one_it_cannot_hear_says_so_in_the_chat(self):
        from taskuary import remote_assistant
        s = MemoryStore(); c = self._setup(s)                       # no voice connector at all
        with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as f: f.write(b'OggS'); path = f.name
        said, heard = [], []
        try:
            with mock.patch.object(messengers, '_wa', lambda c_, p, body=None: self._feed(path)), \
                 mock.patch.object(remote_assistant, 'send', lambda store, ch, jid, text, cid=None: said.append(text)), \
                 mock.patch.object(remote_assistant, 'intercept', lambda *a, **kw: heard.append(a) or True):
                messengers.poll_whatsapp(s, c, s.list_sources())
        finally: os.unlink(path)
        self.assertEqual(heard, [])
        self.assertEqual(len(said), 1)
        self.assertIn('could not hear that voice note', said[0])


class TelegramVoiceToTheAssistantTests(unittest.TestCase):
    """The owner, 2026-10-02: "yes fix the transcribe thing for telegram" - a Telegram voice note to the Assistant chat
    was dropped, the interceptor reading text only. It is heard first now, through the same transcriber as WhatsApp."""
    ME, TOKEN = '4242', '123:secret-bot-token'

    def _setup(self, s):
        cid = s.get_connector_by_type('telegram')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': self.TOKEN, 'ConfigJson': json.dumps({'assistant_chat': self.ME})}, 'o')
        return s.get_connector_by_type('telegram', with_secret=True)

    def _tg(self, token, method, **kw):
        if method == 'getUpdates':
            return [{'update_id': 7, 'message': {'message_id': 31, 'chat': {'id': int(self.ME), 'type': 'private'},
                                                 'from': {'id': int(self.ME), 'first_name': 'Alex'},
                                                 'voice': {'file_id': 'f1', 'duration': 4, 'mime_type': 'audio/ogg'}}}]
        if method == 'getFile': return {'file_path': 'voice/file_1.oga'}
        return {}

    def test_a_voice_note_in_the_assistant_chat_reaches_the_assistant_as_words(self):
        from taskuary import remote_assistant
        s = _voice_store('groq_stt'); c = self._setup(s)
        heard = []
        with mock.patch.object(messengers, 'tg', self._tg), \
             mock.patch.object(messengers.requests, 'get', return_value=types.SimpleNamespace(content=b'OggS', raise_for_status=lambda: None)), \
             mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'walk me through my tasks'})), \
             mock.patch.object(remote_assistant, 'enabled', return_value=True), \
             mock.patch.object(remote_assistant, 'intercept', lambda store, ch, chat, text, **kw: heard.append((ch, chat, text)) or True):
            messengers.poll_telegram(s, c, s.list_sources())
        self.assertEqual(heard, [('telegram', self.ME, 'walk me through my tasks')])

    def test_one_it_cannot_hear_says_so_in_the_chat_and_never_logs_the_token(self):
        from taskuary import remote_assistant
        s = MemoryStore(); c = self._setup(s)                       # no voice connector at all
        said, heard = [], []
        with mock.patch.object(messengers, 'tg', self._tg), \
             mock.patch.object(messengers.requests, 'get', return_value=types.SimpleNamespace(content=b'OggS', raise_for_status=lambda: None)), \
             mock.patch.object(remote_assistant, 'enabled', return_value=True), \
             mock.patch.object(remote_assistant, 'send', lambda store, ch, chat, text, cid=None: said.append((ch, text))), \
             mock.patch.object(remote_assistant, 'intercept', lambda *a, **kw: heard.append(a) or True):
            messengers.poll_telegram(s, c, s.list_sources())
        self.assertEqual(heard, [])
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0][0], 'telegram')
        self.assertIn('could not hear that voice note', said[0][1])
        # ...and a download that fails names no token in the log
        with mock.patch.object(messengers, 'tg', self._tg), \
             mock.patch.object(messengers.requests, 'get', side_effect=RuntimeError(f'bad url https://x/file/bot{self.TOKEN}/v.oga')), \
             mock.patch.object(messengers.logger, 'warning') as warned:
            self.assertIsNone(messengers._tg_file(self.TOKEN, {'file_id': 'f1'}, 'voice.ogg'))
        self.assertNotIn(self.TOKEN, str(warned.call_args))

    def test_a_note_in_a_chat_that_is_not_the_assistants_is_never_transcribed(self):
        from taskuary import remote_assistant
        s = _voice_store('groq_stt'); c = self._setup(s)
        with mock.patch.object(messengers, 'tg', self._tg), \
             mock.patch.object(messengers.requests, 'get', return_value=types.SimpleNamespace(content=b'OggS', raise_for_status=lambda: None)), \
             mock.patch.object(voice.requests, 'post') as stt, \
             mock.patch.object(remote_assistant, 'enabled', return_value=False):
            messengers.poll_telegram(s, c, s.list_sources())
        stt.assert_not_called()


def _wav(amp=0, seconds=1.0, rate=16000):
    import io, math, struct, wave
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b''.join(struct.pack('<h', int(amp * math.sin(i / 8))) for i in range(int(rate * seconds))))
    return b.getvalue()


def _gateway_store(cfg=None):
    s = _voice_store('hipaa_ai', secret='code1')
    s.save_connector({'ConnectorId': s.get_connector_by_type('hipaa_ai')['ConnectorId'],
                      'ConfigJson': json.dumps(cfg or {'base_url': 'https://gw.example'})}, 'o')
    return s


class HipaaGatewayHears(unittest.TestCase):
    """The owner, 2026-11-09: "the voice thing does still not work on windows????" - a client whose only AI is the HIPAA AI card got no
    words from the mic. Its gateway lists only chat models; a Gemini behind it takes the clip as an input_audio part."""
    def setUp(self): voice._GW_MODEL.clear()
    def chat(self, text): return R(200, {'choices': [{'message': {'content': text}}]})

    def test_the_card_is_the_voice_when_it_is_the_only_ai(self):
        s = _gateway_store()
        self.assertEqual(voice.pick(s)['Type'], 'hipaa_ai')
        with mock.patch.object(voice, 'builtin', return_value=None): self.assertEqual((voice.ready(s)['ready'], voice.ready(s)['label']), (True, 'HIPAA AI'))
        s.save_connector({'ConnectorId': s.get_connector_by_type('groq_stt')['ConnectorId'], 'Active': 1, 'Secret': 'k'}, 'o')
        self.assertEqual(voice.pick(s)['Type'], 'groq_stt', 'a voice card set up on purpose still wins')

    def test_the_voice_card_he_chose_hears_him_and_another_only_while_it_cannot(self):
        "The owner, 2026-12-30: Deepgram connected, and Groq heard him - \"it should be choosable instead of groq\"."
        s = _gateway_store(); cid = {t: s.get_connector_by_type(t)['ConnectorId'] for t in ('groq_stt', 'deepgram')}
        for i in cid.values(): s.save_connector({'ConnectorId': i, 'Active': 1, 'Secret': 'k'}, 'o')
        self.assertEqual(voice.pick(s)['Type'], 'groq_stt')
        for t in voice.VOICE_TYPES:
            i = s.get_connector_by_type(t)['ConnectorId']; s.save_connector({'ConnectorId': i, 'Active': 1, 'Secret': 'k'}, 'o'); s.set_setting('voice_ai', f'connector:{i}', 'owner')
            self.assertEqual((voice.pick(s)['Type'], voice.ready(s)['cid']), (t, i))
        s.set_setting('voice_ai', f"connector:{cid['deepgram']}", 'owner'); s.save_connector({'ConnectorId': cid['deepgram'], 'Active': 0}, 'o')
        self.assertNotEqual(voice.pick(s)['Type'], 'deepgram', 'switched off, his voice is still heard')

    def test_a_card_without_its_code_is_not_offered(self):
        s = MemoryStore(); s.save_connector({'ConnectorId': s.get_connector_by_type('hipaa_ai')['ConnectorId'], 'Active': 1}, 'o')
        self.assertIsNone(voice.pick(s))

    def test_the_clip_rides_one_chat_message_to_the_gateways_own_model(self):
        "No model is picked off its name (the owner, 2026-12-02): a gateway that says nothing of audio hears on its own model, its alias."
        s = _gateway_store(); clip = b'\x1aE\xdf\xa3webm-bytes'
        models = R(200, {'data': [{'id': 'claude-x'}, {'id': 'gemini-pro'}, {'id': 'gemini-flash'}, {'id': 'hipaa-ai'}]})
        with mock.patch.object(voice.requests, 'get', return_value=models) as g, \
             mock.patch.object(voice.requests, 'post', return_value=self.chat(' Send the invoice by Friday. ')) as p:
            out = voice.transcribe(s, clip, 'audio/webm;codecs=opus', 'clip.webm', mic=True, level=.2, seconds=3)
        self.assertEqual(out, {'text': 'Send the invoice by Friday.', 'provider': 'hipaa_ai', 'model': 'hipaa-ai'})
        self.assertEqual(g.call_args[0][0], 'https://gw.example/v1/model/info')
        self.assertEqual(p.call_args[0][0], 'https://gw.example/v1/chat/completions', 'the audio goes to the card\'s own gateway only')
        headers = p.call_args[1]['headers']
        self.assertEqual(headers['Authorization'], 'Bearer code1')
        self.assertEqual(headers['User-Agent'], 'Taskuary/1 (voice; primary)')
        self.assertIn('tq.feature.voice', headers['x-litellm-tags'])
        body = p.call_args[1]['json']; parts = body['messages'][0]['content']
        self.assertEqual((body['model'], body['temperature'], parts[0]['type']), ('hipaa-ai', 0, 'text'))
        self.assertIn(voice.NO_SPEECH, parts[0]['text'])
        self.assertEqual(parts[1], {'type': 'input_audio', 'input_audio': {'data': base64.b64encode(clip).decode(), 'format': 'webm'}})

    def test_a_named_voice_model_and_the_sentinel(self):
        s = _gateway_store({'base_url': 'https://gw.example/v1', 'voice_model': 'g-voice'})
        with mock.patch.object(voice.requests, 'get') as g, mock.patch.object(voice.requests, 'post', return_value=self.chat('[no speech]')) as p:
            out = voice.transcribe(s, _wav(8000), 'audio/wav')
        g.assert_not_called(); self.assertEqual((out['text'], out['model']), ('', 'g-voice'))
        self.assertEqual(p.call_args[1]['json']['messages'][0]['content'][1]['input_audio']['format'], 'wav')

    def info(self, *hear):
        rows = [{'model_name': m, 'model_info': {'mode': 'chat', 'supports_audio_input': m in hear}} for m in
                ('gemini-3.8-flash', 'claude-sonnet-5-5', 'gemini-4-hydrogen', 'gemini-4-neon', 'hipaa-ai')]
        return R(200, {'data': rows + [{'model_name': 'hipaa-image', 'model_info': {'mode': 'image_generation'}}]}, {'Content-Type': 'application/json'})

    def test_voice_alias_is_scoped_to_the_access_code_and_refreshes(self):
        cfg = {'base_url': 'https://gw.example'}
        with mock.patch('taskuary.llm.audio_models', side_effect=[['hipaa-ai', 'hipaa-voice'], ['hipaa-ai'], ['hipaa-voice']]), \
             mock.patch.object(voice.time, 'monotonic', return_value=1) as clock:
            pick = lambda key: voice._gateway_model(cfg, cfg['base_url'], key)
            self.assertEqual(pick('a'), 'hipaa-voice')
            self.assertEqual(pick('b'), 'hipaa-ai')
            self.assertEqual(pick('b'), 'hipaa-ai')
            clock.return_value = 302
            self.assertEqual(pick('b'), 'hipaa-voice')

    def test_the_card_own_model_hears_at_low_effort_when_the_gateway_says_it_takes_audio(self):
        "2026-11-25: a dictation took 149.5 s on the first 'flash' listed, thinking up to 1,535 tokens; the card's own model at low answers in 2-4 s"
        hear = ('gemini-3.8-flash', 'gemini-4-hydrogen', 'gemini-4-neon', 'hipaa-ai')
        for own, want in (('gemini-4-hydrogen@low', 'gemini-4-hydrogen'), ('gemini-4-neon', 'gemini-4-neon'),
                          ('claude-sonnet-5-5', 'gemini-3.8-flash'), ('', 'hipaa-ai')):     # ...one that does not hear: the first the gateway says hears
            voice._GW_MODEL.clear()
            s = _gateway_store({'base_url': 'https://gw.example', 'model': own})
            with mock.patch.object(voice.requests, 'get', return_value=self.info(*hear)) as g, \
                 mock.patch.object(voice.requests, 'post', return_value=self.chat('Book the room for Monday.')) as p:
                out = voice.transcribe(s, b'webm', 'audio/webm', level=.2, seconds=3)
            self.assertEqual((out['model'], p.call_args[1]['json']['model']), (want, want), own)
            self.assertEqual(p.call_args[1]['json']['reasoning_effort'], 'low')
            self.assertEqual([c[0][0] for c in g.call_args_list], ['https://gw.example/v1/model/info'])
            self.assertEqual(p.call_args[1]['timeout'][0], voice.CONNECT, 'a dead route is given up on in seconds')

    def test_a_gateway_that_refuses_the_effort_is_asked_once_more_without_it(self):
        s = _gateway_store({'base_url': 'https://gw.example', 'voice_model': 'g'})
        with mock.patch.object(voice.requests, 'post', side_effect=[R(400, {'error': 'reasoning_effort is not supported'}), self.chat('Call Erin.')]) as p:
            out = voice.transcribe(s, b'webm', 'audio/webm', level=.2, seconds=3)
        self.assertEqual((out['text'], p.call_count), ('Call Erin.', 2))
        self.assertNotIn('reasoning_effort', p.call_args[1]['json'])

    def test_gateway_does_not_send_the_same_recording_again_while_waiting(self):
        s = _gateway_store({'base_url': 'https://gw.example', 'voice_model': 'g'})
        with mock.patch.object(voice, '_hedged', side_effect=AssertionError('duplicate audio call')), \
             mock.patch.object(voice.requests, 'post', return_value=self.chat('Fine.')) as p:
            voice.transcribe(s, b'webm', 'audio/webm', level=.2, seconds=3)
        self.assertEqual(p.call_count, 1)

    def test_a_refused_code_says_so(self):
        s = _gateway_store({'base_url': 'https://gw.example', 'voice_model': 'g'})
        with mock.patch.object(voice.requests, 'post', return_value=R(401, {'error': 'no'})):
            with self.assertRaises(RuntimeError) as e: voice.transcribe(s, b'x', 'audio/webm', level=.2, seconds=2)
        self.assertIn('HIPAA AI 401 - the key was refused', str(e.exception))


class SilenceIsNotInventedIntoWords(unittest.TestCase):
    "Groq said 'www.fema.org' and Gemini whole sentences for a silent clip: a silent clip is never sent."
    def test_silent_short_or_quiet_clips_are_not_sent(self):
        s = _voice_store('groq_stt')
        with mock.patch.object(voice.requests, 'post') as p:
            for data, mime, kw in ((_wav(0, 2), 'audio/wav', {}), (_wav(60, 2), 'audio/wav', {}), (_wav(8000, .2), 'audio/wav', {}),
                                   (b'webm', 'audio/webm', {'level': .001, 'seconds': 4}), (b'webm', 'audio/webm', {'level': .3, 'seconds': .1})):
                self.assertEqual(voice.transcribe(s, data, mime, mic=True, **kw), {'text': '', 'provider': 'groq_stt', 'model': None, 'silent': True})
        p.assert_not_called()

    def test_speech_goes_through_and_unmeasured_clips_are_not_blocked(self):
        s = _voice_store('groq_stt')
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'hi'})) as p:
            for data, mime, kw in ((_wav(8000, 1), 'audio/wav', {}), (b'webm', 'audio/webm', {'level': .05, 'seconds': 2}), (b'OggS', 'audio/ogg', {})):
                self.assertEqual(voice.transcribe(s, data, mime, **kw)['text'], 'hi')
        self.assertEqual(p.call_count, 3)

    def test_the_route_passes_the_browsers_measure(self):
        s = _voice_store('groq_stt')
        with mock.patch.object(server, 'store', s), mock.patch.object(voice.requests, 'post') as p:
            r = c_api.post('/api/voice/transcribe', content=b'webm', headers={'Content-Type': 'audio/webm', 'X-Voice-Level': '0.0005', 'X-Voice-Seconds': '3'})
        self.assertEqual((r.status_code, r.json()['text'], r.json()['silent']), (200, '', True)); p.assert_not_called()


class FixIsAButton(unittest.TestCase):
    "The owner, 2026-11-09: 'just request the permission like a normal app' - the mic's fix opens Windows' own page, on this computer only."
    def test_the_page_opens_here_and_never_for_another_device(self):
        with mock.patch.object(server.sys, 'platform', 'win32'), mock.patch('taskuary.spawn.bare') as sf, \
             mock.patch.object(server, '_is_loopback', return_value=True):
            self.assertEqual(c_api.post('/api/voice/open-settings', params={'which': 'speech'}).json(), {'opened': 'speech'})
            sf.assert_called_once_with(['explorer.exe', 'ms-settings:privacy-speech'], outlive=True)     # the owner's Settings, not tied to the app
            self.assertEqual(c_api.post('/api/voice/open-settings', params={'which': 'calc'}).status_code, 422)
        with mock.patch.object(server.sys, 'platform', 'win32'), mock.patch('taskuary.spawn.bare') as sf, \
             mock.patch.object(server, '_is_loopback', return_value=False):
            self.assertEqual(c_api.post('/api/voice/open-settings', params={'which': 'microphone'}).status_code, 409); sf.assert_not_called()


class LocalWhisperCard(unittest.TestCase):
    def test_local_whisper_without_faster_whisper_offers_the_cards_install_button(self):
        from taskuary.deps import Missing
        with mock.patch.dict(sys.modules, {'faster_whisper': None}), self.assertRaises(Missing) as e:
            voice._local({}, b'x', 'a.webm')
        self.assertEqual(e.exception.package, 'faster_whisper')


class TinyAsrCard(unittest.TestCase):
    """The owner, 2026-12-30: a card that hears on this computer. The library and its models are stood in; what is ours is held."""
    def test_a_voice_note_goes_through_the_card_with_its_language_and_his_vocabulary(self):
        heard, s = [], _voice_store('tinyasr', secret=None); voice.save_vocabulary(s, ['Erin Blake'])
        class Ear:
            def __init__(self, name): heard.append(name)
            def hear(self, pcm, lang, terms): heard.append((pcm, lang, list(terms))); return 'Ask Erin Blake.'
        with mock.patch.object(voice.tinyasr, 'Ear', Ear), mock.patch.object(voice.tinyasr, 'samples', return_value=b'pcm'), mock.patch.dict(voice.tinyasr._READY, clear=True):
            out = voice.transcribe(s, b'OggS', 'audio/ogg', 'note.ogg'); voice.transcribe(s, b'OggS', 'audio/ogg', 'note.ogg')
        self.assertEqual((out['text'], out['provider'], out['model']), ('Ask Erin Blake.', 'tinyasr', 'TinyASR en-es-it-pt'))
        self.assertEqual(heard, ['en-es-it-pt'] + [(b'pcm', 'en', ['Erin Blake'])] * 2, 'the model is loaded once')

    def test_each_language_finds_its_model_and_one_it_lacks_is_said(self):
        self.assertEqual([voice.tinyasr.model_for(x) for x in ('en', 'es', 'FR', 'he', 'pt-BR')], ['en-es-it-pt', 'en-es-it-pt', 'fr-de', 'he', 'en-es-it-pt'])
        with self.assertRaisesRegex(RuntimeError, "no model for language 'xx'"): voice.tinyasr.model_for('xx')

    def test_a_file_that_is_not_the_pinned_one_is_never_kept_or_used(self):
        import hashlib, tempfile
        from pathlib import Path
        good, sha = b'model', hashlib.sha1(b'blob 5\0model').hexdigest()
        with tempfile.TemporaryDirectory() as d, mock.patch('taskuary.config.home', return_value=Path(d)):
            answer = lambda b: mock.patch.object(voice.tinyasr.requests, 'get', return_value=types.SimpleNamespace(content=b, raise_for_status=lambda: None))
            with answer(b'other'), self.assertRaisesRegex(RuntimeError, 'damaged'): voice.tinyasr._file('models/x', sha)
            self.assertEqual(list(Path(d).rglob('*.*')), [])
            with answer(good) as get: self.assertEqual((voice.tinyasr._file('models/x', sha), voice.tinyasr._file('models/x', sha), get.call_count), (good, good, 1))
            next(p for p in Path(d).rglob('*') if p.is_file()).write_bytes(b'broken')
            with answer(good): self.assertEqual(voice.tinyasr._file('models/x', sha), good, 'one damaged on disk comes down again')


class HintIsNotHeard(unittest.TestCase):
    """The owner, 2026-11-24: a silent voice note from the phone (ogg/opus - no loudness the gate can measure) came in as the shared vocabulary
    and nothing else: the recogniser handed the silence back as the very terms we biased it with. Our own hint is never his words."""
    def test_a_transcript_of_only_our_vocabulary_is_silence_and_one_with_a_word_of_its_own_is_kept(self):
        s = _voice_store('groq_stt'); voice.save_vocabulary(s, ['Northwind', 'Erin Blake', 'Payworth', 'PTO'])
        for said, kept in (('Northwind, Erin Blake, Payworth, PTO', ''), ('Northwind Erin Blake.', ''), ('[no speech]', ''),
                           ('Ask Erin Blake about the Payworth invoice.', 'Ask Erin Blake about the Payworth invoice.')):
            with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': said})):
                self.assertEqual(voice.transcribe(s, b'OggS', 'audio/ogg', 'note.ogg')['text'], kept, said)
        with mock.patch.object(voice.requests, 'post', return_value=R(200, {'text': 'Northwind, Erin Blake, Payworth, PTO'})):
            self.assertTrue(voice.note_body(s, b'OggS', 'audio/ogg', 'note.ogg')[0].startswith('(nothing audible)'))


def test_the_page_offers_every_voice_card_that_is_on_and_says_which_one_hears_him():
    from taskuary import aidefaults, config
    s = MemoryStore(); cid = {t: s.get_connector_by_type(t)['ConnectorId'] for t in ('groq_stt', 'deepgram')}
    assert voice.slot(s) == {'value': '', 'options': [], 'runs': ''}
    for i in cid.values(): s.save_connector({'ConnectorId': i, 'Active': 1, 'Secret': 'k'}, 'o')
    s.set_setting('voice_ai', f"connector:{cid['deepgram']}", 'owner'); got = aidefaults.state(s, config.load())['voice']
    assert got['value'] == f"connector:{cid['deepgram']}" and got['runs'] == 'Deepgram' and len(got['options']) == 2 and all(o['ready'] for o in got['options'])

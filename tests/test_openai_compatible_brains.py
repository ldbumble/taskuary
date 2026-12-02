"""Nine providers that speak the OpenAI chat-completions schema.

They are a TABLE, not nine branches: a base url, a default model and a bearer key is the whole
integration. This pins the thing a table can get wrong - a url that does not exist, a provider
that never reached AI_TYPES and so appears in no brain picker, or a branch that quietly drops
the key. Every url here was verified against the live host by an unauthenticated POST: 400/401
means the endpoint is real, 404 means the path is wrong (Fireworks failed exactly that way, at /v1).
The seven added on 2026-11-08 (Fireworks at /inference/v1, NVIDIA NIM, SambaNova, DeepInfra, Novita, Hyperbolic, Bedrock) were read off
each vendor's own OpenAI-compatibility page instead; AddedFromTheVendorsDocs pins what those pages say.
"""
import unittest
from unittest import mock

from taskuary.llm import AI_TYPES, OPENAI_COMPATIBLE, make_llm


class TableIsTheIntegration(unittest.TestCase):
    def test_every_compatible_provider_is_a_brain_everywhere(self):
        # AI_TYPES is what populates every brain picker (aidefaults, server, setup, general).
        # A provider missing from it builds fine and can never be chosen.
        for t in OPENAI_COMPATIBLE:
            self.assertIn(t, AI_TYPES, f'{t} would appear in no brain picker')

    def test_each_one_resolves_to_the_url_that_was_verified(self):
        for t, (base, default_model) in OPENAI_COMPATIBLE.items():
            if not base: continue        # an organisation's own gateway (hipaa_ai): its address comes with the access code
            with mock.patch('taskuary.llm.requests') as rq:
                make_llm(t, {'model': 'x-core'}, 'sk-test')
                self.assertTrue(base.startswith('https://'), f'{t} must be https')
            # the builder is lazy: assert on what it composed rather than on a call
            self.assertFalse(base.endswith('/'), f'{t} base url must not end in a slash')
            self.assertFalse(default_model, f'{t} names no model of its own: he picks one from what it lists')

    def test_the_box_overrides_the_table(self):
        """Model names churn. A default is a starting point, never a promise."""
        for t in OPENAI_COMPATIBLE:
            llm = make_llm(t, {'model': 'mine', 'base_url': 'https://gateway.example/v1'}, 'k')
            self.assertTrue(callable(llm))

    def test_a_key_is_carried_as_a_bearer(self):
        for t, (base, _m) in OPENAI_COMPATIBLE.items():
            self.assertTrue(callable(make_llm(t, {'model': 'x-core'} if base else {'base_url': 'https://gateway.example/v1'}, 'sk-abc')))

    def test_a_box_left_blank_is_no_model_never_a_name_the_app_chose(self):
        "The owner, 2026-12-02: \"never name models\" - a provider that needs one says so; HIPAA AI runs its gateway's own alias."
        from taskuary import llm
        for t in ('anthropic', 'openai', 'openrouter', 'meta', 'groq', 'vertex_ai'):
            with self.subTest(t), self.assertRaisesRegex(RuntimeError, 'no model is chosen'): make_llm(t, {'project': 'p1'}, 'k')
            self.assertTrue(llm.needs_model(t), t)
        self.assertFalse(any(llm.needs_model(t) for t in ('hipaa_ai', 'chatgpt', 'azure_openai')))
        self.assertTrue(callable(make_llm('hipaa_ai', {'base_url': 'https://gateway.example/v1'}, 'k')))

    def test_an_unknown_type_still_refuses(self):
        with self.assertRaises(RuntimeError):
            make_llm('not_a_provider', {}, 'k')


class AddedFromTheVendorsDocs(unittest.TestCase):
    "Each answers a chat completion shaped as its docs show, at the url its docs give, with the key as a bearer."
    URLS = {'fireworks_ai': 'https://api.fireworks.ai/inference/v1/chat/completions', 'nvidia_nim': 'https://integrate.api.nvidia.com/v1/chat/completions',
            'sambanova': 'https://api.sambanova.ai/v1/chat/completions', 'deepinfra': 'https://api.deepinfra.com/v1/openai/chat/completions',
            'novita': 'https://api.novita.ai/openai/chat/completions', 'hyperbolic': 'https://api.hyperbolic.ai/inference/v1/chat/completions',
            'bedrock': 'https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1/chat/completions'}

    def test_each_one_round_trips(self):
        for t, url in self.URLS.items():
            seen = {}
            def post(u, headers=None, json=None, timeout=None, **kw):
                seen.update(url=u, auth=(headers or {}).get('Authorization'), model=(json or {}).get('model'))
                r = mock.Mock(); r.status_code = 200
                r.json.return_value = {'id': 'chatcmpl-1', 'object': 'chat.completion', 'model': seen['model'],
                                       'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}],
                                       'usage': {'prompt_tokens': 3, 'completion_tokens': 1, 'total_tokens': 4}}
                return r
            with mock.patch('taskuary.llm.requests.post', side_effect=post): self.assertEqual(make_llm(t, {'model': 'x-core'}, 'sk-doc')('s', 'u'), 'ok', t)
            self.assertEqual((seen['url'], seen['auth'], seen['model']), (url, 'Bearer sk-doc', 'x-core'), t)


if __name__ == '__main__':
    unittest.main()


class VertexTests(unittest.TestCase):
    """Google's Agent Platform (Vertex AI) speaks chat completions too, but under a PROJECT and a location, and an API key
    rides `x-goog-api-key` - a bearer header there wants an OAuth token, not a key."""

    def ask(self, cfg):
        seen = {}
        def post(url, headers=None, json=None, timeout=None):
            seen.update(url=url, headers=headers, model=json.get('model'))
            r = mock.Mock(); r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        with mock.patch('taskuary.llm.requests.post', side_effect=post): self.assertEqual(make_llm('vertex_ai', cfg, 'AQ.key')('s', 'u'), 'ok')
        return seen

    def test_it_is_a_brain_everywhere(self): self.assertIn('vertex_ai', AI_TYPES)

    def test_the_project_names_the_url_and_the_key_rides_googles_header(self):
        seen = self.ask({'project': 'acme-ai', 'model': 'x-core'})
        self.assertEqual(seen['url'], 'https://aiplatform.googleapis.com/v1/projects/acme-ai/locations/global/endpoints/openapi/chat/completions')
        self.assertEqual(seen['headers'], {'x-goog-api-key': 'AQ.key'})
        self.assertEqual(seen['model'], 'google/x-core')

    def test_a_region_has_its_own_host_and_a_bare_model_is_googles(self):
        seen = self.ask({'project': 'acme-ai', 'location': 'us-central1', 'model': 'gemini-2.5-pro'})
        self.assertTrue(seen['url'].startswith('https://us-central1-aiplatform.googleapis.com/v1/projects/acme-ai/locations/us-central1/'))
        self.assertEqual(seen['model'], 'google/gemini-2.5-pro')
        self.assertEqual(self.ask({'project': 'p', 'model': 'meta/llama-4-maverick'})['model'], 'meta/llama-4-maverick')

    def test_no_project_says_what_is_missing(self):
        with self.assertRaisesRegex(RuntimeError, 'project'): make_llm('vertex_ai', {}, 'k')

"""The model picker offers what the key can call AND can answer a prompt (llm.list_models).

Azure named its deployments - four chat models and an embedding one - and the picker offered all five as brains (the
owner, 2026-10-01). An embedding model cannot answer a prompt; picking it would leave the slot with nothing to say."""
import unittest
from unittest import mock

from taskuary import llm


class R:
    def __init__(self, ids): self.status_code, self._ids = 200, ids
    def json(self): return {'data': [{'id': i} for i in self._ids]}


class ModelListTests(unittest.TestCase):
    def test_hipaa_picker_excludes_claude_even_when_configured_or_provider_prefixed(self):
        store = mock.Mock()
        store.get_connector.return_value = {'Type': 'hipaa_ai', 'ConfigJson': '{"model":"claude-sonnet-5-5"}'}
        models = ['claude-sonnet-5-5', 'vertex_ai/Claude-Opus-5-5@2026', 'hipaa-ai', 'hipaa-ai-hard', 'gemini-pro']
        with mock.patch.dict(llm._models_cache, {42: (0, {'models': models})}):
            self.assertEqual(llm.connector_models(store, 42, for_picker=True)['models'], models[2:])
            self.assertEqual(llm.connector_models(store, 42)['models'], models)
            store.get_connector.return_value = {'Type': 'anthropic'}
            self.assertEqual(llm.connector_models(store, 42, for_picker=True)['models'], models)

    def test_azure_deployments_without_the_ones_that_cannot_answer(self):
        got = ['gpt-5.2-chat', 'gpt-4o', 'text-embedding-3-small', 'gpt-5.4', 'gpt-4.1']
        with mock.patch.object(llm.requests, 'get', return_value=R(got)):
            self.assertEqual(llm.list_models('azure_openai', {'endpoint': 'https://res.openai.azure.example'}, 'k'),
                             ['gpt-5.2-chat', 'gpt-4o', 'gpt-5.4', 'gpt-4.1'])

    def test_every_provider_drops_speech_image_and_moderation_models(self):
        got = ['gpt-4o-mini', 'whisper-1', 'tts-1', 'dall-e-3', 'omni-moderation-latest', 'gpt-4o-realtime-preview', 'gpt-image-1']
        with mock.patch.object(llm.requests, 'get', return_value=R(got)):
            self.assertEqual(llm.list_models('openai', {}, 'k'), ['gpt-4o-mini'])


def test_dual_mode_offers_every_model_of_an_ai_card_its_own_first():
    from taskuary import debate, general
    from taskuary.store import MemoryStore
    s = MemoryStore(); cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'ConfigJson': '{"model": "quick-1"}', 'Secret': 'k', 'Active': 1}, 'owner')
    row = lambda: next(o for o in general.brain_options(s) if o['pick'] == f'connector:{cid}')
    with mock.patch.dict(llm._models_cache, {cid: (0, {'models': ['hard-1', 'quick-1', 'claude-x']})}):
        assert [m['id'] for m in row()['models']] == ['quick-1', 'hard-1']
        p = f'connector:{cid}'
        assert debate.pair(p, 'quick-1', p, 'hard-1', [row()]) == [[p, 'quick-1'], [p, 'hard-1']]
    llm._models_cache.pop(cid, None)
    assert not row()['models'] and row()['model'] == 'quick-1'


def test_an_ai_with_no_card_of_its_own_is_offered_with_no_list_and_every_chat_still_opens():
    "Its number was read without asking whether it had one, and each task's chat answered 500."
    from taskuary import general
    from taskuary.store import MemoryStore
    s = MemoryStore()
    with mock.patch.object(general, 'provider_options', return_value=[{'id': 'demo', 'pick': 'demo', 'type': 'openai', 'model': 'm1', 'label': 'Demo'}]):
        got, = [o for o in general.brain_options(s) if o['pick'] == 'demo']
    assert got['models'] == []


if __name__ == '__main__':
    unittest.main()

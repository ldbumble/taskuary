"""The schema the Settings page draws itself from (settings_schema.json) keeps every brain picker in one section: the how-tos once sent
you to "Settings → Triage & routing" for a brain that lived in "Triage & agents" (the 2026-10-11 copy audit)."""
import json, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'taskuary' / 'settings_schema.json'


class SettingsPathTests(unittest.TestCase):
    def test_schema_help_says_where_the_other_defaults_live(self):
        s = json.loads(SCHEMA.read_text(encoding='utf-8'))
        k = s['knobs']
        for key in ('triage_ai', 'default_brain'): self.assertEqual(k[key]['group'], k['concierge_ai']['group'])
        # one section now (U19, "Which AI does what"); sorting new mail is how the system works, never a switch (2026-12-04)
        self.assertNotIn('Triage & agents', s['groups']); self.assertNotIn('Triage & routing', s['groups'])
        self.assertNotIn('intent_classify_enabled', k)


if __name__ == '__main__':
    unittest.main()

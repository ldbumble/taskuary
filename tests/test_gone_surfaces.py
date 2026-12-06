"""THE SURFACES THAT ARE GONE (words.json's gone): words.jargon_in flags a removed surface named in a line - the model repeated
"it is on the Reports tab" to the owner (2026-10-19 UI walk) - and leaves ordinary English alone."""
import unittest
from taskuary import words


class GoneSurfaces(unittest.TestCase):

    def test_jargon_in_flags_them_as_written(self):
        self.assertEqual(words.jargon_in('it is on the Reports tab'), ['Reports tab'])
        self.assertEqual(words.jargon_in('the project timeline slipped'), [])
        self.assertEqual(words.noun('cli_agents'), 'AI CLI agents')
        self.assertTrue(words.name('ai_apps').endswith(words.noun('cli_agents')))


if __name__ == '__main__': unittest.main()

"""THE PLACES A SENTENCE SENDS THE OWNER (taskuary/words.json): every link is one the page opens, and no sentence the server
writes types its own "Settings → ..." path - one moved page was a dozen stale sentences, each spelled its own way."""
import unittest

from taskuary import words


class PlacesTests(unittest.TestCase):

    def test_a_place_is_asked_by_id(self):
        self.assertEqual(words.place('ai'), (words.name('ai'), words.href('ai')))
        self.assertTrue(words.link('mail').startswith(f"[{words.name('mail')}]("))
        self.assertEqual(words.link('later'), words.name('later'))              # no link: the bare name
        self.assertTrue(words.card('Exa').startswith(words.name('connections')))
        with self.assertRaises(KeyError): words.place('nowhere')


class JargonTests(unittest.TestCase):
    def test_the_list_finds_what_a_non_coder_must_never_read(self):
        found = words.jargon_in('The CLI opened a pull request with claude-sonnet-4-5 in the repo; the session ended.')
        self.assertEqual({w.lower() for w in found}, {'cli', 'pull request', 'claude-sonnet-4-5', 'repo', 'session'})
        self.assertEqual(words.jargon_in('Gail is waiting on the invoice - reply before Friday.'), [])
        # "pr" as letters in a word is not the jargon; "PR" written as such is
        self.assertEqual(words.jargon_in('a press release'), [])
        self.assertEqual(words.jargon_in('the PR is open'), ['PR'])

    def test_the_contract_lists_the_words_named(self):
        for w in ('CLI', 'repo', 'repository', 'PR', 'pull request', 'token', 'lane', 'brain', 'triage', 'harness', 'session',
                  'JSON', 'worktree', 'terminal', 'by triage', 'regular agent', 'coder'):
            self.assertIn(w, words.JARGON)


if __name__ == '__main__':
    unittest.main()

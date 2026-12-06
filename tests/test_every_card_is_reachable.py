"""A card that cannot spend its own credential is not connected, whatever the page says.

LinkedIn shipped this way (2026-09-22). The executor was written, the report types were in
REGISTRY, the card was seeded, the catalogue listed it - and three seams were missing, each of
which alone makes the connector useless:

  1. no entry in CONNECTION_OF, so the saved token never reached the executor. Every call
     answered "LinkedIn needs an access token" with the token sitting on the card.
  2. no entry in the Connections page's metadata, so the card opened with a Credentials step
     holding NO FIELDS - nowhere to type the token in the first place.
  3. no branch in test_connector, so Test answered "no test for connector type 'linkedin'".

None of them is visible from the executor's own tests, which is why they are checked here
instead: these assertions fail on the NEXT connector somebody wires up half way.
"""
import unittest

from taskuary import channels
from taskuary.reports import CARD_OF, CONNECTION_OF, resolve_cfg
from taskuary.store import MemoryStore

# Cards whose whole configuration is public: nothing to resolve, so no CONNECTION_OF entry.
KEYLESS = {'reader', 'coingecko', 'frankfurter', 'yahoo', 'sec_edgar', 'fred', 'screen',
           'handbook', 'knowledge', 'local_file', 'sqlite', 'rss', 'digest', 'evening_inbox',
           'automate'}


# Two executors that reach for their own card instead of taking a resolved cfg - Calendar reads
# whichever mailbox card carries the OAuth fields, and the Zoho report drives its own token
# refresh. They predate this guard; they are named rather than quietly skipped.
SELF_FETCHING = {'calendar', 'zoho_monthly_invoices', 'onedrive_save',
                 'google_drive_read', 'onedrive_read', 'office365_files_read'}   # the app's own Google / Microsoft sign-ins (apireads._token)   # onedrive_save reads the Outlook sign-in from the store itself (STORE_BACKED)


class ASavedSecretReachesItsExecutor(unittest.TestCase):
    def test_every_report_type_with_a_card_can_resolve_it(self):
        """CARD_OF says which card a report type spends. CONNECTION_OF is how it gets there, and
        a type named in one but not the other is a credential that goes nowhere."""
        missing = sorted(t for t, card in CARD_OF.items()
                         if card not in KEYLESS and t not in CONNECTION_OF and t not in SELF_FETCHING)
        self.assertEqual(missing, [], f'no CONNECTION_OF entry: {missing}')

    def test_the_secret_actually_arrives_under_the_name_the_executor_reads(self):
        """Not just present - resolved. A resolver pointed at the wrong card type returns {} and
        looks exactly like a card nobody has filled in."""
        s = MemoryStore()
        seen = {}
        for rtype, card in sorted(CARD_OF.items()):
            if card in KEYLESS or rtype not in CONNECTION_OF: continue
            c = s.get_connector_by_type(card)
            if not c: continue                      # a card with no seeded row is its own test
            if card not in seen:
                s.save_connector({'ConnectorId': c['ConnectorId'], 'Secret': f'sec-{card}',
                                  'Active': 1}, 'test')
                seen[card] = True
            cfg = resolve_cfg(s, {'type': rtype})
            self.assertIn(f'sec-{card}', cfg.values(),
                          f'{rtype} does not see the secret saved on its {card} card: {cfg}')


class EveryCardCanBeTested(unittest.TestCase):
    """Test is the only way an owner finds out a credential is wrong before a scheduled report
    comes back empty on Monday. A card with no branch says "no test for connector type" - which
    reads as a broken product, not a missing one."""

    def test_every_seeded_card_answers_its_test(self):
        """Each seeded card's Test, run for real with nothing filled in (the suite's network guard refuses every call out): it may fail for
        want of a credential, never for want of a branch - and a type with no branch is seen to say so, so the check cannot pass blind."""
        s = MemoryStore()
        unknown = s.save_connector({'Type': 'no_such_card', 'Name': 'Nothing', 'Active': 1}, 'test')
        no_branch = channels.test_connector(s, unknown)
        self.assertFalse(no_branch['ok'])
        missing = sorted(c['Type'] for c in s.list_connectors() if c['ConnectorId'] != unknown
                         and channels.test_connector(s, c['ConnectorId'])['detail'] == no_branch['detail'].replace('no_such_card', c['Type']))
        self.assertEqual(missing, [], f'no Test branch in channels.test_connector: {missing}')


if __name__ == '__main__':
    unittest.main()

"""Per-action authority: the read/write/admin ceiling on a connection, and the tool gate."""
import unittest

from taskuary import scopes
from taskuary.store import MemoryStore


class ScopeTableTests(unittest.TestCase):
    def test_levels_are_ordered_and_cumulative(self):
        self.assertLess(scopes.rank('read'), scopes.rank('write'))
        self.assertLess(scopes.rank('write'), scopes.rank('admin'))
        at_admin = scopes.actions_at('admin')
        for s in ('read', 'write'):
            self.assertTrue(set(scopes.actions_at(s)) <= set(at_admin), f'{s} not contained in admin')

    def test_unclassified_action_needs_write_not_read(self):
        """Fail closed: a verb nobody tagged must not sneak through a read-only connection."""
        self.assertEqual(scopes.needs('obliterate_everything'), 'write')
        self.assertFalse(scopes.allows({'Type': 'jira', 'Scope': 'read'}, 'obliterate_everything'))

    def test_remote_code_is_admin_and_a_query_is_not(self):
        self.assertEqual(scopes.needs('winrm'), 'admin')
        self.assertEqual(scopes.needs('mssql'), 'read')
        self.assertEqual(scopes.needs('mcp'), 'write')      # an MCP server exposes anything

    def test_scope_falls_back_to_the_type_default(self):
        self.assertEqual(scopes.scope_of({'Type': 'jira'}), scopes.FULL)  # every connection starts at full; read is the owner's narrowing (2026-10-05)
        self.assertEqual(scopes.scope_of({'Type': 'jira', 'Scope': 'read'}), 'read')
        self.assertEqual(scopes.scope_of({'Type': 'nothing-we-ship'}), scopes.FULL)

    def test_new_connectors_start_at_full(self):
        for t in ('clickup', 'todoist', 'dropbox'):
            self.assertEqual(scopes.scope_of({'Type': t}), scopes.FULL, t)

    def test_refusal_names_the_dial_and_the_level(self):
        with self.assertRaises(PermissionError) as e:
            scopes.require({'Type': 'clickup', 'Scope': 'read'}, 'delete')
        msg = str(e.exception)
        self.assertIn('admin', msg)
        self.assertIn('clickup', msg)
        self.assertIn('Authority', msg)

    def test_allowed_action_does_not_raise(self):
        scopes.require({'Type': 'clickup', 'Scope': 'write'}, 'comment')
        scopes.require({'Type': 'mssql'}, 'mssql')


class ScopePersistenceTests(unittest.TestCase):
    def test_column_round_trips_and_defaults_stay_null(self):
        s = MemoryStore()
        c = s.get_connector_by_type('jira')
        self.assertIsNone(c.get('Scope'))                     # untouched db keeps the default
        self.assertEqual(scopes.scope_of(c), scopes.FULL)
        s.save_connector({'ConnectorId': c['ConnectorId'], 'Scope': 'write'}, 't')
        self.assertEqual(scopes.scope_of(s.get_connector_by_type('jira')), 'write')

    def test_reset_returns_a_connection_to_its_default_authority(self):
        s = MemoryStore()
        cid = s.get_connector_by_type('winrm')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Scope': 'read'}, 't')
        self.assertEqual(scopes.scope_of(s.get_connector(cid)), 'read')
        s.reset_connector(cid)
        self.assertEqual(scopes.scope_of(s.get_connector(cid)), 'admin')


if __name__ == '__main__':
    unittest.main()


def test_one_authority_rules_every_door_of_a_system():
    """ONE CONNECTOR, MANY WAYS IN (the owner, 2026-12-19): a merge trusted through the GitHub card and a card through its MCP server was two
    judges of one act. Every door of a system - its accounts, its vendor's MCP server - stands at the one Authority, whichever is set."""
    from taskuary.store import MemoryStore
    s = MemoryStore()
    api = s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1}, 't')
    mcp = s.save_connector({'Type': 'github_mcp', 'Name': 'GitHub MCP', 'Active': 1}, 't')
    other = s.save_connector({'Type': 'jira', 'Name': 'Jira', 'Active': 1, 'Scope': 'admin'}, 't')
    s.save_connector({'ConnectorId': mcp, 'Scope': 'read'}, 't')                      # ...set on one door
    assert [scopes.scope_of(s.get_connector(i)) for i in (api, mcp, other)] == ['read', 'read', 'admin']
    s.save_connector({'ConnectorId': api, 'Scope': 'write'}, 't')
    acct = s.save_connector({'Type': 'github', 'Name': 'Second account', 'Active': 1}, 't')   # ...a new way in joins at the system's
    assert {scopes.scope_of(s.get_connector(i)) for i in (api, mcp, acct)} == {'write'}
    s.reset_connector(mcp)                                                                   # ...and one removed keeps it
    assert scopes.scope_of(s.get_connector(mcp)) == 'write'


def test_doors_set_apart_before_are_brought_to_the_strictest_once():
    from taskuary.store import MemoryStore
    s = MemoryStore()
    api = s.save_connector({'Type': 'jira', 'Name': 'Jira', 'Active': 1}, 't')
    mcp = s.save_connector({'Type': 'atlassian', 'Name': 'Atlassian', 'Active': 1}, 't')
    s._exec('UPDATE connector SET Scope=? WHERE ConnectorId=?', ('admin', api)); s._exec('UPDATE connector SET Scope=? WHERE ConnectorId=?', ('read', mcp))
    assert s.align_system_scopes() == [('jira', 'read')]
    assert {scopes.scope_of(s.get_connector(i)) for i in (api, mcp)} == {'read'}
    assert s.align_system_scopes() == []


def test_the_doors_are_set_straight_from_one_read_of_the_cards():
    # every launch asked for every card again, once a card of the catalogue: 3.6 of its 4.6 seconds (2026-12-25)
    from taskuary.store import MemoryStore
    s, reads = MemoryStore(), []
    rows = s._rows
    s._rows = lambda sql, *a: reads.append(sql) or rows(sql, *a)
    s.align_system_scopes()
    assert len(reads) == 1

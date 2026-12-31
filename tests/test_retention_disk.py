"""Both homes kept from growing for ever (the owner, 2026-12-11: "We can't have just never ending size of the data.."): retention's daily
cleanup removes only what can be rebuilt or is a closed task's working leftovers, oldest first, and over a cap the caches by age - never
the database, its backups, config, keys, sign-ins, memory, attachments or what an agent handed him, and never an open or live task's."""
import json, os, subprocess, tempfile, time, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from taskuary import diskclean, outputs, retention, spawn
from taskuary.readgate import _slug
from taskuary.store import MemoryStore

NOW = datetime(2026, 12, 11, 4, 0, 0)
DAY = 86400


def put(p: Path, n: int = 1000, days: float = 0) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'x' * n)
    t = NOW.timestamp() - days * DAY; os.utime(p, (t, t)); return p


class Disk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        self.home, self.agent = root / 'taskuary', root / 'agent'
        self.home.mkdir(); self.agent.mkdir()
        self.env = mock.patch.dict(os.environ, {'TASKUARY_HOME': str(self.home), 'TASKUARY_AGENT_HOME': str(self.agent)}); self.env.start()
        self.live = mock.patch.object(retention, '_live_tids', return_value=set()); self.live.start()
        self.asked = []          # ...done by a process of its own, never on a thread of the app's: the stand-in for that child
        self.kid = mock.patch.object(spawn, 'run', side_effect=self.child); self.kid.start()
        self.s = MemoryStore()

    def tearDown(self):
        self.kid.stop(); self.live.stop(); self.env.stop(); self.tmp.cleanup()

    def child(self, argv, input='', **kw):
        self.asked.append((argv, kw)); return mock.Mock(returncode=0, stderr='', stdout=json.dumps(diskclean.run(json.loads(input))))

    def test_the_app_itself_never_walks_the_disk(self):
        "On a thread of the app it held every press for ten minutes: Next took 4 s, a row 26 s. A process of its own, at the lowest priority."
        self.task()
        with mock.patch.object(spawn, 'run', side_effect=lambda argv, **kw: self.asked.append((argv, kw)) or mock.Mock(returncode=1, stderr='stop here')), \
             mock.patch.object(os, 'walk', side_effect=AssertionError('the app walked the disk')), mock.patch.object(os, 'scandir', side_effect=AssertionError('the app walked the disk')):
            with self.assertRaisesRegex(RuntimeError, 'stop here'): retention.disk_cleanup(self.s, NOW)
        (argv, kw), = self.asked
        self.assertEqual(argv[1:], ['-m', 'taskuary.diskclean'])
        if os.name == 'nt': self.assertTrue(kw['creationflags'] & subprocess.IDLE_PRIORITY_CLASS)
        from taskuary import desktop
        self.assertIn('taskuary.diskclean', desktop.RUNS, 'the packaged app runs it too')

    def task(self, status='done', closed_days=90, ext='0b1c2d3e-0000-4000-8000-000000000001'):
        tid = self.s.create_task({'Title': 'Quarterly vendor report'}, 'owner')
        tid = tid['TaskId'] if isinstance(tid, dict) else tid
        if status != 'open': self.s.update_task(tid, {'Status': status}, 'owner')
        self.s._exec('UPDATE task SET ClosedAt=?, UpdatedAt=? WHERE TaskId=?', ((NOW - timedelta(days=closed_days)).strftime('%Y-%m-%d %H:%M:%S'),) * 2 + (tid,))
        self.s._exec('INSERT INTO transcript (TaskId, Agent, Cwd, ExtId) VALUES (?,?,?,?)', (tid, 'codex', '/repo/northwind/ledger', ext))
        work = self.home / 'scratch' / 'work' / outputs.task_ref(tid)
        files = {'work': put(work / 'draft.csv', 5000, closed_days),
                 'proj': put(self.agent / 'claude' / 'projects' / _slug(str(work)) / 'a.jsonl', 3000, closed_days),
                 'claude_ext': put(self.agent / 'claude' / 'projects' / '-repo-northwind-ledger' / f'{ext}.jsonl', 2000, closed_days),
                 'codex': put(self.agent / 'codex' / 'sessions' / '2026' / '09' / '01' / f'rollout-2026-09-01T10-00-00-{ext}.jsonl', 2000, closed_days),
                 'card': put(self.home / 'harness' / 'card-2' / 'sessions' / '2026' / '09' / '01' / f'rollout-x-{ext}.jsonl', 2000, closed_days),
                 'output': put(self.home / 'scratch' / 'outputs' / outputs.task_ref(tid) / 'report.xlsx', 4000, closed_days),
                 'turn': put(self.home / 'scratch' / 'output-turns' / outputs.task_ref(tid) / '1' / 'report.xlsx', 4000, closed_days),
                 'artifact': put(self.home / 'artifacts' / str(tid) / f'acp-{ext}.jsonl', 4000, closed_days)}
        return tid, files

    def kept(self, days=400, n=1000):
        "Every never-deleted kind, old and big."
        h, a = self.home, self.agent
        return [put(p, n, days) for p in (
            h / 'taskuary.db', h / 'taskuary.db-wal', h / 'backups' / 'taskuary-2026-12-10.db', h / 'config.toml', h / 'wall.key',
            h / 'SOUL.md', h / 'JOB.md', h / 'memory' / 'LEARNED.md', h / 'attachments' / '17' / 'invoice.pdf',
            h / 'artifacts' / '3' / 'chart.png', h / 'scratch' / 'outputs' / 'TQ-0003' / 'deck.pptx',
            a / 'claude' / '.credentials.json', a / 'codex' / 'auth.json', a / 'codex' / 'config.toml',
            h / 'browser-profiles' / 'tq-1' / 'Default' / 'Cookies', h / 'browser-profiles' / 'tq-1' / 'Default' / 'Login Data',
            h / 'browser-profiles' / 'tq-1' / 'Default' / 'Local Storage' / 'leveldb' / '000003.log',
            a / 'agent-browser' / 'profile' / 'Default' / 'Network' / 'Cookies')]

    def test_each_kind_goes_when_due(self):
        tid, f = self.task()
        caches = [put(self.home / 'browser-profiles' / 'tq-1' / 'Default' / 'Cache' / 'Cache_Data' / 'f_0001', 8000, 10),
                  put(self.home / 'browser-profiles' / 'tq-1' / 'Default' / 'Service Worker' / 'CacheStorage' / 'abc' / 'x', 8000, 10),
                  put(self.agent / 'agent-browser' / 'profile' / 'Default' / 'GPUCache' / 'data_0', 8000, 10),
                  put(self.home / 'cache' / 'attachtext.sqlite', 8000, 10), put(self.home / 'scratch' / 'replays' / 'k.mp4', 8000, 2)]
        today = put(self.home / 'scratch' / 'replays' / 'today.mp4', 8000, .5)
        out = retention.disk_cleanup(self.s, NOW)
        for k in ('work', 'proj', 'claude_ext', 'codex', 'card'): self.assertFalse(f[k].exists(), k)
        for c in caches: self.assertFalse(c.exists(), c)
        self.assertTrue(today.exists())
        for k in ('output', 'turn', 'artifact'): self.assertTrue(f[k].exists(), k)       # what he was handed, and the chat's own record
        self.assertGreaterEqual(out['removed_bytes'], 5000 + 3000 + 2000 * 3 + 8000 * 4)
        self.assertEqual(set(out['by_kind']), {'task', 'browser', 'cache'})
        audit = [json.loads(r['Detail']) for r in self.s._rows("SELECT Detail FROM audit WHERE Action='disk_retention_delete'")]
        self.assertEqual(len(audit), out['removed']); self.assertTrue(all(a['bytes'] > 0 for a in audit))
        self.assertTrue(any(a['path'].startswith('home/scratch/work/') for a in audit))
        stored = json.loads(self.s.get_setting(retention.SURVEY_KEY))
        self.assertEqual(stored['removed_bytes'], out['removed_bytes']); self.assertIn('scratch', stored['homes']['home']['folders'])
        self.assertIn('removed', retention.storage_line(self.s)['line'])

    def test_not_yet_due_stays(self):
        _, f = self.task(closed_days=10)
        c = put(self.home / 'browser-profiles' / 'tq-1' / 'Default' / 'Code Cache' / 'js' / 'a', 8000, 1)
        out = retention.disk_cleanup(self.s, NOW)
        self.assertTrue(f['work'].exists() and f['codex'].exists() and c.exists()); self.assertEqual(out['removed'], 0)

    def test_open_waiting_or_live_task_untouched(self):
        _, fo = self.task(status='open', closed_days=900, ext='0b1c2d3e-0000-4000-8000-0000000000aa')
        _, fw = self.task(status='waiting', closed_days=900, ext='0b1c2d3e-0000-4000-8000-0000000000bb')
        tl, fl = self.task(closed_days=900, ext='0b1c2d3e-0000-4000-8000-0000000000cc')
        self.s.set_setting(retention.CAP_KEY, '0', 't')
        with mock.patch.object(retention, '_live_tids', return_value={tl}): retention.disk_cleanup(self.s, NOW)
        for f in (fo, fw, fl):
            for k in ('work', 'proj', 'claude_ext', 'codex'): self.assertTrue(f[k].exists(), k)

    def test_never_deleted_at_any_age_or_size(self):
        kept = self.kept(days=4000, n=200_000)
        self.task()
        self.s.set_setting(retention.CAP_KEY, '0', 't')
        with mock.patch.object(retention, 'GB', 1): retention.disk_cleanup(self.s, NOW + timedelta(days=4000))
        for p in kept: self.assertTrue(p.exists(), p)

    def test_the_cap_takes_young_caches_and_never_a_closed_tasks_files(self):
        "Over the cap, a task closed the day before lost 216 MB of its work folder - and was reopened (2026-12-30)."
        _, old = self.task(closed_days=20, ext='0b1c2d3e-0000-4000-8000-0000000000d1')
        _, new = self.task(closed_days=5, ext='0b1c2d3e-0000-4000-8000-0000000000d2')
        cache = put(self.home / 'cache' / 'teams.json', 6000, 1)
        kept = self.kept(n=100) + [put(self.home / 'scratch' / 'replays' / 'k.ivf', 100)]          # ...a replay being made now
        with mock.patch.object(retention, 'GB', 1):
            total = sum(v['total'] for v in diskclean.survey(retention.homes()).values())
            self.s.set_setting(retention.CAP_KEY, str(total - 6000), 't')          # under it once the day-old cache goes
            out = retention.disk_cleanup(self.s, NOW)
        self.assertFalse(cache.exists()); self.assertTrue(old['work'].exists() and new['work'].exists())
        self.assertFalse(out['over'])
        with mock.patch.object(retention, 'GB', 1):
            self.s.set_setting(retention.CAP_KEY, '1', 't')                       # a cap nothing deletable can reach
            out = retention.disk_cleanup(self.s, NOW)
            line = retention.storage_line(self.s)['line']
        self.assertTrue(old['work'].exists() and new['work'].exists()); self.assertTrue(out['over'])
        for p in kept: self.assertTrue(p.exists(), p)
        for k in ('output', 'turn', 'artifact'): self.assertTrue(new[k].exists())
        self.assertIn('Still over the cap', line); self.assertIn('biggest', line)

    def test_locked_file_is_skipped_and_the_rest_still_go(self):
        _, f = self.task()
        other = put(f['work'].parent / 'notes.md', 700, 90)
        c = put(self.home / 'cache' / 'tool-versions.json', 300, 30)
        real = os.unlink
        def unlink(p, *a, **k):
            if Path(p) == f['work']: raise PermissionError('in use')
            return real(p, *a, **k)
        with mock.patch.object(os, 'unlink', unlink): out = retention.disk_cleanup(self.s, NOW)
        self.assertTrue(f['work'].exists()); self.assertFalse(other.exists() or c.exists() or f['codex'].exists())
        self.assertGreaterEqual(out['skipped'], 1)

    def test_tick_runs_it_once_a_day(self):
        with mock.patch.object(retention, 'disk_cleanup') as dc:
            retention.tick(self.s, NOW, wait=True); retention.tick(self.s, NOW, wait=True)
        self.assertEqual(dc.call_count, 1)

    def test_settings_knobs_and_line(self):
        from taskuary import settings_schema
        from taskuary.store import DEFAULT_SETTINGS
        for k in (retention.KEEP_DAYS_KEY, retention.CAP_KEY): self.assertIn(k, settings_schema.knobs()); self.assertIn(k, DEFAULT_SETTINGS)
        self.assertEqual(retention.disk_keep_days(self.s), 60); self.assertEqual(retention.cap_bytes(self.s), 20 * retention.GB)
        self.assertIn('Not measured yet', retention.storage_line(self.s)['line'])


if __name__ == '__main__':
    unittest.main()

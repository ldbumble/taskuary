"""A big home for open-times.mjs: python open-home.py <home> - a year of invented work: 2,400 closed tasks, 60 open, a long chat, reports with runs, Hub posts."""
import json, os, sys
from pathlib import Path
os.environ['TASKUARY_HOME'] = sys.argv[1]; Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from taskuary import config
from taskuary.store import SQLiteStore, set_owner
from taskuary.testing import Factory
s = SQLiteStore(config.db_path()); f = Factory(s)
set_owner(s, 'Alex Doyle', 'alex@northwind.example', 'owner')
who = [('Erin Blake', 'erin'), ('Gail Moreno', 'gail'), ('Paula Vance', 'paula'), ('Ray Colton', 'ray'), ('Marcus Reed', 'marcus'), ('Omar Keller', 'omar')]
body = 'Hi Alex,\n\n' + 'The vendor sheet for Northwind is attached; could you check the totals against the ledger before Friday? ' * 4 + '\n\nThanks'
def msg(i): n, u = who[i % 6]; return dict(from_name=n, from_email=f'{u}@northwind.example', subject=f'Vendor sheet {i}', body=body, source_name='alex@northwind.example')
with s.one_poke():
    for i in range(2400):
        tid, mid = f._work(f'Renew the vendor sheet {i}', kind='reply', **msg(i))
        f.review(tid, mid, status='approved', draft='Hi - fixed.', final='Hi - fixed.')
        s.update_task(tid, {'Status': 'done'}, 'owner')
        if i > 30: s._exec("UPDATE task SET ClosedAt='2026-09-01 12:00:00', UpdatedAt='2026-09-01 12:00:00', CreatedAt='2026-08-30 12:00:00' WHERE TaskId=?", (tid,)); s._exec("UPDATE message SET SentAt='2026-08-30 12:00:00' WHERE MessageId=?", (mid,))
    for i in range(60):
        (f.pending_draft if i % 2 else f.open_task)(title=f'Check the ledger totals {i}', **({**msg(i)} if i % 2 else {}))
    for i in range(60): f.filed_fyi(title=f'Weekly platform digest {i}')
    long = f.open_task(title='Reconcile the October ledger')
    for i in range(200):
        f.comment(long.tid, f'Line {i}: does the export match?', actor='owner', actor_type='assistant_user')
        f.comment(long.tid, f'**Row {i}** matches the export.\n\n| a | b |\n|---|---|\n| {i} | {i * 7} |\n\n' + 'The totals agree to the cent. ' * 6, actor='assistant', actor_type='assistant_agent')
    for i in range(30):
        sid = s.save_source({'Channel': 'report', 'Address': f'Ledger report {i}', 'Active': 0, 'ConfigJson': json.dumps({'type': 'sql', 'title': f'Ledger report {i}', 'prompt': 'Totals by vendor'})}, 'owner')
        f.message(status='filed', channel='report', source_name=f'Ledger report {i}', subject=f'Ledger report {i} - 3 rows', body='| Vendor | Total |\n|---|---|\n| Payworth | 120 |', conversation_id=f'report:{sid}')
for i in range(120): s.lore_put({'Topic': f'System {i % 8}', 'Title': f'What the export does {i}', 'Body': body, 'Kind': 'discovery'}, 'agent')
print('home ready', long.tid, len(s.list_tasks())); s.close()

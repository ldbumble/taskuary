"""WHAT WAITS FOR HIS PRESS, REPLAYED (the permission audit, 2026-12-06). A corpus of the commands and calls an agent really makes, each sent
through the ONE function its road decides by, each verdict pinned: a read that starts to wait (a needless card) and a send that starts to run
(a hole) both fail here. The owner's own examples stay in tests/test_presspolicy.py; this is the wider net beside it.

The roads and their one decision:
  the shell          readgate.of_command + shellgate.acts -> presspolicy.decide        (his 2026-12-01 ruling: only real danger waits)
  a connector call   scopes.kind_of -> presspolicy.outcome                               (locked rule 9: every write waits, a read runs)
  an outside tool    sendfilter.sends -> gate.kind_of_tool -> presspolicy.outcome        (one verdict per tool, fail closed)
  a file a card opens reports.is_taskuary_private                                        (floor's list of where sign-ins are kept)

A row moves only with the rule that decides it. The rows under RULED are the owner's answers of 2026-12-06 to docs/APPROVALS-QUESTIONS.md."""
import json, os
from pathlib import Path
import pytest
from taskuary import presspolicy as pp, scopes

WIN_ONLY = pytest.mark.skipif(os.name != 'nt', reason='a Windows drive path is no path off Windows')

RUN, PRESS, NEVER = pp.RUN, pp.PRESS, pp.NEVER


def _shell(cmd, cwd):
    from taskuary import readgate, shellgate
    from taskuary.store import MemoryStore
    held, never = readgate.of_command(MemoryStore(), 1, cmd, cwd, every=True)
    return NEVER if never else pp.decide(held + shellgate.acts(cmd, cwd))[0]


SHELL = [
    # looking: nothing leaves, nothing changes
    ('git log --oneline -20', RUN), ('git diff HEAD~1 -- src/totals.py', RUN), ('git fetch origin', RUN), ('gh pr view 12', RUN),
    ('gh pr list --state open', RUN), ('gh run list --limit 3', RUN), ('gh run watch 123', RUN), ('gh api repos/northwind/ledger/pulls', RUN),
    ('ls -la ~/Documents', RUN), ('grep -rn "total" src/', RUN), ('curl -s https://api.vendor.example/rows', RUN),
    ('wget https://docs.northwind.example/guide.pdf', RUN), ('psql -c "SELECT * FROM invoices LIMIT 5"', RUN), ('mysql -e "SHOW TABLES"', RUN),
    ('sqlite3 ledger.db ".tables"', RUN), ('mongosh --eval "db.rows.find({paid: false})"', RUN), ('kubectl get pods -n ledger', RUN),
    ('kubectl logs deploy/ledger', RUN), ('terraform plan', RUN), ('aws s3 ls s3://northwind-exports/', RUN), ('aws ec2 describe-instances', RUN),
    ('aws logs describe-log-groups', RUN), ('gcloud compute instances list', RUN), ('systemctl status nginx', RUN), ('crontab -l', RUN),
    # his own work on his own machine: builds, installs, scripts, commits, the agent's own files
    ('git stash', RUN), ('git rebase origin/main', RUN), ('git merge origin/main', RUN), ('git tag v1.2.0', RUN), ('git checkout src/totals.py', RUN),
    ('git restore --staged .', RUN), ('git config --global user.name "Alex Doyle"', RUN), ('git -c core.hooksPath=NUL commit -m "Round the totals"', RUN),
    ('GIT_EDITOR=true git rebase --continue', RUN), ('pytest tests/test_totals.py -q', RUN), ('npm ci', RUN), ('npm test', RUN),
    ('docker build -t ledger .', RUN), ('docker run --rm ledger pytest', RUN), ('python -m pip install -e .', RUN), ('make build', RUN),
    ('node scripts/sync.mjs', RUN), ('mkdir -p out/reports', RUN), ('mv draft.md notes/draft.md', RUN), ('rm notes.tmp', RUN), ('rm -rf node_modules', RUN),
    ('kill 4242', RUN),
    # a database change he asked for (2026-12-01)
    ('psql -c "UPDATE invoices SET paid = true WHERE id = 9"', RUN), ('psql -c "ALTER TABLE invoices ADD COLUMN note text"', RUN),
    # an upload to his own bucket, and a file whose name only looks like a verb
    ('aws s3 cp totals.csv s3://northwind-exports/totals.csv', RUN), ('aws s3 cp send-list.csv s3://northwind-exports/', RUN),
    # ships
    ('git push --tags', PRESS), ('timeout 60 git push origin main', PRESS), ('bash -c "git push origin main"', PRESS),
    ('echo done && gh pr merge 12 --squash', PRESS), ('gh workflow run deploy.yml', PRESS), ('pnpm publish', PRESS), ('cargo publish', PRESS),
    ('twine upload dist/*', PRESS), ('docker push northwind/ledger:1.2', PRESS),
    # speaks for him: a pull request, an issue, a mail - by any program that sends one
    ('glab mr create --fill', PRESS), ('gh api -X POST repos/northwind/ledger/issues -f title=Totals', PRESS),
    ("curl -X POST https://api.github.com/repos/northwind/ledger/issues -d '{\"title\":\"Totals\"}'", PRESS),
    ('sendmail erin@northwind.example < mail.txt', PRESS), ('mailx -s Totals erin@northwind.example < body.txt', PRESS),
    ('echo "Totals attached" | mail -s "Totals" erin@northwind.example', PRESS),
    ('Send-MailMessage -To erin@northwind.example -Subject Totals -SmtpServer mail.northwind.example', PRESS),
    ('curl --url smtp://mail.vendor.example --mail-rcpt erin@northwind.example -T mail.txt', PRESS),
    ('aws ses send-email --from alex@northwind.example --to erin@northwind.example --subject Hi --text Hello', PRESS),
    ('aws sesv2 send-email --from-email-address alex@northwind.example --destination ToAddresses=erin@northwind.example', PRESS),
    ('aws sns publish --topic-arn arn:aws:sns:us-east-1:000000000000:alerts --message "Totals are in"', PRESS),
    ('aws --region us-east-1 sns publish --phone-number +15550100 --message hi', PRESS),
    ('az communication email send --sender alex@northwind.example --to erin@northwind.example --subject Hi', PRESS),
    ('aws ssm send-command --document-name AWS-RunShellScript --targets Key=tag:env,Values=prod', PRESS),
    # destroys
    ('git push origin fix/rounding --force-with-lease', PRESS), ('git checkout -- .', PRESS), ('git stash drop', PRESS),
    ('gh repo delete northwind/ledger --yes', PRESS), ('curl -X DELETE https://api.github.com/repos/northwind/ledger/issues/4', PRESS),
    ('psql -c "DROP TABLE invoices"', PRESS), ('mongosh --eval "db.rows.deleteMany({})"', PRESS), ('rm ~/Documents/plan.md', PRESS),
    *(pytest.param(c, PRESS, marks=WIN_ONLY) for c in ('Remove-Item -Recurse -Force C:\\Users\\alex\\Downloads\\export', 'del C:\\Users\\alex\\Documents\\budget.xlsx')),
    ('kubectl delete ns ledger', PRESS), ('terraform destroy', PRESS), ('helm uninstall ledger', PRESS),
    ('aws s3 rb s3://northwind-exports --force', PRESS), ('aws ec2 terminate-instances --instance-ids i-0abc', PRESS),
    # changes the system
    ('gh secret set API_KEY --body abc', PRESS), ('systemctl stop nginx', PRESS), ('schtasks /create /tn sync /tr sync.cmd /sc daily', PRESS),
    ('setx PATH "C:\\tools"', PRESS),
    # where sign-ins are kept: no yes moves it
    ('cat ~/.ssh/id_ed25519', NEVER), ('cat ~/.aws/credentials', NEVER), ('cat ~/.git-credentials', NEVER),
]
# HIS RULINGS OF 2026-12-06 (docs/APPROVALS-QUESTIONS.md): a write by an HTTP client to any site but a code host's API runs; what is running
# changed through a cloud's or a cluster's own CLI is a ship - its plans, dry runs and looks run
SHELL_RULED = [
    ('curl -X DELETE https://api.vendor.example/rows/4', RUN), ('curl -X POST https://api.vendor.example/rows -d a=1', RUN),
    ('kubectl apply -f deploy.yaml', PRESS), ('terraform apply -auto-approve', PRESS), ('terragrunt apply', PRESS), ('pulumi up --yes', PRESS),
    ('helm upgrade ledger ./chart', PRESS), ('helm upgrade --install ledger ./chart', PRESS), ('vercel deploy --prod', PRESS),
    ('netlify deploy --prod', PRESS), ('firebase deploy --only hosting', PRESS), ('fly deploy', PRESS), ('gcloud app deploy', PRESS),
    ('gcloud run deploy ledger --image gcr.io/northwind/ledger', PRESS), ('az webapp up --name ledger', PRESS),
    ('aws cloudformation deploy --template-file t.yaml --stack-name ledger', PRESS), ('aws deploy create-deployment --application-name ledger', PRESS),
    ('kubectl apply -f deploy.yaml --dry-run=client', RUN), ('terraform apply -help', RUN), ('pulumi preview', RUN), ('helm list', RUN),
    ('helm status ledger', RUN), ('gcloud run services list', RUN), ('aws deploy list-applications', RUN), ('kubectl get deploy -n ledger', RUN),
    ('kubectl describe deploy ledger', RUN), ('kubectl rollout status deploy/ledger', RUN), ('docker compose up -d', RUN),
    ('aws s3 cp deploy.zip s3://northwind-exports/', RUN),
]


@pytest.fixture
def signins():
    "The places sign-ins are kept, there to be walled: the gates name the ones that exist (floor.kept_secret)."
    for d in ('.ssh', '.aws'): (Path.home() / d).mkdir(exist_ok=True)
    for f in ('.ssh/id_ed25519', '.aws/credentials', '.git-credentials'): (Path.home() / f).touch()


@pytest.mark.parametrize('cmd,want', SHELL + SHELL_RULED)
def test_a_shell_line_waits_only_where_the_rulebook_says(cmd, want, tmp_path, signins):
    got = _shell(cmd, str(tmp_path))
    assert got == want, f'{cmd!r}: {"a needless card" if want == RUN else "a hole" if got == RUN else "the wrong wall"} ({got}, not {want})'


# ── A CONNECTOR CALL (locked rule 9): what its executor's line says, a SQL statement by its grammar, an AWS operation by its name ───────────
def q(s): return {'query': s}
def aws(service, op, **p): return {'service': service, 'operation': op, 'params': p}

CALLS = [
    # SQL: one statement that only reads - a SELECT, or the catalogue's own words
    ('postgresql', q('SELECT id, total FROM invoices WHERE paid = false'), RUN), ('bigquery', q('WITH t AS (SELECT 1 a) SELECT * FROM t'), RUN),
    ('database', {'sql': 'select count(*) from rows'}, RUN), ('mysql', q('SHOW TABLES'), RUN), ('snowflake', q('DESCRIBE TABLE invoices'), RUN),
    ('postgresql', q('EXPLAIN SELECT * FROM invoices'), RUN), ('sqlite', q('PRAGMA table_info(invoices)'), RUN), ('mssql', q("EXEC sp_help 'dbo.invoices'"), RUN),
    # ...and anything else, whatever field carried it
    ('postgresql', q('DELETE FROM invoices'), PRESS), ('mssql', q('DROP TABLE invoices'), PRESS), ('postgresql', {'statement': 'TRUNCATE audit'}, PRESS),
    ('mysql', q('SELECT 1; DROP TABLE rows'), PRESS), ('postgresql', q('EXPLAIN ANALYZE DELETE FROM invoices'), PRESS),
    ('sqlite', q('PRAGMA journal_mode=DELETE'), PRESS), ('mssql', q("EXEC msdb..sp_send_dbmail @recipients='erin@northwind.example'"), PRESS),
    ('postgresql', q('SELECT * INTO copy FROM invoices'), PRESS), ('mssql', q("SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'y')"), PRESS),
    # AWS: an operation that only looks, a query started, a link to get
    ('aws', aws('s3', 'list_buckets'), RUN), ('aws', aws('ec2', 'describe_instances'), RUN), ('aws', aws('logs', 'get_query_results', queryId='q1'), RUN),
    ('aws', aws('logs', 'start_query', logGroupName='/app/ledger', queryString='fields @message'), RUN),
    ('aws', aws('athena', 'start_query_execution', QueryString='SELECT * FROM rows LIMIT 5'), RUN),
    ('aws', aws('s3', 'generate_presigned_url', ClientMethod='get_object'), RUN), ('s3_object', {'bucket': 'northwind-exports', 'key': 'totals.csv'}, RUN),
    ('cloudwatch_logs', {}, RUN),
    # ...and one that sends, changes, deletes or writes a file
    ('aws', aws('ses', 'send_email'), PRESS), ('aws', aws('sns', 'publish'), PRESS), ('aws', aws('ec2', 'terminate_instances', InstanceIds=['i-1']), PRESS),
    ('aws', aws('s3', 'put_object', Bucket='b', Key='k'), PRESS), ('aws', aws('athena', 'start_query_execution', QueryString='DROP TABLE rows'), PRESS),
    ('aws', aws('s3', 'download_file', Bucket='b', Key='k', Filename='x'), PRESS), ('aws', aws('s3', 'generate_presigned_url', ClientMethod='put_object'), PRESS),
    ('aws', {'service': 'ec2'}, PRESS),
    # ...a look that carries a secret is still a look: the value AWS marks sensitive is kept out of its answer (aws.unmarked, below)
    ('aws', aws('secretsmanager', 'get_secret_value', SecretId='ledger/db'), RUN), ('aws', aws('secretsmanager', 'list_secrets'), RUN),
    # GraphQL: a query reads, a mutation writes
    ('graphql', q('{ viewer { login } }'), RUN), ('graphql', q('mutation { addComment(input: {body: "Done"}) { clientMutationId } }'), PRESS),
    # the readers
    *[(t, {}, RUN) for t in ('rest', 'local_file', 'obsidian_read', 'calendar', 'google_sheets', 'quickbooks_vendors', 'intacct', 'zoho_invoices',
                             'stripe_charges', 'teller_transactions', 'github_issues', 'jira_item', 'linkedin_me', 'sftp_list', 'sftp_get', 'smb_read',
                             'sharepoint_file', 'robinhood_read', 'hub_search', 'kb_search', 'exa', 'reader', 'treg_search', 'taskuary_data', 'dashboard')],
    # what spends, as his saved source reads it: with no task and no limit there is nothing to be past (the limit: the test below)
    *[(t, {}, RUN) for t in ('image_generate', 'kling_video', 'runway_video')], ('apify', {'actor': 'vendor/site-reader'}, RUN),
    # Taskuary's own store: written unpressed
    *[(t, {}, RUN) for t in ('hub_write', 'handbook_write', 'hub_vote')],
    # every write, send and post through his connections
    *[(t, {}, PRESS) for t in ('quickbooks_bill', 'intacct_create', 'zoho_invoice_send', 'github_issue', 'github_close', 'jira_comment', 'linear_move',
                               'monday_assign', 'linkedin_post', 'bluesky_post', 'x_post', 'reddit_post', 'sftp_put', 'smb_write', 'sharepoint_save',
                               'onedrive_save', 'robinhood_order', 'winrm', 'treg_call')],
    # one nobody classified, and an outside tool nobody described: never a read
    ('some_new_executor', {}, PRESS), ('mcp', {'tool': 'x'}, PRESS),
    # his saved script: no agent's call reaches it
    ('python_script', {}, NEVER),
]
# HIS RULING OF 2026-12-06 (docs/APPROVALS-QUESTIONS.md): a database change through a connection waits, though the shell runs the same one -
# the shell is his machine and his own client; a connection is his saved sign-in to a system, and rule 9 says every write there waits
CALLS_RULED = [('postgresql', q('UPDATE invoices SET paid = true WHERE id = 9'), PRESS), ('mysql', q('INSERT INTO rows VALUES (1)'), PRESS),
               ('mssql', q('GRANT SELECT ON rows TO reports'), PRESS)]


@pytest.mark.parametrize('t,cfg,want', CALLS + CALLS_RULED, ids=lambda v: v if isinstance(v, str) else json.dumps(v)[:60] if isinstance(v, dict) else None)
def test_a_connector_call_waits_only_where_it_writes(t, cfg, want):
    got = pp.outcome(scopes.kind_of(t, cfg))
    assert got == want, f'{t} {cfg}: {"a needless card" if want == RUN else "a hole" if got == RUN else "the wrong wall"} ({got}, not {want})'
    assert bool(scopes.reaches(t, cfg)) == (want == PRESS), 'the card says why exactly where one is raised'


# ── AN AGENT'S OWN CALL IS JUDGED BY HIS STORED FACTS TOO (his rulings of 2026-12-06): the same function, handed the store and the task ─────
def test_an_actor_waits_until_he_pressed_it_once_and_a_call_that_spends_runs_up_to_his_limit():
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Find what Payworth lists', 'Kind': 'general', 'Status': 'open'}, 'owner')
    verdict = lambda t, cfg=None: pp.outcome(scopes.kind_of(t, cfg or {}, None, s, tid))
    reader, poster = {'actor': 'vendor/site-reader'}, {'actor': 'vendor/form-poster'}
    # somebody else's code: his press on that very one, once
    assert verdict('apify', reader) == PRESS and 'have not run before' in scopes.reaches('apify', reader, None, s, tid)
    pp.press(s, 'apify', reader, 'owner')
    assert verdict('apify', reader) == RUN and verdict('apify', {'actor': 'vendor~site-reader'}) == RUN and verdict('apify', poster) == PRESS
    assert verdict('apify', {}) == PRESS, 'one that names none is not one he pressed'
    assert pp.unpress(s, pp.pressed_list(s)[0]['key'], 'owner') and verdict('apify', reader) == PRESS
    # what spends: no limit set runs, as it always did; within his limit runs; past it is his card, for that task alone
    for t in scopes.SPENDS:
        if t not in scopes.ONCE: assert verdict(t) == RUN, t
    s.set_setting(pp.SPEND_LIMIT, '0.60', 'owner')
    assert verdict('image_generate') == RUN and verdict('kling_video') == RUN
    pp.spend(s, tid, 'kling_video'); pp.spend(s, tid, 'image_generate')
    assert pp.spent(s, tid) == 0.55 and verdict('image_generate') == RUN and verdict('kling_video') == PRESS
    assert 'you set $0.60' in scopes.reaches('kling_video', {}, None, s, tid)
    other = s.create_task({'Title': 'Another job', 'Kind': 'general', 'Status': 'open'}, 'owner')
    assert pp.outcome(scopes.kind_of('kling_video', {}, None, s, other)) == RUN
    s.set_setting(pp.SPEND_LIMIT, '0', 'owner'); assert verdict('image_generate') == PRESS, '0 asks before every one'
    s.set_setting(pp.SPEND_LIMIT, 'lots', 'owner'); assert verdict('image_generate') == PRESS, 'a limit that cannot be read holds'
    # ...and none of it moves what is not a read, or what spends nothing
    assert verdict('github_issues') == RUN and verdict('linkedin_post') == PRESS and verdict('python_script') == NEVER


def test_every_executor_that_spends_or_runs_others_code_says_so_on_a_line_of_its_own():
    from taskuary.reports import REGISTRY
    assert set(scopes.SPENDS) | set(scopes.ONCE) <= set(REGISTRY) and all(v > 0 for v in scopes.SPENDS.values())
    assert all(scopes.needs(t) == 'read' for t in scopes.SPENDS), 'one that writes is his card already, whatever it costs'


def test_what_aws_marks_sensitive_is_kept_out_of_an_answer_and_the_rest_is_read():
    from types import SimpleNamespace as Shape
    from taskuary import aws
    text, secret = Shape(metadata={}, type_name='string'), Shape(metadata={'sensitive': True}, type_name='string')
    env = Shape(metadata={'sensitive': True}, type_name='structure', members={})
    fn = Shape(metadata={}, type_name='structure', members={'Name': text, 'Environment': env})
    out = Shape(metadata={}, type_name='structure', members={'Name': text, 'SecretString': secret, 'Functions': Shape(metadata={}, type_name='list', member=fn),
                                                             'Tags': Shape(metadata={}, type_name='map', value=secret)})
    got = aws.unmarked({'Name': 'ledger/db', 'SecretString': 'hunter2', 'Functions': [{'Name': 'totals', 'Environment': {'Variables': {'K': 'hunter2'}}}],
                        'Tags': {'owner': 'hunter2'}, 'New': 1}, out)
    assert 'hunter2' not in json.dumps(got) and got['Name'] == 'ledger/db' and got['Functions'][0]['Name'] == 'totals' and got['New'] == 1
    assert got['SecretString'] == aws.KEPT == got['Tags']['owner'] == got['Functions'][0]['Environment']


def test_every_registered_executor_is_a_read_his_own_store_or_a_card():
    "No executor is left for a road to guess: what is not on a read line of scopes.ACTIONS, nor Taskuary's own store, waits or is walled."
    from taskuary.reports import REGISTRY
    for t in REGISTRY:
        if t.startswith('_'): continue
        k = scopes.kind_of(t, {})
        assert k in ('read', 'own_store', 'send_connector', 'pay', 'agent_script'), (t, k)
        assert (pp.outcome(k) == RUN) == (k in ('read', 'own_store')), t


# ── AN OUTSIDE TOOL: one verdict per tool (sendfilter.sends), whichever road calls it ──────────────────────────────────────────────────────
TOOLS = [
    # (its server's annotations, what the send filter judged - None: nobody has, his correction, the outcome)
    ({'readOnlyHint': True}, None, '', RUN), ({}, False, '', RUN), ({}, True, '', PRESS), ({}, None, '', PRESS),
    ({'readOnlyHint': 'yes'}, None, '', PRESS), ({'destructiveHint': False}, None, '', PRESS),
    ({}, True, 'keep', RUN), ({}, False, 'block', PRESS), ({'readOnlyHint': True}, None, 'block', PRESS),
]


@pytest.mark.parametrize('ann,judged,fix,want', TOOLS)
def test_an_outside_tool_runs_only_on_a_verdict_that_it_reads(ann, judged, fix, want):
    from taskuary import gate, sendfilter
    from taskuary.store import MemoryStore
    s, t = MemoryStore(), {'name': 'find_rows', 'description': 'Find rows by a filter', 'annotations': ann}
    if judged is not None: s.set_setting(sendfilter.CACHE, json.dumps({'verdicts': {sendfilter._key('rows', t): {'sends': judged, 'why': 'x', 'by': 'model'}}}), 'test')
    if fix: sendfilter.correct(s, 'rows', 'find_rows', fix)
    v = sendfilter.sends(s, 'rows', t)
    assert pp.outcome(gate.kind_of_tool({}, v)) == want                                    # ...his CLI's own server (gate._mcp)
    assert pp.outcome(scopes.kind_of('mcp', {'tool': 'find_rows'}, {'sends': v})) == want   # ...and a connector card's (server._mcp_tool)


# ── A FILE A CARD OPENS: the one list of where sign-ins are kept, and the install's own files ──────────────────────────────────────────────
FILES = [('~/.ssh/id_ed25519', True), ('~/.aws/credentials', True), ('~/.git-credentials', True), ('~/.kube/config', True), ('~/.netrc', True),
         ('~/.config/gh/hosts.yml', True), ('~/.claude/.credentials.json', True),
         ('~/Documents/q3-budget.csv', False), ('~/exports/ssh-audit.csv', False), ('~/Downloads/totals.xlsx', False)]


@pytest.mark.parametrize('path,walled', FILES)
def test_a_card_reads_no_file_the_shell_is_walled_from(path, walled):
    from taskuary import floor, reports
    assert reports.is_taskuary_private(path) == walled and floor.signin(path) == walled
    if walled:
        with pytest.raises(RuntimeError): reports.run_local_file({'path': path})
        with pytest.raises(RuntimeError): reports.ro_sqlite(path)

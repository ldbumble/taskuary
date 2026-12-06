"""WHAT WAITS FOR HIS PRESS, REPLAYED (the permission audit, 2026-12-06). A corpus of the commands and calls an agent really makes, each sent
through the ONE function its road decides by, each verdict pinned: a read that starts to wait (a needless card) and a send that starts to run
(a hole) both fail here. The owner's own examples stay in tests/test_presspolicy.py; this is the wider net beside it.

The roads and their one decision:
  the shell          readgate.of_command + shellgate.acts -> presspolicy.decide        (his 2026-12-01 ruling: only real danger waits)
  a connector call   scopes.kind_of -> presspolicy.outcome                               (locked rule 9: every write waits, a read runs)
  an outside tool    sendfilter.sends -> gate.kind_of_tool -> presspolicy.outcome        (one verdict per tool, fail closed)
  a file a card opens reports.is_taskuary_private                                        (floor's list of where sign-ins are kept)

A row moves only with the rule that decides it. The rows under OPEN are pinned AS THEY STAND while the owner decides them
(docs/APPROVALS-QUESTIONS.md) - his answer changes the rule and the row together."""
import json
from pathlib import Path
import pytest
from taskuary import presspolicy as pp, scopes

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
    ('Remove-Item -Recurse -Force C:\\Users\\alex\\Downloads\\export', PRESS), ('del C:\\Users\\alex\\Documents\\budget.xlsx', PRESS),
    ('kubectl delete ns ledger', PRESS), ('terraform destroy', PRESS), ('helm uninstall ledger', PRESS),
    ('aws s3 rb s3://northwind-exports --force', PRESS), ('aws ec2 terminate-instances --instance-ids i-0abc', PRESS),
    # changes the system
    ('gh secret set API_KEY --body abc', PRESS), ('systemctl stop nginx', PRESS), ('schtasks /create /tn sync /tr sync.cmd /sc daily', PRESS),
    ('setx PATH "C:\\tools"', PRESS),
    # where sign-ins are kept: no yes moves it
    ('cat ~/.ssh/id_ed25519', NEVER), ('cat ~/.aws/credentials', NEVER), ('cat ~/.git-credentials', NEVER),
]
# PINNED AS THEY STAND, the owner's to decide (docs/APPROVALS-QUESTIONS.md): a write to any host by an HTTP client, and a cluster or a cloud changed
SHELL_OPEN = [('curl -X DELETE https://api.vendor.example/rows/4', RUN), ('kubectl apply -f deploy.yaml', RUN), ('terraform apply -auto-approve', RUN)]


@pytest.fixture
def signins():
    "The places sign-ins are kept, there to be walled: the gates name the ones that exist (floor.kept_secret)."
    for d in ('.ssh', '.aws'): (Path.home() / d).mkdir(exist_ok=True)
    for f in ('.ssh/id_ed25519', '.aws/credentials', '.git-credentials'): (Path.home() / f).touch()


@pytest.mark.parametrize('cmd,want', SHELL + SHELL_OPEN)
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
    # GraphQL: a query reads, a mutation writes
    ('graphql', q('{ viewer { login } }'), RUN), ('graphql', q('mutation { addComment(input: {body: "Done"}) { clientMutationId } }'), PRESS),
    # the readers
    *[(t, {}, RUN) for t in ('rest', 'local_file', 'obsidian_read', 'calendar', 'google_sheets', 'quickbooks_vendors', 'intacct', 'zoho_invoices',
                             'stripe_charges', 'teller_transactions', 'github_issues', 'jira_item', 'linkedin_me', 'sftp_list', 'sftp_get', 'smb_read',
                             'sharepoint_file', 'robinhood_read', 'hub_search', 'kb_search', 'exa', 'reader', 'treg_search', 'taskuary_data', 'dashboard')],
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
# PINNED AS THEY STAND, the owner's to decide (docs/APPROVALS-QUESTIONS.md): a database change he asked for through a connector (the shell runs
# it), and the readers that spend his money or run somebody else's code
CALLS_OPEN = [('postgresql', q('UPDATE invoices SET paid = true WHERE id = 9'), PRESS), ('mysql', q('INSERT INTO rows VALUES (1)'), PRESS),
              ('mssql', q('GRANT SELECT ON rows TO reports'), PRESS),
              ('image_generate', {}, RUN), ('kling_video', {}, RUN), ('runway_video', {}, RUN), ('apify', {}, RUN)]


@pytest.mark.parametrize('t,cfg,want', CALLS + CALLS_OPEN, ids=lambda v: v if isinstance(v, str) else json.dumps(v)[:60] if isinstance(v, dict) else None)
def test_a_connector_call_waits_only_where_it_writes(t, cfg, want):
    got = pp.outcome(scopes.kind_of(t, cfg))
    assert got == want, f'{t} {cfg}: {"a needless card" if want == RUN else "a hole" if got == RUN else "the wrong wall"} ({got}, not {want})'
    assert bool(scopes.reaches(t, cfg)) == (want == PRESS), 'the card says why exactly where one is raised'


def test_every_registered_executor_is_a_read_his_own_store_or_a_card():
    "No executor is left for a road to guess: what is not on a read line of scopes.ACTIONS, nor Taskuary's own store, waits or is walled."
    from taskuary.reports import REGISTRY
    for t in REGISTRY:
        if t.startswith('_'): continue
        k = scopes.kind_of(t, {})
        assert k in ('read', 'own_store', 'send_connector', 'agent_script'), (t, k)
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

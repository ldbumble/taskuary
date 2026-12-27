"""Credentials that arrive in the mail must not leave in a prompt.

A colleague pastes an API key into an email; triage reads that mail, the coding agent is handed the
thread verbatim (`agents.task_context` writes `BodyText` straight into the prompt), and the key
is now in a request to Anthropic, OpenAI or Azure. The leak is on the way OUT, on the very first
prompt - long before any transcript is stored.

So the message row keeps the owner's mail intact (it is their inbox; a portal code emailed by a
vendor has to stay readable) and the scrub happens at the three doors a prompt can leave by.

The one rule that is easy to get wrong: a git SHA is 40 hex characters. A catch-all
"long hex string" pattern blanks out every commit hash in a coding agent prompt - which is what the
chat scrub did until it came here. Entropy only counts when the line says it holds a secret.
"""
import unittest
from unittest import mock

from taskuary import redact


class WhatCountsAsACredentialTests(unittest.TestCase):
    def test_a_long_run_of_letters_is_read_once_and_a_url_glued_to_it_still_loses_its_password(self):
        "200k letters hung the scrub (the URL rule retried its scheme from every letter); a password after such a run still goes."
        z = 'z' * 200000
        self.assertEqual(redact.secrets(z), z)
        out = redact.secrets(z + 'https://erin:hunter22@git.northwind.example/ledger')
        self.assertNotIn('hunter22', out); self.assertIn('[redacted:url-credentials]', out)

    def test_provider_prefixes_are_replaced_by_a_labelled_placeholder(self):
        for raw, label in [('AKIA' + 'IOSFODNN7EXAMPLE', 'aws-key'),
                           ('ghp_' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ012345', 'github-token'),
                           ('xoxb-' + '1234567890-abcdefghijklmnop', 'slack-token'),
                           ('sk-' + 'proj9fK2abcdefghijklmnopqrstuvwx', 'api-key')]:
            out = redact.scrub(f'the key is {raw} - use it')
            self.assertNotIn(raw, out); self.assertIn(f'[redacted:{label}]', out)

    def test_a_password_inside_a_url_goes_but_the_host_stays(self):
        out = redact.scrub('clone https://ldbumble:hunter2pass@github.com/northwind/ledger.git now')
        self.assertNotIn('hunter2pass', out); self.assertIn('[redacted:url-credentials]', out)
        self.assertIn('github.com/northwind/ledger.git', out)     # still legible as a URL

    def test_connection_strings_lose_only_the_password(self):
        out = redact.scrub('psql postgres://admin:s3cretPw@db.internal:5432/prod')
        self.assertNotIn('s3cretPw', out); self.assertIn('db.internal:5432/prod', out)
        out = redact.scrub('Server=sql01;Database=books;User Id=sa;Password=Tr0ub4dor;')
        self.assertNotIn('Tr0ub4dor', out); self.assertIn('Server=sql01', out)

    def test_a_private_key_block_goes_whole(self):
        body = ('-----BEGIN RSA PRIVATE KEY-----\n' + 'MIIEowIBAAKCAQEA7x1\n' * 3
                + '-----END RSA PRIVATE KEY-----')
        out = redact.scrub(f'here you go:\n{body}\nthanks')
        self.assertNotIn('MIIEowIBAAKCAQEA7x1', out); self.assertIn('[redacted:private-key]', out)
        self.assertIn('thanks', out)

    def test_a_labelled_secret_goes_even_when_the_value_looks_ordinary(self):
        for line in ['password: hunter2pass', 'API_KEY = abc123def456ghi', 'client_secret: Zx9-Qq_11']:
            out = redact.scrub(line)
            self.assertIn('[redacted:', out)
            self.assertNotIn(line.split(maxsplit=1)[-1].lstrip(':= '), out)

    def test_a_json_client_secret_goes(self):
        raw = '{"client_id": "visible-app", "client_secret": "super-secret-app"}'
        out = redact.scrub(raw)
        self.assertNotIn('super-secret-app', out)
        self.assertIn('visible-app', out)
        self.assertIn('[redacted:secret]', out)

    def test_a_jwt_goes(self):
        jwt = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27u'
        self.assertNotIn(jwt, redact.scrub(f'Authorization: Bearer {jwt}'))


class WhatMustSurviveTests(unittest.TestCase):
    """Over-redaction is a bug too: the coding agent reads these."""

    def test_a_git_sha_is_not_a_secret(self):
        sha = 'da8dae0012ab34cd56ef7890abcdef1234567890'
        self.assertIn(sha, redact.scrub(f'the regression landed in {sha}, please revert it'))

    def test_a_long_hex_digest_in_ordinary_prose_survives(self):
        digest = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
        self.assertIn(digest, redact.scrub(f'the bundle hash is {digest} on master'))

    def test_ordinary_mail_is_returned_unchanged(self):
        body = 'Hi Alex - the March invoices are attached. Can you approve by Friday? Thanks, Dana'
        self.assertEqual(body, redact.scrub(body))

    def test_empty_and_none_are_safe(self):
        self.assertEqual('', redact.scrub('')); self.assertEqual('', redact.scrub(None))


class TheOwnersMailIsNotTouchedTests(unittest.TestCase):
    def test_storing_a_message_keeps_the_body_verbatim(self):
        """A vendor's one-time portal code is exactly the kind of thing that looks like a secret
        and is the whole point of the mail. The inbox is a mirror; only the prompt is scrubbed."""
        from taskuary.store import MemoryStore
        s = MemoryStore()
        body = 'Your portal code is sk-' + 'proj9fK2abcdefghijklmnopqrstuvwx' + ' - expires in 10 minutes'
        mid = s.add_message({'Channel': 'email', 'Direction': 'in', 'FromEmail': 'vendor@example.com',
                             'Subject': 'Your code', 'BodyText': body, 'SentAt': '2026-09-15T09:00:00'})
        self.assertEqual(body, s.get_message(mid)['BodyText'])



class AShownLineCarriesNoPasswordTests(unittest.TestCase):
    """WALK 19: his "Post on our Chirp account (..., username northwind, password chirp-pass)" became the task's title, and the rail, the
    phone and the Advisor's chat carried the password. A prompt keeps it (the agent signs in with it); what is shown never does."""
    LINE = 'Post the budget tip on Chirp - username northwind, my password is Hunter2!x9'

    def test_a_said_password_is_taken_from_what_is_shown_and_only_there(self):
        self.assertEqual(redact.shown(self.LINE), 'Post the budget tip on Chirp - username northwind, my password is [redacted:password]')
        self.assertEqual(redact.shown('password chirp-pass)'), 'password [redacted:password])')
        self.assertEqual(redact.scrub(self.LINE), self.LINE, 'a prompt keeps it: the agent he gave it to signs in with it')
        for t in ('Reset password is broken', 'password reset', 'pin the tab', 'password: [redacted:secret]'): self.assertEqual(redact.shown(t), t)

    def test_his_title_the_phone_and_the_advisor_carry_no_password(self):
        from taskuary import general, lookout, messengers, remote_assistant
        from taskuary.store import MemoryStore
        s = MemoryStore()
        tid = s.create_task({'Title': general.title_of(self.LINE), 'Summary': self.LINE, 'Kind': 'task', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        t = s.get_task(tid)
        self.assertNotIn('Hunter2', t['Title']); self.assertIn('Hunter2', t['Summary'])
        s.update_task(tid, {'Title': 'Chirp: password is Hunter2!x9'}, 'agent')
        self.assertNotIn('Hunter2', s.get_task(tid)['Title'])
        s._exec('UPDATE task SET Title=? WHERE TaskId=?', (self.LINE, tid))          # a title kept from before
        self.assertEqual(s.scrub_titles(), 1); self.assertNotIn('Hunter2', s.get_task(tid)['Title'])
        cid = s.get_connector_by_type('whatsapp')['ConnectorId']
        with mock.patch.object(messengers, 'wa_send') as sent:
            remote_assistant.send(s, 'whatsapp', '15551234567@s.whatsapp.net', f'Open: {self.LINE}', cid, asked=True)
        self.assertTrue(sent.called); self.assertFalse(any('Hunter2' in str(c.args) for c in sent.call_args_list))
        self.assertNotIn('Hunter2', lookout.asked({'type': 'lookout', 'whole': True, 'window': f'TASKS: task{tid} open: {self.LINE}'}))


class SsnAndDateOfBirthTests(unittest.TestCase):
    """The owner, 2026-11-25: "SSN or birthdays are never sent to endpoints, even HIPAA AI". An SSN by its shape or its label, a date of
    birth only by its label - a bare date is a meeting or a deadline. Invented numbers from the never-issued ranges (000, 666, 9xx)."""

    def test_an_ssn_goes_by_its_shape_or_its_label(self):
        for raw, want in [('SSN: 666-12-3456', 'SSN: [redacted:ssn]'), ('ssn 666123456', 'ssn [redacted:ssn]'),
                          ('Social Security Number is 900 12 3456', 'Social Security Number is [redacted:ssn]'),
                          ('my social: 000-11-2222', 'my social: [redacted:ssn]'), ('member 666-12-3456 on file', 'member [redacted:ssn] on file'),
                          ('{"ssn": "900123456"}', '{"ssn": "[redacted:ssn]"}')]:
            self.assertEqual(redact.scrub(raw), want)

    def test_an_ssn_set_as_word_or_a_pdf_sets_it_and_a_label_a_comma_or_a_dash_away_are_taken(self):
        "Red team round 7: an en dash, a no-break space or dots between its parts, and `SSN, ...` / `SSN - ...` / `Date of Birth. ...`, passed."
        for raw in ('666–12–3456', '666 12 3456', '666.12.3456', 'SSN, 666123456', 'SSN — 666123456', 'SSN | 666123456'):
            self.assertNotIn('3456', redact.scrub(raw), repr(raw))
        self.assertEqual(redact.scrub('Date of Birth. 01/05/1990'), 'Date of Birth. [redacted:date-of-birth]')
        for t in ('version 1.2.3', 'v2.10.2026', 'call 555-123-4567', '192.168.10.20', 'ref 666.12.3456.7'):
            self.assertEqual(redact.scrub(t), t, t)

    def test_a_date_of_birth_goes_only_where_a_label_names_it(self):
        for raw, want in [('DOB: 01/02/1980', 'DOB: [redacted:date-of-birth]'), ('date of birth 1980-01-02', 'date of birth [redacted:date-of-birth]'),
                          ('Born on March 3, 1980', 'Born on [redacted:date-of-birth]'), ('birthday is 3rd of March', 'birthday is [redacted:date-of-birth]'),
                          ('"dateOfBirth": "1979-12-31"', '"dateOfBirth": "[redacted:date-of-birth]"'), ('D.O.B. 02/14/1975', 'D.O.B. [redacted:date-of-birth]')]:
            self.assertEqual(redact.scrub(raw), want)

    def test_what_only_looks_like_one_stays(self):
        for t in ('Meeting on 01/02/2026', 'due March 3, 2026', 'invoice 2026-11-25', 'call 555-123-4567', 'zip 12345-6789', 'order 123456789',
                  'DOB unknown, call 02/03/2026?', 'born in 1980', 'a social event on May 3', 'revert da8dae0012345', 'ref 666-12-3456-7'):
            self.assertEqual(redact.scrub(t), t)

    # SECURITY ROUND 5 (H6/H7): three shapes the mask let through, each with the never-issued numbers 078-05-1120 and 666-12-3456
    def test_a_lines_start_is_seen_in_text_that_is_json(self):
        """A newline serialized is the two characters backslash-n, so the letter n stood before whatever began the line and no rule that
        opens on a word's edge saw it: an SSN, a label, a key at a line's start in a tool's answer left whole."""
        import json
        note = 'Erin Blake\n078-05-1120\nSSN: 078051120\nDOB: 01/05/1990\npassword: chirp-pass9\nAKIA' + 'IOSFODNN7EXAMPLE\nSSN\n666123456\tend'
        for text in (json.dumps({'note': note}), json.dumps(json.dumps({'note': note})), json.dumps({'row': json.dumps({'ssn': '078051120', 'dob': '01/05/1990'})})):
            out = redact.scrub(text)
            for raw in ('078-05-1120', '078051120', '01/05/1990', 'chirp-pass9', 'AKIA' + 'IOSFODNN7EXAMPLE', '666123456'): self.assertNotIn(raw, out, text)
        self.assertEqual(redact.scrub('see C:\\reports\\new and call\\n555-123-4567'), 'see C:\\reports\\new and call\\n555-123-4567')

    def test_a_value_whose_label_is_its_key_goes(self):
        """{"ssn": "078051120"} read as data is a bare nine digits under a key: the walkers scrubbed each value alone, so its label was
        never beside it. A value is read under its key - the field it is - by the same rules serialized text always had."""
        import json
        row = {'name': 'Erin Blake', 'ssn': '078051120', 'patient_ssn': 666123456, 'dob': '01/05/1990', 'memberDob': '1990-01-05', 'date_of_birth': '010590',
               'client_secret': 'chirp secret nine', 'order': '078051120', 'date': '010590', 'visit': '12/01/2026', 'max_tokens': 4096, 'ok': True, 'n': None}
        want = {**row, 'ssn': '[redacted:ssn]', 'patient_ssn': '[redacted:ssn]', 'dob': '[redacted:date-of-birth]', 'memberDob': '[redacted:date-of-birth]',
                'date_of_birth': '[redacted:date-of-birth]', 'client_secret': '[redacted:secret]'}
        self.assertEqual(redact.scrub_all({'rows': [row]}), {'rows': [want]})
        hits = []
        self.assertEqual(redact.scrub_body({'input': [{'output': row}]}, hits), {'input': [{'output': want}]}); self.assertEqual(len(hits), 6)
        self.assertEqual(json.loads(redact.scrub_json(json.dumps(row))), want)
        self.assertEqual(redact.scrub_parts([{'type': 'tool_result', 'content': row}]), [{'type': 'tool_result', 'content': want}])
        # ...and JSON held in a string is read as the data it is, a line's start a line's start
        held = redact.scrub_all({'output': json.dumps({'note': 'Erin Blake\nSSN 078051120', 'dob': '010590'})})
        self.assertEqual(json.loads(held['output']), {'note': 'Erin Blake\nSSN [redacted:ssn]', 'dob': '[redacted:date-of-birth]'})

    def test_a_date_of_birth_with_its_digits_run_together_goes_beside_its_label(self):
        for raw, want in [('DOB: 010590', 'DOB: [redacted:date-of-birth]'), ('date of birth 01051990', 'date of birth [redacted:date-of-birth]'),
                          ('"dob": "010590"', '"dob": "[redacted:date-of-birth]"'), ('member_dob=19900105', 'member_dob=[redacted:date-of-birth]')]:
            self.assertEqual(redact.scrub(raw), want)
        for t in ('order 010590', 'batch 01051990 closed', 'DOB 1234567', 'born in 1980'): self.assertEqual(redact.scrub(t), t)

    def test_his_screen_and_store_keep_the_number_only_what_leaves_loses_it(self):
        from taskuary import concierge
        line = 'Patient DOB 04/05/1961, SSN 666-12-3456 - book the follow-up'
        self.assertEqual(redact.shown(line), line); self.assertEqual(concierge.redact(line), line)
        self.assertEqual(redact.secrets(line), line)
        self.assertEqual(redact.scrub(line), 'Patient DOB [redacted:date-of-birth], SSN [redacted:ssn] - book the follow-up')
        self.assertEqual(redact.scrub(redact.scrub(line)), redact.scrub(line))
        self.assertTrue(redact.holds_placeholder(redact.scrub(line)), 'a reply copying it is refused at the send (outbound)')

    def test_a_credential_named_by_any_word_of_its_label_in_any_case_is_taken(self):
        """Red team round 7: an AWS STS answer's SecretAccessKey and SessionToken, a pasted .env's GITHUB_TOKEN= / OPENAI_API_KEY= /
        AWS_SECRET_ACCESS_KEY=, an OAuth answer's access_token and an Authorization: Bearer header all left for the agent whole."""
        import json
        v = 'wJalrXUtnFEMIK7MDENGbPxRfiCYzEXAMPLEKEY'
        sts = json.dumps({'Credentials': {'AccessKeyId': 'ASIAEXAMPLE1234567890', 'SecretAccessKey': v, 'SessionToken': v + 'x',
                                          'Expiration': '2026-12-01T00:00:00Z'}, 'NextToken': 'page-2-of-results'})
        out = json.loads(redact.scrub_json(sts))
        self.assertNotIn(v, json.dumps(out)); self.assertNotIn('ASIAEXAMPLE1234567890', json.dumps(out))
        self.assertEqual((out['Credentials']['Expiration'], out['NextToken']), ('2026-12-01T00:00:00Z', 'page-2-of-results'))   # a cursor pages on
        self.assertNotIn(v, json.dumps(redact.scrub_all({'ok': True, 'output': sts})))      # /api/tools/run's answer to a session (token_gate)
        for line in (f'GITHUB_TOKEN={v}', f'OPENAI_API_KEY={v}', f'AWS_SECRET_ACCESS_KEY={v}', f'https://api.vendor.example/eod?api_token={v}',
                     f'access_token={v}', f'Authorization: Bearer {v}', f'{{"auth_token": "{v}"}}', f'{{"sessionToken": "{v}"}}'):
            self.assertNotIn(v, redact.scrub(line), line)
        for keep in ('{"Key": "exports/ap.csv"}', '{"next_page_token": "abc12345"}', 'the bearer of this letter', 'git sha da8dae00ffe1'):
            self.assertEqual(redact.scrub(keep), keep)


if __name__ == '__main__':
    unittest.main()


def test_a_command_on_his_screen_carries_no_key_or_password():
    """A step's row shows the command the agent ran (the owner, 2026-12-26: "It just says ran command, ran git. It's not useful") - and never what it signed in with."""
    from taskuary.redact import command
    for c in ("curl -u dana:hunter2 https://x.example", "mysql --password=hunter2 -u root db", "mysql -u root -phunter2 db", "mytool login --password hunter2 --dry-run",
              "PGPASSWORD=hunter2 psql -c 'select 1'", "curl -H 'Authorization: Bearer hunter2' https://x.example", 'curl -H "X-Api-Key: hunter2" https://x.example',
              "git push https://dana:hunter2@git.example/x.git", "$env:TOKEN='hunter2'; run", "docker login -u dana -p hunter2", "sshpass -p hunter2 ssh a",
              "gh secret set FOO --body hunter2", "API_KEY=hunter2 node a.js", "python x.py --api-key hunter2", "tool --client-secret 'hunter2 x'"):
        assert 'hunter2' not in command(c) and '[redacted:' in command(c), c
    # ...and what is no secret stays as it was typed
    for c in ("git log --author dana -u", "pytest tests/test_token.py -k password", "rg -n password: src", "npm run build", "tool --token-file a.txt", "sort -u a:b",
              "export GITHUB_TOKEN=$(gh auth token)", "mysql -u root -p db", "git show 2390715edd891371f7e86a19858a4a235e083605"): assert command(c) == c


def test_command_header_value_can_be_long_or_unterminated():
    from taskuary.redact import command

    prefix = 'curl -H "Authorization:'
    long_space = ' ' * 20_000
    assert command(prefix + long_space) == prefix + long_space
    assert command(prefix + long_space + 'Digest response=dummy-value') == prefix + ' [redacted:secret]'
    assert command(prefix + long_space + 'Bearer dummy-value" https://example.invalid') == prefix + ' [redacted:secret]" https://example.invalid'


def test_a_command_hidden_once_is_not_hidden_again():
    from taskuary.redact import command, command_argv

    for c in ("curl -u 'dana:dummy one' https://example.invalid", 'tool --token dummy-key', 'mysql -pdummy-key db'): assert command(command(c)) == command(c)
    line = command_argv(['curl', '-u', 'dana:dummy-key', 'https://example.invalid'])
    assert command(line) == line == 'curl -u [redacted:secret] https://example.invalid'

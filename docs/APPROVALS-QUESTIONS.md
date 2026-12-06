# What waits for your press: the questions only you can answer

The permission audit of 2026-12-06 found places where two of your own rules give two answers for the same act. Nothing below was changed.
Each one is pinned as it stands today in `tests/test_approval_corpus.py` (the rows under `SHELL_OPEN` and `CALLS_OPEN`), so your answer
changes one rule and its rows together.

The two rules that meet:

- **Locked rule 9** - an agent's call that writes, changes, creates, deletes or sends *on any connector* is a card.
- **Your shell ruling (2026-11-30 / 12-01)** - on your own machine "only real dangerous things need approval": destruction, shipping,
  speaking for you and system changes wait; a change you asked for runs.

## 1. A database change you asked for: card, or run?

Today the same statement has two answers. In the shell, `psql -c "UPDATE invoices SET paid = true WHERE id = 9"` runs. Through the
Postgres connection, the same UPDATE is a card. So are INSERT, GRANT and CREATE. Both roads agree that DROP, TRUNCATE and a DELETE or
UPDATE with no WHERE wait.

**Recommendation: keep both as they are, and say why in rule 9.** The shell is your machine and your client; the connection is your
saved sign-in to a system, and rule 9 already says every write there waits.

The rule that would decide it, either way, is one line in one place:

- *Keep:* "a SQL statement through a connection waits unless it is provably one read (`db.read_only`)" - what `databases.kind` does now.
- *Follow the shell:* "a SQL statement through a connection waits only where it destroys data (`shellgate.destroys`)" - `databases.kind`
  would call that one function, and the shell and the connection could never drift again.

## 2. A write sent by `curl` to any site: card, or run?

Today `curl -X POST` or `curl -X DELETE` to any host runs, except to GitHub's and GitLab's APIs, which wait. Your REST connection can only
GET. So an agent that cannot change a system through your connection can change it from the shell, if it holds a key.

**Recommendation: leave it running.** Your 12-01 ruling named exactly this ("a POST to any other host runs"), a script can do the same and
no grammar can read a script, and the agent only holds the keys you put in its folder.

The rule that would change it: "an HTTP client's call with a write method (`shellgate._http_method`) to a host that is not this computer
waits" - one line in `shellgate._http`. Expect more cards on coding tasks: test servers, webhooks, local APIs on another machine.

## 3. `kubectl apply` and `terraform apply`: card, or run?

Today `terraform destroy`, `kubectl delete` and `helm uninstall` wait; `terraform apply`, `kubectl apply`, `helm upgrade` and
`vercel deploy` run. An apply can replace or remove what is running, and it is how a change reaches production.

**Recommendation: they wait, as shipping.** Your ruling already says shipping waits (a push to main, a publish, a merge), and an apply to a
cluster or a cloud account is the same act by another tool.

The rule that would decide it: "a cloud or cluster tool's `apply`, `deploy`, `upgrade` or `rollout` among its subcommand words is a
ship" - one set beside `shellgate._DESTROY`, read by the same function. `terraform plan` and every read stay free.

## 4. Spending your money: does it wait?

Today one paid call waits and four do not. `treg_call` is a card because it spends. `image_generate`, `kling_video`, `runway_video` and
`apify` also spend, and they run as reads because nothing in your systems changes.

**Recommendation: they run, up to a limit you set once.** A picture for a post is the agent doing its work, and a card for each one is the
needless card you asked to remove. A video costs far more than a picture, so one number - "ask me above this much per task" - is the
honest line, not a list of which tools ask.

The rule that would decide it: each executor that spends says so on its own line in `scopes.py` (as `REACHES` does for what reaches
people), and one function compares what the task has spent with your limit. No limit set means today's behaviour. This is a new setting,
so it is yours to ask for.

## 5. Apify actors: a read, or somebody else's code?

Today any Apify actor runs as a read. Most scrape a page. Some post, send messages or fill forms on a site with an account you gave them.

**Recommendation: an actor waits unless you have run it before.** What an actor does cannot be read from its name, and guessing from its
name is the word list your rules forbid. Your own press on the first run of each actor is a fact Taskuary can store and read.

The rule that would decide it: "an actor you have pressed once runs; a new one is a card that names it" - the same shape as "Always
approve this step" on a routine.

## Found on the way, also yours

- **Secrets through the AWS connection.** Operations named `get_...` run as reads, and that includes reading a stored secret
  (`secretsmanager get_secret_value`), a decrypted parameter and a temporary sign-in (`sts get_session_token`). The shell never reads
  `~/.aws`, but the connection will hand the agent a secret kept in AWS. Recommendation: they are walled like every other secret. The
  rule: AWS's own API model marks which outputs are sensitive; read that mark, never a list of names.
- **A message to a queue waits too.** The fix for `aws ses send-email` holds any cloud subcommand with `send` or `publish` in it, so
  `aws sqs send-message` and `gcloud pubsub topics publish` are now cards. They reach a program, not a person. Say so if you want them free.
- **A tag pushed by name runs.** `git push --tags` waits; `git push origin v1.2.0` runs where the checkout cannot say whether that name
  is a tag. A release workflow may start from it.
- **`s3 download_file` stays a card.** It writes a file to a path the agent names on this computer. The `s3_object` reader and
  `get_object` read the same object with no card.
- **An outside tool inside a saved report.** A report whose source is an MCP tool its server never marked read-only is still a card (your Run now)
  when an agent asks, though the same tool called directly now runs on the send filter's verdict. The report's check has no store to read
  the verdict from.

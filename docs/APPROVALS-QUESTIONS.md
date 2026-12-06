# What waits for your press: the questions, and your rulings

The permission audit of 2026-12-06 found places where two of your own rules gave two answers for the same act. You ruled on each the same
day. Every ruling is one rule in one place, with its rows in `tests/test_approval_corpus.py` (`SHELL_RULED`, `CALLS_RULED` and the tests
under them).

The two rules that meet:

- **Locked rule 9** - an agent's call that writes, changes, creates, deletes or sends *on any connector* is a card.
- **Your shell ruling (2026-11-30 / 12-01)** - on your own machine "only real dangerous things need approval": destruction, shipping,
  speaking for you and system changes wait; a change you asked for runs.

## 1. A database change you asked for - RULED: keep both

In the shell, `psql -c "UPDATE invoices SET paid = true WHERE id = 9"` runs. Through the Postgres connection, the same UPDATE is a card;
so are INSERT, GRANT and CREATE. Both roads hold DROP, TRUNCATE and a DELETE or UPDATE with no WHERE.

Why two answers: the shell is your machine and your own client; a connection is your saved sign-in to a system, and rule 9 says every
write there waits. The rule: a SQL statement through a connection waits unless it is provably one read (`db.read_only`, read by
`databases.kind`). Said in `docs/AGENT-DESIGN.md`.

## 2. A write sent by `curl` to any site - RULED: leave it running

`curl -X POST` or `curl -X DELETE` to any host runs, except to GitHub's and GitLab's APIs, which wait. Nothing changed.

## 3. `kubectl apply`, `terraform apply`, `helm upgrade`, `vercel deploy` - RULED: they wait, as shipping

An apply, a deploy, an upgrade or an `up` through a cloud's or a cluster's own CLI is a ship, like a push to main. The rule is one set
beside the destroy verbs (`shellgate._APPLY`, read by `_applied`): the word must be the subcommand's own verb. So these still run with no
card: `terraform plan`, a `--dry-run`, `helm list`, `kubectl get deploy` (a look that names a thing), `aws deploy list-applications`.

Known edges: `kubectl rollout restart` and a bare `vercel` (which deploys) are not held - neither carries one of the four verbs.
`az upgrade`, which updates the az program itself, is held.

## 4. Spending your money - RULED: it runs up to a limit you set once

Settings → Agent permissions → "Ask me before an agent spends more than (dollars, one task)". Blank, the default, never asks - as before.
Set, a picture, a video clip or an Apify run goes ahead while its task stays within the limit; the next one past it is a card that says
what the task has spent and what you set. Your press runs it, and it counts.

Each executor that spends says about how much on its own line (`scopes.SPENDS`): 5 cents a picture or an Apify run, 50 cents a clip.
These are estimates - Taskuary is not told what a call cost, so your provider's bill is the truth. `presspolicy.over` is the one function
that compares. `treg_call` spends too and was already a card on every call; it is not counted.

## 5. Apify actors - RULED: an actor waits until you have pressed it once

An agent's first run of an actor is a card that names it. After your press that actor runs with no card. It is listed under Settings →
Agent permissions with who you trusted, and Remove makes it wait again (`scopes.ONCE`, `presspolicy.pressed`).

An actor named in a report or routine you saved runs as before: saving it was your choice. The rule holds an agent's own call, the
report composer's look-up and the dry run of a report the Assistant proposes.

## Secrets through the AWS connection - RULED: walled, by AWS's own mark

AWS's API model marks each value it treats as sensitive. Every such value is now kept out of the answer of any call on the AWS
connection: a stored secret's value, a decrypted parameter, the keys of a temporary sign-in, a function's environment variables
(`aws.unmarked`). No list of names.

**What is walled is the value, not the operation - a change from what was recommended, and yours to overrule.** AWS marks more than
secrets: `s3 get_object` (an encryption key id), `rds describe_db_instances`, `lambda list_functions` and `ecs describe_task_definition`
all carry a marked value. Walling those operations whole would have taken away ordinary reads with no way on, so the look still runs and
only the marked value is replaced by a line saying it was kept back.

One gap AWS's mark leaves: `ecr get_authorization_token` returns a registry password that the model does not mark. It still reads.

## Still open

- **A message to a queue waits.** `aws sqs send-message` and `gcloud pubsub topics publish` are cards since `aws ses send-email` was
  held: they carry the same verb. They reach a program, not a person. Say so if you want them free.
- **A tag pushed by name runs.** `git push --tags` waits; `git push origin v1.2.0` runs where the checkout cannot say whether that name
  is a tag. A release workflow may start from it.
- **`s3 download_file` stays a card.** It writes a file to a path the agent names on this computer. The `s3_object` reader and
  `get_object` read the same object with no card.
- **An outside tool inside a saved report.** A report whose source is an MCP tool its server never marked read-only is still a card
  (your Run now) when an agent asks, though the same tool called directly runs on the send filter's verdict.

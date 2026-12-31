"""Start Taskuary's synthetic demo backend with outbound network fail-closed.

The listener is created before the socket guard is installed.  Uvicorn may accept
fixture browser connections, but application code cannot open a TCP connection to
a connector, model provider, owner server, or local bridge.
"""
from __future__ import annotations

import asyncio
import os
import socket
import sys
from pathlib import Path


HOST = "127.0.0.1"
PORT = int(os.environ["TASKUARY_PORT"])
if PORT in (7787, 7790, 7796, 7797):
    raise RuntimeError("the browser fixture may not use Taskuary's live ports")
# FRESH: a first start on a machine with nothing set up - not the demo world, still a disposable home and no outbound sockets
FRESH = os.environ.get("TASKUARY_FIXTURE_FRESH") == "1"
# FROZEN: a frozen copy of a real home (tools/frozen_copy.py), looked at by the real-data audit (real-audit.mjs) - taskuary/frozen.py shuts it
FROZEN = os.environ.get("TASKUARY_FROZEN") == "1"
# CAPTURE: a copy of a real home with its sign-ins, the real agents at work, every write caught (taskuary/capture.py, tools/real_walk.py)
CAPTURE = os.environ.get("TASKUARY_CAPTURE") == "1"
if not os.environ.get("TASKUARY_HOME") or (os.environ.get("TASKUARY_DEMO") != "1" and not FRESH and not FROZEN and not CAPTURE):
    raise RuntimeError("the browser fixture requires an isolated demo home")
if FROZEN and (FRESH or os.environ.get("TASKUARY_DEMO") or Path(os.environ["TASKUARY_HOME"]).resolve() == (Path.home() / ".taskuary").resolve()):
    raise RuntimeError("a frozen fixture is a copy of a home, never the owner's own nor the demo")
if CAPTURE and (FRESH or FROZEN or os.environ.get("TASKUARY_DEMO") or Path(os.environ["TASKUARY_HOME"]).resolve() == (Path.home() / ".taskuary").resolve()
                or not os.environ.get("TASKUARY_AGENT_HOME") or Path(os.environ["TASKUARY_AGENT_HOME"]).resolve() == (Path.home() / ".taskuary-agent").resolve()):
    raise RuntimeError("a captured fixture is a copy of a home and an agent home, never the owner's own nor the demo")
if FRESH and os.environ.get("TASKUARY_DEMO"):
    raise RuntimeError("a fresh fixture is not the demo")

listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
listener.bind((HOST, PORT))
listener.listen(128)
listener.setblocking(False)

# Executing this file puts website/browser, rather than the checkout root, first
# on sys.path. Force the fixture to import the code under test from this checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from taskuary import turnend      # ...only now: imported above the line, it was whatever taskuary is installed, not this checkout's


def _pty_own(address) -> bool:
    """pywinpty reads a Windows pty through a loopback socket it opened itself (ptyprocess._read_in_thread): a coding agent's terminal,
    not a connection out. Only winpty's own call, only to loopback - every other connect stays blocked (browser/agent-presses)."""
    host = address[0] if isinstance(address, tuple) else ""
    return host in ("127.0.0.1", "localhost") and sys._getframe(2).f_globals.get("__name__", "").startswith("winpty")


# THE AGENT'S OWN BROWSER, on a recorded real-CLI walk only (TASKUARY_FIXTURE_LOOPBACK=1, set by harness.mjs under REAL_BROWSER): Taskuary reads
# the browser's screencast and DevTools ports on this computer, so loopback - and only loopback - is let through. Without it every read of the
# browser raised, no sign-in was ever raised and the walk ended in a dead end the product does not have. Never set in CI.
LOOPBACK = os.environ.get("TASKUARY_FIXTURE_LOOPBACK") == "1"
# ...AND THE ONE AI A WALK RUNS ON (TASKUARY_FIXTURE_ALLOW=<host>, set by real-run.mjs under EVAL_BRAIN=gateway): its addresses, read before
# the guard is put on, are let through - and nothing else of the outside world. Never set in CI.
# ...`*`: a walk of the whole app (real-run.mjs), where an agent researches and signs up on the web as it would for the owner - never in CI
_ALLOW = os.environ.get("TASKUARY_FIXTURE_ALLOW", "")
def _resolve() -> set: return {a[4][0] for h in _ALLOW.split(",") if h and h != "*" for a in socket.getaddrinfo(h, 443)}
ALLOW = _resolve()
# ...looked up again when an address is not among them (walk 27: the gateway's DNS moved mid-walk, its new address was blocked, and six turns
# failed as the harness's fault - read as the product's)
def _allowed(host) -> bool:
    if str(host) in ALLOW: return True
    try: ALLOW.update(_resolve())
    except OSError: return False
    return str(host) in ALLOW
def _local(host) -> bool: return LOOPBACK and str(host) in ("127.0.0.1", "localhost", "::1") or "*" in _ALLOW.split(",") or bool(_ALLOW) and _allowed(host)


class NoOutboundSocket(socket.socket):
    def connect(self, address):
        if _pty_own(address) or _local(address[0] if isinstance(address, tuple) else ""): return super().connect(address)
        raise RuntimeError(f"browser fixture blocked outbound socket connection to {address!r}")

    def connect_ex(self, address):
        if _local(address[0] if isinstance(address, tuple) else ""): return super().connect_ex(address)
        raise RuntimeError(f"browser fixture blocked outbound socket connection to {address!r}")


def _install_own_reply(app, store):
    """The owner's own line on the task's channel, read back from it as a poll reads it (channels.ingest_own_message) - a recorded flood's
    third voice, and in a captured replay (tools/realloop) his real answer outside the app, at the point he gave it."""
    from fastapi import Body

    @app.post("/api/fixture/own-reply")
    def fixture_own_reply(body: dict = Body(...)):
        from taskuary.channels import ingest_own_message
        ingest_own_message(store, {"external_id": body["id"], "channel": body.get("channel") or "email", "conversation_id": body["conversation"], "source_name": body.get("source") or "",
                                   "subject": body.get("subject") or "", "body": body["body"], "sent_at": body.get("sent"), "to": body.get("to") or []}, "your own reply on the thread - kept for context")
        return {"ok": True}


def _install_fresh_routes(app, store):
    """The starts no API press makes, shaped as triage makes them (browser/agent-starts-at-once): a start that holds the task opening
    for `hold` seconds with no session, then starts its agent (ingest._auto_general); or a start queued behind full agent slots."""
    import threading, time
    from fastapi import Body
    from taskuary import general, ingest

    @app.post("/api/fixture/general/start")
    def fixture_general_start(body: dict = Body(...)):
        tid = int(body["taskId"])
        if body.get("queue"):
            store.enqueue_dispatch(tid, None, "assistant", "2 agents are already running")
            store.add_comment(tid, "router", "agent", "Waiting its turn: 2 agents are already running, and it starts by itself when there is room.")
            return {"queued": True}
        turnend.start(store, tid)
        def start():
            try: time.sleep(float(body.get("hold") or 0)); ingest._auto_general(store, tid)
            finally: turnend.unstart(store, tid)
        threading.Thread(target=start, daemon=True).start()
        return {"opening": True}

    @app.post("/api/fixture/signin-cli")
    def fixture_signin_cli(body: dict = Body(...)):
        """Every CLI's sign-in is the stand-in login (tests/fake_login_cli.py: a wrapped link, then a code prompt - `device`: a code shown to him),
        and what Taskuary opens in his browser is kept in a list here, never opened on this machine (browser/signin-rec.mjs)."""
        from taskuary import clisetup
        fake, opened = str(Path(__file__).resolve().parents[2] / "tests" / "fake_login_cli.py"), []
        clisetup.command = lambda name, login=False: [sys.executable, fake, *(["--device"] if body.get("device") else [])]
        clisetup.agent_env = lambda: {}
        import taskuary.acpadapter as acp; acp.start = lambda name: False
        clisetup.webbrowser = type("Opened", (), {"open": staticmethod(opened.append), "seen": opened})
        return {"ok": True}

    @app.get("/api/fixture/signin-opened")
    def fixture_signin_opened():
        from taskuary import clisetup
        return {"opened": list(getattr(clisetup.webbrowser, "seen", []))}

    @app.post("/api/fixture/coding")
    def fixture_coding(body: dict = Body(...)):
        """A coding task on a repository of the home's own, its agent the stand-in ACP adapter (tests/fake_acp_server.py), Developer mode on -
        what the Connections and New screens would make, without driving them (browser/coding-line-timeline)."""
        import json, subprocess
        from taskuary import agents
        repo = Path(os.environ["TASKUARY_HOME"]) / "ledger"; repo.mkdir(exist_ok=True)
        (repo / "totals.py").write_text("def total(a, tax):\n    return a + tax\n", encoding="utf-8")
        git = lambda *a: subprocess.run([body.get("git") or "git", "-C", str(repo), *a], check=True, capture_output=True)
        git("init", "-q"); git("config", "user.name", "Alex Doyle"); git("config", "user.email", "alex@northwind.example"); git("add", "."); git("commit", "-qm", "start", "--allow-empty")       # ...a second coding task of one home: nothing new to commit
        store.set_setting(agents.DEV_MODE, "1", "owner")
        fake = str(Path(__file__).resolve().parents[2] / "tests" / "fake_acp_server.py")
        # ...under the CLI's own name too: a conversation reopened after a restart starts its session by the name it kept (waitroom.reopen_coding)
        # ...`real`: the CLI on PATH through its own adapter, not the stand-in (a recorded walk with TASKUARY_BROWSER_REAL_CLI)
        conn = {"cmd": "claude", "cwd": str(repo)} | ({} if body.get("real") else {"acp_cmd": [sys.executable, fake]})
        for name in ("coding", "claude"): store.upsert_agent(name, "coding", "cli", json.dumps(conn))
        tid = store.create_task({"Title": body.get("title") or "Comment the ledger totals", "Kind": "coding", "Status": "in_progress"}, "owner")
        # ...`conversation`: the task came from a colleague's mail on that thread, so what is pushed on it later joins this task (a recorded flood)
        if body.get("conversation"):
            store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
            store.add_message({"TaskId": tid, "ExternalId": f"fx-coding-{tid}", "ConversationId": body["conversation"], "Channel": "email", "FromName": "Gail Moreno",
                               "FromEmail": "gail@northwind.example", "ToEmail": "alex@northwind.example", "SourceName": "alex@northwind.example", "Subject": "Ledger totals", "Status": "routed",
                               "BodyText": "Hi Alex, could someone comment the totals function in the ledger? Thanks, Gail"})
        return {"taskId": tid, "repo": str(repo)}

    @app.post("/api/fixture/named-push")
    def fixture_named_push(body: dict = Body(...)):
        """A general task asked from New with the owner's checkout named in his words, Developer mode off; its agent committed the fix there
        and proposed the push (browser/named-push-card: design round 6, D1 - the card was told to the agent and never drawn)."""
        import subprocess
        from taskuary import agents, landing, spawn          # spawn.own_temp: the checkout goes when the fixture server does
        # ...his checkout lives outside Taskuary's own home, which no agent is ever given (floor.kept_secret)
        home = Path(os.environ["TASKUARY_HOME"]); top = Path(spawn.own_temp("tq-ledger-")); repo, bare = top / "ledger", top / "ledger-origin.git"
        G = body.get("git") or "git"        # ...a fresh home's PATH holds only the system's own
        git = lambda cwd, *a, env=None: subprocess.run([G, "-C", str(cwd), "-c", "user.name=Alex Doyle", "-c", "user.email=alex@northwind.example", *a],
                                                       check=True, capture_output=True, env=env)
        repo.mkdir(exist_ok=True); (repo / "totals.py").write_text("def total(a): return round(sum(a))\n", encoding="utf-8")
        git(repo, "init", "-q", "-b", "master"); git(repo, "add", "."); git(repo, "commit", "-qm", "start")
        git(top, "init", "-q", "--bare", str(bare)); git(repo, "remote", "add", "origin", str(bare))     # ...added, never fetched: the walk's shape
        store.set_setting(agents.DEV_MODE, "0", "owner")
        tid = store.create_task({"Title": "Fix the ledger rounding", "Kind": "general", "Status": "in_progress", "OriginBase": "owner",
                                 "Summary": f"Fix the rounding bug in the ledger totals and push it on my press. My checkout is at {repo}"}, "owner")
        store.add_transcript(tid, "run1", "Fixed the rounding.", "claude", str(home))
        later = str(int(time.time()) + 5)
        (repo / "totals.py").write_text("def total(a): return round(sum(a), 2)\n", encoding="utf-8"); git(repo, "add", ".")
        git(repo, "commit", "-qm", "Keep cents in totals", env={**os.environ, "GIT_COMMITTER_DATE": f"{later} +0000", "GIT_AUTHOR_DATE": f"{later} +0000"})
        from taskuary import general
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, "Fix the rounding bug in the ledger totals and push it on my press.")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "Fixed the rounding to cents, its test passes, and it is committed in your checkout.")
        said = landing.from_proposal(store, tid, {"action": "push", "cwd": str(repo), "why": "the rounding fix"})
        return {"taskId": tid, "says": said.get("says")}

    @app.post("/api/fixture/mail-task")
    def fixture_mail_task(body: dict = Body(...)):
        """A task from a mail of Erin Blake's with a reply already drafted for it - the arrival road's draft, waiting (browser/cards-in-their-turn).
        `kind`: the task's kind (general by default; `coding` on the stand-in ACP agent, after /api/fixture/coding); `title` and `sent`: another
        mail of its own, at its own time (browser/walk-presses: an arrival mid-walk)."""
        # ...`watched`: no reply drafted on it, as triage leaves a thread somebody else handles
        # ...the owner named, so a colleague on his own domain is no stranger (senders.own_domains)
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        tid = store.create_task({"Title": body.get("title") or "Vendor review for Erin", "Kind": body.get("kind") or "general", "Status": "open",
                                 "Summary": "Erin Blake asks for our review of the vendor tool"}, "owner")
        # ...`watched`: triage read it as somebody else's to handle - under Watching, a plain to-do no agent works (browser trust on a watched task)
        if body.get("watched"):
            from taskuary import watch
            watch.watch(store, tid, "triage")
        who, addr = ("Paula Vance", "paula@vendor.example") if body.get("stranger") else ("Erin Blake", "erin@northwind.example")
        ch = body.get("channel") or "email"           # ...a chat channel's task (teams, whatsapp): its reply is copied, never sent from here
        mid = store.add_message({"TaskId": tid, "ExternalId": f"fx-{tid}", "Channel": ch, "FromName": who, "FromEmail": addr,
                                 "ToEmail": "alex@northwind.example", **({"SourceName": "alex@northwind.example"} if ch == "email" else {}), "Subject": body.get("title") or "Your review of the tool?", "SentAt": body.get("sent") or "2026-11-10 08:00:00",
                                 "ConversationId": body.get("conversation"),
                                 "BodyText": f"Hi Alex, could you send me your review of the tool? Thanks, {who.split()[0]}", "Status": "routed"})
        if body.get("watched"): return {"taskId": tid, "messageId": mid}
        # ...`owed`: the reply as arrival opens it - no words yet, the agent's to write (ingest: reply_to_agent); `needs`: and its drafter said why not
        if body.get("owed"):
            rid = store.add_review({"TaskId": tid, "MessageId": mid, "Kind": "draft", "Status": "pending", "Origin": "triage", "Channel": "email",
                                    "Reason": "needs a reply: a question for you"})
            if body.get("needs"): store.set_review_draft_needs(rid, body["needs"])
            return {"taskId": tid, "reviewId": rid, "messageId": mid}
        rid = store.add_review({"TaskId": tid, "MessageId": mid, "Kind": "draft_reply", "Status": "pending", "Channel": ch,
                                "DraftText": body.get("draft") or "Hi Erin, here is a long review of every flaw we found in the tool, one by one. Alex"})
        return {"taskId": tid, "reviewId": rid, "messageId": mid}

    @app.post("/api/fixture/draft")
    def fixture_draft(body: dict = Body(...)):
        "A reply drafted on task `taskId` for its first mail, on the mail's channel - a second one waits its turn behind the first (cardqueue)."
        m = store.list_messages(int(body["taskId"]))[0]
        return {"reviewId": store.add_review({"TaskId": int(body["taskId"]), "MessageId": m["MessageId"], "Kind": body.get("kind") or "draft",
                                              "Status": "pending", "Channel": m["Channel"], "DraftText": body["text"]})}

    @app.post("/api/fixture/invite")
    def fixture_invite(body: dict = Body(...)):
        """An Outlook invite from Erin, its Accept drafted on its task, and the calendar a stand-in that answers after `delay` seconds (or
        refuses with `fail`): every calendar press's remote call, slow as Graph and Google can be. Nothing leaves."""
        import json as _json
        from datetime import datetime, timedelta
        from unittest import mock
        from taskuary import calwrite, channels
        me = "alex@northwind.example"
        store.set_setting("owner_email", me, "owner"); store.set_setting("owner_name", "Alex Doyle", "owner")
        ol = store.get_connector_by_type("outlook")
        store.save_connector({"ConnectorId": ol["ConnectorId"], "Active": 1, "Secret": "rt", "ConfigJson": _json.dumps({"auth": "user", "account": me,
                              "granted_scope": "offline_access User.Read Mail.ReadWrite Mail.Send Calendars.ReadWrite"})}, "owner")
        if not any(s.get("Address") == me for s in store.list_sources(False)): store.save_source({"Channel": "email", "Address": me, "Owner": "me", "Active": 1, "ConnectorId": ol["ConnectorId"]}, "owner")
        day = datetime.now() + timedelta(days=1)
        while day.weekday() >= 5: day += timedelta(days=1)
        d, n = day.strftime("%Y-%m-%d"), int(time.time())
        cal = {"kind": "request", "provider": "outlook", "mailbox": me, "event_id": f"ev-{n}", "ical_uid": f"uid-{n}", "update": False, "answered": False, "asks": True,
               "subject": body.get("subject") or "Budget sync", "start": f"{d} 14:30", "end": f"{d} 15:00", "all_day": False,
               "organizer": "Erin Blake", "organizer_email": "erin@northwind.example", "attendees": ["erin@northwind.example", me]}
        def slow(st, env, note):
            time.sleep(float(body.get("delay") or 0))
            if body.get("fail"): raise RuntimeError(body["fail"])
            return {"channel": "calendar", "to": list(env.get("to") or []), "act": env.get("act")}
        calwrite.deliver = slow
        with mock.patch.object(calwrite, "busy", return_value=[]):
            out = ingest.ingest_message(store, {"external_id": f"graph:ev-{n}-request", "channel": "email", "subject": f"Invitation: {cal['subject']}", "body": "Join us",
                                                "from_name": "Erin Blake", "from_email": "erin@northwind.example", "to": [me], "source_name": me,
                                                "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "invite": True, "cal": cal, "mail_meta": {"invite": True, "cal": cal}}, llm=None)
        if not [r for r in store.list_reviews("pending") if r.get("TaskId") == out["task_id"]]: calwrite.draft(store, out["message_id"], "accept", actor="agent")
        return {**out, "taskId": out["task_id"]}

    @app.post("/api/fixture/attach-mail")
    def fixture_attach_mail(body: dict = Body(...)):
        """A mail with files on it (`files`: paths on disk), taken in as the Graph road takes one: its files read for triage, then saved on it."""
        import base64, mimetypes
        from taskuary import channels, server
        atts = [{"id": str(i), "name": Path(p).name, "contentType": mimetypes.guess_type(p)[0] or "application/octet-stream", "size": Path(p).stat().st_size,
                 "contentBytes": base64.b64encode(Path(p).read_bytes()).decode()} for i, p in enumerate(body.get("files") or [])]
        ext = f"fx-att:{time.time()}"
        out = ingest.ingest_message(store, {"external_id": ext, "channel": "email", "subject": body.get("subject") or "Training seats", "body": body.get("body") or "See attached.",
                                            "from_name": "Erin Blake", "from_email": "erin@northwind.example", "conversation_id": body.get("conversation") or ext,
                                            "images": channels.images_for_triage(store, atts), **channels.files_for_triage(atts), "mail_meta": channels.att_marks(atts)}, llm=server._llm())
        if out.get("message_id"): channels.save_attachments(store, out["message_id"], atts, ext)
        return out

    @app.post("/api/fixture/live/poke")
    def fixture_live_poke(body: dict = Body(...)):
        "A write elsewhere wakes every tab - a drafter finishing, a mail landing - with nothing on this page's screen changed (loads-once)."
        store._poke("feed-changed", "task-changed")
        return {"ok": True}

    @app.post("/api/fixture/report")
    def fixture_report(body: dict = Body(...)):
        """A report run landed on the rail - one the owner set up, its rows in the run (`dashboard`: a dashboard's run): what Send to agent on a
        report or a dashboard starts from (browser/send-to-agent)."""
        import json as _json
        title = body.get("title") or "Weekly AR aging"
        cfg = {"type": "dashboard" if body.get("dashboard") else "sql", "title": title}
        sid = store.save_source({"Channel": "report", "Address": title, "Active": 1, "ConfigJson": _json.dumps(cfg)}, "owner")
        mid = store.add_message({"ExternalId": f"fx-report:{time.time()}", "ConversationId": f"report:{sid}", "Channel": "report", "SourceName": title,
                                 "Subject": f"{title} - 3 rows", "SentAt": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "Status": "filed",
                                 "BodyText": body.get("body") or "| Customer | Days | Amount |\n|---|---|---|\n| Payworth | 95 | 1200 |\n| Trainly | 40 | 300 |"})
        from taskuary import funnel
        funnel._SOURCES["at"] = 0
        return {"messageId": mid, "sourceId": sid, "key": f"report:{mid}"}

    # ...A BIG HOME'S SLOW READ (the owner's live app, 2026-12-03: a task's read took 7-18 s): `secs` added to every read of a task's detail
    slow = {"secs": 0.0}
    @app.post("/api/fixture/slow-reads")
    def fixture_slow_reads(body: dict = Body(...)):
        slow["secs"] = float(body.get("secs") or 0); return {"secs": slow["secs"]}
    @app.middleware("http")
    async def slow_reads(request, call_next):
        import asyncio, re
        if slow["secs"] and request.method == "GET" and re.fullmatch(r"/api/tasks/\d+", request.url.path): await asyncio.sleep(slow["secs"])
        return await call_next(request)

    @app.post("/api/fixture/incoming")
    def fixture_incoming(body: dict = Body(...)):
        """A mail from anyone (`from_email`, `from_name`, `subject`, `body`) taken in on the real arrival road, triage and all - a site's code, a vendor's answer.
        `conversation`: on that thread (a reply on a task's own); `verdict`: triage scripted to it, no model."""
        import contextlib, json
        from unittest import mock
        from taskuary import server
        ext = f"fx-in:{time.time()}"
        llm = (lambda *a, **k: json.dumps(body["verdict"])) if body.get("verdict") else server._llm()
        with mock.patch.object(ingest, "_spawn") if body.get("verdict") else contextlib.nullcontext():
            return ingest.ingest_message(store, {"external_id": ext, "channel": "email", "subject": body.get("subject") or "", "body": body.get("body") or "",
                                                 "conversation_id": body.get("conversation") or ext, "from_name": body.get("from_name") or "", "from_email": body["from_email"],
                                                 "to": ["alex@northwind.example"], "source_name": "alex@northwind.example"}, llm=llm)

    @app.post("/api/fixture/press-page")
    def fixture_press_page(body: dict = Body(...)):
        """The owner's press on a page handed to him (a sign-up, a held click): the button of the page's form clicked in the task's own browser,
        as his click in the pane is - over its DevTools socket, so the page's own submit runs and is heard. A walk's stand-in for his hand."""
        from taskuary import general, signin
        s = general._live_of(int(body["taskId"]))
        if not s: return {"ok": False, "why": "no live session"}
        c = signin.connect(s.sid)
        try: return {"ok": bool(c.js("(() => { const b = document.querySelector('form button, form [type=submit]'); if (b) { b.click(); return true; }"
                                     " const f = document.querySelector('form'); if (f) { f.requestSubmit(); return true; } return false; })()"))}
        finally: c.close()

    @app.post("/api/fixture/started-run")
    def fixture_started_run(body: dict = Body(...)):
        """A task a run started with nobody typing: a routine's run (`routine`) or a report's (else), its agent's first turn done - what its chat
        opens with (browser/start-line)."""
        import json as _json
        from taskuary import general
        title = body.get("title") or ("Weekly post drafts" if body.get("routine") else "Late invoices check")
        cfg = {"type": "agent", "access": "write", "title": title, "prompt": "Draft three posts about this week at Northwind"} if body.get("routine") else {"type": "sql", "title": title}
        sid = store.save_source({"Channel": "report", "Address": title, "Active": 0, "ConfigJson": _json.dumps(cfg)}, "owner")
        tid = store.create_task({"Title": f"{title} - run" if body.get("routine") else "Two invoices past due", "Kind": "general", "Status": "open",
                                 "Summary": "" if body.get("routine") else "Find out why the two Payworth invoices are past due",
                                 **({"Source": "workflow", "SourceRef": f"workflow:{sid}"} if body.get("routine") else {"Source": "report"})}, "schedule")
        if not body.get("routine"):
            store.add_message({"TaskId": tid, "ExternalId": f"fx-run:{tid}", "ConversationId": f"report:{sid}", "Channel": "report", "SourceName": title,
                               "Subject": f"{title} - 2 rows", "BodyText": "| Vendor | Days |\n| Payworth | 45 |", "Status": "routed"})
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, "WORKFLOW RUN: ..." if body.get("routine") else "Find out why the two Payworth invoices are past due")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "Three drafts are ready below." if body.get("routine") else "Both invoices wait on a purchase order from Erin Blake.")
        return {"taskId": tid}

    @app.post("/api/fixture/session")
    def fixture_session(body: dict = Body(...)):
        """The task's live session put where time would put it: `ended` (closed, forgotten) or `idled` (closed quietly, the next line wakes it) -
        or `killed`: its process dies under it, as a crash takes it - nothing of Taskuary's closes it (a recorded walk: a turn that fails)."""
        from taskuary import terminal
        tid = int(body["taskId"]); t = general._live_of(tid)
        if t is None: return {"ok": False, "why": "no live session"}
        if body.get("state") == "killed":
            import subprocess
            from taskuary import clipool
            lv = clipool._POOL.get(f"general:{tid}")          # a chat agent's kept CLI: a process of its own, or an ACP connection's
            ps = [p for p in (getattr(getattr(t, "client", None), "p", None), getattr(lv, "p", None), getattr(getattr(lv, "client", None), "p", None), getattr(t, "pty", None)) if p is not None]
            for p in ps:
                # ...the whole tree: a CLI is node under a shell, and the shell alone dying leaves it at work
                if os.name == "nt" and getattr(p, "pid", None): subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
                else: p.kill()
            return {"ok": bool(ps)}
        if body.get("state") == "idled":
            t.last -= 10 ** 6; was = general.idle_for; general.idle_for = lambda: 0
            try: ok = t.idle_out()
            finally: general.idle_for = was
            return {"ok": ok, "why": t.idle_why()}
        t.close(); general.drop_session(tid); terminal.SESSIONS.pop(t.sid, None)
        return {"ok": True}

    PAGES = {}
    @app.post("/api/fixture/browser-page")
    def fixture_browser_page(body: dict = Body(...)):
        """The task's agent with its browser open on `url` - agent-browser is not here, so its state is said for it (browser/hand-over): the page
        a step is handed over on. `close`: the browser closed under it."""
        from taskuary import browserview, terminal
        tid = int(body["taskId"])
        if body.get("close"): PAGES.pop(tid, None)
        else: PAGES[tid] = body.get("url") or "https://portal.vendor.example/login"
        if not getattr(browserview.state, "fixture", False):
            real = browserview.state
            def state(sid, fresh=False):
                url = PAGES.get(getattr(terminal.SESSIONS.get(str(sid)), "task_id", None))
                return {"open": True, "url": url, "port": 0} if url else real(sid, fresh)
            state.fixture = True; browserview.state = state
        return {"ok": True}

    @app.post("/api/fixture/your-turn")
    def fixture_your_turn(body: dict = Body(...)):
        """The task's live agent hands its page over (browserview.your_turn), as a coding agent's marker does - any kind's session, so a coding
        task's hand-over is laid out beside its chat as a chat task's is (browser/one-layout)."""
        from taskuary import browserview, terminal
        tid = int(body["taskId"])
        sid = next((s for s, t in list(terminal.SESSIONS.items()) if getattr(t, "task_id", None) == tid and getattr(t, "alive", True)), None)
        if not sid: return {"ok": False, "why": "no live session on the task"}
        return {"ok": True, "sid": sid, "request": browserview.your_turn(store, tid, sid, body.get("what") or "sign in to the vendor portal", watch=False)}

    @app.post("/api/fixture/outbox")
    def fixture_outbox(body: dict = Body(...)):
        """A mailbox that sends nowhere: every send is a line in the home's outbox.jsonl and answers as sent (a recorded walk presses Send
        and Send and close). The fixture has no connection out, so nothing can leave either way."""
        import json
        from taskuary import outbound, server
        from taskuary import store as store_mod
        me = "alex@northwind.example"
        store_mod.set_owner(store, "Alex Doyle", me, "owner")     # ...the one door: the agents' documents name him too
        # ...AND A MAILBOX STANDS BEHIND IT, as a connected one does (walks 15-16: with none, a new email's sent row named no mailbox, so
        # store.wrote_to_locally - scoped by mailbox - never saw it, and the person written to stood as a stranger 30 s later): an email
        # source of his address, with no connector to poll it, and every receipt naming the mailbox it left from
        if not any(s.get("Channel") == "email" for s in store.list_sources(active_only=False)):
            store.save_source({"Channel": "email", "Address": me, "Owner": "me", "Active": 1}, "fixture")
        box = Path(os.environ["TASKUARY_HOME"]) / "outbox.jsonl"
        def out(*a, **k):
            if body.get("fail"): raise RuntimeError(body["fail"])         # ...a mailbox that refuses: a press whose act fails (`fail` its words)
            if body.get("delay"): time.sleep(float(body["delay"]))          # ...a mailbox that takes its time over each send (browser/bulk-card-queue)
            keep = lambda v: v if isinstance(v, (str, list, int, type(None))) else type(v).__name__
            with box.open("a", encoding="utf-8") as f: f.write(json.dumps({"args": [keep(x) for x in a[1:]], "kw": {n: keep(v) for n, v in k.items()}}, default=str) + "\n")
            # ...whom it went to as the send was given it: send_out takes `to` third in line, a reply by name - "gail@" for every new email told
            # its agent both went to the wrong person (the real-CLI card walk, 2026-11-18)
            to = k.get("to") or (a[2] if len(a) > 2 and isinstance(a[2], (list, str)) and a[0] is not None and isinstance(a[1], str) else None)
            return {"channel": "email", "to": ([to] if isinstance(to, str) else to) or ["gail@northwind.example"], "cc": k.get("cc") or [], "mailbox": me}
        outbound.send_out = outbound.reply_to_message = out
        # ...the MAILBOX is the fixture's, so a letter's card needs no Connect - but a post's network is not: its card reads its own connection
        # (walk 8, 2026-11-20: stubbed for every card, the walk drew "Post to LinkedIn" over a network never connected and read it as the app's)
        real = getattr(outbound.review_connect, "real", outbound.review_connect)
        outbound.send_block = lambda *a, **k: ""
        outbound.review_connect = lambda st, r, memo=None: real(st, r, memo) if r.get("Kind") == "action" else None
        outbound.review_connect.real = real
        server._refresh_chat_context = lambda *a, **k: {}          # no mailbox to read before a Send
        return {"ok": True, "outbox": str(box)}

    @app.post("/api/fixture/act-card")
    def fixture_act_card(body: dict = Body(...)):
        """A task whose agent set up an act a connector declares a card for (ActionCard): a comment on a tracker item by default (`post`: the
        proposal itself), waiting on the owner's press - its connection made (`connected`) or not, so the card offers Connect (browser/act-card-press)."""
        import json
        tid = store.create_task({"Title": body.get("title") or "Comment on the ledger ticket", "Kind": "general", "Status": "open"}, "owner")
        # ...`lands`: the connected system takes it - a stand-in executor answering with where it went (nothing leaves the fixture either way)
        if body.get("lands"):
            from taskuary import reports
            reports.REGISTRY[body["lands"]] = lambda cfg: {"rows": [{"url": "https://social.example/alex/posts/1", "saw": {k: cfg.get(k) for k in ("text", "body", "publish", "visibility")}}], "columns": ["url"]}
        if body.get("refuses"):
            from taskuary import reports
            def refused(_cfg):
                raise RuntimeError("The fixture service declined the post.")
            reports.REGISTRY[body["refuses"]] = refused
        ctype = (body.get("post") or {}).get("type", "jira_comment").split("_")[0]
        cid = store.save_connector({"Type": ctype, "Name": "Northwind " + ctype, "ConfigJson": json.dumps({"base_url": "https://tracker.northwind.example", "email": "alex@northwind.example"}),
                                    "Secret": "fixture-token", "Active": 1}, "owner") if body.get("connected") else None
        p = body.get("post") or {"action": "run_tool", "type": "jira_comment", "item": "NW-12", "body": "Fixed in the ledger totals, Erin - deployed this morning."}
        if cid: p = {**p, "connector_id": cid}
        legacy = {"Status": "rejected", "DecidedBy": "owner"} if body.get("legacy_dismissed_read") else {"Status": "pending"}
        rid = store.add_review({"TaskId": tid, "Kind": "action", **legacy, "Origin": "agent", "DraftText": json.dumps(p), "Reason": body.get("reason") or "the comment Erin asked for"})
        return {"taskId": tid, "reviewId": rid}

    @app.post("/api/fixture/review-rows")
    def fixture_review_rows(body: dict = Body(...)):
        """A task holding the review rows given as they are stored - one of each kind the one review card draws (browser/one-card.mjs): `mail`
        a colleague's message it answers, `source` the task's SourceRef (a GitHub issue's link), `github` a stand-in GitHub that takes a comment,
        `refuses` a run_tool type whose press fails, `kind` the task's kind (a coding task's chat is drawn as a chat task's). Nothing leaves the fixture: every send is the outbox's (/api/fixture/outbox)."""
        import json
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        tid = store.create_task({"Title": body.get("title") or "Review the card", "Kind": body.get("kind") or "general", "Status": "open",
                                 "SourceRef": body.get("source") or None, **({"OriginBase": "owner"} if body.get("own") else {})}, "owner")      # ...`own`: his own task, no card held for Trust
        mid = store.add_message({"TaskId": tid, "ExternalId": f"fx-rows-{tid}", "Channel": body.get("channel") or "email", "FromName": "Erin Blake",
                                 "FromEmail": "erin@northwind.example", "ToEmail": "alex@northwind.example", "Subject": body.get("subject") or "Vendor plans",
                                 **({"SourceName": "alex@northwind.example"} if (body.get("channel") or "email") == "email" else {}),      # ...the mailbox a poll stores it under: his Trust is kept per mailbox (senders.vouch)
                                 "SentAt": "2026-11-24 08:00:00", "BodyText": body.get("mail") or "Hi Alex, could you send me the plans? Thanks, Erin", "Status": "routed",
                                 "ConversationId": body.get("conversation") or f"fx-rows-{tid}",       # ...her thread, a later mail on it joins the task (/api/fixture/incoming)
                                 # ...`meta`: what the poller kept on it - the line it quotes (ingest.with_parent), a one-to-one mark
                                 **({"MailMetaJson": json.dumps(body["meta"])} if body.get("meta") else {})})
        if body.get("github"):
            from taskuary import ci, github
            github.comment_issue = lambda *a, **k: "https://github.example/northwind/ledger/issues/12#issuecomment-1"
            ci._conn = lambda *a, **k: {"Secret": "fixture-token"}
        # ...`connect`: the network's card connected, its act landing on a stand-in that answers with where it went
        # ...several at once (a list): each post goes on its own network's card (browser/card-line.mjs)
        cids = {}
        for net in ([body["connect"]] if isinstance(body.get("connect"), str) else body.get("connect") or []):
            from taskuary import reports
            c = store.get_connector_by_type(net)
            cids[net] = store.save_connector({"ConnectorId": c["ConnectorId"], "Active": 1, "Secret": "fixture-token", "Roles": "tool"}, "owner")
            reports.REGISTRY[f"{net}_post"] = lambda cfg: {"rows": [{"url": "https://social.example/alex/posts/1"}], "columns": ["url"]}
        # ...after `connect`: a connected network whose press fails
        if body.get("refuses"):
            from taskuary import reports
            def refused(_cfg): raise RuntimeError("LinkedIn refused the post: the token has expired - sign in again on its card.")
            reports.REGISTRY[body["refuses"]] = refused
        # ...`stands_in`: a network never set up whose Test and post answer from a stand-in - its setup filled under the card passes for real
        if body.get("stands_in"):
            from taskuary import reports
            t = body["stands_in"]
            reports.REGISTRY[f"{t}_me"] = lambda cfg: {"rows": [{"handle": "alex.social.example", "followers": 12, "posts": 3}], "columns": ["handle"]}
            reports.REGISTRY[f"{t}_post"] = lambda cfg: {"rows": [{"url": "https://social.example/alex/posts/1"}], "columns": ["url"]}
        for r in body.get("rows") or []:
            d = r.get("DraftText")
            if cids and isinstance(d, dict):
                cid = cids.get(str(d.get("type") or "").removesuffix("_post")) or next(iter(cids.values()))
                r["DraftText"] = {**d, "connector_id": cid}
        # ...the agent's turn that set the cards up, as a chat with turns holds them (each card stands in the turn that raised it)
        from taskuary import general
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, body.get("ask") or "Set it up for my press.")
        store.add_transcript(tid, "run1", "Set it up.", "claude", os.environ["TASKUARY_HOME"])
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, body.get("answer") or "It is set up below and waits for your press.")
        # ...`items` (with a `source` of "batch:..."): the reviewed items its cards end, each with what was found on it and what others wrote on it
        for n, it in enumerate(body.get("items") or [], 1):
            conv, say = f"gh:{it['repo']}#{it['number']}", lambda i, who, text: store.add_message({"TaskId": tid, "ExternalId": f"fx-{conv}-{i}", "Channel": "github",
                "ConversationId": conv, "FromName": who, "Subject": it["title"], "BodyText": text, "Status": "routed", "SentAt": f"2026-11-24 08:0{i}:00"})
            m = say(0, "dev", "[pull request by dev - association: CONTRIBUTOR]\n" + it["title"])
            for i, s in enumerate(it.get("said") or [], 1): say(i, s["who"], s["text"])
            store.add_batch_item(tid, conv, m, n, it["title"], f"https://github.com/{it['repo']}/pull/{it['number']}")
            store.update_batch_item(tid, conv, {"State": "needs_you", "Result": it["found"], "Propose": it["propose"], "Sha": f"head{n}"})
        rids = [store.add_review({"TaskId": tid, "Status": "pending", "Origin": "agent", **({"MessageId": mid} if r.pop("answers", False) else {}),
                                  **{k: (json.dumps(v) if k in ("DraftText", "Deliver") and not isinstance(v, str) else v) for k, v in r.items()}})
                for r in [dict(x) for x in body.get("rows") or []]]
        # ...and what a filed review does not take at its filing (a batch, a failure kept, when it was decided), as the run that set it writes it
        for rid, r in zip(rids, body.get("rows") or []):
            for k in ("Batch", "Form", "ActError", "DecidedAt", "FinalText"):
                if r.get(k): store._exec(f"UPDATE review SET {k}=? WHERE ReviewId=?", (r[k], rid))
        return {"taskId": tid, "reviewIds": rids, "messageId": mid}

    @app.post("/api/fixture/overcome")
    def fixture_overcome(body: dict = Body(...)):
        """A held sign-up his press could not make - its card failed - and then (`taskId`) the same sign-up made on a later try: what the card
        reads after (browser/overcome-card, design round 6 D3)."""
        import json
        from taskuary import browsergate, general
        from taskuary.shellgate import FAILED
        if body.get("taskId"):
            return {"rids": browsergate.overcome(store, int(body["taskId"]), "rentscope.example", "Done on a later try: the account on rentscope.example was made", signup=True)}
        tid = store.create_task({"Title": "Get data vendor trials", "Kind": "general", "Status": "in_progress", "OriginBase": "owner"}, "owner")
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, "Get trials on the data vendors Erin listed.")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "RentScope's sign-up is filled in; it waits on your press.")
        p = {"action": "browser_act", "sid": "fx", "args": ["signup"], "signup": "rentscope.example", "site": "rentscope.example",
             "url": "https://www.rentscope.example/signup", "command": "send the sign-up form on rentscope.example", "what": "Submit the sign-up on RentScope"}
        rid = store.add_review({"TaskId": tid, "Kind": "action", "Status": "pending", "Origin": "agent", "DraftText": json.dumps(p),
                                "Reason": "held before it ran, in the agent's browser: Submit the sign-up on RentScope"})
        store.decide_review(rid, "superseded", None, "owner", note=FAILED)
        store.review_act_failed(rid, f"No account: rentscope.example kept its sign-up form up. {general.AGENT_TOLD}", "owner")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "RentScope is active now - I signed up again with the form fixed.")
        return {"taskId": tid, "reviewId": rid}

    @app.post("/api/fixture/held-pair")
    def fixture_held_pair(body: dict = Body(...)):
        """A held browser step on Erin's portal at the front of the line, and the reply to Gail Moreno raised after it (cardqueue): the live
        shape of TQ-1435 - the hold read "1 of 2 · next: the reply to Gail Moreno" with the reply's box drawn under it (browser/one-box)."""
        import json
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        tid = store.create_task({"Title": "Vendor portal access for Gail", "Kind": "general", "Status": "in_progress", "OriginBase": "owner"}, "owner")
        mail = lambda n, at, text: store.add_message({"TaskId": tid, "ExternalId": f"fx-{tid}-{n}", "Channel": "email", "FromName": "Gail Moreno",
            "FromEmail": "gail@northwind.example", "ToEmail": "alex@northwind.example", "SourceName": "alex@northwind.example", "Subject": "Portal access?", "SentAt": at, "BodyText": text, "Status": "routed"})
        # ...her first mail was answered already: a reply that went, a round before (the live shape's task had one)
        first = mail(1, "2026-11-18 08:00:00", "Hi Alex, do we have the vendor portal yet? Gail")
        sent = store.add_review({"TaskId": tid, "MessageId": first, "Kind": "draft_reply", "Status": "pending", "Channel": "email", "DraftText": "Hi Gail, not yet - on it today. Alex"})
        store.decide_review(sent, "approved", None, "owner")
        store._exec("UPDATE review SET CreatedAt='2026-11-18 08:05:00', DecidedAt='2026-11-18 08:10:00' WHERE ReviewId=?", (sent,))
        mid = mail(2, "2026-11-18 09:00:00", "Thanks - can you get me into it once it is set up? Gail")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "The invite form on Erin's portal is filled in; it waits on your press, then the reply to Gail.")
        p = {"action": "browser_act", "sid": "fx", "args": ["click", "@e4"], "site": "portal.vendor.example", "url": "https://portal.vendor.example/invite",
             "command": "send the invite on portal.vendor.example", "what": "Send Gail's invite on the vendor portal"}
        act = store.add_review({"TaskId": tid, "Kind": "action", "Status": "pending", "Origin": "agent", "DraftText": json.dumps(p),
                                "Reason": "held before it ran, in the agent's browser: Send Gail's invite on the vendor portal"})
        rid = store.add_review({"TaskId": tid, "MessageId": mid, "Kind": "draft_reply", "Status": "pending", "Channel": "email",
                                "DraftText": "Hi Gail, you're invited - the email from the portal is on its way. Alex"})
        return {"taskId": tid, "actId": act, "reviewId": rid}

    @app.post("/api/fixture/change-card")
    def fixture_change_card(body: dict = Body(...)):
        """A routine of his and the agent's ask to change its instructions, queued as the agent's change_routine is (proposals.queue) - the change
        card (browser/change-card.mjs). `was`/`now`: its instructions before and as proposed. GET /api/fixture/routine/<id> reads what was saved.
        `cfg`: more of the routine as saved (its goal, browser, skill); `skill`: {name, text} a skill of his, written first; `change`: more of the
        agent's ask (goal, browser); `skill_edit`: {name, text, why} the agent's change to a skill - or a new one - as a second task's card."""
        import json
        from taskuary import general, proposals, skills
        if body.get("skill"): skills.write(body["skill"]["name"], body["skill"]["text"])
        cfg = {"type": "agent", "access": "write", "title": body.get("title") or "Social post drafts", "prompt": body["was"], "cron": "0 9 * * 1", **(body.get("cfg") or {})}
        sid = store.save_source({"Channel": "report", "Address": cfg["title"], "Owner": "owner", "Active": 1, "ConfigJson": json.dumps(cfg)}, "owner")
        tid = store.create_task({"Title": "Make the posts shorter", "Kind": "general", "Status": "open"}, "owner")
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, "Make future LinkedIn posts short.")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "I rewrote the routine's instructions - the card below changes it on your press.")
        rv = proposals.queue(store, tid, {"action": "change_routine", "routine": cfg["title"], "prompt": body["now"], "why": body.get("why") or "Make future posts short",
                                          **(body.get("change") or {})})
        out = {"taskId": tid, "sourceId": sid, "review": rv}
        return out

    @app.post("/api/fixture/routine")
    def fixture_routine_seed(body: dict = Body(...)):
        "A routine of his as saved (`cfg`), and the skill it uses written first (`skill`: {name, text}) - no card: what a walk's agent finds and changes."
        import json
        from taskuary import skills, workflows
        if body.get("skill"): skills.write(body["skill"]["name"], body["skill"]["text"])
        cfg = {"type": "agent", "access": "write", **body["cfg"]}
        # ...by the editor's own save: a new routine starts on its next slot, never on the next tick (workflows.save)
        return {"sourceId": workflows.save(store, {"Channel": "report", "Address": cfg["title"], "Owner": "owner", "Active": 1, "ConfigJson": json.dumps(cfg)}, "owner")}

    @app.post("/api/fixture/routine-runs")
    def fixture_routine_runs(body: dict = Body(None)):
        """A routine run on two days on its one task (browser/routine-fresh.mjs): each day its agent - stood in here, no model - asks the same
        question for the day's idea, and the first day also left a post for his press. What the page must draw: the second day open, with its own
        live questions card, and the first day folded above it as "Earlier runs (1)"."""
        import json
        from unittest import mock
        from taskuary import general, ingest, workflows, workerstate as ws
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        cfg = {"type": "agent", "access": "write", "title": "Social post drafts", "cron": "0 8 * * *",
               "prompt": "Draft today's social posts for Northwind. Ask once for the day's idea if I have not given one."}
        sid = workflows.save(store, {"Channel": "report", "Address": cfg["title"], "Owner": "owner", "Active": 1, "ConfigJson": json.dumps(cfg)}, "owner")
        q = "What idea would you like today's Northwind posts to focus on?"
        def day(n, said, post):
            def agent(st, tid, brief=None):
                st.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, brief)
                time.sleep(1.1)
                st.add_comment(tid, "assistant", general.ASSISTANT_TYPE, said)
                ws.record(st, tid, f"fx-day-{n}", "input_needed", request_id=ws.request_id_for(q), text=q, source="api")
                if post: st.add_review({"TaskId": tid, "Kind": "action", "Status": "pending", "Origin": "agent", "Reason": "the post you asked for",
                                        "DraftText": json.dumps({"action": "run_tool", "type": "x_post", "text": post})})
            with mock.patch.object(ingest, "_auto_general", agent): return workflows.run(store, store.get_source(sid), background=False)["task_id"]
        tid = day(1, f"Yesterday's draft is below for your press. {q}", "Fresh sourdough at Northwind Bakery - three flavors, from Friday.")
        from taskuary import chatlog
        # ...its log the record, as on his home that was frozen long ago (chatlog.migrate): never rebuilt from the old list at the page's first read
        with store.lock:
            store.cx.execute("INSERT INTO chatlog_task (TaskId, Rev, Migrated) VALUES (?, 1, datetime('now')) ON CONFLICT(TaskId) DO UPDATE SET Migrated=excluded.Migrated", (tid,))
            store.cx.commit()
        chatlog.read(store, tid)
        # ...`closed`: the first day's post went at his press and he marked the day done - the second run opens the task again (workflows.land)
        if (body or {}).get("closed"):
            for r in store._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,)):
                store.decide_review(r["ReviewId"], "approved", None, "owner")
            store.update_task(tid, {"Status": "done"}, "owner")
        time.sleep(2.2)
        day(2, f"Today's drafts wait on your topic. {q}", None)
        return {"taskId": tid, "sourceId": sid}

    @app.get("/api/fixture/skill/{name}")
    def fixture_skill_page(name: str):
        from taskuary import skills
        return {"text": skills.read(name)}

    @app.post("/api/fixture/filed-news")
    def fixture_filed_news(body: dict = Body(None)):
        """Two tasks of Erin Blake's, one open and one he closed, and a line triage read as nothing new filed onto each - Gail's onto the closed one,
        Erin's onto the open one - as ingest's filed road leaves them (status, route, verdict, the chat's arrival). browser/filed-news.mjs"""
        from taskuary import chatlog, processing_unread
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        store.set_setting(processing_unread.FILED_SINCE, "2000-01-01 00:00:00", "fixture")
        def task(title, ask, status):
            tid = store.create_task({"Title": title, "Kind": "general", "Status": "open", "Summary": ask}, "owner")
            store.add_message({"TaskId": tid, "ExternalId": f"fx-ask-{tid}", "Channel": "teams", "FromName": "Erin Blake", "FromEmail": "erin@northwind.example",
                               "Subject": "", "SentAt": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 7200)), "BodyText": ask,
                               "ConversationId": f"fx-room-{tid}", "Status": "routed"})
            if status == "done": store.update_task(tid, {"Status": "done"}, "owner")
            return tid
        def filed(tid, who, addr, words):
            mid = store.add_message({"TaskId": tid, "ExternalId": f"fx-filed-{tid}", "Channel": "teams", "FromName": who, "FromEmail": addr, "Subject": "",
                                     "SentAt": time.strftime("%Y-%m-%d %H:%M:%S"), "BodyText": words, "ConversationId": f"fx-room-{tid}", "Status": "filed"})
            store.add_route(mid, tid, "attach", None, "triage: fyi - nothing new to do · kept on it", [], "triage", verdict={"intent": "fyi", "why": "a thank-you"})
            chatlog.came_in(store, tid)
            return mid
        open_t = task("Send Erin the August statement", "Can you send me the August statement?", "open")
        shut_t = task("Fix the office printer queue", "The printer queue is stuck again", "done")
        return {"open": open_t, "closed": shut_t, "filedOpen": filed(open_t, "Erin Blake", "erin@northwind.example", "fyi I am out on Friday"),
                "filedClosed": filed(shut_t, "Gail Moreno", "gail@northwind.example", "Thanks - the printer works again!")}

    @app.get("/api/fixture/routine/{sid}")
    def fixture_routine(sid: int):
        import json
        return json.loads((store.get_source(sid) or {}).get("ConfigJson") or "{}")

    @app.post("/api/fixture/waiting-call")
    def fixture_waiting_call(body: dict = Body(...)):
        """A turn at work on one call that has waited `secs` seconds (browser/waiting-call.mjs): the browser opening a video search - the
        shape another owner's turn stood in for five minutes with no word (2026-11-29)."""
        from taskuary import chatlog
        tid = store.create_task({"Title": "What about the MSO", "Kind": "general", "Status": "open"}, "owner")
        store.add_comment(tid, "owner", "user", "what about the MSO")
        n = chatlog.step(store, tid, "fx-wait", "c1", {"k": "tool", "name": "mcp__taskuary__browser", "text": "open",
                                                       "args": {"act": "open", "url": "https://www.youtube.example/results?search_query=MSO+explained"}})
        with store.lock: store.cx.execute("UPDATE chatlog SET At=At-? WHERE Id=?", (float(body.get("secs") or 25), n)); store.cx.commit()
        # ...and the task at work, as it is while its call runs (no session of a real agent: its start in flight alone says it)
        from taskuary import general
        turnend.start(store, tid)
        return {"taskId": tid}

    @app.post("/api/fixture/agent-says")
    def fixture_agent_says(body: dict = Body(...)):
        """The task's agent says `text` in a later turn - as one woken on the task does (browser/cards-stay.mjs: its words while a card still
        waits stand above the card) - and, with `rows`, raises those review rows beside what the task holds (a post beside a routine change)."""
        import json
        from taskuary import general
        tid = int(body["taskId"])
        rids = [store.add_review({"TaskId": tid, "Status": "pending", "Origin": "agent",
                                  **{k: (json.dumps(v) if k in ("DraftText", "Deliver") and not isinstance(v, str) else v) for k, v in r.items()}})
                for r in body.get("rows") or []]
        if body.get("text"): store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, body["text"])
        # ...`end`: and its turn ends there, as a worker records it (browser/queue-rec.mjs C: the tabs moved off a card come back after it)
        if body.get("end"):
            from taskuary import workerstate
            workerstate.record(store, tid, "run1", "turn_end", text=body.get("text") or "", source="api")
        return {"ok": True, "reviewIds": rids}

    @app.post("/api/fixture/chat-step")
    def fixture_chat_step(body: dict = Body(...)):
        """One step of a turn at work, as its agent's trace and tools write it (browser/order-rec.mjs - the owner's live app, 2026-12-02: a page
        shown, then a question, then a video made while it waited): `start` a task with his line and a turn at work; `show` a picture of the
        task's folder handed over by the show tool; `ask` its question card; `say` its words; `work` a command it ran; `end` the turn. His answer goes by the page's own route (/api/reviews/{id}/decide)."""
        import base64, json, time
        from taskuary import agenttools, chatlog, general, outputs, proposals
        if body.get("start"):
            tid = store.create_task({"Title": body["start"], "Kind": "general", "Status": "open"}, "owner")
            store.add_comment(tid, "owner", general.USER_TYPE, body.get("line") or body["start"])
            chatlog.put(store, tid, "turn", "t:1", {"started": time.time()}, state="working")
            return {"taskId": tid}
        tid, op = int(body["taskId"]), body.get("op")
        if op == "show":
            p = outputs.folder(tid) / body.get("name", "page.png"); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body["words"].encode() if body.get("words") else base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="))
            return {"said": agenttools.call(store, tid, "show", {"files": [str(p)]}, {})}
        if op == "ask":
            p, why = proposals.asks_card("", [{"question": body.get("question") or "Which one should the post name?", "choices": ["The first", "The second"]}])
            proposals.queue(store, tid, p, "agent")
            rid = store._one("SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?", (tid,))["m"]
            if body.get("held"):       # ...its agent's call waits at the card, and the turn goes on once he presses (browser/press-sign.mjs)
                turnend.start(store, tid)
                threading.Thread(target=agenttools.wait_for, args=(store, tid, [rid]), daemon=True).start()
            return {"reviewId": rid, "shown": json.loads(store.get_review(rid)["DraftText"])}
        if op == "say":       # ...its words between its steps, as its trace writes them (sampler.js counts them beside a card)
            chatlog.step(store, tid, "fx-say", f"m-{time.time_ns()}", {"k": "said", "text": body.get("text") or "I'll put it on a card for you."}, state="completed")
            return {"ok": True}
        if op == "work":
            chatlog.step(store, tid, "fx-run", f"c-{time.time_ns()}", {"k": "tool", "name": "Bash", "detail": body.get("detail") or "ffmpeg -i frames clip.mp4"}, state="completed")
            return {"ok": True}
        if op == "end":       # ...the turn ends, as its agent's last call files it (transientOverlay: nothing in the chat moves as it does)
            turnend.unstart(store, tid)
            chatlog.put(store, tid, "turn", "t:1", {"ended": time.time()}, state="done")
            return {"ok": True}
        return {"ok": False, "why": f"no op {op!r}"}

    @app.post("/api/fixture/long-chat")
    def fixture_long_chat(body: dict = Body(...)):
        """A task whose chat is LONG (browser/long-chat.mjs; his live app, 2026-12-15: Next onto 1,271 chat rows held the page 10-14 s): `rows`
        rows of his lines, mail from three people, the agent's words and commands, a table every 60 rows and a settled post card every 30 -
        the shape, with invented people."""
        import json, time
        from datetime import datetime, timedelta
        from taskuary import chatlog, general
        n, t0 = int(body.get("rows") or 1200), time.time() - 86400 * 3
        store.set_setting("owner_name", "Alex Doyle", "owner"); store.set_setting("owner_email", "alex@northwind.example", "owner")
        tid = store.create_task({"Title": body.get("title") or f"Social posts for the quarter ({n} rows)", "Kind": "general", "Status": "open"}, "owner")
        from taskuary import origin
        origin.raise_to(store, tid, "trusted", "owner")         # ...its people his: their mail drawn on it, never held
        who = [("Ray Colton", "ray@northwind.example"), ("Gail Moreno", "gail@northwind.example"), ("Erin Blake", "erin@northwind.example")]
        table = "| Vendor | Owner | Seats | Cost | Renews | Next step |\n|---|---|---|---|---|---|\n" + "\n".join(
            f"| {v} | {o} | {10 + r * 3} | ${1200 + r * 310:,} | {r + 1} Mar | Ask for last year's rate before the notice window closes |"
            for r, (v, o) in enumerate(zip(["Payworth", "Trainly", "Spendly", "PhishGuard", "Payworth", "Trainly"], ["Erin Blake", "Gail Moreno", "Ray Colton"] * 2)))
        post = lambda i: (f"Week {i}: what we learned rolling out expense approvals to a 40-person team.\n\n1. The approval flow mattered more than the price.\n"
                          "2. Receipts by photo cut the month-end chase in half.\n3. One rule per vendor, not per person.\n\n#finance #ops")
        for i in range(n):
            at = t0 + i * 60
            if i % 30 == 7:
                done = {"TaskId": tid, "Status": "approved", "Origin": "agent", "DecidedBy": "owner", "DecidedAt": datetime.fromtimestamp(at).isoformat(" ", "seconds"), "FinalText": post(i)}
                rid = store.add_review({**done, "Kind": "draft_reply", "Channel": "email", "DraftText": post(i),
                                  "Deliver": json.dumps({"channel": "email", "to": ["erin@northwind.example"], "subject": "Re: Quarter posts"})} if i % 60 == 7 else
                                 {**done, "Kind": "action", "Reason": "the post you asked for",
                                  "DraftText": json.dumps({"action": "run_tool", "type": "linkedin_post", "network": "LinkedIn", "text": post(i), "why": "he asked"})})
                rv = store.get_review(rid)      # ...drawn where it stood, settled, as the log puts a pressed card (chatlog: its row from the review)
                chatlog.put(store, tid, "card", f"r:{rid}", chatlog._bare(chatlog._card_of(rv, [rv])), state="approved", src=f"review:{rid}", new=True)
            elif i % 60 == 19:
                chatlog.step(store, tid, "fx-long", f"t-{i}", {"k": "said", "text": f"Here are the renewals as of week {i}:\n\n{table}"}, state="completed")
            elif i % 6 == 2:
                w, e = who[i % 3]
                store.add_message({"TaskId": tid, "Channel": "email", "SourceName": "alex@northwind.example", "ToEmail": "alex@northwind.example", "ExternalId": f"long-{tid}-{i}", "ConversationId": f"long-{tid}",
                                   "FromName": w, "FromEmail": e, "Subject": "Quarter posts",
                                   "BodyText": "About the March offsite bus: forty seats, the earlier pickup, and a question about the deposit. "
                                               "Gail is copied and asked whether the venue can hold the room until six. " * 2,
                                   "SentAt": datetime.fromtimestamp(at).isoformat(" ", "seconds"), "Status": "routed"})
            elif i % 6 == 4: store.add_comment(tid, "owner", general.USER_TYPE, f"Line {i}: keep it short, and copy Gail.")
            elif i % 2: chatlog.step(store, tid, "fx-long", f"w-{i}", {"k": "tool", "name": "Bash", "detail": f"python make_post.py --week {i}"}, state="completed")
            else: chatlog.step(store, tid, "fx-long", f"s-{i}", {"k": "said", "text": f"Step {i}: read the thread, checked the calendar, and drafted the reply. **Nothing sent yet.**"}, state="completed")
        # ...and at its foot the post that waits on him, its words his to change (his live app, 2026-12-15: each key he typed in it lagged)
        store.add_review({"TaskId": tid, "Status": "pending", "Origin": "agent", "Kind": "action", "Reason": "the post you asked for",
                                     "DraftText": json.dumps({"action": "run_tool", "type": "linkedin_post", "network": "LinkedIn", "text": post(n), "why": "he asked"})})
        return {"taskId": tid}

    @app.post("/api/fixture/page-step")
    def fixture_page_step(body: dict = Body(...)):
        """A chat task's agent at work with its browser open, a step handed to him on its page and its hand_over call held there (browser/
        pane-fold-rec.mjs): `start` the task (no AI runs - the session is the chat's own, standing); `aside` his line moves the chat past the
        step, as typed in the box (general.take_line): set aside where it stood, its request closed, the held call answered once."""
        import threading
        from unittest import mock
        from taskuary import agenttools, browserview, chatlog, pagestep, terminal
        if body.get("start"):
            tid = store.create_task({"Title": body["start"], "Kind": "general", "Status": "open"}, "owner")
            store.add_comment(tid, "owner", general.USER_TYPE, body.get("line") or body["start"])
            chatlog.put(store, tid, "turn", "t:1", {"started": time.time()}, state="working")
            s = general.GeneralSession(store, tid); s.alive, s.busy = True, True
            terminal.SESSIONS[s.sid] = s
            fixture_browser_page({"taskId": tid, "url": body.get("url") or "https://portal.vendor.example/login"})
            # ...`browse`: the agent only reads the site - no step of his on it (browser/card-width-pane-rec.mjs)
            if body.get("browse"): return {"taskId": tid, "sid": s.sid}
            req = browserview.your_turn(store, tid, s.sid, body.get("what") or "sign in to the vendor portal", watch=None)
            pagestep.sync(store, tid)
            rid = pagestep.card_id(store, tid, req)
            threading.Thread(target=lambda: agenttools.wait_for(store, tid, [rid]), daemon=True).start()
            return {"taskId": tid, "sid": s.sid, "reviewId": rid}
        tid = int(body["taskId"])
        if body.get("aside"):
            with mock.patch.object(general, "_start_behind", lambda *a, **k: None), mock.patch.object(general, "_start_line", lambda *a, **k: None):
                out = general.take_line(store, tid, body["aside"], wait=False)
            return {"ok": True, "out": {k: v for k, v in (out or {}).items() if isinstance(v, (str, int, bool))}}
        return {"ok": False}

    @app.post("/api/fixture/turn-acts")
    def fixture_turn_acts(body: dict = Body(...)):
        """A chat task's own rows, as its log writes them (browser/card-width-pane-rec.mjs): `line` his line, then turn `turn` (its key) with
        `acts` - each a shell command its agent ran, `agent-browser ...` a page act - standing as `state` (working, done)."""
        from taskuary import chatlog
        tid = int(body["taskId"])
        if body.get("line"):
            store.add_comment(tid, "owner", general.USER_TYPE, body["line"])      # ...its line in the chat, as the log writes it
        if body.get("turn"):
            tk = f"t:{body['turn']}"
            chatlog.put(store, tid, "turn", tk, {"started": time.time()}, state=body.get("state") or "working")
            for i, cmd in enumerate(body.get("acts") or []):
                chatlog.put(store, tid, "step", f"s:fx:{body['turn']}:{i}", {"k": "tool", "name": "Bash", "args": {"command": cmd}, "status": "completed"}, parent=tk)
        return {"ok": True}

    @app.post("/api/fixture/no-readonly")
    def fixture_no_readonly(body: dict = Body(...)):
        """The stand-in CLI as one with no read-only mode Taskuary can hold it to (clis.READONLY): with a version too old for its reviewer
        (FAKE_CLAUDE_VERSION), a stranger's task cannot start on it at all (origin.launch_mode) - the refused start, on screen."""
        from taskuary import clis
        clis.READONLY.pop(body.get("cli") or "claude", None)
        return {"ok": True}


async def run() -> None:
    # asyncio's Windows wakeup socket exists by the time this coroutine runs. The
    # pre-bound listener above remains the real socket; only later outbound sockets
    # created by application code receive the fail-closed subclass.
    import uvicorn
    socket.socket = NoOutboundSocket
    loop = asyncio.get_running_loop()

    real_connection = loop.create_connection

    async def no_outbound_connection(*args, **kwargs):
        target = kwargs.get("host") or (args[1] if len(args) > 1 else "unknown")
        if _local(target): return await real_connection(*args, **kwargs)
        raise RuntimeError(f"browser fixture blocked event-loop connection to {target!r}")

    loop.create_connection = no_outbound_connection
    WALK = "*" in _ALLOW.split(",")          # ...a walk of the whole app lets the web through on purpose: nothing to prove shut
    for operation in () if LOOPBACK or WALK else ("connect", "connect_ex"):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            getattr(probe, operation)((HOST, PORT))
        except RuntimeError as error:
            if "blocked outbound socket" not in str(error):
                raise
        else:
            raise RuntimeError(f"browser fixture socket.{operation} guard is not active")
        finally:
            probe.close()
    try:
        if LOOPBACK or WALK: raise RuntimeError("blocked event-loop connection: loopback is let through on this walk")
        await loop.create_connection(asyncio.Protocol, HOST, PORT)
    except RuntimeError as error:
        if "blocked event-loop connection" not in str(error):
            raise
    else:
        raise RuntimeError("browser fixture event-loop connection guard is not active")
    print("PHASE0_FIXTURE_NETWORK_GUARD=blocked", flush=True)

    if FRESH:
        # the registry's PATH is this box's, never a fresh machine's: the fixture's PATH is all a CLI can be found on
        from taskuary import agents
        agents._fresh_path = lambda: os.environ.get("PATH", "")
    from taskuary.server import app, store
    if FRESH: _install_fresh_routes(app, store)
    if FRESH or CAPTURE: _install_own_reply(app, store)
    # ...the load harness (load-burst.mjs): its watching and its mail door, never set in CI
    if FRESH and os.environ.get("TASKUARY_FIXTURE_LOAD") == "1":
        from fixture_load import install as install_load
        install_load(app, store)
    # ...the card gallery (card-gallery.mjs): a stand-in agent's task, files and far ends, never set in CI
    if FRESH and os.environ.get("TASKUARY_FIXTURE_GALLERY") == "1":
        from fixture_gallery import install as install_gallery
        install_gallery(app, store)
    # ...the eval set (evals/README.md): a task's stand-in world and the records its scorer reads, never set in CI
    if FRESH and os.environ.get("TASKUARY_FIXTURE_EVALS") == "1":
        from evals.world import install as install_evals
        install_evals(app, store)
    # ...the fold walk (fold-walk.mjs): the stand-in CLIs on a road, its turns scripted, never set in CI
    if FRESH and os.environ.get("TASKUARY_FIXTURE_DAY") == "1":
        # A MADE-UP DAY in a home that is not the demo (browser/metachat-day.mjs), whose own writes are the product's: the table suite's world, laid out once, and what lands in it
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
        import walkworld
        day = {}

        @app.post("/api/fixture/day/world")
        def day_world(body: dict): day.update(walkworld.build(store)); return {"ok": True}

        @app.post("/api/fixture/day/arrive")
        def day_arrive(body: dict): walkworld.arrive(store, day, body["sym"]); return {"ok": True}

        # ...a long day (metachat-day.mjs): many open tasks, many notices, and a stand-in for the model that picks - `on`, `slow` or `down`
        import json, time
        from taskuary import concierge, metawalk, origin
        from taskuary.testing import Factory
        how = {"model": "down", "swept": False}

        @app.post("/api/fixture/day/tasks")
        def day_tasks(body: dict):
            for n in range(body["n"]):
                t = store.create_task({"Title": f"Order {n} for the Northwind floor", "Summary": "Erin asked for it.", "Kind": "general", "Status": "open", "OriginBase": "owner"}, "owner")
                store.add_message({"TaskId": t, "ExternalId": f"o{n}", "ConversationId": f"o{n}", "Channel": "email", "Subject": f"Order {n} for the Northwind floor", "FromName": "Erin Blake", "FromEmail": "erin@northwind.example",
                                   "BodyText": f"Please order part {n} when you can.", "SentAt": f"2026-12-2{n % 7} 08:{n % 60:02}:00", "Status": "routed", "Direction": "in"}); origin.raise_to(store, t, "trusted", "owner")
            walkworld.reconcile(store); return {"ok": True}

        @app.post("/api/fixture/day/notices")
        def day_notices(body: dict):
            f = Factory(store); f.actor = "triage"
            for s in body["subjects"]:
                f.route(f.message(task_id=None, status="filed", subject=s, from_name="Paula Vance", from_email="paula@northwind.example", sent_at="2026-12-27 09:00:00", body=f"{s}. Nothing to do.", conversation_id=s), None, "file", "information")
            walkworld.reconcile(store); return {"ok": True}

        def how_so(r):          # ...what a model that read the row would say of it
            if "trust" in r["waits_for_their_press"].lower(): return {"Order": "Gail Moreno asks for badges for two people who start on Monday. You have not said yet whether you trust her, so no agent has begun. She writes from your own company's address and has written four times: I would trust her."}.get(r["title"].split()[0], f"Gail Moreno again, this time about: {r['title']}. It waits for the same answer: whether you trust her. I would.")
            if "PhishGuard" in r["title"]: return "Erin asked this afternoon which days the floor team can take the PhishGuard training. The reply offers Tuesday and Thursday, the two days she named. I would send it: she is waiting to book the room."
            return f"{r['its_agent_said'] if r.get('its_agent_said') else 'It is ready.'}"
        def brings(rows, why): return why + ("\nCALL: " + json.dumps({"kind": "next", "params": {"rows": rows}}) if rows else "")          # ...what the coordinator says, and what it draws under it
        def picks(system, user, *a, **k):
            if how["model"] == "slow": time.sleep(15)
            rows = [r for r in map(json.loads, (x for x in user.split("\n") if x.startswith("{"))) if "row" in r]
            if metawalk.ADVICE in user:
                return json.dumps({"tasks": [{"row": r["row"], "is": ("over", "wanted", "later")[r["row"] % 3], "until": "2027-02-01", "why": "Nobody has written on it since."} for r in rows]})
            old, press = [r["row"] for r in rows if str(r.get("title")).startswith("Order") and "waits_for_their_press" not in r], [r for r in rows if "waits_for_their_press" in r]
            news = [r["row"] for r in rows if r.get("section") in ("FYI", "Reports", "Advisor")]
            if "It is your turn to speak." not in user:          # ...a line of his: the same coordinator, one answer
                if "JSON" in system.split("\n")[0]: return "{}"
                said = user.rsplit(concierge.OWNER_SAYS.strip(), 1)[-1].strip().split("\n")[0]; there = next((r for r in rows if r.get("stands_before_them_now")), {})
                if there.get("the_question_whole") and "?" not in said and "tired of" not in said: return 'CALL: {"kind": "agent.answer", "params": {"text": "x"}}'
                if "older than" in said: return 'CALL: {"kind": "pipe.clear", "params": {"select": {"older_than_hours": 24}}}'
                if "from the beginning" in said and press: return brings([press[0]["row"]], how_so(press[0]))
                if "tired of" in said and news: return brings(news[:1], "Fair enough. Something else, then.")
                return "All right. Nothing was closed."
            if how.get("script"):          # ...a conversation written out: each turn names the row whose title has `on`, or none
                on, why = how["script"].pop(0); return brings([r["row"] for r in rows if on and on in str(r.get("title"))][:1], why)
            if len(old) > 1 and not how["swept"]: how["swept"] = True; return brings(old[:5], "Nobody has written on these since last week.")
            turn = how["turn"] = how.get("turn", 0) + 1
            if press and turn % 2: return brings([press[-1]["row"]], how_so(press[-1]))
            if news: return brings(news[:1] if turn % 4 else news[:4], "The headcount report ran overnight: 112 at Lakeview, the same as last week." if turn % 4 else "Payworth renews in three weeks and nobody has asked for the new terms. The rest is only to know.")
            return brings(old[7:8], "Erin is waiting on this one.")
        concierge.brain = lambda *a, **k: None if how["model"] == "down" else picks

        # ...agents at work that are nobody's: what stands beside his conversation is drawn off them (metachat._at_work)
        from taskuary import metachat
        shot, crew = metachat.snapshot, {"working": [], "done": []}
        metachat.snapshot = lambda *a, **k: (lambda d: {**d, "working": d["working"] + crew["working"], "done": crew["done"] + d["done"]})(shot(*a, **k))

        @app.post("/api/fixture/day/working")
        def day_working(body: dict): crew.update(body); return {"ok": True}

        @app.post("/api/fixture/day/model")
        def day_model(body: dict): how.update(body); return how
    if FRESH and os.environ.get("TASKUARY_FIXTURE_WALK") == "1":
        from fixture_walk import install as install_walk
        install_walk(app, store)
    if not FRESH and not FROZEN and not CAPTURE:
        from fixture_changes import install_processing_changes
        install_processing_changes(app, store)
    # ...a start from an item with a stand-in agent (item-start.mjs), never set in CI
    if not FRESH and os.environ.get("TASKUARY_FIXTURE_ITEMS") == "1":
        from fixture_items import install as install_items
        install_items(app, store)

    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning")
    server = uvicorn.Server(config)
    # ...stoppable by the app's own Quit (POST /api/quit), as the desktop's server is: the harness asks it before any kill, so its shutdown runs
    from taskuary import workerstate
    workerstate.SERVER[0] = server
    await server.serve(sockets=[listener])


if __name__ == "__main__":
    asyncio.run(run())

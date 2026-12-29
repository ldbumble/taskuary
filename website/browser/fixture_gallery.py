"""THE CARD GALLERY'S STAND-INS (browser/card-gallery.mjs; TASKUARY_FIXTURE_GALLERY=1 - a dev tool, never set in CI).

The gallery raises every shape a chat can draw the way an agent does - its own tools over /api/mcp - so what is here is only what an agent
has and a fixture lacks: a task to work on with the headers its CLI would send, the files it would have made in its folder, the end of its
turn, a session whose browser is on a page, and the far ends its presses land on (nothing leaves the machine). The people are invented."""
import json, os, subprocess, time
from pathlib import Path
from types import SimpleNamespace

MD = """# Expense tools for a 40-person team

Three tools compared for **Northwind** - what each costs and where it falls short.

| Plan | Per month | Approval flow |
|---|---:|---|
| Spendly Free | $0 | one approver |
| Payworth Basic | $200 | two steps |
| Payworth Pro | $540 | any number, by amount |

## What I would pick

1. **Payworth Basic** - the cheapest with a real approval flow.
2. Move to Pro only if finance asks for limits by amount.

> Erin's budget covers either. `Spendly Free` has no export.

- [x] Prices checked on each vendor's page
- [ ] Ask Ray about the bus quote
"""


def _png(p: Path, title: str, hue: int, size=(1200, 628)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, (245, 247, 244)); d = ImageDraw.Draw(im)
    for i, v in enumerate((0.35, 0.6, 0.45, 0.8, 0.7, 0.95)):
        x = 90 + i * (size[0] - 180) // 6; h = int((size[1] - 220) * v)
        d.rectangle([x, size[1] - 90 - h, x + (size[0] - 180) // 8, size[1] - 90], fill=((hue * 37) % 200, 120 + (hue * 53) % 100, 110 + (hue * 91) % 120))
    d.rectangle([60, size[1] - 90, size[0] - 60, size[1] - 86], fill=(60, 70, 60))
    d.text((60, 40), title, fill=(30, 40, 30)); im.save(p)


def _pdf(p: Path):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(p), pagesize=letter)
    for n, (head, lines) in enumerate((("Northwind - offsite budget", ["Bus for 40 people, March 12: $1,400", "Venue deposit: $1,500", "Catering: $2,100", "Total: $5,000"]),
                                       ("Page 2 - approvals", ["Erin Blake approves the budget.", "Ray Colton books the bus.", "Paula Vance pays the deposit."])), 1):
        c.setFont("Helvetica-Bold", 20); c.drawString(72, 700, head); c.setFont("Helvetica", 12)
        for i, l in enumerate(lines): c.drawString(72, 660 - 22 * i, l)
        c.drawString(72, 60, f"Page {n} of 2"); c.showPage()
    c.save()


def _pptx(p: Path):
    from pptx import Presentation
    d = Presentation()
    for title, body in (("Ledger portal launch", "Northwind - what goes live Monday"), ("Why now", "Invoices in one place\nApprovals in two steps\nExports to the ledger"),
                        ("Next steps", "Erin: budget\nRay: bus quote\nGail: announce")):
        s = d.slides.add_slide(d.slide_layouts[1]); s.shapes.title.text = title; s.placeholders[1].text = body
    d.save(str(p))


def _xlsx(p: Path, region="North"):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Invoices"
    ws.append(["Vendor", "Invoice", "Due", "Amount", "Status"])
    for i, v in enumerate(("Payworth", "Trainly", "Spendly", "PhishGuard", "Payworth", "Trainly"), 1): ws.append([v, f"{region[:1]}-{1000 + i}", f"2026-12-{i:02d}", 250.5 * i, "open" if i % 2 else "paid"])
    ws.append(["Total", "", "", "=SUM(D2:D7)", ""])
    s2 = wb.create_sheet("By vendor"); s2.append(["Vendor", "Open"]); [s2.append([v, n]) for v, n in (("Payworth", 2), ("Trainly", 1), ("Spendly", 1))]
    wb.save(str(p))


def _mp4(p: Path):
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=duration=4:size=640x360:rate=24", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(p)], check=True, capture_output=True)


# ...A TABLE FAR WIDER THAN ANY CHAT (the owner, 2026-12-05: a write-up's table ran off the screen's right edge): nine columns of long cells, a path
# with no space in it and a code line longer than the card
WIDE_MD = "# Vendor renewals, every term\n\n| Vendor | Plan | Seats | Per month | Per year | Renews | Owner | Notice period | What changes at renewal |\n|" + "---|" * 9 + "\n" + "".join(
    f"| {v} | {p} | {40 + 5 * i} | ${200 + 90 * i} | ${2400 + 1080 * i} | 2027-0{1 + i}-15 | Erin Blake | 60 days, in writing to accounts@vendor.example |"
    f" Price moves to the {p} list rate and the approval flow gains a second step for anything over the limit |\n"
    for i, (v, p) in enumerate([("Payworth", "Basic"), ("Trainly", "Team"), ("Spendly", "Free"), ("PhishGuard", "Business")])) + (
    "\nThe export sits at `C:/Users/alex/Documents/Northwind/finance/vendor-renewals/2027/every-term-and-notice-period-by-vendor-final.xlsx`.\n\n"
    "```\nselect vendor, plan, seats, per_month, per_year, renews, owner, notice_period, what_changes from renewals where renews between '2027-01-01' and '2027-12-31' order by renews\n```\n")


def make(p: Path):
    "One file as an agent's own script would have left it in its folder, by its extension."
    ext, V = p.suffix.lower(), ("Payworth", "Trainly", "Spendly", "PhishGuard")
    if ext == ".md": p.write_text(WIDE_MD if "wide" in p.stem else MD, encoding="utf-8")
    # ...LONG FILES (round 35): a diff, a log, notes and a sheet far longer than their fold
    elif ext == ".diff": p.write_text("--- a/totals.py\n+++ b/totals.py\n" + "".join(f"@@ -{i},3 +{i},3 @@\n-    return round(sum(a{i}))\n+    return round(sum(a{i}), 2)\n context line {i}\n"
                                      for i in range(1, 62)) + " end\n", encoding="utf-8")
    elif ext == ".log": p.write_text("".join(f"2026-11-30 08:{i // 60:02d}:{i % 60:02d} INFO import row {i} from {V[i % 4]} ok\n" for i in range(300)), encoding="utf-8")
    elif ext == ".txt" and "notes" in p.stem: p.write_text("".join(f"{V[i % 4]}: note {i} - renewal reviewed, nothing owed.\n" for i in range(180)), encoding="utf-8")
    elif ext == ".csv" and "all" in p.stem: p.write_text("Vendor,Invoice,Due,Amount\n" + "".join(f"{V[i % 4]},N-{2000 + i},2026-{1 + i % 12:02d}-{1 + i % 28:02d},{12.5 * i}\n" for i in range(240)), encoding="utf-8")
    elif ext == ".csv": p.write_text("Vendor,Invoice,Due,Amount\n" + "".join(f"{v},N-{1000 + i},2026-12-{i:02d},{250.5 * i}\n" for i, v in enumerate(V, 1)), encoding="utf-8")
    elif ext == ".pdf": _pdf(p)
    elif ext == ".pptx": _pptx(p)
    elif ext == ".xlsx": _xlsx(p, p.stem.title())
    elif ext == ".mp4": _mp4(p)
    elif ext == ".png": _png(p, p.stem.replace("-", " "), sum(p.stem.encode()), (1080, 1350) if "tall" in p.stem else (1200, 628))
    elif ext == ".html": p.write_text("<!doctype html><title>Offsite plan</title><h1>Offsite plan</h1><p>March 12 - 40 people - bus at 8:00.</p>", encoding="utf-8")
    else: p.write_text("Northwind offsite: bus at 8:00, 40 people.\n", encoding="utf-8")


class Quiet:
    "A pty nothing runs in: it says nothing and takes what is typed."
    pid = 0
    def __init__(self, *a, **k): self.shut = False
    def read(self, *a):
        while not self.shut: time.sleep(.2)
        raise EOFError
    def write(self, s): return len(s)
    def resize(self, *a): pass
    def alive(self): return not self.shut
    def close(self, *a): self.shut = True
    kill = terminate = close


def install(app, store):
    from fastapi import Body
    from taskuary import browserview, config, general, guard, outputs, terminal, workerstate as ws
    from taskuary import store as store_mod

    @app.post("/api/fixture/gallery/task")
    def gallery_task(body: dict = Body(...)):
        """A task its agent is at work on: the owner's ask (`ask`), a colleague's mail it came from (`mail`: its words; `channel`;
        `from_name` and `from_email`, Erin Blake's where not given), where it
        points (`source`). Answers with the headers the agent's CLI posts its tool calls with, and its outputs folder."""
        store_mod.set_owner(store, "Alex Doyle", "alex@northwind.example", "owner")
        tid = store.create_task({"Title": body["title"], "Kind": "general", "Status": "open", "OriginBase": "owner", "SourceRef": body.get("source") or None,
                                 "Summary": body.get("ask") or ""}, "owner"); body.get("real") and REAL.add(tid)
        mid = body.get("mail") and store.add_message({"TaskId": tid, "ExternalId": f"fx-gallery-{tid}", "Channel": body.get("channel") or "email",
            "FromName": body.get("from_name") or "Erin Blake", "FromEmail": body.get("from_email") or "erin@northwind.example", "ToEmail": "alex@northwind.example", "Subject": body.get("subject") or "Vendor plans", "SentAt": "2026-11-24 08:00:00",
            "BodyText": body["mail"], "Status": "routed"})
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, body.get("ask") or "Set it up for my press.")
        f = outputs.folder(tid); f.mkdir(parents=True, exist_ok=True)
        srv = config.load()["server"]
        return {"taskId": tid, "messageId": mid, "folder": str(f), "headers": {"X-Taskuary-Token": srv["agent_token"], guard.TASK_HDR: guard.task_proof(srv, tid)}}

    @app.post("/api/fixture/gallery/line")
    def gallery_line(body: dict = Body(...)):
        """His line typed in the task's box (`text`), heard by its agent as the turn it begins hears it - what it raises next is that turn's.
        Where its agent's question stands, the line is his answer to it, recorded as answered as workerstate.answer records it. The chat was
        read before he typed, as his open page reads it: what the turn before raised stands in that turn."""
        from taskuary import conversation, taskstate
        tid = int(body["taskId"]); lid = f"gl-{tid}-{int(time.time() * 1000)}"
        conversation.items(store, tid)
        if q := taskstate.open_question(store, tid): ws.record(store, tid, f"gal{tid}", "answered", request_id=q["request_id"], text=body["text"], source="owner")
        general.wait_line(store, tid, body["text"], line_id=lid); conversation.hear(store, tid, [lid], turn=True)
        return {"ok": True}

    @app.post("/api/fixture/gallery/files")
    def gallery_files(body: dict = Body(...)):
        "The files the agent made in its folder (`names`), each real - a PDF of two pages, a deck, a workbook, a clip: their full paths."
        f = outputs.folder(int(body["taskId"])); f.mkdir(parents=True, exist_ok=True)
        for n in body["names"]: make(f / n)
        return {"paths": [str(f / n) for n in body["names"]]}

    @app.post("/api/fixture/gallery/handsign")
    def gallery_handsign(body: dict = Body(None)):
        "His signature, as Settings -> Your signature keeps it (handsign.save): a stroke of ink on nothing, for a form sign_form signs."
        import io
        from PIL import Image, ImageDraw
        from taskuary import handsign
        im = Image.new("RGBA", (360, 110), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.line([(12, 80), (60, 20), (90, 85), (140, 30), (175, 75), (230, 40), (300, 70), (345, 35)], fill=(25, 35, 110, 255), width=5, joint="curve")
        b = io.BytesIO(); im.save(b, "PNG"); return handsign.save(b.getvalue())

    @app.post("/api/fixture/gallery/end")
    def gallery_end(body: dict = Body(...)):
        """The agent's turn ends with `text`: the turn is filed as a chat turn is (general.send_prompt) - its answer, and under it the steps of
        its trace: each tool call and what it was answered (`trace`), which is where the chat reads a view's spec and a shown file's row from."""
        from taskuary import sessionrecord
        tid = int(body["taskId"])
        rid = store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, body["text"])
        sessionrecord.keep_turn(tid, rid, [e for i, c in enumerate(body.get("trace") or []) for e in (
            {"type": "tool_call", "name": f"mcp__taskuary__{c['name']}", "detail": {"args": c.get("args") or {}, "tool_call_id": f"call{i}"}},
            {"type": "tool_result", "name": f"mcp__taskuary__{c['name']}", "detail": {"tool_call_id": f"call{i}", "result": c.get("result") or "", "is_error": bool(c.get("err"))}})])
        return {"ok": True}

    # ...the agent itself is the one far end with nobody behind it: every wake of a task's agent - a press with its `then`, an answer - is kept
    # (GET woken) where a model would have taken it, whatever road it would have gone by
    PAGES, WOKEN, REAL, PANES = {}, [], set(), {}          # ...`REAL`: tasks whose lines take the product's own road to the end (gallery/pane)
    # ...his ANSWER to a step or a question is no wake: it goes the product's own road (its answer says what became of it), and only the wake
    # at that road's end is the stand-in's
    real = general.to_agent
    def to_agent(st, t, said="", actor="owner", heard=None, **k):
        if k.get("request") or t in REAL: return real(st, t, said, actor, heard=heard, **k)
        WOKEN.append({"taskId": (t or {}).get("TaskId") if isinstance(t, dict) else t, "said": str(said)[:400]})
        return (heard and heard("woke")) or "woke"
    general.to_agent = to_agent

    @app.post("/api/fixture/gallery/pane")
    def gallery_pane(body: dict = Body(...)):
        """A question whose answer goes the product's own road (browser/answers.mjs): asked by a terminal's agent (`kind` coding), what is typed there
        going as `goes` says - "yes", "no", or "" not heard from until it is said here - or by a chat's agent at rest, with no AI connected."""
        if tid := body.get("taskId"):
            p = PANES[tid]; p.goes = body["goes"]
            while p.goes and p.owed: p.owed.pop(0)(p.goes == "yes")
            return {"taskId": tid, "typed": p.typed}
        kind = body.get("kind") or "coding"
        tid = store.create_task({"Title": body["title"], "Kind": kind, "Status": "in_progress", "OriginBase": "owner"}, "owner"); REAL.add(tid); sid = f"pane{tid}"
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, body.get("ask") or "Renew the plan.")
        store.add_comment(tid, "assistant", general.ASSISTANT_TYPE, "I compared the options.")
        if kind == "coding":
            pty, terminal._pty = terminal._pty, lambda his=False: Quiet           # ...the real session over a terminal nothing runs in
            try: p = terminal.Term(["claude"], str(config.home()), "Claude", tid, "coding", store=store, cli="claude", mode="auto")
            finally: terminal._pty = pty
            p.goes, p.owed, p.typed = body.get("goes", "yes"), [], []; terminal.SESSIONS[p.sid] = PANES[tid] = p; sid = p.sid
            p._append("\x1b[2J\x1b[HI compared the plans.\r\n\r\n" + body["question"] + "\r\n\r\n> \r\n")
            if not getattr(terminal.type_into, "gallery", False):
                typed = terminal.type_into
                def type_into(t, text, done=None, **k):
                    if not hasattr(t, "owed"): return typed(t, text, done=done, **k)
                    t.typed.append(text); t.owed.append(done or (lambda ok: None))
                    if t.goes: t.owed.pop()(t.goes == "yes") if done else None
                type_into.gallery = True; terminal.type_into = type_into
        else: store.save_session(tid, "cli:claude", None, f"conv{tid}", "k")
        ws.record(store, tid, sid, "input_needed", request_id=f"q{tid}", text=body["question"], choices=body.get("choices"), source="api") if not body.get("permit") else \
            ws.record(store, tid, sid, "approval_needed", request_id=f"p{tid}", text=body["permit"], source="hook")        # ...or its terminal stands on a permission
        return {"taskId": tid}

    @app.post("/api/fixture/gallery/session")
    def gallery_session(body: dict = Body(...)):
        "The task's agent as a session at rest (the real class, no CLI started under it), its browser on `url` - what hand_over hands a step over on."
        tid = int(body["taskId"]); sid = f"gal{tid}"
        s = terminal.SESSIONS[sid] = general.GeneralSession(store, tid, sid=sid); s.spoke = True
        if body.get("url"): PAGES[sid] = body["url"]
        if not getattr(browserview.state, "gallery", False):
            real = browserview.state
            def state(s, fresh=False): return {"open": True, "url": PAGES[str(s)], "port": 0} if str(s) in PAGES else real(s, fresh)
            state.gallery = True; browserview.state = state
        return {"ok": True, "sid": sid}

    @app.post("/api/fixture/gallery/down")
    def gallery_down(body: dict = Body(...)):
        "What a restart leaves of the task's agent: no session, its browser closed - its cards and chat as the store keeps them (walks 33/34)."
        import base64, io
        from PIL import Image, ImageDraw
        tid = int(body["taskId"]); sid = f"gal{tid}"
        # ...and the browser's last frame as its close keeps it (browserview.keep_last): a form page, white below its few boxes
        im = Image.new("RGB", (1280, 900), (255, 255, 255)); d = ImageDraw.Draw(im); d.text((30, 30), "Vendor Portal - New supplier registration", fill=(20, 20, 20))
        for i in range(6): d.rectangle([30, 80 + i * 36, 420, 104 + i * 36], outline=(120, 120, 120))
        buf = io.BytesIO(); im.save(buf, "JPEG")
        browserview.LAST[sid] = {"frame": json.dumps({"type": "frame", "data": base64.b64encode(buf.getvalue()).decode()})}
        browserview.ended_on(sid, "held", store, tid); kept = browserview.keep_last(sid)
        PAGES.pop(sid, None); terminal.SESSIONS.pop(sid, None); general.drop_session(tid)
        return {"ok": True, "kept": bool(kept)}

    @app.post("/api/fixture/gallery/agent")
    def gallery_agent(body: dict = Body(...)):
        "The headers the agent of a task made elsewhere (/api/fixture/review-rows) posts its tool calls with."
        srv = config.load()["server"]
        return {"taskId": int(body["taskId"]), "headers": {"X-Taskuary-Token": srv["agent_token"], guard.TASK_HDR: guard.task_proof(srv, int(body["taskId"]))}}

    @app.post("/api/fixture/gallery/merge")
    def gallery_merge(body: dict = Body(...)):
        "The merge of a pull request this task closes out, waiting for his press (world's `github` answers its read and its merge)."
        from taskuary import proposals
        return proposals.queue(store, int(body["taskId"]), {"action": "merge_pr", "repo": "northwind/ledger", "number": 31, "closeout": True, "text": "Keep cents in totals"}, "taskuary")

    @app.post("/api/fixture/gallery/browserhold")
    def gallery_browserhold(body: dict = Body(...)):
        """A press on the agent's page held for his Approve, as its CLI's hook holds it (browsergate - a click on a site's own Post): its Approve
        runs on the stand-in browser, which says it did it."""
        from taskuary import browsergate, proposals
        tid = int(body["taskId"]); sid = f"gal{tid}"
        if not getattr(browsergate._run, "gallery", False):
            real = browsergate._run
            def run(s, args, *a, **k): return (0, f"done: {' '.join(args)}") if str(s) in PAGES else real(s, args, *a, **k)
            run.gallery = True; browsergate._run = run
        args = body.get("args") or ["click", "@e20"]
        return proposals.queue(store, tid, {"action": "browser_act", "sid": sid, "args": args, "command": " ".join(["agent-browser", *args]), "what": body["what"],
                                            "site": body.get("site") or "", "url": PAGES.get(sid, ""),
                                            **({"fields": body["fields"]} if body.get("fields") else {})}, "taskuary")

    @app.post("/api/fixture/gallery/signin")
    def gallery_signin(body: dict = Body(...)):
        "A sign-in the agent's page asks for, raised as signin.needs raises one where none is saved (no watch: there is no page behind it)."
        from taskuary import signin, workerstate as ws
        tid, site = int(body["taskId"]), body["site"]
        ws.record(store, tid, f"gal{tid}", "input_needed", request_id=ws.fresh_id(store, tid, f"{signin.PREFIX}{site}"),
                  text=f"Sign in to {body.get('name') or site}{signin.CONTINUE}", source="api")
        return {"ok": True}

    @app.post("/api/fixture/gallery/work")
    def gallery_work(body: dict = Body(...)):
        "Throwaway: the task's agent AT WORK - its turn's row open since `ago` seconds, its session up, and the calls it made (`steps`: name, args, status), the last still running."
        from taskuary import chatlog, live, turnend
        tid = int(body["taskId"]); sid = f"gal{tid}"; now = time.time(); began = now - float(body.get("ago") or 60)
        s = terminal.SESSIONS.get(sid) or general.GeneralSession(store, tid, sid=sid); s.spoke = True; terminal.SESSIONS[sid] = s; s.turn_at = began; s.busy = True
        if not body.get("more"): turnend.begin(store, tid, f"t:{sid}", {"started": began, "began": began}, state="working")
        if not body.get("more"): __import__("taskuary.workerstate", fromlist=["x"]).record(store, tid, sid, "working", text="on it")
        for i, x in enumerate(body.get("steps") or []):
            st = x.get("status") or ("in_progress" if i == len(body["steps"]) - 1 else "completed")
            chatlog.step(store, tid, sid, f"call:{x.get('id') or f'w{i}'}", {"k": "tool", "id": x.get("id") or f"w{i}", "name": x["name"], "args": x.get("args") or {}, "status": st}, state=st)
        live.emit(live.TASK if hasattr(live, "TASK") else "task-changed", task_id=tid); return {"ok": True}

    @app.post("/api/fixture/gallery/rest")
    def gallery_rest(body: dict = Body(...)):
        "Throwaway: that agent done."
        from taskuary import turnend, workerstate
        tid = int(body["taskId"]); sid = f"gal{tid}"
        turnend.end(store, tid, f"t:{sid}", "done", text=body.get("text") or "Done.", ended=time.time()); s = terminal.SESSIONS.pop(sid, None)
        if s: s.busy = False
        said = body.get('text') or 'Done.'; store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, said); workerstate.record(store, tid, sid, 'turn_end', text=said)
        store._poke("task-changed", task_id=tid); return {"ok": True}

    @app.get("/api/fixture/gallery/woken")
    def gallery_woken(): return {"woken": WOKEN}

    @app.post("/api/fixture/gallery/brain")
    def gallery_brain(body: dict = Body(...)):
        "What MetaChat's model answers next (`says`), where a real one would be asked: each call the next of them, the last again after that."
        from taskuary import metachat
        left, turn = list(body["says"]), getattr(metachat.turn, "real", metachat.turn)
        def says(*a, **k): return left.pop(0) if len(left) > 1 else left[0]
        def spoken(*a, **k): return turn(*a, **{**k, "llm": says})
        spoken.real = turn; metachat.turn = spoken; return {"ok": True}

    @app.post("/api/fixture/gallery/hold")
    def gallery_hold(body: dict = Body(...)):
        "A shell command of the agent's, heard by the gate its CLI's hook asks (shellgate.check): held as a step for his press, or let run."
        from taskuary import shellgate
        tid = int(body["taskId"])
        return {"answer": shellgate.check(store, tid, f"gal{tid}", body["command"], "Bash", body.get("cwd") or os.environ["TASKUARY_HOME"], about=body.get("about") or "")}

    @app.post("/api/fixture/gallery/world")
    def gallery_world(body: dict = Body(...)):
        """The far ends: `connect` connections made (their type), each write tool of theirs answered by a stand-in that says where it landed;
        `refuse` tools whose press fails, with the words they fail with; `github` a GitHub that takes a comment, a new issue and a pull request;
        `books` the vendors and accounts a QuickBooks stand-in holds ({"Vendor": {"Payworth": 58}, "Account": {...}}), read as its check reads them."""
        from taskuary import reports
        ids = {}
        for t in body.get("connect") or []:
            c = store.get_connector_by_type(t)
            ids[t] = store.save_connector({**({"ConnectorId": c["ConnectorId"]} if c else {"Type": t, "Name": f"Northwind {t}"}), "Active": 1, "Secret": "fixture-token", "Roles": "tool",
                                           "ConfigJson": json.dumps({"base_url": f"https://{t}.northwind.example", "email": "alex@northwind.example", "member_name": "Alex Doyle"})}, "owner")
        for tool in body.get("lands") or []:
            reports.REGISTRY[tool] = lambda cfg, tool=tool: (time.sleep(float(body.get("delay") or 0)), {"rows": [{"url": f"https://{tool.split('_')[0]}.example/alex/1"}], "columns": ["url"]})[1]
        for tool, why in (body.get("refuse") or {}).items():
            def refused(_cfg, why=why): raise RuntimeError(why)
            reports.REGISTRY[tool] = refused
        if body.get("github"):
            from taskuary import ci, github
            github.comment_issue = lambda *a, **k: "https://github.example/northwind/ledger/issues/12#issuecomment-1"
            ci._conn = lambda *a, **k: {"Secret": "fixture-token"}
            github.open_pr = lambda _tok, repo, branch, *a, **k: {"number": 31, "url": f"https://github.example/{repo}/pull/31", "head": branch, "draft": True}
            # ...and its reading of a pull request it opened, for the merge card that follows: a draft, GitHub's to decide at the merge
            from taskuary import ghcloseout
            ghcloseout.assess = lambda _s, repo, n, pr=None, **k: {"state": "draft", "ok": True, "reason": "", "note": "", "offers": [], "method": "squash",
                                                             "pr": {"number": n, "state": "open", "draft": True, "base": "master", "mergeable_state": "draft", "sha": "a1b2c3d"}}
            github.merge_pr = lambda *a, **k: "a1b2c3d4e5"
        if books := body.get("books"):
            from taskuary import quickbooks
            def query(_cfg, sql, limit=200, books=books):
                ent, field = ("Vendor", "DisplayName") if " FROM Vendor " in sql else ("Account", "Name")
                return [{"Id": str(i), field: n} for n, i in books.get(ent, {}).items() if f"'{n}'" in sql or f"'{i}'" in sql][:limit]
            quickbooks.query = query
        return {"ok": True, "connectors": ids}

    @app.post("/api/fixture/gallery/checkout")
    def gallery_checkout(body: dict = Body(...)):
        """His checkout, with a remote of its own to push to (a bare one beside it): its folder. With `repo`, the agent's commit made in it -
        after the task that names the checkout began, since a task's own commits are the ones made there since it did (landing.own)."""
        from taskuary import spawn
        G = body.get("git") or "git"
        git = lambda cwd, *a, env=None: subprocess.run([G, "-C", str(cwd), "-c", "user.name=Alex Doyle", "-c", "user.email=alex@northwind.example", *a], check=True, capture_output=True, env=env)
        if body.get("repo"):
            repo, later = Path(body["repo"]), str(int(time.time()) + 5)
            if body.get("branch"): git(repo, "checkout", "-q", "-b", body["branch"])
            (repo / "totals.py").write_text("def total(a): return round(sum(a), 2)\n", encoding="utf-8"); git(repo, "add", ".")
            git(repo, "commit", "-qm", "Keep cents in totals", env={**os.environ, "GIT_COMMITTER_DATE": f"{later} +0000", "GIT_AUTHOR_DATE": f"{later} +0000"})
            return {"repo": str(repo)}
        top = Path(spawn.own_temp("tq-gallery-")); repo, bare = top / "ledger", top / "ledger-origin.git"
        repo.mkdir(exist_ok=True); (repo / "totals.py").write_text("def total(a): return round(sum(a))\n", encoding="utf-8")
        git(repo, "init", "-q", "-b", "master"); git(repo, "add", "."); git(repo, "commit", "-qm", "start")
        git(top, "init", "-q", "--bare", str(bare)); git(repo, "remote", "add", "origin", str(bare)); git(repo, "push", "-q", "origin", "master")
        return {"repo": str(repo)}

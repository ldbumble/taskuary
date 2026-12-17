"""Local Chrome + agent-browser + Taskuary relay + React pane stress walk. From repo root with the project venv."""

import os, sys, socket, subprocess, threading, time, uuid, random, json
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
os.chdir(root)
run = "walk" + uuid.uuid4().hex[:10]
out = root / ".codex-tmp" / "browser-stress" / run
out.mkdir(parents=True)
os.environ["TASKUARY_HOME"] = str(out / "home")
from taskuary import browserview as bv, signin, webtools
from taskuary.server import store

# The daemon uses the OS home for transport. Never import the owner's restore states.
bv._kept_state = lambda: []
assert bv._listed_file().is_relative_to(out)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
base = "http://127.0.0.1:" + str(sock.getsockname()[1])
tasks = {}
drop_first = set()
freeze = set()


def check(sid):
    if sid not in tasks:
        raise HTTPException(404)
    return tasks[sid]


@app.get("/")
def index():
    return HTMLResponse(
        '<div id="root" style="width:100vw;height:100vh;display:grid"></div><style>body{margin:0}</style><script src="/app.js"></script>'
    )


@app.get("/app.js")
def bundle():
    return FileResponse(out / "app.js")


@app.get("/site/{i}/{kind}")
def site(i: int, kind: str):
    if kind == "blank":
        return HTMLResponse('<title>Portal</title><div id="root"></div>')
    if kind == "svg":
        return HTMLResponse(
            '<title>Portal</title><svg><circle r="10"><animate attributeName="r" values="4;8;4" dur="2s" repeatCount="indefinite"/></circle></svg>'
        )
    if kind == "refused":
        return HTMLResponse("Request header fields too large", status_code=431)
    if kind == "redirect":
        return RedirectResponse(f"/site/{i}/form")
    if kind == "slow":
        time.sleep(0.10 + (i % 15) * 0.042)
    color = ",".join(str(x) for x in random.Random(i).sample(range(30, 230), 3))
    body = {
        "form": '<input aria-label="Username"><button>Next</button>',
        "canvas": '<canvas width="100" height="60"></canvas>',
        "long": "<p>Order details</p>" * 80,
        "disabled": "<button disabled>Unavailable</button>",
        "frame": '<iframe srcdoc="<input>"></iframe>',
        "select": "<select><option>One</option></select>",
        "shadow": '<div id="host"></div>',
        "empty": "",
        "error": "<h2>Request failed</h2>",
        "confirm": '<button onclick="document.body.dataset.clicked=1">Continue</button>',
    }.get(kind, '<a href="#detail">Details</a>')
    delay = {"hydrate": 100 + (i % 21) * 25, "spinner": 90000, "blank": 90000}.get(kind, 0)
    before = "" if kind == "blank" else '<div role="alert" aria-busy="true">This page is loading</div>'
    return HTMLResponse(
        f"""<!doctype html><title>Portal</title><style>body{{margin:0;background:white}}main{{background:rgb({color});height:150vh;padding:30px}}</style>
    {before}<template><main><h1>Receipt {i}</h1>{body}</main></template>
    <script>setTimeout(()=>{{document.body.replaceChildren(document.querySelector("template").content.cloneNode(true));
    if(window.host)host.attachShadow({{mode:'open'}}).innerHTML='<input aria-label="Name">';}}, {delay})</script>""",
        status_code=500 if kind == "error" else 200,
    )


@app.websocket("/api/terminals/{sid}/browser/ws")
async def relay(ws: WebSocket, sid: str):
    check(sid)
    if sid in drop_first and not ws.query_params.get("recover"):
        drop_first.remove(sid)
        await ws.accept()
        while (await ws.receive())["type"] != "websocket.disconnect":
            pass
        return
    if sid in freeze and not ws.query_params.get("recover"):
        freeze.remove(sid)
        await ws.accept()
        await bv._relay(ws, sid, base.replace("http:", "ws:") + "/frozen/" + sid)
        return
    await bv.relay(ws, sid)


@app.websocket("/frozen/{sid}")
async def frozen(ws: WebSocket, sid: str):
    check(sid)
    await ws.accept()
    last = bv.LAST[sid]
    await ws.send_text(json.dumps({"type": "url", "url": last["url"]}))
    await ws.send_text(last["frame"])
    while (await ws.receive())["type"] != "websocket.disconnect":
        pass


@app.post("/api/terminals/{sid}/browser/viewport")
def viewport(sid: str, body: dict):
    check(sid)
    return {"set": bv.set_viewport(sid, body["w"], body["h"])}


@app.get("/api/terminals/{sid}/browser")
def pane(sid: str):
    if sid not in tasks:
        return {"open": False, "url": ""}
    return bv.pane(store, tasks[sid], sid, fresh=True)


@app.post("/api/terminals/{sid}/browser/hide")
def fold(sid: str, body: dict):
    return bv.fold(store, check(sid), sid, body["hidden"])


def close(sid):
    bv.close(sid)
    end = time.monotonic() + 5
    while bv.chrome_up(sid) and time.monotonic() < end:
        time.sleep(0.1)
    assert not bv.chrome_up(sid) and not bv.state(sid, fresh=True)["open"]
    bv._own_state(sid).unlink(missing_ok=True)
    tasks.pop(sid, None)


@app.post("/{key}/step")
def step(key: str, body: dict):
    if key != run:
        raise HTTPException(404)
    i, kind, act = body["i"], body["kind"], body["act"]
    sid = run + str(body["group"])
    url = f"{base}/site/{int(i)}/{kind}"
    if act == "start":
        assert sid not in tasks and not bv.chrome_up(sid)
        tasks[sid] = store.create_task(
            {"Title": "Receipt check", "Kind": "general", "Status": "open", "OriginBase": "owner"}, "owner"
        )
        assert bv.start(sid, url), bv.failed_why(sid)
    tid = check(sid)
    if act == "drop":
        drop_first.add(sid)
        return {}
    if act == "freeze":
        freeze.add(sid)
        return {}
    if act in ("paste_form", "paste_check"):
        c = signin.connect(sid)
        try:
            if act == "paste_form":
                field = ("email", "password", "textarea")[i % 3]
                element = "<textarea></textarea>" if field == "textarea" else f"<input type={field}>"
                c.js(f"""document.querySelector('main').innerHTML = '<form>{element}<button>Next</button></form>';
                    document.querySelector('form').onsubmit = e => {{ e.preventDefault(); window.sent++ }};
                    document.querySelector('form').firstChild.style.cssText = 'width:250px;height:80px';
                    window.sent = window.edits = 0; document.oninput = () => window.edits++""")
                return {}
            # Only compare against synthetic fixture text. Never return the field contents.
            expected = f"sample{i}@example.test" + ("\n" if i % 3 == 2 and i % 2 else "")
            return {"state": c.js("JSON.stringify([document.activeElement.type,document.activeElement.value?.length,window.sent,window.edits])"),
                    "ok": c.js(f"""document.activeElement.value === {json.dumps(expected)}
                && window.sent === 0 && window.edits === {2 if expected.endswith(chr(10)) else 1}""")}
        finally:
            c.close()
    if act == "focus":
        c = signin.connect(sid)
        try:
            return {
                "focused": c.js(
                    "document.querySelector('input').focus(); document.activeElement.tagName === 'INPUT'"
                )
            }
        finally:
            c.close()
    if act == "typed":
        c = signin.connect(sid)
        try:
            return {"typed": c.js("document.querySelector('input').value === 'z'")}
        finally:
            c.close()
    if act == "hand":
        result = bv.hand_over(store, tid, "Check this receipt", sid=sid, watch=None)
        return {"answer": result, "card": bool(bv.handing(store, tid))}
    if act == "agent":
        return {"text": webtools.browse(store, tid, {"act": "open", "url": url}, sid)}
    if act == "fault":
        c = signin.connect(sid)
        try:
            c.call("Page.navigate", {"url": url}, timeout=4)
        finally:
            c.close()
        return {"url": url}
    if act == "tab":
        return bv.nav(sid, "new")
    if act == "untab":
        return bv.nav(sid, "close", tab=bv.active_tab(sid))
    if act == "back" or act == "forward" or act == "reload":
        return bv.nav(sid, act)
    if act == "close":
        if body["group"] % 3:
            store.update_task(tid, {"Status": "done" if body["group"] % 3 == 1 else "dropped"}, "owner")
            assert bv.work_over(store, tid, sid)
            assert not bv.state(sid, fresh=True)["open"] and not bv.chrome_up(sid)
            bv._own_state(sid).unlink(missing_ok=True)
            tasks.pop(sid)
        else:
            close(sid)
        return {"closed": True}
    if act in ("hide", "show"):
        bv.fold(store, tid, sid, act == "hide")
    if act == "go":
        c = signin.connect(sid)
        try:
            c.call("Page.navigate", {"url": url}, timeout=4)
        finally:
            c.close()
    if act == "read":
        return {"text": webtools.browse(store, tid, {"act": "read"}, sid)}
    if act in ("start", "go", "status"):
        end = time.monotonic() + 6
        while True:
            page = bv.page_now(sid)
            if f"Receipt {i}" in page.get("text", "") or (
                kind in ("spinner", "blank") and f"/site/{i}/" in page.get("url", "")
            ):
                break
            if time.monotonic() > end:
                raise RuntimeError(f"agent did not see {i}")
            time.sleep(0.03)
    else:
        page = {}
    pane = bv.pane(store, tid, sid, fresh=True)
    return {
        "sid": sid,
        "tid": tid,
        "state": bv.says(pane),
        "url": page.get("url"),
        "text": page.get("text", "")[:60],
        "color": random.Random(i).sample(range(30, 230), 3),
    }


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    print(out, flush=True)
    try:
        sys.exit(
            subprocess.call(["node", "website/browser/browser-stress.mjs", base, run, str(out), *sys.argv[1:]])
        )
    finally:
        for sid in list(tasks):
            close(sid)
        server.should_exit = True
        thread.join(4)

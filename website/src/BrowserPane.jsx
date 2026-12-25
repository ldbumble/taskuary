// The agent's browser, live, beside its terminal. Frames come from agent-browser's screencast
// through the server relay (/api/terminals/:sid/browser/ws) and are drawn on a canvas; the
// owner can take the keyboard and mouse when a page asks for something an agent must never
// type - a password, a 2FA code - and hand it back. Snapshot files the frame on the task.
import { label as btnLabel } from "./buttons.js";
import React, { useEffect, useRef, useState } from "react";
import { Box, Typography } from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import ArrowForwardIcon from "@mui/icons-material/ArrowForward";
import RefreshIcon from "@mui/icons-material/Refresh";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import api from "./api.js";
import { useAgents } from "./ui.jsx";
import { ACCENT, BORDER, CATPPUCCIN, DIM, FAINT, INK, PANEL, PANEL2, mono, sans } from "./theme.jsx";
import { activeTab, moved, tabList, FIRST_WAIT, fitFrame, holdFirst, isPaste, keyMessage, mayShape, pasteMessages, mouseMessage, parseMessage, shortUrl, viewportFor,
  viewportMoved, wheelMessage } from "./browserSplit.js";

const wsUrl = (sid) => {
  const t = localStorage.getItem("taskuary_token");
  return `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/terminals/${sid}/browser/ws${t ? `?token=${encodeURIComponent(t)}` : ""}`;
};

// ...kept per browser across the view's remounts: a resize that re-laid the task out drew the view without its strip until the relay's greeting
// came back, ~3 s later (recorded, 2026-11-15)
const TABS = new Map();

export const hostOf = (u) => { try { return new URL(u).host; } catch { return ""; } };

const btn = { ...mono, fontSize: 10.5, lineHeight: 1, px: 0.9, py: 0.45, borderRadius: 1, cursor: "pointer",
  border: `1px solid ${BORDER}`, bgcolor: "transparent", color: DIM, "&:hover": { color: INK, borderColor: "var(--tq-border-strong, #a39b8e)" } };
// ...the owner at the wheel, and what the pane says went wrong or right: the app's own inks, which read on its white and its dark alike (the terminal's pastels stood
// on this toolbar from when it was black - "Give it back" was pale yellow on white, 2026-12-25)
const WHEEL = { color: "var(--tq-warning, #7a5a1f)", borderColor: "var(--tq-warning, #b08d3e)" };
const LIVE_DOT = "var(--tq-success, #6f8a6e)";

// `open`: the parent's poll of browserview.state - the relay refuses a session with no browser, so this
// connects only while that says open (a caller that does not poll leaves it true and always tries).
// `filling`: Taskuary is typing a sign-in into this page (browserview.filling) - the picture holds, and the pane says why
// `waiting`: acts of this browser the hold keeps for the owner's press (browserSplit.heldOn) - Approve / Dismiss on the view itself.
// `turn`: the agent handed the page over (browserSplit.isTurn) - "Your turn" said on the view; its press is its card's.
export default function BrowserPane({ sid, taskId, url: url0 = "", open = true, onFold, overlay = false, yourTurn = false, clearRight = false,
  filling = false, waiting = [], turn = null, onDecided }) {
  const box = useRef(null), canvas = useRef(null), sendRef = useRef(null), img = useRef(null), fit = useRef(null);
  const { devMode } = useAgents();
  const [live, setLive] = useState(false);
  const [waitingPage, setWaitingPage] = useState(false);
  const [noFrame, setNoFrame] = useState(false);
  const [url, setUrl] = useState(url0);
  const [tabs, setTabs] = useState(() => TABS.get(sid) || []);     // the browser's tabs (browserSplit.tabList): a strip once there are two
  /* THE PAGE THE SERVER SAYS IT IS ON. A reopened task mounts this before the parent's first poll, so
     url0 is "" here - and the relay only sends a url message when the page MOVES. The address bar sat
     blank and "an empty tab, live" was drawn over a real, painting page (the 2026-10-02 pane pass). */
  useEffect(() => { if (url0) setUrl(url0); }, [url0]);
  const [driving, setDriving] = useState(false);
  // {t, bad}: a refusal must not read as a success - both used to come out in the same green
  const [note, setNote] = useState(null);
  // they tried to use a page they are only watching - the keyboard went nowhere and said nothing
  const [asked, setAsked] = useState(false);
  const drivingRef = useRef(false), keys = useRef(null);
  drivingRef.current = driving;
  const held = useRef(null);    // the newest frame while this tab is hidden: drawn and acked on return
  // null until the daemon says; false = it is up but holding no page, so no frame is coming
  const [attached, setAttached] = useState(null);
  const shape = useRef(null), shapeTimer = useRef(null), shaped = useRef(false), firstAt = useRef(0), late = useRef(null);

  /* THE PAGE IS GIVEN THIS PANE'S SHAPE, so there is nothing left to letterbox. Debounced, because
     the splitter drags; ignored on failure, because a browser that will not resize still draws. */
  const fitViewport = (claim = false, now = false) => {
    if (!box.current || !mayShape(document.hidden, document.hasFocus(), claim)) return;
    const r = box.current.getBoundingClientRect();
    const want = viewportFor(r.width, r.height);
    // a claim re-sends even an unchanged shape: another tab may have reshaped the page since we last did
    if (!want || (!claim && !viewportMoved(shape.current, want))) return;
    clearTimeout(shapeTimer.current);
    shapeTimer.current = setTimeout(() => {
      shape.current = want;
      api.post(`/api/terminals/${sid}/browser/viewport`, want).then(r => {
        if (r.data?.set === false && shape.current === want) shape.current = null;
      }).catch(() => { shape.current = null; });
    }, now ? 0 : 400);      // ...at once for a view that is opening: the wait is for a splitter being dragged
  };

  // draw whatever the newest frame is into whatever size the box is now
  const paint = () => {
    const c = canvas.current, im = img.current;
    if (!c || !box.current) return;
    const r = box.current.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const bw = Math.max(1, Math.floor(r.width)), bh = Math.max(1, Math.floor(r.height));
    if (c.width !== bw * dpr || c.height !== bh * dpr) { c.width = bw * dpr; c.height = bh * dpr; c.style.width = `${bw}px`; c.style.height = `${bh}px`; }
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // THE GROUND IS THE APP'S OWN, NOT BLACK: a view opening for a step of his drew a black box for a beat, then the page between black
    // bars until its shape landed, in a cream window (recorded, the browser round 2026-11-14) - "black" is how a broken pane has been described
    ctx.fillStyle = getComputedStyle(box.current).backgroundColor || "#fffdfb"; ctx.fillRect(0, 0, bw, bh);
    if (!im) return;
    fit.current = fitFrame(im.naturalWidth, im.naturalHeight, bw, bh);
    const f = fit.current;
    ctx.drawImage(im, f.x, f.y, f.w, f.h);
  };

  const draw = (m, send) => {
    const im = new Image();
    im.onerror = () => send?.({ type: "ack", seq: m.seq });
    im.onload = () => {
      if (send !== sendRef.current) return;
      /* LIVE IS THE SOCKET, NOT THE CLOCK. This went grey four seconds after the last frame -
         and an ack-paced stream sends no frame at all while a page sits still, so a sign-in
         form the agent was waiting on read as a dead pane (2026-09-15). It is live until the
         relay closes; a page that is not moving is a page that is not moving. */
      const show = () => { clearTimeout(late.current); img.current = im; paint(); setLive(true); };
      // the FIRST frame of a connection sends the pane's shape: one sent while the browser was still starting is refused (browserview.set_viewport),
      // and the page would stay letterboxed - black bars at its sides - until a resize (2026-11-04)
      if (!shaped.current) { shaped.current = true; firstAt.current = Date.now(); fitViewport(false, true); }
      /* ...AND THE FIRST PICTURE WAITS FOR THAT SHAPE, a moment: the page was drawn small between bars, then again at its size - a thing that
         appears and then moves (recorded, the browser round 2026-11-14). Only while nothing is drawn yet, and never for long: a still
         page sends no second frame, so the one held is drawn when the wait is over (browserSplit.holdFirst). */
      if (holdFirst(!!img.current, m, box.current?.getBoundingClientRect(), Date.now() - firstAt.current)) {
        clearTimeout(late.current); late.current = setTimeout(() => { if (!img.current) show(); }, FIRST_WAIT);
      } else show();
      send?.({ type: "ack", seq: m.seq });       // ack AFTER drawing: the next frame is the page now, not history
    };
    im.src = m.src;
  };
  useEffect(() => {
    setWaitingPage(false); setNoFrame(false);
    if (!open) { setLive(false); return undefined; }
    let ws, closed = false, retry = null, tries = 0, first;
    const connect = (recover = false) => {
      const address = new URL(wsUrl(sid));
      if (recover) address.searchParams.set("recover", "1");
      ws = new WebSocket(address.href);
      const socket = ws;
      const missing = () => {
        if (closed || ws !== socket) return;
        setNoFrame(true); setLive(false); setWaitingPage(false);
        img.current = null; fit.current = null; paint();
        clearTimeout(first); clearTimeout(late.current);
        held.current = null; shaped.current = false;
        socket.close();
        if (!recover) connect(true);
      };
      const send = (m) => {
        if (socket.readyState !== 1) return false;
        socket.send(JSON.stringify(m));
        return true;
      };
      sendRef.current = send;
      ws.onmessage = (e) => {
        if (closed || ws !== socket) return;
        const m = parseMessage(e.data);
        if (!m) return;
        if (m.type === "stale" && !document.hidden) { missing(); return; }
        if (m.type === "paste_unconfirmed") say("Paste unconfirmed. Check the field before retrying.", true, 6000);
        if (m.type === "waiting") setWaitingPage(m.waiting);
        if (m.type === "frame") {
          clearTimeout(first); tries = 0; setNoFrame(false);
          /* A TAB NOBODY IS LOOKING AT was still paying for all of it: a 50KB decode and a repaint
             every 80ms, and an ack asking for the next one. The stream is ack-paced end to end
             (browserview.py), so holding the ack stops it at the source - Chrome stops capturing -
             and the frame it stopped on is acked the moment the tab comes back. */
          if (document.hidden) { held.current = m; return; }
          draw(m, send);
        } else if (m.type === "url" && m.url) { setUrl(m.url); const l = moved(TABS.get(sid) || [], m.url); if (l !== TABS.get(sid)) { TABS.set(sid, l); setTabs(l); } }
        // ...and the tabs a viewer is greeted with say where the page is NOW: opened after the saved sign-in had moved it on, the address bar
        // read the sign-in page's address over the code page for three seconds (recorded, the browser round 2026-11-14)
        else if (m.type === "tabs") { const u = activeTab(m); if (u) setUrl(u); const l = tabList(m); TABS.set(sid, l); setTabs(l); }
        /* THE STREAM SAYS WHEN IT HAS NOTHING, and we used to drop that on the floor. An
           agent-browser daemon answers its screencast port the moment it launches, whether or not
           a page was ever opened in it - browserview.state() calls that "open", the relay
           connects, and the daemon's first message is {"connected": false, "screencasting":
           false}. No frame ever follows. The pane drew an empty canvas and nothing else, so a
           browser that had simply never been navigated looked identical to a broken one (the
           owner, 2026-09-16, after an agent gave up on `agent-browser open` and asked him to sign
           in himself). Measured on his live session: one status message, zero frames. */
        else if (m.type === "status") setAttached(m.connected !== false);
      };
      /* A dropped socket (a server restart) comes back on its own - while the parent still says the
         browser is OPEN. When the browser itself goes, the relay refuses the handshake (a 403 to the
         page, no close code to read) and this knocked every two seconds for as long as the task stayed
         open (the 2026-10-02 pane pass). Now the poll turning `open` false tears this effect down and
         true brings it back; in between, the retry backs off instead of hammering. */
      // ...and the page is asked for this pane's shape as the view connects, not after its first picture: asked then, the view stood empty
      // for the 1.7 s the reshaping took (recorded at 800x600, the browser round 2026-11-14)
      // A fast remount can get the tab greeting but no picture. Reconnect the viewer only.
      // A still page after its first picture is healthy, even for hours.
      first = setTimeout(missing, recover ? 6000 : 2600);
      ws.onopen = () => { if (!closed && ws === socket) fitViewport(true, true); };
      ws.onclose = () => {
        if (closed || ws !== socket) return;
        clearTimeout(first);
        setLive(false); setWaitingPage(false); shaped.current = false; clearTimeout(late.current);
        retry = setTimeout(connect, Math.min(15000, 250 * 2 ** tries++));
      };
    };
    connect();
    return () => {
      closed = true; clearTimeout(first); clearTimeout(retry); clearTimeout(late.current);
      held.current = null; sendRef.current = null; ws?.close();
    };
  }, [sid, open]);
  useEffect(() => {
    const wake = () => {
      if (document.hidden) return;
      fitViewport(true);                       // back at this tab: it is the one being watched again
      /* THE FRAME THAT CAME WHILE NOBODY LOOKED IS DRAWN, then acked. Only its seq was kept, and the ack asks for a NEWER frame - which
         a page sitting still never makes. So a sign-in page that finished painting while the owner was in another window (the fill
         page, the mail) stayed on the white of its loading for good: "still looks like white browser hand off page" (2026-11-03). */
      const m = held.current;
      held.current = null;
      if (m) draw(m, sendRef.current);
    };
    const focus = () => fitViewport(true);
    document.addEventListener("visibilitychange", wake); window.addEventListener("focus", focus);
    const ro = new ResizeObserver(() => { paint(); fitViewport(); });
    ro.observe(box.current);
    fitViewport();
    return () => { clearTimeout(shapeTimer.current); ro.disconnect();
      document.removeEventListener("visibilitychange", wake); window.removeEventListener("focus", focus); };
  }, [sid]);

  // input reaches the page only while the owner is driving - a stray click on a watched pane
  // must not click the agent's page out from under it
  const forward = (m) => m && drivingRef.current && sendRef.current?.(m);
  // preventScroll: focusing the canvas scrolled the task card 22px under the pointer, so the owner's next clicks missed (2026-10-25)
  const takeOver = () => { setAsked(false); setDriving(true); fitViewport(true); requestAnimationFrame(() => keys.current?.focus({ preventScroll: true })); };
  /* THE AGENT WAITING ON YOU HANDS YOU THE PAGE. Take over exists so a stray click does not land on a page an agent is
     driving; an agent that asked for a sign-in has stopped and said it will not touch the page, so asking for Take over
     as well was a second gate on one door (the owner, 2026-10-08: "if it asks me to put in info i should be able to do
     that without taking over"). The page is yours while it waits, and goes back to it when you answer - unless you
     took it yourself, which only you hand back. */
  const handed = useRef(false);
  // ...BEFORE THE PAINT (the browser audit, 2026-11-15): set after it, a page handed over drew one frame with "Take over" where "I'm done" belongs
  React.useLayoutEffect(() => {
    if (yourTurn && !drivingRef.current) { handed.current = true; setAsked(false); setDriving(true); }
    if (!yourTurn && handed.current) { handed.current = false; setDriving(false); }
  }, [yourTurn]);
  // THE OWNER CAN OPEN A PAGE. The pane had no address bar, so when the agent handed the keyboard
  // over - which it is told to do for a password or a 2FA code - there was nowhere to hand it to:
  // Take over only forwards clicks, and there is nothing to click on about:blank. The task the
  // owner was watching could not be finished from the screen he was watching it on (2026-09-16).
  // ...AND IT IS A REGULAR BROWSER'S BAR (the owner, 2026-12-01: "in browser view you can't hit the back button" ... "it can be regular browser
  // inside it no?"): the real address shown, his to type over (`typed` null while he is not), Back / Forward / Reload on the real Chrome's history
  const [typed, setTyped] = useState(null);
  const [going, setGoing] = useState(false);
  const say = (t, bad = false, ms = 3000) => { setNote({ t, bad }); setTimeout(() => setNote(null), ms); };
  const go = async () => {
    const want = (typed || "").trim();
    if (!want || want === url || going) return void setTyped(null);
    setGoing(true); setNote(null);
    try {
      const r = await api.post(`/api/terminals/${sid}/browser/open`, { url: want });
      setUrl(r.data.url); setTyped(null);
    } catch (e) { say(e?.response?.data?.detail || "could not open that page", true, 6000); }
    setGoing(false);
  };
  // ...each press the same road (browserview.nav): the tab shown, or the tab named - its id and its address, which the server finds it by
  const nav = (act, t = null) => api.post(`/api/terminals/${sid}/browser/nav`, { act, tab: t?.id || "", url: t?.url || "" })
    .then((r) => { if (r.data?.url) setUrl(r.data.url); if (r.data?.done === false) say(r.data.why || "nothing there"); },
      (e) => say(e?.response?.data?.detail || "the browser did not answer", true, 6000));
  const onMouse = (e) => {
    if (!drivingRef.current) return void (e.type === "mousedown" && setAsked(true));
    e.preventDefault();                      // ...which also stops the click focusing anything, so focus the keys' box: the keys follow the click
    if (e.type === "mousedown") keys.current?.focus({ preventScroll: true });
    forward(mouseMessage(e.type, e.nativeEvent, fit.current));
  };
  const onWheel = (e) => { if (!drivingRef.current) return; e.preventDefault(); forward(wheelMessage(e.nativeEvent, fit.current)); };
  // the page asked for a password, the agent said to type it here, and the keystroke went nowhere
  // and said nothing (the owner, 2026-09-14). Dropping it is right; dropping it in silence is not.
  const onKey = (e) => {
    if (!drivingRef.current) return void setAsked(true);
    e.stopPropagation();
    // Ctrl+V is the owner's clipboard, not the page's (empty): the default is let through so the paste event brings it (onPaste) - and its key's
    // release goes on, as after any paste: a page that reads its box on a key's release (a sign-in's Next) sees the words arrive
    if (isPaste(e)) { if (e.type === "keyup") forward(keyMessage("keyup", e.nativeEvent)); return; }
    e.preventDefault(); forward(keyMessage(e.type, e.nativeEvent));
  };
  // HIS PASTE ALWAYS ARRIVES (the owner, 2026-12-07: "can't paste into the browser either a password???"): the keys go to a box of words of
  // their own over the page (`keys`), so Ctrl+V or a right-click Paste is the browser's own paste event, its text in hand - never a read of
  // the clipboard, which the desktop app refuses (a canvas gets no paste event, and that read was the only road)
  const typeIn = (text) => {
    if (!live || filling) return say("Wait for the page, then paste again.", true);
    if (!text) return say("No clipboard text to paste.", true);
    if (!pasteMessages(text).every(forward)) say("Disconnected. Paste again when live.", true);
  };
  const onPaste = (e) => { e.preventDefault(); if (drivingRef.current) typeIn(e.clipboardData?.getData("text/plain")); };

  // ANOTHER TAB IS SHOWN BY SWITCHING THE BROWSER TO IT - the picture is the active tab's, and the agent's next command works that tab too:
  // the same tabs for both, as in any browser (the owner, 2026-12-01)
  const pick = (t) => {
    if (t.active) return;
    const send = sendRef.current;
    send?.({ type: "tab", tab: t.id });
  };

  const snapshot = async () => {
    try {
      const r = await api.post(`/api/terminals/${sid}/browser/snapshot`, { task_id: taskId || null });
      say(`saved ${r.data.name} on the task`);
    } catch (e) { say(e?.response?.data?.detail || "could not save the snapshot", true); }
  };

  // ...A SHORT PANE KEEPS ITS PAGE (the browser audit, 2026-11-15: in a window ~500 px tall the step's card took 96 of the pane's 215 px, the
  // page under it 119): below SHORT_PANE the card is one line, its full words on hover
  const root = useRef(null), [short, setShort] = useState(false);
  useEffect(() => {
    if (!root.current) return undefined;
    const ro = new ResizeObserver(([e]) => setShort(e.contentRect.height < SHORT_PANE));
    ro.observe(root.current);
    return () => ro.disconnect();
  }, []);
  return (
    <Box ref={root} sx={{ position: overlay ? "absolute" : "relative", ...(overlay ? { inset: 0, zIndex: 3 } : {}), display: "flex",
      flexDirection: "column", minHeight: 0, minWidth: 0, border: `1px solid ${driving ? WHEEL.borderColor : BORDER}`,
      borderRadius: 2, overflow: "hidden", bgcolor: PANEL, transition: "border-color .15s" }}>
      {/* toolbar: what page, whether frames are flowing, who is driving */}
      {/* clearRight: the session's full-screen button floats over this corner, and it sat on the fold arrow - the one way
          to put the browser away was under it (2026-10-09) */}
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: 1, pr: clearRight ? 5 : 1, py: 0.5, bgcolor: PANEL, borderBottom: `1px solid ${BORDER}`, flexShrink: 0 }}>
        <Box title={live ? "live - frames are flowing" : "connecting…"}
          sx={{ width: 8, height: 8, borderRadius: 99, flexShrink: 0, bgcolor: live ? LIVE_DOT : "var(--tq-muted, #a9a294)",
            boxShadow: live ? `0 0 0 3px color-mix(in srgb, ${LIVE_DOT} 22%, transparent)` : "none", transition: "background .3s" }} />
        <Typography title="The agent opened this page itself - this pane is its browser, watched live.
Take over to drive it yourself; close the session to close it."
          sx={{ ...mono, fontSize: 10.5, color: live ? DIM : FAINT, letterSpacing: 0.3, flexShrink: 0 }}>
          {live ? "LIVE" : "…"}
        </Typography>
        {[["back", ArrowBackIcon], ["forward", ArrowForwardIcon], ["reload", RefreshIcon]].map(([act, Icon]) => [act, Icon, btnLabel(`browser_${act}`)]).map(([act, Icon, name]) => (
          <Box key={act} component="button" type="button" aria-label={name} title={name} data-tq-browser-nav={act} onClick={() => nav(act)} sx={navBtn}>
            <Icon sx={{ fontSize: 15 }} /></Box>))}
        {/* the URL is a FIELD showing the real address: click it and type somewhere else, Enter goes */}
        <Box component="input" value={typed ?? (/^file:/i.test(url) ? shortUrl(url) : url)} disabled={going} data-tq-browser-address=""
          onChange={(e) => setTyped(e.target.value)} onFocus={(e) => { setTyped(url); requestAnimationFrame(() => e.target.select()); }}
          onBlur={() => { if (!going) setTyped(null); }}
          onKeyDown={(e) => { if (e.key === "Enter") go(); if (e.key === "Escape") { setTyped(null); e.currentTarget.blur(); } e.stopPropagation(); }}
          placeholder="type an address to open a page"
          title={url ? `${/^file:/i.test(url) ? shortUrl(url, 200) : url}\n\ntype an address and press Enter to go somewhere else` : "type an address and press Enter to open a page"}
          sx={{ ...mono, fontSize: 11, color: INK, flex: 1, minWidth: 0, bgcolor: "transparent",
            border: "1px solid transparent", borderRadius: 1, px: 0.75, py: 0.25, outline: "none",
            "&::placeholder": { color: "var(--tq-muted, #767168)", opacity: 1 },
            "&:hover": { borderColor: BORDER }, "&:focus": { borderColor: "var(--tq-link, #55697a)", bgcolor: "var(--tq-inset, #f6f4f1)" } }} />
        {going && <Typography sx={{ ...mono, fontSize: 10, color: FAINT, flexShrink: 0 }}>opening…</Typography>}
        {note && <Typography title={note.t} sx={{ ...mono, fontSize: 10, flexShrink: 1, minWidth: 0, maxWidth: "45%",
          overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
          color: note.bad ? "var(--tq-danger, #7a2f3c)" : "var(--tq-success, #3f5943)" }}>{note.t}</Typography>}
        {/* ...but not while the agent has handed him the page: its card's "I'm done" is that step's one press, and this stood beside it as a
            second, greyed one (the overnight walk, 2026-11-11). THIS BUTTON ONLY EVER MEANS TAKE OVER (the Claude walk, 2026-11-19: its "I'm
            done" let go of the page and told nobody, beside the turn's real one) - driving, it gives the page back, in those words */}
        {!turn && <Box component="button" onClick={() => (driving ? setDriving(false) : takeOver())}
          title={driving ? "stop driving - the page is the agent's again" : "drive the page yourself - for a password or a code the agent must not type"}
          sx={{ ...btn, ...sans, ...(driving ? { ...WHEEL, "&:hover": WHEEL } : {}) }}>
          {driving ? "Give it back" : "Take over"}
        </Box>}
        {/* ...Snapshot only in Developer mode (audit, 2026-11-05): a frame filed as an attachment is a developer's record */}
        {devMode && <Box component="button" onClick={snapshot} title="keep this frame on the task as an attachment" sx={btn}>Snapshot</Box>}
        {onFold && <Box component="button" onClick={onFold} title={overlay ? "back to the terminal" : "hide the browser - its chip brings it back, and the agent goes on working in it"} sx={overlay ? btn : { ...btn, ...sans }}>{overlay ? "✕" : "Hide"}</Box>}
      </Box>
      {/* THE TASK'S SITES AS TABS (the owner, 2026-11-15): each by its title or host, the one the agent works marked - Chrome's own tabs, each
          closed by its x and a new one opened by +, as in a regular browser (the owner, 2026-12-01) */}
      {tabs.length > 0 && (
        <Box data-tq-browser-tabs="" role="tablist" sx={{ display: "flex", gap: 0.5, px: 1, py: 0.4, bgcolor: PANEL, borderBottom: `1px solid ${BORDER}`,
          flexShrink: 0, overflowX: "auto", scrollbarWidth: "none", "&::-webkit-scrollbar": { display: "none" } }}>
          {tabs.map((t) => (
            <Box key={t.id} component="button" role="tab" aria-selected={t.active} data-tq-browser-tab={t.id} onClick={() => pick(t)}
              title={`${t.name}
${t.url}

${t.active ? "the tab shown - the agent works on it too" : "show this tab - the agent works on the tab shown"}`}
              // ...each tab keeps a name's room and the strip scrolls (design round 4, 2026-11-19: at ~756px thirteen tabs read one letter each)
              sx={{ ...sans, fontSize: 11.5, lineHeight: 1.2, display: "flex", alignItems: "center", gap: 0.6, flex: "0 0 auto", minWidth: 64, maxWidth: 180,
                px: 0.9, py: 0.4, borderRadius: 1, cursor: t.active ? "default" : "pointer", whiteSpace: "nowrap",
                border: `1px solid ${t.active ? ACCENT : BORDER}`, bgcolor: t.active ? PANEL2 : "transparent",
                color: t.active ? INK : FAINT, fontWeight: t.active ? 600 : 400,
                "&:hover": t.active ? {} : { borderColor: ACCENT, color: DIM } }}>
              {t.active && <Box component="span" aria-hidden sx={{ width: 6, height: 6, borderRadius: 99, flexShrink: 0, bgcolor: live ? LIVE_DOT : "var(--tq-muted, #a9a294)" }} />}
              <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis", minWidth: 0 }}>{t.name}</Box>
              {tabs.length > 1 && <Box component="span" role="button" aria-label={`Close ${t.name}`} data-tq-browser-tab-close={t.id}
                onClick={(e) => { e.stopPropagation(); nav("close", t); }} sx={{ display: "flex", ml: 0.25, borderRadius: 0.5, color: FAINT, "&:hover": { color: INK } }}>
                <CloseIcon sx={{ fontSize: 12 }} /></Box>}
            </Box>
          ))}
          <Box component="button" type="button" aria-label="New tab" title="New tab" data-tq-browser-nav="new" onClick={() => nav("new")} sx={navBtn}>
            <AddIcon sx={{ fontSize: 15 }} /></Box>
        </Box>
      )}
      {/* the page. tabIndex so keystrokes land here while driving; the canvas swallows the wheel
          the same way the terminal does, so scrolling the page never scrolls the app */}
      {/* a click on the page is not a claim on its shape: re-sending it reshaped the page under the owner's first click, and the box they
          clicked could lose its caret before the first keys arrived (2026-11-03) */}
      <Box ref={box} onPointerDown={() => fitViewport()}
        sx={{ flex: 1, minHeight: 0, position: "relative", bgcolor: PANEL, cursor: driving ? "default" : "not-allowed" }}>
        <Box component="canvas" ref={canvas} onMouseDown={onMouse} onMouseUp={onMouse} onMouseMove={onMouse}
          onWheel={onWheel} onContextMenu={(e) => e.preventDefault()}
          sx={{ display: "block", outline: "none", position: "absolute", inset: 0 }} />
        <textarea ref={keys} data-tq-browser-keys="" aria-label="Keys for the page" autoComplete="off" spellCheck={false} value=""
          onChange={() => {}} onKeyDown={onKey} onKeyUp={onKey} onPaste={onPaste}
          style={{ position: "absolute", left: 0, top: 0, width: 1, height: 1, opacity: 0, border: 0, padding: 0, resize: "none", pointerEvents: "none" }} />
        {/* BEFORE ANYTHING ARRIVES, it says it is starting: a black box marked "…" is how the owner has described a broken pane
            ("freezes and is just black") - the chip already said "browser · starting…" (2026-10-25) */}
        {attached !== false && !live && (
          <Box data-tq-browser-starting="" sx={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
            pointerEvents: "none" }}>
            {/* ...and once the browser has answered, what is awaited is its page's picture - said, not an empty box */}
            <Typography sx={{ ...mono, fontSize: 11.5, color: FAINT }}>{noFrame ? "No picture yet. Reconnecting to the browser…" : attached ? "loading the page…" : "starting the browser…"}</Typography>
          </Box>
        )}
        {/* Only before the first frame: once a page has painted, a momentary "not connected"
            is the browser moving between pages, not an empty pane. */}
        {attached === false && !live && (
          <Box sx={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column",
            alignItems: "center", justifyContent: "center", gap: 0.75, px: 3, textAlign: "center" }}>
            <Typography sx={{ ...mono, fontSize: 11.5, color: DIM }}>the browser is running, with no page open</Typography>
            <Typography sx={{ ...mono, fontSize: 10.5, color: FAINT, lineHeight: 1.6 }}>
              Nothing has been navigated to yet, so there is nothing to show. Type an address up
              there to open one — then take over to drive it yourself.
            </Typography>
          </Box>
        )}
        {/* THE EMPTY PAGE SAYS IT IS EMPTY. A session that asked for a browser gets one on
            about:blank, which paints as a white rectangle labelled LIVE - and nothing said whether
            that was the page or a broken pane (the 2026-09-18 pane pass, defect #1). Frames ARE
            flowing; it is a blank tab, and here is what fills it. Gone the moment a page has an
            address. */}
        {live && (!url || url === "about:blank") && (
          <Box sx={{ position: "absolute", inset: 0, bgcolor: PANEL, display: "flex", flexDirection: "column", pointerEvents: "none",
            alignItems: "center", justifyContent: "center", gap: 0.75, px: 3, textAlign: "center" }}>
            <Typography sx={{ ...mono, fontSize: 11.5, color: DIM }}>an empty tab, live</Typography>
            <Typography sx={{ ...mono, fontSize: 10.5, color: FAINT, lineHeight: 1.6 }}>
              The agent opens its pages here. Or type an address above to open one yourself.
            </Typography>
          </Box>
        )}
        {/* WHILE TASKUARY TYPES A SIGN-IN the picture holds and input is dropped (browserview.relay): said, instead of "your turn - click
            the page and type" over a frozen LIVE pane (2026-10-25) */}
        {filling && (
          <Typography data-tq-browser-filling="" sx={{ ...mono, position: "absolute", left: 8, bottom: 6, fontSize: 10, color: "var(--tq-muted, #e1dcd5)",
            bgcolor: "#000000cc", px: 0.75, py: 0.25, borderRadius: 1, pointerEvents: "none" }}>
            {`Taskuary is signing in${hostOf(url) ? ` to ${hostOf(url)}` : ""} — the picture resumes in a moment`}
          </Typography>
        )}
        {driving && !filling && !turn && (
          <Typography sx={{ ...sans, position: "absolute", left: 8, bottom: 6, fontSize: 11, color: CATPPUCCIN.yellow,
            bgcolor: "#000000aa", px: 0.75, py: 0.25, borderRadius: 1, pointerEvents: "none" }}>
            {/* ...only over a page that has drawn: "click the page and type" stood over a pane with no frame in it (2026-11-04) */}
            {!live ? "Loading the page…" : handed.current ? "your turn — click the page and type; scroll it for a button below the edge" : "you are driving — the agent's next command still runs; press Give it back when finished"}
          </Typography>
        )}
        {asked && !driving && (
          <Box sx={{ position: "absolute", left: 8, right: 8, bottom: 6, display: "flex", alignItems: "center", gap: 1,
            bgcolor: "#000000cc", border: `1px solid ${CATPPUCCIN.yellow}66`, px: 1, py: 0.5, borderRadius: 1 }}>
            <Typography sx={{ ...sans, fontSize: 11, color: "var(--tq-muted, #e1dcd5)", flex: 1 }}>
              {`You are watching the agent's page — Take over to type on it.`}
            </Typography>
            <Box component="button" onClick={takeOver}
              sx={{ ...btn, color: CATPPUCCIN.yellow, borderColor: CATPPUCCIN.yellow, "&:hover": { color: "#fff", borderColor: "#fff" } }}>Take over</Box>
          </Box>
        )}
      </Box>
      {/* WHAT WAITS ON THE OWNER, ON THE PAGE IT WAITS ON - below the page, never over it: a CAPTCHA box under a bar is not one they
          can tick. A held act's Approve / Dismiss, and the owner's turn with its hand-back; both flow back into the agent's chat. */}
      {/* ...A HELD STEP IS ONE CARD, IN ONE PLACE (the Codex walk, 2026-11-19: the same Approve stood in the chat and again here): its card is
          the chat's - the page says only that it waits there */}
      {live && waitingPage && !filling && <Box role="status" data-tq-browser-stalled="" sx={bar}>
        The site is still loading. Try Reload or tell the agent the page is stuck.
      </Box>}
      {!!waiting.length && <Box data-tq-browser-waits="" sx={bar}>
        <Typography sx={barText}><Box component="span" sx={{ color: CATPPUCCIN.yellow, fontWeight: 600 }}>Waits for your Approve in the chat: </Box>
          {waiting.map((h) => h.what).join("; ")}</Typography></Box>}
      {turn && <TurnBar turn={turn} short={short} />}
    </Box>
  );
}

const navBtn = { display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto", width: 22, height: 22, p: 0, border: 0, borderRadius: 1,
  bgcolor: "transparent", color: DIM, cursor: "pointer", "&:hover": { bgcolor: "var(--tq-hover, #0000000f)", color: INK } };
// dark, as the page's own frame is: the light toolbar's light text would read faint here, where the one thing to read is the ask
const bar = { display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1, px: 1.25, py: 0.75, flexShrink: 0, bgcolor: "#1c1b19",
  borderTop: `1px solid ${CATPPUCCIN.yellow}88` };
const barText = { fontSize: 12.5, color: "var(--tq-muted, #e1dcd5)", flex: "1 1 220px", minWidth: 0, lineHeight: 1.4 };
// ...the hand-over's words and presses in the app's own face: they are his to read, not the page's address bar (design round 5)
const failed = (e, data) => data?.send_error || e?.response?.data?.detail || (e ? "That did not go through - nothing was done. Try again." : "");


// THE OWNER'S TURN (browserview.your_turn): the page is theirs to click and type on (yourTurn hands it over). ITS ONE PRESS IS ITS CARD'S
// (pagestep, 2026-11-25): the step is a card in the chat with its I'm done, so this bar says only what the step is - a second I'm done here
// stood beside the card's, two presses for one step (the card gallery, g4). Every hand-over is watched and goes on by itself when the page moves on.
export const SHORT_PANE = 360;
function TurnBar({ turn, short = false }) {
  return (
    <Box data-tq-browser-turn={turn.request_id} data-tq-browser-turn-short={short ? "" : undefined}
      sx={short ? { ...bar, flexWrap: "nowrap", py: 0.4 } : bar}>
      <Typography sx={short ? { ...barText, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } : barText}
        title={short ? `${turn.text || "Your turn in the browser"} - do it on the page, then press I'm done on its card` : undefined}>
        <Box component="span" sx={{ color: CATPPUCCIN.yellow, fontWeight: 600 }}>{turn.text || "Your turn in the browser"}</Box>
        {!short && <Box component="span" sx={{ color: "var(--tq-muted, #a8a196)" }}> · do it on the page, then press I'm done on its card</Box>}
      </Typography>
    </Box>
  );
}

// THE TASK'S LAST BROWSER VIEW, once no browser is showing (browserview.keep_frame): the page its agent last stood on, folded to one
// line on a phone, and kept folded or open as the owner left it. Nothing at all when the task kept none. Drawn above a live session's
// conversation until its browser opens (SessionPane), and on the ended agent's Result (TaskPage).
const lastFoldKey = (tid) => `tq-browser-last-folded.${tid}`;
export function LastView({ taskId, sid = "", narrow = false }) {
  const [last, setLast] = useState(null);
  const [open, setOpen] = useState(() => { try { const v = localStorage.getItem(lastFoldKey(taskId)); return v === null ? null : v !== "1"; } catch { return null; } });
  useEffect(() => {
    let live = true;
    api.get(`/api/tasks/${taskId}/browser/last`).then((r) => live && setLast(r.data?.src ? r.data : null)).catch(() => {});
    return () => { live = false; };
  }, [taskId, sid]);
  if (!last) return null;
  const shown = open === null ? !narrow : open;
  const toggle = () => { setOpen(!shown); try { localStorage.setItem(lastFoldKey(taskId), shown ? "1" : "0"); } catch { /* private mode */ } };
  return (
    <Box data-tq-browser-last="" sx={{ flex: "0 0 auto", mb: 1, border: `1px solid ${BORDER}`, borderRadius: 2, overflow: "hidden", bgcolor: "#101010" }}>
      <Box component="button" onClick={toggle} aria-expanded={shown}
        sx={{ ...mono, width: "100%", display: "flex", alignItems: "center", gap: 1, px: 1, py: 0.6, fontSize: 10.5, cursor: "pointer",
          border: 0, bgcolor: "#1a1a1a", color: "var(--tq-muted, #c9c3b9)", textAlign: "left", "&:hover": { color: "var(--tq-muted, #e1dcd5)" } }}>
        <Box sx={{ width: 7, height: 7, borderRadius: 99, bgcolor: "#5a554d", flexShrink: 0 }} />
        <Box component="span" sx={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {`browser · where the agent last was${last.url ? ` · ${shortUrl(last.url, 48)}` : ""}`}</Box>
        <Box component="span" sx={{ flexShrink: 0 }}>{shown ? "Hide" : "Show"}</Box>
      </Box>
      {shown && <Box component="img" src={last.src} alt={`The agent's browser, last on ${shortUrl(last.url, 200) || "a page"}`}
        sx={{ display: "block", width: "100%", maxHeight: "min(46vh, 480px)", objectFit: "contain", bgcolor: "#101010" }} />}
    </Box>
  );
}

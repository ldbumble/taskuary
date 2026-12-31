// FIRST RUN, on the assistant canvas: three plain questions - what AI do you have, where does your work come in (email, chat or a
// task system - the owner, 2026-10-21: "normally it's email"), any other connection - each answered by clicking one of the
// Connections page's own cards.
//
// The owner, 2026-10-14: "Think about a idiot user who knows nothing about nothing and he should setup this app in 2 steps
// ... use the advisor as well to say next steps ... it should never drop the user". And 2026-10-15: "Don't create new ui. keep
// the same as we have in connections but just show them/tell what to do next using the advisor ... like what ai do you have?
// what email do you have? any other connection you would like to setup". So nothing here draws a card: ConnCard is the
// catalogue's, logos and status included, and a clicked card opens the card's own setup (ChannelDetail).
// WHAT A STEP ASKS AND WHERE IT STANDS IS PAGE TEXT (the owner, 2026-11-20: "anything important put on page and should be hard coded. no
// assistant things any more"): the step's question heads the canvas and its line sits under it, written here - it was the Advisor's bar
// over the row, a screen away from the cards it named.
import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, FormControlLabel, Switch, Typography } from "@mui/material";
import api from "./api";
import { packs, orderSources } from "./setupChoices.js";
import { record } from "./lastError.js";
import { publishFirstRun, readFirstRun } from "./firstRunState.js";
import { BORDER, DIM, FAINT, INK, PANEL, RISE } from "./theme.jsx";
import { Choices } from "./ui.jsx";
import { ChannelDetail, ConnCard, OpenCard, connCardOf } from "./ConnectorsView.jsx";
import { LAND } from "./CardRows.jsx";
import { CliLogin, useCliSetup } from "./cliSetup.jsx";
import { focusOf } from "./firstRunFocus.js";
import FirstRunAbout from "./FirstRunAbout.jsx";
import SetupDone from "./SetupDone.jsx";
import StepHead from "./StepHead.jsx";
import NumberedSteps from "./NumberedSteps.jsx";
import { aiSteps, isNext } from "./aiSteps.js";
import { openAppLink } from "./appLinks.js";
import { moving, stillShown, worked } from "./firstTask.js";
import CanvasBrowse from "./CanvasBrowse.jsx";
import { useVerbs } from "./actionRow.js";
import { EXTRAS, NAMES, buttonOf, cardOf, doneOf, frontierOf, landOn, navMoves, nextOf, openAt, prevOf, reachable, requiredDone, takeSetupAsk } from "./setupSteps.js";
import { openBugReport } from "./bugReportOpen.js";
import { AI_WHY, KEY_SHELF, signInOrder } from "./aiShelf.js";
import { label as btnLabel } from "./buttons.js";
import { plural } from "./timeWords.js";

const CHECK_MS = 200_000;           // its test, then one test email sorted (firstrun._prove, 90s at most): past this we say so
const INSTALL_MS = 6 * 60_000;
const PICK_AGAIN = " - pick it to try again";      // on the shelf only: open, a card has its own Try again
const FIRST = 5;                    // the five most people have, and More beside them: six, so every row is full at three, two or one across
// ...a sentence: what follows it is the next one ("...cannot find the file specified Pick it again" ran on, 2026-10-27)
const stop = (x) => { const s = String(x).trim(); return /[.!?…]$/.test(s) ? s : `${s}.`; };
const errText = (e) => stop(e?.response?.data?.detail || (e?.code === "ECONNABORTED" ? "That took too long." : e?.message) || "That didn't work.");
// the logo each CLI wears is its maker's - the same mark as that maker's API card on Connections
const CLI_LOGO = { claude: "anthropic", codex: "openai", gemini: "gemini", copilot: "github" };
const MAIL_TYPES = ["outlook", "gmail", "imap"];      // the main source's shelf before the server says (firstrun.source_types)

// THE STEP'S QUESTION, at the head of the canvas
const ASK = { ai: "What AI do you have?", mail: "Where does your work come in?", other: "Anything else to connect?", github: "Is your code on GitHub?",
  dev: "Are you a developer?", wall: NAMES.wall };
// ...EVERY OPEN SETUP'S BUTTONS THE SAME SIZE, its one move the filled one (the owner, 2026-12-30). Never under a card's full setup, whose presses are its own
const PRESSES = { "& :is(.MuiButton-contained, .MuiButton-outlined):not(.MuiButton-sizeSmall, [aria-pressed])": { minHeight: 40, minWidth: 200, fontSize: 13.5 } };
const SAYS = { dev: "Turn this on only if you write code and use a coding tool such as Claude Code or Codex. Then work that changes code goes to a coding agent in your code. Off, every job goes to a general agent - most people leave it off. You can change it any time in Settings.",
  wall: "Your AI works in its own locked-down account on this computer, so it can't reach your passwords. It starts work once this is set up." };
const Panel = ({ children }) => <Box sx={{ ...PRESSES, border: `1px solid ${BORDER}`, borderRadius: 2.5, bgcolor: PANEL, px: { xs: 1.75, sm: 2.5 }, py: 2, display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>{children}</Box>;
const Working = ({ children }) => <Box sx={{ display: "flex", gap: 1, alignItems: "center", minHeight: 40 }}><CircularProgress size={14} /><Typography role="status" sx={{ color: DIM, fontSize: 14 }}>{children}</Typography></Box>;

// LIGHT: the lit move tinted where it stands (data-tq-setup-lit, assistantView.css) - a shelf card by its key, or the open setup's own
// button (setupSteps.buttonOf); that button's words go back up for the line. Re-applied as the setup redraws itself (Connect turning
// on once the boxes are filled, a sign-in's next button), and scrolled into view the first time it is lit if it is not on the screen.
// `still`: a card's full setup, read from its top - its lit button is far below, and scrolling to it took him past the boxes it needs first, as one still greyed did
function Light({ root, card, canvas, still = false, onShown }) {
  const was = useRef(null);
  useEffect(() => {
    const top = root.current;
    if (!top) return undefined;
    const find = () => {
      if (card) return top.querySelector(`[data-tq-card="${card}"]`);
      if (!canvas) return null;
      // ...never one of a few to choose from: lit, the first of two equal choices read as Taskuary's pick
      const bs = [...top.querySelectorAll("[data-tq-setup-scope] .MuiButton-root:not([aria-pressed])")].filter((e) => e.getBoundingClientRect().width > 0)
        .map((e) => ({ e, filled: e.classList.contains("MuiButton-contained"), outlined: e.classList.contains("MuiButton-outlined") }));
      return buttonOf(bs)?.e || null;
    };
    const apply = () => {
      const el = find();
      const lit = el && !el.disabled ? el : null;          // a greyed button is not the move yet: no ring round it
      top.querySelectorAll('[data-tq-setup-lit="light"]').forEach((e) => { if (e !== lit) e.removeAttribute("data-tq-setup-lit"); });
      const first = el !== was.current; was.current = el;
      if (lit) lit.setAttribute("data-tq-setup-lit", "light");
      // WHOLE OR OFF THE SCREEN, never cut by the bar under it (2026-12-31: Sign in stood half behind it at 1280): its own foot counts, not only its middle
      if (el && first && !still) {
        const r = el.getBoundingClientRect(), seen = (y) => { const hit = document.elementFromPoint(r.left + r.width / 2, y); return !!hit && (hit === el || el.contains(hit)); };
        if (!seen(r.top + r.height / 2) ? lit : !seen(r.bottom - 3)) el.scrollIntoView({ block: lit ? "center" : "nearest" });
      }
      onShown(el && canvas ? { label: (el.innerText || "").trim(), off: !!el.disabled } : { label: "", off: false });
    };
    apply();
    const mo = new MutationObserver(apply);
    mo.observe(top, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["disabled", "class"] });
    return () => { mo.disconnect(); top.querySelectorAll('[data-tq-setup-lit="light"]').forEach((e) => e.removeAttribute("data-tq-setup-lit")); };
  }, [root, card, canvas, still, onShown]);
  return null;
}

// one shelf: the first five cards, and More for the rest of it - the catalogue's card, never one of our own. A card that is
// open stands alone in the shelf's place, one box with its setup in it: under all twenty-one, the form landed a screen away from the card that opened it
// `group`: {label, cards} drawn under the shelf with a heading of its own - the coding tools, after the AI most people have
// THE SHELF'S GRID FITS ITS OWN WIDTH, NOT THE WINDOW'S (the owner, 2026-11-03: "the cards are laid out really weird. fix it depending on the
// screen size"): as many ~240px columns as the shelf holds (three in setup's column, one on a phone), every row as tall as the tallest card
const SetupGrid = ({ children }) => (
  <Box data-tq-setup-grid="" sx={{ ...LAND, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gridAutoRows: "1fr", gap: 1.5 }}>{children}</Box>
);

// a shelf's cards in the grid: the first five and More where `more` names it, else all of them
function Cards({ cards, more = "" }) {
  const [all, setAll] = useState(false), folds = !!more && cards.length > FIRST + 1;
  return (<>
      <SetupGrid>{(all || !folds ? cards : cards.slice(0, FIRST)).map((c) => <ConnCard key={c.key} c={c} />)}
        {/* MORE IS A CARD'S WEIGHT (the owner, 2026-10-20: "More AI options does not stand out enough"): the same frame and logo slot as
            the cards beside it, in the same grid - it stood alone on a row of its own */}
        {!all && folds && <Box role="button" tabIndex={0} data-tq-shelf-more="" onClick={() => setAll(true)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setAll(true); } }}
              sx={{ bgcolor: "var(--tq-panel, #fbfaf7)", border: "1px solid var(--tq-border, #ddd6ca)", borderRadius: 2.5, p: 1.6, boxSizing: "border-box", cursor: "pointer",
                transition: "box-shadow .15s", "&:hover": { boxShadow: RISE },
                "&:focus-visible": { outline: "2px solid var(--tq-link, #55697a)", outlineOffset: 2 } }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Box sx={{ width: 30, height: 30, borderRadius: 2, bgcolor: "var(--tq-inset, #e9e3d8)", flexShrink: 0, display: "flex", alignItems: "center",
                  justifyContent: "center", color: "var(--tq-link, #55697a)", fontWeight: 600, fontSize: 12.5 }}>+{cards.length - FIRST}</Box>
                <Typography noWrap sx={{ color: INK, fontWeight: 600, fontSize: 13, flex: 1, minWidth: 0 }}>{more} options</Typography>
              </Box>
              <Typography sx={{ color: FAINT, fontSize: 11.5, lineHeight: 1.5, pt: 1, minHeight: "3em" }}>
                {`${cards.length - FIRST} more to choose from - open to see them all`}</Typography>
            </Box>}</SetupGrid>
      {all && folds && <Box><Button size="small" onClick={() => setAll(false)} sx={{ color: DIM, fontSize: 12.5 }}>Show fewer</Button></Box>}
  </>);
}

// `none`: what stands under the first cards for who has none of them
function Shelf({ cards, more, opened, detail, onAll, allLabel = "Show all", group = null, none = null }) {
  const one = opened && [...cards, ...(group?.cards || [])].find((c) => c.key === opened);
  if (one) return <OpenCard c={{ ...one, desc: (one.desc || "").replace(PICK_AGAIN, "") }} aside={onAll && <Button size="small" onClick={onAll} sx={{ color: DIM, fontSize: 12.5, mr: -0.75 }}>{allLabel}</Button>}>{detail}</OpenCard>;
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Cards cards={cards} more={group ? "" : more} />
      {none}
      {/* a group of its own: more room above its heading than below it */}
      {group?.cards.length > 0 && <>
        <Box sx={{ mt: 1.5 }}><Typography component="h3" sx={{ fontSize: 14, fontWeight: 600, color: INK, m: 0 }} data-tq-firstrun-group="">{group.label}</Typography>
          <Typography sx={{ fontSize: 13, color: DIM }}>{group.line}</Typography></Box>
        <Cards cards={group.cards} more={more} />
      </>}
    </Box>
  );
}

// NOBODY IS LEFT WITH NO CARD TO PRESS (2026-12-31): the way on for who has no AI yet, or cannot tell
const NoAi = () => (
  <Box data-tq-setup-no-ai="" sx={{ ...PRESSES, border: `1px solid ${BORDER}`, borderRadius: 2.5, bgcolor: PANEL, px: { xs: 1.75, sm: 2 }, py: 1.5, display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1.5 }}>
    <Box sx={{ flex: "1 1 320px", minWidth: 0 }}>
      <Typography sx={{ fontSize: 14, fontWeight: 600, color: INK }}>I don't have one, or I'm not sure</Typography>
      <Typography sx={{ fontSize: 13, color: DIM }}>Get a paid ChatGPT or Claude plan, then come back and pick its card. Either one works. At work, ask your IT person first which one you may use.</Typography>
    </Box>
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", "& .MuiButton-root.MuiButton-root": { minWidth: 120 } }}>
      <Button variant="outlined" href="https://chatgpt.com/pricing" target="_blank" rel="noreferrer">Get ChatGPT</Button>
      <Button variant="outlined" href="https://claude.com/pricing" target="_blank" rel="noreferrer">Get Claude</Button>
    </Box>
  </Box>
);

// `revisit`: opened from Set up Taskuary on an install that may be set up already - every question stays open, so the AI or
// the mailbox can be changed from the same cards
class SetupRecovery extends React.Component {
  state = { failed: false };
  componentDidCatch(error) { record(error); }
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <Box role="alert" sx={{ ...PRESSES, minHeight: "56vh", px: 2, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 2, textAlign: "center" }}>
      <StepHead title="Setup stopped working" line="What you connected so far is saved. Open setup again to carry on." />
      <Button variant="contained" disableElevation onClick={() => this.setState({ failed: false })}>Reopen setup</Button>
    </Box>;
  }
}

export default function FirstRun(props) {
  return <SetupRecovery><SetupFlow {...props} /></SetupRecovery>;
}

function SetupFlow({ onFinish, onChanged, revisit = false, hidden = false }) {
  const [st, setSt] = useState(null), [err, setErr] = useState("");
  const [loadErr, setLoadErr] = useState(""), [fails, setFails] = useState(0);   // the FIRST load failing: said, retried, Try again
  const [conns, setConns] = useState([]), [sources, setSources] = useState([]);
  const [busy, setBusy] = useState(""), [said, setSaid] = useState("");     // a pick in flight says so under its card
  const [open, setOpen] = useState(null);                                   // {id, simple}: a card's own setup, below its shelf
  // WHAT AN OPEN CARD SAYS WENT WRONG IS SAID AT THE HEAD OF THE PAGE, ONCE (2026-12-31: under the button, on the card and in the line, three places): `busy`, it is at work
  const [cardSays, setCardSays] = useState({ bad: "", busy: false }), [keyBad, setKeyBad] = useState(false);
  const onProblem = useCallback((bad = "", busy = false) => setCardSays((s) => (s.bad === bad && s.busy === busy ? s : { bad, busy })), []);
  useEffect(() => { if (!open) { onProblem(); setKeyBad(false); } }, [open, onProblem]);
  const [browse, setBrowse] = useState(false);                              // "Pick a different AI": every card again
  const [signing, setSigning] = useState(null);                             // {cid, flow, url}: ChatGPT's browser sign-in under way
  const [signFail, setSignFail] = useState(null);                           // {cid}: the last ChatGPT sign-in ENDED without signing in
  const [walk, setWalk] = useState({ name: "", at: "", link: "" });         // which step of its set-up a coding tool is on while it works (aiSteps)
  const [instFail, setInstFail] = useState(null);                           // {name, focus}: the last install of a coding tool failed
  // THE ONE LIT MOVE (Light, below): the row verb it is, as state so the row has it in the pass the shelf is drawn; and the words of
  // the canvas button it lit, read off that button so the line can only name what the screen shows
  const [rowLit, setRowLit] = useState(""), [shown, setShown] = useState({ label: "", off: false });
  const onShown = useCallback((x) => setShown((s) => (s.label === x.label && s.off === x.off ? s : x)), []), rootRef = useRef(null);
  // ONE STEP ON THE CANVAS (setupSteps.ORDER), Back and Next in the row, and A STEP THAT COMPLETES MOVES ON
  // (the owner, 2026-10-15: "always have next/back button if possible and move to next step once one is complete"). Going back to
  // change the AI used to leave no way forward but the rail.
  const [view, setView] = useState(null);
  // a step on the rail opens only once the steps before it are done (SetupSteps disables the rest): the last step pressed from Your
  // AI, then saved, put Setup complete over a day with no AI and no mail (the non-coder audit, 2026-10-17). go() lands every move -
  // Back, Next, a fix's link - on an open step (setupSteps.landOn), so the guard is not the rail's alone
  const stRef = useRef(null), heldShown = useRef("");
  const go = useCallback((v) => { setView(landOn(stRef.current, v)); setOpen(null); setBrowse(false); heldShown.current = ""; }, []);
  // ...and HIDDEN under a page opened during setup (W2, the 2026-10-21 UI audit), the step it was on comes back as it was left - a card
  // half filled in included: pressing that step on the rail only takes the page away (AssistantView), it does not start the step again
  const hiddenRef = useRef(hidden); hiddenRef.current = hidden;
  useEffect(() => {
    const on = (e) => {
      if (e.detail && e.detail === window.__tqSetupAsk) takeSetupAsk();          // ...a step asked from elsewhere (openSetup), landed on here
      if (hiddenRef.current && e.detail === window.__tqSetupShown) return;
      if (!stRef.current || reachable(stRef.current, e.detail)) go(e.detail);
    };
    window.addEventListener("tq-setup-go", on);
    return () => window.removeEventListener("tq-setup-go", on);
  }, [go]);
  // MORE CONNECTIONS IS THE CONNECTIONS PAGE (its sections, its cards, their own setup) - no AI picks from it for the owner (2026-11-20)
  const [pack, setPack] = useState(null);
  const [browseSt, setBrowseSt] = useState({});
  const prevSt = useRef(null);
  // THE SANDBOX STEP IS AT WORK UNTIL THE PAGE AFTER IT IS UP (2026-12-31): built, it lit a Next while that page was read, and took it away again. `owed`: it
  // was his to do on this visit, so done it is on its way out - unless the way out failed, which is said (err)
  const [building, setBuilding] = useState(false), owed = useRef(false);
  if (view !== "wall") owed.current = false; else if (st && !doneOf(st, "wall")) owed.current = true;
  const walling = building || (view === "wall" && owed.current && !err && doneOf(st, "wall"));
  useEffect(() => {
    if (!st) return;
    const was = prevSt.current; prevSt.current = st;
    if (view === null) { setView(landOn(st, takeSetupAsk() || openAt(st, revisit || st.dismissed))); return; }
    if (!was) return;
    // a working AI moves on to the email - a first one, or a new one picked on the way back; the mail coming in moves on to About
    const newAi = st.step !== "ai" && (was.step === "ai" || (was.brain?.name && st.brain?.name && was.brain.name !== st.brain.name));
    if (view === "ai" && newAi) go("mail");
    else if (view === "mail" && !doneOf(was, "mail") && doneOf(st, "mail")) go("about");
    else if (view === "wall" && !doneOf(was, "wall") && doneOf(st, "wall")) onward();
  }, [st]);   // eslint-disable-line react-hooks/exhaustive-deps
  const { openSetup, opening, pane, setPane, note } = useCliSetup();
  const was = useRef("");
  // FINISH IS THE OWNER'S PRESS, in the row under the canvas like every other move (the owner, 2026-10-15: "we should be able to
  // dismiss the walk through and then the morning digest screen will show up ... button should be on bottom like normal"): until
  // then the canvas stays setup, never a half-finished day. Walking into the tasks finishes it too.
  // ...and refused, with what to do, while there is no AI or no mail (409): a day with neither never fills
  const finishThen = (go) => async () => {
    try { await api.post("/api/setup/first-run/finish"); }
    catch (e) { if (e?.response?.status === 409) { setErr(errText(e)); return; } /* else the canvas still moves on; the flag is set next time */ }
    window.dispatchEvent(new Event("tq-setup-changed")); go?.();
  };
  // ...and SET UP LATER (the owner, 2026-11-08): an owner who only wants agents, no mailbox, puts setup away - Finish refuses them, the
  // existing dismiss does not. Setup stays a press away (the top bar's Setup)
  const later = async () => {
    try { await api.post("/api/setup/dismiss", { dismissed: true }); } catch (e) { setErr(errText(e)); return; }
    window.dispatchEvent(new Event("tq-setup-changed")); onFinish?.();
  };
  const wasReady = useRef(null);               // ...all of it done as setup opened: Setup complete is not news then
  // THE FIRST TASK AN AGENT WORKED ON, for the last page (firsttask.py): read before it is drawn, and again while it can still change; the one shown is kept
  const [first, setFirst] = useState();
  const readFirst = useCallback((shown) => (!stRef.current?.first_time ? Promise.resolve({ state: "none" })
    : api.get("/api/setup/first-run/task", { params: shown?.tid ? { tid: shown.tid } : {}, timeout: 3000 }).then(({ data }) => stillShown(shown, data), () => stillShown(shown, null))), []);
  const again = !!wasReady.current && !st?.first_time;
  useEffect(() => {
    if (view !== "done" || hidden || again || (first && !moving(first))) return undefined;
    let on = true;
    const id = setTimeout(() => readFirst(first).then((t) => on && setFirst(t)), first ? 2000 : 0);
    return () => { on = false; clearTimeout(id); };
  }, [view, hidden, again, first, readFirst]);
  // PAST THE LAST THING ASKED: Setup complete - or his day, with "Is this you?" still to answer: it waits under the top bar's Setup
  const onward = async (s = stRef.current) => {
    if (!s || requiredDone(s)) { setFirst(await readFirst()); return go("done"); }
    const at = frontierOf(s);
    if (at !== "about") return go(at);
    // ...by way of what an agent has done meanwhile, where one has
    const t = await readFirst();
    if (!worked(t)) return finishThen(onFinish)();
    setFirst(t); setOpen(null); setView("done");
  };
  // DEVELOPER MODE (the owner, 2026-11-02): off, every job goes to a general agent; on, a coding agent - and Connect GitHub joins the steps
  const [devBusy, setDevBusy] = useState(false);
  const setDev = async (on) => {
    setDevBusy(true); setErr("");
    try { await api.patch("/api/settings", { name: "developer_mode", value: on ? "1" : "0" }); window.dispatchEvent(new Event("tq-setup-changed")); }
    catch (e) { setErr(errText(e)); }
    await reload(); setDevBusy(false);
  };
  // THE AGENT SANDBOX (the owner, 2026-12-07: "Sandbox should be part of setup and nothing should work until setup no?"): its one press builds
  // the wall every agent runs in - on Windows behind the one admin prompt - and every start that waited for it goes (sandboxsetup.set_up)
  const held = !!busy || walling || !!st?.checking;                          // ...no other AI is picked meanwhile: the check after it would undo that pick
  const setUpWall = async () => {
    let up = false;
    setBuilding(true); setErr("");
    try {
      const { data } = await api.post("/api/cli/setup/wall", {}, { timeout: 180000 });
      up = !!data && !data.error;
      if (!up) setErr(`That didn't finish - ${data?.error || "no reply"}. Press Set up to try again.`);
    } catch (e) { setErr(errText(e)); }
    await reload(); setBuilding(false);
    return up;
  };
  const shutCard = () => { setOpen(null); reload(); };   // an opened card back to the list it was picked from: its own Back, and the row's
  const fix = st?.fix;
  const fixed = fix && (st.ais.find((a) => a.name === fix.name) || { name: fix.name, title: fix.title, installed: true });
  const nav = navMoves(st, view);
  const VERB = {
    // ...WITH A CARD OPEN, BACK IS THE LIST IT CAME FROM (the audit, 2026-11-15: Back on an opened source card went to step 1 - the AI - and
    // the sources she was choosing from were two presses away): the card's own way back (shutCard), then the step before
    back: { label: "Back", tone: "s", run: () => (open ? shutCard() : go(prevOf(view, st))), title: open ? "Back to the list" : "The step before" },
    next: { label: EXTRAS.includes(view) ? "Done" : "Next", tone: "p", run: () => (view === "wall" ? onward() : go(nextOf(view, st))), title: EXTRAS.includes(view) ? "Back to Setup complete" : "The next step" },
  };
  // THE ADVISOR LIGHTS THE REAL CONTROL (the owner, 2026-10-19): every setup step has one obvious move, and the control that IS that move is
  // tinted where it already stands - a shelf card, the open card's own Connect or Sign in, Setup complete's big button, or the row's Next.
  // Nothing adds a button or a row of its own, and the line names that control by the label the screen draws.
  // ...and the fix the line names is a button too (the Advisor audit, 2026-10-15): "Press Install" and "Press Change" named buttons
  // setup did not have - an AI to install, and a brain failing on the real mail, which only Back three times could reach. ON THE PAGE,
  // under the line that names it (2026-11-20). Install is in its card (cliDetail), as every other card's one move is
  const fixRow = !st ? [] : [
    // (on Setup complete its big button is Change AI itself - SetupDone)
    ...(view !== "ai" && view !== "done" && st.ai_error ? [{ id: "setup:change-ai", group: "decide", tone: "p", label: "Change AI",
      title: "Back to Your AI, to pick one that sorts what comes in", run: () => go("ai") }] : []),
  ];
  // ONE filled move, and only when the lit move is on the row (rowLit): a card or the open setup's button lit leaves the row outlined
  const toneOf = (id) => (id === rowLit ? "p" : "s");
  // IS THIS YOU? HAS ITS OWN TWO (FirstRunAbout), and SETUP COMPLETE its one big button on the canvas (SetupDone): only Back is in the row there
  // ...and BACK AND NEXT ARE THE WALK'S NAV PILL, in the bar's corner (the owner, 2026-11-03: "back, all ready, next in corner like in actual
  // app"): Back in its Back slot, Next in Next's
  const navShown = view === "about" ? [] : nav;
  // ...and NEXT WAITS FOR A STEP AT WORK (2026-11-20): pressed while the AI was being checked, it left a check still running behind it
  const running = held || !!signing;
  useVerbs("setup", [...navShown.map((m) => ({ id: `setup:${m.id}`, group: m.id === "back" ? "back" : "next",
    disabled: !!m.disabled || (m.id !== "back" && running), why: m.why || (m.id !== "back" && running ? "still checking - Next once it answers" : ""),
    ...VERB[m.id], tone: toneOf(`setup:${m.id}`) }))], !hidden && navShown.length > 0);
  // an error is about the step it happened on: it followed the owner to the next one (the Advisor audit, 2026-10-15)
  useEffect(() => { setErr(""); }, [view]);
  // THE RAIL MARKS WHAT IS ON THE CANVAS (SetupSteps), never the next step while he is back on an earlier one
  useEffect(() => {
    if (!view) return;
    window.__tqSetupShown = view;
    window.dispatchEvent(new CustomEvent("tq-setup-shown", { detail: view }));
  }, [view]);
  // A BACKGROUND READ NEVER CLEARS AN ERROR (the non-coder audit, 2026-10-17): the 3-5s poll wiped the Change AI road's error before
  // it could be read. `err` goes on a user's own press or a step change; the first load's failure is its own (loadErr).
  // ...the first one takes the answer the Assistant read a moment ago to open setup (firstRunState.js); every later one reads anew
  const firstRead = useRef(true), revision = useRef(0), verifying = useRef(false);
  const reload = useCallback(async () => {
    if (verifying.current) return null;
    const id = ++revision.current;
    const fresh = firstRead.current ? 3000 : 0; firstRead.current = false;
    try {
      const [f, c, s] = await Promise.all([readFirstRun(fresh, { timeout: 30_000 }).then((data) => ({ data })), api.get("/api/connectors", { timeout: 30_000 }), api.get("/api/sources", { timeout: 30_000 })]);
      if (id !== revision.current) return null;
      stRef.current = f.data;                    // ...here, not at the next drawing: a press that waits on this read moves on what it said
      wasReady.current ??= requiredDone(f.data);
      setSt(f.data); setConns(c.data.data || []); setSources(s.data.data || []); setLoadErr("");
      return f.data;
    } catch (e) { if (id !== revision.current) return null; setLoadErr(errText(e)); setFails((n) => n + 1); return null; }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  // ...and a first load that failed is tried again by itself - it said "Retrying…" and never did
  useEffect(() => {
    if (!loadErr || !fails) return undefined;
    const id = setTimeout(reload, 3000);
    return () => clearTimeout(id);
  }, [loadErr, fails, reload]);
  // while mail is being read, the sandbox is going up, a Microsoft sign-in may finish in another tab or a key is being tried on an AI card - read again
  useEffect(() => {
    if (busy || !st || (st.step === "done" && (!st.wall || !("walled" in st.wall) || st.wall.walled)) || (st.step === "ai" && !open && !st.checking)) return undefined;
    const id = setTimeout(reload, st.step === "reading" ? 3000 : 5000);
    return () => clearTimeout(id);
  }, [st, reload, open, busy]);
  // a step moved: the rail reloads and says what is next, and so does the top bar's chip (TaskHubPage listens) - it went stale
  // ...and his answers saved are a step too: keyed on the step alone, the chip still asked for them after (2026-10-16)
  useEffect(() => {
    const at = st && `${st.step}|${!!st.about_done}|${!!st.wall?.walled}`;
    if (!st || at === was.current) return;
    if (was.current) { onChanged?.(); window.dispatchEvent(new Event("tq-setup-changed")); setOpen(null); }
    was.current = at;
  }, [st, onChanged]);

  // A CLI CARD IS ONE CLICK: connect, test, make it the AI (firstrun.choose_cli) - or install it first when it is not here
  const verify = async (path, body) => {
    if (verifying.current) return;
    verifying.current = true;
    ++revision.current;
    try {
      const { data } = await api.post(path, body, { timeout: CHECK_MS });
      if (!data?.step) throw new Error("Setup returned an incomplete answer.");
      stRef.current = data;
      setSt(data);
      setLoadErr("");
      if (data.ok && data.step !== "ai") go("mail");
      else {
        prevSt.current = data;
        setErr(isNext(data.fix) ? "" : stop(data.why || data.fix?.why || "The AI check failed. Try again."));
      }
      publishFirstRun(data);
    } catch (e) {
      setErr(`${errText(e)} Pick it again to retry.`);
    } finally {
      verifying.current = false;
      setBusy(""); setSaid("");
    }
  };
  const pick = async (ai, at = "signin") => {
    setErr("");
    endSignin(); moveOn();                           // another AI picked: the ChatGPT sign-in waiting in a tab is not the move any more
    if (!ai.installed && ai.install && !ai.done) { install(ai); return; }
    setBusy(ai.name); setOpen(null); setBrowse(false);
    setWalk((w) => ({ link: "", ...(w.name === ai.name ? w : {}), name: ai.name, at }));
    setSaid(`${at === "signin" ? "Seeing whether you are signed in already. If you are, it" : "It"} sorts one made-up email, up to two minutes. There is nothing to press.`);
    return verify("/api/setup/first-run/ai", { name: ai.name });
  };
  // CHATGPT IS A BROWSER SIGN-IN, not a CLI in a terminal (the owner, 2026-10-15: "for chatgpt regular why are you opening a
  // terminal??? no need for that. it's a regular oauth setup"): its card's own sign-in (chatgptauth), then tested and made the AI
  // ONE SIGN-IN AT A TIME, ITS OWN TOKEN: Cancel (or leaving setup) drops it, and the loop checks after every wait - it kept polling
  // past Cancel, found no sign-in in progress, and put up a red "didn't finish" on the very road the card offers (2026-10-17)
  const signRef = useRef(null);
  useEffect(() => () => { signRef.current = null; }, []);
  // A SIGN-IN THAT ENDED IS OVER (the owner, 2026-10-20: the sign-in failed, the card and the Advisor still said "finish signing in",
  // and pressing ChatGPT again did nothing - "totally broken"): a poll the server answers with an error, a few that do not reach it, a
  // timeout, Cancel, "Pick a different AI" or another card all end it, and the card keeps the failure with ChatGPT pressable again
  const endSignin = (why = "") => {
    const cur = signRef.current;
    signRef.current = null;
    if (cur?.flow) api.post(`/api/connectors/${cur.cid}/chatgpt/cancel`, { flow: cur.flow }).catch(() => {});
    setSigning(null);
    if (why) { setSignFail({ cid: cur?.cid, focus: true }); setErr(why); }
  };
  // THE MAILBOX SETUP STILL WAITS ON (st.mail_error: a password refused, or an account signed in with no mail in it) opens by itself, once: why, and signing in
  // again, are on its card. Before the paint, so the shelf is never drawn first
  const heldBox = st?.step === "email" && st.mail_error ? conns.find((c) => MAIL_TYPES.includes(c.Type) && c.HasSecret) : null;
  useLayoutEffect(() => {
    if (!heldBox || open || (view || openAt(st, revisit || st.dismissed)) !== "mail" || heldShown.current === st.mail_error) return;
    heldShown.current = st.mail_error; setOpen({ id: heldBox.ConnectorId, simple: true });
  }, [st, heldBox, open, view]);   // eslint-disable-line react-hooks/exhaustive-deps
  const planSignin = async (c) => {
    endSignin();                                       // pressed again: the old attempt's listener goes, and this one starts afresh
    setErr(""); setOpen(null); setBrowse(false); setSignFail(null); setInstFail(null);
    const me = { cid: c.ConnectorId }; signRef.current = me;
    const gone = () => signRef.current !== me;
    // ...and read again: the server keeps the failure as setup's fix, so its card is the one that stands with it
    const failed = (why) => { if (!gone()) { endSignin(`The ChatGPT sign-in didn't finish: ${why}. Press ${btnLabel("try_again")}, or pick another AI.`); reload(); } };
    let flow;
    try { flow = (await api.post(`/api/connectors/${c.ConnectorId}/chatgpt/signin`)).data; }
    catch (e) { if (!gone()) { signRef.current = null; setSignFail({ cid: c.ConnectorId, focus: true }); setErr(`${errText(e)} Press ${btnLabel("try_again")}, or pick another AI.`); } return; }
    if (gone()) return;
    me.flow = flow.flow;
    setSigning({ cid: c.ConnectorId, flow: flow.flow, url: flow.url });
    window.open(flow.url, "_blank", "noopener");
    let lost = 0;
    for (const until = Date.now() + 10 * 60_000; Date.now() < until;) {
      await new Promise((r) => setTimeout(r, 2000));
      if (gone()) return;
      let d;
      try { d = (await api.post(`/api/connectors/${c.ConnectorId}/chatgpt/poll`, { flow: flow.flow })).data; lost = 0; }
      catch (e) {
        // the server answered, with an error: the attempt is over. Not reached at all: a blip, until it happens three times running
        if (e?.response) return failed(e.response.data?.detail || `Taskuary could not check it (${e.response.status})`);
        if (++lost >= 3) return failed("Taskuary could not reach itself to check it");
        continue;
      }
      if (gone()) return;
      if (d?.status === "pending") continue;
      if (d?.status !== "ok") return failed(d?.detail || "no reason given");
      signRef.current = null; setSigning(null);
      return planCheck(c.ConnectorId);
    }
    failed("it took longer than ten minutes");
  };
  const planCheck = async (cid) => {
    setErr(""); setBusy(`c${cid}`); setSaid("Checking ChatGPT works - it sorts one made-up email, up to two minutes. It is all right to wait; there is nothing to press.");
    return verify("/api/setup/first-run/connector", { cid });
  };
  const cancelSignin = () => { endSignin(); setErr(""); };
  const install = async (ai) => {
    // ...picked from every card (Pick a different AI): it stands alone while it installs, and with its failure after
    setErr(""); setBusy(ai.name); setOpen(null); setBrowse(false); setSaid("This takes about a minute. There is nothing to press.");
    setWalk({ name: ai.name, at: "install", link: ai.connects ? "todo" : "" });
    try {
      await api.post("/api/cli/install", { name: ai.install }, { timeout: 30000 });
      const until = Date.now() + INSTALL_MS;
      for (;;) {
        await new Promise((r) => setTimeout(r, 2500));
        const { data } = await api.get("/api/cli/install/state", { timeout: 15000 });
        if (data.phase === "installing" && data.detail) setSaid("This can take a few minutes. There is nothing to press.");
        if (data.step === "link") setWalk((w) => (w.at === "link" ? w : { ...w, at: "link", link: "todo" }));
        if (data.phase === "done") { setWalk((w) => ({ ...w, link: w.link && (data.linked ? "done" : "later") })); break; }
        if (data.phase === "failed") throw new Error(data.detail || "the installer stopped");
        if (Date.now() > until) throw new Error("the install is taking too long");
      }
      setBusy(""); await pick({ ...ai, installed: true, done: true });   // installed: test it right away - one click, the whole step
    // A FAILED INSTALL STANDS ALONE WITH ITS ERROR, as a ChatGPT sign-in that did not finish does (the setup sweep, 2026-10-28): the
    // whole shelf came back with the failure only in the line, and no card said which one it was
    } catch (e) { setBusy(""); setSaid(""); setInstFail({ name: ai.name, focus: true }); setErr(`${ai.title} didn't install: ${errText(e)} Press ${btnLabel("try_again")}, or pick another AI.`); }
  };

  // while setup loads the page says so, or what went wrong - and the failure is tried again, by itself or by Try again
  const loadLine = loadErr && `${loadErr} Trying again in a moment.`;
  if (!st) return <Box sx={{ p: 2, display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={16} />
    <Typography sx={{ color: DIM }}>{loadLine || "Getting set up…"}</Typography>
    {loadErr && <Button size="small" onClick={reload}>{btnLabel("try_again")}</Button>}</Box>;

  const byType = (types) => types.flatMap((t) => conns.filter((c) => c.Type === t));
  // plain: the same card, its state in a first-time owner's words (connCardOf) - the Connections page keeps its own
  // ...pressing another card is the person moving on: the failed sign-in keeps its words on its card, but no longer stands alone
  const moveOn = () => { setSignFail((f) => f && { ...f, focus: false }); setInstFail((f) => f && { ...f, focus: false }); };
  const card = (c, simple) => connCardOf(c, sources, () => { moveOn(); setOpen((o) => (o?.id === c.ConnectorId ? null : { id: c.ConnectorId, simple })); }, true);
  // the CLIs read as cards the catalogue would draw: the AI's name, its maker's logo, and its state in the same plain words
  // ...in words that say what to do: one that can't install here says what to pick instead, one installed needs its sign-in
  const noInstall = "Can't install on this computer - pick ChatGPT or a key instead";
  const noRun = "Doesn't run on this computer - pick ChatGPT or a key instead";
  const stateOf = (ai) => (busy === ai.name ? ["on", "Checking it works…"]
    : ai.runs === false ? ["off", noRun]
    : fix?.name === ai.name ? [isNext(fix) ? "off" : "failing", fix.fix === "signin" ? "Needs sign-in" : fix.fix === "install" ? "Not installed - press Install"
      : fix.fix === "wall" ? "One more step - press Set up" : fix.fix === "check" ? "On this computer - not checked yet"
      : fix.fix === "limit" ? "Used up for now" : ["update", "retry"].includes(fix.fix) ? "Signed in · not answering" : !ai.installed ? noInstall : "Not answering"]
    : instFail?.name === ai.name && !ai.installed ? ["failing", `Didn't install${PICK_AGAIN}`]
    : st.step !== "ai" && st.brain.name === ai.title ? ["on", "Your AI - it sorts what comes in"]
    // ...one whose test failed is not connected, and is not lit once another card is the pick (firstrun.FAILED; the UI audit, 2026-10-21)
    : ai.failed && ai.installed ? ["off", `Didn't pass the test${PICK_AGAIN}`]
    // connected on the Connections page, just not the one sorting the mail: it read "Not set up" (the owner, 2026-10-16)
    : ai.connected ? ["on", "Connected - pick it to make it your AI"]
    : ["off", ai.installed ? "On this computer - pick it to check it works" : ai.install ? "Taskuary installs it for you" : noInstall]);
  const cliCards = st.ais.map((ai) => {
    const [state, words] = stateOf(ai);
    return { key: `cli-${ai.name}`, here: ai.installed && ai.runs !== false, cannot: ai.runs === false || (!ai.installed && !ai.install), title: ai.title, channel: CLI_LOGO[ai.name] || "cli", go: held ? undefined : () => { setPane(null); pick(ai); },
      state, plain: true, desc: `${words} · ${ai.sub}` };
  });
  // ChatGPT: the plan, signed in through the browser (planSignin) - not the Codex CLI's terminal
  const plan = byType(["chatgpt"])[0], planKey = plan && `c${plan.ConnectorId}`;
  const planBusy = busy && busy === planKey;
  // THE AI IN USE BY ITS CONNECTION, never its name: "ChatGPT (your plan)" never matched the card titled ChatGPT, which said
  // "Not set up" under "Your AI is ChatGPT" and started a new sign-in when pressed (2026-10-17)
  const inUseCid = (c) => st.step !== "ai" && st.brain?.pick === `connector:${c.ConnectorId}`;
  const planOn = plan && inUseCid(plan) && fix?.key !== planKey;
  // a sign-in that ended without signing in - this one, or one the card remembers (its LastError, server.chatgpt_poll)
  const planFailed = !!plan && (signFail?.cid === plan.ConnectorId || (!!plan.LastError && !plan.HasSecret));
  const planCard = plan && { ...card(plan, true), title: "ChatGPT", channel: "openai", plain: true, pick: `connector:${plan.ConnectorId}`,
    state: signing || planBusy || planOn ? "on" : fix?.key === planKey || planFailed ? "failing" : "off",
    desc: `${signing ? "Signing in…" : planBusy ? "Checking it works…" : planFailed ? `Sign-in didn't finish${PICK_AGAIN}` : fix?.key === planKey ? "Signed in · not answering"
      : planOn ? "Your AI - it sorts what comes in" : ""} · sign in with your ChatGPT account`.replace(/^ · s/, "S"),
    // ...and pressable while a sign-in waits: pressing it again starts a fresh one - it did nothing, and the old one never ended
    go: held || planOn ? undefined : () => planSignin(plan) };
  // ...a card never set up says what it is, in one line of its own (aiShelf.AI_WHY) - "Not set up" on every one of them said nothing
  const keyed = (types) => byType(types).map((c) => {
    const k = card(c, true), why = AI_WHY[c.Type];
    return { ...k, desc: !why ? k.desc : k.status ? why[0].toUpperCase() + why.slice(1) : `${k.desc} · ${why}`, type: c.Type, pick: `connector:${c.ConnectorId}` };
  });
  // WHAT ONE SIGNS IN TO LEADS, WHAT TAKES A KEY COMES AFTER (aiShelf.signInOrder): the line named Claude while its card stood in the last row, under "If you use a
  // coding tool" (2026-12-31). An order, never a pick (the owner, 2026-10-20): with nothing connected no card is lit
  const first_ = signInOrder([...cliCards, ...(planCard ? [{ ...planCard, type: "chatgpt" }] : []), ...keyed(["hipaa_ai"])]), keys_ = keyed(KEY_SHELF);
  // the AI in use leads the shelf, even one that takes a key: the cards showed four others while the line named Azure OpenAI
  const inUse = st.step !== "ai" && st.brain?.name;
  const using = (c) => !!inUse && (c.pick ? inUseCid({ ConnectorId: Number(c.pick.slice(10)) }) : c.title === inUse);
  const ai = [...[...first_, ...keys_].filter(using), ...first_.filter((c) => !using(c))], keys = keys_.filter((c) => !using(c));
  const q = view || openAt(st, revisit || st.dismissed);
  // THE MAIN SOURCE: any card the catalogue marks as where work comes in - email first, then chat and task systems (firstrun.source_types)
  // ...a mailbox opens the simple form (one Connect that signs in, tests and reads); any other source opens its card's own setup, as
  // Connections shows it - the simple form's one Connect is the mail road (firstrun.connect_mail), and a chat or a tracker needs its
  // Test, its sources and its switch
  const mail = byType(orderSources(st.source_types || MAIL_TYPES, pack)).map((c) => card(c, MAIL_TYPES.includes(c.Type)))
    .map((c) => (heldBox && c.key === `c${heldBox.ConnectorId}` ? { ...c, state: "failing", desc: "Needs another sign-in" } : c));
  const conn = open && conns.find((c) => c.ConnectorId === open.id);
  const problem = conn && q === "mail" && (!heldBox || heldBox.ConnectorId === conn.ConnectorId) ? st.mail_error || "" : "";
  const detail = conn && (
    <Box sx={open.simple ? PRESSES : undefined}>
      <ChannelDetail key={conn.ConnectorId} conn={conn} sources={sources} reload={reload} simple={open.simple} embedded problem={problem} onProblem={onProblem} onStepFailed={setKeyBad}
        onBack={shutCard} onConnected={(data) => {
          if (!data?.ok || !data.step) return reload();
          ++revision.current;
          stRef.current = data;
          setSt(data);
          setLoadErr("");
          publishFirstRun(data);
          if (q === "ai" && data.step !== "ai") go("mail");
          else if (q === "mail" && doneOf(data, "mail")) go("about");
          return reload();
        }}
        onCreated={(id) => { setOpen({ id, simple: open.simple }); reload(); }} />
    </Box>
  );
  // the mail is sorted in the background: setup never waits on it, and says so (the owner, 2026-10-15: "it never says emails 45 are
  // processed, moving on or doing it in background as no need to wait") - and a mailbox read with nothing in it says that (st.empty)
  const sortingLine = st.step === "reading" ? (st.sorting ? ` What came in is being sorted in the background - ${plural(st.sorting, "item")} to go; no need to wait.`
    : st.empty ? " Connected. New messages are sorted as they arrive." : " What came in is being read in the background - no need to wait.") : "";
  // the brain failing on the real mail, said the same on every step - the server's own line only came with its "reading" step
  const aiErr = st.ai_error ? `${st.brain?.name || "Your AI"} isn't sorting what comes in - ${st.ai_error}.` : "";
  // THE PICKED CARD STANDS ALONE with its one next step under it (the owner, 2026-10-15: "i clicked chat gpt the other boxes should
  // go away, otherwise it looks like nothing happens ... you act something happens, show whats next step clearly. any error lead them
  // to fix"). Checking: say so. Needs sign-in: one button that runs the CLI's own login, and the check runs by itself when it ends.
  // the card JUST tried stands alone with its failure - a failure of an earlier pick (the server's fix) stood there instead, and the
  // ChatGPT card just pressed was nowhere on the screen (2026-10-20)
  const justFailed = signFail?.focus && plan && signFail.cid === plan.ConnectorId ? planKey : instFail?.focus ? `cli-${instFail.name}` : null;
  const focus = !open && focusOf({ ...st, step: q === "ai" ? "ai" : st.step }, planBusy ? "" : busy, browse,
    signing ? `c${signing.cid}` : planBusy ? busy : justFailed);
  const check = (at = "check") => (fix?.key ? planCheck(Number(fix.key.slice(1))) : fixed && pick(fixed, at));
  // the login ended: check it, and if it still fails the Sign in button is back rather than a pane that has exited
  // ...a CLI that ENDED keeps its pane: signed in, it ends too, so the check says which - and failed, its card says the sign-in stopped (CliLogin, pane.over)
  const ended = async (dead) => { setPane((p) => (dead && p ? { ...p, over: true } : null)); await check(); if (stRef.current?.step !== "ai") setPane(null); };
  // a fix belongs to its own card: another one standing alone (an install that failed) has its own Try again
  const its = focus && focus === (fix?.key || `cli-${fix?.name}`) ? fix.fix : "";
  const signin = q === "ai" && its === "signin" && fix.setup;
  // SIGNED IN AND STILL FAILING (firstrun: the CLI's own status said so): the sign-in is not the fix, so it is never offered -
  // a "Successfully logged in" was sent straight back to Sign in (the owner, 2026-10-15). What it said, and the moves that can fix it.
  const stuck = q === "ai" && ["update", "retry", "check", "limit"].includes(its);
  const said_ = fix?.detail && <Typography sx={{ fontSize: 12.5, color: DIM, fontFamily: "monospace", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
    What it said: {fix.detail}</Typography>;
  // THE SANDBOX IT RUNS IN IS NOT SET UP (firstrun._held): its one press here, where the AI is picked, and the check goes on by itself after
  const wallFix = q === "ai" && its === "wall";
  const cli = signin && { name: fix.name, setup: fix.setup, installed: true };
  const cliPane = !!cli && !!pane?.sid && pane.name === cli.setup, stopped = cliPane && !!pane.over;
  // a card standing alone with nothing else of its own to press (a sign-in or an install that failed) is tried again from here
  const alone = focus ? [...ai, ...keys].find((c) => c.key === focus && c.go) : null;
  // ...and one this computer cannot have at all is never tried again: its line said to pick another over a button that failed the same way (2026-12-30)
  const noWay = q === "ai" && !!fixed && focus === `cli-${fixed.name}` && (fixed.runs === false || (!fixed.installed && !fixed.install));
  const pickOther = () => { setOpen(null); setErr(""); if (signing) cancelSignin(); setBrowse(true); };
  // WHERE THE PICKED AI IS IN ITS SET-UP (aiSteps): what is at work, else the step the server named. Nothing to do about it here (Linux, no installer) has no steps
  const onCli = q === "ai" && !open && focus?.startsWith("cli-") ? st.ais.find((a) => `cli-${a.name}` === focus) : null, onPlan = q === "ai" && !open && !!plan && focus === planKey;
  const failedIn = instFail?.focus && onCli?.name === instFail.name;
  const stepAt = onCli ? (busy ? walk.at : walling ? "wall" : failedIn ? walk.at : ["install", "wall", "signin"].includes(its) ? its : its && "check")
    : onPlan ? (signing ? "signin" : planBusy ? "check" : signFail?.focus || planFailed ? "signin" : "check") : "";
  const working = !!busy || walling || !!signing || (cliPane && !stopped);
  const steps = aiSteps({ title: onCli?.title || "ChatGPT", at: stepAt, cli: !!onCli, bad: !working && (stopped || !!failedIn || (onPlan ? true : !isNext(fix) && its !== "limit")),
    link: walk.name === onCli?.name ? walk.link : "", walled: st.wall && "walled" in st.wall ? !!st.wall.walled : undefined });
  const words = (x) => (steps.length ? <Typography role="status" sx={{ color: DIM, fontSize: 14 }}>{x}</Typography> : <Working>{x}</Working>);
  const cliDetail = busy ? (
    words(said || "It sorts one made-up email, up to two minutes. There is nothing to press.")
  ) : signing ? (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
      {words("Finish signing in to ChatGPT in your browser. Taskuary carries on by itself when you're done.")}
      {/* a work ChatGPT can refuse other apps - OpenAI's own page says so in a code (3p_delegated_access_policy_denied, 2026-10-16) */}
      <Typography sx={{ fontSize: 13, color: DIM }}>Did ChatGPT say your company blocks this? Press Cancel and pick Codex.</Typography>
      <Box sx={{ display: "flex", gap: 1 }}>
        <Button variant="outlined" href={signing.url} target="_blank" rel="noreferrer">Open the sign-in page</Button>
        <Button size="small" sx={{ color: DIM }} onClick={cancelSignin}>Cancel</Button>
      </Box>
    </Box>
  ) : signin ? (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
      {!cliPane ? <>
        {/* the why is the line at the head of the page; under the card is only the thing to press */}
        <Button variant="contained" disableElevation disabled={!!opening}
          onClick={() => openSetup({ ...cli, login: true })}>{opening ? "Opening…" : `Sign in to ${fix.title}`}</Button>
        {/* ...a sign-in waits for the wall going on his folders (sandbox_win.stands): said, with how far it is */}
        {opening && st?.wall?.building && <Typography role="status" sx={{ fontSize: 13, color: DIM }}>It opens by itself in a moment
          - {st.wall.line}.</Typography>}
      </> : <CliLogin key={`${pane.sid}${stopped}`} pane={pane} onVerify={ended} onCancel={() => setPane(null)} restarting={!!opening} onRestart={() => { setErr(""); openSetup({ ...cli, login: true }); }} />}
      {note?.bad && <Typography sx={{ fontSize: 13, color: "var(--tq-danger, #9b2c2c)" }}>{note.text} - try again, or pick a different AI.</Typography>}
    </Box>
  ) : wallFix ? (
    <Box data-tq-setup-ai-wall="" sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
      {walling ? words(`If Windows asks for permission, choose Yes. ${fix.title} is checked right after.`)
        : <>{said_}<Button variant="contained" disableElevation onClick={async () => { if (await setUpWall()) check("signin"); }}>Set up</Button></>}
    </Box>
  ) : stuck ? (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
      {said_}
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        {fix.key && plan && fix.key === planKey && <Button variant="contained" disableElevation onClick={() => planSignin(plan)}>Sign in again</Button>}
        {fix.fix === "update" && fix.install && <Button variant="contained" disableElevation
          onClick={() => install({ ...fixed, install: fix.install })}>Update {fix.title}</Button>}
        <Button variant={fix.fix === "update" || fix.key ? "outlined" : "contained"} disableElevation onClick={() => check()}>{btnLabel("try_again")}</Button>
        {!["check", "limit"].includes(fix.fix) && <Button onClick={() => openBugReport({ message: `${fix.title} didn't answer the setup test
${fix.detail || ""}`, screen: "Setup",
          route: `first-run ${fix.name}` })}>{btnLabel("report_bug")}</Button>}
      </Box>
    </Box>
  ) : q === "ai" && its === "install" && fixed?.install ? (
    <Button variant="contained" disableElevation title="Installs it on this computer, then checks it works" onClick={() => install(fixed)}>Install {fixed.title}</Button>
  ) : noWay ? <Button variant="contained" disableElevation disabled={held} onClick={pickOther}>Pick a different AI</Button>
    : alone ? <Button variant="contained" disableElevation onClick={alone.go}>{btnLabel("try_again")}</Button> : null;
  // THE ONE LIT MOVE, in this order: the open setup's own button (a card's Connect, Sign in with Microsoft, Sign in to Claude, Update,
  // Try again - Light finds it) or Setup complete's; the row's fix (Install, Change AI); the step's card (setupSteps.cardOf); the row's
  // Next. Is this you? lights its own (FirstRunAbout).
  const opened = (open && conn) || (focus && cliDetail);
  const canvas = q === "done" || ((q === "ai" || q === "mail") && !!opened);
  // ...Pick a different AI pressed over a failing one: the owner asked for another, so the failing card is not the move, nor its fix the line
  const fixKey = fix && (fix.key || `cli-${fix.name}`);
  const shelfShown = q === "mail" ? mail.slice(0, FIRST) : q === "ai" ? [...ai, ...keys.slice(0, FIRST)].filter((c) => !browse || c.key !== fixKey) : [];
  const litCard = canvas || fixRow.length ? null : cardOf(st, q, shelfShown, !!busy || !!signing || !!open || !!focus);
  const ahead = nav.find((m) => !m.disabled && m.id === "next");
  // ...an open card with nothing to press on it is no move: on a step already done, that is Next
  const acts = canvas && (!!shown.label || !doneOf(st, q)), litId = acts || litCard || fixRow.length || ["about", "done"].includes(q) ? "" : ahead ? `setup:${ahead.id}` : "";
  if (litId !== rowLit) setRowLit(litId);
  // what detection PROVED is on this machine - the only CLI the line may name when nothing is lit, and then as one choice of many
  const found = st.ais.filter((a) => a.installed && a.runs !== false);
  // ...and THE LINE NAMES IT by the words the screen draws: the card's title, the button's own label, the row verb's
  // ...a pick in flight or a sign-in under way says so under its card (cliDetail), never a second time here
  let line = busy || signing || cardSays.busy ? "" : cardSays.bad || err || problem || (st.checking && "Checking your AI…") || {
    // ...a sign-in running says its own line: the last card's failure stood over it and read as if ChatGPT had failed (the UI audit, 2026-10-21)
    ai: (!browse && cliPane ? `Finish signing in to ${fix.title} in your browser.` : !browse && fix?.why) || (aiErr ? `${aiErr} Pick another AI - it is checked on a test email first.` : st.step === "ai" ? `${!litCard
      ? (found.length ? `${found.map((a) => a.title).join(" and ")} ${found.length > 1 ? "are" : "is"} already on this computer - pick ${found.length > 1 ? "the one you use" : "it if you use it"}, or any other` : "Pick the one you use or pay for")
      : litCard.state === "on" ? `${litCard.title} is connected here - pick ${litCard.title} to make it your AI`
      : litCard.state === "failing" ? `${litCard.title} didn't work last time - pick ${litCard.title} to try again, or pick another`
      : `Pick its card - ${litCard.title} if that is the one you pay for`}. It reads what comes in, so Taskuary checks it first.`
      : `Your AI is ${st.brain?.name || "set"} - it sorts what comes in and answers you in the chat. Pick another here to switch, or press ${VERB.next.label}.`),
    // a brain failing on the real mail is said on every step past the AI, with Change AI in the row - "no need to wait" over mail
    // that was not being sorted at all was the opposite of true (the Advisor audit, 2026-10-15)
    mail: aiErr ? `${aiErr} Change AI picks one that does.` : doneOf(st, "mail") ? `Your main source is connected.${sortingLine} Add another the same way, or press ${VERB.next.label}.`
      // a sign-in that failed: why, and what to do - not the question again under the card's own error (2026-10-16)
      // ...and once that card is shut (a reload), "its card": the lit one was the shelf's first, and named Outlook over an IMAP failure
      : st.mail_error ? `${st.mail_error} Open its card to fix it and press Connect again - or pick a different source.`
      : `Connect your email, chat or task system - ${!litCard ? "pick its card"
        : `email is the usual one: start with ${litCard.title} if that is yours`}.`,
    // ...Is this you?, Setup complete and Developer mode say their own on the page: here only a failing AI
    about: aiErr ? `${aiErr} Change AI picks one that does.` : "", done: "",
    other: aiErr ? `${aiErr} Change AI picks one that does.` : "Pick a section to connect another app - or later, any time, from Connections.",
    dev: aiErr ? `${aiErr} Change AI picks one that does.` : "",
    github: st.github ? "GitHub is connected - coding agents can work in your repositories."
      : "Connect GitHub if your code is there. It is optional: a coding agent also works without it, in a scratch folder.",
  }[q];
  const named = canvas ? shown.label : litCard ? litCard.title : [...fixRow, ...navShown.map((m) => ({ id: `setup:${m.id}`, ...VERB[m.id] }))].find((v) => v.id === litId)?.label;
  // ...one at work, or waiting on his browser, says so itself: the shelf's "pick its card" stood over it
  const wrong = !!(cardSays.bad || err || problem);
  if (canvas && open && !shown.label && !wrong && !doneOf(st, q)) line = cardSays.busy ? "" : `Connect ${conn.Name} below.`;
  // an open setup says what to do on it; any line that does not name the lit control yet ends by naming it
  // ...a card's full setup is read from its top: its lit button is below what the screen shows, so the line names no button there
  if (!busy && !cardSays.busy && !wrong && !fix && !aiErr && canvas && open && conn && shown.label)
    line = !open.simple ? `Connect ${conn.Name} below.` : shown.off ? `Fill in ${conn.Name} below, then press ${shown.label}.` : `Press ${shown.label} on ${conn.Name} below.`;
  else if (line && named && !line.includes(named) && !wrong && !(open && !open.simple))
    line = `${line} ${litCard ? `Pick ${named}.` : `Press ${named}.`}`;
  // ...a sign-in that stopped is that, never the check's three instructions in red (the owner's new machine, 2026-12-30)
  if (stopped && !browse && !busy) line = `The sign-in stopped before it finished. Press ${btnLabel("try_again")}.`;
  // A FAILURE IS SAID ON THE STEP THAT FAILED (the owner, 2026-12-31: "any failures will be on that step"), never over the list as well: the head says what is being set up
  const failedStep = !browse && steps.find((s) => s.state === "bad"), keyCard = q === "ai" && open?.simple && conn;
  const stepWhy = failedStep && line ? line : "";
  if (stepWhy) line = `Setting up ${onCli?.title || "ChatGPT"}. One step needs another try.`;
  else if (keyCard && keyBad) line = `Setting up ${conn.Name}. One step needs another try.`;
  // ONE WAY OUT, and only while there is something to put off (the owner, 2026-11-20: "Skip these questions" and "Set up later" stood
  // together while the email was being read): Is this you? has its own Do this later, and nothing is offered while a step runs
  const canLater = onFinish && !["done", "about"].includes(q) && !st.ready && !doneOf(st, q) && !held && !signing;
  const shelf = (k, cards, more, group = null) => q === k && (
    <Shelf cards={cards} more={more} opened={(open && `c${open.id}`) || (k === "ai" && focus) || null} group={group} none={k === "ai" && st.step === "ai" ? <NoAi /> : null}
      detail={<Box data-tq-setup-scope="" sx={open ? undefined : PRESSES}>{open ? detail : steps.length && k === "ai" ? <NumberedSteps rows={steps.map((s) => (s === failedStep ? { ...s, why: stepWhy } : s))} running={working}>{cliDetail}</NumberedSteps> : cliDetail}</Box>} allLabel={k === "ai" ? "Pick a different AI" : "Show all"}
      onAll={k !== "ai" ? (open ? shutCard : null) : held || noWay ? null : pickOther} />
  );
  const afterAbout = async () => onward(await reload());
  // ...left for his tasks: on to the sandbox where it is still to set up - no agent starts before it - else into his day
  const leaveAbout = async () => (nextOf("about", st) === "wall" ? go("wall") : onward());
  return (
    <Box ref={rootRef} data-tq-firstrun={st.step} sx={{ display: "flex", flexDirection: "column", gap: 2, maxWidth: "var(--tq-setup-w)", width: "100%", mx: "auto", boxSizing: "border-box" }}>
      <Light root={rootRef} card={litCard?.key || ""} canvas={canvas} still={!!open && !open.simple} onShown={onShown} />
      {(ASK[q] || line) && <StepHead title={ASK[q]} line={SAYS[q] || line} bad={!SAYS[q] && (wrong || !!aiErr || (stopped && !browse && !busy))} room={["ai", "mail", "wall", "dev"].includes(q)}>
        {SAYS[q] && line && <Typography role="alert" sx={{ fontSize: 14, color: "var(--tq-danger, #9b2c2c)" }}>{line}</Typography>}
        {fixRow.length > 0 && <Box sx={{ display: "flex", gap: 1 }}>{fixRow.map((v) => <Button key={v.id} variant="contained" disableElevation title={v.title}
          data-tq-setup-fix={v.id} onClick={v.run}>{v.label}</Button>)}</Box>}
      </StepHead>}
      {shelf("ai", ai, "More AI", { label: "If you have an API key", line: "A key is a long code from an AI company's website, paid for by use. If you don't have one, pick from the cards above.", cards: keys })}
      {q === "mail" && !open && <Box data-tq-setup-packs="" sx={{ display: "flex", flexDirection: "column", gap: 1, mb: 1 }}>
        <Typography variant="body2" sx={{ color: DIM }}>You can pick your kind of work, and what people in it usually connect comes first.</Typography>
        <Choices label="Your kind of work" options={packs.map((p) => [p, p.name])} value={pack} onChange={(p) => setPack(pack === p ? null : p)} />
        {pack && <Typography role="status" variant="body2" sx={{ color: INK }}>A first task you could give it: {pack.task}</Typography>}
      </Box>}
      {shelf("mail", mail, "More chat and task")}
      {q === "mail" && !open && <Box component="details" sx={{ color: DIM, fontSize: 13 }}>
        <summary style={{ cursor: "pointer" }}>What do I need to connect email?</summary>
        <Typography variant="body2" sx={{ my: 1 }}>For Outlook, your Microsoft sign-in, through Taskuary’s app or your company’s own. Your email goes to this computer and the AI you picked, never to us. For Gmail, an App Password from Google - its card has the steps. For any other mailbox, your address and password; your provider or IT person has the mail server’s name if Taskuary asks for it.</Typography>
        <a href="https://taskuary.com/docs/connections#mail" target="_blank" rel="noreferrer">Open mail setup instructions</a>
      </Box>}
      {q === "dev" && <Box data-tq-setup-dev=""><Panel>
        <FormControlLabel sx={{ ml: "-3px" }} control={<Switch checked={!!st.developer_mode} disabled={devBusy} onChange={(e) => setDev(e.target.checked)} />}
          label="Developer mode" />
      </Panel></Box>}
      {q === "wall" && <Box data-tq-setup-wall={st.wall?.walled ? "up" : ""}><Panel>
        {st.wall?.walled && !walling
          ? <Typography role="status" sx={{ fontSize: 14, color: INK }}>This is set up. Your AI can't reach your passwords.</Typography>
          : <>
            {walling ? <Working>Setting it up - if Windows asks for permission, choose Yes. It can take a few minutes.</Working>
              : <Typography sx={{ fontSize: 14, color: INK }}>{st.wall?.press && st.wall.line === "not set up yet" ? "If Windows asks for your permission, choose Yes." : `${(st.wall?.line || "checking this computer").replace(/^./, (x) => x.toUpperCase())}.${st.wall?.press ? " Then press Set up." : " There is nothing to press."}`}</Typography>}
            {/* ...only where there is something to press: one still going on his folders finishes by itself */}
            {(walling || st.wall?.press) && <Button variant="contained" disableElevation disabled={walling} onClick={setUpWall}>{walling ? "Setting up…" : "Set up"}</Button>}
          </>}
        {/* the rest of the app calls it by its own name (sandboxsetup.STEP): a chat line that sent him here says that one */}
        <Typography sx={{ fontSize: 12.5, color: FAINT }}>Elsewhere in Taskuary this step is called Agent sandbox.</Typography>
      </Panel></Box>}
      {shelf("github", byType(["github"]).map((c) => card(c, false)), "More")}
      {q === "about" && <FirstRunAbout onBack={() => go("mail")} onSource={() => go("mail")} onSaved={afterAbout} onLeave={leaveAbout} hidden={hidden} sources={st.sources || []} />}
      {/* the first time the required steps are done: confetti and the way into the day (the owner, 2026-10-16) - or, with the AI
          failing on the mail, that problem and Change AI as its one big button */}
      {q === "done" && <Box data-tq-setup-scope=""><SetupDone onDay={finishThen(onFinish)} again={again} task={first} complete={requiredDone(st)}
        onTask={(tid) => finishThen(() => { onFinish?.(); openAppLink(`#task=${tid}`); })()} more={!requiredDone(st) ? [] : [["other", "Connect more apps"], ["dev", st.developer_mode ? "Developer mode is on" : "I write code"],
        ...(st.developer_mode && !st.github ? [["github", "Connect GitHub"]] : [])]} onMore={go}
        aiError={aiErr} onChangeAi={() => go("ai")} /></Box>}
      {q === "other" && <CanvasBrowse area="connections" state={browseSt} onState={setBrowseSt} live onOpenCard={() => {}} />}
      {canLater && <Typography component="button" type="button" data-tq-setup-later="" onClick={later}
        sx={{ alignSelf: "flex-start", border: 0, bgcolor: "transparent", p: 0, font: "inherit", fontSize: 12.5, color: FAINT, cursor: "pointer",
          "&:hover": { textDecoration: "underline", color: DIM } }}>Set up later</Typography>}
    </Box>
  );
}

// First run, the walkthrough and the Agents page share the same interactive login.
// Installer terminals use CliPane directly and manage their own completion.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, Typography } from "@mui/material";
import TerminalIcon from "@mui/icons-material/Terminal";
import api from "./api";
import { lazyView } from "./lazyView.jsx";
const terminal = () => import("./TerminalView.jsx"), SessionPane = lazyView(terminal, (m) => m.SessionPane), ThemeHint = lazyView(terminal, (m) => m.ThemeHint);
import { canSetup, setupTitle, watchLogin } from "./cliSetup.js";
import { label } from "./buttons.js";
import { DIM } from "./theme.jsx";

export { canSetup, setupTitle };

export const useCliSetup = () => {
  const [opening, setOpening] = useState("");
  const [pane, setPane] = useState(null);              // { sid, taskId, name }
  const [note, setNote] = useState(null);              // { bad, text }
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const openSetup = useCallback(async (cli) => {
    const name = typeof cli === "string" ? cli : cli?.setup || "", login = !!cli?.login;    // login: its sign-in alone (clisetup.LOGIN)
    if (!name) { setNote({ bad: true, text: "Taskuary does not know how to set that one up" }); return null; }
    const put = (fn, v) => { if (alive.current) fn(v); };
    put(setOpening, name); put(setNote, null);
    try {
      const { data } = await api.post("/api/cli/setup", { name, login });
      put(setPane, { sid: data.sid, taskId: data.taskId, name });
      if (!login) put(setNote, { text: "Follow the setup instructions in the terminal below." });
      put(setOpening, ""); return data;
    } catch (e) {
      put(setNote, { bad: true, text: e?.response?.data?.detail || e?.message || "that did not work" });
      put(setOpening, ""); return null;
    }
  }, []);

  return { openSetup, opening, pane, setPane, note, setNote };
};

export const SetupButton = ({ cli, opening, onOpen, label = "Set it up", sx = {} }) => {
  if (!canSetup(cli)) return null;
  return (
    <Button size="small" variant="outlined" disabled={!!opening} onClick={() => onOpen({ ...cli, login: true })}
      startIcon={<TerminalIcon sx={{ fontSize: 14 }} />} title={setupTitle(cli)}
      sx={{ fontSize: 11.5, whiteSpace: "nowrap", ...sx }}>
      {opening === cli.setup ? "opening…" : label}
    </Button>
  );
};

// The terminal stays available for vendor prompts and one-time codes.
//
// The theme note rides WITH the pane: the CLI's own onboarding asks for its theme in here, and the
// two knobs that restyle the pane itself are deliberately faint. Explaining them anywhere else is
// explaining them to somebody who is not looking at them. (It was orphaned for three weeks when
// the Terminal tab that used to carry it was removed.)
// `hint` off where the pane is one sign-in and the knobs are not what anybody came for (the first run)
// ...and NOTHING OF OURS OVER IT (the owner, 2026-12-07: "don't make custom box.. just show a freaking command lines"): the CLI's own screen, his
// paste and keys going straight in (TerminalView: a pasted line is typed), its sign-in link opened in his browser by Taskuary (clisetup.Signin)
export const CliPane = ({ pane, height = "46vh", hint = true, onExit }) => (pane?.sid ? (<>
  <SessionPane sid={pane.sid} height={height} onExit={onExit} />
  {hint && <ThemeHint cli={pane.name} />}
</>) : null);



// Keep the CLI's own terminal for code entry and device authorization. No provider URL,
// code or terminal text is needed by the progress check.
// A CLI THAT ENDED WITHOUT SIGNING IN (the owner's new machine, 2026-12-30: "Follow the terminal instructions" stood over a crash): one that signed in ends too, so
// it is checked first; failed, the card says it stopped, with one press to start again (`onRestart`) and what the terminal said folded away. `pane.over`: the
// caller made that check itself (the first run's, which tests the AI)
export function CliLogin({ pane, onVerify, onVerified, onCancel, onRestart, restarting = false, height = "46vh" }) {
  const [state, setState] = useState({});
  const [closed, setClosed] = useState(false);
  const [generation, reconnect] = useState(0);
  const [message, setMessage] = useState("");
  const [canceling, setCanceling] = useState(false);
  const [checking, setChecking] = useState(false);
  const [stopped, setStopped] = useState(!!pane.over), [details, setDetails] = useState(false);
  const watcher = useRef(null), verify = useRef(null), dead = useRef(false);
  const live = useRef(true), checkingRef = useRef(false);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const path = `/api/cli/setup/${pane.sid}`;
  // First run already checks the selected AI. The other entry points only verify the
  // installed CLI and never adopt it as the default or save a connection implicitly.
  verify.current = async () => {
    if (checkingRef.current || !live.current) return;
    if (onVerify) return onVerify(dead.current);
    checkingRef.current = true;
    setChecking(true);
    setMessage("");
    try {
      const { data } = await api.post(`${path}/verify`, {}, { timeout: 75000 });
      if (!live.current) return;
      if (data.ok) onVerified();
      else if (dead.current) setStopped(true);
      else setMessage("It didn't answer the test. Finish signing in or choosing a model, then check again. If the terminal stopped, cancel and start again.");
    } catch {
      if (live.current && dead.current) setStopped(true);
      else if (live.current) setMessage("Taskuary couldn't check the sign-in. Try again or cancel and start a new sign-in.");
    } finally {
      checkingRef.current = false;
      if (live.current) setChecking(false);
    }
  };
  useEffect(() => {
    if (canceling || stopped) return;
    const w = watchLogin(async () => {
      try { const { data } = await api.get(`${path}/progress`, { timeout: 5000 }); dead.current = data.alive === false && !data.ready; return data; }
      catch (e) { if (e?.response?.status === 404) dead.current = true; throw e; }
    }, setState, () => verify.current());
    watcher.current = w;
    window.addEventListener("focus", w.poll);
    document.addEventListener("visibilitychange", w.poll);
    return () => {
      w.stop();
      window.removeEventListener("focus", w.poll);
      document.removeEventListener("visibilitychange", w.poll);
    };
  }, [path, canceling, stopped]);
  const cancel = async () => {
    watcher.current?.stop();
    setCanceling(true);
    try { await api.delete(`/api/terminals/${pane.sid}`, { timeout: 15000 }); }
    catch (e) {
      if (e?.response?.status !== 404) {
        setMessage("Could not close this sign-in. Try again.");
        setCanceling(false);
        return;
      }
    }
    onCancel();
  };
  const reopen = async () => {
    setMessage("");
    try { await api.post(`${path}/reopen`, {}, { timeout: 5000 }); }
    catch { setMessage("Could not reopen the browser. Use the link in the terminal or cancel and start again."); }
  };
  if (stopped) return <Box data-tq-signin-stopped="" sx={{ width: "100%", display: "flex", flexDirection: "column", gap: 1.5 }}>
    {!onVerify && <Typography role="status" sx={{ fontSize: 14 }}>The sign-in stopped before it finished.</Typography>}
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
      <Button variant="contained" disableElevation disabled={restarting} onClick={onRestart}>{restarting ? "Opening…" : label("try_again")}</Button>
      <Button size="small" sx={{ color: DIM }} aria-expanded={details} onClick={() => setDetails((v) => !v)}>{details ? "Hide details" : "Show details"}</Button>
    </Box>
    {details && <CliPane pane={pane} height="28vh" hint={false} />}
  </Box>;
  return <Box sx={{ width: "100%" }}>
    <Typography role="status" sx={{ fontSize: 13 }}>
      {canceling ? "Closing sign-in..." : checking ? "Checking that it answers..." : message || (state.lost ? "Reconnecting to Taskuary. You can still check your sign-in."
        : state.failed ? "The browser didn't open. Try again or use the link in the terminal."
        : closed ? "The terminal disconnected. Taskuary is still checking your sign-in."
        : "Follow the terminal instructions. If the browser says you're done and this screen stays open, choose Check sign-in.")}
    </Typography>
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", my: 1 }}>
      <Button size="small" variant="outlined" disabled={canceling || checking} onClick={() => { watcher.current?.stop(); verify.current(); }}>Check sign-in</Button>
      {state.link && <Button size="small" disabled={canceling} onClick={reopen}>Reopen browser</Button>}
      {closed && <Button size="small" disabled={canceling} onClick={() => { setClosed(false); reconnect(n => n + 1); }}>Reconnect terminal</Button>}
      <Button size="small" disabled={canceling || checking} onClick={cancel}>Cancel sign-in</Button>
    </Box>
    <CliPane key={generation} pane={pane} height={height} hint={false}
      onExit={() => { setClosed(true); watcher.current?.poll(); }} />
  </Box>;
}

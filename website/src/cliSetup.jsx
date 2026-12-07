// Setting a coding CLI up, shared by the setup wizard and the AI CLI agents page.
//
// The Install button ended on a CLI that had never been run, and the app's own answer to that was
// a sentence telling the owner to open a terminal. Taskuary has had an interactive pty all along:
// this opens the CLI in it, as an ordinary setup task, so the pane is on the Board and Done closes
// it the way it closes any other setup session.
//
// What opens is the CLI, plain. It has an onboarding of its own - recommended settings, then the
// sign-in - and it asks better than we could ask on its behalf. Nothing is typed for the owner,
// and nothing here reads what they type back.
import { label } from "./buttons.js";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, TextField, Typography } from "@mui/material";
import TerminalIcon from "@mui/icons-material/Terminal";
import api from "./api";
import { SessionPane, ThemeHint } from "./TerminalView.jsx";
import { canSetup, setupTitle, signinView } from "./cliSetup.js";
import { DIM } from "./theme.jsx";

export { canSetup, setupTitle };

export const useCliSetup = () => {
  const [opening, setOpening] = useState("");
  const [pane, setPane] = useState(null);              // { sid, taskId, name }
  const [note, setNote] = useState(null);              // { bad, text }
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  const openSetup = useCallback(async (cli) => {
    const name = typeof cli === "string" ? cli : cli?.setup || "", login = !!cli?.login;    // login: its sign-in alone (clisetup.LOGIN)
    if (!name) { setNote({ bad: true, text: "Taskuary does not know how to set that one up" }); return null; }
    const put = (fn, v) => { if (alive.current) fn(v); };
    put(setOpening, name); put(setNote, null);
    try {
      const { data } = await api.post("/api/cli/setup", { name, login });
      put(setPane, { sid: data.sid, taskId: data.taskId, name });
      // a second press reattaches: say so, or the owner waits for a pane that is already theirs
      put(setNote, { text: data.existing ? "that set-up is already open — it is the pane below"
                                         : "answer it in the pane below — it will ask for its settings, then the sign-in"
                                           + (data.connector ? ". Its agent connector is installing beside it, for a faster agent start" : "") });
      put(setOpening, ""); return data;
    } catch (e) {
      put(setNote, { bad: true, text: e?.response?.data?.detail || e?.message || "that did not work" });
      put(setOpening, ""); return null;
    }
  }, []);

  return { openSetup, opening, pane, setPane, note, setNote };
};

export const SetupButton = ({ cli, opening, onOpen, sx = {} }) => {
  if (!canSetup(cli)) return null;
  return (
    <Button size="small" variant="outlined" disabled={!!opening} onClick={() => onOpen(cli)}
      startIcon={<TerminalIcon sx={{ fontSize: 14 }} />} title={setupTitle(cli)}
      sx={{ fontSize: 11.5, whiteSpace: "nowrap", ...sx }}>
      {opening === cli.setup ? "opening…" : "Set it up"}
    </Button>
  );
};

// The pane itself, wherever the caller puts it. One session id - the Board is showing the same one.
//
// The theme note rides WITH the pane: the CLI's own onboarding asks for its theme in here, and the
// two knobs that restyle the pane itself are deliberately faint. Explaining them anywhere else is
// explaining them to somebody who is not looking at them. (It was orphaned for three weeks when
// the Terminal tab that used to carry it was removed.)
// `hint` off where the pane is one sign-in and the knobs are not what anybody came for (the first run)
// ...and its sign-in, on top, wherever a set-up pane is drawn (CliSignin: nothing until the CLI prints its link; an install pane has none)
export const CliPane = ({ pane, height = "46vh", hint = true, onExit, signin = true }) => (pane?.sid ? (<>
  {signin && <CliSignin pane={pane} shown />}
  <SessionPane sid={pane.sid} height={height} onExit={onExit} />
  {hint && <ThemeHint cli={pane.name} />}
</>) : null);

// THE SIGN-IN AS A STEP ON THE CARD, for every CLI (clisetup.Signin reads its output; signinView says it): the link is opened in his browser
// by Taskuary, a code it shows him stands big, a code it waits for has its box and Continue - typed into the CLI with Enter. The terminal is
// under Show details, mounted only when shown: a hidden pane fitted itself to nothing and squeezed the CLI to 15 columns.
// `shown`: the pane is already drawn under it (Connections' Set it up) - the strip says nothing until there is a link.
export const CliSignin = ({ pane, shown = false, onExit, onCheck }) => {
  const sid = pane?.sid, [st, setSt] = useState(null), [none, setNone] = useState(false);
  const [code, setCode] = useState(""), [sending, setSending] = useState(false), [err, setErr] = useState(""), [details, setDetails] = useState(false);
  const ended = useRef(false), askedRef = useRef(false);
  useEffect(() => {
    if (!sid) return undefined;
    let on = true; ended.current = false; setSt(null); setNone(false);
    const read = () => api.get(`/api/cli/setup/${sid}/signin`).then(({ data }) => on && setSt(data))
      .catch((e) => { if (e?.response?.status === 404 && on) { setNone(true); clearInterval(id); } });
    read(); const id = setInterval(read, 1500);
    return () => { on = false; clearInterval(id); };
  }, [sid]);
  // the login ended (signed in or not): once, whether or not its pane is on the screen
  useEffect(() => { if (st && !st.alive && !ended.current) { ended.current = true; onExit?.(); } }, [st, onExit]);
  const send = async () => {
    setSending(true); setErr("");
    try { setSt((await api.post(`/api/cli/setup/${sid}/code`, { code })).data); setCode(""); }
    catch (e) { setErr(e?.response?.data?.detail || e?.message || "that did not go through"); } finally { setSending(false); }
  };
  // ...and ITS BOX STAYS once asked, until his code is sent (the owner, 2026-12-07: "box is there but i can't type into it"): Claude redraws its
  // screen, the ask line left the last rows read now and then, and the box went and came back under his typing every 1.5 s
  const asked = !!st?.alive && (!!st?.asks || (askedRef.current && !st?.sent));
  askedRef.current = asked;
  if (!sid || none || (shown && !st?.url && !asked)) return null;   // ...its box whenever the CLI asks for a code, link seen or not
  const v = signinView(st && { ...st, asks: asked });
  return (
    <Box data-tq-signin="" sx={{ display: "flex", flexDirection: "column", gap: 1, alignItems: "flex-start", mb: shown ? 1 : 0, width: "100%" }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>{v.wait && <CircularProgress size={14} />}
        <Typography sx={{ fontSize: 14 }}>{v.line}</Typography></Box>
      {v.code && <Typography data-tq-signin-code="" sx={{ fontFamily: "monospace", fontSize: 30, fontWeight: 600, letterSpacing: 3, userSelect: "all" }}>
        {v.code}</Typography>}
      {v.ask && <Box component="form" onSubmit={(e) => { e.preventDefault(); if (code.trim()) send(); }} sx={{ display: "flex", gap: 1, width: "100%", maxWidth: 620 }}>
        <TextField size="small" autoFocus fullWidth label="Code from the sign-in page" value={code} onChange={(e) => setCode(e.target.value)}
          autoComplete="off" inputProps={{ spellCheck: false, "data-tq-signin-box": "" }} />
        <Button type="submit" variant="contained" disableElevation disabled={sending || !code.trim()}>{label("signin_code", sending ? "busy" : undefined)}</Button>
      </Box>}
      {err && <Typography sx={{ fontSize: 13, color: "var(--tq-danger, #9b2c2c)" }}>{err}</Typography>}
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        {st?.url && <Button variant="outlined" size="small" href={st.url} target="_blank" rel="noreferrer">{st.opened ? "Open the sign-in page again" : "Open the sign-in page"}</Button>}
        {onCheck && <Button size="small" onClick={onCheck}>Check now</Button>}
        {!shown && <Button size="small" sx={{ color: DIM }} onClick={() => setDetails((d) => !d)}>{details ? "Hide details" : "Show details"}</Button>}
      </Box>
      {!shown && details && <Box sx={{ width: "100%" }}><CliPane pane={pane} height="34vh" hint={false} signin={false} /></Box>}
    </Box>
  );
};

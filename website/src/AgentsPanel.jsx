// Connections own commands; every agent runs on whatever brain the AI defaults choose.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogContent, DialogTitle, TextField, Typography } from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import api from "./api";
import { noun, placeName } from "./words.js";
import { BORDER, DIM, ROLES, card, mono } from "./theme.jsx";
import { Crumb, TaskuaryMark } from "./ui.jsx";
import { UndoLine, removeNow } from "./Removed.jsx";
import { useCliInstall, InstallLine, UpdateLine, ConnectorLine, recipeOf } from "./cliInstall.jsx";
import { useCliSetup, SetupButton, CliPane, CliLogin } from "./cliSetup.jsx";
import { disconnectLine, toolUpdateLine } from "./cliCard.js";
import { openSetup } from "./setupSteps.js";
import { canSetup } from "./cliSetup.js";
import { cliSteps } from "./aiSteps.js";
import NumberedSteps from "./NumberedSteps.jsx";

const lines = (v) => String(v || "").split("\n").map((x) => x.trim()).filter(Boolean);
const failure = (e) => e?.response?.data?.detail || e?.message || "Could not save changes";
const BLANK_CONNECTION = { name: "", cmd: "", args: "", resumeArgs: "", timeout: 1500, modelArg: "" };

export const CliConnectionsPage = ({ onBack }) => {
  const [clis, setClis] = useState(null), [draft, setDraft] = useState(null);
  const [err, setErr] = useState(""), [saving, setSaving] = useState(false);
  const [tests, setTests] = useState({});
  // DISCONNECT IS AT ONCE (the owner, 2026-10-21: no "are you sure"): "Disconnected <it> - Undo" over the cards puts it back, and the
  // agent rows on it with it. One left on it is never moved to another CLI (2026-10-06) - it has none until one is picked.
  const disconnect = async (cli) => {
    setErr("");
    try { await removeNow(() => api.delete(`/api/cli/connections/${encodeURIComponent(cli.name)}?detach=1`), "cli", cli.label || cli.name, "Disconnected"); sayNewest(null); await load(); }
    catch (e) { setErr(failure(e)); }
  };
  const { install, update, connector, busy, note, noteFor, pane: installPane, setPane: setInstallPane } = useCliInstall({ terminal: true });
  // ...and Connect's own look for a newer version first, in the background: its line is that step's (cliSteps `update`)
  const { newest, busy: looking, note: newestNote, noteFor: newestFor, setNote: sayNewest } = useCliInstall();
  const updateOf = (cli) => !newestNote || !newestFor || newestFor !== recipeOf(cli) ? null
    : { state: looking ? "now" : newestNote.bad ? "bad" : newestNote.kept ? "kept" : "done", text: newestNote.text };
  // ...an install's progress and result said on the card it was pressed on (the owner, 2026-12-01: "you go to card to try to reinstall")
  const onCard = (cli) => !!note && !!noteFor && noteFor === recipeOf(cli);
  const installerRef = useRef(null);
  useEffect(() => { if (installPane) installerRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }, [installPane]);
  const { openSetup, opening, pane, setPane, note: setupNote, setNote: setSetupNote } = useCliSetup();
  // THE WALL AROUND THE AGENTS, one line (sandboxsetup.card; docs/plans/agent-sandbox.md): why it is not up yet, walled in once it is - and
  // which MCP servers of his may not work. Its Set up is Setup's Agent sandbox step (the owner, 2026-12-07: "Sandbox should be part of setup")
  const [wall, setWall] = useState(null);
  useEffect(() => { api.get("/api/cli/wall").then(({ data }) => setWall(data)).catch(() => {}); }, []);
  const load = useCallback(async () => {
    try { const { data } = await api.get("/api/cli/connections"); setClis(data.data || []); setErr(""); }
    catch (e) { setErr(e?.response?.status === 404 ? "Restart Taskuary to load the updated CLI connections configuration." : failure(e)); }
  }, []);
  // ONE AI SIGNING IN HAS THE PAGE (the owner, 2026-12-07: "it should hide the other boxes while setting up this one so you can see the terminal
  // open up"): its pane opens inside its own card and the other cards fold away until it ends - never a pane drawn below a grid he must scroll past
  const ofPane = (cli) => !!pane && (cli.setup || cli.name) === pane.name;
  const doneSetup = useCallback(() => { setPane(null); load(); }, [setPane, load]);
  useEffect(() => { load(); }, [load]);
  // ...and the optional tools the agents drive (agent-browser, agent-desktop): a line only when one is behind npm's latest (clis.tools)
  const [behind, setBehind] = useState(null);
  useEffect(() => { api.get("/api/cli/detect").then(({ data }) => setBehind((data.tools || []).map(toolUpdateLine).filter(Boolean))).catch(() => {}); }, []);
  // a connector installing beside a Set it up (acpadapter.start), or npm's list still being read (acpadapter.installed), is read again until it
  // lands - its line says it meanwhile
  useEffect(() => {
    if (!(clis || []).some((c) => ["installing", "checking"].includes(c.connector?.status))) return undefined;
    const t = setTimeout(load, 3000); return () => clearTimeout(t);
  }, [clis, load]);
  // CONNECT, in one press: the CLI's own known command saved as its connection. A card only ever becomes connected through this
  // (or Edit command → Save) - an installed CLI is found, never connected for you (the owner, 2026-10-07)
  const [connecting, setConnecting] = useState("");
  const connect = async (cli) => {
    setConnecting(cli.name); setErr("");
    try {
      const c = cli.config || {};
      await newest(cli);                                  // whatever it says, the connection goes on with the version there is
      const { data } = await api.put(`/api/cli/connections/${encodeURIComponent(cli.name)}`, {
        cmd: c.cmd, args: c.args || [], resume_args: c.resume_args || [], timeout: c.timeout || 1500, ...(c.model_arg ? { model_arg: c.model_arg } : {}) });
      await load();
      if (data?.signin) await openSetup({ ...cli, login: true });
    } catch (e) { setErr(failure(e)); } finally { setConnecting(""); }
  };
  const edit = (cli) => {
    const c = cli.config;
    setDraft({ name: cli.name, existing: true, cmd: c.cmd || "", args: (c.args || []).join("\n"),
      resumeArgs: (c.resume_args || (c.resume ? [c.resume] : [])).join("\n"), timeout: c.timeout || 1500, modelArg: c.model_arg || "" });
  };
  const save = async () => {
    setSaving(true); setErr("");
    try {
      await api.put(`/api/cli/connections/${encodeURIComponent(draft.name.trim())}`, {
        cmd: draft.cmd.trim(), args: lines(draft.args), resume_args: lines(draft.resumeArgs),
        timeout: Number(draft.timeout), ...(draft.modelArg.trim() ? { model_arg: draft.modelArg.trim() } : {}),
      });
      setDraft(null); await load();
    } catch (e) { setErr(failure(e)); } finally { setSaving(false); }
  };
  const runTest = async (name) => {
    setTests((t) => ({ ...t, [name]: { busy: true } }));
    try {
      const { data } = await api.post(`/api/cli/connections/${encodeURIComponent(name)}/test`);
      setTests((t) => ({ ...t, [name]: data }));
      // The first CLI that proves it works becomes the triage brain, because otherwise the setup
      // checklist's "Set up an AI" row sends you here and nothing you can do on this page ticks it.
      // Only when nothing is chosen yet - a brain the owner picked is never stomped by a test run.
      // First writer wins, decided server-side (not a compare-and-set - two tests landing together
      // can race, and either winner is a working brain). `name` is a CONNECTION. Nothing here reads the answer on purpose: the alert below reports the TEST, and saying
      // "adopted" for a false reply is exactly how the row it exists to tick stayed grey.
      if (data.ok) await api.post('/api/setup/adopt-brain', { cli: name }).catch(() => {});
    } catch (e) { setTests((t) => ({ ...t, [name]: { ok: false, error: failure(e) } })); }
  };
  // THE STEPS OF ONE CARD (the owner, 2026-12-31: "the ai cards should be teh same things. All the stesp required to make the ai work should be in steps. any failures will be on
  // that step"): install, connect, sign in, check - each with its own button under it, and gone once it works
  const testBtn = (cli, again) => <Button size="small" variant={again ? "outlined" : "text"} disabled={tests[cli.name]?.busy} onClick={() => runTest(cli.name)}>{tests[cli.name]?.busy ? "Testing..." : "Test"}</Button>;
  const signBtn = (cli) => <SetupButton cli={cli} opening={opening} label={cli.configured && cli.account ? "Change account" : undefined} onOpen={async (c) => { if ((await openSetup(c))?.connector) await load(); }} />;
  const stepsOf = (cli) => {
    const rows = cliSteps({ cli, test: tests[cli.name], why: onCard(cli) && note.bad ? note.text : "", signs: canSetup({ ...cli, installed: true }), signing: ofPane(cli), update: updateOf(cli) });
    if (!rows) return null;
    const said = (r) => <Typography data-tq-update-said="" role="status" variant="body2" sx={{ color: DIM, overflowWrap: "anywhere" }}>{r.said}</Typography>;
    const body = { install: () => <InstallLine cli={cli} busy={busy} onInstall={async () => { if (await install(cli)) await load(); }} />, signin: () => signBtn(cli), check: () => testBtn(cli, true),
      connect: () => <Button size="small" variant="outlined" disabled={!!connecting} onClick={() => connect(cli)}>{connecting === cli.name ? "Connecting…" : "Connect"}</Button> };
    // ...a check that failed keeps the way to sign in lit beside it, and one signed in elsewhere can be checked at once
    const lit = (r) => r.state === "now" || r.state === "bad" || cli.configured && !tests[cli.name]?.ok && ["signin", "check"].includes(r.key);
    return <NumberedSteps running={!!busy && busy === recipeOf(cli) || connecting === cli.name || !!tests[cli.name]?.busy || ofPane(cli)} rows={rows.map((r) => r.key === "update" ? { ...r, running: r.state === "now", body: r.said ? said(r) : null } : ({ ...r, body: lit(r) && !ofPane(cli) ? <Box>{body[r.key]()}</Box> : null }))} />;
  };
  return <Box sx={{ maxWidth: 980, mx: "auto" }}>
    <Crumb section={placeName("connections")} title={noun("cli_agents")} onBack={onBack} />
    <Box sx={{ display: "flex", gap: 2, alignItems: "center", mb: 1 }}>
      <Typography variant="body2" sx={{ color: DIM, flex: 1 }}>Configure each CLI once. Its command and arguments are shared by every agent that runs on it.</Typography>
      <Button variant="contained" startIcon={<AddIcon />} onClick={() => setDraft({ ...BLANK_CONNECTION })}>Add CLI connection</Button>
    </Box>
    {wall && <Box data-tq-wall="" sx={{ display: "flex", gap: 1, alignItems: "center", mb: 1 }}>
      <Typography variant="body2" sx={{ color: DIM, flex: 1 }}>{wall.line}</Typography>
      {wall.press && <Button size="small" variant="outlined" onClick={() => openSetup("wall")}>{wall.press}</Button>}
    </Box>}
    {err && !draft && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
    <UndoLine kinds={["cli"]} onRestored={load} />
    {!clis && !err && <CircularProgress size={22} />}
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: pane ? "minmax(0, 1fr)" : "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
      {(clis || []).filter((cli) => !pane || ofPane(cli)).map((cli) => { const steps = stepsOf(cli); return <Box key={cli.name} data-connection={cli.name} sx={{ ...card, p: 2 }}>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", mb: 1 }}>
          <TaskuaryMark size={19} /><Typography sx={{ fontWeight: 600, flex: 1 }}>{cli.label}</Typography>
          <Chip size="small" label={cli.installed ? "Installed" : cli.installable ? "Not installed" : "Cannot install here"}
            icon={cli.installed ? <CheckCircleOutlineIcon /> : undefined}
            sx={cli.installed ? { bgcolor: ROLES.done.tint, color: ROLES.done.ink, border: `1px solid ${ROLES.done.bd}`,
              fontWeight: 600, "& .MuiChip-icon": { color: "inherit" } } : undefined} />
          {/* CONNECTED OR NOT, said on every card. A CLI that is only installed carried the same command line and buttons as a
              connected one, so a disconnected Qwen read as "it came back" and Gemini as "set up without asking" (the owner,
              2026-10-07: "it should not be installed automatically unless you say detect it") */}
          <Chip size="small" label={cli.configured ? "Connected" : "Not connected"}
            sx={cli.configured ? { bgcolor: "var(--tq-inset, #e6ebef)", color: "var(--tq-link, #41525f)", fontWeight: 600 } : { bgcolor: "transparent", color: DIM, border: `1px dashed ${BORDER}` }} />
        </Box>
        {cli.description && <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>{cli.description}</Typography>}
        {cli.configured
          ? <Typography sx={{ ...mono, fontSize: 12, overflowWrap: "anywhere", mb: 1 }}>{cli.config.cmd} {(cli.config.args || []).join(" ")}</Typography>
          : <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>{cli.installed ? "On this computer. Taskuary does not use it until you connect it." : "Taskuary does not use it."}</Typography>}
        {cli.configured && cli.account && <Typography data-tq-cli-account="" variant="body2" sx={{ mb: 1, overflowWrap: "anywhere" }}>Signed in as <b>{cli.account}</b></Typography>}
        {steps}
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", mt: steps ? 1.5 : 0 }}>
          {cli.configured && <Button size="small" onClick={() => edit(cli)}>Edit command</Button>}
          {cli.configured && !steps && testBtn(cli)}
          {cli.installed && !steps && signBtn(cli)}
          {cli.installed && <UpdateLine cli={cli} busy={busy} onUpdate={async () => { if (await update(cli)) await load(); }} />}
          {cli.configured && <Button size="small" color="error" onClick={() => disconnect(cli)}>Disconnect</Button>}
        </Box>
        {disconnectLine(cli) && <Typography data-tq-disconnect-line="" variant="caption" sx={{ color: DIM, display: "block", mt: 0.5 }}>{disconnectLine(cli)}</Typography>}
        <ConnectorLine cli={cli} busy={busy} onInstall={async () => { if (await connector(cli)) await load(); }} />
        {onCard(cli) && !(steps && note.bad) && <Alert data-tq-install-note="" severity={note.bad ? "error" : "success"} sx={{ mt: 1 }}>{note.text}</Alert>}
        {tests[cli.name]?.ok && <Alert severity="success" sx={{ mt: 1 }}>{tests[cli.name].result || "Connection works"}</Alert>}
        {ofPane(cli) && <Box data-tq-setup-pane="" sx={{ mt: 2 }}>
          <CliLogin key={pane.sid} pane={pane} onCancel={doneSetup} restarting={!!opening} onRestart={() => openSetup({ ...cli, login: true })}
            onVerified={() => { setSetupNote({ text: `${pane.name} answered the test.` }); sayNewest(null); doneSetup(); }} />
          <Button size="small" sx={{ mt: 1 }} onClick={doneSetup}>Back to all AI apps</Button>
        </Box>}
      </Box>; })}
    </Box>
    {(behind || []).map((l) => <Typography key={l} variant="caption" data-tool-update="" sx={{ color: DIM, display: "block", mt: 1.5 }}>{l}</Typography>)}
    {[(clis || []).some(onCard) ? null : note, setupNote].filter(Boolean).map((message, i) => <Alert key={i} severity={message.bad ? "error" : "success"} sx={{ mt: 2 }}>{message.text}</Alert>)}
    {installPane && <Box ref={installerRef} sx={{ mt: 2, ...card, p: 2 }}>
      <Box sx={{ display: "flex", alignItems: "center", mb: 1 }}>
        <Typography sx={{ flex: 1, fontWeight: 600 }}>{installPane.verb === "connector" ? "Agent connector for" : installPane.verb === "update" ? "Update" : "Install"} {installPane.name} — terminal</Typography>
        <Button size="small" onClick={async () => {
          try { await api.post(`/api/terminals/${encodeURIComponent(installPane.sid)}/wrap`, { task_id: installPane.taskId, close: true }); setInstallPane(null); await load(); }
          catch (e) { setErr(failure(e)); }
        }}>Close terminal</Button>
      </Box>
      <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>Watch the commands and answer installer prompts here. Closing the terminal stops any command still running.</Typography>
      <CliPane pane={installPane} />
    </Box>}
    {draft && <Dialog open fullWidth maxWidth="sm" onClose={() => !saving && setDraft(null)}>
      <DialogTitle>{draft.existing ? `CLI connection: ${draft.name}` : "Add CLI connection"}</DialogTitle>
      <DialogContent><Box sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
        {err && <Alert severity="error">{err}</Alert>}
        <TextField autoFocus label="Connection name" disabled={draft.existing} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
        <TextField label="Command" value={draft.cmd} onChange={(e) => setDraft({ ...draft, cmd: e.target.value })} />
        <TextField label="Arguments (one per line)" multiline minRows={3} value={draft.args} onChange={(e) => setDraft({ ...draft, args: e.target.value })} />
        <TextField label="Resume arguments (one per line)" multiline value={draft.resumeArgs}
          helperText="How this CLI reopens a saved conversation. Write {id} where the session id goes — needed when the flag takes it joined, like --resume={id}. Without it the id is added as the next argument."
          onChange={(e) => setDraft({ ...draft, resumeArgs: e.target.value })} />
        <TextField label="Timeout (seconds)" type="number" value={draft.timeout} onChange={(e) => setDraft({ ...draft, timeout: e.target.value })} />
        <TextField label="Model flag (optional)" helperText="Leave blank to use this CLI's standard model flag." value={draft.modelArg} onChange={(e) => setDraft({ ...draft, modelArg: e.target.value })} />
        <Typography variant="caption" sx={{ color: DIM }}>Changes apply to every agent using this connection on its next run.</Typography>
        <Box><Button variant="contained" disabled={saving || !draft.name.trim() || !draft.cmd.trim() || !(Number(draft.timeout) > 0)} onClick={save}>Save</Button><Button onClick={() => setDraft(null)}>Cancel</Button></Box>
      </Box></DialogContent>
    </Dialog>}
  </Box>;
};


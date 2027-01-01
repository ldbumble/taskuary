// WHICH AI, IN THE BOX HE TYPES IN, BESIDE THE MIC (the owner, 2027-01-01: "model choice should be on the bottom in the prompt box next to the mic
// no? The same across every single prompt box"): one pill (OneBox `extra`) naming the AI, its menu every AI ready here and each of its models
// (brainOptions.switchChoices), the current one ticked. A pick is handed to `onPick({pick, model, label})`: in a box that starts an agent it rides
// the start (useStartAi); in a task's chat his next prompt goes to it, the agent at work finishing on its own AI (server._keep_for_next).
import React, { useRef, useState } from "react";
import { Box, Button, CircularProgress, Menu, MenuItem, Tooltip } from "@mui/material";
import CheckIcon from "@mui/icons-material/Check";
import SwapHorizIcon from "@mui/icons-material/SwapHoriz";
import { BORDER, FAINT, INK } from "./theme.jsx";
import api from "./api.js";
import { cardsOf, confirmProviderSwitch, switchChoices } from "./brainOptions.js";
import { useCardModels } from "./ModelPick.jsx";
import { useAgents } from "./ui.jsx";

const PILL = { fontSize: 11.5, fontWeight: 600, height: 26, minHeight: 26, py: 0, px: 1.25, borderRadius: 13, textTransform: "none", letterSpacing: 0,
  bgcolor: "var(--tq-panel, #f4f1ec)", color: INK, borderColor: BORDER, whiteSpace: "nowrap", maxWidth: 220, flexShrink: 1, minWidth: 0,
  "& .MuiButton-startIcon": { mr: 0.5 }, "&:hover": { borderColor: "var(--tq-border, #d8cfbe)", bgcolor: "var(--tq-panel, #f4f1ec)" } };

// `ask`: what switchChoices reads - the AIs, the one at work - with each AI card's own models read here (ModelPick.useCardModels)
// `off`: the AI at work stands in for one that is off (brainroute.stands_in) - "Running on Claude Code - HIPAA AI is off", said first
// `title`: what the pill is for where it is not a task's hand-over (New's box: the AI the job starts on)
// `opener`: a ref given the press that opens this menu - a failed line's "Use another AI" opens this one picker, never one of its own
export default function SwitchAi({ ask = {}, off = "", busy = false, onPick, title: what = "", opener = null }) {
  const [at, setAt] = useState(null), [open, setOpen] = useState({}), pill = useRef(null);
  if (opener) opener.current = () => { if (pill.current) setAt(pill.current); };
  const live = useCardModels(cardsOf(ask));
  const { rows, said, why } = switchChoices({ ...ask, live });
  const title = why || (ask.later && said ? `Your next prompt goes to ${said}` : "") || what || (off ? `${off} - hand this task to another AI` : said ? `Working on ${said} - hand this task to another AI` : "Hand this task to an AI");
  return <>
    <Tooltip title={title}><span style={{ display: "inline-flex", minWidth: 0, flexShrink: 1 }}>
      <Button ref={pill} size="small" variant="outlined" sx={PILL} data-tq-switch-ai="" disabled={!!why || busy} aria-haspopup="menu" aria-label={title}
        startIcon={busy ? <CircularProgress size={11} /> : <SwapHorizIcon sx={{ fontSize: 14, color: "var(--tq-link, #55697a)" }} />}
        onClick={(e) => setAt(e.currentTarget)}>
        <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis" }}>{busy ? "Handing over…" : said ? `${ask.later ? "Next: " : ""}${said}` : "Choose AI"}</Box>
      </Button></span></Tooltip>
    <Menu anchorEl={at} open={!!at} onClose={() => { setAt(null); setOpen({}); }} slotProps={{ paper: { sx: { maxHeight: "60vh" } } }}>
      {rows.filter((r) => !r.more || open[r.pick]).map((r) => [<MenuItem key={`${r.pick}/${r.model}`} data-tq-switch-option={`${r.pick}/${r.model}`} selected={r.now} disabled={r.now}
        onClick={() => { setAt(null); onPick?.({ pick: r.pick, model: r.model, label: r.model ? `${r.ai} (${r.model})` : r.label }); }}
        sx={{ fontSize: 12.5, pl: r.model ? 4 : 1.5, fontWeight: r.model ? 400 : 600, color: r.model ? FAINT : INK, gap: 1 }}>
        <Box component="span" sx={{ flex: 1 }}>{r.label}{!r.model && <Box component="span" sx={{ fontWeight: 400, color: FAINT }}> · {r.note || "default model"}</Box>}</Box>
        {r.now && <CheckIcon sx={{ fontSize: 14 }} aria-label="at work now" />}
      </MenuItem>,
      // ...under an AI's last shown model, the rest of its list one press away
      ...(!r.more && rows.some((x) => x.more && x.pick === r.pick) && !open[r.pick] && r === rows.filter((x) => x.pick === r.pick && !x.more).at(-1)
        ? [<MenuItem key={`${r.pick}/more`} data-tq-switch-more={r.pick} onClick={() => setOpen((o) => ({ ...o, [r.pick]: true }))}
            sx={{ fontSize: 12, pl: 4, color: FAINT, fontStyle: "italic" }}>More {r.ai || r.label} models ({rows.filter((x) => x.more && x.pick === r.pick).length})</MenuItem>] : [])])}
    </Menu>
  </>;
}

// A BOX THAT STARTS AN AGENT: the AI he picked for this start ({pick, model}, both "" on Auto - what routing picks), read at the press, and the
// picker its box draws. `coding`: the kind it starts. None is drawn where no AI is connected: the box says that itself
export function useStartAi({ coding = false, busy = false } = {}) {
  const { agentsRead, generalBrains, generalRuns, codingOptions, codingPick, brainModels } = useAgents();
  const [ai, setAi] = useState({ pick: "", model: "" });
  const auto = coding ? { brain: codingOptions.find((o) => o.value === codingPick)?.label || "" } : generalRuns || {};
  const ask = { coding, codingOptions, generalBrains, brainModels, current: ai.pick, model: ai.model, auto };
  return { ai, clear: () => setAi({ pick: "", model: "" }), picker: agentsRead && !!(coding ? codingOptions : generalBrains).length
    && <SwitchAi ask={ask} title="The AI this starts on" onPick={({ pick, model }) => !busy && setAi({ pick, model })} /> };
}

// METACHAT'S BOX TALKS TO THE ASSISTANT, and the AI that is on is the one kept for it (POST /api/concierge/ai - Settings' own row, never a second
// setting): a pick there is what answers from his next message, the one being written finished by the AI it began on
export function AssistantAi() {
  const { agentsRead, generalBrains, assistantAi: on } = useAgents(), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  if (!agentsRead || !on || !generalBrains.length) return null;
  const pick = (o) => { setBusy(true); setErr(""); api.post("/api/concierge/ai", { pick: o.pick, model: o.model || null })
    .catch((e) => setErr(e?.response?.data?.detail || "It did not change. Try again.")).finally(() => setBusy(false)); };
  return <SwitchAi ask={{ generalBrains, current: on.pick, model: on.model }} busy={busy} title={err || "The AI that answers you here, from your next message"}
    onPick={(o) => confirmProviderSwitch(generalBrains, on.pick, o) && pick(o)} />;
}

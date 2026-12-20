import React from "react";
import { Box, Button, Tooltip } from "@mui/material";
import PeopleAltOutlinedIcon from "@mui/icons-material/PeopleAltOutlined";
import { BORDER, DIM, INK } from "./theme.jsx";

import { debateBody, same } from "./debate.js";

// A TASK TWO AGENTS SHARE SAYS SO ON ITS HEAD (the owner, 2026-12-20: "this should say dual mode not name of one of the models?"): one pill,
// both agents on its hover - never the name of whichever spoke last
export function DualPill({ pair }) {
  let agents = [];
  try { agents = typeof pair === "string" ? JSON.parse(pair) : pair || []; } catch { agents = []; }
  const tip = agents.map(([pick, model], i) => `Agent ${i + 1}: ${model || String(pick || "").replace(/^(cli|connector):/, "")}`).join(" · ");
  return <Tooltip title={tip ? `Dual mode - ${tip}` : "Dual mode"}><Box component="span" data-tq-dual="" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5,
    fontSize: 11.5, fontWeight: 600, height: 26, px: 1.25, borderRadius: 13, border: "1px solid " + BORDER, color: INK, bgcolor: "var(--tq-panel, #f4f1ec)",
    whiteSpace: "nowrap", flexShrink: 0 }}><PeopleAltOutlinedIcon sx={{ fontSize: 14, color: "var(--tq-link, #55697a)" }} />Dual mode</Box></Tooltip>;
}

export default function DebatePicker({ choices, pair, change, busy, primary }) {
  const first = choices.find(c => same(c, primary)) || choices.find(c => c.pick === primary.pick) || choices[0];
  const second = choices.find(c => c.pick !== first?.pick) || choices.find(c => !same(c, first));
  if (!second && !pair) return null;
  return <Box data-tq-debate="" sx={{ mt: 1, fontSize: 12, color: DIM }}>
    <Box role="group" aria-label="Work mode" sx={{ display: "inline-flex", p: "2px", borderRadius: 2, bgcolor: "var(--tq-inset, #f2efe9)" }}>
      {["Solo", "Dual"].map((text, i) => <Button key={text} type="button" disabled={busy} title={i
          ? "Two agents on one task: each reviews the other's work adversarially and fixes what is wrong, as long as it takes, until one agrees. Both can raise cards; you press as usual."
          : "One agent works the task, as usual."}
        aria-pressed={!!pair === !!i} onClick={() => change(i ? pair || { first, partner: second } : null)}
        sx={{ color: INK, textTransform: "none", fontSize: 12, minHeight: 26, py: 0, px: 1.5, borderRadius: 1.5,
          '&[aria-pressed="true"]': { color: "var(--tq-panel, white)", bgcolor: INK } }}>{text}</Button>)}
    </Box>
    {pair && <Box sx={{ mt: 1, border: "1px solid " + BORDER, borderRadius: 2, p: 1.5 }}>
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gap: 1.5, mb: 1 }}>
        {["first", "partner"].map(role => <label key={role} style={{ minWidth: 0 }}>
          <b>{role === "first" ? "Agent 1" : "Agent 2"}</b>
          <select disabled={busy} value={choices.findIndex(c => same(c, pair[role]))}
            style={{ display: "block", width: "100%", font: "inherit", fontSize: 13, color: INK, background: "var(--tq-panel, white)",
              marginTop: 4, border: "1px solid " + BORDER, padding: 7, borderRadius: 7 }}
            onChange={e => change({ ...pair, [role]: choices[Number(e.target.value)] })}>
            <option disabled value={-1}>Choose a model</option>
            {choices.map((c, i) => <option key={c.pick + c.model} value={i}>{c.label}</option>)}
          </select>
        </label>)}
      </Box>
      {debateBody(choices, pair)
        ? "Both agents share this task, its chat, files and tools. Each reviews the other's work adversarially, as long as it takes, until one of them agrees. Approvals and questions pause the conversation."
        : <span role="alert">Choose two different available models.</span>}
    </Box>}
  </Box>;
}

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

// ONE TOGGLE LOOK (the owner, 2026-12-21: "it should not be under the solo/dual but next to it with same toggle"): Solo/Dual and Asks first/
// Runs without asking are the same two-way control, side by side
export function Toggle({ label, items, busy, testid }) {
  return <Box role="group" aria-label={label} data-tq-toggle={testid} sx={{ display: "inline-flex", p: "2px", borderRadius: 2, bgcolor: "var(--tq-inset, #f2efe9)" }}>
    {items.map(({ text, title, on, press }) => <Button key={text} type="button" disabled={busy} title={title} aria-pressed={!!on} onClick={press}
      sx={{ color: INK, textTransform: "none", fontSize: 12, minHeight: 26, py: 0, px: 1.5, borderRadius: 1.5, whiteSpace: "nowrap",
        '&[aria-pressed="true"]': { color: "var(--tq-panel, white)", bgcolor: INK } }}>{text}</Button>)}
  </Box>;
}

export default function DebatePicker({ choices, pair, change, busy, primary, swarm, beside = null }) {
  const first = choices.find(c => same(c, primary)) || choices.find(c => c.pick === primary.pick) || choices[0];
  const second = choices.find(c => c.pick !== first?.pick) || choices.find(c => !same(c, first));
  const picks = !!(second || pair || swarm);
  if (!picks && !beside) return null;
  return <Box data-tq-debate="" sx={{ mt: 1, fontSize: 12, color: DIM }}>
    <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1 }}>
      {picks && <Toggle label="Work mode" busy={busy} items={[
        { text: "Solo", on: !pair, press: () => change(null), title: "One agent works the task." },
        ...(second || (pair && !pair.swarm) ? [{ text: "Dual", on: !!pair && !pair.swarm, press: () => change(pair && !pair.swarm ? pair : { first, partner: second }),
          title: "Two agents review each other's work until one agrees." }] : []),
        ...(swarm ? [{ text: "Agent Swarms", on: !!pair?.swarm, press: () => change({ swarm: true, pick: swarm.pick }),
          title: "Two independent advisers and one lead on your selected subscription." }] : []),
      ]} />}
      {beside}
    </Box>
    {pair?.swarm && <Box role="status" sx={{ mt: 1 }}>
      {swarm ? <>{swarm.model || "Subscription"}. Two advisers independently assess your opening request and suggest tests. Only the lead uses tools and makes changes. Uses your subscription allowance.</>
        : "Reconnect your subscription or choose Solo."}
    </Box>}
    {pair && !pair.swarm && <Box sx={{ mt: 1, border: "1px solid " + BORDER, borderRadius: 2, p: 1.5 }}>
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

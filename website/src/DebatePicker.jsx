import React from "react";
import { Box, Button } from "@mui/material";
import { BORDER, DIM, INK } from "./theme.jsx";

import { debateBody, same } from "./debate.js";

export default function DebatePicker({ choices, pair, change, busy, primary }) {
  const first = choices.find(c => same(c, primary)) || choices.find(c => c.pick === primary.pick) || choices[0];
  const second = choices.find(c => c.pick !== first?.pick) || choices.find(c => !same(c, first));
  if (!second && !pair) return null;
  return <Box data-tq-debate="" sx={{ mt: 1, fontSize: 12, color: DIM }}>
    <Box role="group" aria-label="Work mode" sx={{ display: "inline-flex", p: "2px", borderRadius: 2, bgcolor: "var(--tq-inset, #f2efe9)" }}>
      {["Solo", "Debate"].map((text, i) => <Button key={text} type="button" disabled={busy} title={i
          ? "Two agents on one task: each reads the other's answers and replies, until the job is done or one has nothing more. Both can raise cards; you press as usual."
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
        ? "Both agents share this task, its chat, files and tools. They answer each other until the last to-do is ticked or one of them has nothing more. Approvals and questions pause the conversation."
        : <span role="alert">Choose two different available models.</span>}
    </Box>}
  </Box>;
}

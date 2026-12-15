import React, { useState } from "react";
import { Box } from "@mui/material";

// Only a server-issued scope can be saved. Keep the opt-in on the review the owner saw.
export function usePermissionChoice(id, offer) {
  const [selected, select] = useState("");
  const key = offer?.signature && id ? String(id) + "/" + offer.signature : "";
  const checked = !!key && key === selected;
  return {
    payload: verb => checked && verb === "approve" ? { always: true } : {},
    field: disabled => key ? <Box component="label" data-tq-save-permission=""
      sx={{ display: "flex", gap: 0.75, alignItems: "baseline", fontSize: 12.5, lineHeight: 1.4, overflowWrap: "anywhere", py: 0.5 }}>
      <input type="checkbox" disabled={!!disabled} checked={checked} onChange={e => select(e.target.checked ? key : "")} />
      <span>Always allow across tasks &mdash; {offer.label}</span>
    </Box> : null,
  };
}

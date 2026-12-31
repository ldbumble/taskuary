// COPY IN THE CORNER (the owner, 2026-11-05: "should have added copy button on corner for text stuff to copy"): a quiet icon at the top right of
// a block worth copying - an answer of the agent's, a code block - shown on hover as other chat apps do, a tick for a moment once copied. No row
// of its own: it sits over the block's corner. `text` is a string or a function read at the press (a code block's own text).
// CopyValue is the same press beside a value written inline.
import React, { useEffect, useState } from "react";
import { Button } from "@mui/material";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import DoneIcon from "@mui/icons-material/DoneRounded";
import { label as btn } from "./buttons.js";
import "./copyCorner.css";

export const copyText = (s) => Promise.resolve().then(() => navigator.clipboard.writeText(String(s || "")));   // no clipboard API: a rejection, not a throw

// the press, once: copies, then a tick and "Copied" for a moment
const useCopy = (text) => {
  const [done, setDone] = useState(false);
  useEffect(() => { if (!done) return undefined; const t = setTimeout(() => setDone(false), 1500); return () => clearTimeout(t); }, [done]);
  const press = (e) => {
    e.preventDefault(); e.stopPropagation();
    copyText(typeof text === "function" ? text() : text).then(() => setDone(true), () => {});
  };
  return [done, press];
};

// ...and as a button of its own, where copying it is the thing to do
export function CopyButton({ value, ...p }) {
  const [done, press] = useCopy(value);
  return <Button variant="outlined" data-tq-copy="" onClick={press} {...p}>{done ? btn("copy", "done") : btn("copy")}</Button>;
}

export function CopyBlock({ text, children }) {
  return <div className="tq-copy-host tq-code-block">{children}<CopyCorner text={text} /></div>;
}

export default function CopyCorner({ text, label = btn("copy") }) {
  const [done, press] = useCopy(text);
  return (
    <button type="button" className={`tq-copy${done ? " tq-copy-done" : ""}`} data-tq-copy="" onClick={press} aria-label={done ? btn("copy", "done") : label} title={done ? btn("copy", "done") : label}>
      {done ? <DoneIcon sx={{ fontSize: 14 }} /> : <ContentCopyIcon sx={{ fontSize: 13 }} />}
    </button>
  );
}

// A VALUE HE COPIES INTO ANOTHER SITE (the owner, 2026-12-01: "the app redirect uri should have copy little icon to copy url"): the exact
// value - a redirect URL, a push path, the scopes - in code type, the copy icon always beside it, "Copied" for a moment after the press.
// Every guide step and card that shows such a value draws it with this, and nothing else. `children` draws the value another way (a sign-in
// code set large), `style` lays the whole out in its row.
export function CopyValue({ value, label = `${btn("copy")} ${value}`, children, style }) {
  const [done, press] = useCopy(value);
  return (
    <span className="tq-copy-value" data-tq-copy-value={value} style={style}>
      {children || <code>{value}</code>}
      <button type="button" className={`tq-copy tq-copy-inline${done ? " tq-copy-done" : ""}`} data-tq-copy="" onClick={press} aria-label={done ? btn("copy", "done") : label} title={done ? btn("copy", "done") : label}>
        {done ? <DoneIcon sx={{ fontSize: 14 }} /> : <ContentCopyIcon sx={{ fontSize: 13 }} />}
      </button>
      {done && <span className="tq-copy-said" role="status">{btn("copy", "done")}</span>}
    </span>
  );
}

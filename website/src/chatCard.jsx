// A CARD OF A CHAT, DRAWN FROM ITS OWN ROWS (one transcript, pass 1): the list carries each card's reviews as they stand (`rows`), and cardNodes
// reads them alone. Every view that draws a card of a chat draws it here - the task's page and MetaChat - so the card, its buttons and what came
// of its press are one component on one copy (chatStore) wherever it stands, and a press in either is the press of both.
import React from "react";
import BulkReview from "./BulkCard.jsx";
import HeldSteps from "./HeldSteps.jsx";
import ReviewDecision from "./ReviewDecision.jsx";
import { Letter } from "./SlotList.jsx";
import { isCardReview } from "./actionCard.js";
import { cardNodes } from "./cardNodes.js";
import { sameRows } from "./newest.js";
import { closeoutOf } from "./reviewProposal.js";

// a card's row with its view, one thing while the list's row is
const ROWS = new WeakMap(), BulkRows = /* @__PURE__ */ React.memo(BulkReview, sameRows);      // ...and a set, drawn again only when a row of it changed
const rowWith = (c) => { const was = ROWS.get(c.row); return was?.view === c.view ? was : ROWS.set(c.row, { ...c.row, view: c.view }).get(c.row); };

// ONE NODE OF cardNodes AS ITS COMPONENT. `extra(node, review)`: what only the view that draws it can add (the task page's row, its closeout)
export const cardNode = (c, { tid, onChanged, letterOf = {}, original = () => null, extra = () => ({}) }) => {
  const r = c.reviews[0], stands = { ...(c.past ? { past: true } : c.went ? {} : { onChanged }), ...extra(c, r) };
  return c.type === "held" ? <HeldSteps reviews={c.reviews} {...stands} />
    : c.type === "letter" ? <Letter taskId={tid} item={letterOf[r.ReviewId] || null} rv={r} {...stands} />
    : <ReviewDecision review={r} original={original(r)} {...stands} />;
};

// the nodes of card `c` of a chat's list: [{key, rid, node}]. `sentId`: the reply the page says went in a box of its own
export const chatCard = (c, opts) => {
  const rs = [...(c.row ? [rowWith(c)] : []), ...(c.rows || [])].sort((a, b) => a.ReviewId - b.ReviewId);
  // ...a set or a list - one call's rows, one Batch - is one card of all its rows (BulkReview: tabs, or the list)
  const set = rs.filter((r) => r.Batch);
  if (c.what === "batch" || set.length) return set.length ? [{ key: `batch:${set[0].Batch}`, rid: c.review, steps: true, node: <BulkRows rows={set} run={c.run} tid={opts.tid} onChanged={opts.onChanged} /> }] : [];
  // ...A CARD THE SERVER SERVES AS WAITING IS DRAWN WITH ITS PRESS (its row's State, the one copy: `status`) - the page asks nothing again
  const waits = c.status === "pending", reply = (waits && rs.find((r) => r.Kind !== "action" && r.Kind !== "slot")) || null;
  const asks = waits ? rs.filter((p) => p.Kind === "action" && !(reply && closeoutOf(p)) && !isCardReview(p)) : [];
  return cardNodes({ reviews: rs.filter((r) => !r.Batch), reply, asks, sentId: opts.sentId }).map((n) => ({ key: n.key, rid: n.rid, node: cardNode(n, opts) }));
};

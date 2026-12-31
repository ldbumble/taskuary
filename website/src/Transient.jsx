/* A SIGN THAT COMES AND GOES IS NEVER IN A CHAT'S FLOW (walk 2, 2026-12-07: the working dots under the agent's words went as its turn ended, and
   the turn shrank 27 px while the next item drew): a chat holds only what stays. The working dots, a pending "…", what the agent is doing, its
   clock and its Stop stand in a host of no height they are drawn into - over the box, or hanging under what it serves (the task chat's: its
   transcript's end, as its next step line) - taking no room, so their coming and going moves nothing. THE ONE OVERLAY of every chat (the task chat, the Assistant's, New's): a host (`useDotsHost`), and what
   comes and goes drawn into it (`Transient`) - where no host is given, nowhere. Its look: generalWorkspace.css `.tq-dots-host` */
import React, { useState } from "react";
import { createPortal } from "react-dom";
import "./generalWorkspace.css";

export function PendingReply({ loadingTask = false, going = 0, stepped = false }) {
  return <span className="tq-pending-reply" data-tq-pending-reply={loadingTask ? undefined : ""} {...(stepped ? { "data-tq-after-steps": "" } : {})}>
    <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
      <path d="M8 0C9.1 5.6 10.4 6.9 16 8C10.4 9.1 9.1 10.4 8 16C6.9 10.4 5.6 9.1 0 8C5.6 6.9 6.9 5.6 8 0Z" />
    </svg>
    {loadingTask ? "Loading task…" : going ? `Waiting for ${going === 1 ? "it" : `${going} steps`} to finish` : "Preparing a reply"}
  </span>;
}

export const DotsSlot = React.createContext(null);
// ...`under`: the host stands under what it serves (a line pressed in an item's own box, New's sent line), the sign hanging below it
export const useDotsHost = (under = false) => { const [slot, setSlot] = useState(null);
  return [slot, <div className={`tq-dots-host${under ? " tq-dots-under" : ""}`} data-tq-dots-host="" ref={setSlot} />]; };
// ...what comes and goes, drawn in the host it is given, else the one its chat provides (DotsSlot)
export const Transient = ({ slot = null, children }) => { const at = React.useContext(DotsSlot), el = slot || at; return el ? createPortal(children, el) : null; };

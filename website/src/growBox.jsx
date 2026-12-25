import React, { useCallback, useLayoutEffect, useRef } from "react";
import "./growBox.css";

// THE ONE PROMPT BOX'S HEIGHT (the owner, 2026-12-11: "the prompt box expands when you type in it. It should expand maybe a little but after
// a while it looks ridiculous. it should just be a scroll no?"): one row empty, a row per line after that, up to the cap in growBox.css (six
// lines, in lines so it fits every font size) - then it holds that height and scrolls inside, the newest line in view while he types at its
// end. Every door's box is this one: PromptBox (New, Continue, an item's Agent tab), a task's chat (assistant-ui's input, asChild) and the
// Assistant's composer. Three copies grew three ways (a layout effect, assistant-ui's autosize, field-sizing) to three caps (150px, 114px, 40vh)
// - the height is read here and clamped to the CSS's own max-height, so the box never sets a height it cannot show
export function grow(el) {
  if (!el) return;
  const s = getComputedStyle(el), cap = parseFloat(s.maxHeight), border = (parseFloat(s.borderTopWidth) || 0) + (parseFloat(s.borderBottomWidth) || 0);
  const end = el.selectionEnd === el.value.length;
  // ...measured with the room it stands in held as it is: empty for the beat it takes, the box gave its lines back to the chat over it at every key, the
  // chat was pulled off its end, and what he was reading went up and down 50px as he typed a long prompt (recorded, 2026-12-25)
  const room = el.parentElement, kept = room?.style.minHeight; if (room) room.style.minHeight = `${room.offsetHeight}px`;
  el.style.height = "auto";
  const want = el.scrollHeight + border;
  if (room) room.style.minHeight = kept;
  el.style.height = `${Number.isFinite(cap) ? Math.min(want, cap) : want}px`;
  if (end) el.scrollTop = el.scrollHeight;    // ...typing or pasting at its end keeps the newest line in view once it scrolls
}

// `onHeightChange`: assistant-ui's autosize hook, handed to its asChild too - this box tells nobody its height
export const GrowBox = React.forwardRef(function GrowBox({ className = "", value, onHeightChange: _, ...p }, ref) {
  const own = useRef(null);
  const set = useCallback((el) => { own.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }, [ref]);
  useLayoutEffect(() => { grow(own.current); }, [value]);
  return <textarea rows={1} {...p} value={value} ref={set} className={`${className} tq-grow`.trim()} />;
});

import React, { useCallback, useEffect, useLayoutEffect, useRef } from "react";
import "./growBox.css";

// THE ONE PROMPT BOX'S HEIGHT (the owner, 2026-12-11: "the prompt box expands when you type in it. It should expand maybe a little but after
// a while it looks ridiculous. it should just be a scroll no?"): one row empty, a row per line after that, up to the cap in growBox.css (six
// lines, in lines so it fits every font size) - then it holds that height and scrolls inside, the newest line in view while he types at its
// end. Every door's box is this one: PromptBox (New, Continue, an item's Agent tab), a task's chat (assistant-ui's input, asChild) and the
// Assistant's composer. Three copies grew three ways (a layout effect, assistant-ui's autosize, field-sizing) to three caps (150px, 114px, 40vh)
// - the height is read here and clamped to the CSS's own max-height, so the box never sets a height it cannot show
//
// ONE LINE IS ONE ROW, MORE IS A PAGE WITH ITS TOOLS UNDER IT (the owner, 2026-12-29: "If you type multiple lines, it's just not clean"): beside
// five lines the paperclip, the pills, the mic and Send stood halfway down the box, and the words kept a column between them. Past one line, or
// where the tools leave the words no room (New's AI on a phone), the box is `data-tq-tall`; under NARROW it is `data-tq-narrow` (growBox.css).
// Read off the box itself and never the window, so every door's box turns at the same place
const ROOM = 110, NARROW = 480, seen = new WeakMap();      // ...the least the words get beside the tools; how a box was last measured
function stand(el, box) {
  const v = el.value, was = seen.get(el), tall = box.hasAttribute("data-tq-tall"), put = (on) => box.toggleAttribute("data-tq-tall", on);
  box.toggleAttribute("data-tq-narrow", box.offsetWidth < NARROW);
  if (v.includes("\n")) return put(true);
  // ...a tall box can be one row again only where words went or its width changed: a key that adds one never asks
  if (tall && v && was && v.length >= was.length && el.offsetWidth === was.width) return undefined;
  put(false);
  if (tall && v) el.style.paddingRight = "4em";      // ...and then with room to spare, or it turned back and forth at every key by the edge
  put(el.offsetWidth < ROOM || (!!v && el.scrollHeight > el.clientHeight + 4));
  el.style.paddingRight = "";
  return undefined;
}
export function grow(el) {
  if (!el) return;
  const end = el.selectionEnd === el.value.length;
  // ...measured with the room it stands in held as it is: empty for the beat it takes, the box gave its lines back to the chat over it at every key, the
  // chat was pulled off its end, and what he was reading went up and down 50px as he typed a long prompt (recorded, 2026-12-25)
  const room = el.parentElement, kept = room?.style.minHeight; if (room) room.style.minHeight = `${room.offsetHeight}px`;
  el.style.height = "auto";
  const box = el.closest("[data-tq-one-box]"); if (box) stand(el, box);
  const s = getComputedStyle(el), cap = parseFloat(s.maxHeight), border = (parseFloat(s.borderTopWidth) || 0) + (parseFloat(s.borderBottomWidth) || 0);
  const want = el.scrollHeight + border;
  if (room) room.style.minHeight = kept;
  el.style.height = `${Number.isFinite(cap) ? Math.min(want, cap) : want}px`;
  if (end) el.scrollTop = el.scrollHeight;    // ...typing or pasting at its end keeps the newest line in view once it scrolls
  seen.set(el, { length: el.value.length, width: el.offsetWidth });
}

// `onHeightChange`: assistant-ui's autosize hook, handed to its asChild too - this box tells nobody its height
export const GrowBox = React.forwardRef(function GrowBox({ className = "", value, onHeightChange: _, ...p }, ref) {
  const own = useRef(null);
  const set = useCallback((el) => { own.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }, [ref]);
  useLayoutEffect(() => { grow(own.current); }, [value]);
  // ...a window drawn narrower or a chip put beside the words turns their lines with no key pressed
  useEffect(() => {
    const el = own.current; if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => { if (el.offsetWidth && el.offsetWidth !== seen.get(el)?.width) grow(el); });
    ro.observe(el); return () => ro.disconnect();
  }, []);
  return <textarea rows={1} {...p} value={value} ref={set} className={`${className} tq-grow`.trim()} />;
});

// A COMMAND, A QUERY, A SCRIPT IS DRAWN WHOLE (the owner, 2026-12-04: "there was a scroll bar with a query that was cut off"): wrapped where
// it meets the card's edge, never a sideways scroll bar that hides its end, and in full up to a generous height - only a very long one
// scrolls, down, inside its own box. ONE look for every card that shows code, the same while it waits and once settled
export const CODE_MAX = 560;                       // px: about 28 lines of 12-13 px code
export const CODE_ROWS = 28;                       // ...the same, as the rows a box that can be typed into grows to
export const CODE_WRAP = { whiteSpace: "pre-wrap", overflowWrap: "anywhere", wordBreak: "break-word" };
export const CODE = { ...CODE_WRAP, overflowX: "hidden", overflowY: "auto", maxHeight: CODE_MAX };

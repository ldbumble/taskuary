// Which AI card stands alone on the first run: the one being checked, else the one whose fix is open - unless the owner asked to
// see them all. Clicking ChatGPT left every other card on the screen, so it looked like nothing happened (2026-10-15).
// `signing`: the card a browser sign-in is under way for (ChatGPT); a fix names its card by `key` when it is not a CLI's
export const focusOf = (st, busy, browsing, signing = null) => browsing ? null : signing || (busy ? `cli-${busy}`
  : st?.step === "ai" && st?.fix?.name ? (st.fix.key || `cli-${st.fix.name}`) : null);


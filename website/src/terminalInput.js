// Clipboard image handling lives outside the React/xterm lifecycle so its two decisions stay
// testable: only real image files are intercepted, and the terminal receives a plain local-path
// instruction that every supported coding CLI can act on.
export const pastedImageFiles = (clipboardData) => [...(clipboardData?.items || [])]
  .filter((item) => item.kind === "file" && /^image\//.test(item.type))
  .map((item) => item.getAsFile())
  .filter(Boolean);

export const pastedImagePrompt = (paths) => !paths.length ? ""
  : `${paths.length === 1 ? "Pasted image - open it with your image/Read tool:"
    : "Pasted images - open them with your image/Read tool:"} ${paths.map((path) => `"${path}"`).join(" ")}`;

// one line of pasted text (a code, a token, a password) - '' for none, for an image, or for text of several lines (that stays a paste)
const oneLine = (text) => { const t = String(text || "").replace(/\r?\n$/, ""); return t && !/[\r\n]/.test(t) ? t : ""; };
export const pastedLine = (clipboardData) => oneLine(clipboardData?.getData?.("text/plain"));

// EVERY WAY HE PASTES REACHES THE CLI (the owner, 2026-12-10: "i cant sign in because i cant paste in the code??"). xterm reads Ctrl+V as
// the control character ^V and cancels the key, so on Windows and Linux the browser never pasted and the CLI was typed a ^V; and a right-click
// opened no menu in the desktop window (textMenu). The paste keys are left to the browser, whose paste event carries the text; a right-click
// pastes the clipboard - over a selection it copies it, as a terminal does. A Mac's Ctrl+V stays the terminal's own: its paste is Cmd+V.
const pasteKey = (e, mac) => e.type === "keydown" && !e.altKey
  && (String(e.key).toLowerCase() === "v" ? e.metaKey || (e.ctrlKey && !mac) : e.key === "Insert" && e.shiftKey);

// ...one line goes in AS TYPED (the owner's live app, 2026-12-07: Claude's sign-in said "Paste code here", he pasted, nothing came): a CLI that
// turned bracketed paste on gets xterm's paste wrapped in its markers, and Windows' pseudo-console drops them with the text. Keys always
// arrive - a code, a token, a password is one line; text of several lines is xterm's paste, wrapped as the CLI asked. A picture has no text:
// each is saved on its task (`upload`) and its local path typed into the CLI's own prompt.
export const wirePaste = ({ term, el, send, upload, clipboard = globalThis.navigator?.clipboard,
  mac = /Mac|iP(hone|ad)/.test(globalThis.navigator?.platform || "") }) => {
  const put = (text) => { const line = oneLine(text); if (line) send({ type: "in", data: line }); else if (text) term.paste(text); term.focus(); };
  term.attachCustomKeyEventHandler((e) => !pasteKey(e, mac));
  const pasted = async (e) => {
    const files = pastedImageFiles(e.clipboardData), line = pastedLine(e.clipboardData);
    if (!files.length && !line) return;                  // several lines: xterm's own paste
    e.preventDefault();
    if (!files.length) { e.stopPropagation(); put(line); return; }
    try {
      const paths = [];
      for (const file of files) paths.push(await upload(file));
      send({ type: "in", data: pastedImagePrompt(paths) });
    } catch { /* leave the current prompt untouched when an upload is rejected */ }
    term.focus();
  };
  const menu = (e) => {
    e.preventDefault();
    const sel = term.getSelection();
    (sel ? clipboard?.writeText(sel) : clipboard?.readText().then(put))?.catch(() => {});
  };
  el.addEventListener("paste", pasted, true);            // capture before xterm discards a file-only paste
  el.addEventListener("contextmenu", menu);
  return () => { el.removeEventListener("paste", pasted, true); el.removeEventListener("contextmenu", menu); };
};

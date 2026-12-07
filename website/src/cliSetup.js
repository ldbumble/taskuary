// What the Set it up button is allowed to offer. Pure, so the rule is testable without React.
//
// `setup` is the server's word: the recipe name for a CLI whose own first run Taskuary knows how
// to open, or "". Same rule as `installable` - never draw a button over a road that does not exist.
export const canSetup = (cli) => !!(cli && cli.installed && cli.setup);
export const setupTitle = (cli) =>
  `Set up ${cli?.label || cli?.setup || "this CLI"} here — it opens in a live pane and asks you for its settings and sign-in, as a task on the Board`;

// THE SIGN-IN ON ITS CARD (clisetup.Signin; the owner, 2026-12-06: "It should open it and if it needs code then the UI should show that"):
// what the card says and offers from the server's read of the CLI's own output. Its words say only what happened - "open in your browser"
// once Taskuary opened it - and the one thing asked of him: a code to type on the page, or a code from the page to give back here.
export const signinView = (st) => {
  const who = st?.title || "The CLI";
  if (!st) return { wait: true, line: `Starting ${who}'s sign-in…` };
  if (!st.alive) return { wait: true, line: "Checking the sign-in…" };
  if (!st.url && !st.asks) return { wait: true, line: `Starting ${who}'s sign-in…` };
  const at = !st.url ? `${who}'s sign-in page is open in your browser` : st.opened ? `${who}'s sign-in page is open in your browser` : `${who}'s sign-in page is ready`;
  if (st.code) return { line: `${at}. Enter this code there:`, code: st.code };
  if (st.asks) return { ask: true, line: st.sent ? `${who} asks for the code again - paste the newest one from the page.`
    : `${at}. Sign in there, then paste the code it gives you here.` };
  if (st.sent) return { wait: true, line: `Signing in to ${who} with your code…` };
  return { wait: true, line: `${at} - sign in there. Taskuary carries on by itself when you're done.` };
};

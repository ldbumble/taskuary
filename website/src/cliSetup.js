// What the Set it up button is allowed to offer. Pure, so the rule is testable without React.
//
// `setup` is the server's word: the recipe name for a CLI whose own first run Taskuary knows how
// to open, or "". Same rule as `installable` - never draw a button over a road that does not exist.
export const canSetup = (cli) => !!(cli && cli.installed && cli.setup);
export const setupTitle = (cli) =>
  `Set up ${cli?.label || cli?.setup || "this CLI"} here. Sign in, then Taskuary checks it with one short test prompt.`;

// A terminal socket can close without the CLI exiting, or stay open after Windows has
// finished login. Only the server's process check or the owner's button starts verification.
export function watchLogin(read, update, verify, schedule = setTimeout, clear = clearTimeout) {
  let stopped = false, pending = false, timer, failures = 0;
  const deadline = Date.now() + 15 * 60_000;
  const stop = () => { stopped = true; clear(timer); };
  const finish = () => { if (!stopped) { stop(); verify(); } };
  const poll = async () => {
    if (stopped || pending) return;
    if (Date.now() >= deadline) return finish();
    clear(timer);
    pending = true;
    try {
      const state = await read();
      if (stopped) return;
      failures = 0;
      if (state.ready || state.alive === false) finish();
      else update(state);
    } catch (e) {
      if (stopped) return;
      if (e?.response?.status === 404) finish();
      else if (++failures >= 3) update({ lost: true });
    } finally {
      pending = false;
      if (!stopped) timer = schedule(poll, failures ? 3000 : 1500);
    }
  };
  poll();
  return { stop, finish, poll };
}

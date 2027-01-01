// The steps of a picked AI (NumberedSteps.jsx draws them). `at`: the one it is on. `link`: how its connector's install went - '' where this page saw none, so none is claimed.
// `walled`: its locked-down account is up; undefined on a computer that has none.
export const aiSteps = ({ title, at, bad = false, cli = true, link = "", walled }) => {
  const all = [...(cli ? [["install", `Install ${title}`]] : []), ...(cli && link ? [["link", link === "later" ? "Connect it to Taskuary - this finishes when its first agent starts" : "Connect it to Taskuary"]] : []),
    ...(cli && (walled || walled === false && !["signin", "check"].includes(at)) ? [["wall", "Give it its own locked-down account"]] : []), ["signin", `Sign in to ${title}`], ["check", "Check that it answers"]];
  const i = all.findIndex(([k]) => k === at);
  return i < 0 ? [] : all.map(([key, label], j) => ({ key, label, state: j === i ? (bad ? "bad" : "now") : key === "wall" ? (walled ? "done" : "todo") : key === "link" && j < i ? link : j < i ? "done" : "todo" }));
};
// ...and of an AI card that takes a key: `form` its boxes and Connect, `models` once its key listed them, `why` what the check came back with
export const keySteps = ({ name, keyless = false, listed = false, busy = false, why = "", form }) => [
  { key: "key", label: keyless ? `Say which model ${name} runs` : listed ? `Pick the model ${name} runs` : `Paste your ${name} key`, state: busy ? "done" : why ? "done" : "now", body: form },
  { key: "check", label: "Check that it answers", state: why && !busy ? "bad" : busy ? "now" : "todo", why: busy ? "" : why }];
// what is only the next thing to do is no fault: said in the page's own ink, never in red (firstrun.choose_cli's `wrong` is one that is)
export const isNext = (fix) => !!fix && !fix.wrong && ["install", "wall", "signin", "check"].includes(fix.fix);
// ...and of a coding tool's card on Connections (AgentsPanel.jsx): the same list, each failure on its own step. Whether it is signed in is known by its check alone, so that
// step is lit until the check passes. null where there is nothing to walk: connected, and nobody asked just now.
// `update`: what Connect's look for a newer version said ({state, text}), null where it has not looked - it never holds the steps after it
export const cliSteps = ({ cli, test = null, why = "", signs = false, signing = false, update = null }) => {
  if (cli.configured && !test && !signing && !why && !update) return null;
  const at = !cli.installed ? "install" : update?.state === "now" ? "update" : !cli.configured ? "connect" : test?.ok ? "" : test?.busy || test ? "check" : signs ? "signin" : "check", bad = (k) => k === at && (k === "check" ? !!test && !test.busy && !test.ok : !!why);
  const all = [["install", `Install ${cli.label}`], ...(!cli.configured || update ? [["update", `Update ${cli.label} if a newer version is out`]] : []), ["connect", "Connect it to Taskuary"], ...(signs ? [["signin", `Sign in to ${cli.label}`]] : []), ["check", "Check that it answers"]], i = at ? all.findIndex(([k]) => k === at) : all.length;
  return all.map(([key, label], j) => key === "update" ? { key, label, state: update?.state || "todo", why: update?.state === "bad" ? update.text : "", said: !update ? (at === "connect" ? "Connect does this first." : "") : update.state === "bad" ? "" : update.text }
    : ({ key, label, state: key === "signin" && at === "check" ? "todo" : j < i ? "done" : j > i ? "todo" : bad(key) ? "bad" : "now", why: bad(key) ? (key === "check" ? test.error : why) : "" }));
};

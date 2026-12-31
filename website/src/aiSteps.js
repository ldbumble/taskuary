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

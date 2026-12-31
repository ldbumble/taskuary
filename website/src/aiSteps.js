// The steps of a picked AI (AiSteps.jsx draws them). `at`: the one it is on. `link`: how its connector's install went - '' where this page saw none, so none is claimed.
// `walled`: its locked-down account is up; undefined on a computer that has none.
export const aiSteps = ({ title, at, bad = false, cli = true, link = "", walled }) => {
  const all = [...(cli ? [["install", `Install ${title}`]] : []), ...(cli && link ? [["link", link === "later" ? "Connect it to Taskuary - this finishes when its first agent starts" : "Connect it to Taskuary"]] : []),
    ...(cli && (walled || walled === false && !["signin", "check"].includes(at)) ? [["wall", "Give it its own locked-down account"]] : []), ["signin", `Sign in to ${title}`], ["check", "Check that it answers"]];
  const i = all.findIndex(([k]) => k === at);
  return i < 0 ? [] : all.map(([key, label], j) => ({ key, label, state: j === i ? (bad ? "bad" : "now") : key === "wall" ? (walled ? "done" : "todo") : key === "link" && j < i ? link : j < i ? "done" : "todo" }));
};
// what is only the next thing to do is no fault: said in the page's own ink, never in red (firstrun.choose_cli's `wrong` is one that is)
export const isNext = (fix) => !!fix && !fix.wrong && ["install", "wall", "signin", "check"].includes(fix.fix);

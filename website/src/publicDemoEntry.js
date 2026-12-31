import { startTracking } from "./demoTrack.js";

const wide = matchMedia("(min-width: 768px)");
const params = new URLSearchParams(location.search);
const samples = [...document.querySelectorAll("[data-demo-task]")];
let app;
let mounted = false;

function syncWorkspace() {
  const task = /^#task=(\d+)$/.exec(location.hash)?.[1];
  const explicitWorkspace = params.get("view") === "workspace" || params.has("demo") ||
    params.get("sample") === "operations" || params.has("case") ||
    Boolean(location.hash && location.hash !== "#demo-workflows" && !samples.some((sample) => sample.dataset.demoTask === task));
  document.documentElement.toggleAttribute("data-demo-workspace", explicitWorkspace);
  const workspace = wide.matches || explicitWorkspace;
  for (const sample of samples) {
    if (workspace && mounted) sample.removeAttribute("id");
    else sample.id = `task=${sample.dataset.demoTask}`;
  }
  if (!workspace || app) return;
  const root = document.getElementById("root");
  const observeWorkspace = new MutationObserver(() => {
    if (!root.querySelector("#tqTopNav")) return;
    observeWorkspace.disconnect();
    mounted = true;
    syncWorkspace();
    if (window.scrollY && task) window.scrollTo(0, 0);
  });
  observeWorkspace.observe(root, { childList: true, subtree: true });
  app = import("./main.jsx").catch((error) => {
    observeWorkspace.disconnect();
    document.getElementById(location.hash.slice(1))?.scrollIntoView();
    console.error("Taskuary workspace failed to load", error);
  });
}

wide.addEventListener("change", syncWorkspace);
window.addEventListener("hashchange", syncWorkspace);
syncWorkspace();
startTracking();

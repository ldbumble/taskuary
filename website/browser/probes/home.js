// THE APP JUST STARTED: what its first load selected - rail rows drawn, how many stand as the current one, which row holds the rail's one tab
// stop, and the task that is open (none, where nothing is selected). A probe of evals/screenrules.py's rows, run by both runners.
(() => { const rows = [...document.querySelectorAll("[data-tq-tid]")], open = document.querySelector("[data-tq-task-page]");
  return { rows: rows.length, current: rows.filter((r) => r.matches(".current, [aria-current], [aria-selected=true]")).length, stop: rows.findIndex((r) => r.querySelector('[tabindex="0"]')),
    task: (open && open.getAttribute("data-tq-task-page")) || (/task=(\d+)/.exec(location.hash) || [])[1] || "" }; })

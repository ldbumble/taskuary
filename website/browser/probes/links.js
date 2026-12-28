// EACH LINK TO A TASK OR A REPORT ON THE PAGE, CLICKED WHERE IT STANDS (whatever is on top of it takes the click, as his pointer would find it):
// is its target drawn - the task's chat, or the report - and then back to where the link stood. `root`: where on the page to look for them,
// `href`: that one only. -> [{ href, from, opened, got }]
(async ({ max = 4, root = ".tq-aui-viewport, [data-tq-browse-one]", href: only = "" } = {}) => {
  const nap = (ms) => new Promise((ok) => setTimeout(ok, ms)), from = location.hash, out = [];
  const all = () => [...document.querySelectorAll(root)].flatMap((r) => [...r.querySelectorAll('a[href^="#task="], a[href^="#report="]')]).filter((a) => a.getClientRects().length);
  const shown = (href) => { const [, kind, id] = /#(task|report)=(.+)/.exec(href);
    return kind === "task" ? !!document.querySelector(`[data-tq-task-page="${id}"] .tq-aui-viewport [data-tq-item]`) : location.hash === href && !!document.querySelector("[data-tq-browse-one]"); };
  for (const href of [...new Set(all().map((a) => a.getAttribute("href")))].filter((h) => h !== from && (!only || h === only)).slice(0, max)) {
    let a; for (let i = 0; i < 40 && !(a = all().find((x) => x.getAttribute("href") === href)); i++) await nap(100);
    if (!a) { out.push({ href, from, opened: false, got: "its link no longer stood there" }); continue; }
    // ...once it stands still: a chat come back to goes on settling to its foot, and a click aimed before that landed beside the link (2026-12-27).
    // One that stays covered is still clicked where it stands, and fails
    let b, y; for (let i = 0; i < 20; i++) { a = all().find((x) => x.getAttribute("href") === href) || a; a.scrollIntoView({ block: "center" }); await nap(150);
      b = a.getBoundingClientRect(); if (b.top === y && a.contains(document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2))) break; y = b.top; }
    (document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2) || a).click();
    let opened = false; for (let i = 0; i < 80 && !(opened = shown(href)); i++) await nap(100);
    out.push({ href, from, opened, got: location.hash });
    if (location.hash !== from) { location.hash = from; await nap(800); }
  }
  return out;
})

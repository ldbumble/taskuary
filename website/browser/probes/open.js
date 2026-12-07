// A TASK OPENED FROM ITS RAIL ROW: the page off the task first, its row pressed as his mouse does, the ms until the task's chat draws its first
// item - and every read of the chat the page began in that second (the browser's own resource entries). -> { ms, reads } or { why }.
(async (tid) => {
  const nap = (ms) => new Promise((ok) => setTimeout(ok, ms)), page = () => document.querySelector(`[data-tq-task-page="${tid}"]`), R = Math.round;
  const row = document.querySelector(`[data-tq-tid="${tid}"] .card`) || document.querySelector(`[data-tq-tid="${tid}"]`);
  if (!row) return { why: "no row of the task on the rail" };
  for (let i = 0; i < 40 && page(); i++) await nap(100);
  if (page()) return { why: "the task stayed open off its page" };
  performance.setResourceTimingBufferSize(2000); performance.clearResourceTimings();
  const t0 = performance.now(); let ms = null; row.click();
  while (ms === null && performance.now() - t0 < 8000) { if (document.querySelector(`[data-tq-task-page="${tid}"] .tq-aui-viewport [data-tq-item]`)) ms = R(performance.now() - t0);
    else await new Promise((ok) => requestAnimationFrame(ok)); }
  if (ms === null) return { ms: R(performance.now() - t0), why: "the chat drew nothing in 8 s" };
  await nap(Math.max(0, 1500 - ms));
  // ...a turn at work is read as it moves (GeneralWorkspace.useConversation, every 600 ms): past the first draw, only an idle chat's reads are the
  // open's own (walk 3, 2026-12-07: a Codex task opened mid-turn counted its live read as a second read of the open)
  const busy = !!document.querySelector(`[data-tq-task-page="${tid}"] [data-tq-working]`), path = new RegExp(`/api/tasks/${tid}/(open|conversation)$`);
  return { ms, busy, reads: performance.getEntriesByType("resource").filter((e) => e.startTime >= t0 && e.startTime - t0 <= (busy ? ms : 1000))
    .map((e) => new URL(e.name).pathname).filter((p) => path.test(p)) };
})

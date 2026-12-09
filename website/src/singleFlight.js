// ONE READ OF A THING AT A TIME, SHARED (the owner's live app, 2026-11-16: six identical reads of one task's conversation in the same second,
// every few seconds - each view of the chat, each of its listeners, asking on its own): a read asked while the same one is on its way joins
// it and takes its answer; the next asked after it lands is a read of its own
export const shared = (inflight, key, start) => {
  if (!inflight.has(key)) inflight.set(key, Promise.resolve().then(start).finally(() => inflight.delete(key)));
  return inflight.get(key);
};
// ...AND A READ ASKED BECAUSE SOMETHING WAS WRITTEN SINCE THE ONE ON ITS WAY WAS SENT GETS THAT WRITE (the real-data walk, 2026-12-08: a held
// step's card was put a beat after the read its review's poke began, the card's own poke joined that read, and the card stood nowhere on the
// open page until a fresh read): asked while one is on its way, it is the one read after it lands - every ask meanwhile joins that one
export const latest = (inflight, key, start) => {
  const cur = inflight.get(key);
  if (!cur) return shared(inflight, key, start);
  if (!cur.next) cur.next = cur.catch(() => undefined).then(() => shared(inflight, key, start));
  return cur.next;
};

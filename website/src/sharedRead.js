// ONE READ FOR EVERYONE WHO ASKS. A page's first frame mounts several views that want the same fact, each before the first answer is
// back: each asked the server for itself (the real-data replay, 2026-12-09: a load read /api/agents twice, 2 s each, beside its first
// paint). Now whoever asks while a read is out hears that read's answer; an answer younger than `ms` is not asked for again. `read`
// is "it changed": asked mid-read, it is the read after that one - an answer made before the change is never the last word.
export const sharedRead = (get, ms) => {
  let last = null, at = 0, flight = null, again = false;
  const heard = new Set();
  const read = () => {
    if (flight) { again = true; return flight; }
    at = Date.now();
    return (flight = get().then((v) => { last = v; heard.forEach((f) => f(v)); }, () => { at = 0; })
      .finally(() => { flight = null; if (again) { again = false; read(); } }));
  };
  const hear = (f) => { heard.add(f); if (!flight && (!last || Date.now() - at > ms)) read(); return () => { heard.delete(f); }; };
  return { read, hear, last: () => last };
};

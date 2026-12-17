// ONE FUNCTION FOR A COMPONENT'S LIFE THAT RUNS THE NEWEST IT WAS GIVEN (his live app, 2026-12-17: Next onto a long chat held the page 2-3 s): a
// press's road is made anew at each draw of its page, and handed down as it is every card and line that takes it is drawn again at each. Handed
// this, they are drawn again only when what they show changed - and the press still runs what the page last made
import { useCallback, useRef } from "react";

// ...and what a component is handed is the same where each thing is, a list of rows by the rows in it
const same = (a, b) => Object.is(a, b) || (Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((x, i) => Object.is(x, b[i])));
export const sameRows = (a, b) => { const ks = Object.keys(a); return ks.length === Object.keys(b).length && ks.every((k) => same(a[k], b[k])); };
export const useNewest = (f) => { const at = useRef(f); at.current = f; return useCallback((...a) => at.current(...a), []); };

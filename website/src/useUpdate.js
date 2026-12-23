// THE ONE ROAD OF AN UPDATE ON THE PAGE: what is out, the press, and the wait for the new build - Settings' card and the start's popup
// (UpdatePopup.jsx) both press this
import { useCallback, useEffect, useRef, useState } from "react";
import api from "./api";

export function useUpdate() {
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState("");          // "check" | "apply" | "restarting"
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const startedRef = useRef(null);

  const check = useCallback(async (force) => {
    setBusy("check"); setErr("");
    try { setInfo((await api.get(`/api/update${force ? "?force=1" : ""}`)).data); }
    catch (e) {
      // an older server, or the static demo: still say which build this is, from the route
      // every install has - "Running v..." forever is the one thing this card must never show
      try { const { data } = await api.get("/api/version"); setInfo({ current: data.version, how: "exe", latest: null, newer: false, error: null }); }
      catch { /* nothing answers: the message below says so */ }
      setErr(e?.response?.data?.detail || "Couldn't check for updates from here. Press Check now to try again, or download the latest build from the project's GitHub page.");
    }
    setBusy("");
  }, []);
  useEffect(() => { check(false); }, [check]);

  // After the swap the old process is gone for a few seconds. Poll /api/version until a NEW
  // version answers, then reload so the page runs the new bundle too.
  const waitForNew = useCallback(async (was) => {
    startedRef.current = Date.now();
    for (;;) {
      await new Promise((r) => setTimeout(r, 2000));
      try {
        const { data } = await api.get("/api/version");
        if (data.version && data.version !== was) { window.location.reload(); return; }
      } catch { /* still restarting */ }
      if (Date.now() - startedRef.current > 180000) { setBusy(""); setErr("the new build did not come back within three minutes — start Taskuary by hand; your data is untouched"); return; }
    }
  }, []);

  const apply = async () => {
    setBusy("apply"); setErr(""); setNote("");
    try {
      const { data } = await api.post("/api/update", {});
      if (data.restarting) { setBusy("restarting"); setNote(data.how === "exe" || data.how === "setup" ? "downloaded — installing and reopening…" : "installed — relaunching…"); await waitForNew(info?.current); }
      else { setNote(data.detail || "done"); setBusy(""); }
    } catch (e) { setErr(e?.response?.data?.detail || "the update did not start"); setBusy(""); }
  };
  return { info, busy, err, note, check, apply };
}

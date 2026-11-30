// HIS SKILLS BY NAME, for a chat to link them (skillLinks.js): read once from /api/skills and shared by every chat open, read again when a chat
// opens after a minute - one he wrote since is linked from then on. `SkillNames` carries them to what draws the agent's words (md.jsx) and rows
import React from "react";
import api from "./api.js";

export const SkillNames = React.createContext(null);
let names = null, asked = null, at = 0;
const heard = new Set();
const load = () => {
  if (asked && Date.now() - at < 60000) return asked;
  at = Date.now();
  asked = api.get("/api/skills").then(({ data }) => { names = (data?.data || []).map((b) => ({ slug: b.slug, title: b.title })); heard.forEach((f) => f(names)); },
    () => { asked = null; });
  return asked;
};
export const useSkillNames = () => {
  const [n, setN] = React.useState(names);
  React.useEffect(() => { heard.add(setN); load(); return () => { heard.delete(setN); }; }, []);
  return n;
};

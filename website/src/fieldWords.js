// A BOX'S NAME FITS THE BOX: a label that carries its own explanation ("SharePoint folders to index - comma-separated library paths, e.g. Shared Docum...") was cut off
// mid-word, so what comes after its name is said under it instead. And a box whose value is saved says so inside it, where it is typed over.
const upper = { id: "ID", url: "URL", api: "API" };
const cap = (s) => (/^[a-z]+(?:_[a-z]+)+$/.test(s) ? s.split("_").map((w, i) => upper[w] || (i ? w : w[0].toUpperCase() + w.slice(1))).join(" ")
  : /^[a-z]+(?![\w]*[_.:])/.test(s) ? s[0].toUpperCase() + s.slice(1) : s);
export function fieldWords(label, help = "") {
  // ...what may stay empty is said in its name, and why under it; that it is never shown again is the box's own line already (SECRET_HELP)
  const s = String(label || "").replace(/ ?\(write-only\)/g, "").replace(/\(write-only[;,] */g, "(").replace(/(\(optional)(?:,| [\u2014-]) write-only\)/g, "$1)");
  const spare = /^(.+?) \(optional [\u2014-] ([^()]+)\)$/.exec(s);
  if (spare) return { label: `${cap(spare[1])} (optional)`, help: [`${cap(spare[2])}.`, help].filter(Boolean).join(" ") };
  const m = s.length > 34 ? /^(.{3,}?) (?:\u2014|-) (.+)$/.exec(s) || /^([^(]{3,}?) \(([^()]+)\)$/.exec(s) : /^([a-z]+(?:_[a-z]+)+) \(([^()]+)\)$/.exec(s);
  if (!m) return { label: cap(s), help };
  return { label: cap(m[1]), help: [`${cap(m[2])}${/[.!?]$/.test(m[2]) ? "" : "."}`, help].filter(Boolean).join(" ") };
}
export const SAVED_BOX = { placeholder: "Saved. Type to replace it", InputLabelProps: { shrink: true } };

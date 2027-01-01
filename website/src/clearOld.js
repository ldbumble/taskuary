// How old is old is his to say (the owner, 2026-12-31: "i can't choose like 1 day or x hours?? let the user choose please"): any number of hours, days or weeks - 0 until it
// is one - and what clearing them would do, in a line.
export const UNITS = [["hours", 1], ["days", 24], ["weeks", 168]];
export const hoursOf = (n, unit) => (/^[1-9]\d{0,3}$/.test(String(n).trim()) ? Number(n) * Object.fromEntries(UNITS)[unit] : 0);
const many = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
export const clearSays = ({ tasks, notices, stay }) => {
  const go = [tasks && `${many(tasks, "task")} closed`, notices && `${many(notices, "item")} marked read`].filter(Boolean).join(", ");
  return `${go || (stay ? "Nothing to clear" : "Nothing on your list is that old")}.${stay ? ` ${stay} ${stay === 1 ? "stays" : "stay"}: an agent or your answer is on ${stay === 1 ? "it" : "them"}.` : ""}`;
};

// The ages the filter's Clear old items offers, and what one of them would do, in a line.
export const AGES = [[7, "1 week"], [14, "2 weeks"], [30, "1 month"]];
const many = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
export const clearSays = ({ tasks, notices, stay }) => {
  const go = [tasks && `${many(tasks, "task")} closed`, notices && `${many(notices, "item")} marked read`].filter(Boolean).join(", ");
  return `${go || "Nothing that old can go"}.${stay ? ` ${stay} ${stay === 1 ? "stays" : "stay"}: an agent or your answer is on ${stay === 1 ? "it" : "them"}.` : ""}`;
};

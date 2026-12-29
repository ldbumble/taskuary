export const routineOutcomes = {
  open: "Keep open",
  read: "Mark done and keep in Tasks until read",
  clear: "Mark done and remove from Tasks",
};

// An existing routine may have no explicit override.
export const routineOutcome = cfg => cfg?.keep_open === true ? "open"
  : cfg?.show_result === true ? "read" : cfg?.show_result === false ? "clear" : "";

export const outcomeSettings = value => ({
  keep_open: value === "open",
  show_result: value === "open" || !value ? null : value === "read",
});

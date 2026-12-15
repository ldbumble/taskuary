// Spread on a button while its action is pending. The label stays in the layout
// and accessible name. Disabled controls that are merely unavailable stay still.
export function busyButton(pending, status) {
  return pending ? { "aria-busy": true, "data-tq-busy": "", ...(status ? { "aria-label": status } : {}) } : {};
}

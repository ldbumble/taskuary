// Keep the API amount separate from the list-price equivalent of plan usage.
// Add before rounding to cents so a small task summary still contributes.
export const dollars = (n) => n > 0 && n < 0.01 ? "<$0.01" : "$" + n.toFixed(2);

function breakdown(label, costs, missing) {
  const parts = Object.entries(costs).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const total = parts.reduce((sum, [, n]) => sum + n, 0);
  return { label, parts, total, missing, display: missing && !total ? "Unknown" : dollars(total) };
}

export function todaySpend({ spend = {}, hipaa_reported = {}, plan_equivalent: plan = {}, unknown = 0, plan_unknown: missing = 0, estimated } = {}) {
  return {
    hipaa: breakdown("Gateway reported", hipaa_reported, 0),
    api: breakdown(estimated ? "API estimate" : "API spend", spend, unknown),
    plan: breakdown("Plan at API rates", plan, missing),
  };
}

export function tokenSummary(rows) {
  const sum = key => rows.reduce((total, row) => total + (row[key] ?? 0), 0);
  return { input: sum("input"), output: sum("output"), cached: sum("cached"), writes: sum("writes"), missing: sum("missing") };
}

export function hasTokens({ input, output, cached, writes }) {
  return input > 0 || output > 0 || cached > 0 || writes > 0;
}

export function dailyUsage({ usage_models: rows = [], tokens_by_activity: activity = {} } = {}) {
  const counts = tokenSummary(rows);
  const models = rows.filter(hasTokens).sort((a, b) => (b.input + b.output) - (a.input + a.output));
  const modelCount = new Set(models.map(row => row.model).filter(Boolean)).size;
  const groups = Object.entries({ plan: "Subscription", hipaa: "HIPAA AI", api: "API", local: "Local" }).map(([basis, label]) => {
    const { input, output } = tokenSummary(models.filter(row => row.basis === basis));
    const parts = Object.entries(activity[basis] || {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
    return { basis, label, tokens: input + output, parts };
  }).filter(group => group.tokens > 0);
  return { counts, models, modelCount, groups, total: counts.input + counts.output };
}

export function activityError(error) {
  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") return "Activity took too long to load.";
  if (error.response?.status === 401) return "Open Taskuary from the app to reconnect.";
  if (error.response?.status) return `Activity request failed (HTTP ${error.response.status}).`;
  if (error.message === "Missing activity summary") return "Taskuary returned an incomplete activity summary.";
  if (error.code === "ERR_NETWORK") return "Couldn?t reach Taskuary for the activity update.";
  return "Couldn?t refresh today?s activity.";
}

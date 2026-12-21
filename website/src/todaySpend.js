// Keep the API amount separate from the list-price equivalent of plan usage.
// Add before rounding to cents so a small task summary still contributes.
export const dollars = (n) => n > 0 && n < 0.01 ? "<$0.01" : "$" + n.toFixed(2);

function breakdown(label, costs, missing) {
  const parts = Object.entries(costs).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const total = parts.reduce((sum, [, n]) => sum + n, 0);
  return { label, parts, total, missing, display: missing && !total ? "Unknown" : dollars(total) };
}

export function todaySpend({ spend = {}, plan_equivalent: plan = {}, unknown = 0, plan_unknown: missing = 0, estimated } = {}) {
  return {
    api: breakdown(estimated ? "API estimate" : "API spend", spend, unknown),
    plan: breakdown("Plan at API rates", plan, missing),
  };
}

export function tokenSummary(rows) {
  const sum = key => rows.reduce((total, row) => total + (row[key] ?? 0), 0);
  return { input: sum("input"), output: sum("output"), cached: sum("cached"), writes: sum("writes"), missing: sum("missing") };
}

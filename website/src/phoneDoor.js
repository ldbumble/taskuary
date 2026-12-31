// "WhatsApp", "WhatsApp or Teams" - three or more are "your phone": the names stand in its list
export const anyOf = (names) => (names.length > 2 ? "your phone" : names.join(" or "));

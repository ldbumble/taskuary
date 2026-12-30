// One button hands the walk to his phone: it names his one chat, and asks which of several.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { anyOf } from "../src/phoneDoor.js";

test("one chat is named, two are both named, more are his phone", () => {
  assert.equal(anyOf(["WhatsApp"]), "WhatsApp"); assert.equal(anyOf(["WhatsApp", "Teams"]), "WhatsApp or Teams"); assert.equal(anyOf(["WhatsApp", "Telegram", "Teams"]), "your phone");
});
test("the main page draws that one button, never one per chat", () => {
  const src = fs.readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  assert.equal((src.match(/<PhoneDoor /g) || []).length, 1); assert.doesNotMatch(src, /doorways \|\| \[\]\)\.map/);
});

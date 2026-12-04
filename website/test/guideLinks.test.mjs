import { test } from "node:test";
import assert from "node:assert/strict";
import { siteParts as parts } from "../src/siteLinks.js";
test("a site a guide step names is a link to it", () => {
  assert.deepEqual(parts("Create a key at console.subq.ai → API keys."),
    ["Create a key at ", { href: "https://console.subq.ai", text: "console.subq.ai" }, " → API keys."]);
  assert.deepEqual(parts("Open https://platform.example.com/keys, then paste it."),
    ["Open ", { href: "https://platform.example.com/keys", text: "https://platform.example.com/keys" }, ", then paste it."]);
  assert.deepEqual(parts("Paste it under Credentials."), ["Paste it under Credentials."]);
  assert.deepEqual(parts("Save SKILL.md beside it."), ["Save SKILL.md beside it."]);
});

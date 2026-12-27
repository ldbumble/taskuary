import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { JSDOM } from "jsdom";

const source = readFileSync(new URL("../browser/probes/fit.js", import.meta.url), "utf8");

test("an approval button does not reveal the rest of a clamped card", () => {
  const { window } = new JSDOM("<main><div><span>Preview</span><button>Allow</button></div></main>");
  const { document } = window;
  const span = document.querySelector("span"), button = document.querySelector("button");
  span.getBoundingClientRect = () => ({ left: 0, top: 0, width: 160, height: 54 });
  Object.defineProperties(span, { clientHeight: { value: 54 }, scrollHeight: { value: 180 } });
  const fit = new Function("document", "getComputedStyle", `return (${source}\n)`)(
    document, () => ({ webkitLineClamp: "3" }));
  for (const label of ["Allow", "Install", "Call"]) {
    button.innerText = label;
    assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"], label);
  }
  button.innerText = "Show all";
  button.getBoundingClientRect = () => ({ width: 80, height: button.hidden ? 0 : 24 });
  button.disabled = true;
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"]);
  button.disabled = false;
  button.hidden = true;
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"]);
  button.hidden = false;
  assert.deepEqual(fit({ root: "main" }), []);
  span.id = "preview";
  span.insertAdjacentHTML("afterend", '<div id="other"></div>');
  button.setAttribute("aria-controls", "other");
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"]);
  button.setAttribute("aria-controls", "other preview");
  assert.deepEqual(fit({ root: "main" }), []);
  button.setAttribute("aria-expanded", "true");
  button.innerText = "Show less";
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"], "still cut after Show all");
  button.setAttribute("aria-expanded", "false");
  button.innerText = "Show all";
  assert.deepEqual(fit({ root: "main" }), []);
  button.remove();
  span.parentElement.title = "You - Heading";
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"]);
  span.parentElement.title = "Full text: Preview";
  assert.deepEqual(fit({ root: "main" }), []);
  span.title = "";
  assert.deepEqual(fit({ root: "main" }).map(x => x.kind), ["clamped"]);
  window.close();
});

test("the arrival quote and body each need their own expansion control", () => {
  const { window } = new JSDOM(`<main><div>
    <span class="tq-aui-arrived-reply">Earlier</span><button data-tq-arrived-expand>Show all</button>
    <span class="tq-aui-arrived-words">New</span><button>Open attachment</button>
  </div></main>`);
  const { document } = window;
  for (const el of document.querySelectorAll("span")) {
    el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 160, height: 54 });
    Object.defineProperties(el, { clientHeight: { value: 54 }, scrollHeight: { value: 180 } });
  }
  window.HTMLButtonElement.prototype.getBoundingClientRect = function () {
    return { left: 0, top: 54, width: 80, height: this.hidden ? 0 : 20 };
  };
  for (const b of document.querySelectorAll("button")) b.innerText = b.textContent;
  const fit = new Function("document", "getComputedStyle", `return (${source}\n)`)(
    document, el => ({ webkitLineClamp: "3", visibility: el.style.visibility }));
  const flagged = () => fit({ root: "main" }).map(x => x.el);
  const toggle = document.querySelector("[data-tq-arrived-expand]");
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-words"]);
  document.querySelector(".tq-aui-arrived-words").after(toggle);
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-reply"]);
  document.querySelector(".tq-aui-arrived-reply").after(toggle.cloneNode(true));
  assert.deepEqual(flagged(), []);
  toggle.hidden = true;
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-words"]);
  toggle.hidden = false;
  toggle.style.visibility = "hidden";
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-words"]);
  toggle.style.visibility = "";
  toggle.disabled = true;
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-words"]);
  toggle.disabled = false;
  assert.deepEqual(flagged(), []);
  toggle.setAttribute("aria-expanded", "true");
  toggle.innerText = "Show less";
  assert.deepEqual(flagged(), ["span.tq-aui-arrived-words"], "still clamped after expanding");
  toggle.setAttribute("aria-expanded", "false");
  toggle.innerText = "Show all";
  assert.deepEqual(flagged(), []);
  window.close();
});

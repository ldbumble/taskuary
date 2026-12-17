import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { installNumbersWorkflow, finishNumbersWorkflow, isGuidedDemo, NUMBERS_TASK, NUMBERS_MESSAGE, NUMBERS_REVIEW, NUMBERS_DRAFT, NUMBERS_RESULT } from '../src/demoNumbers.js';
import { createDemoAssistantState } from '../src/demoAssistantData.js';
import { parseStamp } from '../src/demoClock.js';

test('new visitors can reach both demo modes from the README, landing page and first steps', async () => {
  for (const file of ['README.md', 'README.zh-CN.md', 'site/index.html', 'docs/site/start-here.md']) {
    const source = await readFile(new URL('../../' + file, import.meta.url), 'utf8');
    const links = [...source.matchAll(/(?:href="|\]\()((?:https:\/\/taskuary\.com)?\/demo\/[^"\s)]*)/g)];
    const modes = links.map(([, url]) => isGuidedDemo(new URL(url, 'https://taskuary.com').search));
    assert.ok(modes.includes(true), file + ' needs the guided request');
    assert.ok(modes.includes(false), file + ' needs the full sample inbox');
  }
});

// THE DEMO IS THE APP (the owner, 2026-10-06: "who made this ugly thing on top? ... website should be the same. show many
// tasks in demo"): a plain /demo/ opens the full invented office; the one-request walkthrough is only asked for by link
test('the demo opens on the full office; the guided request is an explicit link', () => {
  assert.equal(isGuidedDemo(''), false);
  assert.equal(isGuidedDemo('?demo=explore'), false);
  assert.equal(isGuidedDemo('?demo=guided'), true);
  assert.equal(isGuidedDemo('?workflow=numbers'), true);
});

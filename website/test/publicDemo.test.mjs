import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { JSDOM } from 'jsdom';
import { demoPath, publicWorkflows, workflowPath } from '../tools/public-demo-workflows.js';

const read = (path) => readFileSync(new URL(`../../site${path}`, import.meta.url), 'utf8');
const page = (path) => new JSDOM(read(`${path}index.html`)).window.document;
const origin = 'https://taskuary.com';

test('the built demo hub and canonical pages expose the same fixture workflows without JavaScript', () => {
  const hub = page(demoPath);
  const canonical = (document) => document.querySelector('link[rel="canonical"]')?.href;
  const description = (document) => document.querySelector('meta[name="description"]')?.content;
  const headings = (document) => [...document.querySelectorAll('h1')].map((node) => node.textContent);
  const sitemap = read('/sitemap.xml');
  assert.deepEqual(headings(hub), ['Explore the Taskuary demo']);
  assert.equal(canonical(hub), origin + demoPath);
  assert.ok(sitemap.includes(`<loc>${canonical(hub)}</loc>`));
  const data = JSON.parse(hub.querySelector('script[type="application/ld+json"]').textContent);
  assert.equal(data['@type'], 'WebApplication');
  assert.equal(data.url, canonical(hub));
  assert.equal(data.description, description(hub));
  assert.equal(hub.querySelectorAll('main article').length, 5);
  assert.equal(hub.getElementById('task=801').querySelector('h2').textContent, publicWorkflows[0].title);
  const titles = new Set([hub.title]);
  const descriptions = new Set([description(hub)]);
  for (const study of publicWorkflows) {
    const path = workflowPath(study.slug);
    assert.ok(hub.querySelector(`nav a[href="${path}"]`));
    const article = hub.getElementById(`task=${study.id}`);
    assert.ok(article.innerHTML.includes('Original request'));
    assert.equal(article.querySelectorAll('ol li').length, study.steps.length);
    const workflow = page(path);
    assert.equal(canonical(workflow), origin + path);
    assert.deepEqual(headings(workflow), [study.title]);
    assert.ok(sitemap.includes(`<loc>${canonical(workflow)}</loc>`));
    assert.equal(workflow.querySelector('blockquote').textContent, article.querySelector('blockquote').textContent);
    assert.equal(workflow.querySelector('.demo-output').textContent, article.querySelector('.demo-output').textContent);
    assert.ok(workflow.querySelector(`a[href="${demoPath}?view=workspace#task=${study.id}"]`));
    assert.ok(workflow.title && !titles.has(workflow.title));
    assert.ok(description(workflow) && !descriptions.has(description(workflow)));
    titles.add(workflow.title);
    descriptions.add(description(workflow));
  }
});

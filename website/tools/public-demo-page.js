import { readFileSync } from 'node:fs';
import { marked } from 'marked';
import { demoPath, publicWorkflows, workflowPath } from './public-demo-workflows.js';

const origin = 'https://taskuary.com';
const download = 'https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe';
const stylePath = `${demoPath}workflows.css`;
const css = readFileSync(new URL('./public-demo.css', import.meta.url), 'utf8');
const escape = (text) => String(text).replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[c]);
const paragraphs = (text) => text.split(/\n\n/).map((p) => `<p>${escape(p)}</p>`).join('\n');

const hubTitle = 'Taskuary demo | Explore sample AI agent workflows';
const hubDescription = 'Follow five Taskuary workflows from the original request through the agent’s work to a finished report, plan or email draft.';

function head(title, description, path, structuredData = '') {
  const url = origin + path;
  const meta = [
    ['name', 'description', description],
    ['property', 'og:type', 'website'],
    ['property', 'og:title', title],
    ['property', 'og:description', description],
    ['property', 'og:url', url],
    ['property', 'og:image', `${origin}/og.png`],
    ['name', 'twitter:card', 'summary_large_image'],
    ['name', 'twitter:title', title],
    ['name', 'twitter:description', description],
    ['name', 'twitter:image', `${origin}/og.png`],
  ];
  return `<title>${escape(title)}</title>
    <link rel="canonical" href="${url}">
    ${meta.map(([attr, name, content]) => `<meta ${attr}="${name}" content="${escape(content)}">`).join('\n    ')}
    <link rel="stylesheet" href="${stylePath}">
    ${structuredData}`.trimEnd();
}

const header = `<header class="demo-site-header">
  <nav aria-label="Taskuary site">
    <a href="/" class="demo-brand"><img src="/icon.png" width="26" height="26" alt="">Taskuary</a>
    <div class="demo-nav-links"><a href="/email/">Signatures</a><a href="/docs/">Docs</a><a class="demo-download" href="${download}">Download</a></div>
  </nav>
</header>`;

function briefingChart(study) {
  const turn = study.turns.find(({ views }) => views.some(({ type }) => type === 'plot'));
  if (!turn) return '';
  const { title, spec } = turn.views.find(({ type }) => type === 'plot').props;
  const rows = spec.data.values.map(({ period, fleet, capacity }) =>
    `<tr><td>${escape(period)}</td><td>${escape(fleet)}</td><td>${escape(capacity)}</td></tr>`).join('');
  return `<figure class="demo-chart">
    <table><caption>${escape(title)}</caption>
      <thead><tr><th scope="col">Period</th><th scope="col">Fleet</th><th scope="col">Power (GW)</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <figcaption>${marked.parse(turn.answer)}</figcaption>
  </figure>`;
}

function workflowContent(study, level) {
  const request = study.email?.body ?? study.turns[0].prompt;
  const finalTurn = study.turns.at(-1);
  // The markdown comes from committed public fixtures, never from visitor input.
  const output = study.email ? paragraphs(study.email.draft) : marked.parse([finalTurn.answer, finalTurn.after].filter(Boolean).join('\n\n'));
  return `<h${level}>Original request</h${level}>
  ${study.email ? `<p><strong>${escape(study.email.subject)}</strong></p>` : ''}<blockquote>${paragraphs(request)}</blockquote>
  <h${level}>Agent steps</h${level}>
  <ol>${study.steps.map((step) => `<li>${escape(step)}</li>`).join('')}</ol>
  <h${level}>${study.email ? 'Finished draft' : 'Finished output'}</h${level}>
  <div class="demo-output">${output}</div>${study.email ? briefingChart(study) : ''}`;
}

function hub() {
  return `<div class="demo-reader">
  ${header}
  <main class="demo-reading" id="demo-workflows">
    <h1>Explore the Taskuary demo</h1>
    <p class="demo-lead">Read the original request, follow the agent’s steps, and see the finished work in a sample workspace.</p>
    <a class="demo-action" href="?view=workspace">Try the interactive workspace</a>
    <nav aria-label="Sample workflows" class="demo-index">
      <ul>${publicWorkflows.map((study) => `<li><a href="${workflowPath(study.slug)}">${escape(study.title)}</a></li>`).join('')}</ul>
    </nav>
    ${publicWorkflows.map((study) => `<article id="task=${study.id}" data-demo-task="${study.id}">
      <h2>${escape(study.title)}</h2>
      <p class="demo-summary">${escape(study.summary)}</p>
      ${workflowContent(study, 3)}
      <footer><a href="${workflowPath(study.slug)}">Open workflow page</a><a href="?view=workspace#task=${study.id}">Try this task</a></footer>
    </article>`).join('\n')}
    <footer><a href="${download}">Download Taskuary</a></footer>
  </main>
</div>`;
}

function workflowPage(study) {
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  ${head(`${study.title} | Taskuary demo`, study.summary, workflowPath(study.slug))}
</head>
<body>
  <div class="demo-reader">
    ${header}
    <main class="demo-reading">
      <a class="demo-action" href="${demoPath}#demo-workflows">All demo workflows</a>
      <h1>${escape(study.title)}</h1>
      <p class="demo-lead">${escape(study.summary)}</p>
      ${workflowContent(study, 2)}
      <footer><a href="${demoPath}?view=workspace#task=${study.id}">Try it in the workspace</a><a href="${download}">Download Taskuary</a></footer>
    </main>
  </div>
</body>
</html>\n`;
}

const appData = JSON.stringify({
  '@context': 'https://schema.org', '@type': 'WebApplication', name: 'Taskuary demo',
  url: origin + demoPath, description: hubDescription, applicationCategory: 'BusinessApplication',
  offers: { '@type': 'Offer', price: 0, priceCurrency: 'USD' },
}).replace(/</g, '\\u003c');

export const publicDemoPage = {
  name: 'public-demo-page',
  transformIndexHtml: {
    order: 'pre',
    handler(html) {
      return html.replace(/<!-- THE FIRST SCREEN'S READS[\s\S]+?<\/script>\s*/, '')
        .replace('/src/main.jsx', '/src/publicDemoEntry.js');
    },
  },
  generateBundle: { order: 'post', handler(_options, bundle) {
    const entry = bundle['index.html'];
    if (!entry) this.error('Public demo build has no index.html');
    entry.source = entry.source.replace('<title>Taskuary</title>', head(hubTitle, hubDescription, demoPath,
      `<script type="application/ld+json">${appData}</script>`))
      .replace('<div id="root"></div>', `<div id="root" class="demo-workspace"></div>\n${hub()}`);
    this.emitFile({ type: 'asset', fileName: 'workflows.css', source: css });
    for (const study of publicWorkflows) {
      this.emitFile({ type: 'asset', fileName: `workflows/${study.slug}/index.html`, source: workflowPage(study) });
    }
  } },
};

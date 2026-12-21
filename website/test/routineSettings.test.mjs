import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { build } from 'esbuild';

test('pausing a routine from settings stops it and the list says so', async () => {
  const { window } = new JSDOM('<body><div id="app"></div></body>', { url:'http://localhost/', pretendToBeVisual:true });
  for (const k of ['window','document','HTMLElement','Node','Element','Event','MutationObserver','getComputedStyle']) globalThis[k] = window[k];
  const calls = [];
  let active = true;
  globalThis.mockApi = {
    get: async path => ({ data: { data: path === '/api/sources' ? [{ SourceId: 7, Active: active, Channel:'report', Address:'Daily summary', ScheduleWords:'every weekday at 8' }] : [] } }),
    post: async (path, data) => { calls.push([path,data]); if (path === '/api/sources') active = false; },
  };
  const bundle = await build({ stdin: { resolveDir:fileURLToPath(new URL('..',import.meta.url)), loader:'jsx', contents:`
    import React from 'react'; import {createRoot} from 'react-dom/client';
    import Jobs from './src/AgentPermissions.jsx';
    const root = createRoot(document.querySelector('#app')); root.render(<Jobs/>);
    export const close = () => root.unmount();` },
    plugins:[{name:'fixture', setup(b) {
      b.onResolve({filter:/^\.\/api$/}, () => ({path:'api',namespace:'fixture'}));
      b.onLoad({filter:/.*/,namespace:'fixture'}, () => ({contents:'export default globalThis.mockApi;'}));
    }}], bundle:true,write:false,format:'esm',platform:'browser',jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'},loader:{'.css':'empty'} });
  const { close } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].contents).toString('base64'));
  const wait = async text => {
    for (let i=0; i<150 && !document.body.textContent.includes(text); i++) await new Promise(r=>setTimeout(r,20));
    assert.ok(document.body.textContent.includes(text), text);
  };
  try {
    await wait('every weekday at 8');
    document.querySelector('[aria-label="Pause Daily summary"]').click();
    await wait('No active reports or routines.');
    assert.deepEqual(calls,[['/api/sources',{SourceId:7,Active:false}]]);
  } finally { close(); window.close(); }
});

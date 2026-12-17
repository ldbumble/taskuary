import { build } from 'esbuild'
import { launch } from '../browser.mjs'
import { record } from './recorder.mjs'
import { appendFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
const [base, key, out, count = '1000', offset = '0'] = process.argv.slice(2)
await build({
  stdin: {
    contents: `
import React from 'react'
import {createRoot} from 'react-dom/client'
import BrowserPane from './BrowserPane.jsx'
import { SessionPane } from './TerminalView.jsx'
const root=createRoot(document.querySelector('#root'))
window.session=sid=>root.render(<SessionPane sid={sid} height="100vh" quiet><div>Task conversation</div></SessionPane>)
window.show=(sid,tid,turn)=>root.render(sid?<BrowserPane key={sid} sid={sid} taskId={tid} yourTurn={turn} turn={turn?{request_id:'take',text:'Review the receipt'}:null}/>:null)
`,
    resolveDir: path.resolve('website/src'),
    loader: 'jsx',
  },
  define: { 'import.meta.env': '{}', 'process.env.NODE_ENV': '"production"' },
  bundle: true,
  outfile: path.join(out, 'app.js'),
  loader: { '.js': 'jsx', '.woff2': 'dataurl' },
})
const b = await launch()
const page = await b.newPage(),
  errors = []
let i, group, kind, rec
const events = await page.createCDPSession()
await events.send('Network.enable')
const trace = []
for (const event of [
  'webSocketCreated',
  'webSocketHandshakeResponseReceived',
  'webSocketClosed',
  'webSocketFrameError',
  'webSocketFrameReceived',
]) {
  events.on('Network.' + event, (m) => {
    const packet =
      event === 'webSocketFrameReceived' && m.response.payloadData.startsWith('{')
        ? JSON.parse(m.response.payloadData)
        : {}
    trace.push({
      at: Date.now(),
      i,
      id: m.requestId,
      event,
      kind: packet.type,
      direct: m.url?.includes('recover=1'),
    })
  })
}
page.on('pageerror', (e) => {
  console.log('UI', e.message)
  errors.push(e.message)
})
await page.goto(base)
await page.waitForFunction(() => window.show, { timeout: 5000 })

async function step(act) {
  const r = await fetch(base + '/' + key + '/step', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ act, i, group, kind }),
    signal: AbortSignal.timeout(65000),
  })
  if (!r.ok) throw Error(act + ' ' + r.status)
  return r.json()
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms))
const kinds = [
  'form',
  'redirect',
  'shadow',
  'hydrate',
  'long',
  'confirm',
  'empty',
  'frame',
  'disabled',
  'select',
  'canvas',
  'slow',
  'error',
]
const modes = ['steady', 'resize', 'remount', 'hide', 'transfer', 'background', 'reconnect', 'normal']
const results = []
const show = async (s = {}, turn = false) => page.evaluate((...a) => window.show(...a), s.sid, s.tid, turn)
async function visible(color) {
  await page.waitForFunction(
    (c) => {
      const el = document.querySelector('canvas')
      if (!el?.width || !el.offsetWidth || !document.body.innerText.includes('LIVE')) return false
      const rgb = el.getContext('2d').getImageData(el.width * 0.73, el.height * 0.58, 1, 1).data
      return c.every((v, j) => Math.abs(v - rgb[j]) <= 9)
    },
    { timeout: 7000, polling: 35 },
    color,
  )
}
const gone = () => page.waitForFunction(() => !document.querySelector('canvas'), { timeout: 1500 })
// python website/browser/browser_stress.py paste
async function paste() {
  group = 0
  i = 1
  kind = 'form'
  const s = await step('start')
  await page.evaluate(() => {
    const source = document.createElement('textarea')
    source.id = 'copy-source'
    source.style.position = 'fixed'
    document.body.append(source)
  })
  for (const mode of ['steady', 'recover']) {
    if (mode === 'recover') await step('drop')
    await show(s, true)
    await visible(s.color)
    await wait(350)
    for (i = 0; i < 12; i++) {
      await step('paste_form')
      await page.evaluate((text) => {
        const source = document.querySelector('#copy-source')
        source.value = text
        source.select()
      }, 'sample' + i + '@example.test' + (i % 2 ? '\r\n' : ''))
      await page.keyboard.down('Control')
      await page.keyboard.press('c')
      await page.keyboard.up('Control')
      await page.click('canvas', { offset: { x: 100, y: 65 } })
      await page.keyboard.down('Control')
      await page.keyboard.press('v')
      await page.keyboard.up('Control')
      await wait(200)
      let result = await step('paste_check')
      if (!result.ok) {
        await wait(500)
        result = await step('paste_check')
        if (!result.ok) throw Error('Paste failed ' + mode + ' #' + i + ' ' + result.state)
      }
    }
    console.log(mode, '12 exact pastes, no submits')
    await show()
    await gone()
  }
  await step('close')
}

async function faults() {
  group = 0
  i = 2001
  kind = 'form'
  const assert = (value, msg) => {
    if (!value) throw Error(msg)
  }
  const s = await step('start')
  const log = async (name, details) => {
    const line = JSON.stringify({ name, ...details })
    console.log(line)
    await appendFile(path.join(out, 'checks.jsonl'), line + '\n')
  }
  const address = async (u) =>
    page.waitForFunction(
      (url) => document.querySelector('[data-tq-browser-address]')?.value === url,
      { timeout: 6000 },
      u,
    )
  rec = await record(page, path.join(out, 'faults'), { fps: 8, secs: 300 })
  try {
    await step('drop')
    const start = Date.now()
    await show(s, true)
    await visible(s.color)
    await address(s.url)
    await log('missing first frame recovered', { ms: Date.now() - start })
    await page.waitForSelector('[data-tq-browser-turn]', { timeout: 3000 })
    assert((await step('focus')).focused, 'missing field')
    await page.focus('[data-tq-browser-keys]')
    await page.keyboard.press('z')
    await wait(500)
    assert((await step('typed')).typed, 'input did not reach the recovered tab')
    await log('direct keyboard', { ok: true })
    await show()
    await gone()
    await show(s)
    await visible(s.color)
    await wait(15000)
    await visible(s.color)
    assert(!(await page.$('[data-tq-browser-stalled]')), 'static login mislabelled')
    await log('static form', { ok: true })
    await show()
    await gone()
    await step('freeze')
    await show(s)
    await visible(s.color)
    await wait(450)
    i++
    kind = 'confirm'
    const changed = Date.now()
    const next = await step('go')
    await visible(next.color)
    await address(next.url)
    await log('stale frame replaced', { ms: Date.now() - changed })
    await show()
    await gone()
    await show(next)
    await visible(next.color)
    for (const k of ['spinner', 'svg', 'blank', 'refused']) {
      kind = k
      i++
      const t = Date.now()
      const { url } = await step('fault')
      await address(url)
      const { answer, card } = await step('hand')
      const blocked = !card && !answer.ok && answer.why.includes(k === 'refused' ? '431' : 'still loading')
      await log(k + ' handoff', { blocked, ms: Date.now() - t })
      assert(blocked, 'handed over ' + k + ' ' + JSON.stringify(answer).slice(0, 160))
      if (k !== 'refused') {
        await page.waitForSelector('[data-tq-browser-stalled]', { timeout: 18000 })
        await log(k + ' warning', { ms: Date.now() - t })
      }
      kind = 'form'
      i++
      const ready = await step('go')
      await visible(ready.color)
      await address(ready.url)
      await page.waitForSelector('[data-tq-browser-stalled]', { hidden: true, timeout: 7000 })
    }
    const saved = await step('status')
    const tab = await step('tab')
    assert(tab.done, 'new tab')
    i++
    kind = 'confirm'
    const second = await step('go')
    await visible(second.color)
    await address(second.url)
    await step('untab')
    await visible(saved.color)
    await address(saved.url)
    await log('tab roundtrip', { ok: true })
    let prev = saved
    for (const k of ['form', 'shadow', 'long', 'select', 'hydrate', 'slow', 'redirect', 'frame']) {
      kind = k
      i++
      const t = Date.now()
      const { text } = await step('agent')
      const now = await step('status')
      await visible(now.color)
      await address(now.url)
      const match = text.includes('Receipt ' + i)
      await log('agent open ' + k, { match, ms: Date.now() - t })
      assert(match, text.slice(0, 200))
      await step('back')
      await visible(prev.color)
      await address(prev.url)
      await step('forward')
      await visible(now.color)
      await address(now.url)
      await step('reload')
      await visible(now.color)
      await address(now.url)
      prev = now
    }
    const { answer, card } = await step('hand')
    assert(answer.ok && card, 'missing handoff ' + JSON.stringify(answer))
    await show(s, true)
    await page.waitForSelector('[data-tq-browser-turn]', { timeout: 2500 })
    await visible(prev.color)
    await log('valid handoff', { ok: true })
  } finally {
    await page.screenshot({ path: path.join(out, 'last.png') })
    await step('close')
    await show()
    await gone()
    await rec.stop({ sheet: 0 })
  }
}
async function lifecycle() {
  await page.setViewport({ width: 1366, height: 768 })
  rec = await record(page, path.join(out, 'lifecycle'))
  for (group = 0; group < 3; group++) {
    i = 3000 + group
    kind = 'form'
    await page.evaluate((sid) => window.session(sid), key + group)
    await wait(600)
    if (await page.$('canvas')) throw Error('browser opened before request')
    const start = Date.now()
    const s = await step('start')
    await visible(s.color)
    const open = Date.now() - start
    await page.click('[title^="hide the browser"]')
    await gone()
    await wait(700)
    if (!(await step('status')).state.includes('false')) throw Error('hidden pane still reported visible')
    await page.click('[data-tq-browser-edge]')
    await visible(s.color)
    if (!(await step('status')).state.endsWith('true')) throw Error('shown pane still reported hidden')
    const closing = Date.now()
    await step('close')
    await page.waitForFunction(() => !document.querySelector('canvas'), { timeout: 7000 })
    const line = JSON.stringify({ group, open, close: Date.now() - closing })
    await appendFile(path.join(out, 'checks.jsonl'), line + '\n')
    console.log(line)
  }
  await rec.stop({ sheet: 0 })
}
try {
  if (count === 'paste') await paste()
  else if (count === 'lifecycle') await lifecycle()
  else if (count === 'faults') await faults()
  else
    for (i = 1 + Number(offset); i <= Number(offset) + Number(count); i++) {
      group = Math.floor((i - 1) / 50)
      kind = kinds[(i - 1) % kinds.length]
      const mode = modes[Math.floor((i - 1) / kinds.length) % modes.length]
      const row = { i, group, kind, mode, width: 525 + ((i * 109) % 870), height: 400 + ((i * 17) % 460) },
        first = i % 50 === 1
      if (first) rec = await record(page, path.join(out, 'session-' + group), { fps: 6, secs: 450, mb: 50 })
      const t = Date.now()
      await page.setViewport({ width: row.width, height: row.height })
      try {
        const background = mode === 'background' ? await b.newPage() : null
        const s = await step(first ? 'start' : 'go')
        if (background) {
          await page.bringToFront()
          await background.close()
        }
        row.agent = Date.now() - t
        if (first) await show(s)
        if (!s.state.endsWith('true') || !s.text.includes('Receipt ' + i)) throw Error(JSON.stringify(s))
        await visible(s.color)
        row.paint = Date.now() - t
        if (mode === 'resize')
          await page.setViewport({ width: 560 + ((i * 47) % 820), height: 480 + ((i * 31) % 390) })
        if (mode === 'remount' || mode === 'reconnect' || mode === 'hide') {
          if (mode === 'hide' && !(await step('hide')).state.includes('false')) throw Error('false visibility')
          await show()
          await gone()
          if (mode === 'reconnect') await wait(180)
          if (mode === 'hide' && !(await step('show')).state.endsWith('true')) throw Error('visibility')
          await show(s)
        }
        if (mode === 'transfer') {
          await show(s, true)
          await page.waitForSelector('[data-tq-browser-turn="take"]', { timeout: 1200 })
          await show(s, false)
        }

        await visible(s.color)
        await page.waitForFunction(
          (url) => document.querySelector('[data-tq-browser-address]')?.value === url,
          { timeout: 2200 },
          s.url,
        )
        if (kind !== 'error' && (i % 4 === 1 || first)) {
          const { text } = await step('read')
          if (!text.includes('Receipt ' + i)) throw Error('tool ' + text.slice(0, 165))
          row.tool = true
        }
        if (await page.$('[data-tq-browser-stalled]')) throw Error('false stall')
        row.elapsed = Date.now() - t
      } catch (e) {
        row.error = e.message.slice(0, 260)
        console.log(i, row.error)
        await page.screenshot({ path: path.join(out, 'error-' + i + '.png') })
      }
      if (i % 50 === 0 || i === Number(offset) + Number(count)) {
        const t = Date.now()
        await step('close')
        await show()
        await gone()
        row.close = Date.now() - t
        await rec.stop({ sheet: 0 })
      }
      await appendFile(path.join(out, 'runs.jsonl'), JSON.stringify(row) + '\n')
      results.push(row)
      if (i % 10 === 0) console.log(i, JSON.stringify(row))
      if (results.slice(-5).filter((x) => x.error).length === 5) break
    }
} finally {
  await writeFile(path.join(out, 'sockets.json'), JSON.stringify(trace))
  await b.close()
}
console.log('runs', results.length, 'failed', results.filter((x) => x.error).length, 'UI errors', errors.length)
if (
  errors.length ||
  results.some((x) => x.error) ||
  (!['faults', 'lifecycle', 'paste'].includes(count) && results.length !== +count)
)
  process.exitCode = 1

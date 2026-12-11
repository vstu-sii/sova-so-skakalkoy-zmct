const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const ts = require('typescript')

function client() {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/api.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const exports = {}
  new Function('require', 'exports', code)((id) => {
    assert.equal(id, '@/lib/auth')
    return { getAuthToken: () => 'synthetic-browser-token' }
  }, exports)
  return exports
}

async function scenario(callback) {
  const previous = { fetch: global.fetch, window: global.window, setTimeout: global.setTimeout }
  const storage = new Map()
  global.window = { confirm: () => true, localStorage: {
    getItem: (key) => storage.get(key), setItem: (key, value) => storage.set(key, value), removeItem: (key) => storage.delete(key),
  } }
  global.setTimeout = (cb) => { queueMicrotask(cb); return 0 }
  try { await callback(client(), storage) } finally { Object.assign(global, previous) }
}

test('lost proxy reply is reconciled with GET, never a second POST', async () => {
  await scenario(async (api, storage) => {
    const calls = []
    global.fetch = async (url, options) => {
      calls.push({ url, options })
      assert.equal(options.headers.Authorization, 'Bearer synthetic-browser-token')
      if (options.method === 'POST') return new Response('upstream timed out', { status: 500 })
      return Response.json({ status: calls.length === 2 ? 'processing' : 'published', external_url: 'https://vk.com/wall-123_456', message: 'Опубликовано' })
    }
    const result = await api.publishEventToVk('synthetic-event')
    assert.equal(result.status, 'published')
    assert.equal(calls.filter((c) => c.options.method === 'POST').length, 1)
    const operation = JSON.parse(calls[0].options.body).request_id
    assert.ok(calls.slice(1).every((c) => c.url.endsWith('/'+operation)))
    assert.equal(storage.size, 0)
  })
})

test('unknown outcome keeps the operation key and tells user to inspect VK', async () => {
  await scenario(async (api, storage) => {
    global.fetch = async (_, options) => options.method === 'POST'
      ? new Response('lost reply', { status: 502 })
      : Response.json({ status: 'unknown', message: 'Проверьте стену ВК перед повтором' })
    await assert.rejects(api.publishEventToVk('synthetic-event'), /Проверьте стену/)
    assert.equal(storage.size, 1)
  })
})

test('successful external effect with unsaved DB status is shown as success with warning', async () => {
  await scenario(async (api, storage) => {
    global.fetch = async () => Response.json({ status: 'published', persisted: false, message: 'Пост опубликован; статус не сохранён' })
    const result = await api.publishEventToVk('synthetic-event')
    assert.equal(result.status, 'published')
    assert.match(result.message, /не сохранён/)
    assert.equal(storage.size, 1)
  })
})

test('401 does not poll and does not pretend the post succeeded', async () => {
  await scenario(async (api, storage) => {
    let attempts = 0
    global.fetch = async () => { attempts++; return Response.json({ detail: 'Войдите' }, { status: 401 }) }
    await assert.rejects(api.publishEventToVk('synthetic-event'), /Войдите/)
    assert.equal(attempts, 1)
    assert.equal(storage.size, 0)
  })
})

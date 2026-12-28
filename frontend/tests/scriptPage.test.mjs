import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { computed, createRenderer, h, nextTick, reactive, ref } from 'vue'

// 源码按打包器的写法引入，不带扩展名；组件库只用到消息提示，专项字段组件不渲染
const src = new URL('../src/', import.meta.url).href
const antd = `data:text/javascript,${encodeURIComponent(
  'export const message = { error: m => globalThis.toasts.push(m), warning: m => globalThis.toasts.push(m) }'
)}`
const component = 'data:text/javascript,export default {}'
registerHooks({
  resolve: (specifier, context, next) => {
    if (specifier === 'ant-design-vue') return { url: antd, shortCircuit: true }
    if (specifier.endsWith('.vue')) return { url: component, shortCircuit: true }
    const local = specifier.startsWith('.') && context.parentURL?.startsWith(src)
    return next(local ? `${specifier}.ts` : specifier, context)
  },
})
globalThis.toasts = []
const seen = new Map()
globalThis.localStorage = {
  getItem: key => seen.get(key) ?? null,
  setItem: (key, value) => seen.set(key, value),
}

const { fieldCols } = await import('../src/features/script/controlGrid.ts')
const { useScriptPage } = await import('../src/features/script/useScriptPage.ts')
const { useShellImport } = await import('../src/features/script/useShellImport.ts')

const noop = () => {}
const { render } = createRenderer({
  patchProp: noop,
  insert: noop,
  remove: noop,
  createElement: () => ({}),
  createText: () => ({}),
  createComment: () => ({}),
  setText: noop,
  setElementText: noop,
  parentNode: () => null,
  nextSibling: () => null,
})

const preview = {
  project: { name: 'Demo', label: '演示项目' },
  controllers: [
    { name: 'pc', type: 'Win32' },
    { name: 'adb', type: 'Adb' },
    { name: 'mac', type: 'PlayCover' },
  ],
  resources: [
    { name: 'pc-only', controller: ['pc'] },
    { name: 'official', controller: [] },
    { name: 'bili', controller: [] },
  ],
  options: [],
}
const context = {
  embedded: { copyHealthy: true },
  preferAdb: true,
  emulatorType: 'avd',
  preview,
  previewError: '',
}
const environment = { agents: [], logs: ['完成'], maafwVersion: '5.0', cached: true }

function mount({ info = {}, locked = false, routes = {} } = {}) {
  const calls = []
  const saved = []
  const notices = []
  const values = reactive({
    Info: { Name: '新 M9A 托管', ProjectLabel: '', Controller: '', Resource: '', ...info },
    Game: { PackageName: '' },
    Update: { MirrorChyanCDK: '' },
    game: { game_id: 'emulator' },
  })
  const lockedRef = ref(locked)
  const handlers = {
    'GET ': () => context,
    'GET /update/job': () => ({ state: 'idle', jobId: null, events: [], result: null }),
    'GET /global-cdk': () => ({ cdk: 'global' }),
    'POST /environment': () => ({ job_id: 'env' }),
    'GET /job/env?cursor=0': () => ({
      events: [],
      cursor: 0,
      done: true,
      result: { ok: true, message: '', data: environment },
    }),
    'POST /game-package': ({ resource }) => ({ package: `com.${resource}` }),
    ...routes,
  }
  const panel = {
    target: { scriptId: `script-${seen.size}`, userId: null },
    locale: computed(() => 'zh-CN'),
    locked: computed(() => lockedRef.value),
    busy: computed(() => false),
    values: computed(() => values),
    t: key => key,
    notify: (severity, text) => notices.push([severity, text]),
    request: async (method, path, body) => {
      const key = `${method} ${path.replace(/^\/editor\/script\/[^/]+/, '')}`
      calls.push(key)
      return { ok: true, status: 200, data: await handlers[key](body) }
    },
    saveConfig: async changes => {
      if (lockedRef.value) return { ok: false, code: 'locked', message: '配置已锁定' }
      saved.push(changes.map(({ group, field, value }) => `${group}.${field}=${value}`))
      for (const { group, field, value } of changes) values[group][field] = value
      return { ok: true }
    },
  }
  let page
  const root = {}
  render(
    h({
      setup() {
        page = useScriptPage(panel)
        return () => null
      },
    }),
    root
  )
  return { page, panel, values, locked: lockedRef, calls, saved, notices, unmount: () => render(null, root) }
}

async function settle(until) {
  for (let i = 0; i < 200 && !until(); i++) {
    await new Promise(resolve => setImmediate(resolve))
    await nextTick()
  }
  assert.ok(until(), '等不到预期状态')
}

test('任何格数下最后一行都不留单格', () => {
  for (const [count, last] of [[2, 12], [3, 8], [4, 12], [5, 12], [7, 12], [8, 12]]) {
    const names = Array.from({ length: count }, (_, i) => `f${i}`)
    assert.equal(fieldCols(names)(`f${count - 1}`).xl, last, `${count} 格`)
  }
})

test('读到项目后写回控制方式、资源、项目名、CDK 和包名，并自动备好环境', async () => {
  const { page, saved, calls, notices, unmount } = mount()
  await settle(() => page.env.ready.value && saved.length === 3)
  assert.deepEqual(saved, [
    [
      'Info.Controller=adb',
      'Info.Resource=official',
      'Info.Name=演示项目',
      'Info.ProjectLabel=演示项目',
    ],
    ['Update.MirrorChyanCDK=global'],
    ['Game.PackageName=com.official'],
  ])
  assert.equal(page.cdkPrefilled.value, true)
  assert.equal(page.env.outcome.value, 'cached')
  assert.equal(calls.filter(call => call === 'POST /environment').length, 1)

  // 换资源时包名跟着换
  await page.changeResource('bili')
  assert.deepEqual(saved.at(-1), ['Game.PackageName=com.bili'])
  // 换控制方式：已选的资源还能用就留着，包名也不动
  await page.changeController('pc')
  assert.deepEqual(saved.at(-1), ['Info.Controller=pc'])
  // 用不了才换成新控制方式的第一个，包名跟着换
  await page.changeResource('pc-only')
  await page.changeController('adb')
  assert.deepEqual(saved.slice(-2), [
    ['Info.Controller=adb', 'Info.Resource=official'],
    ['Game.PackageName=com.official'],
  ])
  assert.deepEqual(notices, [])
  unmount()
})

test('用户自己起的名字不动，已有的 CDK 和包名不覆盖', async () => {
  const { page, values, saved, unmount } = mount({
    info: { Name: '我的托管', ProjectLabel: '旧名', Controller: 'pc', Resource: 'pc-only' },
  })
  values.Update.MirrorChyanCDK = 'own'
  values.Game.PackageName = 'com.own'
  await settle(() => page.env.ready.value && saved.length === 1)
  assert.deepEqual(saved, [['Info.ProjectLabel=演示项目']])
  unmount()
})

test('托管在跑时不写配置也不准备环境，跑完补上', async () => {
  const { page, locked, saved, calls, unmount } = mount({ locked: true })
  await settle(() => page.preview.value && !page.loading.value)
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(saved.length, 0)
  assert.ok(!calls.includes('POST /environment'))
  locked.value = false
  await settle(() => page.env.ready.value && saved.length === 3)
  unmount()
})

test('环境准备失败留下日志和原因，不自动重来，点「重试」才强制重做', async () => {
  let result = { ok: false, message: '下载失败', detail: { data: { logs: ['第一行', '超时'] } } }
  const forces = []
  const { page, values, calls, notices, unmount } = mount({
    routes: {
      'POST /environment': ({ force }) => (forces.push(force), { job_id: 'env' }),
      'GET /job/env?cursor=0': () => ({ events: [], cursor: 0, done: true, result }),
    },
  })
  await settle(() => page.env.failed.value)
  assert.equal(page.env.message.value, '下载失败')
  assert.deepEqual(page.env.logs.value, ['第一行', '超时'])
  assert.deepEqual(notices, [['error', '下载失败']])
  // 换游戏目标会重新读一次项目
  values.game.game_id = 'other'
  await settle(() => calls.filter(call => call === 'GET ').length === 2 && !page.loading.value)
  assert.deepEqual(forces, [false])
  result = { ok: true, message: '', data: environment }
  await page.rebuildEnv()
  assert.deepEqual(forces, [false, true])
  assert.equal(page.env.ready.value, true)
  unmount()
})

test('接回后台的更新：过程接着走，期间不准备环境，换了文件就重新读项目，看过一次不再显示', async t => {
  t.mock.method(globalThis, 'setTimeout', fn => setImmediate(fn))
  const events = [{ stage: 'downloading', percent: 40, message: '' }]
  const running = { state: 'running', jobId: 'job', events, result: null }
  const finished = {
    ...running,
    state: 'finished',
    result: { code: 200, message: '更新完成', data: { updated: true, installable: true } },
  }
  let job = running
  const { page, panel, calls, unmount } = mount({ routes: { 'GET /update/job': () => job } })
  await settle(() => page.update.applying.value && page.preview.value)
  assert.equal(page.update.progress.value.phase, 'downloading')
  assert.ok(!calls.includes('POST /environment'))
  job = finished
  await settle(() => page.env.ready.value)
  assert.equal(page.update.applying.value, false)
  assert.equal(page.update.progress.value.message, '更新完成')
  assert.equal(calls.filter(call => call === 'GET ').length, 2)
  assert.equal(seen.get(`maafw-seen-update:${panel.target.scriptId}`), 'job')
  unmount()
})

test('更新请求断开后接着等后台的结果', async t => {
  t.mock.method(globalThis, 'setTimeout', fn => setImmediate(fn))
  let job = { state: 'idle', jobId: null, events: [], result: null }
  let polls = 0
  const { page, unmount } = mount({
    routes: {
      'GET /update/job': () => {
        if (job.state === 'running' && ++polls > 3) {
          job = { ...job, state: 'finished', result: { code: 500, message: '校验失败', data: null } }
        }
        return job
      },
      'POST /update': async () => {
        job = { state: 'running', jobId: 'lost', events: [], result: null }
        await new Promise(resolve => setImmediate(resolve))
        throw new TypeError('Failed to fetch')
      },
    },
  })
  await settle(() => page.env.ready.value)
  await page.update.apply()
  assert.equal(page.update.applying.value, false)
  assert.equal(page.update.progress.value.phase, 'failed')
  assert.equal(page.update.progress.value.message, '校验失败')
  unmount()
})

test('更新失败后留着检查结果可以直接重试，检查失败才清掉', async () => {
  const found = { installable: true, updated: false }
  const reply = { ok: true, message: '', job_id: null, data: found, events: [] }
  const failure = { ...reply, ok: false, message: '下载失败', data: null }
  const replies = [reply, failure, failure]
  const { page, unmount } = mount({ routes: { 'POST /update': () => replies.shift() } })
  await settle(() => page.env.ready.value)
  await page.update.check()
  await page.update.apply()
  assert.equal(page.update.progress.value.phase, 'failed')
  assert.deepEqual(page.update.result.value, found)
  await page.update.check()
  assert.equal(page.update.result.value, null)
  unmount()
})

test('引导末步：导入后留在本页，建成的从列表去掉，没建成的可以再试', async () => {
  const shells = ['a', 'b', 'c'].map(id => ({ id, name: id, userName: id, source: 'MXU' }))
  const imported = []
  const { page, notices, unmount } = mount({
    routes: {
      'POST /shell': () => ({ data: shells }),
      'POST /shell/import': ({ instances }) => {
        imported.push(instances)
        if (imported.length === 3) throw new Error('连不上')
        return {
          data: instances.map(id =>
            id === 'b' && imported.length === 1
              ? { instanceId: id, success: false, error: '写入失败' }
              : { instanceId: id, success: true, userId: id, name: id }
          ),
        }
      },
    },
  })
  const shell = useShellImport(page)
  await shell.scan()
  assert.deepEqual(shell.selected.value, ['a', 'b', 'c'])
  shell.selected.value = ['a', 'b']
  await shell.scan()
  assert.deepEqual(shell.selected.value, ['a', 'b'])

  await shell.submit()
  assert.deepEqual(notices.at(-1), ['success', 'shellImportDone'])
  assert.equal(globalThis.toasts.length, 1)
  assert.deepEqual(shell.instances.value.map(item => item.id), ['b', 'c'])
  assert.deepEqual(shell.selected.value, ['b'])
  await shell.submit()
  // 再回到这一步也不重新列出导入过的
  await shell.scan()
  assert.deepEqual(shell.instances.value.map(item => item.id), ['c'])
  await shell.submit()
  assert.equal(imported.length, 2)
  shell.selected.value = ['c']
  await shell.submit()
  assert.deepEqual(notices.at(-1), ['error', 'shellImportAllFailedWithReason'])
  assert.deepEqual(imported, [['a', 'b'], ['b'], ['c']])
  assert.equal(shell.working.value, false)
  unmount()
})

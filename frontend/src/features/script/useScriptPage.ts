import type { PluginPanelChange, PluginPanelContext, PluginPanelValue } from '@auto-mas/host'
import { provideOperationFeedback } from '../../shared/operationFeedback'
import { requestEditor } from '../../shared/requestEditor'
import { useRequireSaved } from '../../shared/requireSaved'
import { panelTranslator } from '../../shared/translatePanel'
import type { MaaFWEmbeddedStatus, MaaFWInterfacePreviewData } from '../../shared/types'
import { computed, onMounted, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { DEFAULT_SCRIPT_NAMES } from './flavor'
import { resolveMaaFWProjectName } from './maafwProjectName'
import { useEnvPrepare } from './useEnvPrepare'
import { useProjectImport } from './useProjectImport'
import { useProjectUpdate } from './useProjectUpdate'

interface ScriptContext {
  /** 还没导入过项目时为空 */
  embedded: MaaFWEmbeddedStatus | null
  /** 绑定的游戏目标是模拟器 */
  preferAdb: boolean
  emulatorType: string | null
  preview: MaaFWInterfacePreviewData | null
  /** 导入过却读不出项目的原因 */
  previewError: string
}

export const isDirectControllerType = (type: string) => type === 'Adb' || type === 'Win32'

/**
 * 托管页与引导页共用的状态：读项目，读到之后把控制方式、资源、项目名写回配置，备好运行环境；
 * 导入、环境准备、更新各有自己的「正在进行」，不互相把整页置灰。
 */
export function useScriptPage(panel: PluginPanelContext) {
  const t = panelTranslator(panel)
  const requireSaved = useRequireSaved(t)
  const {
    run,
    disabled,
    report: notifyError,
  } = provideOperationFeedback(
    () => panel.locked.value || panel.busy.value,
    message => panel.notify('error', message),
    { lockWhileWorking: false }
  )
  let disposed = false
  onScopeDispose(() => {
    disposed = true
  })
  // 离开页面后还没做完的步骤会因为面板只读而失败，不再打扰用户
  const report = (cause: unknown) => {
    if (!disposed) notifyError(cause)
  }

  const stored = (group: string, field: string) => panel.values.value[group]?.[field]
  const storedText = (group: string, field: string) => String(stored(group, field) ?? '').trim()
  const changed = (group: string, field: string, value: PluginPanelValue): PluginPanelChange[] =>
    stored(group, field) === value ? [] : [{ group, field, value }]
  async function save(changes: PluginPanelChange[]) {
    if (changes.length) requireSaved(await panel.saveConfig(changes, 'commit'))
  }

  // ---- 读项目 ----
  const context = shallowRef<ScriptContext | null>(null)
  const loading = ref(true)
  const embedded = computed(() => context.value?.embedded ?? null)
  const preview = computed(() => context.value?.preview ?? null)
  const previewError = computed(() => context.value?.previewError ?? '')
  /** 项目已导入到自己的目录：目录固定在那里，要换项目得新建托管 */
  const directoryLocked = computed(() => embedded.value?.copyHealthy === true)

  let request = 0
  let settleRequested = false
  const settlePending = ref(false)

  /** `settle` 为真时，读到之后还要写回默认选择、项目名、CDK 与包名 */
  async function load(settle = true) {
    const current = ++request
    settleRequested ||= settle
    loading.value = true
    try {
      const next = await requestEditor<ScriptContext>(panel, 'GET')
      if (current !== request) return
      context.value = next
      if (next.previewError) report(next.previewError)
      settlePending.value = settleRequested
      settleRequested = false
    } catch (cause) {
      if (current === request) report(cause)
    } finally {
      if (current === request) loading.value = false
    }
  }

  // ---- 控制方式与资源：存的值不可用时按默认规则选，下拉显示的始终是实际生效的那个 ----
  const controllers = computed(() => preview.value?.controllers ?? [])
  function resolveController(name: string) {
    const direct = controllers.value.filter(item => isDirectControllerType(item.type))
    return (
      direct.find(item => item.name === name) ??
      (context.value?.preferAdb ? direct.find(item => item.type === 'Adb') : undefined) ??
      direct[0]
    )
  }
  function resourcesFor(controllerName: string) {
    return (preview.value?.resources ?? []).filter(
      item =>
        !controllerName || !item.controller.length || item.controller.includes(controllerName)
    )
  }
  const controller = computed(() => resolveController(storedText('Info', 'Controller')))
  const resources = computed(() => resourcesFor(controller.value?.name ?? ''))
  const resource = computed(
    () =>
      resources.value.find(item => item.name === storedText('Info', 'Resource')) ??
      resources.value[0]
  )

  /** 已选的资源在新控制方式下还能用就留着，用不了才换成第一个，包名跟着新资源走 */
  function changeController(value: unknown) {
    const next = resolveController(String(value ?? ''))?.name ?? ''
    if (next === storedText('Info', 'Controller')) return
    const options = resourcesFor(next)
    const kept = options.some(item => item.name === storedText('Info', 'Resource'))
    return run(async () => {
      await save([
        ...changed('Info', 'Controller', next),
        ...(kept ? [] : changed('Info', 'Resource', options[0]?.name ?? '')),
      ])
      if (!kept) await syncPackageName(true)
    })
  }

  function changeResource(value: unknown) {
    const next = String(value ?? '') || (resources.value[0]?.name ?? '')
    return run(async () => {
      await save(changed('Info', 'Resource', next))
      await syncPackageName(true)
    })
  }

  /**
   * 游戏包名按所选资源推断，推得出就直接填上。读到项目时只补空的；换资源时覆盖——包名本来就跟
   * 服务器走（官服 / B 服不是一个包）。推不出或有多个候选就不动。
   */
  async function syncPackageName(overwrite: boolean) {
    const name = resource.value?.name
    if (!name || (!overwrite && storedText('Game', 'PackageName'))) return
    const resolved = await requestEditor<{ package: string | null }>(
      panel,
      'POST',
      '/game-package',
      { resource: name }
    ).catch(() => null)
    if (resolved?.package) await save(changed('Game', 'PackageName', resolved.package))
  }

  // ---- 项目名：托管名还是默认名、空、或上次自动起的项目名时跟着改，用户自己起的不动 ----
  function projectNameChanges() {
    const name = resolveMaaFWProjectName(preview.value?.project)
    if (!name) return []
    const current = storedText('Info', 'Name')
    const automatic =
      !current ||
      DEFAULT_SCRIPT_NAMES.includes(current) ||
      current === storedText('Info', 'ProjectLabel')
    return [
      ...(automatic ? changed('Info', 'Name', name) : []),
      ...changed('Info', 'ProjectLabel', name),
    ]
  }

  // ---- 导入、更新、运行环境 ----
  const env = useEnvPrepare(panel, t, report)
  /** 项目文件换过了：重新读项目，之前备好的环境不算数 */
  function reloadChanged() {
    env.reset()
    return load()
  }
  const project = useProjectImport(panel, t, report, reloadChanged)
  const update = useProjectUpdate(panel, reloadChanged)
  const rebuilding = ref(false)

  // 读到项目就备环境。托管在跑、项目在更新时占着目录，准备必然被拒，等它们结束再补；
  // 失败后不自动重来，由用户点「重试」。项目没变过时后端直接沿用上次结果，不会重装
  const shouldPrepare = computed(
    () =>
      preview.value !== null &&
      !loading.value &&
      !panel.locked.value &&
      !project.importing.value &&
      update.resumeChecked.value &&
      !update.applying.value &&
      !rebuilding.value &&
      !env.ready.value &&
      !env.preparing.value &&
      !env.failed.value
  )
  watch(shouldPrepare, wanted => {
    if (wanted) void env.prepare()
  })

  /** 「准备运行环境」按钮（失败时即「重试」）：项目再读一遍，环境真的重新准备一次 */
  async function rebuildEnv() {
    rebuilding.value = true
    try {
      await load()
      if (preview.value) await env.prepare(true)
    } finally {
      rebuilding.value = false
    }
  }

  // ---- Mirror 酱 CDK：托管没填过时填上 MAS 更新设置里的那份，用户不用在两处各填一遍 ----
  const cdkPrefilled = ref(false)
  let prefillChecked = false
  async function prefillCdk() {
    if (prefillChecked || storedText('Update', 'MirrorChyanCDK')) return
    prefillChecked = true
    const cdk = await requestEditor<{ cdk: string }>(panel, 'GET', '/global-cdk')
      .then(data => data.cdk.trim())
      .catch(() => '')
    // 等待期间用户可能已经自己填了
    if (!cdk || storedText('Update', 'MirrorChyanCDK')) return
    await save(changed('Update', 'MirrorChyanCDK', cdk))
    cdkPrefilled.value = true
  }

  async function settle() {
    try {
      if (preview.value) {
        await save([
          ...changed('Info', 'Controller', controller.value?.name ?? ''),
          ...changed('Info', 'Resource', resource.value?.name ?? ''),
          ...projectNameChanges(),
        ])
      }
      await prefillCdk()
      await syncPackageName(false)
    } catch (cause) {
      report(cause)
    }
  }
  // 导入会短暂锁住托管，锁着时写配置会被拒，等解锁再写
  let settling = Promise.resolve()
  watch(
    () => settlePending.value && !disabled.value,
    ready => {
      if (!ready) return
      settlePending.value = false
      settling = settling.then(settle)
    }
  )

  // 换了游戏目标：是不是模拟器、是哪种模拟器都可能变，控制方式的默认选择和截图 / 输入方式跟着变
  watch(
    () => stored('game', 'game_id'),
    () => void load(false)
  )

  onMounted(() => {
    void update.resume()
    void load()
  })

  return {
    panel,
    t,
    run,
    disabled,
    report,
    save,
    changed,
    storedText,
    loading,
    embedded,
    preview,
    previewError,
    directoryLocked,
    emulatorType: computed(() => context.value?.emulatorType ?? null),
    controllers,
    controller,
    resources,
    resource,
    changeController,
    changeResource,
    env,
    rebuildEnv,
    project,
    update,
    cdkPrefilled,
  }
}

export type ScriptPage = ReturnType<typeof useScriptPage>

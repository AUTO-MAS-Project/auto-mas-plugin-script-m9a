import type { PluginPanelContext } from '@auto-mas/host'
import { panelTranslator } from '../../shared/translatePanel'
import { requestEditor } from '../../shared/requestEditor'
import { computed, type Ref } from 'vue'
import type {
  MaaFWInterfacePreviewData,
  MaaFWPresetInfo,
  MaaFWTaskInfo,
  MaaFWTaskSnapshot,
} from '../../shared/types'
import {
  buildProjectPresetAppliedSnapshot,
  isPresetAvailableForController,
  selectPresetTemplateQueue,
} from './maafwPresetQueue'
import {
  buildMaaFWQueueReplacement,
  countMaaFWQueueReplacementImports,
  describeMaaFWQueueSource,
  maafwPasswordFields,
  type MaaFWQueueSource,
} from './maafwQueueSource'
import {
  addMaaFWQueueTemplate,
  buildMaaFWQueueTemplateSnapshot,
  parseMaaFWQueueTemplates,
  removeMaaFWQueueTemplate,
  renameMaaFWQueueTemplate,
  type MaaFWQueueTemplate,
} from './maafwQueueTemplates'
import { resolveMaaFWTaskName } from './maafwTaskInstance'
import { normalizeTaskSnapshot } from './maafwTaskSnapshot'

const displayName = (task: MaaFWTaskInfo) => task.label || task.name

export type QueueTemplateView = MaaFWQueueSource & { name: string }
export type PresetTemplateView = {
  preset: MaaFWPresetInfo
  unavailable: boolean
  chips: { id: string; label: string }[]
}

export function useQueueSources({
  panel,
  run,
  preview,
  snapshot,
  taskByName,
  available,
  controller,
  resource,
  templatesRaw,
  managed,
  save,
}: {
  panel: PluginPanelContext
  run: (operation: () => Promise<void>) => Promise<void>
  preview: Ref<MaaFWInterfacePreviewData | null>
  snapshot: Ref<MaaFWTaskSnapshot>
  taskByName: Ref<Map<string, MaaFWTaskInfo>>
  available: Ref<MaaFWTaskInfo[]>
  controller: Ref<string>
  resource: Ref<string>
  templatesRaw: Ref<string>
  managed: (task: MaaFWTaskInfo) => boolean
  save: (snapshot: MaaFWTaskSnapshot, preset: string) => Promise<void>
}) {
  const t = panelTranslator(panel)
  const nameOf = (id: string) => resolveMaaFWTaskName(id, taskByName.value)
  const pretask = (id: string) => taskByName.value.get(nameOf(id))?.entry === 'MXU_PRETASK'
  const active = computed(() => new Map(available.value.map(task => [task.name, task])))
  const passwords = computed(() => maafwPasswordFields(preview.value?.options ?? []))
  const templates = computed(() => parseMaaFWQueueTemplates(templatesRaw.value))

  function describe(raw: MaaFWTaskSnapshot) {
    return describeMaaFWQueueSource(
      normalizeTaskSnapshot(raw, preview.value, { keepMissing: true }),
      {
        taskByName: taskByName.value,
        availableTaskByName: active.value,
        isManagedTask: managed,
        passwordFields: passwords.value,
        displayName,
      }
    )
  }

  const queueTemplates = computed(() =>
    templates.value.map(({ name, snapshot }) => ({
      name,
      ...describe(snapshot),
    }))
  )

  // 用不了的预设也要列出它包含的任务，否则卡片是空的
  const selectable = computed(
    () =>
      new Map(
        [...taskByName.value].filter(([, task]) => !task.unselectableReason && !managed(task))
      )
  )
  const presetQueues = computed(() =>
    (preview.value?.presets ?? []).flatMap(preset => {
      const source = normalizeTaskSnapshot(preset.snapshot, preview.value)
      const unavailable =
        !isPresetAvailableForController(preset, controller.value) ||
        Boolean(preset.resource?.length && !preset.resource.includes(resource.value))
      const queue = selectPresetTemplateQueue(
        source.taskOrder,
        preset.snapshot,
        unavailable ? selectable.value : active.value,
        taskByName.value,
        pretask
      )
      if (!queue && !unavailable) return []
      const entries = queue ? [...queue.pretaskEntries, ...queue.entries] : []
      return [
        {
          preset,
          unavailable,
          source,
          queue,
          chips: entries.map(({ id, task }) => ({ id, label: displayName(task) })),
        },
      ]
    })
  )
  const draft = computed(() => describe(snapshot.value).chips.filter(chip => !chip.invalid))

  async function applyPreset(name: string) {
    const item = presetQueues.value.find(candidate => candidate.preset.name === name)
    if (!item?.queue || item.unavailable) return false
    // 预设会带上自己的全局选项，队列为空也可能覆盖用户已填的值
    const overwritable =
      snapshot.value.taskOrder.length > 0 || Object.keys(snapshot.value.globalOptions ?? {}).length > 0
    if (overwritable && !((await panel.confirm({ message: t('confirmReplace') })).confirmed)) return false
    const { queue, source } = item
    const next = buildProjectPresetAppliedSnapshot(
      queue.entries,
      source.taskOptions,
      queue.pretasks,
      queue.pretaskEntries,
      snapshot.value,
      pretask,
      nameOf
    )
    await save(
      {
        ...next,
        globalOptions: { ...snapshot.value.globalOptions, ...source.globalOptions },
      },
      name
    )
    return true
  }

  /** 用来源的队列替换当前队列，返回实际导入的任务数；要不要先问由调用方定 */
  async function replace(source: MaaFWQueueSource) {
    if (!source.entries.length) throw new Error(t('emptySource'))
    const count = countMaaFWQueueReplacementImports(source, snapshot.value, pretask)
    const next = buildMaaFWQueueReplacement(source, snapshot.value, pretask, passwords.value)
    await save({ ...next, globalOptions: snapshot.value.globalOptions }, '')
    return count
  }

  async function applyTemplate(name: string) {
    const template = queueTemplates.value.find(item => item.name === name)
    if (!template) return false
    if (
      snapshot.value.taskOrder.length &&
      !(await panel.confirm({ message: t('confirmReplace') })).confirmed
    )
      return false
    await replace(template)
    return true
  }

  async function refreshTemplates() {
    const { templates: latest } = await requestEditor<{ templates: string }>(panel, 'GET')
    templatesRaw.value = latest
    return latest
  }

  // 模板是同一托管的账号共用的：先读最新的列表再改，不拿页面上那份旧的去覆盖别处刚存的
  async function persistTemplates(
    mutate: (latest: MaaFWQueueTemplate[]) => MaaFWQueueTemplate[] | null
  ) {
    const before = await refreshTemplates()
    const latest = parseMaaFWQueueTemplates(before)
    const next = mutate(latest)
    if (!next) throw new Error(t('queueTemplateNameExists'))
    if (next === latest) return
    const result = await requestEditor<{ templates: string }>(panel, 'PUT', '/templates', {
      before,
      templates: next,
    })
    templatesRaw.value = result.templates
  }

  function addTemplate(name: string) {
    return run(async () => {
      const { taskOptions, taskLabels, taskChecked, taskSchedules } = snapshot.value
      const template = buildMaaFWQueueTemplateSnapshot(
        draft.value,
        taskOptions,
        passwords.value,
        taskLabels,
        taskChecked,
        taskSchedules
      )
      await persistTemplates(latest => addMaaFWQueueTemplate(latest, { name, snapshot: template }))
    })
  }

  return {
    describe,
    queueTemplates,
    presetTemplates: presetQueues,
    draft,
    replace,
    applyTemplate,
    applyPreset,
    refreshTemplates,
    addTemplate,
    renameTemplate: (name: string, nextName: string) =>
      run(() =>
        persistTemplates(latest =>
          // 原模板已经被别处删掉：列表换成最新的就行，不提示重名
          latest.some(item => item.name === name)
            ? renameMaaFWQueueTemplate(latest, name, nextName)
            : latest
        )
      ),
    deleteTemplate: (name: string) =>
      run(() => persistTemplates(latest => removeMaaFWQueueTemplate(latest, name))),
  }
}

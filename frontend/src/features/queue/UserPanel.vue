<script setup lang="ts">
import { dropdownPopup } from '../../shared/popup'
import { DEFAULT_DROPDOWN_OVERLAY_STYLE, resolvePluginPopupContainer } from '@auto-mas/controls'
import { restoreMaaFWShellGlobalInputs } from './maafwGlobalOptions'
import type { PluginPanelContext } from '@auto-mas/host'
import { provideOperationFeedback } from '../../shared/operationFeedback'
import { panelTranslator } from '../../shared/translatePanel'
import { requestEditor } from '../../shared/requestEditor'
import { useRequireSaved } from '../../shared/requireSaved'
import {
  computed,
  h,
  onMounted,
  onUnmounted,
  ref,
  shallowRef,
  watch,
  type VNodeChild,
} from 'vue'
import draggable from 'vuedraggable'
import { HistoryOutlined, PlusOutlined } from '@ant-design/icons-vue'
import { NoData, SectionCard } from '@auto-mas/ui'
import MaaFWNewBadge from './MaaFWNewBadge.vue'
import MaaFWQueueTaskRow from './MaaFWQueueTaskRow.vue'
import MaaFWQueueContextBar from './MaaFWQueueContextBar.vue'
import MaaFWQueueGlobalOptionsRow from './MaaFWQueueGlobalOptionsRow.vue'
import MaaFWQueueEmptyTemplates from './MaaFWQueueEmptyTemplates.vue'
import MaaFWQueueTemplateModal from './MaaFWQueueTemplateModal.vue'
import MaaFWGlobalOptionsPanel from './MaaFWGlobalOptionsPanel.vue'
import MaaFWTaskConfigPanel from './MaaFWTaskConfigPanel.vue'
import ShellQueueImportSection from './ShellQueueImportSection.vue'
import { useQueueSources } from './useQueueSources'
import type { MaaFWQueueSource } from './maafwQueueSource'
import { buildMaaFWAssetUrl } from './maafwAsset'
import { provideMaaFWAssets } from './queuePanel'
import { queueCopyIndices, reorderVisibleQueue } from './maafwQueueOrder'
import {
  buildMaaFWAddTaskMenuGroups,
  matchesMaaFWAddTaskKeyword,
  maafwAddTaskSearchText,
  MAAFW_ADD_TASK_UNGROUPED_KEY,
} from './maafwAddTaskMenu'
import { accountOf } from './accountOf'
import { isMaaFWTaskActiveFor } from './maafwHiddenTasks'
import { findMaaFWCheckboxCountViolations, isMaaFWOptionActiveFor } from './maafwOptionValues'
import { provideOptionDrafts } from './optionDrafts'
import {
  maafwMissingTaskName,
  markMaaFWTasksSeen,
  resolveMaaFWNewTaskNames,
} from './maafwTaskChanges'
import {
  buildMaaFWTaskInstanceIds,
  MAAFW_MAX_TASK_REPEAT_COUNT,
  resolveMaaFWTaskName,
} from './maafwTaskInstance'
import {
  applyMaaFWTaskWeekdaysSelection,
  duplicateMaaFWQueuedTask,
  MAAFW_TASK_LABEL_MAX_LENGTH,
  normalizeTaskSnapshot,
  withMaaFWTaskLabel,
} from './maafwTaskSnapshot'
import {
  isSupportedMaaFWControllerType,
  type MaaFWInterfacePreviewData,
  type MaaFWTaskInfo,
  type MaaFWTaskSnapshot,
} from '../../shared/types'

type Context = {
  controller: string
  resource: string
  preferAdb: boolean
  templates: string
  managedEntries: string[]
  accountSwitchEntry: string
  accountSwitchResource: string | null
  preview: MaaFWInterfacePreviewData | null
}

const props = defineProps<{ panel: PluginPanelContext }>()
const { panel } = props
const t = panelTranslator(panel)
const requireSaved = useRequireSaved(t)
const { disabled, working, run, report } = provideOperationFeedback(
  () => panel.locked.value || panel.busy.value,
  message => panel.notify('error', message),
  { lockWhileWorking: false }
)
const drafts = provideOptionDrafts()
const scriptId = panel.target.scriptId!

const context = shallowRef<Context>()
let contextRequest = 0
const loadingContext = ref(true)
const preview = computed(() => context.value?.preview ?? null)
provideMaaFWAssets(panel, computed(() => preview.value?.path))
const tasks = computed(() => new Map(preview.value?.tasks.map(task => [task.name, task])))
const optionMap = computed(() => new Map(preview.value?.options.map(opt => [opt.name, opt])))
const sourceSnapshot = computed(() => {
  void panel.configRevision.value
  return panel.values.value.Task?.TaskSnapshot
})
const importedSnapshot = shallowRef<MaaFWTaskSnapshot>()
watch(sourceSnapshot, () => {
  importedSnapshot.value = undefined
})

const snapshot = computed(() =>
  normalizeTaskSnapshot(
    importedSnapshot.value ??
      (typeof sourceSnapshot.value === 'string' ? sourceSnapshot.value : null),
    preview.value,
    { keepMissing: true }
  )
)

const selected = ref('')
const globalSelected = ref(false)
const templatesOpen = ref(false)
const templatesRaw = ref('')
const renameOpen = ref(false)
const renameDraft = ref('')
const renameTaskId = ref('')
const contextTaskId = ref('')
const contextMenuOpen = ref(false)
const ADD_TASK_MENU_COLUMN_STYLE = { ...DEFAULT_DROPDOWN_OVERLAY_STYLE, minWidth: '180px' }

const controller = computed(() => {
  const controllers =
    preview.value?.controllers.filter(item => isSupportedMaaFWControllerType(item.type)) ?? []
  return (
    controllers.find(item => item.name === context.value?.controller) ??
    (context.value?.preferAdb ? controllers.find(item => item.type === 'Adb') : undefined) ??
    controllers[0]
  )
})
const controllerName = computed(() => controller.value?.name ?? '')
const resource = computed(() => {
  const resources =
    preview.value?.resources.filter(
      item => !item.controller.length || item.controller.includes(controllerName.value)
    ) ?? []
  return resources.find(item => item.name === context.value?.resource) ?? resources[0]
})
const resourceName = computed(() => resource.value?.name ?? '')

const managed = (task: MaaFWTaskInfo | undefined) =>
  !!task?.entry && !!context.value?.managedEntries.includes(task.entry)

const available = computed(() =>
  [...tasks.value.values()].filter(
    task =>
      !task.unselectableReason &&
      !managed(task) &&
      isMaaFWTaskActiveFor(task, controllerName.value, resourceName.value)
  )
)

type AddTaskOption = {
  value: string
  label: VNodeChild
  searchText: string
  children?: AddTaskOption[]
}

// 用户没见过的任务（项目更新新增或改了 name）标 NEW，露过一次面下次进来就不再标。
// 每次保存都会重读项目，只往里并，标记在这次停留期间一直在
const newTaskNames = ref<ReadonlySet<string>>(new Set())
watch(preview, data => {
  if (!data) return
  const names = resolveMaaFWNewTaskNames(
    scriptId,
    data.tasks.map(task => task.name)
  )
  newTaskNames.value = new Set([...newTaskNames.value, ...names])
})
const isNewTask = (task: MaaFWTaskInfo) => newTaskNames.value.has(task.name)
const shownNewTasks = computed(() => available.value.filter(isNewTask).map(task => task.name))
watch(shownNewTasks, names => markMaaFWTasksSeen(scriptId, names))

/** 选项文字后面挂 NEW 标签（任务）或一个点（含新任务的分组） */
const markedLabel = (text: string, dot: boolean) =>
  h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: '6px' } }, [
    text,
    h(MaaFWNewBadge, { dot }),
  ])

const addTaskOptions = computed<AddTaskOption[]>(() => {
  const groups = buildMaaFWAddTaskMenuGroups(available.value, preview.value?.groups ?? [])
  const leaf = (task: MaaFWTaskInfo) => {
    const text = task.label || task.name
    return {
      value: task.name,
      label: isNewTask(task) ? markedLabel(text, false) : text,
      searchText: maafwAddTaskSearchText(task, text),
    }
  }
  if (!groups.some(group => group.key !== MAAFW_ADD_TASK_UNGROUPED_KEY)) {
    return available.value.map(leaf)
  }
  return groups.map(group => {
    const text = t('addTaskGroupCount', {
      name: group.key === MAAFW_ADD_TASK_UNGROUPED_KEY ? t('addTaskUngrouped') : group.label,
      count: group.tasks.length,
    })
    return {
      value: group.key,
      label: group.tasks.some(isNewTask) ? markedLabel(text, true) : text,
      searchText: text,
      children: group.tasks.map(leaf),
    }
  })
})
const addTaskSearch = { filter: matchesMaaFWAddTaskKeyword, matchInputWidth: false }

const nameOf = (id: string) => resolveMaaFWTaskName(id, tasks.value)
const taskFor = (id: string) => tasks.value.get(nameOf(id))
const pretask = (id: string) => taskFor(id)?.entry === 'MXU_PRETASK'

const visibleOrder = computed(() =>
  snapshot.value.taskOrder.filter(id => {
    const task = taskFor(id)
    return (
      !task || managed(task) || isMaaFWTaskActiveFor(task, controllerName.value, resourceName.value)
    )
  })
)

const copyIndices = computed(() => queueCopyIndices(visibleOrder.value, taskTitle))
const hiddenTaskNames = computed(() => {
  const shown = new Set(visibleOrder.value)
  return snapshot.value.taskOrder.filter(id => !shown.has(id)).map(taskTitle)
})

const draggableItems = computed({
  get: () => visibleOrder.value.map(id => ({ id })),
  set: (items: { id: string }[]) => {
    const current = visibleOrder.value
    const next = items.map(item => item.id)
    if (next.some((id, index) => pretask(id) !== pretask(current[index]))) return
    const taskOrder = reorderVisibleQueue(snapshot.value.taskOrder, current, next)
    void run(() => save({ ...snapshot.value, taskOrder }))
  },
})

function canDragTask({
  draggedContext,
}: {
  draggedContext: { element: { id: string }; futureIndex: number }
}) {
  return (
    Boolean(taskFor(draggedContext.element.id)) &&
    pretask(draggedContext.element.id) === pretask(visibleOrder.value[draggedContext.futureIndex])
  )
}

const unselectableNotices = computed(() => {
  const groups = new Map<string, string[]>()
  for (const name of new Set(visibleOrder.value.map(nameOf))) {
    const task = tasks.value.get(name)
    if (!task?.unselectableReason) continue
    const group = groups.get(task.unselectableReason) ?? []
    group.push(task.label || task.name)
    groups.set(task.unselectableReason, group)
  }
  return [...groups].map(([reason, names]) =>
    t('maafwUnselectableTaskNotice', {
      reason,
      tasks: names.join(t('maafwUnselectableTaskSeparator')),
    })
  )
})

const managedAlert = computed(() => {
  const ids = snapshot.value.taskOrder.filter(id => managed(taskFor(id)))
  if (!ids.length) return null
  const separator = t('maafwUnselectableTaskSeparator')
  if (resourceName.value === context.value?.accountSwitchResource) {
    const accounts = ids.flatMap(id => {
      const task = taskFor(id)!
      if (task.entry !== context.value?.accountSwitchEntry || !snapshot.value.taskChecked[id])
        return []
      const account = accountOf(task, snapshot.value.taskOptions[id], preview.value!.options)
      return account ? [account] : []
    })
    if (accounts.length >= 2)
      return {
        warning: true,
        message: t('managedTaskWarning', {
          count: accounts.length,
          accounts: accounts.join(separator),
        }),
      }
  }
  const names = new Set(ids.map(id => taskFor(id)?.label || nameOf(id)))
  return { warning: false, message: t('managedTaskNotice', { tasks: [...names].join(separator) }) }
})

const selectedTask = computed(() => taskFor(selected.value))
const hasGlobalOptions = computed(() =>
  Boolean(
    preview.value?.globalOption.some(name => {
      const option = optionMap.value.get(name)
      return (
        option &&
        option.type !== 'hotkey' &&
        isMaaFWOptionActiveFor(option, controllerName.value, resourceName.value)
      )
    })
  )
)
const globalPanelActive = computed(() => globalSelected.value && hasGlobalOptions.value)

const sources = useQueueSources({
  panel,
  run,
  preview,
  snapshot,
  taskByName: tasks,
  available,
  controller: controllerName,
  resource: resourceName,
  templatesRaw,
  managed,
  save,
})
const { queueTemplates, presetTemplates, draft } = sources

function applyTemplate(name: string) {
  return run(async () => {
    if (!(await sources.applyTemplate(name))) return
    templatesOpen.value = false
    selectFirstTask()
  })
}

async function replaceQueue(source: MaaFWQueueSource) {
  const count = await sources.replace(source)
  selectFirstTask()
  return count
}

// 别的账号可能刚改过模板
watch(templatesOpen, open => {
  if (open) void sources.refreshTemplates().catch(report)
})

function applyPreset(name: string) {
  return run(async () => {
    if (!(await sources.applyPreset(name))) return
    templatesOpen.value = false
    selectFirstTask()
  })
}

function selectTask(id: string) {
  globalSelected.value = false
  selected.value = id
}

// 整个队列换掉后，右栏从新队列的第一个任务看起
function selectFirstTask() {
  selectTask(visibleOrder.value[0] ?? '')
}

function onImported(value: MaaFWTaskSnapshot, maskedGlobalInputs: Record<string, string[]>) {
  importedSnapshot.value = {
    ...value,
    globalOptions: restoreMaaFWShellGlobalInputs(
      value.globalOptions,
      snapshot.value.globalOptions,
      maskedGlobalInputs
    ),
  }
  selectFirstTask()
}

function openRowMenu(id: string) {
  contextTaskId.value = id
  selectTask(id)
}

const contextTask = computed(() => taskFor(contextTaskId.value))
const canDuplicate = computed(() => {
  const task = contextTask.value
  return Boolean(
    task &&
    available.value.includes(task) &&
    snapshot.value.taskOrder.filter(id => nameOf(id) === task.name).length <
      MAAFW_MAX_TASK_REPEAT_COUNT
  )
})

const contextRowShown = computed(() => visibleOrder.value.includes(contextTaskId.value))
watch(contextRowShown, shown => {
  if (!shown) contextMenuOpen.value = false
})

async function confirmRemove(id: string) {
  if ((await panel.confirm({ message: t('deleteThisTask2'), danger: true })).confirmed) await remove(id)
}

function useRowMenu({ key }: { key: string }) {
  const id = contextTaskId.value
  contextMenuOpen.value = false
  if (key === 'duplicate') return duplicate(id)
  if (key === 'delete') return confirmRemove(id)
  renameTaskId.value = id
  renameDraft.value = taskTitle(id)
  renameOpen.value = true
}

function optionNamesFor(task: MaaFWTaskInfo | undefined, id: string) {
  if (!task) return []
  if (pretask(id)) return task.option
  return [
    ...new Set([
      ...(resource.value?.option ?? []),
      ...(controller.value?.option ?? []),
      ...task.option,
    ]),
  ]
}

const selectedOptions = computed(() => optionNamesFor(selectedTask.value, selected.value))

const issueIds = computed(() => {
  const set = new Set<string>()
  if (!optionMap.value.size) return set
  for (const id of visibleOrder.value) {
    const task = taskFor(id)
    if (!task || snapshot.value.taskChecked[id] === false) continue
    const violations = findMaaFWCheckboxCountViolations(
      optionNamesFor(task, id),
      optionMap.value,
      snapshot.value.taskOptions[id],
      { controllerName: controllerName.value, resourceName: resourceName.value }
    )
    if (violations.length) set.add(id)
  }
  return set
})

watch(visibleOrder, order => {
  if (!order.includes(selected.value)) selected.value = order[0] ?? ''
})

const unsubscribeReload = panel.onConfigReloaded(() => {
  importedSnapshot.value = undefined
  void reload().catch(report)
})
onUnmounted(() => {
  contextRequest++
  unsubscribeReload()
})

// 离页前把没失焦的输入存上；不符合项目要求、存不进去的问一声。
// 锁定或忙时宿主不让弹确认，直接放行，否则离不开页面
panel.registerBeforeLeave?.(async ({ confirm }) => {
  if (panel.locked.value || panel.busy.value) return true
  if (await drafts.flush()) return true
  const { confirmed } = await confirm({
    title: t('unsavedTitle'),
    message: t('unsavedMessage'),
    confirmText: t('leavePage'),
    cancelText: t('keepEditing'),
    danger: true,
  })
  return confirmed
})

function taskTitle(id: string) {
  return (
    snapshot.value.taskLabels?.[id] ||
    taskFor(id)?.label ||
    taskFor(id)?.name ||
    maafwMissingTaskName(id)
  )
}

function rowWeekdays(id: string) {
  if (
    !taskFor(id) ||
    pretask(id) ||
    managed(taskFor(id)) ||
    snapshot.value.taskChecked[id] === false
  )
    return null
  const days = snapshot.value.taskSchedules?.[id]?.weekdays
  return days && days.length > 0 && days.length < 7 ? days : null
}

async function reload() {
  const request = ++contextRequest
  const revision = panel.configRevision.value
  const isCurrent = () => request === contextRequest && revision === panel.configRevision.value
  try {
    const next = await requestEditor<Context>(panel, 'GET')
    if (!isCurrent()) return
    context.value = next
    templatesRaw.value = next.templates
  } catch (cause) {
    if (isCurrent()) throw cause
  }
}

onMounted(async () => {
  loadingContext.value = true
  try {
    await run(reload)
    if (visibleOrder.value.length) selected.value = visibleOrder.value[0]
    else if (hasGlobalOptions.value) globalSelected.value = true
  } finally {
    loadingContext.value = false
  }
})

async function save(next: MaaFWTaskSnapshot, preset = '') {
  const changes = [
    {
      group: 'Task',
      field: 'TaskSnapshot',
      value: JSON.stringify({ ...next, keepUnchecked: true }),
    },
    { group: 'Task', field: 'SelectedPreset', value: preset },
  ]
  requireSaved(await panel.saveConfig(changes, 'commit'))
  importedSnapshot.value = undefined
}

function handleAddTask(path: string[] | undefined) {
  const taskName = path?.at(-1)
  if (!taskName) return
  return run(async () => {
    const task = tasks.value.get(taskName)
    if (!task) return
    const next = snapshot.value
    const ids = buildMaaFWTaskInstanceIds(task.name, task.repeatCount, next.taskOrder)
    const order = [...next.taskOrder, ...ids]
    await save({
      ...next,
      taskOrder: [...order.filter(pretask), ...order.filter(id => !pretask(id))],
      taskChecked: { ...next.taskChecked, ...Object.fromEntries(ids.map(id => [id, true])) },
    })
    globalSelected.value = false
    selected.value = ids[0]
    newTaskNames.value = new Set([...newTaskNames.value].filter(name => name !== taskName))
  })
}

function toggleChecked(id: string) {
  const current = snapshot.value.taskChecked[id] !== false
  return run(() =>
    save({
      ...snapshot.value,
      taskChecked: { ...snapshot.value.taskChecked, [id]: !current },
    })
  )
}

function duplicate(id: string) {
  return run(async () => {
    const result = duplicateMaaFWQueuedTask(snapshot.value, id, nameOf(id))
    if (!result) return
    await save(result.snapshot)
    globalSelected.value = false
    selected.value = result.taskId
  })
}

function move(id: string, offset: -1 | 1) {
  return run(async () => {
    const order = [...snapshot.value.taskOrder]
    const sibling = visibleOrder.value[visibleOrder.value.indexOf(id) + offset]
    if (!sibling || pretask(id) !== pretask(sibling)) return
    const from = order.indexOf(id)
    const to = order.indexOf(sibling)
    ;[order[from], order[to]] = [order[to], order[from]]
    await save({ ...snapshot.value, taskOrder: order })
  })
}

function remove(id: string) {
  return run(async () => {
    const next = normalizeTaskSnapshot(
      {
        ...snapshot.value,
        taskOrder: snapshot.value.taskOrder.filter(item => item !== id),
      },
      preview.value,
      { keepMissing: true }
    )
    await save(next)
    if (selected.value === id) selected.value = visibleOrder.value[0] ?? ''
  })
}

function updateWeekdays(id: string, days: number[]) {
  return run(() =>
    save({ ...snapshot.value, ...applyMaaFWTaskWeekdaysSelection(snapshot.value, id, days) })
  )
}

function saveTaskOptions(id: string, values: MaaFWTaskSnapshot['taskOptions'][string]) {
  return save({
    ...snapshot.value,
    taskOptions: { ...snapshot.value.taskOptions, [id]: values },
  })
}

function saveGlobalOptions(values: NonNullable<MaaFWTaskSnapshot['globalOptions']>) {
  return save({ ...snapshot.value, globalOptions: values })
}

function commitLabel() {
  if (disabled.value || !renameOpen.value) return
  const id = renameTaskId.value
  const task = taskFor(id)
  if (!task) return
  renameOpen.value = false
  const taskLabels = withMaaFWTaskLabel(
    snapshot.value.taskLabels,
    id,
    renameDraft.value,
    task.label || task.name
  )
  return run(() => save({ ...snapshot.value, taskLabels }))
}
</script>

<template>
  <a-form layout="vertical" class="m9a-panel">
    <SectionCard variant="plain" :title="t('taskQueueConfiguration')">
      <template #actions>
        <a-space>
          <ShellQueueImportSection
            :panel="panel"
            :describe="sources.describe"
            :replace="replaceQueue"
            :disabled="disabled || !preview"
            @imported="onImported"
          />
          <a-button
            v-if="props.panel.hasBackupTargets?.value"
            size="small"
            @click="props.panel.openRestoreModal?.()"
          >
            <template #icon><HistoryOutlined /></template>
            {{ t('configRestoreTitle') }}
          </a-button>
        </a-space>
      </template>

      <a-alert
        v-for="notice in unselectableNotices"
        :key="notice"
        class="queue-hint"
        type="info"
        show-icon
        :message="notice"
      />
      <a-alert
        v-if="managedAlert"
        class="queue-hint"
        :type="managedAlert.warning ? 'warning' : 'info'"
        show-icon
        :message="managedAlert.message"
      />

      <div v-if="loadingContext" class="task-loading">
        <a-spin :tip="t('readingInterfaceJson')">
          <a-alert
            type="info"
            show-icon
            :message="t('loadingMaafwProjectInterface')"
            :description="t('readingTaskOptionPreset')"
          />
        </a-spin>
      </div>
      <NoData v-else-if="!preview" :description="t('projectRequired')" class="task-empty">
        <a-button v-if="panel.openScriptSettings" @click="panel.openScriptSettings()">
          {{ t('openScriptSettings') }}
        </a-button>
      </NoData>

      <a-row
        v-else
        :gutter="24"
        class="task-editor-layout"
        :class="{ 'queue-layout-with-hints': managedAlert || unselectableNotices.length }"
      >
        <a-col :xs="24" :lg="9" class="task-list-column">
          <div class="column-header">
            <span class="column-title">{{ t('queue') }}</span>
            <div class="column-actions">
              <a-button
                v-if="visibleOrder.length || queueTemplates.length"
                type="link"
                size="small"
                @click="templatesOpen = true"
              >
                {{ t('queueTemplate') }}
              </a-button>
              <a-cascader
                :value="[]"
                :options="addTaskOptions"
                :show-search="addTaskSearch"
                :get-popup-container="resolvePluginPopupContainer"
                :dropdown-menu-column-style="ADD_TASK_MENU_COLUMN_STYLE"
                :placeholder="t('addTask')"
                :disabled="disabled || !available.length"
                expand-trigger="hover"
                class="add-task-cascader"
                @change="handleAddTask"
              >
                <template #suffixIcon>
                  <MaaFWNewBadge v-if="shownNewTasks.length" />
                  <PlusOutlined v-else />
                </template>
              </a-cascader>
            </div>
          </div>

          <div class="task-list">
            <div class="task-list-pinned">
              <MaaFWQueueContextBar
                :panel="panel"
                :preview-data="preview"
                :hidden-queue-tasks="hiddenTaskNames"
                :effective-controller-name="controllerName"
                :effective-resource-name="resourceName"
              />
              <MaaFWQueueGlobalOptionsRow
                v-if="hasGlobalOptions"
                :selected="globalPanelActive"
                @select="globalSelected = true"
              />
            </div>
            <MaaFWQueueEmptyTemplates
              v-if="!visibleOrder.length && (queueTemplates.length || presetTemplates.length)"
              :queue-templates="queueTemplates"
              :preset-templates="presetTemplates"
              @apply-queue-template="applyTemplate"
              @apply-preset-template="applyPreset"
            />
            <NoData
              v-else-if="!visibleOrder.length"
              :description="t('addTaskAbove')"
              class="task-queue-empty"
            />
            <a-dropdown
              v-else
              v-bind="dropdownPopup"
              :open="contextMenuOpen"
              :trigger="['contextmenu']"
              @open-change="(open: boolean) => (contextMenuOpen = open && Boolean(contextTaskId))"
            >
              <div class="task-queue-menu-area" @contextmenu.capture="contextTaskId = ''">
                <draggable
                  v-model="draggableItems"
                  item-key="id"
                  :animation="200"
                  handle=".task-drag-handle"
                  ghost-class="task-row-ghost"
                  chosen-class="task-row-chosen"
                  drag-class="task-row-drag"
                  :disabled="disabled"
                  :move="canDragTask"
                  class="task-queue-list"
                >
                  <template #item="{ element, index }">
                    <MaaFWQueueTaskRow
                      :entry="{
                        name: taskTitle(element.id),
                        index: copyIndices.get(element.id) ?? null,
                        missing: !taskFor(element.id),
                      }"
                      :selected="!globalPanelActive && selected === element.id"
                      :skipped="snapshot.taskChecked[element.id] === false"
                      :disabled="disabled"
                      :can-move-up="
                        index > 0 && pretask(element.id) === pretask(visibleOrder[index - 1])
                      "
                      :can-move-down="
                        index + 1 < visibleOrder.length &&
                        pretask(element.id) === pretask(visibleOrder[index + 1])
                      "
                      :option-issue="issueIds.has(element.id)"
                      :weekdays="rowWeekdays(element.id)"
                      :icon-url="buildMaaFWAssetUrl(preview?.path, taskFor(element.id)?.icon)"
                      @select="selectTask(element.id)"
                      @open-menu="openRowMenu(element.id)"
                      @toggle-checked="toggleChecked(element.id)"
                      @move="offset => move(element.id, offset)"
                      @delete="remove(element.id)"
                    />
                  </template>
                </draggable>
              </div>
              <template #overlay>
                <a-menu @click="useRowMenu">
                  <template v-if="contextTask">
                    <a-menu-item key="duplicate" :disabled="disabled || !canDuplicate">{{
                      t('queueTaskDuplicate')
                    }}</a-menu-item>
                    <a-menu-item key="rename" :disabled="disabled">{{
                      t('queueTaskRename')
                    }}</a-menu-item>
                  </template>
                  <a-menu-item key="delete" danger :disabled="disabled">{{
                    t('queueTaskDelete')
                  }}</a-menu-item>
                </a-menu>
              </template>
            </a-dropdown>
          </div>
        </a-col>

        <a-col :xs="24" :lg="15" class="task-option-column">
          <div class="column-header">{{ t('taskConfiguration') }}</div>
          <MaaFWGlobalOptionsPanel
            v-if="hasGlobalOptions"
            v-show="globalPanelActive"
            :preview="preview"
            :values="snapshot.globalOptions ?? {}"
            :controller="controllerName"
            :resource="resourceName"
            :save="saveGlobalOptions"
          />
          <MaaFWTaskConfigPanel
            v-show="!globalPanelActive"
            :panel="panel"
            :preview-data="preview"
            :selected-task="selectedTask"
            :selected-task-id="selected"
            :title="taskTitle(selected)"
            :index="copyIndices.get(selected)"
            :task-snapshot="snapshot"
            :option-names="selectedOptions"
            :effective-controller-name="controllerName"
            :effective-resource-name="resourceName"
            :show-weekdays="!managed(selectedTask)"
            :disabled="disabled"
            :save="values => saveTaskOptions(selected, values)"
            @weekdays-update="updateWeekdays"
            @delete-selected-task="remove(selected)"
          />
        </a-col>
      </a-row>
    </SectionCard>

    <MaaFWQueueTemplateModal
      v-model:open="templatesOpen"
      :panel="panel"
      :queue-templates="queueTemplates"
      :preset-templates="presetTemplates"
      :draft="draft"
      :disabled="disabled || working"
      @apply-queue-template="applyTemplate"
      @apply-preset-template="applyPreset"
      @save-queue-template="sources.addTemplate"
      @rename-queue-template="sources.renameTemplate"
      @delete-queue-template="sources.deleteTemplate"
    />

    <a-modal
      v-model:open="renameOpen"
      wrap-class-name="mas-plugin-m9a_adapter"
      :title="t('queueTaskRenameTitle')"
      width="480px"
      :ok-text="t('ok')"
      :cancel-text="t('cancel')"
      :ok-button-props="{ disabled }"
      destroy-on-close
      @ok="commitLabel"
    >
      <a-input
        v-model:value="renameDraft"
        :placeholder="t('taskLabel')"
        :maxlength="MAAFW_TASK_LABEL_MAX_LENGTH"
        :disabled="disabled"
        autofocus
        @press-enter="commitLabel"
      />
    </a-modal>
  </a-form>
</template>

<style scoped>
.form-section {
  margin-bottom: 24px;
}

.task-loading {
  padding: 24px;
}

.task-loading :deep(.ant-spin-container) {
  opacity: 1;
}

.task-empty {
  padding: 24px;
  border: 1px dashed var(--ant-color-border);
  border-radius: 8px;
}

/* 左右两栏等高、高度固定：队列再长也不把页面撑长，各自在框里滚 */
.task-editor-layout {
  height: 640px;
}

.task-list-column,
.task-option-column {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

/* 两栏标题行同高：左边有 32px 的级联选择器，右边只有文字，不定高的话两个框的顶边差 7px */
.column-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 32px;
  margin-bottom: 16px;
  color: var(--ant-color-text);
  font-size: 16px;
  font-weight: 600;
}

.column-title {
  white-space: nowrap;
}

.column-actions {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 0;
}

.add-task-cascader {
  flex: 0 1 220px;
  min-width: 140px;
}

.task-list {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 8px;
  overflow-x: hidden;
  overflow-y: auto;
  background: var(--ant-color-bg-container);
}

.task-list-pinned {
  position: sticky;
  top: 0;
  z-index: 1;
  flex: none;
  background: var(--ant-color-bg-container);
}

/* 右键菜单的触发区：撑满队列框余下的高度（基准 0 才是定高），拖拽列表的 min-height: 100% 才有定高可依 */
.task-queue-menu-area {
  flex: 1 0 0;
}

.task-queue-list {
  min-height: 100%;
}

/* 搜索时悬停出现的清除图标和后缀在同一个位置：加号和它一样大看不出来，NEW 标签更宽会露半截 */
:deep(.add-task-cascader:has(.ant-select-clear):hover .ant-select-arrow) {
  opacity: 0;
}

/* 与 :lg 断点对齐：栅格在 992px 以下就折成上下两块，定高要在同一宽度放开，否则两栏叠在 640px 里溢出 */
@media (max-width: 991px) {
  .column-header {
    flex-direction: column;
    align-items: stretch;
  }

  /* 折成上下两块后整行不再定高，改成每一栏各自定高 */
  .task-editor-layout {
    height: auto;
    row-gap: 16px;
  }

  .task-list-column,
  .task-option-column {
    height: 420px;
  }

  .add-task-cascader {
    flex: 1 1 auto;
  }

  .task-editor-layout :deep(.ant-col) {
    max-width: 100%;
    flex: 0 0 100%;
  }
}
</style>

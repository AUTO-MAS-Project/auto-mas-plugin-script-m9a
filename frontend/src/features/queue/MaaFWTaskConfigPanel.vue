<template>
  <div v-if="selectedTask" class="task-option-panel">
    <div class="selected-task-header">
      <img
        v-if="resolveMaaFWAssetUrl(selectedTask.icon)"
        :src="resolveMaaFWAssetUrl(selectedTask.icon)"
        alt=""
        width="32"
        height="32"
        class="selected-task-icon"
        @error="hideBrokenMaaFWIcon"
        @load="showLoadedMaaFWIcon"
      />
      <div class="selected-task-heading">
        <div class="selected-task-title">
          {{ title }}
          <span v-if="index !== undefined" class="task-copy-index"> #{{ index }} </span>
        </div>
        <!-- 入口 | 分组：原来是队列行里的两个标签，挪到这里当副标题 -->
        <div class="selected-task-meta">{{ selectedTaskMeta }}</div>
      </div>
    </div>
    <!-- 运行日在选项之前：多数任务每天跑，七天全勾时收成一行；前置任务与特调受管任务不受它影响，不显示 -->
    <MaaFWTaskWeekdaysField
      v-if="showWeekdays && selectedTask.entry !== 'MXU_PRETASK'"
      :key="`weekdays-${selectedTaskId}`"
      :weekdays="selectedWeekdays"
      :disabled="disabled"
      class="selected-task-weekdays"
      @update="weekdays => emit('weekdaysUpdate', selectedTaskId, weekdays)"
    />
    <!-- 按选中的实例重建：搜索词与没提交的草稿不带到下一个任务 -->
    <TaskOptions
      :key="selectedTaskId"
      :panel="panel"
      :names="optionNames"
      :options="previewData.options"
      :values="taskSnapshot.taskOptions[selectedTaskId] ?? {}"
      :controller="effectiveControllerName"
      :resource="effectiveResourceName"
      :base-path="previewData.path"
      :save="save"
    />
    <div v-if="selectedTask.description" class="selected-task-description">
      <div class="selected-task-description-label">
        {{ t('taskDescriptionLabel') }}
      </div>
      <MaaFWDescriptionView
        :panel="panel"
        :content="selectedTask.description"
        :base-path="previewData.path"
      />
    </div>
    <!-- 删除放在内容底部：危险操作不常驻标题行，与旧版位置一致 -->
    <div class="delete-task-zone">
      <ConfirmActionButton
        risk="low"
        tone="danger"
        type="text"
        size="small"
        class="delete-task-button"
        :title="t('deleteThisTask2')"
        :ok-text="t('ok')"
        :cancel-text="t('cancel')"
        :disabled="disabled"
        :confirm="() => emit('deleteSelectedTask')"
      >
        <template #icon>
          <DeleteOutlined />
        </template>
        {{ t('queueTaskDelete') }}
      </ConfirmActionButton>
    </div>
  </div>
  <div v-else-if="selectedTaskId" class="task-option-panel">
    <div class="selected-task-header">
      <div class="selected-task-heading">
        <div class="selected-task-title task-title-missing">
          {{ title }}
          <span v-if="index !== undefined" class="task-copy-index"> #{{ index }} </span>
        </div>
        <div class="selected-task-meta">{{ t('missingTaskHint') }}</div>
      </div>
    </div>
    <div v-if="missingTaskSettings.length > 0" class="missing-task-settings">
      <div class="missing-task-settings-title">{{ t('missingTaskSettings') }}</div>
      <div v-for="row in missingTaskSettings" :key="row.key" class="missing-task-setting">
        <span class="missing-task-setting-label">{{ row.label }}</span>
        <span class="missing-task-setting-value">{{ row.value }}</span>
      </div>
    </div>
    <!-- 删除放在内容底部：危险操作不常驻标题行，与旧版位置一致 -->
    <div class="delete-task-zone">
      <ConfirmActionButton
        risk="low"
        tone="danger"
        type="text"
        size="small"
        class="delete-task-button"
        :title="t('deleteThisTask2')"
        :ok-text="t('ok')"
        :cancel-text="t('cancel')"
        :disabled="disabled"
        :confirm="() => emit('deleteSelectedTask')"
      >
        <template #icon>
          <DeleteOutlined />
        </template>
        {{ t('queueTaskDelete') }}
      </ConfirmActionButton>
    </div>
  </div>
  <div v-else class="task-option-empty">
    <NoData :description="t('pickTaskLeftConfigure')" />
  </div>
</template>

<script setup lang="ts">
import { panelTranslator } from '../../shared/translatePanel'
import type { PluginPanelContext } from '@auto-mas/host'
import { computed } from 'vue'
import { ConfirmActionButton, NoData } from '@auto-mas/ui'
import { DeleteOutlined } from '@ant-design/icons-vue'
import type {
  MaaFWInterfacePreviewData,
  MaaFWTaskInfo,
  MaaFWTaskOptionValue,
  MaaFWTaskSnapshot,
} from '../../shared/types'
import MaaFWDescriptionView from './MaaFWDescriptionView.vue'
import MaaFWTaskWeekdaysField from './MaaFWTaskWeekdaysField.vue'
import TaskOptions from './TaskOptions.vue'
import { buildMaaFWAssetUrl } from './maafwAsset'
import { hideBrokenMaaFWIcon, showLoadedMaaFWIcon } from './maafwIconImage'
import { describeMaaFWMissingTaskSettings } from './maafwTaskChanges'
import { maafwDisplayedTaskWeekdays } from './maafwTaskSnapshot'

const props = defineProps<{
  panel: PluginPanelContext
  previewData: MaaFWInterfacePreviewData
  selectedTask?: MaaFWTaskInfo
  selectedTaskId: string
  title: string
  index?: number
  taskSnapshot: MaaFWTaskSnapshot
  optionNames: string[]
  effectiveControllerName: string
  effectiveResourceName: string
  showWeekdays: boolean
  disabled: boolean
  save: (values: Record<string, MaaFWTaskOptionValue>) => Promise<void>
}>()

const emit = defineEmits<{
  weekdaysUpdate: [taskId: string, weekdays: number[]]
  deleteSelectedTask: []
}>()
const t = panelTranslator(props.panel)
const resolveMaaFWAssetUrl = (path?: string | null) =>
  buildMaaFWAssetUrl(props.previewData.path, path)
const selectedTaskMeta = computed(() => {
  const task = props.selectedTask
  if (!task) return ''
  const groups = new Map(
    props.previewData.groups.map(group => [group.name, group.label || group.name])
  )
  return [task.entry || task.name, ...task.group.map(group => groups.get(group) ?? group)].join(
    ' | '
  )
})
const selectedWeekdays = computed(() =>
  maafwDisplayedTaskWeekdays(props.taskSnapshot, props.selectedTaskId)
)
const missingTaskSettings = computed(() =>
  describeMaaFWMissingTaskSettings(
    props.taskSnapshot.taskOptions[props.selectedTaskId],
    props.previewData.options,
    t('missingTaskValueSeparator'),
    t('missingTaskFieldSeparator')
  )
)
</script>

<style scoped>
.task-option-panel {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px;
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 8px;
  background: var(--ant-color-bg-container);
}

.selected-task-header {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--ant-color-border-secondary);
}

.selected-task-heading {
  flex: 1;
  min-width: 0;
}

.selected-task-icon {
  width: 32px;
  height: 32px;
  object-fit: contain;
  flex: 0 0 auto;
}

.selected-task-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--ant-color-text);
}

.selected-task-meta {
  margin-top: 4px;
  color: var(--ant-color-text-tertiary);
  font-size: 13px;
}

/* 同一个任务被加了多份时的副本序号（与队列行同一样式） */
.task-copy-index {
  margin-left: 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--ant-color-text-tertiary);
}

.task-title-missing {
  color: var(--ant-color-text-tertiary);
  font-weight: 400;
  text-decoration: line-through;
}

.selected-task-description {
  margin: 20px 0 0;
  padding: 16px 0 0;
  border-top: 1px solid var(--ant-color-border-secondary);
}

.selected-task-description-label {
  margin-bottom: 6px;
  color: var(--ant-color-text-secondary);
  font-size: 12px;
  font-weight: 600;
}

.missing-task-settings {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px 16px;
  border-radius: 6px;
  background: var(--ant-color-fill-quaternary);
}

.missing-task-settings-title {
  color: var(--ant-color-text-secondary);
  font-size: 13px;
  font-weight: 500;
}

.missing-task-setting {
  display: flex;
  gap: 16px;
}

.missing-task-setting-label {
  flex: none;
  width: 120px;
  color: var(--ant-color-text-secondary);
  overflow-wrap: anywhere;
}

.missing-task-setting-value {
  min-width: 0;
  color: var(--ant-color-text);
  overflow-wrap: anywhere;
}

.task-option-empty {
  display: flex;
  flex: 1;
  min-height: 0;
  align-items: center;
  justify-content: center;
  border: 1px dashed var(--ant-color-border);
  border-radius: 8px;
}

/* 标题行右侧的小号删除：标题再长也不把它挤下去 */
.delete-task-zone {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--ant-color-border-secondary);
}

.delete-task-button {
  margin-top: 0;
}

/* 运行日接在选项编辑器后面，间距同编辑器里各项之间 */
.selected-task-weekdays {
  margin-bottom: 16px;
}
</style>

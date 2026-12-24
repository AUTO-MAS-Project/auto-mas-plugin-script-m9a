<script setup lang="ts">
import { selectPopup } from '../../shared/popup'
import { computed } from 'vue'
import { SectionCard } from '@auto-mas/ui'
import ConfigField from './ConfigField.vue'
import FieldLabel from './FieldLabel.vue'
import TaskLimitField from './TaskLimitField.vue'
import {
  buildPeriodTaskOptions,
  periodTaskUpdate,
  PERIOD_KEYS,
  visiblePeriodTasks,
  type PeriodKey,
} from './periodTasks'
import type { ScriptPage } from './useScriptPage'

const { page } = defineProps<{ page: ScriptPage }>()
const { panel, t, run, disabled, save, preview } = page

const replayHint = computed(() =>
  panel.groups.value
    .find(group => group.name === 'Run')
    ?.hints.find(hint => hint.field === 'failure_replay_enabled')
)

const taskOptions = computed(() => buildPeriodTaskOptions(preview.value?.tasks ?? []))
const taskNames = computed(() => new Set(taskOptions.value.map(option => option.value)))
const taskEditingDisabled = computed(() => disabled.value || !taskNames.value.size)

function periodValues(field: PeriodKey) {
  return visiblePeriodTasks(panel.values.value.Run?.[field], taskNames.value)
}

function updatePeriod(field: PeriodKey, selected: unknown) {
  const value = periodTaskUpdate(
    panel.values.value.Run?.[field],
    selected,
    taskNames.value,
    disabled.value
  )
  if (value === null) return
  return run(() => save([{ group: 'Run', field, value }]))
}
</script>

<template>
  <SectionCard variant="plain" :title="t('run')">
    <a-form layout="vertical">
      <a-row :gutter="24">
        <a-col :xs="24" :md="8">
          <ConfigField
            :panel="panel"
            group="Run"
            field="ProxyTimesLimit"
            kind="number"
            :min="0"
            :max="9999"
          />
        </a-col>
        <a-col :xs="24" :md="8">
          <ConfigField
            :panel="panel"
            group="Run"
            field="RunTimesLimit"
            kind="number"
            :min="1"
            :max="9999"
          />
        </a-col>
        <a-col :xs="24" :md="8">
          <ConfigField
            :panel="panel"
            group="Run"
            field="RunTimeLimit"
            kind="number"
            :min="1"
            :max="9999"
          />
        </a-col>
        <a-col v-for="field in PERIOD_KEYS" :key="field" :xs="24" :md="8">
          <a-form-item>
            <template #label><FieldLabel :text="t(field)" /></template>
            <a-select
              v-bind="selectPopup"
              :value="periodValues(field)"
              mode="multiple"
              size="large"
              :options="taskOptions"
              :disabled="taskEditingDisabled"
              option-filter-prop="label"
              show-search
              max-tag-count="responsive"
              style="width: 100%"
              @change="(value: unknown) => updatePeriod(field, value)"
            />
          </a-form-item>
        </a-col>
        <a-col :xs="24" :md="12">
          <ConfigField
            :panel="panel"
            group="Run"
            field="TaskTimeLimit"
            kind="number"
            :min="0"
            :max="9999"
          />
        </a-col>
        <a-col :xs="24" :md="12">
          <!-- 按任务单独设置：摘要 + 弹窗；原地打转检测的开关也在这个弹窗里 -->
          <TaskLimitField :page="page" :tasks="taskOptions" :disabled="taskEditingDisabled" />
        </a-col>
      </a-row>
      <ConfigField
        v-if="replayHint"
        :panel="panel"
        group="Run"
        field="failure_replay_enabled"
        kind="toggle"
        :hint="t('failureReplayHint')"
        :disabled="!replayHint.editable"
      />
    </a-form>
  </SectionCard>
</template>

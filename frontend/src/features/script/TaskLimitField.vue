<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { SettingOutlined } from '@ant-design/icons-vue'
import { AppModal, SwitchTile } from '@auto-mas/ui'
import FieldLabel from './FieldLabel.vue'
import { MODAL_CLASS } from './flavor'
import { parseTaskLimitOverrides, taskLimitChanges } from './taskTimeLimits'
import type { ScriptPage } from './useScriptPage'

const props = defineProps<{
  page: ScriptPage
  /** 项目的全部任务（与周期跳过下拉同一份选项） */
  tasks: Array<{ value: string; label: string }>
  /** 没读到项目或没有任务时不能设置 */
  disabled: boolean
}>()
const { panel, t, run, save } = props.page

const limits = computed(() =>
  parseTaskLimitOverrides(panel.values.value.Run?.['TaskTimeLimitOverrides'])
)
const loopGuard = computed(() => Boolean(panel.values.value.Run?.['LoopGuard']))
const defaultMinutes = computed(() => Number(panel.values.value.Run?.['TaskTimeLimit'] ?? 0))
const summary = computed(() => {
  const n = Object.keys(limits.value).length
  return n > 0 ? t('taskTimeLimitChanged', { n }) : t('taskLimitDefault')
})

const open = ref(false)
const saving = ref(false)
const search = ref('')
const draft = reactive(new Map<string, number | null>())
const loopGuardDraft = ref<boolean>()

const shownTasks = computed(() => {
  const query = search.value.trim().toLowerCase()
  if (!query) return props.tasks
  return props.tasks.filter(({ label, value }) => `${label}\n${value}`.toLowerCase().includes(query))
})
/** 留空 = 跟随默认；填了数字（含 0 = 不限、含等于默认值）就算单独设置 */
function minutesOf(name: string) {
  if (draft.has(name)) return draft.get(name) ?? null
  return Object.hasOwn(limits.value, name) ? limits.value[name]! : null
}
const anyChanged = computed(() => props.tasks.some(({ value }) => minutesOf(value) !== null))
const defaultText = computed(() =>
  defaultMinutes.value > 0
    ? t('taskTimeLimitDefault', { n: defaultMinutes.value })
    : t('taskTimeLimitDefaultUnlimited')
)

function openModal() {
  search.value = ''
  draft.clear()
  loopGuardDraft.value = undefined
  open.value = true
}

function setMinutes(name: string, value: number | string | null) {
  draft.set(name, value === null || value === '' ? null : Number(value))
}

function resetAll() {
  for (const { value } of props.tasks) draft.set(value, null)
}

function submit() {
  const changes = taskLimitChanges(
    limits.value,
    draft,
    new Set(props.tasks.map(({ value }) => value)),
    loopGuard.value,
    loopGuardDraft.value,
    props.disabled
  )
  saving.value = true
  return run(async () => {
    await save(changes)
    open.value = false
  }).finally(() => {
    saving.value = false
  })
}
</script>

<template>
  <a-form-item>
    <template #label><FieldLabel :text="t('taskLimits')" /></template>
    <a-input-group compact class="m9a-path-group">
      <a-input :value="summary" size="large" readonly />
      <a-button size="large" class="m9a-path-btn" :disabled="disabled" @click="openModal">
        <template #icon><SettingOutlined /></template>
        {{ t('taskTimeLimitSet') }}
      </a-button>
    </a-input-group>
  </a-form-item>

  <AppModal
    v-model:open="open"
    :wrap-class-name="MODAL_CLASS"
    :title="t('taskLimits')"
    :width="560"
    :ok-text="t('taskTimeLimitSave')"
    :cancel-text="t('cancel')"
    :ok-disabled="disabled"
    :submitting="saving"
    @ok="submit"
  >
    <SwitchTile
      :checked="loopGuardDraft ?? loopGuard"
      :title="t('LoopGuard')"
      :disabled="disabled"
      class="m9a-limit-guard"
      @change="(checked: boolean) => (loopGuardDraft = checked)"
    />
    <div class="m9a-limit-sub">{{ t('taskTimeLimitModalSub') }}</div>
    <a-input v-model:value="search" allow-clear :placeholder="t('chooseTask')" />
    <div class="m9a-limit-list">
      <div v-for="item in shownTasks" :key="item.value" class="m9a-limit-row">
        <span class="m9a-limit-label" :title="item.label">{{ item.label }}</span>
        <span v-if="minutesOf(item.value) !== null" class="m9a-limit-default">
          {{ defaultText }}
          <a v-if="!disabled" @click="setMinutes(item.value, null)">
            {{ t('taskTimeLimitRestore') }}
          </a>
        </span>
        <a-input-number
          :value="minutesOf(item.value)"
          :min="0"
          :max="9999"
          :precision="0"
          :disabled="disabled"
          :placeholder="String(defaultMinutes)"
          class="m9a-limit-input"
          @update:value="(value: number | string | null) => setMinutes(item.value, value)"
        />
      </div>
    </div>
    <template #footer-left>
      <a-button
        type="link"
        class="m9a-limit-reset"
        :disabled="!anyChanged || disabled"
        @click="resetAll"
      >
        {{ t('taskTimeLimitRestoreAll') }}
      </a-button>
    </template>
  </AppModal>
</template>

<style scoped>
.m9a-limit-guard {
  height: auto;
  margin-bottom: 12px;
}

.m9a-limit-sub {
  padding-bottom: 8px;
  color: var(--ant-color-text-secondary);
}

.m9a-limit-list {
  margin-top: 8px;
}

.m9a-limit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}

.m9a-limit-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--ant-color-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.m9a-limit-default {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
  white-space: nowrap;
}

.m9a-limit-default a {
  color: var(--ant-color-primary);
}

.m9a-limit-input {
  width: 120px;
}

.m9a-limit-reset {
  padding: 0;
}
</style>

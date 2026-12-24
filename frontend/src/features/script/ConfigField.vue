<script setup lang="ts">
import type { PluginPanelContext, PluginPanelValue } from '@auto-mas/host'
import { selectPopup } from '../../shared/popup'
import { useOperationFeedback } from '../../shared/operationFeedback'
import { panelTranslator } from '../../shared/translatePanel'
import { useRequireSaved } from '../../shared/requireSaved'
import { computed, ref, watch } from 'vue'
import { SwitchTile } from '@auto-mas/ui'
import FieldLabel from './FieldLabel.vue'

const props = defineProps<{
  panel: PluginPanelContext
  group: string
  field: string
  kind?: 'number' | 'select' | 'toggle'
  /** 缺省取 panel.<field> 词条 */
  label?: string
  /** `hint` 只在展开的选项里显示，收起时只显示 `label` */
  choices?: Array<{ value: string; label: string; hint?: string }>
  /** 下拉要显示的值和已存的不同时给：旧配置里已退役的选项按现在的含义显示，不回写 */
  shown?: string
  hint?: string
  disabled?: boolean
  placeholder?: string
  min?: number
  max?: number
}>()

const t = panelTranslator(props.panel)
const requireSaved = useRequireSaved(t)
const { run, disabled: locked } = useOperationFeedback()
const disabled = computed(() => locked.value || props.disabled)
const title = computed(() => props.label ?? t(props.field))
const currentValue = computed(() => {
  void props.panel.configRevision.value
  return props.panel.values.value[props.group]?.[props.field]
})
const selected = computed(
  () => props.shown ?? (currentValue.value ? String(currentValue.value) : undefined)
)
const fieldError = computed(() => props.panel.fieldErrors.value[`${props.group}.${props.field}`])
const textDraft = ref(String(currentValue.value ?? ''))
const numberDraft = ref<number | null>(
  typeof currentValue.value === 'number' ? currentValue.value : null
)

watch(currentValue, next => {
  textDraft.value = String(next ?? '')
  numberDraft.value = typeof next === 'number' ? next : null
})

function save(value: PluginPanelValue) {
  if (value === currentValue.value) return
  const { panel, group, field } = props
  return run(async () => requireSaved(await panel.saveConfig([{ group, field, value }], 'commit')))
}

function commitNumber() {
  if (numberDraft.value === null || Number.isNaN(numberDraft.value)) return
  return save(numberDraft.value)
}
</script>

<template>
  <SwitchTile
    v-if="kind === 'toggle'"
    :title="title"
    :description="hint"
    :checked="currentValue === true"
    :disabled="disabled"
    @change="(checked: boolean) => save(checked)"
  />
  <a-form-item v-else :validate-status="fieldError ? 'error' : undefined" :help="fieldError">
    <template #label>
      <FieldLabel :text="title" :hint="hint" />
    </template>

    <a-select
      v-if="kind === 'select'"
      v-bind="selectPopup"
      size="large"
      option-label-prop="label"
      :value="selected"
      :disabled="disabled"
      style="width: 100%"
      @change="(value: unknown) => save(String(value ?? ''))"
    >
      <a-select-option
        v-for="choice in choices"
        :key="choice.value"
        :value="choice.value"
        :label="choice.label"
      >
        <div v-if="choice.hint" class="m9a-choice">
          <span class="m9a-choice-title">{{ choice.label }}</span>
          <span class="m9a-choice-hint">{{ choice.hint }}</span>
        </div>
        <template v-else>{{ choice.label }}</template>
      </a-select-option>
    </a-select>

    <a-input-number
      v-else-if="kind === 'number'"
      v-model:value="numberDraft"
      size="large"
      :min="min"
      :max="max"
      :disabled="disabled"
      style="width: 100%"
      @blur="commitNumber"
      @press-enter="commitNumber"
    />

    <a-input
      v-else
      v-model:value="textDraft"
      size="large"
      :disabled="disabled"
      :placeholder="placeholder"
      allow-clear
      @blur="save(textDraft)"
      @press-enter="save(textDraft)"
    />
  </a-form-item>
</template>

<style scoped>
.m9a-choice {
  display: flex;
  flex-direction: column;
  padding: 2px 0;
  line-height: 1.35;
}

.m9a-choice-title {
  font-weight: 500;
}

.m9a-choice-hint {
  font-size: 12px;
  white-space: normal;
  opacity: 0.65;
}
</style>

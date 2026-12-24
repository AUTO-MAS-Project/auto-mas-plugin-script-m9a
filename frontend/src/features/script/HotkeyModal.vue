<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { dropdownPopup } from '../../shared/popup'
import { requestEditor } from '../../shared/requestEditor'
import { panelTranslator } from '../../shared/translatePanel'
import type { MaaFWOptionInfo, MaaFWShellInstanceItem } from '../../shared/types'
import { computed, reactive, ref, watch } from 'vue'
import { DownOutlined, FolderOpenOutlined } from '@ant-design/icons-vue'
import { AppModal } from '@auto-mas/ui'
import { MODAL_CLASS } from './flavor'
import HotkeyInput from './HotkeyInput.vue'
import {
  collectHotkeyImportCandidates,
  importHotkeyValues,
  type MaaFWHotkeyImportCandidate,
} from './hotkeyImport'
import {
  countChangedHotkeys,
  hotkeyComboSummary,
  hotkeyModifierProblem,
  type MaaFWHotkeyGate,
  type MaaFWHotkeyMap,
} from './hotkeyOptions'
import {
  displayKey,
  formatHotkey,
  parseHotkey,
  sameHotkey,
  type HotkeyEventResult,
} from './maafwHotkey'

type KeyField = MaaFWOptionInfo['hotkeys'][number]

const props = defineProps<{
  panel: PluginPanelContext
  /** 本次展示的键位选项（已按控制方式 / 资源过滤、排好序） */
  options: MaaFWOptionInfo[]
  /** 打开时各字段的生效值（存的值，没有就是默认值） */
  values: MaaFWHotkeyMap
  /** 副标题：项目 setting 的 description，没有就是空串 */
  description: string
  /** 只在某个选项分支下才生效的键位 → 生效条件（组标题旁提示） */
  gates: Record<string, MaaFWHotkeyGate>
  /** 默认目录里扫到的外壳配置，「从项目导入」用 */
  instances: MaaFWShellInstanceItem[]
  disabled: boolean
  saving: boolean
}>()
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{
  /** 点了保存：交回本次展示的全部字段的值 */
  save: [values: MaaFWHotkeyMap]
}>()

const t = panelTranslator(props.panel)

/** 弹窗内的草稿：取消即丢弃 */
const draft = reactive<MaaFWHotkeyMap>({})
const errors = reactive<Record<string, string>>({})
const recordingField = ref('')
/** 「选择其他目录」读到的候选：这次弹窗里有效，关掉再开回到默认目录 */
const picked = ref<{ dir: string; candidates: MaaFWHotkeyImportCandidate[] } | null>(null)

const fieldKey = (optionName: string, fieldName: string) => `${optionName}\u0000${fieldName}`

watch(open, value => {
  if (!value) return
  for (const key of Object.keys(draft)) delete draft[key]
  for (const key of Object.keys(errors)) delete errors[key]
  for (const [optionName, fields] of Object.entries(props.values)) draft[optionName] = { ...fields }
  recordingField.value = ''
  picked.value = null
})

function setValue(optionName: string, fieldName: string, value: string) {
  draft[optionName] = { ...draft[optionName], [fieldName]: value }
  delete errors[fieldKey(optionName, fieldName)]
}

const resetField = (optionName: string, field: KeyField) =>
  setValue(optionName, field.name, formatHotkey(parseHotkey(field.default ?? '')))

function resetAll() {
  for (const option of props.options) {
    for (const field of option.hotkeys) resetField(option.name, field)
  }
}

const isChanged = (optionName: string, field: KeyField) =>
  !sameHotkey(draft[optionName]?.[field.name] ?? '', field.default ?? '')
const anyChanged = computed(() => countChangedHotkeys(props.options, draft) > 0)

// 修饰键个数与项目要的不符（录进来的或之前存的）：框和常驻说明变红、不让保存；说明就是上面
// 那行，不再逐行重复
const isInvalid = (optionName: string, field: KeyField) =>
  hotkeyModifierProblem(parseHotkey(draft[optionName]?.[field.name]), field.modifierCount) !== null
const anyInvalid = computed(() =>
  props.options.some(option => option.hotkeys.some(field => isInvalid(option.name, field)))
)

const MODIFIER_EXAMPLES = ['', 'Ctrl + E', 'Ctrl + Shift + E']
const combo = computed(() => hotkeyComboSummary(props.options))
/** 常驻说明：这个项目的键位支不支持组合键 */
const comboNote = computed(() => {
  if (combo.value.kind === 'none') return t('mfwHotkeyNoCombo')
  if (combo.value.kind === 'mixed') return t('mfwHotkeySomeCombo')
  const { count } = combo.value
  return t('mfwHotkeyAllCombo', {
    n: count,
    example: MODIFIER_EXAMPLES[count] ?? MODIFIER_EXAMPLES[2],
  })
})
const comboTag = (field: KeyField) =>
  combo.value.kind === 'mixed' && field.modifierCount
    ? t('mfwHotkeyComboTag', { n: field.modifierCount })
    : ''

const gateText = (gate: MaaFWHotkeyGate) =>
  gate.switchOn
    ? t('mfwHotkeyNeedsSwitch', { option: gate.option })
    : t('mfwHotkeyNeedsCase', { option: gate.option, case: gate.caseLabel })

const displayCombo = (value: string | null | undefined) =>
  parseHotkey(value).map(displayKey).join(' + ')

function handleRecording(key: string, value: boolean) {
  if (value) {
    recordingField.value = key
    delete errors[key]
  } else if (recordingField.value === key) {
    recordingField.value = ''
  }
}

function handleRecord(
  optionName: string,
  field: KeyField,
  result: Exclude<HotkeyEventResult, { kind: 'ignored' } | { kind: 'modifier-only' }>
) {
  // 修饰键个数不符也先记下，由 isInvalid 标红并拦住保存，改对或「恢复」即解除
  if (result.kind === 'combo') setValue(optionName, field.name, formatHotkey(result.keys))
  else {
    errors[fieldKey(optionName, field.name)] = t(
      result.kind === 'too-many-modifiers' ? 'mfwHotkeyTooManyModifiers' : 'mfwHotkeyUnsupported'
    )
  }
}

// ---- 从项目导入：只填草稿，点「保存」才写 ----
const candidates = computed(
  () => picked.value?.candidates ?? collectHotkeyImportCandidates(props.instances, props.options)
)
const importDir = computed(() => picked.value?.dir ?? props.instances[0]?.sourceDir ?? '')

function applyImport(candidate: MaaFWHotkeyImportCandidate) {
  const { values, applied, skipped } = importHotkeyValues(props.options, candidate.hotkeys)
  for (const [optionName, fields] of Object.entries(values)) {
    for (const [fieldName, value] of Object.entries(fields)) setValue(optionName, fieldName, value)
  }
  const text = t('mfwHotkeyImported', { n: applied })
  if (skipped) props.panel.notify('warning', text + t('mfwHotkeyImportSkipped', { m: skipped }))
  else props.panel.notify('success', text)
}

async function pickDirectory() {
  const { panel } = props
  try {
    const { path } = await panel.pickPath({
      mode: 'folder',
      defaultPath: importDir.value || undefined,
    })
    if (!path) return
    const { data } = await requestEditor<{ data: MaaFWShellInstanceItem[] }>(
      panel,
      'POST',
      '/shell',
      { path }
    )
    const found = collectHotkeyImportCandidates(data, props.options)
    if (!found.length) {
      panel.notify('warning', t('mfwHotkeyImportNoConfig'))
      return
    }
    picked.value = { dir: data[0]?.sourceDir || path, candidates: found }
    // 只有一份就直接填；几份不同的留在下拉里让用户挑
    if (found.length === 1) applyImport(found[0]!)
    else panel.notify('info', t('mfwHotkeyImportPickOne', { n: found.length }))
  } catch (cause) {
    panel.notify('error', cause instanceof Error ? cause.message : String(cause))
  }
}

function submit() {
  emit(
    'save',
    Object.fromEntries(props.options.map(option => [option.name, { ...draft[option.name] }]))
  )
}
</script>

<template>
  <AppModal
    v-model:open="open"
    :wrap-class-name="MODAL_CLASS"
    :title="t('hotkeys')"
    :width="560"
    :ok-text="t('mfwHotkeySave')"
    :cancel-text="t('cancel')"
    :ok-disabled="anyInvalid || disabled"
    :submitting="saving"
    :keyboard="!recordingField"
    :mask-closable="!recordingField"
    @ok="submit"
  >
    <div v-if="description" class="m9a-key-description">{{ description }}</div>
    <div class="m9a-key-note" :class="{ 'is-error': anyInvalid }">{{ comboNote }}</div>
    <template v-for="option in options" :key="option.name">
      <div class="m9a-key-group">
        {{ option.label || option.name }}
        <span v-if="gates[option.name]" class="m9a-key-tag">
          {{ gateText(gates[option.name]!) }}
        </span>
      </div>
      <div v-for="field in option.hotkeys" :key="field.name" class="m9a-key-row">
        <div class="m9a-key-line">
          <a-tooltip :title="field.description ?? ''">
            <span class="m9a-key-label">
              {{ field.label || field.name }}
              <span v-if="comboTag(field)" class="m9a-key-tag">{{ comboTag(field) }}</span>
            </span>
          </a-tooltip>
          <span v-if="isChanged(option.name, field)" class="m9a-key-default">
            {{ t('mfwHotkeyDefaultKey', { key: displayCombo(field.default) }) }}
            <a @click="resetField(option.name, field)">{{ t('mfwHotkeyRestore') }}</a>
          </span>
          <HotkeyInput
            :value="draft[option.name]?.[field.name] ?? ''"
            :placeholder="t('mfwHotkeyPressKeys')"
            :changed="isChanged(option.name, field)"
            :error="
              Boolean(errors[fieldKey(option.name, field.name)]) || isInvalid(option.name, field)
            "
            :label="field.label || field.name"
            @recording="value => handleRecording(fieldKey(option.name, field.name), value)"
            @record="result => handleRecord(option.name, field, result)"
          />
        </div>
        <div v-if="errors[fieldKey(option.name, field.name)]" class="m9a-key-error">
          {{ errors[fieldKey(option.name, field.name)] }}
        </div>
      </div>
    </template>
    <template #footer-left>
      <a-space :size="16">
        <a-button type="link" class="m9a-key-action" :disabled="!anyChanged" @click="resetAll">
          {{ t('mfwHotkeyRestoreAll') }}
        </a-button>
        <!-- 上面列出在目录里扫到的外壳配置，下面总能另选目录：导入项目时记下的来源目录之后不再更新，
             挪走了或平时用的是另一份外壳就从这里选 -->
        <a-dropdown v-bind="dropdownPopup" :trigger="['click']">
          <a-button type="link" class="m9a-key-action">
            {{ t('mfwHotkeyImport') }}
            <DownOutlined />
          </a-button>
          <template #overlay>
            <a-menu>
              <a-menu-item-group
                v-if="candidates.length"
                :title="t('mfwHotkeyImportFrom', { dir: importDir })"
              >
                <a-menu-item
                  v-for="candidate in candidates"
                  :key="candidate.id"
                  @click="applyImport(candidate)"
                >
                  {{ candidate.source }} · {{ candidate.name }}
                  <a-tag v-if="candidate.active" color="green" style="margin-inline: 8px 0">
                    {{ t('mfwHotkeyImportLastUsed') }}
                  </a-tag>
                </a-menu-item>
              </a-menu-item-group>
              <a-menu-divider v-if="candidates.length" />
              <a-menu-item key="__pick-dir" @click="pickDirectory">
                <FolderOpenOutlined />
                {{ t('mfwHotkeyImportPickDir') }}
              </a-menu-item>
            </a-menu>
          </template>
        </a-dropdown>
      </a-space>
    </template>
  </AppModal>
</template>

<style scoped>
.m9a-key-description {
  padding-bottom: 8px;
  color: var(--ant-color-text-secondary);
}

.m9a-key-note {
  padding-bottom: 4px;
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
}

.m9a-key-note.is-error {
  color: var(--ant-color-error);
}

.m9a-key-group {
  padding: 12px 0 6px;
  border-bottom: 1px solid var(--ant-color-border-secondary);
  color: var(--ant-color-text);
  font-weight: 700;
}

.m9a-key-tag {
  margin-left: 6px;
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
  font-weight: 400;
}

.m9a-key-row {
  padding: 4px 0;
}

.m9a-key-line {
  display: flex;
  align-items: center;
  gap: 12px;
}

.m9a-key-label {
  flex: 1;
  min-width: 0;
  color: var(--ant-color-text);
}

.m9a-key-default {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
  white-space: nowrap;
}

.m9a-key-default a {
  color: var(--ant-color-primary);
}

.m9a-key-error {
  padding-top: 2px;
  color: var(--ant-color-error);
  font-size: 12px;
  line-height: 1.5;
  text-align: right;
}

.m9a-key-action {
  padding: 0;
}
</style>

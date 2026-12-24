<script setup lang="ts">
import { selectPopup } from '../../shared/popup'
import type { PluginPanelContext } from '@auto-mas/host'
import { useOperationFeedback } from '../../shared/operationFeedback'
import { panelTranslator } from '../../shared/translatePanel'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { FolderOpenOutlined } from '@ant-design/icons-vue'
import { NoData } from '@auto-mas/ui'
import MaaFWDescriptionView from './MaaFWDescriptionView.vue'
import MaaFWOptionCaseLabel from './MaaFWOptionCaseLabel.vue'
import MaaFWOptionNotes from './MaaFWOptionNotes.vue'
import { buildMaaFWAssetUrl } from './maafwAsset'
import { hideBrokenMaaFWIcon, showLoadedMaaFWIcon } from './maafwIconImage'
import { isCheckboxCaseLocked } from './maafwOptionConstraints'
import {
  activeMaaFWNestedOptionGroups,
  checkMaaFWInputValue,
  effectiveMaaFWInputFieldValue,
  isMaaFWBooleanInput,
  isMaaFWChoiceOption,
  isMaaFWDecimalInput,
  isMaaFWIntegerInput,
  isMaaFWOptionActiveFor,
  isMaaFWTruthyInputText,
  maafwInputPathKind,
  resolveMaaFWCheckboxValue,
  resolveMaaFWChoiceValue,
  storedMaaFWInputFieldValue,
} from './maafwOptionValues'
import {
  optionDraftKey,
  parseOptionDraftKey,
  retainDraftsForUnchangedFields,
  useOptionDrafts,
} from './optionDrafts'
import type {
  MaaFWOptionInfo,
  MaaFWOptionInputInfo,
  MaaFWTaskOptionValue,
} from '../../shared/types'

type Values = Record<string, MaaFWTaskOptionValue>
const props = defineProps<{
  panel: PluginPanelContext
  options: readonly MaaFWOptionInfo[]
  names: readonly string[]
  basePath: string
  controller: string
  resource: string
  values: Values
  save: (values: Values) => Promise<void>
  nested?: boolean
}>()

const { panel } = props
const { run, disabled } = useOperationFeedback()
const t = panelTranslator(panel)
const searchQuery = ref('')
const inputDrafts = ref<Record<string, string>>({})
const passwordDrafts = ref<Record<string, string>>({})

// 每次保存都会换一份选项值：已存值没变的字段留着草稿，正在输入的内容不被别处的保存冲掉
watch(
  () => props.values,
  (next, previous) => {
    inputDrafts.value = retainDraftsForUnchangedFields(inputDrafts.value, previous, next)
    passwordDrafts.value = retainDraftsForUnchangedFields(passwordDrafts.value, previous, next)
  }
)

const optionByName = computed(() => new Map(props.options.map(option => [option.name, option])))

const directOptions = computed(() => {
  const seen = new Set<string>()
  const result: MaaFWOptionInfo[] = []
  for (const name of props.names) {
    const option = optionByName.value.get(name)
    // 键位是整个托管共用的，在托管页设置
    if (
      !option ||
      seen.has(name) ||
      option.type === 'hotkey' ||
      !isMaaFWOptionActiveFor(option, props.controller, props.resource)
    )
      continue
    seen.add(name)
    result.push(option)
  }
  return result
})

const filteredOptions = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  if (!query || props.nested) return directOptions.value
  return directOptions.value.filter(option => {
    const label = (option.label || option.name).toLowerCase()
    const desc = (option.description || '').toLowerCase()
    return (
      label.includes(query) || option.name.toLowerCase().includes(query) || desc.includes(query)
    )
  })
})

const showToolbar = computed(() => !props.nested && directOptions.value.length >= 6)

/** 是 / 否 开关固定「是」在前，不随项目声明的顺序忽左忽右 */
function displayCases(option: MaaFWOptionInfo) {
  if (!option.cases.some(item => ['Yes', 'No', '是', '否'].includes(item.name))) return option.cases
  const isYes = (name: string) => name === 'Yes' || name === '是'
  return [...option.cases].sort((a, b) => Number(isYes(b.name)) - Number(isYes(a.name)))
}

const checked = (option: MaaFWOptionInfo) =>
  resolveMaaFWCheckboxValue(option, props.values[option.name])

function saveValue(option: MaaFWOptionInfo, value: MaaFWTaskOptionValue) {
  return props.save({ ...props.values, [option.name]: value })
}

function changeCheckboxGroup(option: MaaFWOptionInfo, selected: unknown) {
  const next = Array.isArray(selected) ? selected.map(String) : []
  const ordered = option.cases.filter(item => next.includes(item.name)).map(item => item.name)
  return run(() => saveValue(option, ordered))
}

function fieldValue(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const value = effectiveMaaFWInputFieldValue(field, props.values[option.name])
  return field.password || value.startsWith('mas-dpapi:') ? '' : value
}

function currentTextValue(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const key = optionDraftKey(option.name, field.name)
  return key in inputDrafts.value ? inputDrafts.value[key] : fieldValue(option, field)
}

function currentNumberValue(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const text = currentTextValue(option, field).trim()
  const number = Number(text)
  return text && Number.isFinite(number) ? number : undefined
}

function setTextDraft(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo, value: string) {
  inputDrafts.value = { ...inputDrafts.value, [optionDraftKey(option.name, field.name)]: value }
}

function clearTextDraft(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const next = { ...inputDrafts.value }
  delete next[optionDraftKey(option.name, field.name)]
  inputDrafts.value = next
}

function clearPasswordDraft(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const next = { ...passwordDrafts.value }
  delete next[optionDraftKey(option.name, field.name)]
  passwordDrafts.value = next
}

/** 和已存值、或和没填时显示的项目默认值相同，都算没改（没填的字段不因此被钉成默认值） */
function isTextDraftUnchanged(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo, draft: string) {
  return (
    draft === storedMaaFWInputFieldValue(props.values[option.name], field.name) ||
    draft === fieldValue(option, field)
  )
}

async function saveField(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo, value: string) {
  const problem = checkMaaFWInputValue(field, value)
  if (problem) throw new Error(field.verifyError || field.patternMsg || t(problem))
  const current = props.values[option.name]
  const fields = typeof current === 'object' && !Array.isArray(current) ? current : {}
  await saveValue(option, { ...fields, [field.name]: value })
}

function commitTextField(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const key = optionDraftKey(option.name, field.name)
  if (!(key in inputDrafts.value)) return
  const draft = inputDrafts.value[key]
  if (isTextDraftUnchanged(option, field, draft)) {
    clearTextDraft(option, field)
    return
  }
  return run(async () => {
    await saveField(option, field, draft)
    clearTextDraft(option, field)
  })
}

function commitPasswordField(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  const draft = passwordDrafts.value[optionDraftKey(option.name, field.name)]
  if (!draft) return
  return run(async () => {
    await saveField(option, field, draft)
    clearPasswordDraft(option, field)
  })
}

function clearPassword(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  clearPasswordDraft(option, field)
  return run(() => saveField(option, field, ''))
}

function findDraftField(key: string) {
  const { optionName, inputName } = parseOptionDraftKey(key)
  const option = optionByName.value.get(optionName)
  const field = option?.inputs.find(item => item.name === inputName)
  return option && field ? { option, field } : undefined
}

function hasPendingDrafts() {
  const textPending = Object.entries(inputDrafts.value).some(([key, draft]) => {
    const target = findDraftField(key)
    return target && !isTextDraftUnchanged(target.option, target.field, draft)
  })
  return textPending || Object.values(passwordDrafts.value).some(Boolean)
}

/** 离页前逐个提交草稿。每次提交都以当前选项值为底，要等上一个写完、新值传进来再写下一个 */
async function flushDrafts() {
  for (const key of Object.keys(inputDrafts.value)) {
    const target = findDraftField(key)
    if (!target) continue
    await commitTextField(target.option, target.field)
    await nextTick()
  }
  for (const key of Object.keys(passwordDrafts.value)) {
    const target = findDraftField(key)
    if (!target) continue
    await commitPasswordField(target.option, target.field)
    await nextTick()
  }
  return !hasPendingDrafts()
}
onBeforeUnmount(useOptionDrafts().register(flushDrafts))

function pick(option: MaaFWOptionInfo, field: MaaFWOptionInputInfo) {
  return run(async () => {
    const mode = maafwInputPathKind(field)
    if (!mode) return
    const { path } = await panel.pickPath({
      mode: mode === 'directory' ? 'folder' : 'file',
      defaultPath: fieldValue(option, field),
    })
    if (path) {
      // 与手填一样先进草稿：不符合项目要求时留在框里等用户改
      setTextDraft(option, field, path)
      await saveField(option, field, path)
      clearTextDraft(option, field)
    }
  })
}

function nestedNames(option: MaaFWOptionInfo) {
  return activeMaaFWNestedOptionGroups(option, props.values[option.name]).flat()
}
</script>

<template>
  <div class="m9a-option-editor">
    <div v-if="showToolbar" class="m9a-option-toolbar">
      <a-input
        v-model:value="searchQuery"
        allow-clear
        :placeholder="t('searchTaskOptions')"
        class="m9a-option-search"
      />
    </div>

    <NoData
      v-if="!filteredOptions.length && !nested"
      :description="t(searchQuery ? 'noMatchingTaskOptions' : 'taskNoConfigurableOptions')"
      class="m9a-option-empty"
    />

    <template v-else>
      <div v-for="option in filteredOptions" :key="option.name" class="m9a-option-item">
        <div class="m9a-option-label">
          <img
            v-if="buildMaaFWAssetUrl(basePath, option.icon)"
            :src="buildMaaFWAssetUrl(basePath, option.icon)"
            alt=""
            class="m9a-option-icon"
            @load="showLoadedMaaFWIcon"
            @error="hideBrokenMaaFWIcon"
          />
          {{ option.label || option.name }}
        </div>

        <a-radio-group
          v-if="option.type === 'switch'"
          :value="resolveMaaFWChoiceValue(option, values[option.name])"
          :disabled="disabled"
          class="m9a-option-radio-group"
          @change="
            (e: { target: { value: string } }) => run(() => saveValue(option, e.target.value))
          "
        >
          <a-radio v-for="item in displayCases(option)" :key="item.name" :value="item.name">
            <MaaFWOptionCaseLabel :case-item="item" />
          </a-radio>
        </a-radio-group>

        <a-select
          v-else-if="isMaaFWChoiceOption(option)"
          v-bind="selectPopup"
          :value="resolveMaaFWChoiceValue(option, values[option.name])"
          :disabled="disabled"
          :placeholder="t('pleaseChoose')"
          style="width: 100%"
          @change="(val: unknown) => run(() => saveValue(option, String(val ?? '')))"
        >
          <a-select-option v-for="item in option.cases" :key="item.name" :value="item.name">
            <MaaFWOptionCaseLabel :case-item="item" />
          </a-select-option>
        </a-select>

        <template v-else-if="option.type === 'checkbox'">
          <a-checkbox-group
            :value="checked(option)"
            :disabled="disabled"
            class="m9a-option-checkbox-group"
            @change="(val: unknown) => changeCheckboxGroup(option, val)"
          >
            <a-checkbox
              v-for="item in option.cases"
              :key="item.name"
              :value="item.name"
              :disabled="isCheckboxCaseLocked(option, checked(option), item.name)"
            >
              <MaaFWOptionCaseLabel :case-item="item" />
            </a-checkbox>
          </a-checkbox-group>
        </template>

        <div v-else-if="option.type === 'input'" class="m9a-input-grid">
          <a-form-item
            v-for="field in option.inputs"
            :key="field.name"
            class="m9a-input-item"
            :class="{ 'm9a-input-item-wide': Boolean(field.description) }"
          >
            <template #label>
              <span class="m9a-input-label">
                <img
                  v-if="buildMaaFWAssetUrl(basePath, field.icon)"
                  :src="buildMaaFWAssetUrl(basePath, field.icon)"
                  alt=""
                  class="m9a-option-icon"
                  @load="showLoadedMaaFWIcon"
                  @error="hideBrokenMaaFWIcon"
                />
                {{ field.label || field.name }}
              </span>
            </template>
            <template v-if="field.description" #extra>
              <MaaFWDescriptionView
                :panel="panel"
                :content="field.description"
                :base-path="basePath"
                class="m9a-input-description"
              />
            </template>
            <div v-if="field.password" class="m9a-inline-field">
              <a-input-password
                :value="passwordDrafts[optionDraftKey(option.name, field.name)] ?? ''"
                :disabled="disabled"
                autocomplete="new-password"
                :placeholder="
                  storedMaaFWInputFieldValue(values[option.name], field.name)
                    ? t('configured')
                    : field.description || field.name
                "
                @update:value="
                  (val: string) =>
                    (passwordDrafts = {
                      ...passwordDrafts,
                      [optionDraftKey(option.name, field.name)]: val,
                    })
                "
                @blur="commitPasswordField(option, field)"
                @press-enter="commitPasswordField(option, field)"
              />
              <a-button
                v-if="storedMaaFWInputFieldValue(values[option.name], field.name)"
                type="link"
                size="small"
                :disabled="disabled"
                @click="clearPassword(option, field)"
              >
                {{ t('clear') }}
              </a-button>
            </div>
            <div v-else-if="maafwInputPathKind(field)" class="m9a-inline-field">
              <a-input
                :value="currentTextValue(option, field)"
                :placeholder="field.default || field.description || field.name"
                :disabled="disabled"
                @update:value="(val: string) => setTextDraft(option, field, val)"
                @blur="commitTextField(option, field)"
                @press-enter="commitTextField(option, field)"
              />
              <a-button :disabled="disabled" @click="pick(option, field)">
                <template #icon><FolderOpenOutlined /></template>
                {{ t(maafwInputPathKind(field) === 'file' ? 'selectFile' : 'pickFolder') }}
              </a-button>
            </div>
            <a-input-number
              v-else-if="isMaaFWIntegerInput(field) || isMaaFWDecimalInput(field)"
              :value="currentNumberValue(option, field)"
              :precision="isMaaFWIntegerInput(field) ? 0 : undefined"
              :disabled="disabled"
              class="m9a-number-field"
              @change="
                (val: number | null) => setTextDraft(option, field, val === null ? '' : String(val))
              "
              @blur="commitTextField(option, field)"
              @press-enter="commitTextField(option, field)"
            />
            <a-switch
              v-else-if="isMaaFWBooleanInput(field)"
              :checked="isMaaFWTruthyInputText(fieldValue(option, field))"
              :disabled="disabled"
              :checked-children="t('yes')"
              :un-checked-children="t('no')"
              @change="(val: boolean) => run(() => saveField(option, field, String(val)))"
            />
            <a-input
              v-else
              :value="currentTextValue(option, field)"
              :placeholder="field.default || field.description || field.name"
              :disabled="disabled"
              @update:value="(val: string) => setTextDraft(option, field, val)"
              @blur="commitTextField(option, field)"
              @press-enter="commitTextField(option, field)"
            />
          </a-form-item>
        </div>

        <a-alert
          v-else
          type="warning"
          show-icon
          :message="t('maafwUnsupportedOptionType', { type: option.type || t('unknownType') })"
        />

        <MaaFWOptionNotes
          :option="option"
          :value="values[option.name]"
        />

        <div v-if="nestedNames(option).length" class="m9a-sub-options">
          <TaskOptions
            :key="nestedNames(option).join('|')"
            :panel="panel"
            :options="options"
            :names="nestedNames(option)"
            :base-path="basePath"
            :controller="controller"
            :resource="resource"
            :values="values"
            :save="save"
            nested
          />
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.m9a-option-editor {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.m9a-option-toolbar {
  display: flex;
  justify-content: flex-end;
}

.m9a-option-search {
  max-width: 280px;
}

.m9a-option-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.m9a-option-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--ant-color-text);
}

.m9a-option-icon {
  width: 18px;
  height: 18px;
  object-fit: contain;
  flex: none;
}

.m9a-input-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.m9a-input-description {
  margin-top: 8px;
  color: var(--ant-color-text-secondary);
}

.m9a-option-empty {
  padding: 24px;
  border: 1px dashed var(--ant-color-border);
  border-radius: 8px;
}

.m9a-option-radio-group,
.m9a-option-checkbox-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}

.m9a-input-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 16px;
}

.m9a-input-item {
  margin-bottom: 0 !important;
}

.m9a-input-item-wide {
  grid-column: 1 / -1;
}

.m9a-inline-field {
  display: flex;
  align-items: center;
  gap: 8px;
}

.m9a-number-field {
  width: 100%;
}

.m9a-sub-options {
  margin-top: 4px;
  margin-left: 14px;
  padding-left: 14px;
  border-left: 2px solid var(--ant-color-border-secondary);
}

@media (max-width: 768px) {
  .m9a-input-grid {
    grid-template-columns: 1fr;
  }
}
</style>

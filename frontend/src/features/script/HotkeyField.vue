<script setup lang="ts">
import { requestEditor } from '../../shared/requestEditor'
import type { MaaFWOptionInfo, MaaFWShellInstanceItem } from '../../shared/types'
import { computed, ref } from 'vue'
import { SettingOutlined } from '@ant-design/icons-vue'
import FieldLabel from './FieldLabel.vue'
import HotkeyModal from './HotkeyModal.vue'
import {
  collectHotkeyGates,
  countChangedHotkeys,
  effectiveHotkeyValues,
  hotkeySettingDescription,
  mergeHotkeyMap,
  parseHotkeyMap,
  type MaaFWHotkeyMap,
} from './hotkeyOptions'
import type { ScriptPage } from './useScriptPage'

const props = defineProps<{
  page: ScriptPage
  /** 对当前控制方式 / 资源生效的键位选项 */
  options: MaaFWOptionInfo[]
}>()
const { panel, t, run, disabled, save, changed, storedText, preview, controller, resource } =
  props.page

const modalOpen = ref(false)
const saving = ref(false)
const stored = computed(() => parseHotkeyMap(storedText('Game', 'Hotkeys')))
const values = computed(() => effectiveHotkeyValues(props.options, stored.value))
const description = computed(() => hotkeySettingDescription(preview.value, props.options))
const gates = computed(() =>
  collectHotkeyGates(preview.value, controller.value?.name ?? '', resource.value?.name ?? '')
)
const summary = computed(() => {
  const n = countChangedHotkeys(props.options, stored.value)
  return n > 0 ? t('mfwHotkeyChanged', { n }) : t('mfwHotkeyDefault')
})

// 「从项目导入」：第一次打开弹窗时读一次外壳配置，读不到就当没有
const shellInstances = ref<MaaFWShellInstanceItem[]>()
async function openModal() {
  modalOpen.value = true
  if (shellInstances.value) return
  shellInstances.value = []
  shellInstances.value = await requestEditor<{ data: MaaFWShellInstanceItem[] }>(
    panel,
    'POST',
    '/shell',
    {}
  ).then(
    ({ data }) => data,
    () => []
  )
}

function saveHotkeys(next: MaaFWHotkeyMap) {
  saving.value = true
  return run(async () => {
    const merged = mergeHotkeyMap(stored.value, props.options, next)
    await save(changed('Game', 'Hotkeys', JSON.stringify(merged)))
    modalOpen.value = false
  }).finally(() => {
    saving.value = false
  })
}
</script>

<template>
  <a-form-item>
    <template #label><FieldLabel :text="t('hotkeys')" /></template>
    <a-input-group compact class="m9a-path-group">
      <a-input :value="summary" size="large" readonly />
      <a-button size="large" class="m9a-path-btn" :disabled="disabled" @click="openModal">
        <template #icon><SettingOutlined /></template>
        {{ t('mfwHotkeySet') }}
      </a-button>
    </a-input-group>
  </a-form-item>
  <HotkeyModal
    v-model:open="modalOpen"
    :panel="panel"
    :options="options"
    :values="values"
    :description="description"
    :gates="gates"
    :instances="shellInstances ?? []"
    :disabled="disabled"
    :saving="saving"
    @save="saveHotkeys"
  />
</template>

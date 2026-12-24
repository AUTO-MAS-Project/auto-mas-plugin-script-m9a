<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  displayKey,
  hotkeyFromKeyboardEvent,
  parseHotkey,
  type HotkeyEventResult,
} from './maafwHotkey'

const props = defineProps<{
  /** 当前组合键（存储串） */
  value: string
  /** 录制时框里的提示 */
  placeholder: string
  /** 与默认不同：键帽转主色 */
  changed?: boolean
  /** 上次录制失败或修饰键个数不对：红框（文字由所在行显示） */
  error?: boolean
  /** 读屏用的字段名 */
  label: string
}>()

const emit = defineEmits<{
  /** 录到了一次结果（组合键或错误），录制随之结束 */
  record: [result: Exclude<HotkeyEventResult, { kind: 'ignored' } | { kind: 'modifier-only' }>]
  /** 录制状态变化：弹窗据此在录制中屏蔽 Esc 关闭 */
  recording: [value: boolean]
}>()

const box = ref<HTMLDivElement>()
const recording = ref(false)
const keys = computed(() => parseHotkey(props.value).map(displayKey))

function setRecording(value: boolean) {
  if (recording.value === value) return
  recording.value = value
  emit('recording', value)
}

// mousedown 阻止了默认聚焦，自己把焦点放上来，失焦才能取消录制
function toggleRecording() {
  box.value?.focus({ preventScroll: true })
  setRecording(!recording.value)
}

function handleKeydown(event: KeyboardEvent) {
  if (!recording.value) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      setRecording(true)
    }
    return
  }
  // 录制中所有按键都归录制框：不滚动、不切焦点，也不让弹窗收到 Esc
  event.preventDefault()
  event.stopPropagation()
  const result = hotkeyFromKeyboardEvent(event)
  // 单按修饰键不结束录制；没有键信息的合成事件忽略
  if (result.kind === 'ignored' || result.kind === 'modifier-only') return
  setRecording(false)
  emit('record', result)
}
</script>

<template>
  <div
    ref="box"
    class="m9a-key-input"
    :class="{ 'is-recording': recording, 'is-error': error, 'is-changed': changed }"
    tabindex="0"
    role="button"
    :aria-label="`${label}: ${keys.join(' + ')}`"
    @mousedown.prevent="toggleRecording"
    @keydown="handleKeydown"
    @blur="setRecording(false)"
  >
    <span v-if="recording" class="m9a-key-placeholder">{{ placeholder }}</span>
    <template v-for="(key, index) in keys" v-else :key="index">
      <span v-if="index > 0" class="m9a-key-plus">+</span>
      <span class="m9a-key-cap">{{ key }}</span>
    </template>
  </div>
</template>

<style scoped>
.m9a-key-input {
  display: flex;
  flex: none;
  align-items: center;
  gap: 4px;
  width: 168px;
  height: 32px;
  padding: 0 7px;
  overflow: hidden;
  border: 1px solid var(--ant-color-border);
  border-radius: 6px;
  background: var(--ant-color-bg-container);
  cursor: pointer;
  outline: none;
  transition:
    border-color 0.2s,
    box-shadow 0.2s;
}

.m9a-key-input:hover,
.m9a-key-input:focus-visible {
  border-color: var(--ant-color-primary);
}

.m9a-key-input.is-recording {
  border-color: var(--ant-color-primary);
  box-shadow: 0 0 0 2px var(--ant-color-primary-bg);
}

.m9a-key-input.is-error {
  border-color: var(--ant-color-error);
}

.m9a-key-placeholder {
  color: var(--ant-color-text-tertiary);
  white-space: nowrap;
}

.m9a-key-plus {
  font-size: 12px;
  color: var(--ant-color-text-tertiary);
}

.m9a-key-cap {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 7px;
  border: 1px solid var(--ant-color-border);
  border-bottom-width: 2px;
  border-radius: 4px;
  background: var(--ant-color-fill-quaternary);
  color: var(--ant-color-text);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.is-changed .m9a-key-cap {
  border-color: var(--ant-color-primary-border);
  background: var(--ant-color-primary-bg);
  color: var(--ant-color-primary);
}
</style>

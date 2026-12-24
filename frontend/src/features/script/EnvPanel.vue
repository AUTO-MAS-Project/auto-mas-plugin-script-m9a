<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  ToolOutlined,
} from '@ant-design/icons-vue'
import type { ScriptPage } from './useScriptPage'

/**
 * 「运行环境」：标题行（右侧「准备运行环境」按钮）+ 常驻的定高日志框，结论（状态词 + 阶段 / 版本 /
 * 失败原因）是框里最后一行，整行一个颜色。与「项目更新」的过程面板同一个布局。
 */
const { page } = defineProps<{ page: ScriptPage; disabled: boolean }>()
const { panel, t, loading, env, rebuildEnv } = page
const { preparing, ready, failed, message, percent, logs, agents, outcome } = env

const tone = computed<'idle' | 'running' | 'success' | 'failed'>(() => {
  if (preparing.value) return 'running'
  if (failed.value) return 'failed'
  if (ready.value) return 'success'
  return 'idle'
})

const phaseLabel = computed(() => {
  if (tone.value === 'running') {
    const label = t('envStatusPreparing')
    return percent.value === null ? label : `${label} ${Math.round(percent.value)}%`
  }
  if (outcome.value === 'cached') return t('envStatusCached')
  if (outcome.value === 'updated') return t('envStatusUpdated')
  return t('envStatusPrepared')
})

// 失败时后端那句原因就是整行；其余是「状态词 · 阶段或版本」
const statusText = computed(() =>
  tone.value === 'failed'
    ? message.value
    : [phaseLabel.value, message.value].filter(Boolean).join('  ·  ')
)

// Agent 运行时类型（后端的内部枚举）→ 给人看的叫法；不认识的值原样显示
const RUNTIME_KIND_KEYS: Record<string, string> = {
  isolated_venv: 'envRuntimeIsolatedVenv',
  project_python: 'envRuntimeProjectPython',
  project_binary: 'envRuntimeProjectBinary',
  shared_runtime: 'envRuntimeSharedRuntime',
  external: 'envRuntimeExternal',
}
const agentsLine = computed(() => {
  if (tone.value !== 'success' || !agents.value.length) return ''
  const names = agents.value.map(({ runtimeKind }) =>
    runtimeKind ? t(RUNTIME_KIND_KEYS[runtimeKind] ?? runtimeKind) : t('unknownType')
  )
  return `${t('envReadyAgents')}: ${[...new Set(names)].join(t('maafwListSeparator'))}`
})

// 新日志或结论进来就贴到底部；用户手动往上翻时不打断
const logBox = ref<HTMLElement>()
watch([logs, agentsLine, statusText], async () => {
  const box = logBox.value
  const nearBottom = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 40
  await nextTick()
  if (logBox.value && nearBottom) logBox.value.scrollTop = logBox.value.scrollHeight
})
</script>

<template>
  <div class="m9a-process">
    <div class="m9a-process-header">
      <span class="m9a-process-title">{{ t('envPanelTitle') }}</span>
      <a-button
        size="small"
        class="m9a-process-actions"
        :loading="loading || preparing"
        :disabled="disabled"
        @click="rebuildEnv"
      >
        <template #icon><ToolOutlined /></template>
        {{ t(tone === 'failed' ? 'envRetry' : 'prepareEnvironment') }}
      </a-button>
    </div>
    <div ref="logBox" class="m9a-log-box">
      <div v-for="(line, index) in logs" :key="index" class="m9a-log-line">{{ line }}</div>
      <div v-if="agentsLine" class="m9a-log-line">{{ agentsLine }}</div>
      <div
        v-if="tone !== 'idle'"
        class="m9a-log-status"
        :class="`m9a-log-status--${tone}`"
      >
        <LoadingOutlined v-if="tone === 'running'" spin />
        <CheckCircleOutlined v-else-if="tone === 'success'" />
        <CloseCircleOutlined v-else />
        <span>{{ statusText }}</span>
        <!-- 引导里「项目更新」是后面的步骤，这时走不到，只指向全局设置里的代理 -->
        <div v-if="tone === 'failed'" class="m9a-env-hint">
          {{ t(panel.surface === 'setup' ? 'envFailedHintWizard' : 'envFailedHint') }}
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 失败时的指路跟在结论后面另起一行 */
.m9a-env-hint {
  flex-basis: 100%;
  color: var(--ant-color-text-secondary);
}
</style>

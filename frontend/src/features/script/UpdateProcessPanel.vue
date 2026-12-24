<script setup lang="ts">
import { configTranslator } from '../../shared/translatePanel'
import { computed, nextTick, ref, watch } from 'vue'
import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined } from '@ant-design/icons-vue'
import {
  formatAppliedFiles,
  formatDownloadSize,
  formatDownloadSpeed,
  formatExtractedFiles,
  formatExtractedSize,
  progressBarPercent,
  type MaaFWUpdateProgressPhase,
} from './updateProgress'
import type { ScriptPage } from './useScriptPage'

/** 项目更新的过程面板：标题行（包类型 + 检查 / 更新按钮）和常驻的日志框，进度与结论都写在框里 */
const { page } = defineProps<{ page: ScriptPage }>()
const { panel, t, disabled, project, update } = page
const { checking, applying, progress, result, check, apply } = update
const tc = configTranslator(panel)

const PHASE_KEYS: Record<Exclude<MaaFWUpdateProgressPhase, 'idle'>, string> = {
  checking: 'updatePhaseChecking',
  downloading: 'updatePhaseDownloading',
  extracting: 'updatePhaseExtracting',
  preparing: 'updatePhasePreparing',
  applying: 'updatePhaseApplying',
  validating: 'updatePhaseValidating',
  completed: 'updatePhaseCompleted',
  rolled_back: 'updatePhaseRolledBack',
  failed: 'updatePhaseFailed',
}

const phaseLabel = computed(() => {
  const { phase } = progress.value
  if (phase === 'idle') return ''
  const percent = progressBarPercent(progress.value)
  return percent === null ? t(PHASE_KEYS[phase]) : `${t(PHASE_KEYS[phase])} ${percent}%`
})
const tone = computed<'running' | 'success' | 'failed'>(() => {
  const { phase } = progress.value
  if (phase === 'completed') return 'success'
  return phase === 'failed' || phase === 'rolled_back' ? 'failed' : 'running'
})

const joined = (parts: string[]) => parts.filter(Boolean).join('  ·  ')

// 下载给「已下 / 总量 · 速度」，解压给「n/m 个文件 · 已解压 / 总量」，覆盖给「n/m 个文件」，
// 其余阶段给后端那句描述
const detail = computed(() => {
  const state = progress.value
  const filesText = (files: string) => (files ? t('updateFilesApplied', { files }) : '')
  if (state.phase === 'downloading')
    return joined([formatDownloadSize(state), formatDownloadSpeed(state)])
  if (state.phase === 'extracting')
    return (
      joined([filesText(formatExtractedFiles(state)), formatExtractedSize(state)]) || state.message
    )
  if (state.phase === 'applying') return filesText(formatAppliedFiles(state)) || state.message
  return state.message
})

// 结果的补充信息：最新版本 + 实际下载来源，跟在结论后面
const resultDetail = computed(() => {
  if (!result.value) return ''
  const version = result.value.versionName?.trim() || result.value.latestVersion?.trim()
  const source = result.value.source?.trim()
  const sourceNames: Record<string, string> = {
    mirrorchyan: tc('Update.Source.options.MirrorChyan'),
    github: tc('Update.Source.options.GitHub'),
  }
  return joined([
    version ? `${t('updateResultVersion')}: ${version}` : '',
    source
      ? `${t('updateResultSource')}: ${sourceNames[source.toLowerCase()] ?? source}`
      : '',
  ])
})

// 整行一个颜色。进行中给「阶段 · 进度」，结束后直接用后端那句结论，不另加「已完成」之类的状态词
const statusText = computed(() => {
  if (tone.value === 'running') return joined([phaseLabel.value, detail.value])
  return joined([
    progress.value.message || phaseLabel.value,
    tone.value === 'success' ? resultDetail.value : '',
  ])
})

// 新日志进来时贴到底部，用户手动往上翻时不打扰
const logBox = ref<HTMLElement>()
watch([() => progress.value.logs, statusText], async () => {
  const box = logBox.value
  const nearBottom = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 40
  await nextTick()
  if (logBox.value && nearBottom) logBox.value.scrollTop = logBox.value.scrollHeight
})
</script>

<template>
  <div class="m9a-process">
    <div class="m9a-process-header">
      <span class="m9a-process-title">{{ t('updateProcess') }}</span>
      <a-tag v-if="progress.packageKind" style="margin-inline-end: 0">
        {{ tc(`Update.PackageMode.options.${progress.packageKind}`) }}
      </a-tag>
      <a-space class="m9a-process-actions">
        <!-- 检查与更新共用这个过程面板，一个在跑时另一个不能点 -->
        <a-button
          size="small"
          :loading="checking"
          :disabled="disabled || applying || project.importing.value"
          @click="check"
        >
          {{ t('checkUpdates2') }}
        </a-button>
        <!-- 更新成功后结果仍是「可安装」，按 updated 收起；接回的后台更新没有检查结果，进行中照样显示 -->
        <a-button
          v-if="applying || (result?.installable && !result.updated)"
          type="primary"
          size="small"
          :loading="applying"
          :disabled="disabled || checking || project.importing.value"
          @click="apply"
        >
          {{ t('updateNow') }}
        </a-button>
      </a-space>
    </div>
    <div ref="logBox" class="m9a-log-box">
      <div
        v-for="(line, index) in progress.logs"
        :key="index"
        class="m9a-log-line"
        :class="{ 'm9a-log-line--alert': line.alert }"
      >
        {{ line.text }}
      </div>
      <div
        v-if="progress.phase !== 'idle'"
        class="m9a-log-status"
        :class="`m9a-log-status--${tone}`"
      >
        <LoadingOutlined v-if="tone === 'running'" spin />
        <CheckCircleOutlined v-else-if="tone === 'success'" />
        <CloseCircleOutlined v-else />
        <span>{{ statusText }}</span>
      </div>
    </div>
  </div>
</template>

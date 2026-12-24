import type { PluginPanelContext } from '@auto-mas/host'
import type { PanelTranslator } from '../../shared/translatePanel'
import { ref } from 'vue'
import { JobError, runJob } from './jobPolling'

/** 成功时是哪一种：首次准备 / 更新了已有环境 / 项目没变直接沿用，面板按它选状态词 */
export type MaaFWEnvOutcome = 'prepared' | 'updated' | 'cached'

export interface MaaFWEnvAgent {
  runtimeKind?: string | null
}

interface EnvProgress {
  stage: string
  message: string
  percent: number | null
  log: string | null
}

interface EnvResult {
  agents: MaaFWEnvAgent[]
  logs: string[]
  maafwVersion: string | null
  cached: boolean
  previouslyPrepared: boolean
}

const MAX_ENV_LOG_LINES = 200

/**
 * 读到项目之后就把运行环境备好（下载 MaaFramework、建 agent 环境）。
 * 不做的话这份成本会推迟到用户第一次点运行时才付，界面上看起来像卡住。
 */
export function useEnvPrepare(
  panel: PluginPanelContext,
  t: PanelTranslator,
  report: (cause: unknown) => void
) {
  const preparing = ref(false)
  const ready = ref(false)
  const failed = ref(false)
  const message = ref('')
  const percent = ref<number | null>(null)
  const logs = ref<string[]>([])
  const agents = ref<MaaFWEnvAgent[]>([])
  const outcome = ref<MaaFWEnvOutcome | null>(null)

  /** 换了项目文件：之前备好的不算数，要重新准备 */
  function reset() {
    ready.value = false
    failed.value = false
    message.value = ''
    logs.value = []
  }

  /** `force` 是用户自己点的：环境实际不好使，而后端按项目文件判断看不出来，所以不沿用上次结果 */
  async function prepare(force = false) {
    if (preparing.value || (ready.value && !force)) return
    reset()
    preparing.value = true
    percent.value = null
    agents.value = []
    outcome.value = null
    message.value = t('envPreparingHint')
    try {
      const { data } = await runJob<EnvProgress, EnvResult>(
        panel,
        '/environment',
        { force },
        progress => {
          if (progress.stage === 'log') {
            if (progress.log)
              logs.value = [...logs.value.slice(1 - MAX_ENV_LOG_LINES), progress.log]
            return
          }
          if (progress.message) message.value = progress.message
          if (progress.percent !== null) percent.value = progress.percent
        }
      )
      logs.value = data.logs
      agents.value = data.agents
      message.value = data.maafwVersion ? `MaaFramework ${data.maafwVersion}` : ''
      outcome.value = data.cached ? 'cached' : data.previouslyPrepared ? 'updated' : 'prepared'
      percent.value = 100
      ready.value = true
    } catch (cause) {
      // 最需要逐行日志的就是失败的时候
      if (cause instanceof JobError && cause.data?.logs?.length) logs.value = cause.data.logs
      message.value = (cause instanceof Error && cause.message) || t('envStatusFailed')
      failed.value = true
      report(cause)
    } finally {
      preparing.value = false
    }
  }

  return { preparing, ready, failed, message, percent, logs, agents, outcome, prepare, reset }
}

export type EnvPrepare = ReturnType<typeof useEnvPrepare>

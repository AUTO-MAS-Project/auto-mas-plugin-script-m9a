import type { PluginPanelContext } from '@auto-mas/host'
import { requestEditor } from '../../shared/requestEditor'
import type { MaaFWUpdateData, MaaFWUpdateEvent, MaaFWUpdateJob } from '../../shared/types'
import { ref, shallowRef } from 'vue'
import {
  createUpdateProgressState,
  finishUpdateProgress,
  replayUpdateProgress,
} from './updateProgress'

interface UpdateReply {
  ok: boolean
  message: string
  job_id: string | null
  data: MaaFWUpdateData | null
  events: MaaFWUpdateEvent[]
}

// 手动更新的结果在这台机器上显示过一次就不再接回：后端把最近一次结果留到下次更新或重启，
// 不记的话几小时前的一条失败每次打开编辑页都会标红。只是本机提示状态，不进配置。
const seenUpdateKey = (scriptId: string | null) => `maafw-seen-update:${scriptId}`

function readSeenUpdate(scriptId: string | null) {
  try {
    return localStorage.getItem(seenUpdateKey(scriptId))
  } catch {
    return null
  }
}

function markUpdateSeen(scriptId: string | null, jobId: string | null) {
  if (!jobId) return
  try {
    localStorage.setItem(seenUpdateKey(scriptId), jobId)
  } catch {
    // 本机存不下只是下次打开会再显示一遍
  }
}

const POLL_INTERVAL_MS = 1000
const isAborted = (cause: unknown) => cause instanceof DOMException && cause.name === 'AbortError'

/**
 * 「项目更新」：检查、应用，以及打开页面时接回后台的手动更新。更新在后端后台跑，切走页面、刷新都不打断。
 * 换了项目文件之后由 `onChanged` 重新读项目。
 */
export function useProjectUpdate(panel: PluginPanelContext, onChanged: () => Promise<unknown>) {
  const { scriptId } = panel.target
  const checking = ref(false)
  const applying = ref(false)
  const progress = shallowRef(createUpdateProgressState())
  /** 最近一次成功的检查 / 更新的结果；更新失败时留着上次检查的结果，「执行更新」还在，可以直接重试 */
  const result = shallowRef<MaaFWUpdateData | null>(null)
  // 问清后台有没有更新在跑之前，先不自动准备运行环境：更新占着项目，准备必然被拒，平白弹一条失败
  const resumeChecked = ref(false)

  function settle(success: boolean, message: string, data: MaaFWUpdateData | null) {
    progress.value = finishUpdateProgress(progress.value, { success, message })
    if (success) result.value = data
  }

  const readJob = () => requestEditor<MaaFWUpdateJob>(panel, 'GET', '/update/job')

  /**
   * 每秒取一次正在跑的更新画到面板上，单次没取到就等下一秒再试；它结束后交回最后的状态。
   * `stopped` 为真时不再取；`lost` 为真表示发起更新的连接断了，此时后端没有更新在跑就不再等。
   */
  async function follow({
    runningId = null as string | null,
    stopped = () => false,
    lost = () => false,
  }): Promise<MaaFWUpdateJob | null> {
    while (!stopped()) {
      try {
        const job = await readJob()
        if (stopped()) break
        if (job.state === 'running') {
          runningId = job.jobId
          progress.value = replayUpdateProgress(job.events)
        } else if (runningId || lost()) {
          // 后端重启过就没有这份记录了，剩下的可能是更早的一次
          return runningId && job.jobId === runningId ? job : null
        }
      } catch (cause) {
        if (isAborted(cause)) throw cause
      }
      await new Promise(resolve => setTimeout(resolve, POLL_INTERVAL_MS))
    }
    return null
  }
  async function check() {
    if (checking.value || applying.value) return
    checking.value = true
    progress.value = createUpdateProgressState('checking')
    try {
      const reply = await requestEditor<UpdateReply>(panel, 'POST', '/update', { action: 'check' })
      progress.value = replayUpdateProgress(reply.events)
      if (!reply.ok) result.value = null
      settle(reply.ok, reply.message, reply.data)
    } catch (cause) {
      result.value = null
      settle(false, cause instanceof Error ? cause.message : String(cause), null)
    } finally {
      checking.value = false
    }
  }

  async function apply() {
    if (checking.value || applying.value) return
    applying.value = true
    progress.value = createUpdateProgressState('checking')
    let replied = false
    let lost = false
    const followed = follow({ stopped: () => replied, lost: () => lost }).catch(() => null)
    try {
      const reply = await requestEditor<UpdateReply>(panel, 'POST', '/update', {
        action: 'apply',
      }).catch(async (cause: unknown): Promise<UpdateReply> => {
        // 连接断了不影响后台的更新，接着等它的结果
        lost = cause instanceof TypeError
        const job = lost ? await followed : null
        if (!job?.result) throw cause
        const { code, message, data } = job.result
        return { ok: code === 200, message, data, job_id: job.jobId, events: [] }
      })
      replied = true
      // 最后一秒里的过程还没取到，补一次
      const job = await readJob().catch(() => null)
      if (job && job.jobId === reply.job_id) progress.value = replayUpdateProgress(job.events)
      settle(reply.ok, reply.message, reply.data)
      markUpdateSeen(scriptId, reply.job_id)
      if (reply.ok && reply.data?.updated) await onChanged()
    } catch (cause) {
      replied = true
      if (!isAborted(cause)) {
        settle(false, cause instanceof Error ? cause.message : String(cause), null)
      }
    } finally {
      applying.value = false
    }
  }

  /** 打开页面时接回当前或最近一次手动更新 */
  async function resume() {
    try {
      const job = await readJob()
      if (checking.value || applying.value || job.state === 'idle') return
      if (job.state === 'running') {
        applying.value = true
        resumeChecked.value = true
        try {
          progress.value = replayUpdateProgress(job.events)
          const finished = await follow({ runningId: job.jobId })
          if (finished) await showFinished(finished, true)
          else progress.value = createUpdateProgressState()
        } finally {
          applying.value = false
        }
      } else if (job.jobId !== readSeenUpdate(scriptId)) {
        progress.value = replayUpdateProgress(job.events)
        await showFinished(job, false)
      }
    } catch {
      // 接不回只是不显示上次的过程
    } finally {
      resumeChecked.value = true
    }
  }

  /** 打开页面时已经结束的，页面本来就会读一次项目；`waited`（等到它结束）的才要重读 */
  async function showFinished({ jobId, result: finished }: MaaFWUpdateJob, waited: boolean) {
    if (!finished) return
    settle(finished.code === 200, finished.message, finished.data)
    markUpdateSeen(scriptId, jobId)
    if (waited && finished.data?.updated) await onChanged()
  }
  return { checking, applying, progress, result, resumeChecked, check, apply, resume }
}

export type ProjectUpdate = ReturnType<typeof useProjectUpdate>

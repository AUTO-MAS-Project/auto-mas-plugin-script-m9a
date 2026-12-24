import type { PluginPanelContext } from '@auto-mas/host'
import { requestEditor } from '../../shared/requestEditor'

type JobResult<Data> =
  | { ok: true; message: string; data: Data }
  | { ok: false; message: string; detail?: { data?: Partial<Data> | null } }

/** 作业失败：`message` 可以直接给用户看，`data` 是失败时仍带回来的部分结果（如环境准备的日志） */
export class JobError<Data = unknown> extends Error {
  readonly data: Partial<Data> | null

  constructor(message: string, data: Partial<Data> | null) {
    super(message)
    this.data = data
  }
}

/** 发起一个后台作业并等它做完，期间的进度逐条交给 `onProgress`。离开页面只是不再取，作业照常做完。 */
export async function runJob<Progress, Data>(
  panel: PluginPanelContext,
  suffix: string,
  body: object,
  onProgress: (progress: Progress) => void
): Promise<{ message: string; data: Data }> {
  const { job_id } = await requestEditor<{ job_id: string }>(panel, 'POST', suffix, body)
  let cursor = 0
  for (;;) {
    const page = await requestEditor<{
      events: { type: string; data: Progress }[]
      cursor: number
      done: boolean
      result: JobResult<Data> | null
    }>(panel, 'GET', `/job/${encodeURIComponent(job_id)}?cursor=${cursor}`)
    cursor = page.cursor
    for (const event of page.events) {
      if (event.type === 'progress') onProgress(event.data)
    }
    if (!page.done || !page.result) continue
    const { result } = page
    if (!result.ok) throw new JobError<Data>(result.message, result.detail?.data ?? null)
    return result
  }
}

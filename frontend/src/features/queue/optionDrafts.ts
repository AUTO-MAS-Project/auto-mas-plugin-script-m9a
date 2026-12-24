// 选项编辑器里还没提交的草稿（文本 / 数字 / 密码字段失焦或回车才提交）。
// 页面离开前要先把它们提交掉，提交不了（校验不过）的按未保存处理；编辑器在页面上可能有好几个
// （全局选项、任务选项、各层子选项），由页面提供一个登记处统一调度。

import { inject, provide, type InjectionKey } from 'vue'
import type { MaaFWTaskOptionValue } from '../../shared/types'

/** 提交全部草稿；还有校验不过、留在框里的返回 false */
type FlushDrafts = () => Promise<boolean>

const optionDraftsKey: InjectionKey<{ register: (flush: FlushDrafts) => () => void }> =
  Symbol('MaaFW option drafts')

export function provideOptionDrafts() {
  const holders = new Set<FlushDrafts>()
  provide(optionDraftsKey, {
    register(flush) {
      holders.add(flush)
      return () => {
        holders.delete(flush)
      }
    },
  })
  return {
    // 逐个等：每次提交都以当前选项值为底拼整份值，同时提交后一个会盖掉前一个
    async flush() {
      let committed = true
      for (const flush of [...holders]) {
        if (!(await flush())) committed = false
      }
      return committed
    },
  }
}

export const useOptionDrafts = () => inject(optionDraftsKey)!

/** 草稿键：`选项名\0字段名` */
export const optionDraftKey = (optionName: string, inputName: string) =>
  `${optionName}\0${inputName}`

export const parseOptionDraftKey = (key: string) => {
  const index = key.indexOf('\0')
  return { optionName: key.slice(0, index), inputName: key.slice(index + 1) }
}

type OptionValues = Record<string, MaaFWTaskOptionValue>

const storedField = (values: OptionValues, optionName: string, inputName: string) => {
  const stored = values[optionName]
  return stored && typeof stored === 'object' && !Array.isArray(stored)
    ? (stored[inputName] ?? '')
    : ''
}

/**
 * 选项值换了一份（保存后回读、配置恢复）时，只丢掉那些字段的已存值确实变了的草稿；
 * 字段没变的草稿留着，用户正在输入的内容不被别处的保存冲掉。
 */
export const retainDraftsForUnchangedFields = (
  drafts: Record<string, string>,
  previous: OptionValues,
  next: OptionValues
): Record<string, string> =>
  Object.fromEntries(
    Object.entries(drafts).filter(([key]) => {
      const { optionName, inputName } = parseOptionDraftKey(key)
      return (
        storedField(previous, optionName, inputName) === storedField(next, optionName, inputName)
      )
    })
  )

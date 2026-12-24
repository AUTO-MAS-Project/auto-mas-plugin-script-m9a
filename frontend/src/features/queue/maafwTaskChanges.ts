import type { MaaFWOptionInfo, MaaFWTaskOptionValue } from '../../shared/types'
import { MAAFW_DUPLICATE_TASK_SEPARATOR } from './maafwTaskInstance'

/** 对不上的实例 id → 原任务名：副本去掉 `__MAS_DUP__` 后缀 */
export const maafwMissingTaskName = (taskId: string) => {
  const separatorIndex = taskId.lastIndexOf(MAAFW_DUPLICATE_TASK_SEPARATOR)
  return separatorIndex > 0 ? taskId.slice(0, separatorIndex) : taskId
}

export function describeMaaFWMissingTaskSettings(
  values: Record<string, MaaFWTaskOptionValue> | undefined,
  options: readonly MaaFWOptionInfo[],
  valueSeparator: string,
  fieldSeparator: string
) {
  if (!values) return []
  const optionByName = new Map(options.map(option => [option.name, option]))
  const keys = [...new Set([...optionByName.keys(), ...Object.keys(values)])]
  return keys
    .filter(key => Object.hasOwn(values, key))
    .map(key => {
      const option = optionByName.get(key)
      const value = values[key]
      const mask = (text: string) => (text.startsWith('mas-dpapi:') ? '••••••' : text)
      const caseLabel = (name: string) =>
        option?.cases.find(item => item.name === name)?.label || mask(name)
      let text: string
      if (Array.isArray(value)) {
        text = value.map(caseLabel).join(valueSeparator)
      } else if (typeof value === 'object' && value !== null) {
        text = Object.entries(value)
          .map(([name, stored]) => {
            const input = option?.inputs.find(item => item.name === name)
            const field = input?.password ? '••••••' : mask(stored)
            return option && option.inputs.length <= 1
              ? field
              : (input?.label || name) + ': ' + field
          })
          .join(fieldSeparator)
      } else {
        text = caseLabel(value)
      }
      return { key, label: option?.label || key, value: text }
    })
}

// 「见过哪些任务」只是「添加任务」里标 NEW 用的本机状态，按托管存在 localStorage，不进配置。
// 键名沿用搬成插件之前的，原来记过的继续有效。
const seenStorageKey = (scriptId: string) => `maafw-seen-tasks:${scriptId}`

const readSeen = (scriptId: string): Set<string> | null => {
  try {
    const raw = localStorage.getItem(seenStorageKey(scriptId))
    if (raw === null) return null
    const parsed = JSON.parse(raw)
    return new Set(Array.isArray(parsed) ? parsed.filter(item => typeof item === 'string') : [])
  } catch {
    return null
  }
}

const writeSeen = (scriptId: string, names: Iterable<string>) => {
  try {
    localStorage.setItem(seenStorageKey(scriptId), JSON.stringify([...new Set(names)]))
  } catch {
    // 本机存不下只是少个提示
  }
}

/**
 * 当前 interface 里用户没见过的任务名。第一次打开这个托管时把现有任务全记成见过，
 * 刚导入的项目不会满屏 NEW。
 */
export const resolveMaaFWNewTaskNames = (scriptId: string, taskNames: readonly string[]) => {
  const seen = readSeen(scriptId)
  if (seen === null) {
    writeSeen(scriptId, taskNames)
    return new Set<string>()
  }
  return new Set(taskNames.filter(name => !seen.has(name)))
}

/** 把任务记成见过（NEW 在「添加任务」里露了面时调用） */
export const markMaaFWTasksSeen = (scriptId: string, taskNames: readonly string[]) => {
  if (taskNames.length === 0) return
  const seen = readSeen(scriptId) ?? new Set<string>()
  const unseen = taskNames.filter(name => !seen.has(name))
  if (unseen.length > 0) writeSeen(scriptId, [...seen, ...unseen])
}

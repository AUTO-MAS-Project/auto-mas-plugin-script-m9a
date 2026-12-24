import { requestEditor } from '../../shared/requestEditor'
import type { MaaFWShellInstanceImportItem, MaaFWShellInstanceItem } from '../../shared/types'
import { computed, h, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import {
  allHotkeyOptions,
  collectHotkeyImportCandidates,
  mergeImportedHotkeys,
} from './hotkeyImport'
import { parseHotkeyMap } from './hotkeyOptions'
import { buildShellImportReportLines, summarizeShellImport } from './shellInstanceImport'
import type { ScriptPage } from './useScriptPage'

/**
 * 引导最后一步：把外壳（MFAAvalonia / MXU / MFW-PyQt6）里配好的实例导入成账号，然后离开引导。
 * 不勾就是建第一个空账号；一个都没导成也照样往下走，不把用户卡在引导里。
 */
export function useShellImport(
  page: ScriptPage,
  finish: (to: 'account' | 'list') => Promise<boolean>
) {
  const { panel, t, report, save, changed, storedText, preview } = page
  const instances = ref<MaaFWShellInstanceItem[]>([])
  const selected = ref<string[]>([])
  /** 勾选的实例带着键位才显示这个开关，默认开 */
  const importHotkeys = ref(true)
  const working = ref(false)
  /** 导入过就记下去哪：保存没走成会停在本页，再点只是离开，不能重复建账号 */
  const destination = ref<'account' | 'list' | null>(null)

  /** 进入最后一步时扫一次；扫不到或失败就不显示这一块 */
  async function scan() {
    const { data } = await requestEditor<{ data: MaaFWShellInstanceItem[] }>(
      panel,
      'POST',
      '/shell',
      {}
    ).catch(() => ({ data: [] }))
    // 回到这一步时保留之前的勾选；新出现的默认勾上
    const known = new Set(instances.value.map(item => item.id))
    instances.value = data
    selected.value = data
      .filter(item => !known.has(item.id) || selected.value.includes(item.id))
      .map(item => item.id)
  }

  const label = computed(() => {
    if (destination.value) return t('ok')
    if (working.value && selected.value.length) return t('shellImporting')
    return selected.value.length
      ? t('shellImportButton', { count: selected.value.length })
      : t('createFirstUser')
  })

  /** 外壳上次使用的那份优先，否则按勾选顺序第一份；写不进去只跳过，不挡导入账号 */
  async function writeHotkeys(ids: string[]) {
    const options = allHotkeyOptions(preview.value)
    const [candidate] = collectHotkeyImportCandidates(
      instances.value.filter(item => ids.includes(item.id)),
      options
    )
    if (!candidate) return
    const merged = mergeImportedHotkeys(
      parseHotkeyMap(storedText('Game', 'Hotkeys')),
      options,
      candidate.hotkeys
    )
    await save(changed('Game', 'Hotkeys', JSON.stringify(merged))).catch(() => {})
  }

  const notifyLines = (kind: 'error' | 'warning', lines: string[]) =>
    message[kind]({ content: h('div', lines.map(line => h('div', line))), duration: 8 })

  /** 导入勾选的实例，返回离开引导后去哪：只建成一个打开那个账号，建成多个回托管列表 */
  async function importAccounts(ids: string[]): Promise<'account' | 'list'> {
    if (importHotkeys.value) await writeHotkeys(ids)
    let results: MaaFWShellInstanceImportItem[]
    try {
      const { data } = await requestEditor<{ data: MaaFWShellInstanceImportItem[] }>(
        panel,
        'POST',
        '/shell/import',
        { instances: ids }
      )
      results = data
    } catch (cause) {
      const reason = cause instanceof Error ? cause.message : String(cause)
      report(new Error(t('shellImportAllFailedWithReason', { reason })))
      return 'account'
    }
    const summary = summarizeShellImport(results)
    const names = new Map(instances.value.map(item => [item.id, item.name]))
    const lines = buildShellImportReportLines(summary, t, names)
    if (!summary.created.length) {
      notifyLines('error', [t('shellImportAllFailed'), ...lines])
    } else if (lines.length) {
      notifyLines(summary.failed.length ? 'error' : 'warning', lines)
    }
    return summary.created.length > 1 ? 'list' : 'account'
  }

  async function complete() {
    if (working.value) return
    working.value = true
    try {
      if (selected.value.length && !destination.value) {
        destination.value = await importAccounts([...selected.value])
      }
      await unlocked()
      await finish(destination.value ?? 'account')
    } finally {
      working.value = false
    }
  }

  /** 建账号会短暂锁住托管，锁着时离开引导会被拒 */
  async function unlocked() {
    while (page.disabled.value) {
      await new Promise<void>(resolve => watch(page.disabled, () => resolve(), { once: true }))
    }
  }
  return { instances, selected, importHotkeys, working, destination, label, scan, complete }
}

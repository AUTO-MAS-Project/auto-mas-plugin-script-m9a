import { requestEditor } from '../../shared/requestEditor'
import type { MaaFWShellInstanceImportItem, MaaFWShellInstanceItem } from '../../shared/types'
import { h, ref } from 'vue'
import { message } from 'ant-design-vue'
import {
  allHotkeyOptions,
  collectHotkeyImportCandidates,
  mergeImportedHotkeys,
} from './hotkeyImport'
import { parseHotkeyMap } from './hotkeyOptions'
import { buildShellImportReportLines, summarizeShellImport } from './shellInstanceImport'
import type { ScriptPage } from './useScriptPage'

/** 引导最后一步：把外壳（MFAAvalonia / MXU / MFW-PyQt6）里配好的实例导入成账号，导入后留在本页。 */
export function useShellImport(page: ScriptPage) {
  const { panel, t, report, save, changed, storedText, preview } = page
  /** 还没导入的实例，导入成功的从这里去掉，免得重复建账号 */
  const instances = ref<MaaFWShellInstanceItem[]>([])
  const selected = ref<string[]>([])
  /** 勾选的实例带着键位才显示这个开关，默认开 */
  const importHotkeys = ref(true)
  const working = ref(false)
  const imported = new Set<string>()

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
    instances.value = data.filter(item => !imported.has(item.id))
    selected.value = instances.value
      .filter(item => !known.has(item.id) || selected.value.includes(item.id))
      .map(item => item.id)
  }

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

  async function importAccounts(ids: string[]) {
    if (importHotkeys.value) await writeHotkeys(ids)
    const { data } = await requestEditor<{ data: MaaFWShellInstanceImportItem[] }>(
      panel,
      'POST',
      '/shell/import',
      { instances: ids }
    )
    const summary = summarizeShellImport(data)
    const names = new Map(instances.value.map(item => [item.id, item.name]))
    const lines = buildShellImportReportLines(summary, t, names)
    for (const item of summary.created) imported.add(item.instanceId)
    instances.value = instances.value.filter(item => !imported.has(item.id))
    selected.value = selected.value.filter(id => !imported.has(id))
    if (summary.created.length) {
      panel.notify('success', t('shellImportDone', { count: summary.created.length }))
      if (lines.length) notifyLines(summary.failed.length ? 'error' : 'warning', lines)
    } else {
      notifyLines('error', [t('shellImportAllFailed'), ...lines])
    }
  }

  async function submit() {
    if (working.value || !selected.value.length) return
    working.value = true
    try {
      await importAccounts([...selected.value])
    } catch (cause) {
      const reason = cause instanceof Error ? cause.message : String(cause)
      report(new Error(t('shellImportAllFailedWithReason', { reason })))
    } finally {
      working.value = false
    }
  }

  return { instances, selected, importHotkeys, working, scan, submit }
}

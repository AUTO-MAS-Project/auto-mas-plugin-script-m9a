import type { PluginPanelSaveResult } from '@auto-mas/host'
import type { PanelTranslator } from './translatePanel'

export function useRequireSaved(t: PanelTranslator) {
  return (result: PluginPanelSaveResult) => {
    if (!result.ok) throw new Error(result.message || t('saveFailed'))
  }
}

import type { PluginPanelContext } from '@auto-mas/host'

export function panelTranslator(panel: PluginPanelContext) {
  return (key: string, params?: Record<string, string | number>) => {
    void panel.locale.value
    const fullKey = 'panel.' + key
    const translated = panel.t(fullKey, params)
    return translated && translated !== fullKey ? translated : key
  }
}

export type PanelTranslator = ReturnType<typeof panelTranslator>

/** 取 config.* 词条，与宿主的声明式表单共用一套，如 `Update.Source.label` */
export function configTranslator(panel: PluginPanelContext) {
  return (key: string) => {
    void panel.locale.value
    return panel.t(key)
  }
}

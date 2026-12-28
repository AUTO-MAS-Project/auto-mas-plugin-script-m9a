import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { Script } from 'node:vm'
import { useRequireSaved } from '../src/shared/requireSaved.ts'
import { panelTranslator } from '../src/shared/translatePanel.ts'

const root = new URL('../../src/m9a_adapter/ui/', import.meta.url)
const { pages } = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8'))

for (const [name, { web }] of Object.entries(pages)) {
  test(name, () => {
    const js = readFileSync(new URL(web.entry, root), 'utf8')
    assert.ok(js.includes('__AUTO_MAS_PLUGIN_MODULE__'))
    new Script(js, { filename: web.entry })
    for (const style of web.styles) {
      const css = readFileSync(new URL(style, root), 'utf8')
      assert.ok(css.trim().length > 0)
    }
  })
}


test('save failure follows the current panel language without masking host errors', () => {
  const catalogs = Object.fromEntries(['en-US', 'zh-CN'].map(locale => [
    locale, JSON.parse(readFileSync(new URL(`../i18n/${locale}.json`, root), 'utf8')),
  ]))
  const language = { value: 'zh-CN' }
  const requireSaved = useRequireSaved(panelTranslator({
    locale: language,
    t: key => catalogs[language.value][`plugins.m9a_adapter.${key}`],
  }))
  for (const [locale, message] of [['en-US', 'Failed to save changes.'], ['zh-CN', '保存失败']]) {
    language.value = locale
    assert.throws(() => requireSaved({ ok: false, code: 'save_failed', message: '' }), { message })
    assert.throws(() => requireSaved({ ok: false, code: 'save_failed', message: 'from host' }), { message: 'from host' })
    assert.doesNotThrow(() => requireSaved({ ok: true }))
  }
})

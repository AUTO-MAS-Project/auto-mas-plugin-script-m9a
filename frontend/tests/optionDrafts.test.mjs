import assert from 'node:assert/strict'
import test from 'node:test'
import {
  optionDraftKey,
  parseOptionDraftKey,
  retainDraftsForUnchangedFields,
} from '../src/features/queue/optionDrafts.ts'

test('保存后回读只丢掉已存值变了的草稿，其余正在输入的内容留着', () => {
  const kept = optionDraftKey('兑换码', '内容')
  const saved = optionDraftKey('次数', '数量')
  const unfilled = optionDraftKey('新选项', '字段')
  const drafts = { [kept]: '不合规的值', [saved]: '3', [unfilled]: '刚输入' }
  const previous = { 兑换码: { 内容: '旧值' }, 次数: { 数量: '1' }, 模式: 'A' }
  const next = { 兑换码: { 内容: '旧值' }, 次数: { 数量: '3' }, 模式: 'B', 新选项: { 字段: '' } }
  assert.deepEqual(retainDraftsForUnchangedFields(drafts, previous, next), {
    [kept]: '不合规的值',
    [unfilled]: '刚输入',
  })
  assert.deepEqual(parseOptionDraftKey(kept), { optionName: '兑换码', inputName: '内容' })
})

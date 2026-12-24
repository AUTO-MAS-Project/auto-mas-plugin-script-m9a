import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope, nextTick, ref } from 'vue'

const { useLogScroll } = await import('../src/features/script/useLogScroll.ts')

test('日志框一出来就在底部，用户往上翻过不打扰，翻回底部继续跟', async () => {
  const lines = ref(60)
  const scope = effectScope()
  const { logBox, onLogScroll } = scope.run(() => useLogScroll([lines]))
  const box = { scrollTop: 0, clientHeight: 100, get scrollHeight() { return lines.value * 20 } }
  // 接回正在进行的更新：挂载时已经有 60 行
  logBox.value = box
  await nextTick()
  await nextTick()
  assert.equal(box.scrollTop, 1200)

  const add = async () => {
    lines.value++
    await nextTick()
    await nextTick()
  }
  await add()
  assert.equal(box.scrollTop, 1220)

  box.scrollTop = 300
  onLogScroll()
  await add()
  assert.equal(box.scrollTop, 300)

  box.scrollTop = box.scrollHeight - box.clientHeight
  onLogScroll()
  await add()
  assert.equal(box.scrollTop, box.scrollHeight)
  scope.stop()
})

import { nextTick, ref, watch, type WatchSource } from 'vue'

/**
 * 日志框贴底：有新内容就滚到底。用户往上翻过就不打扰，翻回底部再继续跟。
 * 不能靠「更新前是否在底部」判断：接回正在进行的更新时，面板一出来就带着一长串日志。
 */
export function useLogScroll(sources: WatchSource[]) {
  const logBox = ref<HTMLElement>()
  let pinned = true
  function onLogScroll() {
    const box = logBox.value
    if (box) pinned = box.scrollHeight - box.scrollTop - box.clientHeight < 40
  }
  watch(
    sources,
    async () => {
      await nextTick()
      if (logBox.value && pinned) logBox.value.scrollTop = logBox.value.scrollHeight
    },
    { immediate: true }
  )
  return { logBox, onLogScroll }
}

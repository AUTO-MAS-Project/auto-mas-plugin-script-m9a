import { computed, inject, provide, ref } from 'vue'
import type { ComputedRef, InjectionKey } from 'vue'

type OperationFeedback = {
  working: ComputedRef<boolean>
  disabled: ComputedRef<boolean>
  run: (operation: () => Promise<void>) => Promise<void>
  report: (cause: unknown) => void
}

const operationKey: InjectionKey<OperationFeedback> = Symbol('operationFeedback')

export function provideOperationFeedback(
  busy: () => boolean,
  notify: (message: string) => void,
  // 保存期间宿主已经锁住整页交互；再禁用控件，每改一项就会整块变灰闪一下、输入框失去焦点
  { lockWhileWorking = true }: { lockWhileWorking?: boolean } = {}
) {
  const pending = ref(0)
  const working = computed(() => pending.value > 0)
  const disabled = computed(() => busy() || (lockWhileWorking && working.value))

  function report(cause: unknown) {
    // 离开页面时宿主会中止还没回来的请求，不算失败
    if (cause instanceof DOMException && cause.name === 'AbortError') return
    const message = cause instanceof Error ? cause.message : String(cause)
    notify(message)
  }

  async function run(operation: () => Promise<void>) {
    pending.value++
    try {
      await operation()
    } catch (cause) {
      report(cause)
    } finally {
      pending.value--
    }
  }

  const feedback = { working, disabled, run, report }
  provide(operationKey, feedback)
  return feedback
}

export function useOperationFeedback() {
  const feedback = inject(operationKey)
  if (!feedback) throw new Error('Missing operation feedback provider')
  return feedback
}

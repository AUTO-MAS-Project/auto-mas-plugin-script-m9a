export function reorderVisibleQueue(
  order: readonly string[],
  visible: readonly string[],
  reordered: readonly string[]
) {
  const slots = new Set(visible)
  let index = 0
  return order.map(id => (slots.has(id) ? reordered[index++] : id))
}

/** 副本编号按队列里看得见的那些行、按显示出来的名字编：改了名就不再算同一组，隐藏的不占号。 */
export function queueCopyIndices(order: readonly string[], nameOf: (id: string) => string) {
  const groups = new Map<string, string[]>()
  for (const id of order) {
    const name = nameOf(id)
    const ids = groups.get(name)
    if (ids) ids.push(id)
    else groups.set(name, [id])
  }
  return new Map(
    [...groups.values()]
      .filter(ids => ids.length > 1)
      .flatMap(ids => ids.map((id, index) => [id, index + 1] as const))
  )
}

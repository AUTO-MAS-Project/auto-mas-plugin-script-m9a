<template>
  <a-button size="small" :disabled="disabled" @click="openDialog">
    <template #icon>
      <ImportOutlined />
    </template>
    {{ t('shellQueueImport') }}
  </a-button>

  <AppModal
    v-model:open="modalOpen"
    wrap-class-name="mas-plugin-m9a_adapter"
    :title="t('shellQueueImportTitle')"
    :ok-text="t('shellQueueImportOk')"
    :cancel-text="t('cancel')"
    :ok-disabled="!canApply"
    :submitting="applying"
    @ok="apply"
  >
    <a-segmented
      v-model:value="sourceKind"
      block
      class="queue-import-switch"
      :options="sourceKindOptions"
      :disabled="loading || applying"
    />

    <!-- 本脚本的其他用户：单选卡片，选中的那份队列覆盖当前用户的 -->
    <template v-if="sourceKind === 'users'">
      <a-spin :spinning="loading" :class="{ 'queue-import-spin': loading }">
        <a-radio-group
          v-if="userCandidates.length > 0"
          v-model:value="pickedUserId"
          :name="userGroupName"
          class="queue-import-users"
          role="radiogroup"
          :aria-label="t('queueImportFromUsers')"
        >
          <a-radio
            v-for="candidate in userCandidates"
            :key="candidate.userId"
            :value="candidate.userId"
            :disabled="!candidate.entries.length"
            class="queue-import-user"
            :class="{ 'queue-import-user-selected': pickedUserId === candidate.userId }"
          >
            <div class="queue-import-user-head">
              <span class="queue-import-user-name">{{ candidate.name }}</span>
              <span class="queue-import-user-count">
                {{ t('queueTaskCount', { count: candidate.chips.length }) }}
              </span>
              <span v-if="candidate.invalidCount > 0" class="queue-invalid-tag">
                {{ t('queueInvalidCount', { count: candidate.invalidCount }) }}
              </span>
              <span v-if="candidate.passwordCount > 0" class="queue-password-tag">
                {{ t('queueImportPasswordCount', { count: candidate.passwordCount }) }}
              </span>
            </div>
            <MaaFWQueueChips :chips="candidate.chips" />
          </a-radio>
        </a-radio-group>
        <NoData
          v-else-if="!loading"
          class="shell-queue-import-empty"
          :description="t('queueImportNoUsers')"
        />
      </a-spin>
    </template>

    <template v-else>
      <!-- 从哪儿读：默认按脚本的项目来源目录（后端先来源、再内嵌副本），也能临时改指别的目录——
           用户把脚本位置挪了、或者平时用的是另一份外壳时用得上 -->
      <div class="shell-queue-import-source">
        <span class="shell-queue-import-dir" :title="shownDir">
          {{ t('shellQueueImportDir', { dir: shownDir }) }}
        </span>
        <a-button type="link" size="small" :disabled="loading || working" @click="pickDirectory">
          {{ t('mfwHotkeyImportPickDir') }}
        </a-button>
      </div>

      <a-spin :spinning="loading" :class="{ 'queue-import-spin': loading }">
        <a-select
          v-if="instances.length > 0"
          v-bind="selectPopup"
          v-model:value="picked"
          class="shell-queue-import-select"
          :options="instanceOptions"
        />
        <NoData
          v-else-if="!loading"
          class="shell-queue-import-empty"
          :description="t('shellQueueImportNone')"
        />
      </a-spin>
    </template>

    <a-alert type="warning" show-icon :message="t('shellQueueImportNote')" />
  </AppModal>
</template>

<script setup lang="ts">
import { selectPopup } from '../../shared/popup'
import type { PluginPanelContext } from '@auto-mas/host'
import { useOperationFeedback } from '../../shared/operationFeedback'
import { panelTranslator } from '../../shared/translatePanel'
import { requestEditor } from '../../shared/requestEditor'
import { computed, h, ref, useId } from 'vue'
import { notification } from 'ant-design-vue'
import { AppModal, NoData } from '@auto-mas/ui'
import { ImportOutlined } from '@ant-design/icons-vue'
import type {
  MaaFWShellInstanceImportItem,
  MaaFWShellInstanceItem,
  MaaFWTaskSnapshot,
} from '../../shared/types'
import type { MaaFWQueueSource } from './maafwQueueSource'
import MaaFWQueueChips from './MaaFWQueueChips.vue'

const props = defineProps<{
  panel: PluginPanelContext
  describe: (snapshot: MaaFWTaskSnapshot) => MaaFWQueueSource
  replace: (source: MaaFWQueueSource) => Promise<number>
  disabled: boolean
}>()
const emit = defineEmits<{
  imported: [snapshot: MaaFWTaskSnapshot, maskedGlobalInputs: Record<string, string[]>]
}>()
const { panel } = props
const { run, working } = useOperationFeedback()
const t = panelTranslator(panel)

const userGroupName = useId()
const modalOpen = ref(false)
const loading = ref(false)
const applying = ref(false)
const sourceKind = ref<'users' | 'shell'>('users')
const pickedUserId = ref('')
const picked = ref('')
const pickedDir = ref<string>()
const users = ref<{ id: string; name: string; snapshot: MaaFWTaskSnapshot }[]>([])
const instances = ref<MaaFWShellInstanceItem[]>([])
// 队列为空（受管任务不算）的账号不列
const userCandidates = computed(() =>
  users.value
    .map(({ id, name, snapshot }) => ({
      userId: id,
      name,
      ...props.describe(snapshot),
    }))
    .filter(candidate => candidate.chips.length > 0)
)
const pickedUser = computed(() =>
  userCandidates.value.find(item => item.userId === pickedUserId.value)
)
const sourceKindOptions = computed(() => [
  { value: 'users', label: t('queueImportFromUsers') },
  { value: 'shell', label: t('queueImportFromShell') },
])
const shownDir = computed(
  () => pickedDir.value || instances.value[0]?.sourceDir || t('shellQueueImportDefaultDir')
)
const instanceOptions = computed(() =>
  instances.value.map(item => ({
    value: item.id,
    label: [
      item.name,
      item.source,
      item.active ? t('shellImportActive') : '',
      t('shellQueueImportTaskCount', { count: item.taskCount ?? 0 }),
    ]
      .filter(Boolean)
      .join(' · '),
  }))
)
const canApply = computed(
  () =>
    !props.disabled &&
    !loading.value &&
    !working.value &&
    (sourceKind.value === 'users'
      ? Boolean(pickedUser.value?.entries.length)
      : Boolean(picked.value))
)

async function readShell(path?: string) {
  const result = await requestEditor<{ data: MaaFWShellInstanceItem[] }>(panel, 'POST', '/shell', { path })
  instances.value = result.data
  pickedDir.value = path
  picked.value = (result.data.find(item => item.active) ?? result.data[0])?.id ?? ''
}

async function loadSources() {
  loading.value = true
  try {
    await run(async () => {
      await Promise.all([
        requestEditor<typeof users.value>(panel, 'GET', '/queues').then(result => {
          users.value = result
        }),
        readShell(),
      ])
      if (!userCandidates.value.length && instances.value.length) sourceKind.value = 'shell'
    })
  } finally {
    loading.value = false
  }
}

function openDialog() {
  users.value = []
  instances.value = []
  pickedUserId.value = ''
  picked.value = ''
  pickedDir.value = undefined
  sourceKind.value = 'users'
  modalOpen.value = true
  void loadSources()
}

async function pickDirectory() {
  const { path } = await panel.pickPath({ mode: 'folder', defaultPath: pickedDir.value })
  if (!path) return
  loading.value = true
  try {
    await run(() => readShell(path))
  } finally {
    loading.value = false
  }
}

async function apply() {
  if (!canApply.value) return
  applying.value = true
  try {
    await run(async () => {
      if (sourceKind.value === 'users') {
        if (!pickedUser.value) return
        const count = await props.replace(pickedUser.value)
        panel.notify('success', t('shellQueueImportDone', { count }))
        modalOpen.value = false
        return
      }
      const { data } = await requestEditor<{
        data: {
          result: MaaFWShellInstanceImportItem
          snapshot?: MaaFWTaskSnapshot | null
          maskedGlobalInputs: Record<string, string[]>
        }
      }>(panel, 'POST', '/shell/apply', { instance: picked.value, path: pickedDir.value })
      if (!data.result.success || !data.snapshot)
        throw new Error(data.result.error || t('shellFailed'))
      emit('imported', data.snapshot, data.maskedGlobalInputs)
      panel.notify(
        'success',
        t('shellQueueImportDone', { count: data.result.importedTaskCount ?? 0 })
      )
      const skipped = data.result.skipped ?? []
      if (skipped.length) {
        // 没导进来的要用户逐条补，不自动消失
        notification.warning({
          message: t('shellQueueImportSkippedTitle', { count: skipped.length }),
          description: h(
            'ul',
            skipped.map(item => h('li', item))
          ),
          duration: 0,
        })
      }
      modalOpen.value = false
    })
  } finally {
    applying.value = false
  }
}
</script>

<style scoped>
.shell-queue-import-source {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.shell-queue-import-dir {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: var(--ant-color-text-secondary);
}

.shell-queue-import-select {
  width: 100%;
  margin-bottom: 12px;
}

.shell-queue-import-empty {
  margin-bottom: 12px;
}

.queue-import-switch {
  margin-bottom: 12px;
}

/* 读用户列表 / 外壳实例时还没有内容，留出转圈的位置 */
.queue-import-spin {
  display: block;
  min-height: 64px;
}

.queue-import-users {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.queue-import-user {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-inline-end: 0;
  padding: 12px;
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 8px;
  background: var(--ant-color-bg-container);
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    background-color 0.2s ease;
}

.queue-import-users .queue-import-user :deep(.ant-radio + span) {
  flex: 1;
  min-width: 0;
}

.queue-import-user:hover {
  border-color: var(--ant-color-primary-hover);
}

.queue-import-user-selected,
.queue-import-user-selected:hover {
  border-color: var(--ant-color-primary);
  background: var(--ant-color-primary-bg);
}

.queue-import-user-head {
  margin-bottom: 8px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.queue-import-user-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ant-color-text);
  font-weight: 600;
}

.queue-import-user-count {
  color: var(--ant-color-text-secondary);
  font-size: 13px;
}

/* 「N 个不可用」：虚线灰标签 */
.queue-invalid-tag {
  flex: none;
  padding: 0 7px;
  border: 1px dashed var(--ant-color-border);
  border-radius: 4px;
  color: var(--ant-color-text-secondary);
  font-size: 12px;
  line-height: 20px;
  white-space: nowrap;
}

/* 「N 项密码需重填」：警告色标签 */
.queue-password-tag {
  flex: none;
  padding: 0 7px;
  border: 1px solid var(--ant-color-warning-border);
  border-radius: 4px;
  background: var(--ant-color-warning-bg);
  color: var(--ant-color-warning-text);
  font-size: 12px;
  line-height: 20px;
  white-space: nowrap;
}
</style>

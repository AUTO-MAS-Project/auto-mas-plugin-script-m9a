<script setup lang="ts">
import { computed } from 'vue'
import type { ScriptPage } from './useScriptPage'

/**
 * 跟随来源目录时的状态行：跟随哪个目录、上次什么时候同步过，以及「立即同步」。
 * 源码形态的项目必然跟随，这一行放在目录字段下面；普通项目开了开关时跟着开关。
 */
const { page } = defineProps<{ page: ScriptPage; disabled: boolean }>()
const { t, embedded, project, storedText } = page
const { importing, sync } = project

const statusText = computed(() => {
  const path = embedded.value?.sourcePath || storedText('Info', 'Path')
  const syncedAt = embedded.value?.followSourceSyncedAt
  return syncedAt
    ? t('maafwFollowSourceStatus', { path, time: syncedAt.slice(0, 16).replace('T', ' ') })
    : t('maafwFollowSourceNotSynced', { path })
})
</script>

<template>
  <div class="m9a-follow-status">
    <a-tag v-if="embedded?.sourceForm" color="processing" class="m9a-follow-tag">
      {{ t('maafwSourceFormTag') }}
    </a-tag>
    <span>{{ statusText }}</span>
    <span v-if="!embedded?.sourceExists" class="m9a-follow-missing">
      {{ t('maafwFollowSourceMissing') }}
    </span>
    <a-button size="small" :loading="importing" :disabled="disabled" @click="sync">
      {{ t('maafwFollowSourceSyncNow') }}
    </a-button>
  </div>
</template>

<style scoped>
.m9a-follow-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ant-color-primary);
  overflow-wrap: anywhere;
}

.m9a-follow-status .ant-btn {
  font-size: 12px;
}

.m9a-follow-tag {
  margin-inline-end: 0;
}

.m9a-follow-missing {
  color: var(--ant-color-warning);
}
</style>

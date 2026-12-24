<script setup lang="ts">
import { configTranslator } from '../../shared/translatePanel'
import { computed } from 'vue'
import { SectionCard, UpdatePackageMode } from '@auto-mas/ui'
import CdkField from './CdkField.vue'
import ConfigField from './ConfigField.vue'
import UpdateProcessPanel from './UpdateProcessPanel.vue'
import type { ScriptPage } from './useScriptPage'

const { page } = defineProps<{ page: ScriptPage }>()
const { panel, t, run, disabled, save, changed, storedText, preview, update } = page
const { result, progress } = update
const tc = configTranslator(panel)

const choices = (field: string, values: string[]) =>
  values.map(value => ({ value, label: tc(`Update.${field}.options.${value}`) }))

// 与后端同一口径：没声明版本判断不了新旧；没接入 Mirror 酱时，只有更新源选 GitHub、项目又写明了
// 仓库才查得到版本。只差更新源没选 GitHub 的，直接告诉用户改源（更新源下拉不随之置灰）
const unavailableReason = computed(() => {
  const project = preview.value?.project
  if (!project) return ''
  if (!project.version) return t('thisScriptDeclaresNo')
  if (project.mirrorchyanRid?.trim()) return ''
  if (!project.github?.trim()) return t('maafwNoMirrorchyanRid')
  return storedText('Update', 'Source') === 'GitHub' ? '' : t('maafwNoMirrorchyanUseGithub')
})

// CDK 有问题时补一条，过程面板里没有这个信息。absent 且后端没给原因时不提示：没填 CDK 已由输入框
// 下那行说过，填了时 absent 只是查版本那次没带 CDK 留下的状态。刚失败过也不提示：结果是更早那次检查的
const cdkWarning = computed(() => {
  if (['failed', 'rolled_back'].includes(progress.value.phase)) return ''
  const status = result.value?.cdkStatus?.trim()
  if (!status || status === 'ok') return ''
  if (status === 'absent' && storedText('Update', 'Source') !== 'MirrorChyan') return ''
  const message = result.value?.cdkMessage?.trim()
  if (message) return message
  return status === 'absent' ? '' : t('cdkStatusIssue', { status })
})
</script>

<template>
  <SectionCard variant="plain" :title="t('update')">
    <a-alert
      v-if="unavailableReason"
      class="m9a-update-alert"
      type="warning"
      show-icon
      :message="unavailableReason"
    />
    <a-form layout="vertical">
      <a-row :gutter="24">
        <a-col :xs="24" :md="12" :xl="6">
          <UpdatePackageMode
            :model-value="storedText('Update', 'PackageMode') === 'full' ? 'full' : 'incremental'"
            :disabled="disabled || Boolean(unavailableReason)"
            @change="
              (value: 'full' | 'incremental') =>
                run(() => save(changed('Update', 'PackageMode', value)))
            "
          />
        </a-col>
        <a-col :xs="24" :md="12" :xl="6">
          <ConfigField
            :panel="panel"
            group="Update"
            field="AutoUpdateMode"
            kind="select"
            :label="tc('Update.AutoUpdateMode.label')"
            :hint="tc('Update.AutoUpdateMode.tip')"
            :choices="choices('AutoUpdateMode', ['Off', 'BeforeRun'])"
            :shown="storedText('Update', 'AutoUpdateMode') === 'Off' ? 'Off' : 'BeforeRun'"
            :disabled="Boolean(unavailableReason)"
          />
        </a-col>
        <a-col :xs="24" :md="12" :xl="6">
          <ConfigField
            :panel="panel"
            group="Update"
            field="Source"
            kind="select"
            :label="tc('Update.Source.label')"
            :hint="tc('Update.Source.tip')"
            :choices="choices('Source', ['MirrorChyan', 'GitHub'])"
          />
        </a-col>
        <a-col :xs="24" :md="12" :xl="6">
          <ConfigField
            :panel="panel"
            group="Update"
            field="Channel"
            kind="select"
            :label="tc('Update.Channel.label')"
            :choices="choices('Channel', ['stable', 'beta'])"
            :disabled="Boolean(unavailableReason)"
          />
        </a-col>
        <a-col :xs="24" :md="12">
          <CdkField :page="page" />
        </a-col>
        <a-col :xs="24" :md="12">
          <ConfigField
            :panel="panel"
            group="Update"
            field="ProxyAddress"
            :label="tc('Update.ProxyAddress.label')"
            :hint="tc('Update.ProxyAddress.tip')"
            :placeholder="tc('Update.ProxyAddress.placeholder')"
          />
        </a-col>
      </a-row>
    </a-form>

    <a-alert
      v-if="cdkWarning"
      class="m9a-update-alert"
      type="warning"
      show-icon
      :message="cdkWarning"
    />

    <!-- 左边当前版本与来源上下两个小框，右边更新过程；窄屏上下排 -->
    <div v-if="preview" class="m9a-update-grid">
      <div class="m9a-update-column">
        <div class="m9a-update-item">
          <div class="m9a-update-label">{{ t('currentVersion') }}</div>
          <div class="m9a-update-value">{{ preview.project.version || t('notDeclared') }}</div>
        </div>
        <div class="m9a-update-item">
          <div class="m9a-update-label">GitHub</div>
          <div class="m9a-update-value">{{ preview.project.github || t('notDeclared') }}</div>
        </div>
      </div>
      <UpdateProcessPanel :page="page" />
    </div>
  </SectionCard>
</template>

<style scoped>
.m9a-update-alert {
  margin-bottom: 16px;
}

.m9a-update-grid {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) 3fr;
  gap: 12px;
  align-items: stretch;
  margin-top: 8px;
}

.m9a-update-column {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.m9a-update-item {
  flex: 1;
  min-width: 0;
  padding: 12px 16px;
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 8px;
}

.m9a-update-label {
  color: var(--ant-color-text-secondary);
  font-size: 12px;
}

.m9a-update-value {
  margin-top: 4px;
  color: var(--ant-color-text);
  font-size: 14px;
  overflow-wrap: anywhere;
}

@media (max-width: 768px) {
  .m9a-update-grid {
    grid-template-columns: 1fr;
  }

  .m9a-update-column {
    flex-direction: row;
  }
}
</style>

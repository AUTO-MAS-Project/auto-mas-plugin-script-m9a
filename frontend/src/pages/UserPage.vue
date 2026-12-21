<script setup lang="ts">
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { computed } from 'vue'
import { type BasicInfoExtraField, BasicInfoBlock, NotifyBlock, ScriptHooksBlock } from '@auto-mas/blocks'
import UserPanel from '../features/queue/UserPanel.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)

const extraFields = computed<BasicInfoExtraField[]>(() => {
  const { t, locale } = props.panel
  void locale.value
  return [
    {
      field: 'Id',
      type: 'text',
      label: t('panel.accountRecordLabel'),
      hint: t('panel.accountRecordHint'),
      placeholder: t('panel.accountRecordPlaceholder'),
    },
    {
      field: 'Password',
      type: 'password',
      placeholder: t('panel.passwordRecordPlaceholder'),
    },
  ]
})
</script>

<template>
  <div class="m9a-page">
    <BasicInfoBlock :panel="panel" :extra-fields="extraFields" />
    <UserPanel :panel="panel" />
    <ScriptHooksBlock :panel="panel" />
    <NotifyBlock :panel="panel" />
  </div>
</template>

<style scoped>
.m9a-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
</style>

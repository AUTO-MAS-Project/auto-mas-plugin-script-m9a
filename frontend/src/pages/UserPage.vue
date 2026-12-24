<script setup lang="ts">
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { computed } from 'vue'
import {
  type BasicInfoExtraField,
  BasicInfoBlock,
  GameBindingBlock,
  NotifyBlock,
  ScriptHooksBlock,
} from '@auto-mas/blocks'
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
      grid: { xs: 24, md: 8 },
    },
    {
      field: 'Password',
      type: 'password',
      hint: '',
      placeholder: t('panel.passwordRecordPlaceholder'),
      grid: { xs: 24, md: 8 },
    },
  ]
})
</script>

<template>
  <div class="m9a-page">
    <GameBindingBlock :panel="panel" />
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

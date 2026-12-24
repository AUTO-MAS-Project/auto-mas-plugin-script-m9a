<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { computed } from 'vue'
import { panelTranslator } from '../../shared/translatePanel'
import ConfigField from './ConfigField.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const t = panelTranslator(props.panel)
const choices = computed(() => [
  { value: 'Project', label: t('m9aLoginModeProject') },
  { value: 'Mas', label: t('m9aLoginModeMas') },
])
</script>

<template>
  <ConfigField
    :panel="panel"
    group="Run"
    field="LoginMode"
    kind="select"
    :choices="choices"
    :hint="t('loginModeHint')"
  />
</template>

<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { computed } from 'vue'
import { panelTranslator } from '../../shared/translatePanel'
import ConfigField from './ConfigField.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const t = panelTranslator(props.panel)
const choices = computed(() => [
  { value: 'Off', label: t('mfwGameUpdateOff') },
  { value: 'Check', label: t('mfwGameUpdateCheck') },
  { value: 'AutoInstall', label: t('mfwGameUpdateAutoInstall') },
])
</script>

<template>
  <ConfigField
    :panel="panel"
    group="Run"
    field="GameUpdateMode"
    kind="select"
    :choices="choices"
    :hint="t('gameUpdateModeHint')"
  />
</template>

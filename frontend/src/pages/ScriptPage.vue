<script setup lang="ts">
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import ScriptPanel from '../features/script/ScriptPanel.vue'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
</script>

<template>
  <ScriptPanel :panel="panel" />
</template>

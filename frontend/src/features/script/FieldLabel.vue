<script setup lang="ts">
import { QuestionCircleOutlined } from '@ant-design/icons-vue'

defineProps<{ text: string; hint?: string }>()
</script>

<template>
  <a-tooltip v-if="hint" :title="hint">
    <span class="m9a-form-label">
      {{ text }}
      <QuestionCircleOutlined class="m9a-help-icon" aria-hidden="true" />
    </span>
  </a-tooltip>
  <span v-else class="m9a-form-label">{{ text }}</span>
</template>

<script setup lang="ts">
import type { PluginPanelContext } from '@auto-mas/host'
import { computed, ref, watch } from 'vue'
import { GameBindingBlock } from '@auto-mas/blocks'
import ControlSection from './ControlSection.vue'
import ProjectSection from './ProjectSection.vue'
import ScriptRun from './ScriptRun.vue'
import ShellImportSection from './ShellImportSection.vue'
import UpdateSection from './UpdateSection.vue'
import { useScriptPage } from './useScriptPage'
import { useShellImport } from './useShellImport'

const { panel } = defineProps<{ panel: PluginPanelContext }>()

// 托管页从上到下列出，引导页每步一节，两边同一个顺序
const SECTIONS = [
  { title: 'project', component: ProjectSection },
  { title: 'control', component: ControlSection },
  { title: 'update', component: UpdateSection },
  { title: 'run', component: ScriptRun },
]
const LAST_STEP = SECTIONS.length - 1

const page = useScriptPage(panel)
const { t, disabled, preview, env } = page

const isSetup = panel.surface === 'setup'
// 旧宿主不给收尾接口，「完成」仍由宿主画
const finish = isSetup ? panel.takeOverSetup?.() : undefined
const step = ref(0)
const steps = computed(() => SECTIONS.map(({ title }) => ({ title: t(title) })))
// 没读到项目，后面几步全是空的；环境没装好，配完了也跑不起来
const canLeave = computed(() => step.value > 0 || (preview.value !== null && env.ready.value))

const shell = finish && useShellImport(page, finish)
const shellShown = computed(
  () =>
    step.value === LAST_STEP && Boolean(shell?.instances.value.length) && !shell?.destination.value
)
watch(step, value => {
  if (value === LAST_STEP) void shell?.scan()
})
</script>

<template>
  <div class="m9a-panel">
    <a-steps v-if="isSetup" class="m9a-setup-steps" size="small" :current="step" :items="steps" />

    <div v-for="(section, index) in SECTIONS" v-show="!isSetup || step === index" :key="section.title">
      <!-- 选哪个模拟器 / 客户端和怎么控制它是一件事，放在控制配置上面 -->
      <GameBindingBlock v-if="section.title === 'control'" :panel="panel" />
      <component :is="section.component" :page="page" />
    </div>

    <ShellImportSection
      v-if="shell && shellShown"
      v-model:selected="shell.selected.value"
      v-model:import-hotkeys="shell.importHotkeys.value"
      :t="t"
      :instances="shell.instances.value"
      :disabled="disabled || shell.working.value"
    />

    <div v-if="isSetup" class="m9a-setup-actions">
      <a-button v-if="step > 0" :disabled="shell?.working.value" @click="step -= 1">
        {{ t('previousStep') }}
      </a-button>
      <a-button v-if="step < LAST_STEP" type="primary" :disabled="!canLeave" @click="step += 1">
        {{ t('next') }}
      </a-button>
      <a-button
        v-else-if="shell"
        type="primary"
        :loading="shell.working.value"
        @click="shell.complete"
      >
        {{ shell.label.value }}
      </a-button>
    </div>
  </div>
</template>

<style scoped>
/* 分节之间已有 16px，步骤条下面补到与正式版相同的 28px */
.m9a-setup-steps {
  margin-bottom: 12px;
}

.m9a-setup-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--ant-color-border-secondary);
}
</style>

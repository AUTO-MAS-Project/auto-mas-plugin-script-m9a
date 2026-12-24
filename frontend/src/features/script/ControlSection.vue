<script setup lang="ts">
import { computed } from 'vue'
import { SectionCard } from '@auto-mas/ui'
import { selectPopup } from '../../shared/popup'
import ConfigField from './ConfigField.vue'
import { fieldCols } from './controlGrid'
import FieldLabel from './FieldLabel.vue'
import { ADB_EXTRA_FIELDS, CONTROL_NOTICE } from './flavor'
import HotkeyField from './HotkeyField.vue'
import { collectHotkeyOptions } from './hotkeyOptions'
import { isDirectControllerType, type ScriptPage } from './useScriptPage'

const { page } = defineProps<{ page: ScriptPage }>()
const {
  panel,
  t,
  disabled,
  storedText,
  loading,
  preview,
  emulatorType,
  controllers,
  controller,
  resources,
  resource,
  changeController,
  changeResource,
} = page

const selectDisabled = computed(() => disabled.value || loading.value || !preview.value)
const isAdb = computed(() => controller.value?.type === 'Adb')
const isDesktop = computed(() => controller.value?.type === 'Win32')
const attachOnly = computed(() => storedText('Game', 'LaunchMode') === 'AttachOnly')

// 没有对当前控制方式 / 资源生效的键位时整格不渲染，格数里也不算它
const hotkeyOptions = computed(() =>
  collectHotkeyOptions(preview.value, controller.value?.name ?? '', resource.value?.name ?? '')
)

// 格宽按格数给，任何格数下最后一行都不留单格。桌面端第一行只有控制方式和资源，启动相关的另起一行
const col = computed(() =>
  fieldCols(
    isAdb.value
      ? [
          'controller',
          'resource',
          'packageName',
          'waitTime',
          ...ADB_EXTRA_FIELDS.map((_, index) => `extra${index}`),
          'strategy',
        ]
      : ['controller', 'resource']
  )
)
const desktopCol = computed(() =>
  fieldCols([
    'launchMode',
    ...(attachOnly.value ? ['closeMode'] : ['unity', 'waitTime']),
    ...(hotkeyOptions.value.length ? ['hotkey'] : []),
  ])
)

// 截图 / 输入方式由所绑的模拟器决定，只读显示
const strategy = computed(() => {
  const extras = emulatorType.value
    ? preview.value?.controlCapabilities.emulatorExtras[emulatorType.value]
    : undefined
  const extrasText = t(
    emulatorType.value === 'avd' ? 'adbStrategyAvdExtras' : 'adbStrategyEmulatorExtras'
  )
  return [
    { label: t('screenshot'), value: extras?.screencap ? extrasText : t('adbStrategyDefault') },
    { label: t('input'), value: extras?.input ? extrasText : t('adbStrategyDefault') },
  ]
})

const launchModes = computed(() => [
  { value: 'DirectExe', label: t('DirectExe'), hint: t('directExeHint') },
  { value: 'AttachOnly', label: t('AttachOnly'), hint: t('masOnlyTakesOver') },
])
const closeModes = computed(() =>
  ['Script', 'OnFailure', 'Always'].map(value => ({ value, label: t(value) }))
)
const unityResolutions = computed(() => [
  { value: 'Off', label: t('mfwUnityResolutionOff') },
  { value: '1920x1080', label: '1920×1080' },
  { value: '1280x720', label: '1280×720' },
])
</script>

<template>
  <SectionCard variant="plain" :title="t('control')">
    <component :is="CONTROL_NOTICE" v-if="CONTROL_NOTICE" :controller-type="controller?.type" :t="t" />
    <a-form layout="vertical">
      <a-row :gutter="24" align="stretch">
        <a-col v-bind="col('controller')">
          <a-form-item>
            <template #label><FieldLabel :text="t('controller')" /></template>
            <a-select
              v-bind="selectPopup"
              size="large"
              :value="controller?.name"
              :placeholder="t('automatic')"
              allow-clear
              :disabled="selectDisabled"
              style="width: 100%"
              @change="changeController"
            >
              <a-select-option
                v-for="item in controllers"
                :key="item.name"
                :value="item.name"
                :disabled="!isDirectControllerType(item.type)"
              >
                {{ item.label || item.name }} · {{ item.type }}
                <span v-if="!isDirectControllerType(item.type)">
                  {{ t('unsupportedController') }}
                </span>
              </a-select-option>
            </a-select>
          </a-form-item>
        </a-col>
        <a-col v-bind="col('resource')">
          <a-form-item>
            <template #label>
              <FieldLabel :text="t('resource')" :hint="t('pickMfwResourceLeave')" />
            </template>
            <a-select
              v-bind="selectPopup"
              size="large"
              :value="resource?.name"
              :placeholder="t('automatic')"
              allow-clear
              :disabled="selectDisabled"
              style="width: 100%"
              @change="changeResource"
            >
              <a-select-option v-for="item in resources" :key="item.name" :value="item.name">
                {{ item.label || item.name }}
              </a-select-option>
            </a-select>
          </a-form-item>
        </a-col>

        <template v-if="isAdb">
          <a-col v-bind="col('packageName')">
            <ConfigField
              :panel="panel"
              group="Game"
              field="PackageName"
              :hint="t('mfwGamePackageNamePassed')"
              :placeholder="t('mfwGamePackageNamePlaceholder')"
            />
          </a-col>
          <a-col v-bind="col('waitTime')">
            <ConfigField
              :panel="panel"
              group="Game"
              field="WaitTime"
              kind="number"
              :min="0"
              :max="9999"
              :hint="t('mfwWaitTimeTip')"
            />
          </a-col>
          <a-col
            v-for="(field, index) in ADB_EXTRA_FIELDS"
            :key="index"
            v-bind="col(`extra${index}`)"
          >
            <component :is="field" :panel="panel" />
          </a-col>
          <a-col v-bind="col('strategy')" class="m9a-strategy-col">
            <a-descriptions :column="1" size="small" bordered class="m9a-strategy">
              <a-descriptions-item v-for="item in strategy" :key="item.label" :label="item.label">
                {{ item.value }}
              </a-descriptions-item>
            </a-descriptions>
          </a-col>
        </template>
      </a-row>

      <a-row v-if="isDesktop" :gutter="24">
        <a-col v-bind="desktopCol('launchMode')">
          <ConfigField
            :panel="panel"
            group="Game"
            field="LaunchMode"
            kind="select"
            :choices="launchModes"
          />
        </a-col>
        <a-col v-if="attachOnly" v-bind="desktopCol('closeMode')">
          <ConfigField
            :panel="panel"
            group="Game"
            field="CloseMode"
            kind="select"
            :choices="closeModes"
            :hint="t('mfwCloseGameTip')"
          />
        </a-col>
        <template v-else>
          <a-col v-bind="desktopCol('unity')">
            <ConfigField
              :panel="panel"
              group="Game"
              field="UnityResolution"
              kind="select"
              :choices="unityResolutions"
              :hint="t('mfwUnityResolutionTip')"
            />
          </a-col>
          <a-col v-bind="desktopCol('waitTime')">
            <ConfigField
              :panel="panel"
              group="Game"
              field="WaitTime"
              kind="number"
              :min="0"
              :max="9999"
              :hint="t('mfwWaitTimeTip')"
            />
          </a-col>
        </template>
        <a-col v-if="hotkeyOptions.length" v-bind="desktopCol('hotkey')">
          <HotkeyField :page="page" :options="hotkeyOptions" />
        </a-col>
      </a-row>
    </a-form>
  </SectionCard>
</template>

<style scoped>
/* 策略表撑满所在列，与同一行的表单项（标签 + 输入框）等高，两行均分 */
.m9a-strategy-col {
  display: flex;
}

.m9a-strategy {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  margin-bottom: 16px;
}

/* 表格作为 flex 项拉到满高：height:100% 在这里解析不出来 */
.m9a-strategy :deep(.ant-descriptions-view) {
  display: flex;
  flex: 1;
  flex-direction: column;
}

.m9a-strategy :deep(.ant-descriptions-view table) {
  flex: 1;
}

.m9a-strategy :deep(.ant-descriptions-item-label),
.m9a-strategy :deep(.ant-descriptions-item-content) {
  padding: 4px 12px !important;
  font-size: 13px;
}

.m9a-strategy :deep(.ant-descriptions-item-label) {
  width: 28%;
  color: var(--ant-color-text-secondary);
}
</style>

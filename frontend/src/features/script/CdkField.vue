<script setup lang="ts">
import { requestEditor } from '../../shared/requestEditor'
import { configTranslator } from '../../shared/translatePanel'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { QuestionCircleOutlined } from '@ant-design/icons-vue'
import { MirrorCdkStatusHint } from '@auto-mas/ui'
import type { ScriptPage } from './useScriptPage'

interface CdkState {
  status: string
  expiredTime: number | null
}

const MIRRORCHYAN_CDK_URL = 'https://mirrorchyan.com?source=automas_script_update'

const { page } = defineProps<{ page: ScriptPage }>()
const { panel, t, run, disabled, save, changed, storedText, cdkPrefilled } = page
const tc = configTranslator(panel)

const draft = ref(storedText('Update', 'MirrorChyanCDK'))
watch(
  () => storedText('Update', 'MirrorChyanCDK'),
  cdk => {
    draft.value = cdk
  }
)

// 选了 Mirror 酱却没填：下载注定失败，后端不会替用户改走 GitHub
const missing = computed(
  () => storedText('Update', 'Source') === 'MirrorChyan' && !draft.value.trim()
)

// 更新检查查版本从不带 CDK（不占下载额度），填错了平时看不出来，这里单独查一次：打开页面、预填后、
// 失焦且值变了时各查一次。结果只对查的那个值有效，晚回来的旧请求按序号丢掉；没查成的下次失焦再试。
const state = shallowRef<(CdkState & { cdk: string }) | null>(null)
let querySeq = 0
let queriedCdk = ''
async function refreshState() {
  const cdk = draft.value.trim()
  if (cdk === queriedCdk) return
  queriedCdk = cdk
  const seq = ++querySeq
  const next = cdk
    ? await requestEditor<CdkState>(panel, 'POST', '/mirror-cdk', { cdk }).catch(() => null)
    : null
  if (seq !== querySeq) return
  state.value = next && { ...next, cdk }
  if (!next || next.status === 'error') queriedCdk = ''
}

// 只显示剩多久到期和 CDK 有什么问题；没查成、项目不支持、没有到期时间时整行不显示
const shownState = computed(() => {
  const current = state.value
  if (!current || current.cdk !== draft.value.trim()) return null
  if (['absent', 'unsupported', 'error'].includes(current.status)) return null
  return current.status === 'ok' && !current.expiredTime ? null : current
})

function commit() {
  void run(() => save(changed('Update', 'MirrorChyanCDK', draft.value)))
  void refreshState()
}

onMounted(refreshState)
watch(cdkPrefilled, () => void refreshState())

const openMirrorChyan = () => panel.openExternal(MIRRORCHYAN_CDK_URL)
</script>

<template>
  <a-form-item>
    <template #label>
      <!-- 说明全在问号里：悬停看文案，点问号直接去 Mirror 酱取 CDK -->
      <a-tooltip>
        <template #title>
          {{ tc('Update.MirrorChyanCDK.tip') }}
          <a
            :href="MIRRORCHYAN_CDK_URL"
            style="color: inherit; text-decoration: underline"
            @click.prevent="openMirrorChyan"
          >
            {{ t('cdkGetLink') }}
          </a>
        </template>
        <span class="m9a-form-label">
          {{ tc('Update.MirrorChyanCDK.label') }}
          <a
            :href="MIRRORCHYAN_CDK_URL"
            class="m9a-help-link"
            :aria-label="t('cdkGetLink')"
            @click.stop.prevent="openMirrorChyan"
          >
            <QuestionCircleOutlined class="m9a-help-icon" aria-hidden="true" />
          </a>
        </span>
      </a-tooltip>
    </template>
    <a-input-password
      v-model:value="draft"
      size="large"
      :disabled="disabled"
      :placeholder="tc('Update.MirrorChyanCDK.placeholder')"
      autocomplete="off"
      @blur="commit"
      @press-enter="commit"
    />
    <div v-if="missing" class="m9a-form-hint m9a-form-hint--warning">
      {{ t('cdkMissingForMirror') }}
    </div>
    <MirrorCdkStatusHint :state="shownState" :checking="false" />
    <div v-if="cdkPrefilled" class="m9a-form-hint">{{ t('cdkPrefilledFromGlobal') }}</div>
  </a-form-item>
</template>

<style scoped>
.m9a-help-link {
  display: inline-flex;
}

.m9a-form-hint {
  margin-top: 6px;
  color: var(--ant-color-text-tertiary);
  font-size: 12px;
  line-height: 1.5;
}

.m9a-form-hint--warning {
  color: var(--ant-color-warning);
}
</style>

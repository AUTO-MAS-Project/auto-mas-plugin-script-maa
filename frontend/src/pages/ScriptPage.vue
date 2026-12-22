<template>
  <a-form :model="formData" layout="vertical" class="maa-script-page config-form">
    <a-alert :message="t('core.edit.howUseThis')" type="info" show-icon class="notice-alert">
      <template #description>
        <div class="notice-content">
          <p>{{ t('core.edit.annihilationLaunchesItsOwn') }}</p>
          <p>{{ t('plugins.maa_adapter.edit.maaAdapterSupportsEmulators') }}</p>
        </div>
      </template>
    </a-alert>

    <!-- 基本信息 -->
    <SectionCard variant="plain" :title="t('core.edit.basicInfo')">
      <a-row :gutter="24">
        <a-col :span="8">
          <a-form-item>
            <template #label>
              <FieldLabelWithHint :text="t('core.edit.scriptName')" variant="form" />
            </template>
            <a-input
              v-model:value="formData.info.name"
              @update:value="panel.editPhase && saveField('info', 'name', $event)"
              :placeholder="t('core.edit.enterScriptName')"
              size="large"
              class="modern-input"
              :disabled="disabled"
              @blur="!panel.editPhase && saveField('info', 'name', formData.info.name)"
            />
          </a-form-item>
        </a-col>
        <a-col :span="16">
          <a-form-item>
            <template #label>
              <FieldLabelWithHint
                :text="t('plugins.maa_adapter.edit.maaPath')"
                :hint="t('core.edit.pickFolderHoldingMaa2')"
                variant="form"
              />
            </template>
            <PathPickerField
              v-model="formData.info.path"
              mode="folder"
              :disabled="disabled"
              :placeholder="t('core.edit.pickFolderHoldingMaa')"
              :pick-label="t('core.edit.pickFolder')"
              @pick="selectMaaPath"
            />
          </a-form-item>
        </a-col>
      </a-row>
    </SectionCard>

    <!-- 模拟器 / 游戏绑定 -->
    <GameBindingBlock :panel="panel" />

    <DeclarativeGroup :panel="runPanel" :groups="['run']" />

    <!-- 游戏更新 -->
    <SectionCard variant="plain" :title="t('core.edit.gameUpdate')">
      <a-row :gutter="24">
        <a-col :span="8">
          <a-form-item>
            <template #label>
              <FieldLabelWithHint
                :text="t('core.edit.checkGameUpdateBefore')"
                :hint="t('core.edit.beforeStartingMaaCompare')"
                variant="form"
              />
            </template>
            <a-select
              v-model:value="formData.run.if_check_game_update"
              size="large"
              style="width: 100%"
              :disabled="disabled"
              @change="saveField('run', 'if_check_game_update', $event)"
            >
              <a-select-option :value="true">{{ t('core.edit.yes') }}</a-select-option>
              <a-select-option :value="false">{{ t('core.edit.no') }}</a-select-option>
            </a-select>
          </a-form-item>
        </a-col>
        <a-col :span="8">
          <a-form-item>
            <template #label>
              <FieldLabelWithHint
                :text="t('core.edit.installGamePackageAutomatically')"
                :hint="t('plugins.maa_adapter.script.config.run.if_auto_install_game_apk.tip')"
                variant="form"
              />
            </template>
            <a-select
              v-model:value="formData.run.if_auto_install_game_apk"
              size="large"
              style="width: 100%"
              :disabled="disabled || !formData.run.if_check_game_update"
              @change="saveField('run', 'if_auto_install_game_apk', $event)"
            >
              <a-select-option :value="true">{{ t('core.edit.yes') }}</a-select-option>
              <a-select-option :value="false">{{ t('core.edit.no') }}</a-select-option>
            </a-select>
          </a-form-item>
        </a-col>
        <a-col :span="8">
          <a-form-item>
            <template #label>
              <FieldLabelWithHint
                :text="t('core.edit.gameUpdateTimeoutMinutes')"
                :hint="t('core.edit.timeoutDownloadingInstallingGame')"
                variant="form"
              />
            </template>
            <a-input-number
              v-model:value="formData.run.game_update_time_limit"
              @update:value="panel.editPhase && saveField('run', 'game_update_time_limit', $event ?? 1)"
              :min="1"
              :max="9999"
              size="large"
              class="modern-number-input"
              style="width: 100%"
              :disabled="disabled || !formData.run.if_check_game_update"
              @blur="
                !panel.editPhase && saveField('run', 'game_update_time_limit', formData.run.game_update_time_limit)
              "
            />
          </a-form-item>
        </a-col>
      </a-row>
    </SectionCard>

    <!-- 更新接管 -->
    <ProgramUpdateSettings
      :ready="!disabled"
      :enabled="formData.updates.takeover_enabled"
      :channel="formData.updates.channel"
      :cdk="formData.updates.mirror_chyan_cdk"
      :title="t('core.edit.updateTakeover')"
      :hint="t('core.edit.updateTakeoverTip')"
      :cdk-hint="t('core.edit.updateTakeoverCdkTip')"
      @enabled="handleUpdateEnabled"
      @channel="handleUpdateChannel"
      @cdk="changeCdk"
      @save-cdk="handleSaveCdk"
    >
      <template #package-mode>
        <a-col :span="6">
          <UpdatePackageMode
            v-model="formData.updates.package_mode"
            :disabled="disabled || !formData.updates.takeover_enabled"
            @change="saveField('updates', 'package_mode', $event)"
          />
        </a-col>
      </template>
      <template #cdk-status>
        <MirrorCdkStatusHint :state="cdkState" :checking="cdkChecking" @retry="refreshCdk" />
      </template>
    </ProgramUpdateSettings>
  </a-form>
</template>

<script setup lang="ts">
import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
import {
  FieldLabelWithHint,
  MirrorCdkStatusHint,
  PathPickerField,
  ProgramUpdateSettings,
  SectionCard,
  UpdatePackageMode,
} from '@auto-mas/ui'
import { DeclarativeGroup, GameBindingBlock } from '@auto-mas/blocks'
import { usePanel, type PluginPanelContext, type PluginPanelValue } from '@auto-mas/host'
import { panelRequest } from '../shared/panelRequest'
import { useI18n } from '../shared/i18n'
import { providePanelContext } from '../shared/panelContext'

const props = defineProps<{ panel: PluginPanelContext }>()

const panel = usePanel(props.panel, { checkpoint: true })
providePanelContext(panel)
const { t } = useI18n()
const pending = ref(0)
const disabled = computed(() => panel.locked.value || panel.busy.value || pending.value > 0)

// 游戏更新字段仍由下方的独立分组渲染。
const gameUpdateFields = new Set(['if_check_game_update', 'if_auto_install_game_apk', 'game_update_time_limit'])
const runPanel: PluginPanelContext = {
  ...panel,
  busy: disabled,
  groups: computed(() =>
    panel.groups.value.map(group =>
      group.name === 'run'
        ? { ...group, hints: group.hints.filter(hint => !gameUpdateFields.has(hint.field ?? '')) }
        : group
    )
  ),
}

const formData = reactive({
  info: {
    name: '',
    path: '',
  },
  run: {
    if_check_game_update: false,
    if_auto_install_game_apk: false,
    game_update_time_limit: 60,
  },
  updates: {
    takeover_enabled: false,
    channel: 'stable' as 'stable' | 'beta',
    package_mode: 'full' as 'full' | 'incremental',
    mirror_chyan_cdk: '',
  },
})

watch(
  [panel.values, panel.configRevision],
  ([latest]) => {
    const info = latest.info ?? {}
    const run = latest.run ?? {}
    const upd = latest.updates ?? {}
    formData.info.name = String(info.name ?? '')
    formData.info.path = info.path == null ? '' : String(info.path)
    formData.run.if_check_game_update = Boolean(run.if_check_game_update)
    formData.run.if_auto_install_game_apk = Boolean(run.if_auto_install_game_apk)
    formData.run.game_update_time_limit = Number(run.game_update_time_limit ?? 60)
    formData.updates.takeover_enabled = Boolean(upd.takeover_enabled)
    formData.updates.channel = upd.channel === 'beta' ? 'beta' : 'stable'
    formData.updates.package_mode = upd.package_mode === 'incremental' ? 'incremental' : 'full'
    formData.updates.mirror_chyan_cdk = String(upd.mirror_chyan_cdk ?? '')
  },
  { immediate: true, deep: true }
)

const saveField = async (group: string, field: string, value: PluginPanelValue) => {
  if (!panel.editPhase) pending.value++
  try {
    const result = await panel.saveConfig([{ group, field, value }], panel.editPhase)
    if (!result.ok) throw new Error(result.message || panel.t('panel.editor.saveFailed'))
  } catch (error) {
    panel.notify('error', error instanceof Error ? error.message : String(error))
  } finally {
    if (!panel.editPhase) pending.value--
  }
}

const selectMaaPath = async () => {
  const picked = await panel.pickPath({
    mode: 'folder',
    defaultPath: formData.info.path || undefined,
  })
  if (picked.path) {
    formData.info.path = picked.path
    saveField('info', 'path', picked.path)
  }
}

// ── Mirror 酱 CDK 状态校验 ──
type CdkState = { status: string; expiredTime?: number | null; usingGlobalCdk?: boolean }
const cdkChecking = ref(false)
const cdkState = ref<CdkState | null>(null)
let cdkSeq = 0

const invalidateCdk = () => {
  cdkSeq += 1
  cdkChecking.value = false
  cdkState.value = null
}

const refreshCdk = async () => {
  if (disabled.value || !formData.updates.takeover_enabled || cdkChecking.value) return
  const seq = ++cdkSeq
  cdkChecking.value = true
  try {
    const res = await panelRequest<{ data: CdkState }>(panel, 'POST', '/mirror-cdk', {
      type: 'MAA',
      cdk: formData.updates.mirror_chyan_cdk ?? '',
    })
    if (seq === cdkSeq) cdkState.value = res.data ?? null
  } catch {
    if (seq === cdkSeq) cdkState.value = { status: 'error' }
  } finally {
    if (seq === cdkSeq) cdkChecking.value = false
  }
}

watch(() => formData.updates.mirror_chyan_cdk, invalidateCdk)
watch(
  () => [disabled.value, formData.updates.takeover_enabled],
  () => {
    invalidateCdk()
    void refreshCdk()
  },
  { immediate: true }
)
onScopeDispose(invalidateCdk)

const handleUpdateEnabled = (enabled: boolean) => {
  formData.updates.takeover_enabled = enabled
  saveField('updates', 'takeover_enabled', enabled)
}

const handleUpdateChannel = (channel: 'stable' | 'beta') => {
  formData.updates.channel = channel
  saveField('updates', 'channel', channel)
}

const changeCdk = (value: string) => {
  formData.updates.mirror_chyan_cdk = value
  if (panel.editPhase) void saveField('updates', 'mirror_chyan_cdk', value)
}

const handleSaveCdk = () => {
  if (!panel.editPhase) void saveField('updates', 'mirror_chyan_cdk', formData.updates.mirror_chyan_cdk ?? '')
  void refreshCdk()
}
</script>

<style scoped>
.maa-script-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.notice-alert {
  border-radius: 8px;
}

.notice-content p {
  margin: 0;
  line-height: 1.6;
}

.notice-content p + p {
  margin-top: 4px;
}
</style>

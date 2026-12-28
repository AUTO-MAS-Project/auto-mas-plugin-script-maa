<template>
  <a-form :model="formData" layout="vertical" class="maa-user-page config-form">
    <DeclarativeGroup :panel="accountPanel" :groups="['info']" />

    <SectionCard variant="plain" :title="t('core.edit.taskConfiguration')">
      <template v-if="panel.hasBackupTargets?.value" #actions>
        <a-button size="small" :disabled="loading" @click="panel.openRestoreModal?.()">
          <template #icon><HistoryOutlined /></template>
          {{ t('core.edit.configRestoreTitle') }}
        </a-button>
      </template>

      <TaskPipelineSection
        v-if="formData.info.if_quick_config"
        v-model:form-data="formData"
        :loading="loading"
        :stage-options="stageOptions"
        :activity-stages="activityStages"
        :activity-template="activityTemplate"
        :activity-stage-loading="activityStageLoading"
        :activity-stage-error="activityStageError"
        :depot-item-options="depotItemOptions"
        :depot-item-options-loading="depotItemOptionsLoading"
        :depot-item-options-error="depotItemOptionsError"
        :depot-stage-candidates="depotStageCandidates"
        :depot-stage-candidates-loading="depotStageCandidatesLoading"
        :depot-inventory="depotInventory"
        :depot-inventory-time="depotInventoryTime"
        :depot-plan-editor="depotPlanEditor!"
        :event-depot-plan-editor="eventDepotPlanEditor!"
        :fight-summary="fightSummary"
        :is-edit="Boolean(userId)"
        :infrastructure-importing="importInfrastLoading"
        :infrastructure-options="infrastructureOptions"
        :infrastructure-options-loading="infrastructureLoading"
        :infrast-plan-select="infrastPlanSelect"
        :infrast-plan-state="infrastPlanState"
        @select-and-import-infrastructure-config="handleImportCustomInfrast"
        @select-infrast-plan="handleSelectInfrastPlan"
        @save="handleFieldSave"
        @retry-activity="loadActivityStages(true)"
      >
        <template #fight-detail>
          <MaaStageConfig
            v-model:form-data="formData"
            :loading="loading"
            :stage-mode-options="displayStageModeOptions"
            :stage-options="stageOptions"
            :is-plan-mode="isPlanMode"
            :plan-status="planStatus === 'ready' && !planDayFields ? 'error' : planStatus"
            :display-medicine-numb="displayMedicineNumb"
            :display-series-numb="displaySeriesNumb"
            :max-series="maxSeries"
            :display-stage="displayStage"
            :display-stage1="displayStage1"
            :display-stage2="displayStage2"
            :display-stage3="displayStage3"
            :medicine-numb-tooltip="planTooltip"
            :series-numb-tooltip="planTooltip"
            :stage-tooltip="planTooltip"
            :stage1-tooltip="planTooltip"
            :stage2-tooltip="planTooltip"
            :stage3-tooltip="planTooltip"
            @update-medicine-numb="handleStageUpdate('medicine_numb', $event)"
            @update-series-numb="handleStageUpdate('series_numb', $event)"
            @update-stage="handleStageUpdate('stage', $event)"
            @update-stage1="handleStageUpdate('stage_1', $event)"
            @update-stage2="handleStageUpdate('stage_2', $event)"
            @update-stage3="handleStageUpdate('stage_3', $event)"
            @handle-add-custom-stage="handleAddCustomStage('stage', $event)"
            @handle-add-custom-stage1="handleAddCustomStage('stage_1', $event)"
            @handle-add-custom-stage2="handleAddCustomStage('stage_2', $event)"
            @handle-add-custom-stage3="handleAddCustomStage('stage_3', $event)"
            @save="handleFieldSave"
          />
        </template>
      </TaskPipelineSection>
    </SectionCard>

    <ScriptHooksBlock :panel="scriptHooksPanel" />

    <NotifyBlock :panel="panel" />
  </a-form>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { HistoryOutlined } from '@ant-design/icons-vue'
import { SectionCard } from '@auto-mas/ui'
import { DeclarativeGroup, NotifyBlock, ScriptHooksBlock } from '@auto-mas/blocks'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { useI18n } from '../shared/i18n'
import { providePanelContext } from '../shared/panelContext'
import { useDepotState } from '../features/depot/useDepotState'
import TaskPipelineSection from '../features/pipeline/TaskPipelineSection.vue'
import { useInfrastructure } from '../features/pipeline/useInfrastructure'
import { createScriptHooksPanel, useMaaUserForm } from '../features/pipeline/useMaaUserForm'
import MaaStageConfig from '../features/stage/MaaStageConfig.vue'
import { maxSeriesForServer } from '../features/stage/stage'
import { useStageState } from '../features/stage/useStageState'

const props = defineProps<{ panel: PluginPanelContext }>()

const panel = usePanel(props.panel, { checkpoint: true })
providePanelContext(panel)
const { t } = useI18n()

const { scriptId, userId, formData, loading, handleFieldSave } = useMaaUserForm(panel)
const {
  stageOptions,
  appendCustomStage,
  activityStages,
  activityTemplate,
  activityStageLoading,
  activityStageError,
  loadActivityStages,
  displayStageModeOptions,
  isPlanMode,
  planStatus,
  planDayFields,
  displayMedicineNumb,
  displaySeriesNumb,
  maxSeries,
  displayStage,
  displayStage1,
  displayStage2,
  displayStage3,
  planTooltip,
  fightSummary,
} = useStageState({ panel, scriptId, userId, formData })
const {
  infrastructureOptions,
  infrastPlanState,
  infrastPlanSelect,
  infrastructureLoading,
  importInfrastLoading,
  handleImportCustomInfrast,
  handleSelectInfrastPlan,
} = useInfrastructure({ panel, scriptId, userId, formData })
const {
  depotItemOptions,
  depotItemOptionsLoading,
  depotItemOptionsError,
  depotInventory,
  depotInventoryTime,
  depotStageCandidates,
  depotStageCandidatesLoading,
  depotPlanEditor,
  eventDepotPlanEditor,
} = useDepotState({ panel, disabled: loading, scriptId, userId, formData, handleFieldSave })

const scriptHooksPanel = createScriptHooksPanel(panel)
const scriptHooks = new Set([
  'if_script_before_task',
  'script_before_task',
  'if_script_after_task',
  'script_after_task',
])
const changingServer = ref(false)
panel.registerBeforeLeave?.(() => !changingServer.value)
const accountPanel: PluginPanelContext = {
  ...panel,
  busy: computed(() => panel.busy.value || changingServer.value),
  // 前后置脚本仍由任务配置下方的 ScriptHooksBlock 渲染。
  groups: computed(() =>
    panel.groups.value.map(group =>
      group.name === 'info'
        ? { ...group, hints: group.hints.filter(hint => !scriptHooks.has(hint.field ?? '')) }
        : group
    )
  ),
  async saveConfig(changes, phase) {
    const serverChange = changes.find(({ group, field }) => group === 'info' && field === 'server')
    // 下拉框会依次发送草稿和提交，确认前不改写已选服务器。
    if (serverChange && !panel.editPhase && phase === 'draft') return { ok: true }
    if (
      !serverChange ||
      isPlanMode.value ||
      !formData.info.if_quick_config ||
      formData.info.mode === 'native'
    ) {
      return panel.saveConfig(changes, phase)
    }
    const nextServer = String(serverChange.value)
    const max = maxSeriesForServer(nextServer)
    const current = Number(displaySeriesNumb.value)
    if (current <= max) return panel.saveConfig(changes, phase)

    const server = panel.t(`info.server.options.${nextServer}`).split(/\s*[(（]/, 1)[0]
    changingServer.value = true
    try {
      const { confirmed } = await panel.confirm({
        title: t('core.edit.switchServer'),
        message: t('core.edit.switchServerSeriesMessage', { server, max, current }),
        confirmText: t('core.edit.switchServerSeriesConfirm', { max }),
      })
      if (!confirmed) return { ok: false, code: 'cancelled', message: '' }
      return await panel.saveConfig(
        [...changes, { group: 'stage', field: 'series_numb', value: String(max) }],
        phase
      )
    } finally {
      changingServer.value = false
    }
  },
}

const handleStageUpdate = (field: string, value: string | number) => {
  if (isPlanMode.value) return
  void handleFieldSave(`stage.${field}`, value)
}

const handleAddCustomStage = (field: string, stageName: string) => {
  const code = stageName.trim()
  if (!code) return
  appendCustomStage(code)
  if (!isPlanMode.value) {
    void handleFieldSave(`stage.${field}`, code)
  }
}
</script>

<style scoped>
.maa-user-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.maa-user-page :deep(.ant-form-item-label > label) {
  font-weight: 500;
}
</style>

<template>
  <CultivationView
    :script-id="scriptId"
    :user-id="userId"
    :script-name="scriptName"
    :form-data="formData"
    :loading="loading"
    :leaving-page="false"
    :checkpoint="!!panel.editPhase"
    :editor-busy="loading"
    :operator-catalog="cultivateOperatorCatalog"
    :operator-options-loading="cultivateOperatorOptionsLoading"
    :operator-options-error="cultivateOperatorOptionsError"
    :skland-role-options="sklandRoleOptions"
    :skland-role-loading="sklandRoleLoading"
    :skland-role-error="sklandRoleError"
    :load-skland-role-options="loadSklandRoleOptions"
    :item-options="depotItemOptions"
    :cultivate-preview="cultivatePreview"
    :cultivate-preview-loading="cultivatePreviewLoading"
    :cultivate-preview-error="cultivatePreviewError"
    :load-cultivate-preview="loadCultivatePreview"
    :import-cultivate-targets="importCultivateTargets"
    :prepare-copilot-analysis="prepareCopilotAnalysis"
    @save="handleFieldSave"
    @binding="changeBinding"
    @back="panel.back()"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { providePanelContext } from '../shared/panelContext'
import CultivationView from '../features/cultivation/CultivationView.vue'
import { useCultivationState } from '../features/cultivation/useCultivationState'
import { useDepotState } from '../features/depot/useDepotState'
import { useMaaUserForm } from '../features/pipeline/useMaaUserForm'

const props = defineProps<{ panel: PluginPanelContext }>()

const panel = usePanel(props.panel, { checkpoint: true })
providePanelContext(panel)

const { scriptId, userId, formData, loading, handleFieldSave, changeBinding: saveBinding } = useMaaUserForm(panel)
const { depotItemOptions, loadDepotItemsAndInventory } = useDepotState({
  panel,
  disabled: loading,
  scriptId,
  userId,
  formData,
  handleFieldSave,
  withEditors: false,
})
const {
  cultivateOperatorCatalog,
  cultivateOperatorOptionsLoading,
  cultivateOperatorOptionsError,
  sklandRoleOptions,
  sklandRoleLoading,
  sklandRoleError,
  loadSklandRoleOptions,
  cultivatePreview,
  cultivatePreviewLoading,
  cultivatePreviewError,
  loadCultivatePreview,
  changeBinding,
  importCultivateTargets,
  prepareCopilotAnalysis,
} = useCultivationState({
  panel,
  disabled: loading,
  scriptId,
  userId,
  formData,
  handleFieldSave,
  saveBinding,
  reloadDepot: loadDepotItemsAndInventory,
})

const scriptName = computed(() => panel.scriptName?.value || 'MAA')
</script>

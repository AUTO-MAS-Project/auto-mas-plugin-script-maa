import { onMounted, ref, watch, type ComputedRef } from 'vue'
import { message } from 'ant-design-vue'
import type { PluginPanelContext } from '@auto-mas/host'
import { panelRequest } from '../../shared/panelRequest'
import { useI18n } from '../../shared/i18n'
import type { SelectOption } from '../../shared/types'

export function useInfrastructure(options: {
  panel: PluginPanelContext
  scriptId: ComputedRef<string>
  userId: ComputedRef<string>
  formData: any
}) {
  const { panel, scriptId, userId, formData } = options
  const report = (error: unknown) =>
    panel.notify('error', error instanceof Error ? error.message : String(error))
  const { t } = useI18n()

  const infrastructureOptions = ref<SelectOption[]>([])
  const infrastPlanState = ref<'period' | 'rotate' | 'mixed' | ''>('')
  const infrastPlanSelect = ref<number>(-1)
  const infrastructureLoading = ref(false)
  const importInfrastLoading = ref(false)

  const loadInfrastructureOptions = async () => {
    if (!scriptId.value || !userId.value) return
    infrastructureLoading.value = true
    try {
      const ids = { scriptId: scriptId.value, userId: userId.value }
      const [combo, sel] = await Promise.all([
        panelRequest<{ data?: SelectOption[]; state?: string }>(
          panel,
          'POST',
          '/user/combox/infrastructure',
          ids
        ),
        panelRequest<{ index?: number }>(
          panel,
          'POST',
          '/user/infrastructure/plan-select/get',
          ids
        ),
      ])
      infrastructureOptions.value = combo.data ?? []
      infrastPlanState.value = (combo.state as any) ?? ''
      infrastPlanSelect.value = typeof sel.index === 'number' ? sel.index : -1
    } catch {
      // 自定义基建未导入时允许为空
    } finally {
      infrastructureLoading.value = false
    }
  }

  const handleImportCustomInfrast = async () => {
    const picked = await panel.pickPath({
      mode: 'file',
      filters: [{ name: 'JSON', extensions: ['json'] }],
    })
    if (!picked.path || importInfrastLoading.value) return
    importInfrastLoading.value = true
    try {
      if (panel.checkpoint && !(await panel.checkpoint())) return
      await panelRequest(panel, 'POST', '/user/infrastructure', {
        scriptId: scriptId.value,
        userId: userId.value,
        jsonFile: picked.path,
      })
      const fileName = picked.path.split('\\').pop()?.split('/').pop() || ''
      formData.task.infrast_name = fileName.replace('.json', '')
      message.success(t('core.edit.baseConfigurationImported'))
      await loadInfrastructureOptions()
    } catch (e) {
      report(e)
    } finally {
      importInfrastLoading.value = false
    }
  }

  const handleSelectInfrastPlan = async (index: number, label: string) => {
    try {
      if (panel.checkpoint && !(await panel.checkpoint())) return
      const res = await panelRequest<{ index: number }>(
        panel,
        'POST',
        '/user/infrastructure/plan-select',
        {
          scriptId: scriptId.value,
          userId: userId.value,
          index,
        }
      )
      infrastPlanSelect.value = res.index
      if (label) message.success(label)
    } catch (e) {
      report(e)
    }
  }

  watch(
    () => formData.task.infrast_mode,
    mode => {
      if (mode === 'Custom') void loadInfrastructureOptions()
    }
  )
  onMounted(() => {
    if (formData.task.infrast_mode === 'Custom') void loadInfrastructureOptions()
  })

  return {
    infrastructureOptions,
    infrastPlanState,
    infrastPlanSelect,
    infrastructureLoading,
    importInfrastLoading,
    handleImportCustomInfrast,
    handleSelectInfrastPlan,
  }
}

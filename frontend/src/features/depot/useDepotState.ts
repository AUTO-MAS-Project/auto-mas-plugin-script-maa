import { onMounted, onScopeDispose, ref, type ComputedRef } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'
import { panelRequest } from '../../shared/panelRequest'
import type { SelectOption } from '../../shared/types'
import { useDepotMaintainPlanEditor } from './useDepotMaintainPlanEditor'

export function useDepotState(options: {
  panel: PluginPanelContext
  disabled: ComputedRef<boolean>
  scriptId: ComputedRef<string>
  userId: ComputedRef<string>
  formData: any
  handleFieldSave: (key: string, value: any) => Promise<boolean>
  withEditors?: boolean
}) {
  const {
    panel,
    disabled,
    scriptId,
    userId,
    formData,
    handleFieldSave,
    withEditors = true,
  } = options

  const depotItemOptions = ref<SelectOption[]>([])
  const depotItemOptionsLoading = ref(false)
  const depotItemOptionsError = ref('')
  const depotInventory = ref<Record<string, number>>({})
  const depotInventoryTime = ref('')
  const depotStageCandidates = ref<Record<string, SelectOption[]>>({})
  const depotStageCandidatesLoading = ref<string[]>([])

  const loadDepotItemsAndInventory = async () => {
    if (!scriptId.value) return
    depotItemOptionsLoading.value = true
    depotItemOptionsError.value = ''
    // 物品目录与账号识别档案互不依赖；没有档案时仍应显示物品名称。
    const loadItems = async () => {
      try {
        const result = await panelRequest<{ data: SelectOption[] }>(panel, 'POST', '/maa/depot/items', {
          scriptId: scriptId.value,
        })
        depotItemOptions.value = result.data ?? []
      } catch (error) {
        depotItemOptionsError.value = error instanceof Error ? error.message : String(error)
      } finally {
        depotItemOptionsLoading.value = false
      }
    }
    const loadInventory = async () => {
      if (!userId.value) return
      try {
        const inventory = await panelRequest<{
          data: Array<{ value: string; label: string }>
          recognizedAt?: string | null
        }>(panel, 'POST', '/maa/depot/inventory', {
          script: { scriptId: scriptId.value },
          userId: userId.value,
        })
        depotInventory.value = Object.fromEntries(
          (inventory.data ?? []).map(item => [item.value, Number(item.label) || 0])
        )
        depotInventoryTime.value = inventory.recognizedAt ?? ''
      } catch {
        // 尚未识别仓库时保留未知库存，不影响物品目录。
      }
    }
    await Promise.all([loadItems(), loadInventory()])
  }

  let candidateBatchPromise: Promise<void> | undefined
  const pendingCandidateIds = new Set<string>()
  const loadDepotStageCandidates = async (itemId: string) => {
    if (!itemId || !scriptId.value || depotStageCandidates.value[itemId]) return
    pendingCandidateIds.add(itemId)
    if (!depotStageCandidatesLoading.value.includes(itemId)) {
      depotStageCandidatesLoading.value = [...depotStageCandidatesLoading.value, itemId]
    }
    candidateBatchPromise ??= Promise.resolve().then(async () => {
      const itemIds = [...pendingCandidateIds]
      pendingCandidateIds.clear()
      candidateBatchPromise = undefined
      try {
        const res = await panelRequest<{ data: Record<string, SelectOption[]> }>(
          panel,
          'POST',
          '/maa/depot/stage/candidates/batch',
          { script: { scriptId: scriptId.value }, itemIds }
        )
        depotStageCandidates.value = { ...depotStageCandidates.value, ...(res.data ?? {}) }
      } finally {
        depotStageCandidatesLoading.value = depotStageCandidatesLoading.value.filter(
          id => !itemIds.includes(id)
        )
      }
    })
    await candidateBatchPromise
  }

  const depotPlanEditor = withEditors
    ? useDepotMaintainPlanEditor({
        draft: !!panel.editPhase,
        getSavedPlans: () => String(formData.task.depot_maintain_plans ?? '[]'),
        savePlans: value => handleFieldSave('task.depot_maintain_plans', value),
        loadStageCandidates: loadDepotStageCandidates,
        getBestStage: itemId => depotStageCandidates.value[itemId]?.[0]?.value,
        isLoading: () => disabled.value,
        eventMode: false,
      })
    : undefined
  const eventDepotPlanEditor = withEditors
    ? useDepotMaintainPlanEditor({
        draft: !!panel.editPhase,
        getSavedPlans: () => String(formData.task.event_depot_maintain_plans ?? '[]'),
        savePlans: value => handleFieldSave('task.event_depot_maintain_plans', value),
        loadStageCandidates: loadDepotStageCandidates,
        getBestStage: itemId => depotStageCandidates.value[itemId]?.[0]?.value,
        isLoading: () => disabled.value,
        eventMode: true,
      })
    : undefined

  if (panel.editPhase && withEditors) {
    panel.registerBeforeLeave?.(
      async () => {
        const results = await Promise.all([
          depotPlanEditor?.flushPendingEdits(),
          eventDepotPlanEditor?.flushPendingEdits(),
        ])
        return !results.includes(false)
      },
      { checkpoint: true }
    )
  }
  onScopeDispose(() => {
    depotPlanEditor?.dispose()
    eventDepotPlanEditor?.dispose()
  })
  onMounted(() => {
    void loadDepotItemsAndInventory()
  })

  return {
    depotItemOptions,
    depotItemOptionsLoading,
    depotItemOptionsError,
    depotInventory,
    depotInventoryTime,
    depotStageCandidates,
    depotStageCandidatesLoading,
    depotPlanEditor,
    eventDepotPlanEditor,
    loadDepotItemsAndInventory,
  }
}

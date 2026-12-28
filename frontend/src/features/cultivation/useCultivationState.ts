import { computed, onMounted, provide, readonly, ref, type ComputedRef } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'
import { panelRequest } from '../../shared/panelRequest'
import type { CultivatePreviewOut, SelectOption } from '../../shared/types'
import { useMaaCultivateDataApi, useMaaCultivateImportApi } from './api'
import { cultivateDataRefreshKey } from './cultivateDataRefresh'
import { cultivateManagementKey, setCultivateManaged } from './cultivateManagement'
import {
  mergeCultivateTargets,
  normalizeCultivateCatalog,
  parseCultivateTargets,
  serializeCultivateTargets,
  type CultivateImportResult,
  type CultivateOperatorCatalogEntry,
} from './cultivateTargets'

export function useCultivationState(options: {
  panel: PluginPanelContext
  disabled: ComputedRef<boolean>
  scriptId: ComputedRef<string>
  userId: ComputedRef<string>
  formData: any
  handleFieldSave: (key: string, value: any) => Promise<boolean>
  saveBinding: (account: string, uid: string) => Promise<boolean>
  reloadDepot: () => Promise<void>
}) {
  const { panel, disabled, scriptId, userId, formData, handleFieldSave, reloadDepot } = options

  const cultivateOperatorCatalog = ref<CultivateOperatorCatalogEntry[]>([])
  const cultivateOperatorOptionsLoading = ref(false)
  const cultivateOperatorOptionsError = ref('')
  const sklandRoleOptions = ref<SelectOption[]>([])
  const sklandRoleLoading = ref(false)
  const sklandRoleError = ref('')
  const cultivatePreview = ref<CultivatePreviewOut | null>(null)
  const cultivatePreviewLoading = ref(false)
  const cultivatePreviewError = ref('')
  const refreshingCultivateData = ref(false)

  const { refresh: refreshCultivateRemote } = useMaaCultivateDataApi(panel)
  const { parseImport } = useMaaCultivateImportApi(panel)

  const loadCultivateOperators = async () => {
    if (!scriptId.value || !userId.value) return
    cultivateOperatorOptionsLoading.value = true
    cultivateOperatorOptionsError.value = ''
    try {
      const res = await panelRequest<{ data: any[] }>(panel, 'POST', '/maa/cultivate/operators', {
        script: { scriptId: scriptId.value },
        userId: userId.value,
      })
      cultivateOperatorCatalog.value = normalizeCultivateCatalog(res.data ?? [])
    } catch (e) {
      cultivateOperatorOptionsError.value = e instanceof Error ? e.message : String(e)
    } finally {
      cultivateOperatorOptionsLoading.value = false
    }
  }

  const loadSklandRoleOptions = async () => {
    sklandRoleLoading.value = true
    sklandRoleError.value = ''
    try {
      const res = await panelRequest<{ data: SelectOption[] }>(
        panel,
        'POST',
        '/maa/cultivate/skland/bindings'
      )
      sklandRoleOptions.value = res.data ?? []
    } catch (e) {
      sklandRoleError.value = e instanceof Error ? e.message : String(e)
    } finally {
      sklandRoleLoading.value = false
    }
  }

  let previewVersion = 0
  let changingBinding = false
  const loadCultivatePreview = async (targetsJson: string) => {
    if (changingBinding || !scriptId.value || !userId.value) return
    const version = ++previewVersion
    cultivatePreviewLoading.value = true
    cultivatePreviewError.value = ''
    try {
      const result = await panelRequest<CultivatePreviewOut>(
        panel,
        'POST',
        '/maa/cultivate/preview',
        { scriptId: scriptId.value, userId: userId.value, targets: targetsJson }
      )
      if (version === previewVersion) cultivatePreview.value = result
    } catch (e) {
      if (version === previewVersion) {
        cultivatePreviewError.value = e instanceof Error ? e.message : String(e)
      }
    } finally {
      if (version === previewVersion) cultivatePreviewLoading.value = false
    }
  }

  const changeBinding = async (account: string, uid: string) => {
    if (changingBinding || disabled.value) return
    // 换绑期间丢弃旧角色的迟到响应，等提交完成再用当前目标重算。
    changingBinding = true
    ++previewVersion
    cultivatePreview.value = null
    cultivatePreviewError.value = ''
    cultivatePreviewLoading.value = false
    try {
      if (!(await options.saveBinding(account, uid))) return
    } finally {
      changingBinding = false
    }
    await loadCultivatePreview(String(formData.task.cultivate_targets || '[]'))
  }

  const importCultivateTargets = async (
    content: string,
    format: 'clipboard' | 'targets' = 'clipboard'
  ): Promise<CultivateImportResult> => {
    const existing = parseCultivateTargets(String(formData.task.cultivate_targets ?? '[]'))
    let incoming = [] as ReturnType<typeof parseCultivateTargets>
    let skipped: string[] = []
    if (format === 'targets') {
      incoming = parseCultivateTargets(content)
    } else {
      const parsed = await parseImport(scriptId.value, content)
      if (parsed.data?.length) {
        const byId = new Map(cultivateOperatorCatalog.value.map(op => [op.value, op]))
        for (const op of normalizeCultivateCatalog(parsed.data)) byId.set(op.value, op)
        cultivateOperatorCatalog.value = [...byId.values()]
      }
      incoming = parseCultivateTargets(parsed.targets ?? '[]')
      skipped = parsed.skippedMessages
    }
    const merged = mergeCultivateTargets(existing, incoming)
    const serialized = serializeCultivateTargets(merged.rows)
    if (merged.result.operatorIds.length) {
      await handleFieldSave('task.cultivate_targets', serialized)
    }
    return { ...merged.result, skipped }
  }

  const prepareCopilotAnalysis = async () => {
    await Promise.all([loadCultivateOperators(), reloadDepot()])
  }

  const cultivateManaging = ref(false)
  provide(cultivateManagementKey, {
    managed: computed(() => Boolean(formData.task.cultivate_all_owned)),
    managing: readonly(cultivateManaging),
    setManaged: async enabled => {
      if (cultivateManaging.value || disabled.value || !userId.value) return
      cultivateManaging.value = true
      try {
        await setCultivateManaged(panel, enabled)
      } finally {
        cultivateManaging.value = false
      }
    },
  })

  provide(cultivateDataRefreshKey, {
    refreshing: refreshingCultivateData,
    refresh: async () => {
      refreshingCultivateData.value = true
      try {
        await refreshCultivateRemote(scriptId.value)
        await Promise.all([loadCultivateOperators(), reloadDepot()])
        if (formData.task.cultivate_targets) {
          await loadCultivatePreview(String(formData.task.cultivate_targets))
        }
        return 'success'
      } finally {
        refreshingCultivateData.value = false
      }
    },
  })

  onMounted(() => {
    void loadCultivateOperators()
  })

  return {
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
  }
}

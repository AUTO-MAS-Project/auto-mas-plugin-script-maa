import { computed, onMounted, ref, watch, type ComputedRef } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'
import { panelRequest } from '../../shared/panelRequest'
import type { SelectOption as Option } from '../../shared/types'
import { useI18n } from '../../shared/i18n'
import type { ActivityItem, SelectOption } from '../../shared/types'
import { summarizeFight } from '../pipeline/taskSummaries'
import { localizeStageOption, maxSeriesForServer, type StageOption } from './stage'

type ActivityOverview = {
  Activity: ActivityItem[]
  ActivityTemplate: ('material' | 'orundum')[]
  ActivityStatus: 'ready' | 'empty' | 'stale' | 'unavailable'
}

export function useStageState(options: {
  panel: PluginPanelContext
  scriptId: ComputedRef<string>
  userId: ComputedRef<string>
  formData: any
}) {
  const { panel, scriptId, userId, formData } = options
  const { t } = useI18n()

  const stageOptions = ref<StageOption[]>([])
  const server = computed(() => String(formData.info.server || 'Official'))
  const maxSeries = computed(() => maxSeriesForServer(server.value))
  const activityByServer = ref<Partial<Record<string, ActivityOverview>>>({})
  const activity = computed(() => activityByServer.value[server.value])
  const activityStages = computed(() => activity.value?.Activity ?? [])
  const activityTemplate = computed(() => activity.value?.ActivityTemplate ?? [])
  const activityStageLoading = ref(false)
  const activityStageError = ref('')
  let latestActivityRequest = 0

  const appendCustomStage = (code: string) => {
    const trimmed = code.trim()
    if (!trimmed || trimmed === '-') return
    if (!stageOptions.value.some(opt => opt.value === trimmed)) {
      stageOptions.value = [...stageOptions.value, { label: trimmed, value: trimmed }]
    }
  }

  const loadStageOptions = async () => {
    const server = String(formData.info.server || 'Official')
    try {
      const res = await panelRequest<{ data: StageOption[] }>(panel, 'POST', '/stages/options', {
        type: 'User',
        server,
        include_label_hints: true,
      })
      stageOptions.value = res.data ?? []
      for (const field of ['stage', 'stage_1', 'stage_2', 'stage_3'] as const) {
        appendCustomStage(String(formData.stage[field] ?? ''))
      }
    } catch {
      // 忽略首次离线失败，保留当前值
    }
  }

  const loadActivityStages = async (refresh = false) => {
    const requestedServer = server.value
    const request = ++latestActivityRequest
    const isCurrent = () => request === latestActivityRequest && requestedServer === server.value
    activityStageLoading.value = true
    activityStageError.value = ''
    try {
      const res = await panelRequest<{ data: Record<string, ActivityOverview> }>(
        panel,
        'POST',
        `/stages/overview?refresh=${refresh}`
      )
      if (!isCurrent()) return

      for (const [region, overview] of Object.entries(res.data ?? {})) {
        if (overview.ActivityStatus !== 'unavailable' || !activityByServer.value[region]) {
          activityByServer.value[region] = overview
        }
      }
      const overview = res.data?.[requestedServer]
      if (!overview || overview.ActivityStatus === 'unavailable') {
        activityStageError.value = t('core.eventDepotPreview.dataUnavailable')
      } else if (overview.ActivityStatus === 'stale') {
        activityStageError.value = t('core.eventDepotPreview.staleData')
      }
    } catch (e) {
      if (isCurrent()) activityStageError.value = e instanceof Error ? e.message : String(e)
    } finally {
      if (isCurrent()) activityStageLoading.value = false
    }
  }

  const plans = ref<Option[]>([])
  const stageModeOptions = computed<SelectOption[]>(() => [
    { label: t('core.edit.fixed'), value: 'Fixed' },
    ...plans.value,
  ])
  const planStatus = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
  const planDayFields = ref<Record<string, any> | null>(null)
  const isPlanMode = computed(() =>
    Boolean(formData.stage.stage_mode && formData.stage.stage_mode !== 'Fixed')
  )

  const loadPlanOptions = async () => {
    if (!scriptId.value || !userId.value) return
    try {
      const res = await panelRequest<{ plans?: Option[] }>(
        panel,
        'GET',
        `/editor/user/${scriptId.value}/${userId.value}`
      )
      plans.value = res.plans ?? []
    } catch {
      // 保留 Fixed 兜底
    }
  }

  const displayStageModeOptions = computed(() => {
    const mode = String(formData.stage.stage_mode ?? 'Fixed')
    if (!mode || mode === 'Fixed' || stageModeOptions.value.some(opt => opt.value === mode)) {
      return stageModeOptions.value
    }
    const label = t(
      planStatus.value === 'error'
        ? 'core.edit.couldNotLoadPlan'
        : planStatus.value === 'ready'
          ? 'core.edit.fromPlan'
          : 'core.edit.loadingConfiguration'
    )
    return [...stageModeOptions.value, { label, value: mode, disabled: true }]
  })

  const displayMedicineNumb = computed(() =>
    isPlanMode.value && planDayFields.value?.medicine_numb !== undefined
      ? Number(planDayFields.value.medicine_numb)
      : Number(formData.stage.medicine_numb ?? 0)
  )
  const displaySeriesNumb = computed(() =>
    isPlanMode.value && planDayFields.value?.series_numb !== undefined
      ? String(planDayFields.value.series_numb)
      : String(formData.stage.series_numb ?? '0')
  )
  const displayStage = computed(() =>
    isPlanMode.value && planDayFields.value?.stage !== undefined
      ? String(planDayFields.value.stage)
      : String(formData.stage.stage ?? '-')
  )
  const displayStage1 = computed(() =>
    isPlanMode.value && planDayFields.value?.stage_1 !== undefined
      ? String(planDayFields.value.stage_1)
      : String(formData.stage.stage_1 ?? '')
  )
  const displayStage2 = computed(() =>
    isPlanMode.value && planDayFields.value?.stage_2 !== undefined
      ? String(planDayFields.value.stage_2)
      : String(formData.stage.stage_2 ?? '')
  )
  const displayStage3 = computed(() =>
    isPlanMode.value && planDayFields.value?.stage_3 !== undefined
      ? String(planDayFields.value.stage_3)
      : String(formData.stage.stage_3 ?? '')
  )
  const planTooltip = computed(() => (isPlanMode.value ? t('core.edit.fromPlan') : ''))
  const fightSummary = computed(() =>
    isPlanMode.value && (!planDayFields.value || planStatus.value !== 'ready')
      ? ''
      : summarizeFight(
          {
            enabled: Boolean(formData.task.if_fight),
            planLabel: isPlanMode.value
              ? displayStageModeOptions.value.find(opt => opt.value === formData.stage.stage_mode)
                  ?.label || ''
              : '',
            stage: displayStage.value,
            stage1: displayStage1.value,
            stage2: displayStage2.value,
            stage3: displayStage3.value,
            series: displaySeriesNumb.value,
            medicine: displayMedicineNumb.value,
          },
          t
        )
  )

  watch(server, () => {
    void loadStageOptions()
    void loadActivityStages(false)
  })
  watch(
    [() => String(formData.stage.stage_mode ?? 'Fixed'), server],
    async ([mode, server], _previous, onCleanup) => {
      let active = true
      onCleanup(() => {
        active = false
      })

      planDayFields.value = null
      if (!mode || mode === 'Fixed') {
        planStatus.value = 'idle'
        return
      }

      planStatus.value = 'loading'
      try {
        const fields = await panelRequest<Record<string, any>>(
          panel,
          'GET',
          `/editor/plan/${encodeURIComponent(mode)}/active?server=${encodeURIComponent(server)}`
        )
        if (!active) return
        planDayFields.value = fields
        planStatus.value = 'ready'
      } catch {
        if (active) planStatus.value = 'error'
      }
    },
    { immediate: true, flush: 'sync' }
  )
  onMounted(() => {
    void Promise.all([loadStageOptions(), loadActivityStages(false), loadPlanOptions()])
  })

  return {
    stageOptions: computed(() => stageOptions.value.map(o => localizeStageOption(o, panel.locale.value, panel.t))),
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
  }
}

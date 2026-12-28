import { ref, watch } from 'vue'
import {
  getDepotMaintainPreset,
  type DepotMaintainPlan,
  type DepotMaintainPresetKey,
} from './depotMaintainPresets'
import {
  eventDepotPlanIdentity,
  parseEventDepotPlans,
  type EventDepotMaintainPlan,
} from './eventDepotMaintainPresets'

export type DepotMaintainPlanRow = DepotMaintainPlan & EventDepotMaintainPlan & { key: number }

interface DepotMaintainPlanEditorOptions {
  getSavedPlans: () => string
  savePlans: (value: string) => Promise<boolean>
  loadStageCandidates: (itemId: string) => Promise<void>
  getBestStage: (itemId: string) => string | undefined
  isLoading: () => boolean
  eventMode?: boolean
  draft?: boolean
}

const DEBOUNCE_FLUSH_MS = 500

// 由用户编辑页持有，折叠或关闭快速配置时仍继续完成编辑。
export function useDepotMaintainPlanEditor(options: DepotMaintainPlanEditorOptions) {
  const plans = ref<DepotMaintainPlanRow[]>([])
  const selectedRowKeys = ref<number[]>([])
  const pendingEdits = new Set<Promise<boolean | void>>()
  const rowEditVersions = new WeakMap<DepotMaintainPlanRow, number>()
  let saveTimer: ReturnType<typeof setTimeout> | undefined
  let lastEmitted: string | null = null
  let nextKey = 0
  let disposed = false
  let editGeneration = 0

  const syncPlans = (value: string) => {
    // 自身保存的回声不重建条目，保留输入、选中状态和打开的下拉。
    if (value === lastEmitted) {
      lastEmitted = null
      return
    }
    lastEmitted = null
    // 配置恢复或编辑被拒后，从宿主草稿重建，之前的候选请求随之失效。
    editGeneration++
    if (saveTimer !== undefined) {
      clearTimeout(saveTimer)
      saveTimer = undefined
    }
    selectedRowKeys.value = []
    try {
      const parsed: unknown = JSON.parse(value || '[]')
      plans.value = options.eventMode
        ? parseEventDepotPlans(parsed).map(plan => ({
            key: nextKey++,
            Stage: '',
            DropId: '',
            ...plan,
          }))
        : Array.isArray(parsed)
          ? parsed
              .filter((plan: unknown): plan is DepotMaintainPlan => {
                if (!plan || typeof plan !== 'object') return false
                const row = plan as Partial<DepotMaintainPlan>
                return (
                  typeof row.Stage === 'string' &&
                  typeof row.DropId === 'string' &&
                  typeof row.DropCount === 'number'
                )
              })
              .map(plan => ({ key: nextKey++, ...plan }))
          : []
    } catch {
      plans.value = []
    }
    const itemIds = new Set(plans.value.map(plan => plan.DropId).filter(Boolean))
    // 卸载时宿主会中止预取。手动选择和导入的请求仍由各自的调用方处理。
    void Promise.all([...itemIds].map(id => options.loadStageCandidates(id))).catch(error => {
      if (!disposed) console.error('[MAA] 无法预加载库存计划关卡', error)
    })
  }
  watch(options.getSavedPlans, syncPlans, { immediate: true })

  const savePlans = async () => {
    if (saveTimer !== undefined) {
      clearTimeout(saveTimer)
      saveTimer = undefined
    }
    const next = JSON.stringify(
      plans.value.map(({ key: _key, ...plan }) => {
        if (!options.eventMode) return plan
        const { Stage: _stage, DropId: _dropId, ...eventPlan } = plan
        return eventPlan
      })
    )
    if (next === options.getSavedPlans()) return true
    lastEmitted = next
    const accepted = await options.savePlans(next)
    // 加锁拒收时宿主值不会变化，watch 不会触发。只回滚仍是当前的那次编辑。
    if (!accepted && !disposed && lastEmitted === next) syncPlans(options.getSavedPlans())
    return accepted
  }

  const queueSave = () => {
    if (options.draft) return savePlans()
    if (saveTimer !== undefined) clearTimeout(saveTimer)
    saveTimer = setTimeout(savePlans, DEBOUNCE_FLUSH_MS)
  }

  const trackPendingEdit = (edit: () => Promise<boolean | void>) => {
    const pending = edit().finally(() => pendingEdits.delete(pending))
    pendingEdits.add(pending)
    return pending
  }

  const onItemChange = (record: DepotMaintainPlanRow) =>
    trackPendingEdit(async () => {
      const itemId = record.DropId
      const version = (rowEditVersions.get(record) ?? 0) + 1
      rowEditVersions.set(record, version)
      // 换物品时旧关卡无效，先清空；候选返回后仅为未被再次编辑的条目选关。
      record.Stage = ''
      if (!(await savePlans())) return false
      if (!itemId) return
      await options.loadStageCandidates(itemId)
      if (
        disposed ||
        !plans.value.includes(record) ||
        record.DropId !== itemId ||
        rowEditVersions.get(record) !== version
      )
        return
      if (!record.Stage) {
        const best = options.getBestStage(itemId)
        if (best) record.Stage = best
      }
      return savePlans()
    })

  const onStageChange = (record: DepotMaintainPlanRow) => {
    // 手选或主动清空关卡都使此前的自动选关失效。
    rowEditVersions.set(record, (rowEditVersions.get(record) ?? 0) + 1)
    savePlans()
  }

  const importPreset = (preset: DepotMaintainPresetKey) =>
    trackPendingEdit(async () => {
      const generation = editGeneration
      selectedRowKeys.value = []
      const imported = getDepotMaintainPreset(preset).map(plan => ({ key: nextKey++, ...plan }))
      await Promise.all(
        [...new Set(imported.map(plan => plan.DropId).filter(Boolean))].map(itemId =>
          options.loadStageCandidates(itemId)
        )
      )
      if (disposed || generation !== editGeneration) return
      for (const plan of imported) {
        const best = options.getBestStage(plan.DropId)
        if (best) plan.Stage = best
      }
      // 合并到当前列表，候选等待期间的新编辑和删除不会被旧快照覆盖。
      plans.value.push(...imported)
      return savePlans()
    })

  const moveRow = (index: number, offset: number) => {
    const target = index + offset
    if (options.isLoading() || target < 0 || target >= plans.value.length) return
    const next = [...plans.value]
    ;[next[index], next[target]] = [next[target], next[index]]
    plans.value = next
    savePlans()
  }

  const appendPlans = (imported: (DepotMaintainPlan | EventDepotMaintainPlan)[]): number => {
    const existing = new Set(
      plans.value.map(plan =>
        options.eventMode ? eventDepotPlanIdentity(plan) : `${plan.Stage}:${plan.DropId}`
      )
    )
    let added = 0
    for (const plan of imported) {
      const identity = options.eventMode
        ? eventDepotPlanIdentity(plan as EventDepotMaintainPlan)
        : `${plan.Stage}:${plan.DropId}`
      if (existing.has(identity)) continue
      existing.add(identity)
      plans.value.push(Object.assign({ key: nextKey++, Stage: '', DropId: '' }, plan))
      added++
    }
    if (added) savePlans()
    return added
  }

  // 活动模式：按 StageType/StageIndex 取条目，没有就补一条；不落盘，由调用方统一保存。
  const ensureEventPlan = (seed: EventDepotMaintainPlan): DepotMaintainPlanRow => {
    const identity = eventDepotPlanIdentity(seed)
    const existing = plans.value.find(plan => eventDepotPlanIdentity(plan) === identity)
    if (existing) return existing
    const row: DepotMaintainPlanRow = { key: nextKey++, Stage: '', DropId: '', ...seed }
    plans.value.push(row)
    return row
  }

  const addPlan = () => {
    let stageIndex = 1
    while (plans.value.some(plan => plan.StageIndex === stageIndex)) stageIndex++
    plans.value.push({
      key: nextKey++,
      Stage: '',
      DropId: '',
      DropCount: options.eventMode ? 999 : 1,
      ...(options.eventMode ? { StageType: 'material' as const, StageIndex: stageIndex } : {}),
    })
    savePlans()
  }

  const removePlan = (key: number) => {
    selectedRowKeys.value = selectedRowKeys.value.filter(selectedKey => selectedKey !== key)
    plans.value = plans.value.filter(plan => plan.key !== key)
    savePlans()
  }

  const removeSelectedPlans = () => {
    plans.value = plans.value.filter(plan => !selectedRowKeys.value.includes(plan.key))
    selectedRowKeys.value = []
    savePlans()
  }

  const flushPendingEdits = async () => {
    while (pendingEdits.size > 0) {
      if ((await Promise.all([...pendingEdits])).includes(false)) return false
    }
    return saveTimer === undefined || savePlans()
  }

  const hasPendingEdits = () => saveTimer !== undefined || pendingEdits.size > 0

  const dispose = () => {
    if (saveTimer !== undefined) savePlans()
    disposed = true
  }

  return {
    plans,
    selectedRowKeys,
    savePlans,
    queueSave,
    loadStageCandidates: options.loadStageCandidates,
    onItemChange,
    onStageChange,
    importPreset,
    appendPlans,
    ensureEventPlan,
    moveRow,
    addPlan,
    removePlan,
    removeSelectedPlans,
    flushPendingEdits,
    hasPendingEdits,
    dispose,
  }
}

export type DepotMaintainPlanEditorState = ReturnType<typeof useDepotMaintainPlanEditor>

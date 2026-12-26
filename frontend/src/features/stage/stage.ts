import { computed, shallowRef, watch } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'
import { panelRequest } from '../../shared/panelRequest'
import type { SelectOption as Option } from '../../shared/types'

export const weekdays = [
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
  'sunday',
]
export const stageCodes = ['stage', 'stage_1', 'stage_2', 'stage_3']

// shortcut: 沿用当前区服资源上限，等 MAA 提供倍率查询接口后读取上游数据。
export const maxSeriesForServer = (server: string) =>
  server === 'Official' || server === 'Bilibili' ? 10 : 6

export function seriesOptions(max: number, auto: string, unchanged: string) {
  return [
    { label: auto, value: '0' },
    ...Array.from({ length: max }, (_, index) => {
      const value = String(max - index)
      return { label: value, value }
    }),
    { label: unchanged, value: '-1' },
  ]
}

export function labelWeekday(day: string, locale: string, width: 'long' | 'short' = 'long') {
  const date = new Date(Date.UTC(2026, 0, 5 + weekdays.indexOf(day)))
  return new Intl.DateTimeFormat(locale.replace('_', '-'), {
    weekday: width,
    timeZone: 'UTC',
  }).format(date)
}

export interface StageOption extends Option {
  open_days?: number[]
}

type Translate = (key: string) => string

export const stageValueLabel = (value: string, t: Translate) =>
  value === '*'
    ? t('core.edit.currentOrLast')
    : value === '-'
      ? t('plugins.maa_adapter.panel.editor.stageLabels.disabled')
      : !value
        ? t('core.edit.none')
        : value

export function localizeStageOption(option: StageOption, locale: string, panelT: Translate): Option {
  if (!option.open_days) return option
  const id = option.value === '-' ? 'disabled' : option.value === '*' ? 'current' : option.value
  const key = 'panel.editor.stageLabels.' + id
  const name = panelT(key)
  if (!name || name === key) return option
  const days = option.open_days
  if (!days.length) return { ...option, label: name }
  const when = days.length === 7
    ? panelT('panel.editor.stageLabels.everyDay')
    : days.map(day => labelWeekday(weekdays[day - 1], locale, 'short')).join(' / ')
  return { ...option, label: name + ' | ' + when }
}

export function useStageOptions(
  panel: PluginPanelContext,
  stageType: () => string,
  server: () => string,
  report: (cause: unknown) => void
) {
  const options = shallowRef<StageOption[]>([])
  const cache = new Map<string, StageOption[]>()
  watch(
    [stageType, server],
    async ([type, region], _, onCleanup) => {
      let current = true
      onCleanup(() => {
        current = false
      })
      const key = `${type}/${region}`
      options.value = cache.get(key) ?? []
      if (!region || cache.has(key)) return
      try {
        const response = await panelRequest<{ data: StageOption[] }>(panel, 'POST', '/stages/options', {
          type,
          server: region,
          include_label_hints: true,
        })
        cache.set(key, response.data)
        if (current) options.value = response.data
      } catch (error) {
        if (current) report(error)
      }
    },
    { immediate: true }
  )
  return computed(() => options.value.map(o => localizeStageOption(o, panel.locale.value, panel.t)))
}

export function stagePoolKeyOf(dayKey: string): string {
  return weekdays.includes(dayKey) ? dayKey[0].toUpperCase() + dayKey.slice(1) : 'ALL'
}

export function useStageOptionsByPool(
  panel: PluginPanelContext,
  poolKeys: () => string[],
  server: () => string,
  report: (cause: unknown) => void
) {
  const rawPools = shallowRef<Record<string, StageOption[]>>({})
  const inflight = new Set<string>()

  watch(
    [poolKeys, server],
    ([pools, region]) => {
      if (!region) return
      const missing = [...new Set(pools)].filter(
        pool => !(pool in rawPools.value) && !inflight.has(`${pool}/${region}`)
      )
      if (!missing.length) return
      for (const pool of missing) {
        const key = `${pool}/${region}`
        inflight.add(key)
        panelRequest<{ data: StageOption[] }>(panel, 'POST', '/stages/options', {
          type: pool,
          server: region,
          include_label_hints: true,
        })
          .then(response => {
            if (server() !== region) return
            rawPools.value = { ...rawPools.value, [pool]: response.data }
          })
          .catch(error => {
            if (server() === region) report(error)
          })
          .finally(() => {
            inflight.delete(key)
          })
      }
    },
    { immediate: true }
  )

  watch(server, () => {
    rawPools.value = {}
  })

  const localizedPools = computed<Record<string, Option[]>>(() => {
    const out: Record<string, Option[]> = {}
    for (const [pool, list] of Object.entries(rawPools.value)) {
      out[pool] = list.map(o => localizeStageOption(o, panel.locale.value, panel.t))
    }
    return out
  })

  const isPoolLoaded = (dayKey: string) => stagePoolKeyOf(dayKey) in rawPools.value
  const getOptions = (dayKey: string): Option[] => localizedPools.value[stagePoolKeyOf(dayKey)] ?? []
  const getBaseValues = (dayKey: string): Set<string> =>
    new Set((rawPools.value[stagePoolKeyOf(dayKey)] ?? []).map(o => o.value || '-'))

  return { rawPools, isPoolLoaded, getOptions, getBaseValues }
}

// 任务行折叠态摘要：不展开也能确认当前生效的配置
import { parseCultivateTargets } from '../cultivation/cultivateTargets'
import { labelWeekday, stageValueLabel, weekdays } from '../stage/stage'

type Translate = (key: string, params?: Record<string, unknown>) => string
const editor = 'plugins.maa_adapter.panel.editor.'
const stages = ['Close', 'Annihilation', 'Chernobog@Annihilation', 'LungmenOutskirts@Annihilation', 'LungmenDowntown@Annihilation']
const modes = ['Normal', 'Rotation', 'Custom']

function stageOptionLabel(value: string, t: Translate) {
  if (value === 'Annihilation') return t(editor + 'currentAnnihilation')
  return stages.includes(value) ? t(editor + value) : value
}

export const annihilationStages = (t: Translate) =>
  stages.map(value => ({ label: stageOptionLabel(value, t), value }))

export const annihilationWeekdays = (locale: string) =>
  weekdays.map(day => ({
    label: labelWeekday(day, locale, 'short'),
    value: day[0].toUpperCase() + day.slice(1),
  }))

/** 代理倍率（旧称连战次数）：'0' 为自动识别倍率，'-1' 为不改动游戏内设置 */
const seriesLabel = (value: string, t: (key: string) => string) =>
  value === '0' ? t('core.edit.seriesAuto') : value === '-1' ? t('core.edit.doNotSwitch') : value

// 关闭态一律返回空串：关着的开关已经表达了关闭，摘要再写一遍就是重复
export const summarizeAnnihilation = (
  stage: string,
  weekday: string,
  completedThisWeek: boolean,
  locale: string,
  t: Translate
) => {
  if (stage === 'Close') return ''
  const day = weekday.toLowerCase()
  const parts = [
    stageOptionLabel(stage, t),
    t(editor + 'startingWeekday', { day: labelWeekday(weekdays.includes(day) ? day : weekdays[0], locale, 'short') }),
    t(editor + (completedThisWeek ? 'doneThisWeek' : 'notDoneThisWeek')),
  ]
  return parts.join(' · ')
}

export const summarizeCultivate = (
  options: { enabled: boolean; targetsJson: string; autoRaise: boolean },
  t: (key: string, values?: { count: number }) => string
) => {
  if (!options.enabled) return ''
  const count = parseCultivateTargets(options.targetsJson).length
  return [
    count
      ? t('plugins.maa_adapter.edit.maaCultivateOperatorCount', { count })
      : t('plugins.maa_adapter.edit.maaCultivateEmpty'),
    t(
      options.autoRaise
        ? 'plugins.maa_adapter.edit.maaCultivateAutoRaiseOn'
        : 'plugins.maa_adapter.edit.maaCultivateAutoRaiseOff'
    ),
  ].join(' · ')
}

export const summarizeDepot = (
  enabled: boolean,
  plansJson: string,
  t: (key: string, values?: { count: number }) => string
) => {
  if (!enabled) return ''
  let count = 0
  try {
    const parsed = JSON.parse(plansJson || '[]')
    count = Array.isArray(parsed) ? parsed.length : 0
  } catch {
    count = 0
  }
  return count
    ? t('plugins.maa_adapter.edit.maaDepotPlanCount', { count })
    : t('plugins.maa_adapter.edit.maaDepotEmpty')
}

const infrastModeLabel = (value: string, t: Translate) =>
  modes.includes(value) ? t(editor + value) : value

export const infrastModes = (t: Translate) =>
  modes.map(value => ({ value, label: infrastModeLabel(value, t) }))

/** customLabel 由调用方拼好（配置名 + 排班名），自定义模式下未选完则只显示模式名 */
export const summarizeInfrast = (enabled: boolean, mode: string, customLabel: string, t: Translate) => {
  if (!enabled) return ''
  const modeText = infrastModeLabel(mode, t)
  return mode === 'Custom' && customLabel ? `${modeText} · ${customLabel}` : modeText
}

export const summarizeFight = (
  options: {
    enabled: boolean
    planLabel?: string
    stage: string
    stage1?: string
    stage2?: string
    stage3?: string
    series: string
    medicine: number
  },
  t: Translate
) => {
  if (!options.enabled) return ''
  // 与 backup.py _compose_stage_text 同口径：按顺序列出非禁用槽位，全部禁用时回退为“当前/上次”。
  const activeStages = [options.stage, options.stage1, options.stage2, options.stage3]
    .filter((value): value is string => value !== undefined && value !== '' && value !== '-')
    .map(value => stageValueLabel(value, t))
  const parts = [
    activeStages.length ? activeStages.join(' / ') : stageValueLabel('*', t),
    t(editor + 'fightSeries', { series: seriesLabel(options.series, t) }),
    t(editor + 'fightMedicine', { count: options.medicine }),
  ]
  return options.planLabel ? `${options.planLabel} · ${parts.join(' · ')}` : parts.join(' · ')
}

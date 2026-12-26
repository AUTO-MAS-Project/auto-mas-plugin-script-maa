<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { DownOutlined, QuestionCircleOutlined } from '@ant-design/icons-vue'
import { usePanel, type PluginPanelChange, type PluginPanelContext } from '@auto-mas/host'
import { planEditorKey } from '../features/stage/planEditorKey'
import {
  labelWeekday,
  maxSeriesForServer,
  seriesOptions,
  stageCodes,
  stagePoolKeyOf,
  useStageOptionsByPool,
  weekdays,
} from '../features/stage/stage'

interface StageSelectOption {
  label: string
  value: string
  disabled?: boolean
}

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel, { checkpoint: true })
const { values: config, locale } = panel
const error = ref('')
const disabled = computed(() => panel.locked.value || panel.busy.value)

function t(key: string, params?: Record<string, unknown>) {
  void locale.value
  const normalized = planEditorKey(key)
  const full = `panel.editor.${normalized}`
  const translated = panel.t(full, params)
  return translated && translated !== full ? translated : key
}

function report(cause: unknown) {
  error.value = cause instanceof Error ? cause.message : String(cause)
  panel.notify('error', error.value)
}

async function editFields(batch: PluginPanelChange[]): Promise<boolean> {
  const edited = batch.filter(({ group, field, value }) => config.value[group]?.[field] !== value)
  if (!edited.length) return true
  error.value = ''
  try {
    const result = await panel.saveConfig(edited, panel.editPhase)
    if (!result.ok) throw new Error(result.message || panel.t('panel.editor.saveFailed'))
    return true
  } catch (cause) {
    report(cause)
    return false
  }
}

// 模式与轮换天数由宿主顶部与固定日程带编辑，本页只保持左轴行锚点不变并切换右侧列区。
const info = computed(() => config.value.info ?? {})
const mode = computed(() => String(info.value.mode || 'ALL'))
const rotateDays = computed(() => {
  const parsed = Number(info.value.rotate_days || 7)
  if (!Number.isInteger(parsed)) return 7
  return Math.min(Math.max(parsed, 1), 31)
})

const dayKeys = computed(() => {
  if (mode.value === 'Weekly') return weekdays
  if (mode.value === 'Rotate') {
    return Array.from({ length: rotateDays.value }, (_, index) => `day${index + 1}`)
  }
  return ['all']
})

const todayWeekday = computed(() => weekdays[(new Date().getDay() + 6) % 7])
const isScrollable = computed(() => mode.value === 'Rotate' && dayKeys.value.length > 7)

const requiredPools = computed(() => [...new Set(dayKeys.value.map(stagePoolKeyOf))])
const { rawPools, isPoolLoaded, getOptions, getBaseValues } = useStageOptionsByPool(
  panel,
  () => requiredPools.value,
  () => 'Official',
  report
)

const columnTitle = (key: string) => {
  if (key === 'all') return t('ALL')
  return weekdays.includes(key)
    ? labelWeekday(key, locale.value, 'short')
    : t('day', { day: key.slice(3) })
}

const maxSeries = maxSeriesForServer('Official')
const seriesOpts = computed(() => seriesOptions(maxSeries, t('seriesAuto'), t('notSwitch')))
const quickSeriesValues = ['0', '1', '2', '4', '6', '10'].filter(
  value => value === '0' || Number(value) <= maxSeries
)
const extraSeriesValues = Array.from({ length: maxSeries }, (_, index) => String(index + 1)).filter(
  value => !quickSeriesValues.includes(value)
)

function cellValue(dayKey: string, field: string): string | number {
  const value = config.value[dayKey]?.[field]
  if (field === 'medicine_numb') {
    const num = Number(value ?? 0)
    return Number.isFinite(num) ? num : 0
  }
  if (field === 'series_numb') return String(value ?? '0')
  return String(value ?? '-') || '-'
}

const allMedicine = computed(() => Number(cellValue('all', 'medicine_numb')))
const allSeries = computed(() => String(cellValue('all', 'series_numb')))
const isExtraSeriesActive = computed(() => extraSeriesValues.includes(allSeries.value))

function onMedicineChange(dayKey: string, next: string | number | null) {
  if (next === null || next === '') {
    void editFields([{ group: dayKey, field: 'medicine_numb', value: 0 }])
    return
  }
  const num = Number(next)
  if (!Number.isFinite(num) || num < 0 || num > 9999) return
  void editFields([{ group: dayKey, field: 'medicine_numb', value: num }])
}

function stepAllMedicine(delta: number) {
  const next = Math.min(Math.max(allMedicine.value + delta, 0), 9999)
  if (next !== allMedicine.value) onMedicineChange('all', next)
}

function onSelectChange(dayKey: string, field: string, value: unknown) {
  void editFields([{ group: dayKey, field, value: String(value ?? '-') || '-' }])
}

// 自定义关卡槽位：从已加载池中推断，改名或清空时同步更新所有引用槽位。
const customStages = ref<[string, string, string, string]>(['', '', '', ''])
const savedCustomStages = ref<[string, string, string, string]>(['', '', '', ''])

const inferredCustomStages = computed(() => {
  const found = new Set<string>()
  for (const dayKey of dayKeys.value) {
    if (!isPoolLoaded(dayKey)) continue
    const base = getBaseValues(dayKey)
    const values = config.value[dayKey]
    if (!values) continue
    for (const field of stageCodes) {
      const stage = String(values[field] ?? '').trim()
      if (stage && stage !== '-' && !base.has(stage)) found.add(stage)
    }
  }
  return [...found].sort()
})

const planIdentity = computed(() => panel.target.planId ?? panel.target.configUid)

watch(planIdentity, () => {
  customStages.value = ['', '', '', '']
  savedCustomStages.value = ['', '', '', '']
})

watch(
  [planIdentity, inferredCustomStages, rawPools],
  () => {
    const nextDraft: [string, string, string, string] = [...customStages.value]
    const nextSaved: [string, string, string, string] = [...savedCustomStages.value]
    const known = new Set([...nextDraft, ...nextSaved].map(item => item.trim()).filter(Boolean))
    let changed = false
    for (const stage of inferredCustomStages.value) {
      if (known.has(stage)) continue
      const emptyIndex = nextDraft.findIndex((item, idx) => !item.trim() && !nextSaved[idx].trim())
      if (emptyIndex === -1) break
      nextDraft[emptyIndex] = stage
      nextSaved[emptyIndex] = stage
      known.add(stage)
      changed = true
    }
    if (changed) {
      customStages.value = nextDraft
      savedCustomStages.value = nextSaved
    }
  },
  { immediate: true }
)

const customStageList = computed(() => [
  ...new Set([
    ...customStages.value.map(item => item.trim()).filter(Boolean),
    ...inferredCustomStages.value,
  ]),
])
const customStageSet = computed(() => new Set(customStageList.value))
const isCustomStage = (stage: string) =>
  Boolean(stage && stage !== '-' && customStageSet.value.has(stage))

function usedStagesInColumn(dayKey: string): Set<string> {
  const used = new Set<string>()
  const values = config.value[dayKey]
  if (!values) return used
  for (const field of stageCodes) {
    const stage = String(values[field] ?? '').trim()
    if (stage && stage !== '-') used.add(stage)
  }
  return used
}

function getStageOptions(dayKey: string, currentValue: string): StageSelectOption[] {
  const baseOptions: StageSelectOption[] = getOptions(dayKey).map(option => ({
    label: option.label,
    value: option.value || '-',
  }))
  const baseValues = new Set(baseOptions.map(option => option.value))

  for (const stageName of customStageList.value) {
    if (!baseValues.has(stageName)) {
      baseOptions.push({ label: stageName, value: stageName })
      baseValues.add(stageName)
    }
  }

  const used = usedStagesInColumn(dayKey)
  const options: StageSelectOption[] = baseOptions.map(option => {
    const taken = option.value !== '-' && option.value !== currentValue && used.has(option.value)
    return {
      ...option,
      disabled: taken,
      label: taken ? t('usedSuffix', { label: option.label }) : option.label,
    }
  })

  if (currentValue && !baseValues.has(currentValue)) {
    options.unshift({
      label: currentValue === '-' ? t('stageLabels.disabled') : currentValue,
      value: currentValue,
    })
  }
  return options
}

async function commitCustomStage(index: 0 | 1 | 2 | 3) {
  const next = customStages.value[index].trim()
  const prev = savedCustomStages.value[index].trim()
  customStages.value[index] = next
  if (next === prev) return
  if (!prev) {
    savedCustomStages.value[index] = next
    return
  }
  const replacement = next || '-'
  const edits: PluginPanelChange[] = []
  for (const [dayKey, values] of Object.entries(config.value)) {
    if (dayKey === 'info' || !values) continue
    for (const field of stageCodes) {
      if (String(values[field] ?? '') === prev) edits.push({ group: dayKey, field, value: replacement })
    }
  }
  if (await editFields(edits)) savedCustomStages.value[index] = next
}

const headerCellClass = (dayKey: string) => ({
  'is-today': mode.value === 'Weekly' && dayKey === todayWeekday.value,
})
const dataCellClass = (dayKey: string) => ({
  'is-today-col': mode.value === 'Weekly' && dayKey === todayWeekday.value,
})
</script>

<template>
  <div class="maa-plan-root">
    <a-alert v-if="error" type="error" show-icon closable :message="error" @close="error = ''" />

    <!-- 统一左轴骨架：三模式共用相同的表头/分组/6 行垂直坐标，切换时零跳动 -->
    <div class="maa-axis-shell" :class="{ 'is-scrollable': isScrollable }">
      <div class="maa-axis-scroll">
        <table class="maa-axis-table" :class="`mode-${mode}`">
          <thead>
            <tr class="maa-row-header">
              <th class="maa-spine-cell">{{ t('field') }}</th>
              <th
                v-for="dayKey in dayKeys"
                :key="dayKey"
                class="maa-day-head"
                :class="headerCellClass(dayKey)"
              >
                <span class="maa-day-head-text">
                  {{ columnTitle(dayKey) }}
                  <span v-if="mode === 'Weekly' && dayKey === todayWeekday" class="maa-today-dot">
                    · {{ t('today') }}
                  </span>
                </span>
              </th>
            </tr>
          </thead>

          <tbody>
            <!-- 分组 1：作战参数 -->
            <tr class="maa-row-group">
              <th class="maa-spine-cell maa-group-label">{{ t('battleParams') }}</th>
              <td :colspan="dayKeys.length" class="maa-group-rail">
                <span class="maa-group-hint">{{ t('battleParamsHint') }}</span>
              </td>
            </tr>

            <!-- 理智药 -->
            <tr class="maa-row-param">
              <th class="maa-spine-cell">{{ t('medicine_numb') }}</th>
              <td v-if="mode === 'ALL'" class="maa-wide-cell">
                <div class="maa-cell-fade maa-wide-inner">
                  <div class="maa-stepper">
                    <button
                      type="button"
                      class="maa-step-btn"
                      :disabled="disabled || allMedicine <= 0"
                      @click="stepAllMedicine(-1)"
                    >
                      −
                    </button>
                    <a-input-number
                      :value="allMedicine"
                      :min="0"
                      :max="9999"
                      :controls="false"
                      :bordered="false"
                      :disabled="disabled"
                      class="maa-step-input"
                      @update:value="onMedicineChange('all', $event)"
                    />
                    <button
                      type="button"
                      class="maa-step-btn"
                      :disabled="disabled || allMedicine >= 9999"
                      @click="stepAllMedicine(1)"
                    >
                      +
                    </button>
                  </div>
                  <span class="maa-inline-hint">{{ t('medicineZeroHint') }}</span>
                </div>
              </td>
              <template v-else>
                <td v-for="dayKey in dayKeys" :key="dayKey" class="maa-day-cell" :class="dataCellClass(dayKey)">
                  <a-input-number
                    :value="Number(cellValue(dayKey, 'medicine_numb'))"
                    size="small"
                    :min="0"
                    :max="9999"
                    :controls="false"
                    :bordered="false"
                    :disabled="disabled"
                    class="maa-plan-cell-input"
                    @update:value="onMedicineChange(dayKey, $event)"
                  />
                </td>
              </template>
            </tr>

            <!-- 代理倍率 -->
            <tr class="maa-row-param">
              <th class="maa-spine-cell">{{ t('series_numb') }}</th>
              <td v-if="mode === 'ALL'" class="maa-wide-cell">
                <div class="maa-cell-fade maa-wide-inner">
                  <div class="maa-series-pills">
                    <button
                      v-for="val in quickSeriesValues"
                      :key="val"
                      type="button"
                      class="maa-series-pill"
                      :class="{ active: allSeries === val }"
                      :disabled="disabled"
                      @click="onSelectChange('all', 'series_numb', val)"
                    >
                      {{ val === '0' ? t('seriesAuto') : val }}
                    </button>
                    <a-dropdown
                      v-if="extraSeriesValues.length"
                      :trigger="['click']"
                      :disabled="disabled"
                    >
                      <button
                        type="button"
                        class="maa-series-pill maa-series-more"
                        :class="{ active: isExtraSeriesActive }"
                        :disabled="disabled"
                      >
                        {{ isExtraSeriesActive ? allSeries : t('moreSeries') }}
                        <DownOutlined class="maa-more-icon" />
                      </button>
                      <template #overlay>
                        <a-menu
                          @click="
                            ({ key }: { key: string | number }) =>
                              onSelectChange('all', 'series_numb', key)
                          "
                        >
                          <a-menu-item v-for="val in extraSeriesValues" :key="val">
                            {{ val }}
                          </a-menu-item>
                        </a-menu>
                      </template>
                    </a-dropdown>
                    <button
                      type="button"
                      class="maa-series-pill"
                      :class="{ active: allSeries === '-1' }"
                      :disabled="disabled"
                      @click="onSelectChange('all', 'series_numb', '-1')"
                    >
                      {{ t('notSwitch') }}
                    </button>
                  </div>
                </div>
              </td>
              <template v-else>
                <td v-for="dayKey in dayKeys" :key="dayKey" class="maa-day-cell" :class="dataCellClass(dayKey)">
                  <a-select
                    :value="String(cellValue(dayKey, 'series_numb'))"
                    :options="seriesOpts"
                    :allow-clear="false"
                    :bordered="false"
                    :disabled="disabled"
                    size="small"
                    class="maa-plan-cell-input"
                    @update:value="onSelectChange(dayKey, 'series_numb', $event)"
                  />
                </td>
              </template>
            </tr>

            <!-- 分组 2：刷取顺序 -->
            <tr class="maa-row-group">
              <th class="maa-spine-cell maa-group-label">{{ t('stageOrder') }}</th>
              <td :colspan="dayKeys.length" class="maa-group-rail">
                <span class="maa-group-hint">{{ t('stageOrderHint') }}</span>
              </td>
            </tr>

            <!-- 主关卡 + 备选关卡 1~3 -->
            <tr
              v-for="(field, index) in stageCodes"
              :key="field"
              class="maa-row-stage"
              :class="{ 'is-primary-row': index === 0 }"
            >
              <th class="maa-spine-cell">
                <span class="maa-slot-spine">
                  <span class="maa-slot-num" :class="{ primary: index === 0 }">{{ index + 1 }}</span>
                  <span class="maa-slot-name">{{ t(field) }}</span>
                </span>
              </th>

              <td
                v-if="mode === 'ALL'"
                class="maa-wide-cell"
                :class="{
                  'is-primary-slot': index === 0,
                  'is-empty-slot': index > 0 && String(cellValue('all', field)) === '-',
                }"
              >
                <div class="maa-cell-fade maa-wide-inner maa-stage-wide">
                  <a-select
                    :value="String(cellValue('all', field))"
                    :allow-clear="false"
                    :bordered="false"
                    :disabled="disabled"
                    class="maa-stage-wide-select"
                    :class="{
                      'maa-plan-custom-selected': isCustomStage(String(cellValue('all', field))),
                      'maa-plan-disabled-selected': String(cellValue('all', field)) === '-',
                    }"
                    @update:value="onSelectChange('all', field, $event)"
                  >
                    <a-select-option
                      v-for="option in getStageOptions('all', String(cellValue('all', field)))"
                      :key="option.value"
                      :value="option.value"
                      :disabled="option.disabled"
                    >
                      <span
                        :style="
                          isCustomStage(option.value)
                            ? { color: 'var(--ant-color-primary)', fontWeight: '500' }
                            : undefined
                        "
                      >
                        {{ option.label }}
                      </span>
                    </a-select-option>
                  </a-select>
                </div>
              </td>

              <template v-else>
                <td v-for="dayKey in dayKeys" :key="dayKey" class="maa-day-cell" :class="dataCellClass(dayKey)">
                  <a-select
                    :value="String(cellValue(dayKey, field))"
                    :allow-clear="false"
                    :bordered="false"
                    :disabled="disabled"
                    size="small"
                    class="maa-plan-cell-input"
                    :class="{
                      'maa-plan-custom-selected': isCustomStage(String(cellValue(dayKey, field))),
                      'maa-plan-disabled-selected': String(cellValue(dayKey, field)) === '-',
                    }"
                    @update:value="onSelectChange(dayKey, field, $event)"
                  >
                    <a-select-option
                      v-for="option in getStageOptions(dayKey, String(cellValue(dayKey, field)))"
                      :key="option.value"
                      :value="option.value"
                      :disabled="option.disabled"
                    >
                      <span
                        :style="
                          isCustomStage(option.value)
                            ? { color: 'var(--ant-color-primary)', fontWeight: '500' }
                            : undefined
                        "
                      >
                        {{ option.label }}
                      </span>
                    </a-select-option>
                  </a-select>
                </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 底部自定义关卡轻量条：与上方固定行高配合，三模式切换时 Y 坐标完全锁定 -->
    <div class="maa-custom-bar">
      <a-tooltip :title="t('customStageTip')">
        <span class="maa-custom-title">
          {{ t('customStagesLabel') }}
          <QuestionCircleOutlined class="maa-plan-help-icon" />
        </span>
      </a-tooltip>
      <div class="maa-custom-inputs">
        <a-input
          v-for="(_, index) in customStages"
          :key="index"
          v-model:value="customStages[index]"
          :placeholder="t('customStagePlaceholder')"
          :maxlength="50"
          :disabled="disabled"
          allow-clear
          class="maa-custom-input"
          :class="{ filled: Boolean(customStages[index].trim()) }"
          @blur="commitCustomStage(index as 0 | 1 | 2 | 3)"
          @press-enter="commitCustomStage(index as 0 | 1 | 2 | 3)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.maa-plan-root {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.maa-axis-shell {
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 10px;
  background: var(--ant-color-bg-container);
  overflow: hidden;
}

.maa-axis-scroll {
  overflow-x: auto;
}

.maa-axis-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
}

.maa-axis-table.mode-Rotate {
  min-width: 100%;
}

.maa-axis-shell.is-scrollable .maa-axis-table {
  width: max-content;
  min-width: 100%;
}

/* 所有行高全部锁定，切模式时左轴与底部条 0px 位移 */
.maa-row-header th {
  height: 42px;
  background: var(--ant-color-fill-quaternary);
  border-bottom: 1px solid var(--ant-color-border-secondary);
  font-size: 12px;
  font-weight: 600;
  color: var(--ant-color-text-secondary);
}

.maa-row-group th,
.maa-row-group td {
  height: 28px;
  background: var(--ant-color-fill-quaternary);
  border-bottom: 1px solid var(--ant-color-border-secondary);
}

.maa-row-param th,
.maa-row-param td {
  height: 48px;
  border-bottom: 1px solid var(--ant-color-border-secondary);
}

.maa-row-stage th,
.maa-row-stage td {
  height: 50px;
  border-bottom: 1px solid var(--ant-color-border-secondary);
}

.maa-axis-table tbody tr:last-child th,
.maa-axis-table tbody tr:last-child td {
  border-bottom: none;
}

/* 固定左轴脊柱：永远钉在屏幕左侧同一位置 */
.maa-spine-cell {
  width: 148px;
  min-width: 148px;
  position: sticky;
  left: 0;
  z-index: 2;
  background: var(--ant-color-bg-container);
  border-right: 1px solid var(--ant-color-border-secondary);
  text-align: left;
  padding: 0 14px;
  font-size: 12px;
  font-weight: 500;
  color: var(--ant-color-text-secondary);
  white-space: nowrap;
}

.maa-group-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--ant-color-text);
  letter-spacing: 0.02em;
}

.maa-group-rail {
  padding: 0 14px;
  text-align: left;
}

.maa-group-hint {
  font-size: 11px;
  color: var(--ant-color-text-tertiary);
}

.maa-day-head {
  padding: 0 6px;
  text-align: center;
  border-right: 1px solid var(--ant-color-border-secondary);
  white-space: nowrap;
}

.maa-axis-table.mode-Rotate .maa-day-head,
.maa-axis-table.mode-Rotate .maa-day-cell {
  min-width: 112px;
}

.maa-day-head:last-child,
.maa-day-cell:last-child {
  border-right: none;
}

.maa-day-head.is-today {
  color: var(--ant-color-primary);
  background: color-mix(in srgb, var(--ant-color-primary) 7%, var(--ant-color-fill-quaternary));
  border-bottom-color: var(--ant-color-primary-border);
  box-shadow:
    inset 1px 0 0 var(--ant-color-primary-border),
    inset -1px 0 0 var(--ant-color-primary-border),
    inset 0 -2px 0 var(--ant-color-primary);
}

.maa-today-dot {
  font-weight: 600;
}

.maa-day-cell {
  padding: 0 4px;
  text-align: center;
  border-right: 1px solid var(--ant-color-border-secondary);
  transition: background-color 0.16s ease;
}

/* 明暗主题下都保留「今天」列清晰的横纵分格线 */
.maa-day-cell.is-today-col {
  background: color-mix(in srgb, var(--ant-color-primary) 5%, transparent);
  border-bottom-color: color-mix(
    in srgb,
    var(--ant-color-primary) 18%,
    var(--ant-color-border-secondary)
  );
  border-right-color: var(--ant-color-primary-border);
  box-shadow: inset 1px 0 0 var(--ant-color-primary-border);
}

.maa-wide-cell {
  padding: 0 16px;
  text-align: left;
}

.maa-wide-cell.is-primary-slot {
  background: transparent;
  border-bottom-color: color-mix(
    in srgb,
    var(--ant-color-primary) 18%,
    var(--ant-color-border-secondary)
  );
}

.maa-wide-cell.is-empty-slot {
  opacity: 0.72;
}

.maa-wide-inner {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.maa-stage-wide {
  justify-content: flex-start;
  flex-wrap: nowrap;
}

.maa-stage-wide-select {
  flex: 1;
  max-width: 420px;
}

.maa-stage-wide-select :deep(.ant-select-selector) {
  padding-inline: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  font-weight: 600;
}

.maa-slot-spine {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.maa-slot-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 17px;
  height: 17px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  background: var(--ant-color-fill-secondary);
  color: var(--ant-color-text-secondary);
}

.maa-slot-num.primary {
  background: var(--ant-color-primary);
  color: var(--ant-color-text-light-solid);
}

.maa-slot-name {
  color: var(--ant-color-text-secondary);
}

.maa-row-stage.is-primary-row .maa-slot-name {
  color: var(--ant-color-text);
  font-weight: 600;
}

.maa-cell-fade {
  animation: maa-fade-in 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes maa-fade-in {
  from {
    opacity: 0;
    transform: translateX(4px);
  }
  to {
    opacity: 1;
    transform: translateX(0);
  }
}

.maa-inline-hint {
  font-size: 12px;
  color: var(--ant-color-text-tertiary);
}

.maa-stepper {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--ant-color-border);
  border-radius: 7px;
  background: var(--ant-color-bg-container);
  overflow: hidden;
}

.maa-step-btn {
  width: 28px;
  height: 28px;
  border: none;
  background: transparent;
  color: var(--ant-color-text-secondary);
  font-size: 14px;
  cursor: pointer;
}

.maa-step-btn:hover:not(:disabled) {
  background: var(--ant-color-fill-tertiary);
  color: var(--ant-color-text);
}

.maa-step-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.maa-step-input {
  width: 52px;
  border-left: 1px solid var(--ant-color-border-secondary) !important;
  border-right: 1px solid var(--ant-color-border-secondary) !important;
  border-radius: 0 !important;
}

.maa-step-input :deep(.ant-input-number-input) {
  text-align: center;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  height: 28px;
  padding: 0 4px;
}

.maa-series-pills {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  padding: 2px;
  border-radius: 7px;
  border: 1px solid var(--ant-color-border-secondary);
  background: var(--ant-color-fill-quaternary);
}

.maa-series-pill {
  padding: 4px 10px;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: var(--ant-color-text-secondary);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
  white-space: nowrap;
}

.maa-series-pill:hover:not(:disabled) {
  color: var(--ant-color-text);
  background: var(--ant-color-fill-tertiary);
}

.maa-series-pill.active {
  background: var(--ant-color-primary-bg);
  color: var(--ant-color-primary);
  font-weight: 600;
}

.maa-series-pill:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.maa-series-more {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.maa-more-icon {
  font-size: 10px;
}

.maa-plan-cell-input {
  width: 100%;
  min-width: 78px;
}

.maa-plan-cell-input.ant-input-number {
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
}

.maa-plan-cell-input :deep(.ant-input-number-input),
.maa-plan-cell-input :deep(.ant-select-selection-item),
.maa-plan-cell-input :deep(.ant-select-selection-placeholder) {
  text-align: center;
  width: 100%;
  margin-inline-start: 0 !important;
}

.maa-plan-cell-input :deep(.ant-input-number-handler-wrap) {
  display: none;
}

.maa-plan-cell-input :deep(.ant-select-selector) {
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
}

.maa-plan-custom-selected :deep(.ant-select-selection-item) {
  color: var(--ant-color-primary) !important;
  font-weight: 500;
}

.maa-plan-disabled-selected :deep(.ant-select-selection-item) {
  color: var(--ant-color-text-tertiary) !important;
}

.maa-custom-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 12px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--ant-color-fill-quaternary);
  border: 1px solid var(--ant-color-border-secondary);
}

.maa-custom-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--ant-color-text-secondary);
  white-space: nowrap;
}

.maa-plan-help-icon {
  color: var(--ant-color-text-tertiary);
  cursor: help;
}

.maa-custom-inputs {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  flex: 1;
  min-width: 240px;
}

.maa-custom-input.filled :deep(.ant-input) {
  color: var(--ant-color-primary);
  font-weight: 500;
}

@media (max-width: 768px) {
  .maa-custom-inputs {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

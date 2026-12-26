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

interface PlanTableRow {
  key: string
  taskName: string
}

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

// 模式和轮换天数由宿主计划卡片顶部与轮换条编辑，面板只展示对应生效列。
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

const requiredPools = computed(() => [...new Set(dayKeys.value.map(stagePoolKeyOf))])
const { rawPools, isPoolLoaded, getOptions, getBaseValues } = useStageOptionsByPool(
  panel,
  () => requiredPools.value,
  () => 'Official',
  report
)

const columnTitle = (key: string) =>
  weekdays.includes(key) ? labelWeekday(key, locale.value, 'short') : t('day', { day: key.slice(3) })

const columns = computed(() => [
  {
    title: t('field'),
    dataIndex: 'taskName',
    key: 'taskName',
    width: 112,
    fixed: 'left' as const,
    align: 'center' as const,
  },
  ...dayKeys.value.map(key => ({
    title: columnTitle(key),
    dataIndex: key,
    key,
    width: mode.value === 'Weekly' ? undefined : 120,
    align: 'center' as const,
    className: mode.value === 'Weekly' && key === todayWeekday.value ? 'maa-plan-col-today' : '',
  })),
])

const rowDefs = computed<PlanTableRow[]>(() => [
  { key: 'medicine_numb', taskName: t('medicine_numb') },
  { key: 'series_numb', taskName: t('series_numb') },
  ...stageCodes.map(key => ({ key, taskName: t(key) })),
])

const rows = computed(() =>
  rowDefs.value.map(row => ({
    ...row,
    ...Object.fromEntries(dayKeys.value.map(day => [day, cellValue(day, row.key)])),
  }))
)

const maxSeries = maxSeriesForServer('Official')
const seriesOpts = computed(() => seriesOptions(maxSeries, t('seriesAuto'), t('notSwitch')))
const quickSeriesValues = ['0', '1', '2', '4', '6', '10'].filter(
  value => value === '0' || Number(value) <= maxSeries
)
const extraSeriesValues = Array.from({ length: maxSeries }, (_, index) => String(index + 1)).filter(
  value => !quickSeriesValues.includes(value)
)

const columnKeyOf = (key: unknown) => String(key ?? '')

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
const isCustomStage = (stage: string) => Boolean(stage && stage !== '-' && customStageSet.value.has(stage))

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
</script>

<template>
  <div class="maa-plan-root">
    <a-alert v-if="error" type="error" show-icon closable :message="error" @close="error = ''" />

    <!-- 全局模式：按「作战参数」与「刷取顺序」语义分区 -->
    <template v-if="mode === 'ALL'">
      <section class="maa-sub-panel">
        <div class="maa-sub-header">
          <span class="maa-sub-title">{{ t('battleParams') }}</span>
          <span class="maa-sub-hint">{{ t('battleParamsHint') }}</span>
        </div>
        <div class="maa-params-row">
          <div class="maa-param-item">
            <span class="maa-param-label">{{ t('medicine_numb') }}</span>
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
            <span class="maa-sub-hint">{{ t('medicineZeroHint') }}</span>
          </div>

          <span class="maa-param-sep" />

          <div class="maa-param-item">
            <span class="maa-param-label">{{ t('series_numb') }}</span>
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
              <a-dropdown v-if="extraSeriesValues.length" :trigger="['click']" :disabled="disabled">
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
                  <a-menu @click="({ key }: { key: string | number }) => onSelectChange('all', 'series_numb', key)">
                    <a-menu-item v-for="val in extraSeriesValues" :key="val">{{ val }}</a-menu-item>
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
        </div>
      </section>

      <section class="maa-sub-panel">
        <div class="maa-sub-header">
          <span class="maa-sub-title">{{ t('stageOrder') }}</span>
          <span class="maa-sub-hint">{{ t('stageOrderHint') }}</span>
        </div>
        <div class="maa-stage-chain">
          <template v-for="(field, index) in stageCodes" :key="field">
            <span v-if="index > 0" class="maa-chain-arrow">→</span>
            <div
              class="maa-stage-slot"
              :class="{
                primary: index === 0,
                empty: index > 0 && String(cellValue('all', field)) === '-',
              }"
            >
              <div class="maa-slot-head">
                <span class="maa-slot-badge">
                  <span class="maa-slot-num">{{ index + 1 }}</span>
                  {{ t(field) }}
                </span>
                <span class="maa-slot-meta">
                  {{
                    index === 0
                      ? t('priorityFirst')
                      : String(cellValue('all', field)) === '-'
                        ? t('priorityOptional')
                        : t('priorityFallback')
                  }}
                </span>
              </div>
              <a-select
                :value="String(cellValue('all', field))"
                :allow-clear="false"
                :bordered="false"
                :disabled="disabled"
                class="maa-slot-select"
                :class="{ 'maa-plan-custom-selected': isCustomStage(String(cellValue('all', field))) }"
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
          </template>
        </div>
      </section>
    </template>

    <!-- 周计划（7 列） / 多天轮换（N 列）：零禁用废列 -->
    <a-table
      v-else
      :key="`maa-plan-table-${mode}-${dayKeys.length}`"
      :columns="columns"
      :data-source="rows"
      :pagination="false"
      :bordered="true"
      :scroll="mode === 'Rotate' && dayKeys.length > 7 ? { x: 'max-content' } : undefined"
      size="middle"
      class="maa-plan-table"
    >
      <template #headerCell="{ column }">
        <template v-if="mode === 'Weekly' && column.key === todayWeekday">
          <span class="maa-today-header">{{ column.title }} · {{ t('today') }}</span>
        </template>
        <template v-else>{{ column.title }}</template>
      </template>

      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'taskName'">
          <span class="maa-row-label">{{ record.taskName }}</span>
        </template>

        <template v-else-if="record.key === 'medicine_numb'">
          <a-input-number
            :value="Number(cellValue(columnKeyOf(column.key), record.key))"
            size="small"
            :min="0"
            :max="9999"
            :controls="false"
            :bordered="false"
            :disabled="disabled"
            class="maa-plan-table-cell-input"
            @update:value="onMedicineChange(columnKeyOf(column.key), $event)"
          />
        </template>

        <template v-else-if="record.key === 'series_numb'">
          <a-select
            :value="String(cellValue(columnKeyOf(column.key), record.key))"
            :options="seriesOpts"
            :allow-clear="false"
            :bordered="false"
            :disabled="disabled"
            size="small"
            class="maa-plan-table-cell-input"
            @update:value="onSelectChange(columnKeyOf(column.key), record.key, $event)"
          />
        </template>

        <template v-else>
          <a-select
            :value="String(cellValue(columnKeyOf(column.key), record.key))"
            :allow-clear="false"
            :bordered="false"
            :disabled="disabled"
            size="small"
            class="maa-plan-table-cell-input"
            :class="{
              'maa-plan-custom-selected': isCustomStage(
                String(cellValue(columnKeyOf(column.key), record.key))
              ),
              'maa-plan-disabled-selected':
                String(cellValue(columnKeyOf(column.key), record.key)) === '-',
            }"
            @update:value="onSelectChange(columnKeyOf(column.key), record.key, $event)"
          >
            <a-select-option
              v-for="option in getStageOptions(
                columnKeyOf(column.key),
                String(cellValue(columnKeyOf(column.key), record.key))
              )"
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
        </template>
      </template>
    </a-table>

    <!-- 底部自定义关卡轻量条 -->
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
  gap: 14px;
}

.maa-sub-panel {
  background: var(--ant-color-fill-quaternary);
  border: 1px solid var(--ant-color-border-secondary);
  border-radius: 10px;
  padding: 14px 18px;
}

.maa-sub-header {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}

.maa-sub-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ant-color-text);
}

.maa-sub-hint {
  font-size: 11px;
  color: var(--ant-color-text-tertiary);
}

.maa-params-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 18px 24px;
}

.maa-param-item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.maa-param-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--ant-color-text-secondary);
  white-space: nowrap;
}

.maa-param-sep {
  width: 1px;
  height: 22px;
  background: var(--ant-color-border-secondary);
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
  background: var(--ant-color-bg-container);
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

.maa-stage-chain {
  display: grid;
  grid-template-columns:
    minmax(200px, 1.4fr) 16px minmax(140px, 1fr) 16px minmax(140px, 1fr) 16px minmax(140px, 1fr);
  align-items: stretch;
  gap: 6px;
}

.maa-chain-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ant-color-text-tertiary);
  font-size: 13px;
}

.maa-stage-slot {
  background: var(--ant-color-bg-container);
  border: 1px solid var(--ant-color-border);
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.maa-stage-slot.primary {
  border-color: var(--ant-color-primary-border);
  background: linear-gradient(180deg, var(--ant-color-primary-bg) 0%, var(--ant-color-bg-container) 100%);
}

.maa-stage-slot.empty {
  background: transparent;
  border-style: dashed;
  border-color: var(--ant-color-border-secondary);
}

.maa-slot-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 11px;
}

.maa-slot-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-weight: 600;
  color: var(--ant-color-text-secondary);
  white-space: nowrap;
}

.maa-stage-slot.primary .maa-slot-badge {
  color: var(--ant-color-primary);
}

.maa-slot-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border-radius: 4px;
  font-size: 10px;
  background: var(--ant-color-fill-secondary);
  color: var(--ant-color-text-secondary);
}

.maa-stage-slot.primary .maa-slot-num {
  background: var(--ant-color-primary);
  color: var(--ant-color-text-light-solid);
}

.maa-slot-meta {
  color: var(--ant-color-text-tertiary);
  white-space: nowrap;
}

.maa-slot-select {
  width: 100%;
}

.maa-slot-select :deep(.ant-select-selector) {
  padding-inline: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  font-weight: 600;
}

.maa-stage-slot.empty .maa-slot-select :deep(.ant-select-selection-item) {
  font-weight: 400;
  color: var(--ant-color-text-tertiary);
}

.maa-plan-table :deep(.ant-table-tbody > tr > td) {
  text-align: center;
}

.maa-plan-table :deep(.maa-plan-col-today) {
  background: var(--ant-color-primary-bg) !important;
}

.maa-today-header {
  color: var(--ant-color-primary);
  font-weight: 600;
}

.maa-row-label {
  font-weight: 500;
  color: var(--ant-color-text-secondary);
}

.maa-plan-table-cell-input {
  width: 100%;
  min-width: 88px;
}

.maa-plan-table-cell-input.ant-input-number {
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
}

.maa-plan-table-cell-input :deep(.ant-input-number-input),
.maa-plan-table-cell-input :deep(.ant-select-selection-item),
.maa-plan-table-cell-input :deep(.ant-select-selection-placeholder) {
  text-align: center;
  width: 100%;
  margin-inline-start: 0 !important;
}

.maa-plan-table-cell-input :deep(.ant-input-number-handler-wrap) {
  display: none;
}

.maa-plan-table-cell-input :deep(.ant-select-selector) {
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

@media (max-width: 960px) {
  .maa-stage-chain {
    grid-template-columns: 1fr;
  }

  .maa-chain-arrow {
    display: none;
  }

  .maa-param-sep {
    display: none;
  }

  .maa-custom-inputs {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

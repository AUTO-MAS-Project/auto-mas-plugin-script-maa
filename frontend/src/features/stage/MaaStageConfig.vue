<template>
  <div>
    <a-row :gutter="16">
      <a-col :xs="24" :md="12">
        <a-form-item name="mode">
          <template #label>
            <FieldLabelWithHint
              :text="t('core.edit.stageConfigMode')"
              :hint="t('core.edit.stageConfigModeHint')"
            />
          </template>
          <a-select
            v-model:value="formData.stage.stage_mode"
            :options="stageModeOptions"
            :disabled="loading"
            @change="emitSave('stage.stage_mode', formData.stage.stage_mode)"
          />
        </a-form-item>
      </a-col>
      <a-col v-if="isPlanMode" :xs="24" :md="12" class="plans-link-col">
        <a-button type="link" class="plans-button" @click="handleGoToPlans">
          <template #icon>
            <CalendarOutlined />
          </template>
          {{ t('core.edit.goPlan') }}
        </a-button>
      </a-col>
    </a-row>
    <a-alert
      v-if="isPlanMode && planStatus !== 'ready'"
      :type="planStatus === 'error' ? 'error' : 'info'"
      :message="
        t(planStatus === 'error' ? 'core.edit.couldNotLoadPlan' : 'core.edit.loadingConfiguration')
      "
      show-icon
    />
    <a-row v-if="!isPlanMode || planStatus === 'ready'" :gutter="16">
      <a-col :xs="24" :md="12" :xl="6">
        <a-form-item name="medicineNumb">
          <template #label>
            <FieldLabelWithHint :text="t('core.edit.medicineNumb')" />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">{{ displayMedicineNumb }}</div>
            <a-tooltip>
              <template #title>
                <!-- eslint-disable vue/no-v-html -- formatTooltip escapes all HTML before converting newlines to br tags. -->
                <div class="plan-tooltip" v-html="formatTooltip(medicineNumbTooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示输入框 -->
          <a-input-number
            v-else
            :value="displayMedicineNumb"
            :min="0"
            :max="9999"
            placeholder="0"
            :disabled="loading"
            style="width: 100%"
            @update:value="$emit('update-medicine-numb', $event)"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12" :xl="6">
        <a-form-item
          name="seriesNumb"
          :validate-status="seriesOutOfRange ? 'error' : undefined"
          :help="seriesOutOfRange ? t('core.edit.seriesLimitError', { max: maxSeries }) : undefined"
        >
          <template #label>
            <FieldLabelWithHint
              :text="t('core.edit.seriesNumb')"
              :hint="t('core.edit.seriesNumbHint')"
            />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">
              {{
                displaySeriesNumb === '0'
                  ? t('core.edit.seriesAuto')
                  : displaySeriesNumb === '-1'
                    ? t('core.edit.doNotSwitch')
                    : displaySeriesNumb
              }}
            </div>
            <a-tooltip>
              <template #title>
                <div class="plan-tooltip" v-html="formatTooltip(seriesNumbTooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示选择框 -->
          <a-select
            v-else
            :value="displaySeriesNumb"
            :options="
              seriesOptions(maxSeries, t('core.edit.seriesAuto'), t('core.edit.doNotSwitch'))
            "
            :disabled="loading"
            @update:value="$emit('update-series-numb', $event)"
          />
        </a-form-item>
      </a-col>

      <a-col :xs="24" :xl="12">
        <a-form-item name="mode">
          <template #label>
            <FieldLabelWithHint :text="t('core.edit.stageSelection')" />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">
              {{ stageValueLabel(displayStage, t) }}
            </div>
            <a-tooltip>
              <template #title>
                <div class="plan-tooltip" v-html="formatTooltip(stageTooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示选择框 -->
          <StageSelector
            v-else
            :value="displayStage"
            :options="stageOptions"
            :loading="loading"
            :placeholder="t('core.edit.pickTypeCustomStage')"
            @update:value="$emit('update-stage', $event)"
            @add-custom-stage="handleAddCustomStage"
          />
        </a-form-item>
      </a-col>
    </a-row>
    <a-row v-if="!isPlanMode || planStatus === 'ready'" :gutter="16">
      <a-col :xs="24" :md="12" :xl="6">
        <a-form-item name="mode">
          <template #label>
            <FieldLabelWithHint
              :text="t('core.edit.alternateStage', { n: 1 })"
              :hint="t('core.edit.alternateStageHint')"
            />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">
              {{ stageValueLabel(displayStage1, t) }}
            </div>
            <a-tooltip>
              <template #title>
                <div class="plan-tooltip" v-html="formatTooltip(stage1Tooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示选择框 -->
          <StageSelector
            v-else
            :value="displayStage1"
            :options="stageOptions"
            :loading="loading"
            :placeholder="t('core.edit.pickTypeCustomStage')"
            @update:value="$emit('update-stage1', $event)"
            @add-custom-stage="handleAddCustomStage1"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12" :xl="6">
        <a-form-item name="mode">
          <template #label>
            <FieldLabelWithHint
              :text="t('core.edit.alternateStage', { n: 2 })"
              :hint="t('core.edit.alternateStageHint')"
            />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">
              {{ stageValueLabel(displayStage2, t) }}
            </div>
            <a-tooltip>
              <template #title>
                <div class="plan-tooltip" v-html="formatTooltip(stage2Tooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示选择框 -->
          <StageSelector
            v-else
            :value="displayStage2"
            :options="stageOptions"
            :loading="loading"
            :placeholder="t('core.edit.pickTypeCustomStage')"
            @update:value="$emit('update-stage2', $event)"
            @add-custom-stage="handleAddCustomStage2"
          />
        </a-form-item>
      </a-col>
      <a-col :xs="24" :md="12" :xl="6">
        <a-form-item name="mode">
          <template #label>
            <FieldLabelWithHint
              :text="t('core.edit.alternateStage', { n: 3 })"
              :hint="t('core.edit.alternateStageHint')"
            />
          </template>
          <!-- 计划模式：显示只读文本 -->
          <div v-if="isPlanMode" class="plan-mode-display">
            <div class="plan-value">
              {{ stageValueLabel(displayStage3, t) }}
            </div>
            <a-tooltip>
              <template #title>
                <div class="plan-tooltip" v-html="formatTooltip(stage3Tooltip)"></div>
              </template>
              <div class="plan-source">{{ t('core.edit.fromPlan') }}</div>
            </a-tooltip>
          </div>
          <!-- 固定模式：显示选择框 -->
          <StageSelector
            v-else
            :value="displayStage3"
            :options="stageOptions"
            :loading="loading"
            :placeholder="t('core.edit.pickTypeCustomStage')"
            @update:value="$emit('update-stage3', $event)"
            @add-custom-stage="handleAddCustomStage3"
          />
        </a-form-item>
      </a-col>
    </a-row>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from '../../shared/i18n'
import { CalendarOutlined } from '@ant-design/icons-vue'
import { FieldLabelWithHint } from '@auto-mas/ui'
import StageSelector from './StageSelector.vue'
import { seriesOptions, stageValueLabel } from './stage'

const { t } = useI18n()

const formData = defineModel<any>('formData', { required: true })
const props = defineProps<{
  loading: boolean
  stageModeOptions: any[]
  stageOptions: any[]
  isPlanMode: boolean
  planStatus: 'idle' | 'loading' | 'ready' | 'error'
  displayMedicineNumb: number
  displaySeriesNumb: string
  maxSeries: number
  displayStage: string
  displayStage1: string
  displayStage2: string
  displayStage3: string
  medicineNumbTooltip: string
  seriesNumbTooltip: string
  stageTooltip: string
  stage1Tooltip: string
  stage2Tooltip: string
  stage3Tooltip: string
}>()

const seriesOutOfRange = computed(() => Number(props.displaySeriesNumb) > props.maxSeries)

const emit = defineEmits<{
  'update-medicine-numb': [value: number]
  'update-series-numb': [value: string]
  'update-stage': [value: string]
  'update-stage1': [value: string]
  'update-stage2': [value: string]
  'update-stage3': [value: string]
  'handle-add-custom-stage': [stageName: string]
  'handle-add-custom-stage1': [stageName: string]
  'handle-add-custom-stage2': [stageName: string]
  'handle-add-custom-stage3': [stageName: string]
  save: [key: string, value: any]
}>()

const emitSave = (key: string, value: any) => {
  emit('save', key, value)
}

// 事件处理函数
const handleAddCustomStage = (stageName: string) => emit('handle-add-custom-stage', stageName)
const handleAddCustomStage1 = (stageName: string) => emit('handle-add-custom-stage1', stageName)
const handleAddCustomStage2 = (stageName: string) => emit('handle-add-custom-stage2', stageName)
const handleAddCustomStage3 = (stageName: string) => emit('handle-add-custom-stage3', stageName)

// 跳转到计划表
const handleGoToPlans = () => {
  const planId =
    props.isPlanMode &&
    formData.value?.stage?.stage_mode &&
    formData.value.stage.stage_mode !== 'Fixed'
      ? formData.value.stage.stage_mode
      : undefined
  const query = planId
    ? `?from=stage-config&planId=${encodeURIComponent(planId)}`
    : '?from=stage-config'
  window.location.hash = `#/plans${query}`
}

// 格式化 tooltip
const escapeHtml = (text: string) =>
  text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

const formatTooltip = (text: string) => (text ? escapeHtml(text).replace(/\n/g, '<br/>') : '')
</script>

<style scoped>
.plans-link-col {
  display: flex;
  align-items: flex-end;
  padding-bottom: 24px;
}

.plans-button {
  font-size: 14px;
  color: var(--ant-color-primary);
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 4px;
}

.plan-mode-display {
  min-height: 40px;
  padding: 8px 12px;
  border: 1px solid var(--ant-color-border);
  border-radius: 6px;
  background: var(--ant-color-bg-container);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.plan-value {
  font-size: 14px;
  color: var(--ant-color-text);
  font-weight: 500;
  flex: 1;
}

.plan-source {
  font-size: 12px;
  color: var(--ant-color-primary);
  font-weight: 500;
  padding: 2px 8px;
  background: var(--ant-color-primary-bg);
  border-radius: 12px;
  border: 1px solid var(--ant-color-primary);
}

.plan-tooltip {
  white-space: normal;
  line-height: 1.5;
  max-width: 320px;
  font-size: 12px;
}

:deep(.ant-form-item) {
  margin-bottom: 12px;
}
</style>

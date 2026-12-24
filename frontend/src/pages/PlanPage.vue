<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { planEditorKey } from '../features/stage/planEditorKey'
import { SwapOutlined } from '@ant-design/icons-vue'
import { SectionCard } from '@auto-mas/ui'
import StageFields from '../features/stage/StageFields.vue'
import { usePanel, type PluginPanelChange, type PluginPanelContext } from '@auto-mas/host'
import {
  labelWeekday,
  maxSeriesForServer,
  stageCodes,
  useStageOptions,
  weekdays,
} from '../features/stage/stage'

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

async function editFields(batch: PluginPanelChange[]) {
  const edited = batch.filter(({ group, field, value }) => config.value[group]?.[field] !== value)
  if (!edited.length) return
  error.value = ''
  try {
    const result = await panel.saveConfig(edited, panel.editPhase)
    if (!result.ok) throw new Error(result.message || panel.t('panel.editor.saveFailed'))
  } catch (cause) {
    report(cause)
  }
}

// 模式和轮换天数由宿主计划表头编辑，面板只根据宿主值切换关卡分组。
const info = computed(() => config.value.info ?? {})
const groups = computed(() => {
  if (info.value.mode === 'Weekly') return weekdays
  if (info.value.mode === 'Rotate') {
    return Array.from(
      { length: Number(info.value.rotate_days || 1) },
      (_, index) => `day${index + 1}`
    )
  }
  return ['all']
})
const group = ref('all')
const customStage = ref('')
const replacementStage = ref('')

watchEffect(() => {
  if (!groups.value.includes(group.value)) group.value = groups.value[0]
})

const options = useStageOptions(
  panel,
  () =>
    weekdays.includes(group.value) ? group.value[0].toUpperCase() + group.value.slice(1) : 'ALL',
  () => 'Official',
  report
)

const groupLabel = (value: string) => {
  if (value === 'all') return t('ALL')
  if (weekdays.includes(value)) return labelWeekday(value, locale.value)
  return t('day', { day: value.slice(3) })
}

function renameStage() {
  const oldStage = customStage.value.trim()
  if (!oldStage) return
  const nextStage = replacementStage.value.trim() || '-'
  const edits = Object.entries(config.value).flatMap(([day, values]) =>
    stageCodes
      .filter(field => values[field] === oldStage)
      .map(field => ({ group: day, field, value: nextStage }))
  )
  void editFields(edits)
  customStage.value = ''
  replacementStage.value = ''
}
</script>

<template>
  <a-form layout="vertical" class="maa-panel">
    <a-alert v-if="error" type="error" show-icon closable :message="error" @close="error = ''" />

    <SectionCard variant="plain" :title="t('plan')">
      <div class="maa-stack">
        <a-tabs v-if="groups.length > 1" v-model:activeKey="group" size="small">
          <a-tab-pane v-for="day in groups" :key="day" :tab="groupLabel(day)" />
        </a-tabs>

        <StageFields
          v-if="config[group]"
          :values="config[group]"
          :draft="!!panel.editPhase"
          :options="options"
          :max-series="maxSeriesForServer('Official')"
          :readonly="disabled"
          :t="t"
          @change="(field, value) => editFields([{ group, field, value }])"
        />

        <a-collapse class="maa-collapse">
          <a-collapse-panel key="replace" :header="t('replaceStage')">
            <a-row :gutter="[12, 12]" align="middle">
              <a-col :xs="24" :sm="9">
                <a-input
                  v-model:value="customStage"
                  size="large"
                  :placeholder="t('fromStage')"
                  :disabled="disabled"
                />
              </a-col>
              <a-col :xs="24" :sm="9">
                <a-input
                  v-model:value="replacementStage"
                  size="large"
                  :placeholder="t('toStage')"
                  :disabled="disabled"
                />
              </a-col>
              <a-col :xs="24" :sm="6">
                <a-button
                  type="primary"
                  size="large"
                  block
                  :disabled="disabled || !customStage.trim()"
                  @click="renameStage"
                >
                  <template #icon><SwapOutlined /></template>
                  {{ t('apply') }}
                </a-button>
              </a-col>
            </a-row>
          </a-collapse-panel>
        </a-collapse>
      </div>
    </SectionCard>
  </a-form>
</template>

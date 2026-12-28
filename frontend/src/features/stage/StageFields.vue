<script setup lang="ts">
import { computed } from 'vue'
import type { PluginPanelFields as Fields, PluginPanelValue as Value } from '@auto-mas/host'
import type { SelectOption as Option } from '../../shared/types'
import FieldInput from './FieldInput.vue'
import { seriesOptions, stageCodes } from './stage'

const props = defineProps<{
  values: Fields
  draft: boolean
  options: Option[]
  readonly?: boolean
  maxSeries: number
  t: (key: string) => string
}>()
defineEmits<{ change: [field: string, value: Value] }>()

const series = computed(() =>
  seriesOptions(props.maxSeries, props.t('seriesAuto'), props.t('notSwitch'))
)
</script>

<template>
  <a-row :gutter="[16, 0]">
    <a-col :xs="24" :sm="12" :lg="8">
      <FieldInput
        :label="t('medicine_numb')"
        :value="values.medicine_numb"
        :min="0"
        :max="9999"
        :readonly="readonly"
        @change="$emit('change', 'medicine_numb', $event)"
      />
    </a-col>
    <a-col :xs="24" :sm="12" :lg="8">
      <FieldInput
        :label="t('series_numb')"
        :value="values.series_numb"
        :options="series"
        :readonly="readonly"
        @change="$emit('change', 'series_numb', $event)"
      />
    </a-col>
    <a-col v-for="field in stageCodes" :key="field" :xs="24" :sm="12" :lg="8">
      <FieldInput
        :label="t(field)"
        :value="values[field]"
        :autocomplete-options="options"
        :draft="draft"
        :readonly="readonly"
        @change="$emit('change', field, String($event).trim() || '-')"
      />
    </a-col>
  </a-row>
</template>

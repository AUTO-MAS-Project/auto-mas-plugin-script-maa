<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { SwitchTile } from '@auto-mas/ui'
import type { PluginPanelValue as Value } from '@auto-mas/host'
import type { SelectOption as Option } from '../../shared/types'

const props = defineProps<{
  label: string
  value: Value
  options?: Option[]
  autocompleteOptions?: Option[]
  draft?: boolean
  min?: number
  max?: number
  readonly?: boolean
  nullable?: boolean
}>()
const emit = defineEmits<{ change: [value: Value] }>()

const textDraft = ref(String(props.value ?? ''))
watch(
  () => props.value,
  next => {
    // 清空关卡时草稿用 '-' 表示空值，允许用户接着输入关卡号。
    if (props.draft && next === '-' && !textDraft.value.trim()) return
    textDraft.value = String(next ?? '')
  }
)

const mergedOptions = computed(() => {
  if (!props.options) return []
  const current = String(props.value ?? '')
  if (props.options.some(option => option.value === current)) return props.options
  return [{ value: current, label: current }, ...props.options]
})

function onNumberChange(next: string | number | null) {
  if (next === null || next === '') {
    if (props.nullable) emit('change', null)
    else if (props.min !== undefined) emit('change', props.min)
    return
  }
  const num = Number(next)
  if (!Number.isFinite(num)) return
  if (props.min !== undefined && num < props.min) return
  if (props.max !== undefined && num > props.max) return
  emit('change', num)
}

function updateStage(value: string) {
  textDraft.value = value
  if (props.draft) emit('change', value)
}

function commitText() {
  if (textDraft.value !== String(props.value ?? '')) {
    emit('change', textDraft.value)
  }
}

function filterAutocomplete(input: string, option?: { value?: string; label?: string }) {
  const query = input.trim().toLowerCase()
  if (!query) return true
  return (
    String(option?.value ?? '')
      .toLowerCase()
      .includes(query) ||
    String(option?.label ?? '')
      .toLowerCase()
      .includes(query)
  )
}
</script>

<template>
  <SwitchTile
    v-if="typeof value === 'boolean'"
    :title="label"
    :checked="value"
    :disabled="readonly"
    @update:checked="(checked: boolean) => emit('change', checked)"
  />
  <a-form-item v-else :label="label">
    <a-select
      v-if="options"
      size="large"
      :value="String(value ?? '')"
      :options="mergedOptions"
      :disabled="readonly"
      @change="(val: unknown) => emit('change', String(val ?? ''))"
    />
    <a-input-number
      v-else-if="min !== undefined"
      size="large"
      class="maa-number-full"
      :value="typeof value === 'number' ? value : null"
      :min="min"
      :max="max"
      :disabled="readonly"
      @change="onNumberChange"
    />
    <a-auto-complete
      v-else-if="autocompleteOptions"
      :value="textDraft"
      size="large"
      :options="autocompleteOptions"
      @update:value="updateStage"
      :disabled="readonly"
      :filter-option="filterAutocomplete"
      @select="(val: unknown) => !draft && emit('change', String(val ?? ''))"
      @blur="!draft && commitText()"
    />
    <a-input
      v-else
      v-model:value="textDraft"
      size="large"
      :disabled="readonly"
      @blur="commitText"
      @press-enter="commitText"
    />
  </a-form-item>
</template>

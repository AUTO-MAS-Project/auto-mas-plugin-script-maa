import { computed, reactive, ref, watch } from 'vue'
import type { PluginPanelChange, PluginPanelContext, PluginPanelValue } from '@auto-mas/host'
import { getDefaultMAAUserData } from './userDefaults'

// The editor still edits task.cultivate_targets, but displays the execution
// result only when it belongs to the exact currently selected plan and account.
function effectiveCultivateTargets(info: any, task: any, data: any): string {
  const result = data?.cultivate_target_result
  if (
    typeof result?.remaining === 'string' &&
    result.source === task.cultivate_targets &&
    result.revision === task.cultivate_target_revision &&
    result.server === info.server &&
    result.player === info.id &&
    result.account === task.cultivate_skland_account &&
    result.role === task.cultivate_skland_uid
  ) {
    return result.remaining
  }
  return task.cultivate_targets
}

export function useMaaUserForm(panel: PluginPanelContext) {
  const pending = ref(0)
  const loading = computed(() => panel.locked.value || panel.busy.value || pending.value > 0)
  const scriptId = computed(() => panel.target.scriptId ?? '')
  const userId = computed(() => panel.target.userId ?? '')

  const defaults = getDefaultMAAUserData()
  const formData = reactive<any>({
    userName: '',
    userId: '',
    info: { ...defaults.info },
    task: { ...defaults.task },
    stage: { ...defaults.stage },
    notify: { ...defaults.notify },
    data: { ...defaults.data },
  })

  watch(
    [panel.values, panel.configRevision],
    ([latest]) => {
      const info = { ...defaults.info, ...(latest.info ?? {}) }
      const task = { ...defaults.task, ...(latest.task ?? {}) }
      const stage = { ...defaults.stage, ...(latest.stage ?? {}) }
      const notify = { ...defaults.notify, ...(latest.notify ?? {}) }
      const data = { ...defaults.data, ...(latest.data ?? {}) }
      task.cultivate_targets = effectiveCultivateTargets(info, task, data)
      formData.userName = String(info.name ?? '')
      formData.userId = String(info.id ?? '')
      Object.assign(formData.info, info)
      Object.assign(formData.task, task)
      Object.assign(formData.stage, stage)
      Object.assign(formData.notify, notify)
      Object.assign(formData.data, data)
    },
    { immediate: true, deep: true }
  )

  async function edit(
    changes: PluginPanelChange[],
    phase: 'draft' | 'commit' = panel.editPhase ?? 'commit'
  ) {
    if (phase === 'commit') pending.value++
    try {
      const result = await panel.saveConfig(changes, phase)
      if (!result.ok) throw new Error(result.message || panel.t('panel.editor.saveFailed'))
      return true
    } catch (error) {
      // 显示宿主仍保留的值；由持有独立行数据的编辑器同步其列表。
      for (const { group, field } of changes) {
        if (group === 'task' && field === 'cultivate_targets') {
          const latest = panel.values.value
          formData.task.cultivate_targets = effectiveCultivateTargets(
            { ...defaults.info, ...(latest.info ?? {}) },
            { ...defaults.task, ...(latest.task ?? {}) },
            latest.data
          )
        } else {
          formData[group][field] = panel.values.value[group]?.[field]
        }
      }
      panel.notify('error', error instanceof Error ? error.message : String(error))
      return false
    } finally {
      if (phase === 'commit') pending.value--
    }
  }

  async function handleFieldSave(key: string, value: PluginPanelValue) {
    const [group, field] = key.split('.')
    if (!group || !field) return false
    if (key === 'task.cultivate_targets') {
      if (value === formData.task.cultivate_targets) return true
      // The host checkpoint only submits changed raw fields. If an achieved
      // goal is re-added and equals the original raw plan, a semantic edit
      // revision still makes this a real input change, invalidating its result.
      const revision = JSON.parse(
        String(panel.values.value.task?.cultivate_target_revision ?? defaults.task.cultivate_target_revision)
      ).revision
      return edit([
        { group, field, value },
        { group: 'task', field: 'cultivate_target_revision', value: JSON.stringify({ revision: revision + 1 }) },
      ])
    }
    return edit([{ group, field, value }])
  }

  async function changeBinding(account: string, uid: string) {
    // 练度和材料预览只认已保存的角色，换绑和解绑都需先提交整页。
    const changes = [
      { group: 'task', field: 'cultivate_skland_account', value: account },
      { group: 'task', field: 'cultivate_skland_uid', value: uid },
    ]
    const previous = changes.map(change => ({ ...change, value: formData.task[change.field] }))
    if (await edit(changes, 'commit')) return true
    // 换绑失败只撤销这次选择，保留本页其他草稿和宿主已刷新回来的值。
    if (
      panel.editPhase &&
      changes.every(({ field, value }) => panel.values.value.task?.[field] === value)
    ) {
      await edit(previous, 'draft')
    }
    return false
  }

  return { scriptId, userId, formData, loading, handleFieldSave, changeBinding }
}

export function createScriptHooksPanel(panel: PluginPanelContext): PluginPanelContext {
  if (!panel.editPhase) return panel
  return {
    ...panel,
    async saveConfig(changes, phase) {
      const [toggle] = changes
      if (toggle?.field !== 'if_script_before_task' && toggle?.field !== 'if_script_after_task')
        return panel.saveConfig(changes, phase)

      // 路径权限由已保存的开关决定。关闭前把尚可写的路径与开关一起提交。
      const info = panel.values.value.info
      const path = toggle.field.slice('if_'.length)
      const pathValue = info[path]
      const patch = toggle.value
        ? changes
        : [...changes, { group: 'info', field: path, value: pathValue }]
      const result = await panel.saveConfig(patch, 'commit')
      if (!result.ok) {
        const current = panel.values.value.info
        // 整页保存失败时保留开关和路径，用户重试时一起提交。
        if (!toggle.value && current?.[toggle.field] === true && current[path] === pathValue) {
          // 等待回读时被拒绝还没写入草稿。若路径已由后台替换，则不重放旧操作。
          await panel.saveConfig([toggle], 'draft')
        }
        panel.notify('error', result.message || panel.t('panel.editor.saveFailed'))
      }
      return result
    },
  }
}

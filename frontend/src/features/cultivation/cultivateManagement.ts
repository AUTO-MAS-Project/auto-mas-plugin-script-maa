import type { PluginPanelContext } from '@auto-mas/host'
import type { InjectionKey, Ref } from 'vue'

export const cultivateManagementKey: InjectionKey<{
  managed: Readonly<Ref<boolean>>
  managing: Readonly<Ref<boolean>>
  setManaged: (enabled: boolean) => Promise<void>
}> = Symbol('cultivateManagement')

export async function setCultivateManaged(panel: PluginPanelContext, enabled: boolean) {
  // 同步按后端已保存的角色读取，换绑与开启托管不能放在同一笔提交中。
  if (panel.checkpoint && !(await panel.checkpoint())) return
  const change = { group: 'task', field: 'cultivate_all_owned', value: enabled }
  const result = await panel.saveConfig([change], 'commit')
  if (!result.ok) {
    // 失败的业务动作不能留在普通草稿里，避免离开页面时再次发起同步。
    if (panel.editPhase && result.code !== 'stale_config')
      await panel.saveConfig([{ ...change, value: !enabled }], 'draft')
    panel.notify('error', result.message || panel.t('panel.editor.saveFailed'))
  }
}

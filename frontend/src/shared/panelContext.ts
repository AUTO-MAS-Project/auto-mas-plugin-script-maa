import { inject, provide, type InjectionKey } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'

const PANEL_KEY: InjectionKey<PluginPanelContext> = Symbol('maa-panel-context')

export function providePanelContext(panel: PluginPanelContext) {
  provide(PANEL_KEY, panel)
}

export function usePanelContext(): PluginPanelContext {
  const panel = inject(PANEL_KEY)
  if (!panel) throw new Error('usePanelContext must be called within a MAA panel page')
  return panel
}

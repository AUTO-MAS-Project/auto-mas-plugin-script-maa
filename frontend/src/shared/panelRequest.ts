import type { PluginPanelContext } from '@auto-mas/host'

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'

export async function panelRequest<T>(
  panel: PluginPanelContext, method: Method, path: string, body?: unknown
): Promise<T> {
  const { ok, status, data } = await panel.request<T>(method, path, body)
  if (!ok || (data?.code !== undefined && data.code !== 200)) {
    throw new Error(data?.message || data?.detail || `HTTP ${status}`)
  }
  return data
}

import type { PluginPanelContext } from '@auto-mas/host'
import { usePanelContext } from '../../shared/panelContext'
import { useI18n } from '../../shared/i18n'
import type {
  MaaCopilotAnalyzeIn,
  MaaCopilotAnalyzeOut,
  MaaCopilotSourceIn,
  MaaCopilotSourceOut,
} from '../../shared/types'

export class CultivateDataRefreshError extends Error {
  constructor(
    readonly reason: 'source' | 'cache' | 'service',
    message: string
  ) {
    super(message)
  }
}

export function useMaaCopilotApi(explicitPanel?: PluginPanelContext) {
  const panel = explicitPanel ?? usePanelContext()
  const post = async <T extends { code?: number; message?: string | null }>(
    path: string,
    body: unknown
  ): Promise<T> => {
    const res = await panel.request('POST', path, body)
    const data = res.data as T
    if (!res.ok || (data?.code !== undefined && data.code !== 200)) {
      throw new Error(data?.message || `HTTP ${res.status}`)
    }
    return data
  }

  return {
    loadSource: (request: MaaCopilotSourceIn) =>
      post<MaaCopilotSourceOut>('/maa/copilot/source', request),
    searchAuthors: (keyword: string) =>
      post<{ code?: number; message?: string; data?: Array<{ label: string; value: string }> }>(
        '/maa/copilot/authors',
        { keyword }
      ),
    analyze: (request: MaaCopilotAnalyzeIn) =>
      post<MaaCopilotAnalyzeOut>('/maa/copilot/analyze', request),
  }
}

export function useMaaCultivateDataApi(explicitPanel?: PluginPanelContext) {
  const panel = explicitPanel ?? usePanelContext()
  const refresh = async (scriptId: string) => {
    const res = await panel.request('POST', '/maa/cultivate/refresh', { scriptId })
    const data = res.data as { code?: number; message?: string }
    if (!res.ok || (data?.code !== undefined && data.code !== 200)) {
      const code = data?.code ?? res.status
      throw new CultivateDataRefreshError(
        code === 507 ? 'cache' : code === 503 ? 'source' : 'service',
        data?.message || 'Cultivation refresh failed'
      )
    }
  }
  return { refresh }
}

const IMPORT_ERROR_KEYS: Record<string, string> = {
  format: 'plugins.maa_adapter.edit.maaCultivateImportFormatError',
  empty: 'plugins.maa_adapter.edit.maaCultivateImportEmpty',
  operator: 'plugins.maa_adapter.edit.maaCultivateImportOperatorError',
  ambiguous: 'plugins.maa_adapter.edit.maaCultivateImportAmbiguous',
  elite: 'plugins.maa_adapter.edit.maaCultivateImportEliteError',
  skill: 'plugins.maa_adapter.edit.maaCultivateImportSkillError',
  mastery: 'plugins.maa_adapter.edit.maaCultivateImportMasteryError',
  unsupported: 'plugins.maa_adapter.edit.maaCultivateImportUnsupported',
  catalog: 'plugins.maa_adapter.edit.maaCultivateImportCatalogError',
}

export function useMaaCultivateImportApi(explicitPanel?: PluginPanelContext) {
  const panel = explicitPanel ?? usePanelContext()
  const { t } = useI18n()

  const formatImportError = (error: { error?: string; index?: number; name?: string }) => {
    const reason = t(
      IMPORT_ERROR_KEYS[error.error ?? ''] ?? 'plugins.maa_adapter.edit.maaCultivateImportFailed'
    )
    return error.index
      ? t('plugins.maa_adapter.edit.maaCultivateImportRowError', {
          index: error.index,
          name: error.name || t('plugins.maa_adapter.edit.maaCultivateImportUnnamed'),
          reason,
        })
      : reason
  }

  const parseImport = async (scriptId: string, content: string) => {
    const res = await panel.request('POST', '/maa/cultivate/import', { scriptId, content })
    const data = res.data as {
      code?: number
      message?: string
      error?: string
      index?: number
      name?: string
      targets?: string
      data?: any[]
      skipped?: Array<{ error?: string; index?: number; name?: string }>
    }
    if (!res.ok || (data?.code !== undefined && data.code !== 200)) {
      throw new Error(data?.error ? formatImportError(data) : data?.message || t('plugins.maa_adapter.edit.maaCultivateImportFailed'))
    }
    return { ...data, skippedMessages: (data.skipped ?? []).map(formatImportError) }
  }

  return { parseImport }
}

import { useI18n as useHostI18n } from 'vue-i18n'

/**
 * 统一解析宿主词条与 MAA 插件自有词条：
 * - 宿主仍保留的 core.* 与 plugins.maa_adapter.* 直接命中；
 * - 从旧版迁入插件包的原 core.* 词条自动回退读取 plugins.maa_adapter.ui.<key>。
 */
export function useI18n() {
  const { t: rawT, te, locale } = useHostI18n()
  const t = (key: string, params?: Record<string, unknown>) => {
    if (te(key)) return params ? rawT(key, params) : rawT(key)
    const scoped = `plugins.maa_adapter.ui.${key}`
    const translated = params ? rawT(scoped, params) : rawT(scoped)
    if (translated !== scoped) return translated
    return params ? rawT(key, params) : rawT(key)
  }
  return { t, te, locale }
}

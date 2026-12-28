import { usePanelContext } from './panelContext'

export function useExternalLink() {
  const panel = usePanelContext()
  const handleExternalLink = (event: MouseEvent) => {
    const anchor = (event.currentTarget as HTMLElement | null)?.closest('a')
    const href = anchor?.getAttribute('href')
    if (!href) return
    event.preventDefault()
    panel.openExternal(href)
  }
  return { handleExternalLink }
}

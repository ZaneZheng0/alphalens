import { createContext, useContext } from 'react'

export type Locale = 'zh-CN' | 'en-US'

export interface LocaleContextValue {
  locale: Locale
  setLocale: (locale: Locale) => void
  text: (zh: string, en: string) => string
}

export const LocaleContext = createContext<LocaleContextValue>({
  locale: 'zh-CN',
  setLocale: () => undefined,
  text: (zh) => zh,
})

export function useLocale() {
  return useContext(LocaleContext)
}

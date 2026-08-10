import {
  type ReactNode,
  useEffect,
  useMemo,
  useState,
} from 'react'

import {
  type Locale,
  LocaleContext,
  type LocaleContextValue,
} from './localeContext'

const STORAGE_KEY = 'alphalens-locale'

function initialLocale(): Locale {
  if (typeof window === 'undefined') {
    return 'zh-CN'
  }

  const stored = window.localStorage.getItem(STORAGE_KEY)
  if (stored === 'zh-CN' || stored === 'en-US') {
    return stored
  }

  return 'zh-CN'
}

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(initialLocale)

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEY, locale)
    document.documentElement.lang = locale
  }, [locale])

  const value = useMemo<LocaleContextValue>(
    () => ({
      locale,
      setLocale,
      text: (zh, en) => (locale === 'zh-CN' ? zh : en),
    }),
    [locale],
  )

  return (
    <LocaleContext.Provider value={value}>
      {children}
    </LocaleContext.Provider>
  )
}

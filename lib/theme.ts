import { useCallback, useEffect, useState } from 'react'

// Light and dark themes for the pages marked .lp-theme (styles/globals.css). The choice is
// kept on this device only. Until someone picks, the system setting decides and follows it.
export type Theme = 'light' | 'dark'
const KEY = 'lp-theme'

function systemTheme(): Theme {
  if (typeof window === 'undefined' || !window.matchMedia) return 'dark'
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

function savedTheme(): Theme | null {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch {
    return null
  }
}

export function useTheme(): { theme: Theme | null; setTheme: (t: Theme) => void; toggle: () => void } {
  // null until mounted: the server cannot know the device's theme
  const [theme, setThemeState] = useState<Theme | null>(null)

  useEffect(() => {
    const current = (document.documentElement.getAttribute('data-theme') as Theme) || savedTheme() || systemTheme()
    setThemeState(current)
    if (savedTheme() || !window.matchMedia) return
    const mq = window.matchMedia('(prefers-color-scheme: light)')
    const follow = () => {
      if (savedTheme()) return
      const next: Theme = mq.matches ? 'light' : 'dark'
      document.documentElement.setAttribute('data-theme', next)
      setThemeState(next)
    }
    mq.addEventListener?.('change', follow)
    return () => mq.removeEventListener?.('change', follow)
  }, [])

  const setTheme = useCallback((t: Theme) => {
    try { window.localStorage.setItem(KEY, t) } catch { /* private mode: this visit only */ }
    document.documentElement.setAttribute('data-theme', t)
    setThemeState(t)
  }, [])

  const toggle = useCallback(() => {
    setTheme((document.documentElement.getAttribute('data-theme') as Theme) === 'light' ? 'dark' : 'light')
  }, [setTheme])

  return { theme, setTheme, toggle }
}

// Routes rebuilt for both themes. Every other page keeps the dark two-tone until it is converted.
export const THEMED_ROUTES = new Set(['/', '/compete', '/pro'])

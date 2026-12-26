import { useCallback, useEffect, useState } from 'react'

// The appearance choice the mobile app already offers (System / Light / Dark, mobile/Mobile.js),
// for the web pages marked .lp-theme (styles/globals.css). Kept on this device only. System
// follows the phone or computer's setting and keeps following it.
export type Theme = 'light' | 'dark'
export type Choice = 'System' | 'Light' | 'Dark'
export const CHOICES: Choice[] = ['System', 'Light', 'Dark']
const KEY = 'lp-theme'

function systemTheme(): Theme {
  if (typeof window === 'undefined' || !window.matchMedia) return 'dark'
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

function savedChoice(): Choice {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' ? 'Light' : v === 'dark' ? 'Dark' : 'System'
  } catch {
    return 'System'
  }
}

function apply(choice: Choice) {
  const theme: Theme = choice === 'Light' ? 'light' : choice === 'Dark' ? 'dark' : systemTheme()
  document.documentElement.setAttribute('data-theme', theme)
}

export function useTheme(): { choice: Choice | null; setChoice: (c: Choice) => void } {
  // null until mounted: the server cannot know the device's choice
  const [choice, setChoiceState] = useState<Choice | null>(null)

  useEffect(() => {
    setChoiceState(savedChoice())
    if (!window.matchMedia) return
    const mq = window.matchMedia('(prefers-color-scheme: light)')
    const follow = () => { if (savedChoice() === 'System') apply('System') }
    mq.addEventListener?.('change', follow)
    return () => mq.removeEventListener?.('change', follow)
  }, [])

  const setChoice = useCallback((c: Choice) => {
    try {
      if (c === 'System') window.localStorage.removeItem(KEY)
      else window.localStorage.setItem(KEY, c.toLowerCase())
    } catch { /* private mode: this visit only */ }
    apply(c)
    setChoiceState(c)
  }, [])

  return { choice, setChoice }
}

// Routes rebuilt for both themes. Every other page keeps the dark two-tone until it is converted.
export const THEMED_ROUTES = new Set(['/', '/compete', '/pro', '/pro/welcome', '/terms', '/privacy', '/refunds'])

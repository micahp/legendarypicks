import { act, render, renderHook } from '@testing-library/react'
import Document from '../pages/_document'
import { useTheme } from './theme'

jest.mock('next/document', () => ({
  Html: ({ children }: any) => <div>{children}</div>, Head: ({ children }: any) => <>{children}</>,
  Main: () => null, NextScript: () => null,
}))

// The script that runs before first paint, taken from the real document.
function firstPaint() {
  const { container } = render(<Document {...({} as any)} />)
  const script = Array.from(container.querySelectorAll('script')).find((s) => s.textContent!.includes('data-theme'))!
  document.documentElement.removeAttribute('data-theme')
  new Function(script.textContent!)()
  return document.documentElement.getAttribute('data-theme')
}

describe('theme default', () => {
  beforeEach(() => {
    window.localStorage.clear()
    // The device asks for light in every case.
    window.matchMedia = jest.fn(() => ({ matches: true, addEventListener: jest.fn(), removeEventListener: jest.fn() })) as any
  })

  it('is dark for a new visitor, even on a device set to light', () => {
    expect(firstPaint()).toBe('dark')
    expect(renderHook(() => useTheme()).result.current.choice).toBe('Dark')
  })

  it.each([['Light', 'light'], ['Dark', 'dark'], ['System', 'light']] as const)('keeps a saved %s choice after reload', (choice, theme) => {
    const { result } = renderHook(() => useTheme())
    act(() => result.current.setChoice(choice))
    expect(document.documentElement.getAttribute('data-theme')).toBe(theme)
    expect(firstPaint()).toBe(theme)
    expect(renderHook(() => useTheme()).result.current.choice).toBe(choice)
  })
})

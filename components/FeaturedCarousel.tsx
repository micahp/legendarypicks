import { useRef, type TouchEvent } from 'react'

// Leave vertical scrolling, taps and pinch zoom to the browser.
export function useCardSwipe(move: (step: number) => void) {
  const touch = useRef<{ x: number; y: number } | null>(null)
  return {
    onTouchStart(e: TouchEvent) {
      const t = e.touches[0]
      touch.current = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null
    },
    onTouchCancel() { touch.current = null },
    onTouchEnd(e: TouchEvent) {
      const start = touch.current
      touch.current = null
      if (!start) return
      const dx = e.changedTouches[0].clientX - start.x
      const dy = e.changedTouches[0].clientY - start.y
      if (Math.abs(dx) >= 44 && Math.abs(dx) > 1.5 * Math.abs(dy)) move(dx < 0 ? 1 : -1)
    },
  }
}

export function FeaturedControls({ cards, index, item, choose }: {
  cards: { key: string; label: string }[]
  index: number
  item: 'game' | 'prop'
  choose: (next: number) => void
}) {
  if (cards.length < 2) return null
  return (
    <nav aria-label={`Featured ${item} carousel`} className="flex items-center justify-between">
      <span className="text-xs font-semibold uppercase tracking-wide text-lp-muted">Featured <span className="hidden sm:inline">{item}</span> {index + 1}/{cards.length}</span>
      <div className="flex items-center">
        {cards.map((c, i) => (
          <button type="button" key={c.key} aria-label={`Show ${c.label}`}
            aria-current={i === index ? 'true' : undefined} onClick={() => choose(i)}
            className="flex h-10 w-6 items-center justify-center">
            <span className={`h-2 w-2 rounded-full ${i === index ? 'bg-emerald-400' : 'bg-lp-line'}`} />
          </button>
        ))}
        {[-1, 1].map(step => (
          <button key={step} type="button" onClick={() => choose(index + step)}
            aria-label={`${step === 1 ? 'Next' : 'Previous'} ${item}`}
            className="flex h-11 shrink-0 items-center border-l border-lp-line px-3 text-lp-text hover:bg-lp-sunk">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
              className={step < 0 ? 'rotate-180' : undefined} aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
          </button>
        ))}
      </div>
    </nav>
  )
}

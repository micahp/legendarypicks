import { useState, type MouseEvent } from 'react'

// Who took the photo and its license, behind a small ⓘ so the picture stays clean. The free
// licenses require the credit to be available, so it opens in place on a click. Many of these
// photos sit inside a card's link, so the click stops here instead of opening the card.
export default function PhotoInfo({ text, corner = 'right-2 top-2' }: { text: string; corner?: string }) {
  const [open, setOpen] = useState(false)
  if (!text) return null
  const toggle = (e: MouseEvent) => { e.preventDefault(); e.stopPropagation(); setOpen((v) => !v) }
  return (
    <button type="button" onClick={toggle} aria-label={open ? `${text}. Hide photo credit` : 'Photo credit'} aria-expanded={open}
      className={`absolute z-10 max-w-[80%] p-1 text-left text-white/90 ${corner}`}>
      {open
        ? <span className="block rounded bg-black/75 px-1.5 py-0.5 text-[10px] font-semibold leading-tight">{text}</span>
        : <span aria-hidden className="flex h-5 w-5 items-center justify-center rounded-full bg-black/45 font-serif text-[11px] font-bold italic">i</span>}
    </button>
  )
}

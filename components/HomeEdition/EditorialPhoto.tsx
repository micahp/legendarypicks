import type { EditorialImage } from './types'

// A library image, placed at its focal point (object-position), with the credit the license
// requires and the disclosure an illustration needs. Nothing is drawn when there is no usable
// image; the card keeps its team logo.
// The visible label is short: "AI illustration" for a generated image (its reference credit
// rides in the tooltip and for screen readers), the photographer and license for a photo.
export function photoLabel(image: EditorialImage): string {
  if (image.disclosure) return [image.test_only ? 'Test only' : null, image.disclosure].filter(Boolean).join(' · ')
  const credit = (image.credit || '').replace(/,?\s*Wikimedia Commons/i, '').replace(/,\s*/g, ' · ')
  return [image.test_only ? 'Test only' : null, credit || null].filter(Boolean).join(' · ')
}

export default function EditorialPhoto({ image, className = '', overlay = false, labelAt = 'top' }: {
  image: EditorialImage; className?: string; overlay?: boolean | 'bottom'; labelAt?: 'top' | 'bottom'
}) {
  const label = photoLabel(image)
  const credit = image.credit && image.credit !== label ? image.credit : null
  return (
    <figure className={`absolute inset-0 m-0 ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={image.url} alt="" loading="lazy" decoding="async"
        className="h-full w-full object-cover" style={{ objectPosition: `${image.focal.x}% ${image.focal.y}%` }} />
      {overlay === true && <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/35 to-transparent" />}
      {overlay === 'bottom' && <div aria-hidden className="absolute inset-x-0 bottom-0 h-1/3 bg-gradient-to-t from-[#0b0b0d] to-transparent" />}
      {label && (
        <figcaption title={credit || undefined}
          className={`absolute right-2 ${labelAt === 'bottom' ? 'bottom-2' : 'top-2'} rounded px-1.5 py-0.5 text-[10px] font-semibold text-white/90 ${image.test_only ? 'bg-red-600/90' : 'bg-black/55'}`}>
          {label}{credit && <span className="sr-only">. {credit}</span>}
        </figcaption>
      )}
    </figure>
  )
}

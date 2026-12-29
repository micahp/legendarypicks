import { imageFailure } from '../../lib/imageFailure'
import type { EditorialImage } from './types'

// An approved library image, placed at its reviewed focal point (object-position), with the
// credit the license requires and the disclosure an illustration needs. Nothing is drawn
// when there is no approved image; the card's team color stays.
export default function EditorialPhoto({ image, className = '', overlay = false }: {
  image: EditorialImage; className?: string; overlay?: boolean
}) {
  // An older or other-team file photo says so ("File photo · with the Wild · 2024").
  const label = [image.test_only ? 'Test only' : null, image.disclosure, image.archive_caption,
    image.credit && image.credit !== image.disclosure ? image.credit : null]
    .filter(Boolean).join(' · ')
  return (
    <figure className={`absolute inset-0 m-0 ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={image.url} onError={() => imageFailure('EditorialPhoto', image.url)} alt="" loading="lazy" decoding="async"
        className="h-full w-full object-cover" style={{ objectPosition: `${image.focal.x}% ${image.focal.y}%` }} />
      {overlay && <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/35 to-transparent" />}
      {label && (
        <figcaption className={`absolute right-2 top-2 rounded px-1.5 py-0.5 text-[10px] font-semibold text-white/90 ${image.test_only ? 'bg-red-600/90' : 'bg-black/55'}`}>
          {label}
        </figcaption>
      )}
    </figure>
  )
}

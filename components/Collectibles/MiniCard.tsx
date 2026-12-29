// A small, still front of an earned collectible card, for Home's For You. Same design as the full
// card on its share page (pages/c/[code].tsx): holo foil frame, team colors, the athlete's library
// photo or the big number, LP mark, name and ribbon. No team or league logos. Purely visual:
// the caller wraps it in the link to the card's record.
import type { EarnedCard } from '../HomeEdition/forYouFeed'

const LIME = '#C8FF2E'
const hex = (v: string | null | undefined, f: string) => (v && /^#[0-9a-f]{6}$/i.test(v) ? v : f)
const FOIL = 'linear-gradient(135deg, #f4f6fb, #9ad7ff 14%, #e7c6ff 28%, #fff 42%, #ffd7a1 56%, #a5fff0 70%, #c9d1e3 84%, #f7e8ff)'

export default function MiniCard({ card, className = '', style }: { card: EarnedCard; className?: string; style?: React.CSSProperties }) {
  const main = hex(card.color, '#1e293b')
  const accent = hex(card.altColor, LIME)
  const words = (card.name || '').trim().split(/\s+/)
  const last = card.subject === 'team' ? (card.team || words[words.length - 1]) : words.length > 1 ? words.slice(1).join(' ') : words[0]
  const photo = card.photo?.url
  return (
    <div aria-hidden className={`aspect-[1/1.4] rounded-[7%] p-[5%] shadow-[0_10px_24px_rgba(0,0,0,0.55)] [container-type:inline-size] ${className}`} style={{ background: FOIL, ...style }}>
      <div className="relative h-full w-full overflow-hidden rounded-[5%]"
        style={{ background: `radial-gradient(circle at 50% 38%, ${main}ee, ${main} 55%, #04060b 100%)` }}>
        <div className="absolute right-0 top-0 h-[35%] w-[40%] opacity-85"
          style={{ background: `linear-gradient(135deg, ${accent}, transparent 60%)`, clipPath: 'polygon(0 0, 100% 0, 100% 100%)' }} />
        {photo
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={photo} alt="" loading="lazy" decoding="async" className="absolute inset-x-0 top-[6%] h-[74%] w-full object-cover"
              style={{ objectPosition: `${card.photo?.focal?.x ?? 50}% ${card.photo?.focal?.y ?? 30}%` }} />
          : <div className="absolute inset-x-0 top-[10%] text-center text-[64px] font-black italic leading-none text-white/10"
              style={{ WebkitTextStroke: '2px rgba(220,240,255,.75)' }}>{card.subject === 'team' ? card.team : card.jersey}</div>}
        <div className="absolute inset-0" style={{ background: `linear-gradient(180deg, transparent 45%, ${main}22 55%, #05070cdd 80%, #05070c 100%)` }} />
        <div className="absolute left-[7%] top-[3%] text-[15px] font-black italic tracking-[-1px]" style={{ color: LIME }}>LP</div>
        {card.subject !== 'team' && card.jersey && (
          <div className="absolute right-[7%] top-[2%] text-[16px] font-black italic text-white [text-shadow:0_2px_6px_rgba(0,0,0,.6)]">{card.jersey}</div>
        )}
        <div className="absolute inset-x-[6%] bottom-[5%]">
          {/* One line, never split mid-word: the size shrinks with the name's length to fit the card. */}
          <div className="overflow-hidden whitespace-nowrap font-black uppercase italic leading-[0.95] tracking-[-0.5px] text-white [text-shadow:0_2px_8px_rgba(0,0,0,.75)]"
            style={{ fontSize: `min(17px, ${Math.round(900 / Math.max(4, (last || '').length)) / 10}cqw)` }}>{last}</div>
          <div className="mt-1 px-1 py-[2px] text-center text-[8px] font-black uppercase italic text-[#07080b]"
            style={{ background: card.kind === 'game_night' ? '#dfe6f2' : accent, clipPath: 'polygon(3% 0, 100% 0, 97% 100%, 0 100%)' }}>{card.ribbon}</div>
        </div>
      </div>
    </div>
  )
}

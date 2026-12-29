import Link from 'next/link'
import { useState } from 'react'
import type { EditorialImage, Lead } from './types'
import { LEAGUE_LABEL, kickerTime } from './format'
import { teamColor } from '../../lib/teamColors'
import EditorialPhoto from './EditorialPhoto'
import TeamLogo from '../TeamLogo'

// The lead: the day's most interesting verified comparison, written by story_lead.py.
// The picture is the library's photo for the slot (hero on wide screens, mobile on phones). A
// photo the edition holds for one slot stands in for the other, so a photo we have always shows.
// Only a card with no photo at all is the player's team color with the team logo.
export function ShareButton({ path, title, className = '' }: { path: string; title: string; className?: string }) {
  const [copied, setCopied] = useState(false)
  const share = async () => {
    const url = window.location.origin + path
    try {
      if (navigator.share) { await navigator.share({ title, url }); return }
      await navigator.clipboard.writeText(url)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch { /* dismissed */ }
  }
  return (
    <button type="button" onClick={share} aria-label="Share" className={`inline-flex items-center gap-1.5 ${className}`}>
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" /><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4" /></svg>
      {copied && <span className="text-xs font-semibold">Link copied</span>}
    </button>
  )
}

// Desktop prefers the hero crop and phones the mobile crop; either falls back to any other photo
// of the player on the card (the story crop last), never to an empty panel.
export function leadPhotos(images: Lead['images']): { hero: EditorialImage | null; mobile: EditorialImage | null } {
  const i: Record<string, EditorialImage | null> = images || {}
  return { hero: i.hero || i.mobile || i.story || null, mobile: i.mobile || i.hero || i.story || null }
}

export default function LeadStory({ lead }: { lead: Lead }) {
  const f = lead.featured
  const team = lead.current?.team || f.team
  const color = teamColor(lead.league, team)
  const matchup = lead.header.split(' · ')[0]
  const { hero, mobile } = leadPhotos(lead.images)
  return (
    <article className="relative flex min-h-[340px] flex-col overflow-hidden rounded-2xl text-white sm:min-h-[420px]"
      style={{ background: `linear-gradient(135deg, ${color} 0%, ${color} 35%, #0b0b0d 100%)` }}>
      {hero && <EditorialPhoto image={hero} overlay className="hidden md:block" />}
      {mobile && <EditorialPhoto image={mobile} overlay className="md:hidden" />}
      <div className="relative mt-auto space-y-3 p-5 sm:p-7">
        <div aria-hidden className={`${hero ? 'md:hidden' : ''} ${mobile ? 'max-md:hidden' : ''}`}>
          <TeamLogo league={lead.league} team={team} size={72} onDark className="drop-shadow-[0_6px_18px_rgba(0,0,0,0.35)] sm:h-24 sm:w-24" />
        </div>
        <div className="text-xs font-extrabold uppercase tracking-wider text-white/85">
          {LEAGUE_LABEL[lead.league] || lead.league} / {lead.current?.phase.toUpperCase() || kickerTime(lead)}
        </div>
        <Link href={lead.links.share} className="block">
          <h1 className="text-3xl font-black leading-[1.05] tracking-tight sm:text-5xl">{lead.headline}</h1>
        </Link>
        <p className="max-w-2xl text-sm text-white/85 sm:text-base">{matchup}. {lead.body}</p>
        <div className="flex items-center justify-between gap-4 pt-1">
          <Link href={lead.links.share} className="text-sm font-extrabold hover:underline">{lead.current || lead.frozen ? 'View game' : 'Read game preview'} <span aria-hidden>→</span></Link>
          <ShareButton path={lead.links.share} title={lead.headline} className="text-white/90 hover:text-white" />
        </div>
      </div>
    </article>
  )
}

import { GameRadioBar } from './Scores/GameRadioButton'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { useEffect, useRef, useState } from 'react'
import GlobalSearch from './GlobalSearch'
import { CHOICES, THEMED_ROUTES, useTheme } from '../lib/theme'
import { useAccount } from '../lib/session'

// Primary navigation from the homepage direction of 2026-12-25. Leagues, Esports, Predict and
// Watch stay one click away under More so no shipped page loses its way in.
const PRIMARY = [
  { href: '/', label: 'Home' },
  { href: '/scores', label: 'Scores' },
  { href: '/props', label: 'Props' },
  { href: '/compete', label: 'Compete' },
  { href: '/news', label: 'News' },
]
const MORE = [
  { href: '/leagues', label: 'Leagues' },
  { href: '/esports', label: 'Esports' },
  { href: '/predict', label: 'Predict' },
  { href: '/watch', label: 'Watch' },
]

function isActive(pathname: string, href: string) {
  return href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(href + '/')
}

function useOutside(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) close() }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDoc); document.removeEventListener('keydown', onKey) }
  }, [open, close])
  return ref
}

function MoreMenu() {
  const [open, setOpen] = useState(false)
  const ref = useOutside(open, () => setOpen(false))
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 whitespace-nowrap py-3 font-semibold text-lp-text hover:text-lp-accent">
        More <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="M6 9l6 6 6-6" /></svg>
      </button>
      <div className={`${open ? 'block' : 'hidden'} absolute left-0 top-full z-50 mt-1 w-44 overflow-hidden rounded-xl border border-lp-line bg-lp-card shadow-xl`}>
        {MORE.map((m) => (
          <Link key={m.href} href={m.href} onClick={() => setOpen(false)} className="block px-4 py-2.5 text-sm font-semibold text-lp-text hover:bg-lp-sunk">{m.label}</Link>
        ))}
      </div>
    </div>
  )
}

export function ThemeSwitch({ themed }: { themed: boolean }) {
  const { choice, setChoice } = useTheme()
  if (!themed) return <p className="px-4 py-3 text-xs text-lp-muted">Light theme is on the homepage for now. This page stays dark.</p>
  return (
    <div className="px-4 py-3">
      <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-lp-muted">Appearance</div>
      <div className="grid grid-cols-3 gap-1 rounded-lg bg-lp-sunk p-1" role="radiogroup" aria-label="Appearance">
        {CHOICES.map((c) => (
          <button key={c} type="button" role="radio" aria-checked={choice === c} onClick={() => setChoice(c)}
            className={`rounded-md px-2 py-1.5 text-sm font-bold ${choice === c ? 'bg-lp-card text-lp-text shadow' : 'text-lp-muted hover:text-lp-text'}`}>
            {c}
          </button>
        ))}
      </div>
    </div>
  )
}

function ProfileMenu({ themed, up = false }: { themed: boolean; up?: boolean }) {
  const [open, setOpen] = useState(false)
  const ref = useOutside(open, () => setOpen(false))
  const account = useAccount()
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-label="Profile and settings" aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className="flex h-9 w-9 items-center justify-center rounded-full border border-lp-line bg-lp-sunk text-lp-text hover:border-lp-accent">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="8" r="4" /><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" /></svg>
      </button>
      <div className={`${open ? 'block' : 'hidden'} absolute right-0 z-50 w-64 overflow-hidden rounded-xl border border-lp-line bg-lp-card shadow-xl ${up ? 'bottom-full mb-2' : 'top-full mt-2'}`}>
        <ThemeSwitch themed={themed} />
        <div className="border-t border-lp-line">
          <Link href="/compete" onClick={() => setOpen(false)} className="block px-4 py-2.5 text-sm font-semibold text-lp-text hover:bg-lp-sunk">Your picks</Link>
          <Link href="/pro" onClick={() => setOpen(false)} className="block px-4 py-2.5 text-sm font-semibold text-lp-text hover:bg-lp-sunk">
            {account.pro ? 'Legendary Pro: manage' : 'Legendary Pro'}
          </Link>
          {account.signedIn && (
            <button type="button" onClick={() => { setOpen(false); account.signOut() }} className="block w-full px-4 py-2.5 text-left text-sm font-semibold text-lp-text hover:bg-lp-sunk">Sign out</button>
          )}
        </div>
        <p className="border-t border-lp-line px-4 py-3 text-xs text-lp-muted">
          {account.signedIn ? `Signed in${account.pro ? ' with Legendary Pro' : ''}. Picks and settings are saved on this device.`
            : 'Picks and settings are saved on this device. Sign in on the Pro page to use Legendary Pro.'}
        </p>
      </div>
    </div>
  )
}

function ProButton() {
  const { pro } = useAccount()
  if (pro) return <Link href="/pro" className="whitespace-nowrap rounded-lg border border-lp-accent px-3 py-1.5 text-sm font-extrabold text-lp-accent hover:opacity-90">Pro</Link>
  return <Link href="/pro" className="whitespace-nowrap rounded-lg bg-lp-accent px-3 py-1.5 text-sm font-extrabold text-lp-on-accent hover:opacity-90">Go Pro</Link>
}

const TAB_ICONS: Record<string, React.ReactElement> = {
  Home: <path d="M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z" />,
  Scores: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M12 5v14M3 12h18" /></>,
  Props: <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />,
  Compete: <><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 01-10 0z" /><path d="M7 6H4a3 3 0 003 4M17 6h3a3 3 0 01-3 4" /></>,
}

function BottomNav({ pathname, themed }: { pathname: string; themed: boolean }) {
  return (
    <div className="lp-bottom-nav fixed inset-x-0 bottom-0 z-40 md:left-auto md:w-80">
      <GameRadioBar />
      <nav aria-label="Main" className="border-t border-lp-line bg-lp-bg/95 backdrop-blur md:hidden">
        <div className="mx-auto grid max-w-md grid-cols-5 px-2 pb-[env(safe-area-inset-bottom)]">
          {PRIMARY.filter((p) => p.label !== 'News').map((p) => {
            const active = isActive(pathname, p.href) || (p.href === '/' && pathname === '/news')
            return (
              <Link key={p.href} href={p.href} className={`flex flex-col items-center gap-0.5 py-2 text-[11px] font-bold ${active ? 'text-lp-accent' : 'text-lp-muted'}`}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{TAB_ICONS[p.label]}</svg>
                {p.label}
              </Link>
            )
          })}
          <div className="flex flex-col items-center justify-center gap-0.5 py-1.5 text-[11px] font-bold text-lp-muted">
            <ProfileMenu themed={themed} up />
            <span className="sr-only">Profile</span>
          </div>
        </div>
      </nav>
    </div>
  )
}

export default function Layout({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const pathname = router?.pathname || '/'
  const themed = THEMED_ROUTES.has(pathname)
  return (
    <div className={`flex min-h-screen flex-col ${themed ? 'lp-theme bg-lp-bg text-lp-text' : 'bg-ink-900 text-zinc-100'}`}>
      <header className="lp-global-header sticky top-0 z-40 border-b border-lp-line bg-lp-bg/90 backdrop-blur">
        <div className="lp-global-header-inner mx-auto flex max-w-6xl items-center gap-4 px-4 lg:gap-8">
          <Link href="/" className="flex shrink-0 items-center gap-2 py-3" aria-label="Legendary Picks home">
            <span className="rounded-md bg-lp-brand px-1.5 py-0.5 text-sm font-black italic tracking-tighter text-lp-on-accent">LP</span>
            <span className="whitespace-nowrap text-lg font-black italic tracking-tight text-lp-text sm:text-xl">LEGENDARY PICKS</span>
          </Link>
          <nav className="lp-global-navigation hidden min-w-0 flex-1 items-center gap-6 text-[15px] md:flex">
            {PRIMARY.map((p) => {
              const active = isActive(pathname, p.href)
              return (
                <Link key={p.href} href={p.href} aria-current={active ? 'page' : undefined}
                  className={`whitespace-nowrap border-b-2 py-3 font-semibold ${active ? 'border-lp-accent text-lp-accent' : 'border-transparent text-lp-text hover:text-lp-accent'}`}>
                  {p.label}
                </Link>
              )
            })}
            <MoreMenu />
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <div className="lp-global-search"><GlobalSearch /></div>
            <ProButton />
            <div className="hidden md:block"><ProfileMenu themed={themed} /></div>
          </div>
        </div>
      </header>
      <main className="lp-page-content mx-auto w-full max-w-6xl flex-1 space-y-6 px-4 py-6 pb-24 md:pb-8">{children}</main>
      <footer className="lp-global-footer border-t border-lp-line py-8 pb-24 md:pb-8">
        <div className="mx-auto max-w-6xl px-4 text-sm text-lp-muted">
          © {new Date().getFullYear()} Legendary Picks. Not affiliated with or endorsed by any professional sports league, team, or player.
          <span className="mt-2 block"><Link href="/terms" className="hover:text-lp-accent">Terms</Link> · <Link href="/privacy" className="hover:text-lp-accent">Privacy</Link> · <Link href="/refunds" className="hover:text-lp-accent">Refunds</Link></span>
        </div>
      </footer>
      <BottomNav pathname={pathname} themed={themed} />
      <style jsx global>{`
        @media (max-width: 359px) {
          .lp-global-header-inner { gap: 4px; padding-inline: 10px; }
          .lp-global-header-inner > a > span:last-child { font-size: 14px; }
        }

        .lp-global-footer:has(+ .lp-bottom-nav section) {
          padding-bottom: calc(9rem + env(safe-area-inset-bottom));
        }
        html[data-lp-shell="native"] .lp-global-header {
          border-bottom: 0;
          background: #0f0f11;
        }
        html[data-lp-shell="native"] .lp-global-header-inner {
          gap: 0.75rem;
        }
        html[data-lp-shell="native"] .lp-global-navigation,
        html[data-lp-shell="native"] .lp-bottom-nav,
        html[data-lp-shell="native"] .lp-global-footer {
          display: none;
        }
        html[data-lp-shell="native"] .lp-page-content {
          padding-top: 0.75rem;
          padding-bottom: 1rem;
        }
        html[data-lp-shell="native"] .lp-page-content > :not([hidden]) ~ :not([hidden]) {
          margin-top: 0.75rem;
        }
      `}</style>
    </div>
  )
}

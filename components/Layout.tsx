import Link from 'next/link'
import GlobalSearch from './GlobalSearch'

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-ink-900 text-zinc-100">
      <header className="lp-global-header sticky top-0 z-40 border-b border-zinc-800 bg-ink-900/80 backdrop-blur">
        <div className="lp-global-header-inner mx-auto max-w-6xl px-4 py-2 space-y-2">
          <Link href="/" className="block w-fit font-extrabold tracking-tight text-xl whitespace-nowrap">
            Legendary Picks
          </Link>
          <div className="flex items-center justify-between gap-3 min-w-0">
            <nav className="lp-global-navigation flex items-center gap-2 sm:gap-4 text-sm overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
              <Link href="/scores" className="hover:text-emerald-400 whitespace-nowrap">Scores</Link>
              <Link href="/props" className="hover:text-emerald-400 whitespace-nowrap">Props</Link>
              <Link href="/leagues" className="hover:text-emerald-400 whitespace-nowrap">Leagues</Link>
              <Link href="/news" className="hover:text-emerald-400 whitespace-nowrap">News</Link>
              <Link href="/esports" className="hover:text-emerald-400 whitespace-nowrap">Esports</Link>
              <Link href="/predict" className="hover:text-emerald-400 whitespace-nowrap">Predict</Link>
              <Link href="/watch" className="hover:text-emerald-400 whitespace-nowrap">Watch</Link>
            </nav>
            <div className="lp-global-search absolute right-4 top-2 sm:static"><GlobalSearch /></div>
          </div>
        </div>
      </header>
      <main className="lp-page-content mx-auto w-full max-w-6xl flex-1 px-4 py-8 space-y-6">{children}</main>
      <footer className="lp-global-footer border-t border-zinc-800 py-8">
        <div className="mx-auto max-w-6xl px-4 text-sm text-zinc-500">
          © {new Date().getFullYear()} Legendary Picks. Not affiliated with or endorsed by any professional sports league, team, or player.
        </div>
      </footer>
      <style jsx global>{`
        html[data-lp-shell="native"] .lp-global-header {
          border-bottom: 0;
          background: #0f0f11;
        }
        html[data-lp-shell="native"] .lp-global-header-inner {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 0.75rem;
          padding-top: 0.35rem;
          padding-bottom: 0.35rem;
        }
        html[data-lp-shell="native"] .lp-global-header-inner > div {
          flex-shrink: 0;
          margin-top: 0;
        }
        html[data-lp-shell="native"] .lp-global-navigation,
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


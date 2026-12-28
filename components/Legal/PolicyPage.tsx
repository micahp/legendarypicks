import Head from 'next/head'
import Link from 'next/link'

// Shared layout for the Terms, Privacy and Refund pages that Stripe asks a seller to publish.
// The wording is the owner's to approve before checkout goes live (docs/specifications/PRO-CHECKOUT.md).
export const SELLER = 'Innovative Hype LLC'
export const SUPPORT_EMAIL = process.env.NEXT_PUBLIC_LP_SUPPORT_EMAIL || ''
export const UPDATED = 'December 26, 2026'

export function Contact() {
  return SUPPORT_EMAIL
    ? <a href={`mailto:${SUPPORT_EMAIL}`} className="font-bold text-lp-accent">{SUPPORT_EMAIL}</a>
    : <span>the support address listed here once it is set up</span>
}

export default function PolicyPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <>
      <Head><title>{title} · Legendary Picks</title></Head>
      <article className="rounded-2xl border border-lp-line bg-lp-card p-6 sm:p-10">
        <h1 className="text-3xl font-black tracking-tight text-lp-text sm:text-4xl">{title}</h1>
        <p className="mt-1 text-sm text-lp-muted">Last updated {UPDATED}</p>
        <div className="mt-6 max-w-2xl space-y-4 text-lp-text [&_h2]:mt-6 [&_h2]:text-lg [&_h2]:font-black [&_li]:ml-5 [&_li]:list-disc [&_p]:text-lp-text">
          {children}
        </div>
        <p className="mt-8 text-sm text-lp-muted">
          <Link href="/terms" className="font-bold text-lp-accent">Terms</Link> · <Link href="/privacy" className="font-bold text-lp-accent">Privacy</Link> · <Link href="/refunds" className="font-bold text-lp-accent">Refunds</Link> · <Link href="/pro" className="font-bold text-lp-accent">Legendary Pro</Link>
        </p>
      </article>
    </>
  )
}

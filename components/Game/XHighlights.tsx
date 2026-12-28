import { useEffect, useRef, useState } from 'react'

// Editorial selections keyed by game. Store links and LP labels only.
// The official widget retrieves and renders the current post, including media.
type Selection = { id: string; author: string; label: string }
export const selections: Partial<Record<string, Selection[]>> = {
  '401873154': [
    { id: '2137398701606006959', author: 'NFL', label: 'Q4 · Ameer Abdullah puts Jacksonville ahead' },
    { id: '2137394535533834662', author: 'NFL', label: 'Q3 · Caleb Downs intercepts Trevor Lawrence' },
    { id: '2137389178694291689', author: 'dallascowboys', label: 'Q3 · Brevyn Spann-Ford gives Dallas the lead' },
    { id: '2137381105317880090', author: 'NFL', label: 'Q2 · George Pickens ties it with a 13-yard touchdown' },
    { id: '2137375356822999383', author: 'NFL', label: 'Q2 · George Pickens scores from four yards' },
    { id: '2137372922029248974', author: 'dallascowboys', label: 'Q2 · CeeDee Lamb goes deep' },
    { id: '2137366449643467137', author: 'Jaguars', label: 'Q1 · Jakobi Meyers extends the lead' },
    { id: '2137361786441552229', author: 'Jaguars', label: 'Q1 · Bhayshul Tuten opens the scoring' },
  ],
}

type WidgetWindow = Window & { twttr?: { widgets?: { load: (el: HTMLElement) => void } } }

function Post({ post }: { post: Selection }) {
  const container = useRef<HTMLDivElement>(null)
  const href = 'https://x.com/' + post.author + '/status/' + post.id
  useEffect(() => {
    const el = container.current
    if (!el) return
    const quote = document.createElement('blockquote')
    quote.className = 'twitter-tweet'
    quote.dataset.dnt = 'true'
    quote.dataset.theme = 'dark'
    const link = document.createElement('a')
    link.href = href
    link.textContent = 'View @' + post.author + ' on X ↗'
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
    quote.append(link)
    el.replaceChildren(quote)
    const widgets = (window as WidgetWindow).twttr?.widgets
    const src = 'https://platform.twitter.com/widgets.js'
    if (widgets) widgets.load(el)
    else if (!document.querySelector('script[src="' + src + '"]')) {
      const script = document.createElement('script')
      script.src = src
      script.async = true
      script.onerror = () => script.remove()
      document.head.append(script)
    }
    return () => el.replaceChildren()
  }, [href, post.author])
  return <div ref={container} className="my-2 text-sm text-blue-300" />
}

export default function XHighlights({ posts }: { posts: Selection[] }) {
  const [selected, select] = useState<string>()
  return <div className="mt-3">
    {posts.map(post => <div key={post.id}>
      <button type="button" className="flex items-center gap-3 py-3 text-left font-semibold hover:text-blue-300"
        aria-expanded={selected === post.id} onClick={() => select(selected === post.id ? undefined : post.id)}>
        <span aria-hidden className="text-blue-300">{selected === post.id ? '−' : '▶'}</span>
        {post.label}
      </button>
      {selected === post.id && <Post post={post} />}
    </div>)}
  </div>
}

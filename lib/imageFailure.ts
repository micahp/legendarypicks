export function imageFailure(component: string, url: string) {
  if (!url || typeof fetch !== 'function') return
  void fetch('/api/image-audit/failure', {
    method: 'POST', keepalive: true, credentials: 'omit',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ component, url: url.split(/[?#]/)[0] }),
  }).catch(() => {})
}

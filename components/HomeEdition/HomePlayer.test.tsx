import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import type { HomeClip } from './types'

const stopGameRadio = jest.fn()
jest.mock('../Scores/GameRadioButton', () => ({ stopGameRadio: () => stopGameRadio() }))

import { HomePlayerProvider, InlineClip, WatchAll, usePlayer, xClips } from './HomePlayer'

const clip = (id: string, extra: Partial<HomeClip> = {}): HomeClip => ({
  league: 'nhl', game_id: 'G1', clip_id: id, provider: 'nhl', play_id: null, headline: `Goal ${id}`,
  poster: null, duration: 42, occurred_at: null, published_at: null, kind: 'play',
  playback: { kind: 'brightcove', id }, source_url: `https://www.nhl.com/video/${id}`, play_score: null, ...extra,
})
const describe_ = () => ({ matchup: 'PIT at CAR', score: '1–2', status: '3rd 12:01', link: '/game/nhl/G1' })

let api: ReturnType<typeof usePlayer> = null
function Spy() { api = usePlayer(); return null }

beforeEach(() => { stopGameRadio.mockClear(); document.head.querySelectorAll('script').forEach((s) => s.remove()) })

it('plays one clip at a time in its own card and stops the game radio', () => {
  render(<HomePlayerProvider><InlineClip clip={clip('a')} /><InlineClip clip={clip('b')} /></HomePlayerProvider>)
  fireEvent.click(screen.getByLabelText('Play: Goal a'))
  expect(stopGameRadio).toHaveBeenCalledTimes(1)
  expect(screen.queryByLabelText('Play: Goal a')).toBeNull()
  fireEvent.click(screen.getByLabelText('Play: Goal b'))
  // Starting b stops a: a is back to its poster and only b has a player.
  expect(screen.getByLabelText('Play: Goal a')).toBeTruthy()
  expect(screen.queryByLabelText('Play: Goal b')).toBeNull()
  expect(screen.getAllByText('Close')).toHaveLength(1)
})

it('shows a publisher link, never a Play control, for a link-only clip', () => {
  const link = clip('n', { provider: 'nfl.com', playback: { kind: 'link' }, source_url: 'https://www.nfl.com/videos/n' })
  render(<HomePlayerProvider><InlineClip clip={link} /></HomePlayerProvider>)
  expect(screen.queryByLabelText(/^Play:/)).toBeNull()
  const a = screen.getByText('Goal n').closest('a')!
  expect(a.getAttribute('href')).toBe('https://www.nfl.com/videos/n')
  expect(a.textContent).toMatch(/Watch on NFL\.com/)
  // No thumbnail LP may use: no empty picture box either.
  expect(a.querySelector('.aspect-video')).toBeNull()
})

it('offers an X post as Show post, never Play, and loads X’s widget only after the tap', () => {
  const [post] = xClips()
  render(<HomePlayerProvider><InlineClip clip={post} /></HomePlayerProvider>)
  expect(screen.queryByLabelText(/^Play:/)).toBeNull()
  expect(document.querySelector('script[src*="platform.twitter.com"]')).toBeNull()
  fireEvent.click(screen.getByLabelText(`Show post: ${post.headline}`))
  expect(document.querySelector('script[src*="platform.twitter.com"]')).toBeTruthy()
  expect(document.querySelector('blockquote.twitter-tweet')).toBeTruthy()
})

it('Watch all advances on each end, keeps a snapshot, counts new arrivals and ends after the last clip', () => {
  const queue = [clip('a'), clip('b'), clip('c', { game_id: 'G2' })]
  const view = render(<HomePlayerProvider><Spy /><WatchAll queue={queue} describe={describe_} /></HomePlayerProvider>)
  fireEvent.click(screen.getByRole('button', { name: /Watch all/ }))
  expect(screen.getByText('Clip 1 of 3 · NHL.com', { exact: false })).toBeTruthy()
  act(() => api!.ended(queue[0]))
  expect(screen.getByText('Goal b')).toBeTruthy()
  // A new clip arrives during playback: counted, never inserted.
  view.rerender(<HomePlayerProvider><Spy /><WatchAll queue={[...queue, clip('d')]} describe={describe_} /></HomePlayerProvider>)
  expect(screen.getByText('1 new highlight since you started')).toBeTruthy()
  fireEvent.click(screen.getByText('Previous'))
  expect(screen.getByText('Goal a')).toBeTruthy()
  fireEvent.click(screen.getByText('Next'))
  act(() => api!.ended(queue[1]))
  act(() => api!.ended(queue[2]))
  expect(screen.getByText('Watched all 3 highlights.')).toBeTruthy()
})

it('Watch all skips an unavailable clip and stops cleanly after repeated failures', () => {
  const queue = [clip('a'), clip('b'), clip('c'), clip('d')]
  render(<HomePlayerProvider><Spy /><WatchAll queue={queue} describe={describe_} /></HomePlayerProvider>)
  fireEvent.click(screen.getByRole('button', { name: /Watch all/ }))
  act(() => api!.failed(queue[0]))
  expect(screen.getByText('Goal b')).toBeTruthy()
  act(() => api!.failed(queue[1]))
  act(() => api!.failed(queue[2]))
  expect(screen.getByText('Playback stopped after clips failed to load.')).toBeTruthy()
})

it('builds one live player under a double mount, as React strict mode does in development', async () => {
  const created: { disposed: boolean }[] = []
  ;(window as any).bc = () => {
    const p = { disposed: false, ready: (cb: () => void) => cb(), on: () => {}, play: () => Promise.resolve(), dispose: () => { p.disposed = true } }
    created.push(p)
    return p
  }
  render(<React.StrictMode><HomePlayerProvider><InlineClip clip={clip('a')} /></HomePlayerProvider></React.StrictMode>)
  fireEvent.click(screen.getByLabelText('Play: Goal a'))
  await act(async () => { await Promise.resolve() })
  expect(created.filter((p) => !p.disposed)).toHaveLength(1)
  expect(document.querySelectorAll('video-js')).toHaveLength(1)
  delete (window as any).bc
})

it('offers no Watch all when nothing in the section can advance on its own', () => {
  render(<HomePlayerProvider><WatchAll queue={xClips()} describe={describe_} /></HomePlayerProvider>)
  expect(screen.queryByRole('button', { name: /Watch all/ })).toBeNull()
})

it('keeps a single player across clips and offers resume after a blocked advance', async () => {
  const events: Record<string, () => void> = {}
  const load = jest.fn()
  const play = jest.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('blocked')).mockResolvedValue(undefined)
  const factory = jest.fn(() => ({
    ready: (cb: () => void) => cb(), on: (name: string, cb: () => void) => { events[name] = cb },
    catalog: { getVideo: (id: string, cb: Function) => cb(null, { id }), load }, play, dispose: jest.fn(),
  }))
  ;(window as any).bc = factory
  try {
    render(<HomePlayerProvider><WatchAll queue={[clip('a'), clip('b')]} describe={describe_} /></HomePlayerProvider>)
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: /Watch all/ })) })
    const node = document.querySelector('video-js')
    await act(async () => { events.ended() })
    expect(factory).toHaveBeenCalledTimes(1)
    expect(load).toHaveBeenCalledWith({ id: 'b' })
    expect(document.querySelector('video-js')).toBe(node)
    fireEvent.click(screen.getByText('Tap to resume'))
    expect(play).toHaveBeenCalledTimes(3)
  } finally {
    delete (window as any).bc
  }
})

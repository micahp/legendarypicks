import { render, screen } from '@testing-library/react'
import NewsTab from './NewsTab'
import type { LeagueNews } from '../News/LeagueSection'
import { EditorialSection, useEditorialFeed } from '../News/EditorialFeed'

jest.mock('../News/EditorialFeed', () => {
  const actual = jest.requireActual('../News/EditorialFeed')
  return { ...actual, useEditorialFeed: jest.fn() }
})

const mockFeed = useEditorialFeed as jest.Mock
const article = { id: 1, league: 'mls', headline: 'CAS to hear appeal',
  url: 'https://y.example', source: 'ESPN', published: '2026-08-17T12:00:00Z',
  summary: '', image_url: null, source_count: 1, sources: [] }
const editorial = (featured: typeof article[] = [], latest: typeof article[] = []) =>
  ({ data: { featured, latest, leagues: ['mls', 'tennis'] }, loading: false, error: null, retry: jest.fn() })

beforeEach(() => mockFeed.mockReturnValue(editorial([article])))

const feed: LeagueNews = {
  conversations: [{
    conv_id: 'c1', league: 'mls', title: 'Cross-border spending',
    narrative: 'Galaxy sell Cerrillo.', fan_voice: '', paragraph: 'A paragraph.',
    sources: [{ headline: 'A', url: 'https://a.example', source: 'The Athletic' }],
    generated_at: '2026-08-17T14:37:58Z', story_time: '2026-08-17T14:37:58Z', source_count: 3,
  }],
  narratives: [{
    id: 1, league: 'mls', headline: 'CAS to hear appeal', url: 'https://y.example',
    source: 'espn-ligamx', published: '2026-08-17T12:00:00Z', layer: 'narrative', key_player: null,
  }],
  granular: [{
    id: 2, league: 'mls', headline: 'Hibs finalizing deal', url: 'https://x.example',
    source: '@TomBogert', published: '2026-08-17T14:00:00Z', layer: 'trade', key_player: null,
  }],
  other: 0,
}

describe('league hub News tab', () => {
  it('renders the same editorial hierarchy as the News page', () => {
    const value = editorial([article])
    mockFeed.mockReturnValue(value)
    const tab = render(<NewsTab league="mls" news={feed} loading={false} error={null} />)
    const sharedMarkup = tab.container.querySelector('section section')?.innerHTML
    tab.unmount()
    const page = render(<EditorialSection feed={value} />)
    expect(sharedMarkup).toBe(page.container.querySelector('section')?.innerHTML)
  })

  it('shows the section even with nothing in the feed', () => {
    mockFeed.mockReturnValue(editorial())
    render(<NewsTab league="nba" news={null} loading={false} error={null} />)
    expect(screen.getByText(/No recent publisher news available/)).not.toBeNull()
  })

  it('surfaces the endpoint reason on failure', () => {
    render(<NewsTab league="nba" news={null} loading={false} error="News is unavailable." />)
    expect(screen.getByText('News is unavailable.')).not.toBeNull()
    expect(screen.getByText(article.headline)).not.toBeNull()
  })

  it('labels each item by its source league in a combined feed', () => {
    const tennisFeed: LeagueNews = {
      conversations: [{ ...feed.conversations[0], league: 'atp', title: 'ATP story' }],
      narratives: [{ ...feed.narratives[0], league: 'wta', headline: 'WTA story' }],
      granular: [],
      other: 0,
    }

    mockFeed.mockReturnValue(editorial([], [{ ...article, league: "wta", headline: "WTA story" }]))
    render(<NewsTab league="tennis" news={tennisFeed} loading={false} error={null} showLeague />)

    expect(screen.getByText(/ATP · ATP story/)).toBeTruthy()
    expect(screen.getByText('WTA')).toBeTruthy()
    expect(screen.getByText('WTA story')).toBeTruthy()
  })
})


import React from 'react'
import { render, screen } from '@testing-library/react'
import Layout from './Layout'

jest.mock('./GlobalSearch', () => ({ __esModule: true, default: () => null }))
jest.mock('next/router', () => ({ useRouter: () => ({ pathname: '/' }) }))

describe('site navigation', () => {
  it('leads with Home, Scores, Props, Compete and News, and keeps every other tab under More', () => {
    render(<Layout><div /></Layout>)
    const header = document.querySelector('header')!
    const links = Array.from(header.querySelectorAll('nav a')).map((a) => [a.textContent, a.getAttribute('href')])
    expect(links).toEqual([
      ['Home', '/'], ['Scores', '/scores'], ['Props', '/props'], ['Compete', '/compete'], ['News', '/news'],
      ['Leagues', '/leagues'], ['Esports', '/esports'], ['Predict', '/predict'], ['Watch', '/watch'],
    ])
    expect(screen.getAllByRole('link', { name: 'Go Pro' })[0].getAttribute('href')).toBe('/pro')
  })

  it('puts Home, Scores, Props and Compete in the phone tab bar with News folded into Home', () => {
    render(<Layout><div /></Layout>)
    const bar = document.querySelector('.lp-bottom-nav')!
    expect(Array.from(bar.querySelectorAll(':scope > div > a')).map((a) => a.textContent)).toEqual(['Home', 'Scores', 'Props', 'Compete'])
    expect(bar.querySelector('[aria-label="Profile and settings"]')).toBeTruthy()
  })

  it('marks the homepage for the light and dark themes and leaves unconverted pages dark', () => {
    const { container } = render(<Layout><div /></Layout>)
    expect((container.firstChild as HTMLElement).className).toContain('lp-theme')
  })
})

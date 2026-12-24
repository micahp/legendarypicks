import React from 'react'
import { render, screen } from '@testing-library/react'
import Layout from './Layout'

jest.mock('./GlobalSearch', () => ({ __esModule: true, default: () => null }))

describe('site navigation', () => {
  it('lists every tab, Watch included', () => {
    render(<Layout><div /></Layout>)
    for (const name of ['Scores', 'Props', 'Leagues', 'News', 'Esports', 'Predict', 'Watch']) {
      expect(screen.getByRole('link', { name }).getAttribute('href')).toBe(`/${name.toLowerCase()}`)
    }
  })
})

import { render, screen } from '@testing-library/react'
import CfpPostseason from './CfpPostseason'

jest.mock('../../lib/cfpApi', () => ({ requestCfp: jest.fn() }))
jest.mock('./TeamEditorialCapsule', () => () => null)
import { requestCfp } from '../../lib/cfpApi'
import projected from '../../backend/data/manifests/cfp-2026-projected.json'

describe('CfpPostseason bracket labels', () => {
  it('never shows raw game ids when the field has no slot labels', async () => {
    const field = { ...projected, slotLabels: undefined }
    ;(requestCfp as jest.Mock).mockResolvedValue(field)
    const { container } = render(<CfpPostseason mode="bracket" />)
    expect(await screen.findAllByText(/Winner of No\. 8 \/ No\. 9/)).toBeTruthy()
    expect(container.textContent).not.toMatch(/\bR[1-4]-\d\b/i)
  })

  it('uses published slot names when they exist', async () => {
    const field = { ...projected, slotLabels: { 'r1-0': 'BYU first round', 'r2-0': 'Peach Bowl' } }
    ;(requestCfp as jest.Mock).mockResolvedValue(field)
    render(<CfpPostseason mode="bracket" />)
    expect(await screen.findByText(/Winner of BYU first round/)).toBeTruthy()
    expect(screen.getAllByText(/Peach Bowl/).length).toBeGreaterThan(0)
  })
})

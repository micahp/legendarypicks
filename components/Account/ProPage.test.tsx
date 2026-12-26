import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import Pro from '../../pages/pro'

jest.mock('next/head', () => ({ __esModule: true, default: () => null }))
jest.mock('next/router', () => ({ useRouter: () => ({ query: { return_to: '/player/1?market=points' }, asPath: '/pro' }) }))

function respond(config: object) {
  return jest.fn((url: string) => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve(url.startsWith('/api/billing/config') ? config : {}),
  }))
}

beforeEach(() => window.localStorage.clear())

describe('/pro', () => {
  it('says checkout is not open while billing is not configured', async () => {
    (global as any).fetch = respond({ open: false, test_mode: false })
    render(<Pro />)
    await waitFor(() => expect(screen.getByText(/Checkout isn.t open yet/)).toBeTruthy())
    expect((screen.getByText('Get Pro monthly') as HTMLButtonElement).disabled).toBe(true)
  })

  it('asks a signed-out reader to sign in before checkout, and labels test mode', async () => {
    (global as any).fetch = respond({ open: true, test_mode: true })
    render(<Pro />)
    await waitFor(() => expect(screen.getByText('Test mode: no real charges')).toBeTruthy())
    fireEvent.click(screen.getByText('Get Pro annual'))
    expect(screen.getByLabelText('Email address')).toBeTruthy()
    expect(screen.getByText(/checkout for Pro annual/)).toBeTruthy()
  })
})

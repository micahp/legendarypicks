import { act, fireEvent, render, screen } from '@testing-library/react'
import GameRadioButton, { GameRadioBar } from './GameRadioButton'
import { ClipLink } from '../Game/Highlights'

const props = { src: 'https://example.test/radio', team: 'CHI', station: 'Blackhawks radio' }

beforeEach(() => {
  jest.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
  jest.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  jest.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
})

afterEach(() => jest.restoreAllMocks())

function lastAudio(): HTMLAudioElement {
  return (HTMLMediaElement.prototype.play as jest.Mock).mock.instances.at(-1)
}

it('keeps playback through navigation until Stop is tapped', () => {
  const { rerender } = render(<><GameRadioBar /><GameRadioButton {...props} /></>)
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  const audio = lastAudio()
  rerender(<><GameRadioBar /><main>Props</main></>)
  fireEvent.playing(audio)
  expect(screen.getByText(props.station)).toBeTruthy()
  expect(audio.pause).not.toHaveBeenCalled()
  expect(audio.getAttribute('src')).toBe(props.src)
  rerender(<><GameRadioBar /><GameRadioButton {...props} /></>)
  expect(screen.getByRole('button', { name: /Stop live radio/ }).getAttribute('aria-pressed')).toBe('true')
  expect(audio.play).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(audio.pause).toHaveBeenCalledTimes(1)
  expect(audio.hasAttribute('src')).toBe(false)
  expect(screen.queryByRole('region', { name: 'Game radio' })).toBeNull()
})

it('switches stations while connecting and reports errors away from the game', () => {
  const { rerender } = render(<><GameRadioBar /><GameRadioButton {...props} /></>)
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  const first = lastAudio()
  rerender(<><GameRadioBar /><GameRadioButton {...props} src="https://example.test/second" /></>)
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  const next = lastAudio()
  expect(first.hasAttribute('src')).toBe(false)
  rerender(<><GameRadioBar /><main>Home</main></>)
  fireEvent.error(first)
  fireEvent.playing(next)
  expect(screen.getByText('Live radio')).toBeTruthy()
  fireEvent.error(next)
  expect(screen.getByText('Radio unavailable')).toBeTruthy()
  expect(next.hasAttribute('src')).toBe(false)
})

it('stops a stream on page exit and returns the control to Play', () => {
  render(<><GameRadioBar /><GameRadioButton {...props} /></>)
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  const audio = lastAudio()
  fireEvent.playing(audio)

  fireEvent(window, new Event('pagehide'))
  expect(audio.pause).toHaveBeenCalledTimes(1)
  expect(audio.getAttribute('src')).toBeNull()
  expect(screen.getByRole('button', { name: /Play live radio/ })).toBeTruthy()
})

it('cancels a connecting radio stream when a highlight opens and ignores its cancelled play', async () => {
  let cancelPlay: (error: Error) => void = () => {}
  jest.spyOn(HTMLMediaElement.prototype, 'play').mockReturnValueOnce(
    new Promise((_, reject) => { cancelPlay = reject }),
  )
  render(<>
    <GameRadioBar />
    <GameRadioButton {...props} />
    <ClipLink clip={{ id: 'goal', title: 'Opening goal', url: 'https://example.test/goal', playId: null }} />
  </>)
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  const audio = lastAudio()
  expect(screen.getAllByText('Connecting…')).toHaveLength(2)

  fireEvent.click(screen.getByRole('link', { name: /Opening goal/ }))
  expect(audio.pause).toHaveBeenCalledTimes(1)
  expect(audio.getAttribute('src')).toBeNull()
  await act(async () => { cancelPlay(new DOMException('Playback stopped', 'AbortError')) })
  expect(screen.getByRole('button', { name: /Play live radio/ })).toBeTruthy()
  expect(screen.queryByText('Radio unavailable in this browser')).toBeNull()
})

it('keeps media controls on pause, resumes the same stream and removes handlers on stop', async () => {
  const handlers: Record<string, (() => void) | null> = {}
  const media = {
    metadata: null as MediaMetadata | null,
    playbackState: 'none',
    setActionHandler: (name: string, fn: () => void) => { handlers[name] = fn },
  }
  Object.defineProperty(navigator, 'mediaSession', { configurable: true, value: media })
  Object.defineProperty(window, 'MediaMetadata', { configurable: true,
    value: class { constructor(data: object) { Object.assign(this, data) } } })
  try {
    const { rerender } = render(<><GameRadioBar /><GameRadioButton {...props} away="CHI" home="ANA" /></>)
    fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
    const audio = lastAudio()
    fireEvent.playing(audio)
    rerender(<><GameRadioBar /><main>Props</main></>)
    expect(media.metadata).toMatchObject({ title: 'CHI at ANA', artist: props.station })
    act(() => handlers.pause!())
    expect(audio.pause).toHaveBeenCalledTimes(1)
    fireEvent.pause(audio)
    expect(media.playbackState).toBe('paused')
    expect(audio.getAttribute('src')).toBe(props.src)
    act(() => handlers.play!())
    fireEvent.playing(audio)
    expect(lastAudio()).toBe(audio)
    expect(media.playbackState).toBe('playing')
    act(() => handlers.stop!())
    expect(media.metadata).toBeNull()
    expect(handlers).toEqual({ play: null, pause: null, stop: null })
  } finally {
    Reflect.deleteProperty(navigator, 'mediaSession')
    Reflect.deleteProperty(window, 'MediaMetadata')
  }
})

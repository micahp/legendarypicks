import { act, fireEvent, render, screen } from '@testing-library/react'
import GameRadioButton from './GameRadioButton'
import { ClipLink } from '../Game/Highlights'

const props = { src: 'https://example.test/radio', team: 'CHI', station: 'Blackhawks radio' }

beforeEach(() => {
  jest.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
  jest.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  jest.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
})

afterEach(() => jest.restoreAllMocks())

it('releases the stream when leaving the game view', () => {
  const { container, unmount } = render(<GameRadioButton {...props} />)
  const audio = container.querySelector('audio')!
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  expect(audio.getAttribute('src')).toBe(props.src)

  unmount()
  expect(audio.pause).toHaveBeenCalledTimes(1)
  expect(audio.getAttribute('src')).toBeNull()
  expect(audio.load).toHaveBeenCalledTimes(1)
})

it('stops a stream on page exit and returns the control to Play', () => {
  const { container } = render(<GameRadioButton {...props} />)
  const audio = container.querySelector('audio')!
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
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
  const { container } = render(<>
    <GameRadioButton {...props} />
    <ClipLink clip={{ id: 'goal', title: 'Opening goal', url: 'https://example.test/goal', playId: null }} />
  </>)
  const audio = container.querySelector('audio')!
  fireEvent.click(screen.getByRole('button', { name: /Play live radio/ }))
  expect(screen.getByText('Connecting…')).toBeTruthy()

  fireEvent.click(screen.getByRole('link', { name: /Opening goal/ }))
  expect(audio.pause).toHaveBeenCalledTimes(1)
  expect(audio.getAttribute('src')).toBeNull()
  await act(async () => { cancelPlay(new DOMException('Playback stopped', 'AbortError')) })
  expect(screen.getByRole('button', { name: /Play live radio/ })).toBeTruthy()
  expect(screen.queryByText('Radio unavailable in this browser')).toBeNull()
})

import { fireEvent, render, screen } from '@testing-library/react'
import GameRadioButton from './GameRadioButton'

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

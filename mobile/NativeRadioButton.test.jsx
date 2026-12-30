import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import NativeRadioButton, { RadioProvider, RadioBar, gameRadio } from './NativeRadioButton';
import { setAudioModeAsync } from 'expo-audio';

const mockPlay = jest.fn();
const mockRelease = jest.fn();
jest.mock('expo-audio', () => ({
  setAudioModeAsync: jest.fn(),
  useAudioPlayer() {
    const React = require('react');
    const player = React.useMemo(() => ({
      replace(stream) { this.stream = stream; },
      play() { mockPlay(this.stream); },
    }), []);
    React.useEffect(() => () => mockRelease(player.stream), [player]);
    return player;
  },
  useAudioPlayerStatus: () => ({ isLoaded: true, playing: true }),
}), { virtual: true });
jest.mock('react-native', () => ({
  View: ({ children }) => <div>{children}</div>, Text: ({ children }) => <span>{children}</span>,
  Pressable: ({ accessibilityLabel, onPress, children }) =>
    <button aria-label={accessibilityLabel} onClick={onPress}>{children}</button>,
}), { virtual: true });
jest.mock('./ui', () => ({ Theme: require('react').createContext({}) }));
jest.mock('./themed', () => ({ themedSheet: styles => () => styles }));

const ducks = gameRadio('nhl', { abbrev: 'ANA' });
const oilers = gameRadio('nhl', { abbrev: 'EDM' });
it('matches detail snapshots and score rows to the same home station', () => {
  const strength = { 'Anaheim Ducks': { abbrev: 'ANA' } };
  expect(gameRadio('nhl', { name: 'Anaheim Ducks' }, { name: 'EDM' }, strength)).toEqual(ducks);
  expect(gameRadio('nhl', { name: 'ANA' })).toEqual(ducks);
});

function Shell({ station }) {
  return <RadioProvider>
    {station ? <NativeRadioButton live stream={station.stream} station={station.display} /> : <main>Props</main>}
    <RadioBar />
  </RadioProvider>;
}

it('keeps the same stream when a row disappears and releases it on Stop', async () => {
  const { rerender } = render(<Shell station={ducks} />);
  await act(async () => { fireEvent.click(screen.getByRole('button')); });
  rerender(<Shell />);
  expect(screen.getByText(ducks.display)).toBeTruthy();
  expect(mockRelease).not.toHaveBeenCalled();
  rerender(<Shell station={ducks} />);
  expect(screen.getByLabelText('Stop live radio, ' + ducks.display)).toBeTruthy();
  expect(mockPlay.mock.calls).toEqual([[ducks.stream]]);
  fireEvent.click(screen.getByLabelText('Stop live radio'));
  expect(mockRelease).toHaveBeenCalledWith(ducks.stream);
});

it('ignores a delayed audio setup after another game takes over', async () => {
  mockPlay.mockClear();
  let finish;
  setAudioModeAsync.mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  const { rerender } = render(<Shell station={ducks} />);
  fireEvent.click(screen.getByRole('button'));
  rerender(<Shell station={oilers} />);
  await act(async () => { fireEvent.click(screen.getByLabelText(/Play live radio/)); });
  await act(async () => finish());
  expect(mockPlay.mock.calls).toEqual([[oilers.stream]]);
});

import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import NativeRadioButton, { RadioProvider, RadioBar, gameRadio } from './NativeRadioButton';
import { setAudioModeAsync } from 'expo-audio';

const mockPlay = jest.fn();
const mockLock = jest.fn();
const mockPause = jest.fn();
let mockStatus;
beforeEach(() => {
  jest.clearAllMocks();
  mockStatus = { isLoaded: true, playing: true };
});
const mockRelease = jest.fn();
jest.mock('expo-audio', () => ({
  setAudioModeAsync: jest.fn(),
  useAudioPlayer() {
    const React = require('react');
    const player = React.useMemo(() => ({
      setActiveForLockScreen: mockLock,
      pause: mockPause,
      replace(stream) { this.stream = stream; },
      play() { mockPlay(this.stream); },
    }), []);
    React.useEffect(() => () => mockRelease(player.stream), [player]);
    return player;
  },
  useAudioPlayerStatus: () => mockStatus,
}), { virtual: true });
jest.mock('react-native', () => ({
  View: ({ children }) => <div>{children}</div>, Text: ({ children }) => <span>{children}</span>,
  Pressable: ({ accessibilityLabel, onPress, children }) =>
    <button aria-label={accessibilityLabel} onClick={onPress}>{children}</button>,
}), { virtual: true });
jest.mock('./ui', () => ({ Theme: require('react').createContext({}) }));
jest.mock('./themed', () => ({ themedSheet: styles => () => styles }));

const ducks = gameRadio('nhl', { abbrev: 'ANA' }, { abbrev: 'EDM' });
const oilers = gameRadio('nhl', { abbrev: 'EDM' });
it('matches detail snapshots and score rows to the same home station', () => {
  const strength = { 'Anaheim Ducks': { abbrev: 'ANA' } };
  expect(gameRadio('nhl', { name: 'Anaheim Ducks' }, { name: 'EDM' }, strength)).toEqual(ducks);
  expect(gameRadio('nhl', { name: 'ANA' }, { name: 'EDM' })).toEqual(ducks);
});

function Shell({ station }) {
  return <RadioProvider>
    {station ? <NativeRadioButton live radio={station} /> : <main>Props</main>}
    <RadioBar />
  </RadioProvider>;
}

it('keeps the same stream when a row disappears and releases it on Stop', async () => {
  const { rerender } = render(<Shell station={ducks} />);
  await act(async () => { fireEvent.click(screen.getByRole('button')); });
  rerender(<Shell />);
  expect(screen.getByText('EDM at ANA')).toBeTruthy();
  expect(setAudioModeAsync).toHaveBeenCalledWith({
    playsInSilentMode: true, shouldPlayInBackground: true, interruptionMode: 'doNotMix',
  });
  expect(mockLock).toHaveBeenCalledWith(true, {
    title: 'EDM at ANA', artist: 'Ducks radio', albumTitle: 'Legendary Picks',
    artworkUrl: 'https://a.espncdn.com/i/teamlogos/nhl/500/ana.png',
  }, { isLiveStream: true });
  expect(mockLock.mock.invocationCallOrder[0]).toBeLessThan(mockPlay.mock.invocationCallOrder[0]);
  expect(mockRelease).not.toHaveBeenCalled();
  rerender(<Shell station={ducks} />);
  expect(screen.getByLabelText('Stop live radio, ' + ducks.display)).toBeTruthy();
  expect(mockPlay.mock.calls).toEqual([[ducks.stream]]);
  fireEvent.click(screen.getByLabelText('Stop live radio'));
  expect(mockLock.mock.calls).toHaveLength(2);
  expect(mockLock).toHaveBeenLastCalledWith(false);
  expect(mockPause).toHaveBeenCalledTimes(1);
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
  expect(mockLock.mock.calls).toEqual([[true, oilers.metadata, { isLiveStream: true }]]);
});

it('uses the visiting team artwork when only the visiting station is available', () => {
  const station = gameRadio('mlb', { abbrev: 'BAL' }, { abbrev: 'NYY' });
  expect(station.metadata.title).toBe('NYY at BAL');
  expect(station.metadata.artworkUrl).toMatch(/\/mlb\/500\/nyy\.png$/);
});

it('has HTTPS artwork for every configured broadcast', () => {
  const table = require('./radio-listen.json');
  for (const [league, teams] of Object.entries(table)) {
    for (const [abbrev, station] of Object.entries(teams)) {
      if (!station.stream) continue;
      const radio = gameRadio(league, { abbrev });
      expect(radio.stream).toBe(station.stream);
      expect(radio.metadata.artworkUrl).toMatch(/^https:\/\//);
    }
  }
});

it('retains controls on remote pause, replaces them on switch and clears them on failure', async () => {
  const { rerender } = render(<Shell station={ducks} />);
  await act(async () => { fireEvent.click(screen.getByRole('button')); });
  mockStatus = { isLoaded: true, playing: false };
  rerender(<Shell station={oilers} />);
  expect(screen.getByText(/Paused/)).toBeTruthy();
  expect(mockLock).toHaveBeenCalledTimes(1);
  await act(async () => { fireEvent.click(screen.getByLabelText(/Play live radio/)); });
  expect(mockLock.mock.calls.map(([active]) => active)).toEqual([true, false, true]);
  mockStatus = { error: 'offline' };
  rerender(<Shell />);
  expect(mockLock).toHaveBeenLastCalledWith(false);
  expect(screen.getByText(/Stream unavailable/)).toBeTruthy();
});

// Loading previews follow the web's rules (AGENTS.md, docs/AGENTS-REFERENCE.md §2):
// a preview keeps the real card's footprint, its bars are zinc-800 on a zinc-900
// card, and it pulses the way Tailwind's animate-pulse does. No spinner, no fake numbers.
const SKELETON_COLOR = '#27272a'; // zinc-800, the web's skeleton fill
const PULSE = { from: 1, to: 0.5, durationMs: 2000 }; // animate-pulse: opacity 1 → .5 → 1 over 2s

// What a section shows. 'loading' only when nothing has arrived yet; a refresh
// keeps the data already on screen, the way the web keeps a card in place.
function sectionState({ hasData, pending, failed }) {
  if (hasData) return 'ready';
  if (pending) return 'loading';
  if (failed) return 'error';
  return 'empty';
}

module.exports = { SKELETON_COLOR, PULSE, sectionState };

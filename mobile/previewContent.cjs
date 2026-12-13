// SAMPLE CONTENT for the For You home. None of this comes from the API yet:
// there is no follow graph, no community or affiliation data and no story picker.
// Every screen that shows it labels it as a preview. Replace each block with a
// real endpoint as it ships, and delete this file when the last one is gone.

// The scope chips. Only Today filters anything; the rest show a preview note.
const SAMPLE_SCOPES = [
  { id: 'today', label: 'Today', live: true },
  { id: 'following', label: 'Following', live: false },
  { id: 'houston', label: 'Houston', live: false },
  { id: 'ut', label: 'UT Austin', live: false },
  { id: 'texas', label: 'Texas', live: false },
];

// "Your people" shelf. Fixed sample until follows exist.
const SAMPLE_PEOPLE = [
  { id: 'jordy-reyes', initials: 'JR', name: 'Jordy Reyes', note: 'Alief' },
  { id: 'jarrett-allen', initials: 'JA', name: 'Jarrett Allen', note: 'Houston' },
  { id: 'charles-oliveira', initials: 'CO', name: 'Charles Oliveira', note: 'UFC' },
];

// One Discover card. The reason line is the point: every suggestion says why it was picked.
const SAMPLE_DISCOVER = {
  reason: 'Because you grew up in Alief',
  title: 'From Alief to the Dynamo',
  why: 'When this is live, Discover suggests one person a day from a place or school you chose to represent, and always says which one.',
};

// The community boards a lineup will appear on. Ranks stay empty until scoring exists.
const SAMPLE_BOARDS = [
  { id: 'everyone', label: 'Everyone' },
  { id: 'texas', label: 'Texas' },
  { id: 'houston', label: 'Houston' },
  { id: 'alief', label: 'Alief' },
  { id: 'ut', label: 'UT alumni' },
];

module.exports = { SAMPLE_SCOPES, SAMPLE_PEOPLE, SAMPLE_DISCOVER, SAMPLE_BOARDS };

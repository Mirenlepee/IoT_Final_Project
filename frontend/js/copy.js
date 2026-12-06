// Every word the player reads lives here, so the UI can be translated or
// reworded without touching the screens. The API sends no copy (see
// docs/api-contract.md): it sends ids, and this file turns them into text.
// Wording of the questions and the Easy-level hints: docs/game-design.md.

export const PROMPTS = {
  light: 'How bright is it here right now?',
  temperature: 'What is the air temperature here?',
  humidity: 'How humid is the air right now?',
  distance_object: 'How far is the object in front of the station?',
  distance_you: 'Stand in front of the sensor. How far away are you?',
};

// Easy level only. Keyed by quantity because both distance questions share them.
export const HINTS = {
  light: [
    'Street at night: about 10 lux',
    'Office: about 500 lux',
    'Overcast day: 1 000 to 10 000 lux',
    'Shade on a sunny day: 10 000 to 25 000 lux',
    'Direct sun: about 100 000 lux',
  ],
  temperature: ['Fridge: about 4 °C', 'Mild spring day: about 18 °C', 'Hot summer day: about 32 °C'],
  humidity: [
    'Dry, sunny afternoon: about 30%',
    'Typical day in Bilbao: about 70%',
    'Fog or rain: about 95%',
  ],
  distance: ['One adult step: about 70 cm', 'Door height: about 200 cm'],
};

// Short names, for the round-by-round list of the results.
export const QUESTION_NAMES = {
  light: 'Light',
  temperature: 'Temperature',
  humidity: 'Humidity',
  distance_object: 'Distance to the object',
  distance_you: 'Distance to you',
};

export const DIFFICULTIES = [
  { id: 'easy', name: 'Easy', detail: '3 questions, with reference values' },
  { id: 'normal', name: 'Normal', detail: '4 questions' },
  { id: 'hard', name: 'Hard', detail: '5 questions, tighter scoring' },
];

export const LEVEL_NAMES = Object.fromEntries(DIFFICULTIES.map((level) => [level.id, level.name]));

// Filters of the leaderboard; the ids are the query values of the API.
export const SCOPES = [{ id: 'all', name: 'All parks' }, { id: 'spot', name: 'This park' }];
export const PERIODS = [{ id: 'all_time', name: 'All time' }, { id: 'today', name: 'Today' }];

// A game of the history that has no score.
export const UNFINISHED = { in_progress: 'In progress', abandoned: 'Not finished' };

export const streakText = (streak) => `Streak: ${streak} ${streak === 1 ? 'hit' : 'hits'} in a row`;

export const VERDICTS = {
  whisperer: { title: 'Nature Whisperer!', detail: 'Almost exactly right. Bonus points.' },
  hit: { title: 'Nice guess', detail: 'Close enough to count as a hit.' },
  miss: { title: 'Not this time', detail: 'Too far off to count as a hit.' },
  void: {
    title: 'No reading this time',
    detail: 'The station could not measure this one. No points, and your streak is safe.',
  },
};

export const CONDITIONS = {
  good: 'Good for a walk',
  fair: 'Fair for a walk',
  poor: 'Poor for a walk',
  unknown: 'no walk verdict, the station has no recent readings',
};

// The map of play spots (#34). `short` fits in a marker, `long` in the list. The
// long text always contains the short one: a marker is named with the long text,
// and the name of a control has to include the words it shows (WCAG 2.5.3).
export const SPOT_LEVELS = {
  good: { short: 'Good', long: 'Good for a walk' },
  fair: { short: 'Fair', long: 'Fair for a walk' },
  poor: { short: 'Poor', long: 'Poor for a walk' },
  unknown: { short: 'No data', long: 'No data right now' },
};

/** Turns an ApiError into what the player should read: a title and what to do next. */
export function describeError(error, context = {}) {
  switch (error.code) {
    case 'network_error':
      return {
        title: 'Can’t reach the station',
        detail: 'Check that your phone is connected to the station’s Wi-Fi, then try again.',
      };
    case 'timeout':
      return {
        title: 'The station is taking too long',
        detail: 'Wait a moment and try again.',
      };
    case 'invalid_guess': {
      const { min, max, step } = error.details ?? context;
      return {
        title: 'That guess doesn’t fit',
        detail:
          min === undefined
            ? 'Check the number and try again.'
            : `Enter a value between ${min} and ${max}, in steps of ${step}.`,
      };
    }
    case 'validation_error':
      return error.details?.field === 'nickname'
        ? { title: 'Check your nickname', detail: NICKNAME_RULE }
        : { title: 'Check what you entered', detail: 'Something is not valid. Try again.' };
    case 'session_not_found':
    case 'session_expired':
      return {
        title: 'That game is over',
        detail: 'A game lasts 15 minutes. Start a new one to keep playing.',
      };
    case 'map_unavailable':
      return {
        title: 'The map could not load',
        detail: 'The list of spots below has the same information.',
      };
    case 'internal_error':
    case 'http_error':
      return {
        title: 'The station had a problem',
        detail: 'Try again. If it keeps happening, tell the station keeper.',
      };
    default:
      return { title: 'Something went wrong', detail: 'Try again.' };
  }
}

export const NICKNAME_RULE = 'Use 3 to 16 letters, numbers, _ or -.';

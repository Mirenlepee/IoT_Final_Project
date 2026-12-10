// Entry point: decides which screen to show and moves between them.
//
//   start ─► question ─► reveal ─► question … ─► reveal ─► results ─► start
//
// The leaderboard, "My games" and the map of spots open from the start and the
// results screens, and "Back" returns to the one they came from.
//
// The screens (js/views/) only build DOM and call `actions`; everything that
// talks to the API or changes screen happens here.

import * as api from './api.js';
import { config } from './config.js';
import { h } from './dom.js';
import { memory } from './storage.js';
import { historyView } from './views/history.js';
import { leaderboardView } from './views/leaderboard.js';
import { mapView } from './views/map.js';
import { actionBar, errorBanner, loadingScreen, screen } from './views/parts.js';
import { questionView } from './views/question.js';
import { revealView } from './views/reveal.js';
import { startView } from './views/start.js';
import { summaryView } from './views/summary.js';

const app = document.getElementById('app');

// The game in progress. `results` has one entry per round already played; after
// a reload the API does not give back the individual rounds until the game is
// over, so those entries are null and the trail just shows them as answered.
const game = { session: null, results: [] };

function show(screenElement) {
  app.replaceChildren(screenElement);
  window.scrollTo(0, 0);
  // Moving the focus to the heading makes screen readers announce the new screen.
  app.querySelector('h1')?.focus({ preventScroll: true });
}

function roundsPlayed(session) {
  return session.status === 'finished' ? session.rounds_total : session.round - 1;
}

function setSession(session) {
  game.session = session;
  game.results = Array.from({ length: roundsPlayed(session) }, (_, i) => game.results[i] ?? null);
  // Kept after the last round too, so reloading the results screen shows it again.
  // "Play again" is what forgets it.
  memory.sessionId = session.id;
}

function showStart(notice) {
  game.session = null;
  game.results = [];
  show(startView({ notice }, actions));
}

function showQuestion() {
  show(questionView({ session: game.session, results: game.results }, actions));
}

function showReveal(result) {
  show(revealView({ session: game.session, result, results: game.results }, actions));
}

function showSummary() {
  show(summaryView({ session: game.session }, actions));
}

/** Back to the start after a game that can no longer be continued. */
function restart(error) {
  memory.sessionId = null;
  showStart(error);
}

/** Loads the session the API has, and shows the screen it is on. */
async function resume(id) {
  setSession(await api.getSession(id));
  if (game.session.status === 'finished') showSummary();
  else showQuestion();
}

const actions = {
  async start({ nickname, difficulty }) {
    const session = await api.startSession({ nickname, difficulty });
    // The API returns the nickname as stored (the first spelling ever used).
    memory.nickname = session.nickname;
    memory.difficulty = difficulty;
    game.results = [];
    setSession(session);
    showQuestion();
  },

  async guess(value) {
    const { session } = game;
    try {
      const reply = await api.submitGuess(session.id, { question: session.question.id, value });
      game.results.push(reply.result);
      setSession(reply.session);
      showReveal(reply.result);
    } catch (error) {
      // The screen was out of date (a double tap, another tab): ask the API where we are.
      if (['question_mismatch', 'session_finished'].includes(error.code)) return resume(session.id);
      if (['session_expired', 'session_not_found'].includes(error.code)) return restart(error);
      throw error; // network, timeout, invalid_guess…: the question screen explains it
    }
  },

  next() {
    if (game.session.status === 'finished') showSummary();
    else showQuestion();
  },

  playAgain() {
    memory.sessionId = null;
    showStart();
  },

  openLeaderboard() {
    show(leaderboardView({ nickname: memory.nickname }, actions));
  },

  openHistory() {
    show(historyView({ nickname: memory.nickname }, actions));
  },

  openMap() {
    show(mapView({}, actions));
  },

  // There is a game in memory on the results screen, and none on the start screen.
  back() {
    if (game.session) showSummary();
    else showStart();
  },

  loadConditions: () => api.getConditions(),
  loadLeaderboard: (query) => api.getLeaderboard(query),
  loadHistory: (nickname) => api.getHistory(nickname),
  loadSpots: () => api.getSpots(),
  loadExternal: (spot) => api.getExternal(spot),
};

async function boot() {
  const id = memory.sessionId;
  if (!id) return showStart();

  show(loadingScreen('Reopening your game…'));
  try {
    await resume(id);
  } catch (error) {
    if (['session_expired', 'session_not_found'].includes(error.code)) return restart(error);
    show(screen({
      body: [
        h('h1', { class: 'title', tabindex: '-1' }, 'Couldn’t reopen your game'),
        errorBanner(error),
      ],
      actions: actionBar(
        h('button', { type: 'button', class: 'btn btn--primary', onClick: boot }, 'Try again'),
        h('button', { type: 'button', class: 'btn btn--quiet', onClick: () => actions.playAgain() },
          'Start a new game')),
    }));
  }
}

// Make it obvious when the numbers are not coming from the station.
if (config.useMock) {
  // An <aside>, so that axe does not report text outside every landmark.
  app.before(h('aside', { class: 'mock-badge', 'aria-label': 'Warning' }, 'Mock data, not from the station'));
}

boot();

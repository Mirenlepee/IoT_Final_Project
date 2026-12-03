// "My games" screen: the Nature Whisperer badge, the player's records and their
// latest games. The player is whoever last started a game on this phone; there
// are no accounts, only nicknames (docs/game-design.md, Players).

import { LEVEL_NAMES, UNFINISHED } from '../copy.js';
import { h, icon } from '../dom.js';
import { formatDate, formatNumber } from '../format.js';
import { actionBar, errorBanner, row, screen, whispererMark } from './parts.js';

function badge(count) {
  return h('div', { class: 'badge' },
    icon('star'),
    h('div', {},
      h('p', { class: 'badge__title' }, 'Nature Whisperer'),
      h('p', {}, `${formatNumber(count)} near-perfect ${count === 1 ? 'guess' : 'guesses'}`)));
}

function gameRow(game) {
  const finished = game.status === 'finished';

  return h('li', { class: 'round' },
    icon(finished ? 'check' : 'dash'),
    h('div', { class: 'round__text' },
      h('span', { class: 'round__name' },
        `${LEVEL_NAMES[game.difficulty]}, ${formatDate(game.started_at)}`),
      h('span', { class: 'round__detail' }, game.spot.name),
      finished && h('span', { class: 'round__detail' }, `Best streak: ${formatNumber(game.best_streak)}`),
      finished && game.whisperer_count > 0 && whispererMark(game.whisperer_count)),
    finished
      ? h('span', { class: 'round__points' }, formatNumber(game.total),
          h('span', { class: 'visually-hidden' }, ' points'))
      : h('span', { class: 'round__status' }, UNFINISHED[game.status]));
}

/** What the History of docs/api-contract.md looks like on screen. */
function content(history) {
  if (history.sessions.length === 0) {
    return [h('p', {}, 'No games yet. Play one and it will show up here.')];
  }
  return [
    history.whisperer_count > 0
      ? badge(history.whisperer_count)
      : h('p', { class: 'lead' }, 'Guess almost exactly to earn the Nature Whisperer badge.'),
    h('dl', { class: 'rows' },
      row('Games finished', formatNumber(history.games_finished)),
      row('Best score', formatNumber(history.best_total)),
      row('Best streak', formatNumber(history.best_streak))),
    h('h2', { class: 'subtitle' }, 'Latest games'),
    h('ol', { class: 'rounds' }, history.sessions.map(gameRow)),
  ];
}

/**
 * @param nickname  who plays on this phone, or '' if nobody has yet
 * @param actions.loadHistory(nickname)  GET /api/players/{nickname}/history
 * @param actions.back()
 */
export function historyView({ nickname }, actions) {
  const results = h('div', { class: 'stack', 'aria-live': 'polite' });

  async function load() {
    results.replaceChildren(h('p', { class: 'lead' }, 'Loading your games…'));
    try {
      const history = await actions.loadHistory(nickname);
      results.replaceChildren(...content(history));
    } catch (error) {
      results.replaceChildren(errorBanner(error, { onRetry: load }));
    }
  }

  if (nickname) load();
  else results.replaceChildren(h('p', {}, 'Play a game and it will show up here.'));

  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, 'My games'),
      nickname && h('p', { class: 'lead' }, `Playing as ${nickname}`),
      results,
    ],
    actions: actionBar(
      h('button', { type: 'button', class: 'btn btn--primary', onClick: () => actions.back() }, 'Back')),
  });
}

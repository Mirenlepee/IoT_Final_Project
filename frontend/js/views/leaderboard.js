// Leaderboard screen: the best game of each player, in every park or in this one,
// since the start or today. The API sorts and cuts (docs/api-contract.md); this
// asks again on every visit, so a game that has just finished is already there.

import { LEVEL_NAMES, PERIODS, SCOPES } from '../copy.js';
import { h } from '../dom.js';
import { formatNumber } from '../format.js';
import { actionBar, errorBanner, screen, segmented, whispererMark } from './parts.js';

function entryRow(entry, mine) {
  return h('li', { class: mine ? 'entry entry--me' : 'entry' },
    h('span', { class: 'entry__position' },
      h('span', { class: 'visually-hidden' }, 'Position '), entry.position),
    h('div', { class: 'round__text' },
      h('span', { class: 'round__name' }, entry.nickname, mine && ' (you)'),
      h('span', { class: 'round__detail' }, LEVEL_NAMES[entry.difficulty]),
      entry.whisperer_count > 0 && whispererMark(entry.whisperer_count)),
    h('span', { class: 'round__points' }, formatNumber(entry.total),
      h('span', { class: 'visually-hidden' }, ' points')));
}

/** The top of the view, and the player's own row below it when they are not in it. */
function ranking({ entries, me, spot }, nickname) {
  const isMe = (entry) => me !== null && entry.position === me.position;
  const outside = me !== null && !entries.some(isMe);

  return [
    spot && h('p', { class: 'lead' }, spot.name),
    entries.length === 0
      ? h('p', {}, 'No finished games here yet. Be the first!')
      : h('ol', { class: 'ranking' }, entries.map((entry) => entryRow(entry, isMe(entry)))),
    outside && h('h2', { class: 'subtitle' }, 'Your place'),
    outside && h('ol', { class: 'ranking' }, entryRow(me, true)),
    me === null && nickname && entries.length > 0 &&
      h('p', { class: 'lead' }, `${nickname} has no finished game in this list yet.`),
  ].filter(Boolean);
}

/**
 * @param nickname  who plays on this phone, or '' if nobody has yet
 * @param actions.loadLeaderboard({ scope, period, nickname })  GET /api/leaderboard
 * @param actions.back()
 */
export function leaderboardView({ nickname }, actions) {
  const query = { scope: 'all', period: 'all_time', nickname };
  const results = h('div', { class: 'stack', 'aria-live': 'polite' });
  let latest = 0;

  async function load() {
    // Two quick taps on the filters must not leave the older answer on screen.
    const request = ++latest;
    results.replaceChildren(h('p', { class: 'lead' }, 'Loading the leaderboard…'));
    try {
      const board = await actions.loadLeaderboard({ ...query });
      if (request === latest) results.replaceChildren(...ranking(board, nickname));
    } catch (error) {
      if (request === latest) results.replaceChildren(errorBanner(error, { onRetry: load }));
    }
  }

  const filter = (key, label, options) => segmented({
    label,
    name: key,
    options,
    value: query[key],
    onChange: (value) => {
      query[key] = value;
      load();
    },
  });

  load();

  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, 'Leaderboard'),
      filter('scope', 'Where', SCOPES),
      filter('period', 'When', PERIODS),
      results,
    ],
    actions: actionBar(
      h('button', { type: 'button', class: 'btn btn--primary', onClick: () => actions.back() }, 'Back')),
  });
}

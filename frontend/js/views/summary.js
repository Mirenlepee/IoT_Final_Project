// Results screen: the total of the session, how each round went and where the
// player stands, with the way to the full leaderboard and history.

import { QUESTION_NAMES } from '../copy.js';
import { h, icon } from '../dom.js';
import { formatNumber, formatValue } from '../format.js';
import { actionBar, row, scoreLinks, screen } from './parts.js';

function iconFor(round) {
  if (round.void) return 'dash';
  if (round.whisperer) return 'star';
  return round.hit ? 'check' : 'cross';
}

/**
 * @param session  a finished Session (`summary` is set)
 * @param actions.playAgain()
 * @param actions.loadLeaderboard({ nickname })  GET /api/leaderboard → { me }
 * @param actions.openLeaderboard(), actions.openHistory()
 */
export function summaryView({ session }, actions) {
  const { summary } = session;

  const rank = h('p', { class: 'rank', role: 'status' }, 'Looking up your place…');
  actions.loadLeaderboard({ nickname: session.nickname }).then(
    ({ me }) => {
      rank.textContent = me
        ? `You are number ${me.position} on the leaderboard.`
        : 'Your score is not on the leaderboard yet.';
    },
    () => { rank.textContent = 'The leaderboard is not available right now.'; },
  );

  const rounds = summary.rounds.map((round) =>
    h('li', { class: 'round' },
      icon(iconFor(round)),
      h('div', { class: 'round__text' },
        h('span', { class: 'round__name' }, QUESTION_NAMES[round.question]),
        h('span', { class: 'round__detail' }, round.void
          ? 'The station could not measure this'
          : `You said ${formatValue(round.guess, round.unit)}, it was ${formatValue(round.actual, round.unit)}`)),
      h('span', { class: 'round__points' }, `+${round.points}`)));

  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, 'Your results'),
      h('p', { class: 'lead' }, `${session.nickname} at ${session.spot.name}`),

      h('p', { class: 'total' }, formatNumber(summary.total), h('span', { class: 'total__unit' }, ' points')),
      rank,
      scoreLinks(actions),

      h('dl', { class: 'rows' },
        row('Nature Whisperer rounds', formatNumber(summary.whisperer_count)),
        row('Best streak', formatNumber(summary.best_streak))),

      h('h2', { class: 'subtitle' }, 'Round by round'),
      h('ol', { class: 'rounds' }, rounds),
    ],
    actions: actionBar(
      h('button', { type: 'button', class: 'btn btn--primary', onClick: () => actions.playAgain() },
        'Play again')),
  });
}

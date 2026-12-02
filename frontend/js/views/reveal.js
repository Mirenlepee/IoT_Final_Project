// Reveal screen: your guess against the real value, and what it scored.

import { CONDITIONS, VERDICTS } from '../copy.js';
import { h, icon } from '../dom.js';
import { formatNumber, formatValue } from '../format.js';
import { actionBar, screen, trail } from './parts.js';

const ICON_OF = { whisperer: 'star', hit: 'check', miss: 'cross', void: 'dash' };
const CONDITIONS_ICON = { good: 'check', fair: 'dash', poor: 'cross', unknown: 'dash' };

function kindOf(result) {
  if (result.void) return 'void';
  if (result.whisperer) return 'whisperer';
  return result.hit ? 'hit' : 'miss';
}

/** "You were 1 °C off." in words, since the numbers sit side by side above it. */
function distanceText(result) {
  const difference = Math.abs(result.guess - result.actual);
  return difference < 0.05
    ? 'Spot on.'
    : `You were ${formatValue(difference, result.unit)} off.`;
}

/** A value for the big blocks: the number large, its unit smaller beside it, so "100,000 lux" fits. */
function bigValue(value, unit) {
  return [
    h('span', { class: 'versus__number' }, formatNumber(value)),
    h('span', { class: 'versus__unit' }, unit),
  ];
}

/** One row of the scoring breakdown. */
function row(label, value, { strong = false } = {}) {
  return h('div', { class: strong ? 'row row--strong' : 'row' },
    h('dt', {}, label), h('dd', {}, value));
}

/**
 * @param session  Session returned with the result (already points to the next question)
 * @param result   RoundResult of docs/api-contract.md
 * @param results  every RoundResult played so far, this one included
 * @param actions.next()            go on to the next question or the results
 * @param actions.loadConditions()  GET /api/conditions
 */
export function revealView({ session, result, results }, actions) {
  const kind = kindOf(result);
  const verdict = VERDICTS[kind];
  const finished = session.status === 'finished';

  // The verdict on the walk is extra information: it appears when it arrives
  // and its failure never hides the score.
  const conditions = h('p', { class: 'conditions', role: 'status' }, 'Checking conditions…');
  actions.loadConditions().then(
    (reply) => {
      // A level this screen does not know reads as unknown, never as "undefined".
      const level = reply.level in CONDITIONS ? reply.level : 'unknown';
      conditions.className = `conditions conditions--${level}`;
      conditions.replaceChildren(icon(CONDITIONS_ICON[level]), `Right now: ${CONDITIONS[level]}`);
    },
    () => {
      conditions.className = 'conditions';
      conditions.textContent = 'Walk conditions are not available right now.';
    },
  );

  // The points come first: on a small phone the bottom of this screen sits
  // behind the button bar, and the score is what the player came for.
  const scoring = result.void
    ? [row('Points this round', '0', { strong: true })]
    : [
        row('Points this round', `+${result.points}`, { strong: true }),
        row('Accuracy', `${result.base_score} of 100`),
        result.multiplier !== 1 && row('Streak bonus', `×${formatNumber(result.multiplier)}`),
        result.bonus > 0 && row('Nature Whisperer bonus', `+${result.bonus}`),
      ];

  return screen({
    header: [
      h('div', { class: 'meta' },
        h('span', {}, `Question ${results.length} of ${session.rounds_total}`),
        h('span', {}, `${formatNumber(session.total)} points`)),
      trail({ total: session.rounds_total, results, current: null }),
    ],
    body: [
      h('h1', { class: `title verdict verdict--${kind}`, tabindex: '-1' },
        icon(ICON_OF[kind]), verdict.title),
      // The title already says how it went; only a void round needs explaining.
      result.void && h('p', { class: 'lead' }, verdict.detail),

      !result.void && [
        h('dl', { class: 'versus' },
          h('div', {}, h('dt', {}, 'You guessed'), h('dd', {}, bigValue(result.guess, result.unit))),
          h('div', {}, h('dt', {}, 'The station measured'),
            h('dd', {}, bigValue(result.actual, result.unit)))),
        h('p', { class: 'distance' }, distanceText(result)),
        // The waymark fills up to the accuracy score, so closeness is seen, not only read.
        h('div', {
          class: `stripe stripe--${kind}`, role: 'img',
          'aria-label': `Accuracy: ${result.base_score} out of 100`,
        }, h('div', { class: 'stripe__fill', style: { '--fill': `${result.base_score}%` } })),
      ],

      h('dl', { class: 'rows' }, scoring),
      result.streak > 0 && h('p', { class: 'streak' },
        `Streak: ${result.streak} ${result.streak === 1 ? 'hit' : 'hits'} in a row`),
      conditions,
    ],
    actions: actionBar(
      h('button', { type: 'button', class: 'btn btn--primary', onClick: () => actions.next() },
        finished ? 'See my results' : 'Next question')),
  });
}

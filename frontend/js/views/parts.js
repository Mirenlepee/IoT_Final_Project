// Pieces shared by the screens.

import { describeError } from '../copy.js';
import { h, icon } from '../dom.js';
import { formatNumber } from '../format.js';

/**
 * The questions of the session as the stretches of a trail, each painted like a
 * waymark: white over a colour. The colour says how it went; the hidden text
 * says it too, for screen readers.
 *   results  one RoundResult per played round (null when unknown after a reload)
 *   current  index of the question being asked, or null on the reveal screen
 */
export function trail({ total, results, current }) {
  const steps = Array.from({ length: total }, (_, index) => {
    const result = results[index];
    let state = 'todo';
    let label = 'not asked yet';
    if (index < results.length) {
      state = !result ? 'done' : result.void ? 'void' : result.hit ? 'hit' : 'miss';
      label = !result ? 'answered' : result.void ? 'no reading' : result.hit ? 'hit' : 'miss';
    } else if (index === current) {
      state = 'current';
      label = 'current question';
    }
    return h('li', { class: `trail__step trail__step--${state}` },
      h('span', { class: 'visually-hidden' }, `Question ${index + 1}: ${label}`));
  });
  return h('ol', { class: 'trail', 'aria-label': 'Progress' }, steps);
}

/** A problem the player can act on. `role="alert"` makes screen readers read it. */
export function errorBanner(error, { context, onRetry, retryLabel = 'Try again' } = {}) {
  const { title, detail } = describeError(error, context);
  return h('div', { class: 'banner banner--error', role: 'alert' },
    icon('cross'),
    h('div', { class: 'banner__text' },
      h('p', { class: 'banner__title' }, title),
      h('p', {}, detail),
      onRetry && h('button', { type: 'button', class: 'btn btn--quiet btn--small', onClick: onRetry },
        retryLabel)));
}

/**
 * Runs `task` while the button shows `busyLabel` and ignores taps, so a second
 * tap on a slow connection cannot send the same guess twice. Resolves with the
 * task's result; the button comes back whether it worked or not.
 */
export async function withBusy(button, busyLabel, task) {
  const label = button.textContent;
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  button.textContent = busyLabel;
  try {
    return await task();
  } finally {
    button.disabled = false;
    button.removeAttribute('aria-busy');
    button.textContent = label;
  }
}

/** One "label … value" line of a <dl class="rows">. */
export function row(label, value, { strong = false } = {}) {
  return h('div', { class: strong ? 'row row--strong' : 'row' },
    h('dt', {}, label), h('dd', {}, value));
}

/** "★ 2 Nature Whisperer": the near-perfect rounds of a game, next to its score. */
export function whispererMark(count) {
  return h('span', { class: 'mark' }, icon('star'), `${formatNumber(count)} Nature Whisperer`);
}

/**
 * A choice between a few options, side by side. They are radio buttons, so the
 * keyboard and screen readers know them, and the selected one shows without colour.
 * @param options  [{ id, name }]
 */
export function segmented({ label, name, options, value, onChange }) {
  return h('fieldset', { class: 'segmented' },
    h('legend', { class: 'visually-hidden' }, label),
    options.map((option) =>
      h('label', { class: 'choice choice--compact' },
        h('input', {
          type: 'radio', name, value: option.id, checked: option.id === value,
          onChange: () => onChange(option.id),
        }),
        h('span', { class: 'choice__name' }, option.name))));
}

/** The ways into the scores and the map, from the start and the results screens. */
export function scoreLinks(actions) {
  return h('div', { class: 'links' },
    h('button', { type: 'button', class: 'btn btn--quiet', onClick: () => actions.openLeaderboard() },
      'Leaderboard'),
    h('button', { type: 'button', class: 'btn btn--quiet', onClick: () => actions.openHistory() },
      'My games'),
    h('button', { type: 'button', class: 'btn btn--quiet', onClick: () => actions.openMap() },
      'Map of spots'));
}

/** The fixed bar at the bottom of a screen, where a thumb rests. */
export function actionBar(...children) {
  return h('div', { class: 'actions' }, children);
}

/** A whole screen: header, scrolling body, and the action bar. */
export function screen({ header, body, actions }) {
  return h('div', { class: 'screen' },
    header && h('header', { class: 'screen__header' }, header),
    h('main', { class: 'screen__body' }, body),
    actions);
}

export function loadingScreen(message) {
  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, message),
      h('div', { class: 'stripe stripe--loading', role: 'progressbar', 'aria-label': message },
        h('div', { class: 'stripe__fill' })),
    ],
  });
}

// Question screen: read the question, type a number, check it.

import { HINTS, PROMPTS, streakText } from '../copy.js';
import { h } from '../dom.js';
import { formatNumber, formatValue } from '../format.js';
import { actionBar, errorBanner, screen, trail, withBusy } from './parts.js';

/**
 * Which keypad to open. The decimal and numeric keypads of iOS have no minus
 * sign, so a question that accepts negative numbers (temperature) gets the
 * full keyboard instead.
 */
function inputMode(question) {
  if (question.min < 0) return null;
  return question.step < 1 ? 'decimal' : 'numeric';
}

/** The first problem with the typed number, as text for the player, or null. */
function problemWith(value, { min, max, step }) {
  if (Number.isNaN(value)) return 'Enter your guess to continue.';
  if (value < min || value > max) {
    return `Enter a value between ${formatNumber(min)} and ${formatNumber(max)}.`;
  }
  const steps = value / step;
  if (Math.abs(steps - Math.round(steps)) > 1e-9) {
    return step >= 1 ? 'Enter a whole number.' : `Use steps of ${formatNumber(step)}.`;
  }
  return null;
}

/**
 * @param session  Session of docs/api-contract.md, with `question` set
 * @param results  RoundResults of the rounds already played (null where unknown)
 * @param actions.guess(value) resolves when the screen has changed
 */
export function questionView({ session, results }, actions) {
  const question = session.question;
  const feedback = h('div', {});
  const fieldError = h('p', { class: 'field__error', id: 'guess-error' });

  const rangeText = `Between ${formatNumber(question.min)} and ${formatValue(question.max, question.unit)}` +
    (question.step < 1 ? `, in steps of ${formatNumber(question.step)}` : '');

  const input = h('input', {
    id: 'guess', name: 'guess', type: 'number', class: 'input input--number',
    inputmode: inputMode(question), min: question.min, max: question.max, step: question.step,
    required: true, placeholder: '?', autocomplete: 'off',
    'aria-labelledby': 'prompt', 'aria-describedby': 'guess-unit guess-help guess-error',
  });

  const submit = h('button', { type: 'submit', form: 'guess-form', class: 'btn btn--primary' },
    'Check my guess');

  const form = h('form', { id: 'guess-form', novalidate: true, class: 'form' },
    h('div', { class: 'guess' },
      input,
      h('span', { class: 'guess__unit', id: 'guess-unit' }, question.unit)),
    h('p', { class: 'field__help', id: 'guess-help' }, rangeText),
    fieldError);

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    feedback.replaceChildren();
    const value = input.valueAsNumber;
    const problem = problemWith(value, question);
    if (problem) {
      fieldError.textContent = problem;
      input.setAttribute('aria-invalid', 'true');
      input.focus();
      return;
    }
    fieldError.textContent = '';
    input.removeAttribute('aria-invalid');

    try {
      await withBusy(submit, 'Checking…', () => actions.guess(value));
    } catch (error) {
      // The API is the last judge of the input (invalid_guess): the typed value stays.
      feedback.replaceChildren(errorBanner(error, { context: question }));
    }
  });

  return screen({
    header: [
      h('div', { class: 'meta' },
        h('span', {}, `Question ${session.round} of ${session.rounds_total}`),
        h('span', {}, `${formatNumber(session.total)} points`)),
      trail({ total: session.rounds_total, results, current: session.round - 1 }),
    ],
    body: [
      h('h1', { class: 'title', id: 'prompt', tabindex: '-1' }, PROMPTS[question.id]),
      session.streak > 0 && h('p', { class: 'streak' }, streakText(session.streak)),
      form,
      session.hints && h('details', { class: 'hints' },
        h('summary', {}, 'Need a hint?'),
        h('ul', {}, HINTS[question.quantity].map((text) => h('li', {}, text)))),
      feedback,
    ],
    actions: actionBar(submit),
  });
}

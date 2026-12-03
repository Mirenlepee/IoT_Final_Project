// Start screen: nickname and level.

import { DIFFICULTIES, NICKNAME_RULE } from '../copy.js';
import { h } from '../dom.js';
import { memory } from '../storage.js';
import { actionBar, errorBanner, scoreLinks, screen, withBusy } from './parts.js';

// Same rule as the API (docs/game-design.md, Players). The API checks it again.
const NICKNAME = /^[A-Za-z0-9_-]{3,16}$/;

/**
 * @param notice  an ApiError to show on arrival (for example the game timed out)
 * @param actions.start({ nickname, difficulty }) resolves when the game has begun
 * @param actions.openLeaderboard(), actions.openHistory()
 */
export function startView({ notice } = {}, actions) {
  const feedback = h('div', {});
  const fieldError = h('p', { class: 'field__error', id: 'nickname-error' });

  const input = h('input', {
    id: 'nickname', name: 'nickname', type: 'text', class: 'input',
    value: memory.nickname, required: true, maxlength: '16',
    autocomplete: 'nickname', autocapitalize: 'off', autocorrect: 'off', spellcheck: 'false',
    'aria-describedby': 'nickname-help nickname-error',
  });

  const levels = DIFFICULTIES.map((level) =>
    h('label', { class: 'choice' },
      h('input', {
        type: 'radio', name: 'difficulty', value: level.id,
        checked: level.id === memory.difficulty,
      }),
      h('span', { class: 'choice__name' }, level.name),
      h('span', { class: 'choice__detail' }, level.detail)));

  // The button lives in the fixed bottom bar, outside the <form>, so it points
  // to the form with the `form` attribute.
  const submit = h('button', { type: 'submit', form: 'start-form', class: 'btn btn--primary' },
    'Start playing');

  const form = h('form', { id: 'start-form', novalidate: true, class: 'form' },
    h('div', { class: 'field' },
      h('label', { for: 'nickname', class: 'field__label' }, 'Nickname'),
      input,
      h('p', { class: 'field__help', id: 'nickname-help' }, NICKNAME_RULE),
      fieldError),
    h('fieldset', { class: 'field' },
      h('legend', { class: 'field__label' }, 'Level'),
      h('div', { class: 'choices' }, levels)));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    feedback.replaceChildren();
    const nickname = input.value.trim();
    if (!NICKNAME.test(nickname)) {
      fieldError.textContent = NICKNAME_RULE;
      input.setAttribute('aria-invalid', 'true');
      input.focus();
      return;
    }
    fieldError.textContent = '';
    input.removeAttribute('aria-invalid');
    const difficulty = form.elements.difficulty.value;

    try {
      await withBusy(submit, 'Starting…', () => actions.start({ nickname, difficulty }));
    } catch (error) {
      // The screen changes on success, so only failures get here.
      feedback.replaceChildren(errorBanner(error));
    }
  });

  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, 'How well do you know this place?'),
      h('p', { class: 'lead' },
        'Guess what the station is measuring around you, then see the real numbers.'),
      notice && errorBanner(notice),
      feedback,
      form,
      scoreLinks(actions),
    ],
    actions: actionBar(submit),
  });
}

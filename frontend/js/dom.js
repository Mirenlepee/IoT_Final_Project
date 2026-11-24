// Tiny DOM helpers. The UI shows text typed by other players (nicknames on the
// leaderboard), so elements are built with createElement and text nodes and
// never with innerHTML: there is no way to inject markup.

/**
 * h('button', { class: 'btn', onClick: fn }, 'Text', child…) → HTMLElement
 * Props: `class`, `style` (CSS custom properties), `dataset`, `onXxx` listeners,
 * and any attribute. `false`, `null` and `undefined` are skipped, so conditions
 * can be written inline. Children may be strings, nodes or (nested) arrays.
 */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'dataset') Object.assign(el.dataset, value);
    else if (key === 'style') {
      for (const [name, v] of Object.entries(value)) el.style.setProperty(name, v);
    } else if (key.startsWith('on') && typeof value === 'function') {
      el.addEventListener(key.slice(2).toLowerCase(), value);
    } else el.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === undefined || child === null || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

const SVG_NS = 'http://www.w3.org/2000/svg';

// Marks that carry meaning next to the colour, so a result never depends on
// telling green from red in direct sunlight (or on colour vision).
const ICON_PATHS = {
  check: 'M4 12.5l5 5L20 6.5',
  cross: 'M6 6l12 12M18 6L6 18',
  star: 'M12 3.5l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 17l-5.4 3 1.2-6-4.5-4.2 6.1-.7z',
  dash: 'M5 12h14',
};

/** Decorative icon (aria-hidden): the text next to it always says the same thing. */
export function icon(name) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(SVG_NS, 'path');
  path.setAttribute('d', ICON_PATHS[name]);
  svg.append(path);
  return svg;
}

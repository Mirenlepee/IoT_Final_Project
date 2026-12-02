// Number formatting for the player. Locale-aware separators (1 000 / 1,000)
// come from the phone's own settings.

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

export function formatNumber(value) {
  return number.format(value);
}

/**
 * "18 °C", "65% RH", "5,230 lux". The unit comes from the API (Question.unit).
 * The spaces do not break, so a narrow phone never leaves the unit on its own line.
 */
export function formatValue(value, unit) {
  const separator = unit.startsWith('%') ? '' : ' ';
  return `${formatNumber(value)}${separator}${unit}`.replaceAll(' ', '\u00a0');
}

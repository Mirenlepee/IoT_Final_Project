// "Outside right now": what official sources say about a spot, next to what the
// station measures (#37). The data come from the API (GET /api/external), which
// takes them from Open-Meteo and Open Data Euskadi.
//
// It is extra information, like the walk verdict on the reveal screen: it
// appears when it arrives, and if nothing arrives (no internet, a source down)
// the block is simply not there. The game and the map never wait for it.

import { h, icon } from '../dom.js';
import { formatDate, formatNumber, formatValue } from '../format.js';
import { row } from './parts.js';

const UV_WORDS = { low: 'low', moderate: 'moderate', high: 'high', very_high: 'very high', extreme: 'extreme' };
// The label of the official index is in Spanish; the level says it in English.
const AIR_WORDS = { good: 'Good', fair: 'Fair', poor: 'Poor', unknown: 'No verdict' };
const AIR_ICON = { good: 'check', fair: 'dash', poor: 'cross', unknown: 'dash' };

/** "Station 14.1 °C, forecast 13.4 °C" when both exist, otherwise just the forecast. */
function measurement(label, forecastValue, unit, comparison) {
  if (forecastValue === null || forecastValue === undefined) return null;
  if (comparison) {
    return row(label, `Station ${formatValue(comparison.station, unit)}, forecast ${formatValue(forecastValue, unit)}`);
  }
  return row(`${label} (forecast)`, formatValue(forecastValue, unit));
}

function uvRow(forecast) {
  if (forecast.uv_index === null) return null;
  const word = UV_WORDS[forecast.uv_level];
  return row('UV index (forecast)', `${formatNumber(forecast.uv_index)}${word ? `, ${word}` : ''}`);
}

function airRow(air) {
  const level = air.level in AIR_WORDS ? air.level : 'unknown';
  return row('Air quality', [
    h('span', { class: 'outside__air' }, icon(AIR_ICON[level]), AIR_WORDS[level]),
    h('span', { class: 'outside__detail' },
      `${air.index} at the ${air.station.name} station, ${formatNumber(air.station.distance_km)}\u00a0km away, ${formatDate(air.ts)}`),
  ]);
}

/** The content for an answer of /api/external, or null when there is nothing to show. */
export function outsideContent(data) {
  if (!data) return null;
  const { forecast, air_quality: air, comparison } = data;
  const rows = [
    forecast && measurement('Temperature', forecast.temperature, '°C', comparison?.temperature),
    forecast && measurement('Humidity', forecast.humidity, '%', comparison?.humidity),
    forecast && uvRow(forecast),
    air && airRow(air),
  ].filter(Boolean);
  if (rows.length === 0) return null;

  const sources = [forecast?.attribution, air?.attribution].filter(Boolean).join(' · ');
  const stale = forecast?.stale || air?.stale;
  return [
    h('h3', { class: 'outside__title' }, 'Outside right now'),
    h('dl', { class: 'rows' }, rows),
    forecast && h('p', { class: 'spot__detail' },
      `Forecast model for ${formatDate(forecast.ts)}. It is not a measurement.`),
    stale && h('p', { class: 'spot__detail' }, 'Older data: the services could not be reached just now.'),
    h('p', { class: 'spot__detail' }, sources),
  ];
}

/**
 * A block that fills itself when `request` (a promise of /api/external) resolves.
 * It stays hidden until then, and for good if the request fails or has no data.
 */
export function outsideBlock(request) {
  const block = h('section', { class: 'outside', hidden: true });
  request.then(
    (data) => {
      const content = outsideContent(data);
      if (content && block.isConnected) {
        block.replaceChildren(...content.filter(Boolean));
        block.hidden = false;
      }
    },
    () => {}, // not available: the block stays away
  );
  return block;
}

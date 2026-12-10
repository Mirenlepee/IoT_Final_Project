// Map screen: the play spots on a map, and the same information as a list.
//
// The list is not an extra: the map background comes from OpenStreetMap and
// needs internet, which a phone on the station's own hotspot does not have
// (docs/architecture.md, ADR-4). Without it the markers still show over a plain
// background, and the list has everything the map has. It is also what a
// screen reader reads, since a map is hard to use without seeing it.

import { config } from '../config.js';
import { h, icon } from '../dom.js';
import { LEVEL_NAMES, SPOT_LEVELS } from '../copy.js';
import { formatDate, formatNumber } from '../format.js';
import { loadLeaflet } from '../leaflet-loader.js';
import { outsideBlock } from './outside.js';
import { actionBar, errorBanner, screen } from './parts.js';

const LEVEL_ICON = { good: 'check', fair: 'dash', poor: 'cross', unknown: 'dash' };
// One link, so that it is a single 44 px target instead of two 15 px ones.
const ATTRIBUTION = '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>';

/** A level this screen does not know reads as unknown, never as "undefined". */
const levelOf = (spot) => (spot.conditions.level in SPOT_LEVELS ? spot.conditions.level : 'unknown');

/** "Measured 3 Dec, 15:45", "Last reading 3 Dec, 15:45" or "No readings here yet". */
function freshness(conditions, level) {
  if (!conditions.ts) return 'No readings here yet';
  return `${level === 'unknown' ? 'Last reading' : 'Measured'} ${formatDate(conditions.ts)}`;
}

function bestScoreText(spot) {
  const best = spot.best_score;
  return best
    ? `Best score: ${formatNumber(best.total)} by ${best.nickname} (${LEVEL_NAMES[best.difficulty] ?? best.difficulty})`
    : 'No finished games here yet';
}

/** What a spot says about itself, in the list and in the popup of its marker. */
function spotFacts(spot) {
  const level = levelOf(spot);
  return [
    h('p', { class: `conditions conditions--${level}` },
      icon(LEVEL_ICON[level]), SPOT_LEVELS[level].long),
    h('p', { class: 'spot__detail' }, freshness(spot.conditions, level),
      spot.conditions.simulated && ' · simulated values'),
    h('p', { class: 'spot__detail' }, bestScoreText(spot)),
  ];
}

/** The marker: a pill with an icon and a word, so the verdict never depends on its colour. */
function pin(spot) {
  const level = levelOf(spot);
  return h('div', { class: `pin pin--${level}` }, icon(LEVEL_ICON[level]), SPOT_LEVELS[level].short);
}

function spotCard(spot, { onShow, mapReady, outside }) {
  return h('li', { class: spot.current ? 'spot spot--current' : 'spot' },
    h('h2', { class: 'subtitle' }, spot.name),
    spot.current && h('p', { class: 'spot__station' }, 'The station is here'),
    spotFacts(spot),
    // Official forecast and air quality, only for the spot with the station (#37).
    spot.current && outside && outsideBlock(outside),
    mapReady && h('button', {
      type: 'button', class: 'btn btn--quiet btn--small', onClick: () => onShow(spot),
    }, 'Show on map', h('span', { class: 'visually-hidden' }, ` ${spot.name}`)));
}

/**
 * Puts the spots on a Leaflet map. Resolves with a function that opens the
 * popup of a spot. Rejects if Leaflet cannot be loaded.
 */
async function drawMap(container, spots, note) {
  const L = await loadLeaflet();
  // The zoom buttons sit at the bottom: at the top they would cover the markers.
  // zoomSnap 0.25: the spots are a few km apart, and whole zoom levels waste half the map.
  const map = L.map(container, {
    scrollWheelZoom: false, zoomControl: false, attributionControl: false, zoomSnap: 0.25,
  });
  L.control.zoom({ position: 'bottomleft' }).addTo(map);
  // Leaflet's "Leaflet" prefix is only a courtesy link, and it would be a second small target.
  L.control.attribution({ prefix: false }).addAttribution(ATTRIBUTION).addTo(map);

  // The background is optional: if no tile ever arrives (no internet), say why.
  let tilesLoaded = 0;
  L.tileLayer(config.mapTileUrl, { maxZoom: 19 })
    .on('tileload', () => {
      tilesLoaded++;
      note.hidden = true;
    })
    .on('tileerror', () => {
      if (tilesLoaded === 0) note.hidden = false;
    })
    .addTo(map);

  // The view comes first: Leaflet puts a marker on the page only once the map has
  // one. One spot alone would zoom in to the street, so cap it at a park-sized view.
  map.fitBounds(L.latLngBounds(spots.map((s) => [s.lat, s.lon])), { padding: [60, 60], maxZoom: 15 });

  // Leaflet only listens for Escape while the map itself has the focus, not a marker.
  container.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') map.closePopup();
  });

  const markers = new Map();
  for (const spot of spots) {
    const label = `${spot.name}: ${SPOT_LEVELS[levelOf(spot)].long}`;
    const marker = L.marker([spot.lat, spot.lon], {
      title: label,
      alt: label,
      icon: L.divIcon({ className: 'pin-holder', html: pin(spot), iconSize: [104, 44], iconAnchor: [52, 52] }),
    })
      .bindPopup(h('div', { class: 'spot-popup' }, h('h2', { class: 'subtitle' }, spot.name), spotFacts(spot)),
        { maxWidth: 230 })
      .addTo(map);
    // A marker is announced as a button; give it the name a screen reader should read.
    marker.getElement()?.setAttribute('aria-label', label);
    markers.set(spot.id, marker);
  }

  return (spot) => {
    container.scrollIntoView({ block: 'center' });
    markers.get(spot.id)?.openPopup();
  };
}

/** The current spot first (it is where the station is), then the order of the API. */
const stationFirst = (spots) => [...spots.filter((s) => s.current), ...spots.filter((s) => !s.current)];

/**
 * @param actions.loadSpots()  GET /api/spots
 * @param actions.loadExternal(spot)  GET /api/external, optional extra for the station's spot
 * @param actions.back()
 */
export function mapView(_props, actions) {
  // Not an aria-live region itself: replacing the map and the list would make a
  // screen reader read all of it. This says in one sentence that it is ready.
  const results = h('div', { class: 'stack' });
  const status = h('p', { class: 'visually-hidden', role: 'status' });
  let latest = 0;

  async function show({ spots, readings_available: readingsAvailable }) {
    const ordered = stationFirst(spots);
    if (ordered.length === 0) {
      results.replaceChildren(h('p', {}, 'There are no play spots yet.'));
      status.textContent = 'There are no play spots yet.';
      return;
    }

    // The list is drawn first, without "Show on map" buttons; they are added
    // only once the map exists, so no button ever does nothing.
    const mapNote = h('p', { class: 'map__note', hidden: true },
      'The map background needs internet and is not loading. The markers and the list still work.');
    const container = h('div', {
      class: 'map', role: 'region', 'aria-label': 'Map of the play spots, the list follows below it',
    });
    // One request, whichever way the list is drawn. The cards only show it if it arrives.
    const station = ordered.find((spot) => spot.current);
    const outside = station ? actions.loadExternal(station.id) : null;
    const list = h('ul', { class: 'spots' }, ordered.map((spot) => spotCard(spot, { mapReady: false, outside })));
    results.replaceChildren(
      ...[
        !readingsAvailable && h('p', { class: 'lead' }, 'Live conditions are not available right now.'),
        container, mapNote, list,
      ].filter(Boolean)); // replaceChildren would print a `false` as text

    status.textContent = `${ordered.length} play spots. The list is below the map.`;
    try {
      const openSpot = await drawMap(container, ordered, mapNote);
      list.replaceChildren(...ordered.map((spot) => spotCard(spot, { onShow: openSpot, mapReady: true, outside })));
    } catch (error) {
      container.replaceWith(errorBanner(error));
      mapNote.remove();
    }
  }

  async function load() {
    // A second tap on "Try again" must not leave the older answer on screen.
    const request = ++latest;
    results.replaceChildren(h('p', { class: 'lead' }, 'Loading the map…'));
    status.textContent = 'Loading the map…';
    try {
      const data = await actions.loadSpots();
      if (request === latest && results.isConnected) await show(data);
    } catch (error) {
      if (request === latest) results.replaceChildren(errorBanner(error, { onRetry: load }));
    }
  }

  load();

  return screen({
    body: [
      h('h1', { class: 'title', tabindex: '-1' }, 'Map of play spots'),
      h('p', { class: 'lead' },
        'Each marker shows the walk conditions measured at that spot. Only a spot with a station has live data.'),
      status,
      results,
    ],
    actions: actionBar(
      h('button', { type: 'button', class: 'btn btn--primary', onClick: () => actions.back() }, 'Back')),
  });
}

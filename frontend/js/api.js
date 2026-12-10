// Client of the game API (docs/api-contract.md). Every screen goes through these
// functions, so swapping the mock for the real API changes nothing else.

import { config } from './config.js';
import { ApiError } from './errors.js';

/** Real transport: fetch with a timeout, and every failure turned into an ApiError. */
async function realRequest(method, path, { body, query } = {}) {
  const url = new URL(config.apiBase + path, globalThis.location.href);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value);
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.requestTimeoutMs);
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: { Accept: 'application/json', ...(body && { 'Content-Type': 'application/json' }) },
      body: body && JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (cause) {
    throw new ApiError({
      code: cause.name === 'AbortError' ? 'timeout' : 'network_error',
      message: cause.message,
    });
  } finally {
    clearTimeout(timer);
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    // Contract errors are { error: { code, message, details } }. Anything else
    // (a proxy's HTML page, for instance) still becomes an ApiError.
    const error = data?.error;
    throw new ApiError({
      code: error?.code ?? 'http_error',
      message: error?.message ?? `HTTP ${response.status}`,
      status: response.status,
      details: error?.details ?? null,
    });
  }
  return data;
}

// The mock is loaded only when asked for, so the real UI never ships its code to a phone.
let transport;
function request(...args) {
  transport ??= config.useMock
    ? import('./mock/server.js').then((mock) => mock.request)
    : Promise.resolve(realRequest);
  return transport.then((send) => send(...args));
}

/** POST /api/sessions → Session */
export const startSession = ({ nickname, difficulty }) =>
  request('POST', '/sessions', { body: { nickname, difficulty } });

/** GET /api/sessions/{id} → Session (to resume after a reload) */
export const getSession = (id) => request('GET', `/sessions/${encodeURIComponent(id)}`);

/** POST /api/sessions/{id}/guesses → { result, session } */
export const submitGuess = (id, { question, value }) =>
  request('POST', `/sessions/${encodeURIComponent(id)}/guesses`, { body: { question, value } });

/** GET /api/leaderboard → { entries, me, ... } */
export const getLeaderboard = ({ scope = 'all', period = 'all_time', nickname } = {}) =>
  request('GET', '/leaderboard', { query: { scope, period, nickname } });

/** GET /api/players/{nickname}/history → { sessions, games_finished, ... } */
export const getHistory = (nickname) =>
  request('GET', `/players/${encodeURIComponent(nickname)}/history`);

/** GET /api/conditions → { level: 'good' | 'fair' | 'poor' | 'unknown', ts } */
export const getConditions = () => request('GET', '/conditions');

/** GET /api/external?spot= → { spot, forecast, air_quality, comparison }; each block may be null */
export const getExternal = (spot) => request('GET', '/external', { query: { spot } });

/** GET /api/spots → { readings_available, spots: [{ id, name, lat, lon, current, conditions, best_score }] } */
export const getSpots = () => request('GET', '/spots');

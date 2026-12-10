// Development stand-in for the game API: implements docs/api-contract.md inside
// the browser so a whole game can be played without the API or the station.
// Enabled with /?mock (see config.js). It is NOT the game logic: the real rules
// live in backend/game, and this file only mirrors them (docs/game-design.md).
// The mock is checked against that Python module with random games, so the two
// cannot drift apart without somebody noticing.
//
// State lives in localStorage, so reloading the page resumes the game exactly
// like the real API does. The real value of a question is measured only when
// the guess arrives and is never part of a response before that.

import { config } from '../config.js';
import { ApiError } from '../errors.js';

const SPOT = { id: 'dona-casilda', name: 'Parque de Doña Casilda' };
const SESSION_MS = 15 * 60 * 1000;
const STORAGE_KEY = 'ng.mock.v1';

// Valid input per question: backend/game GameConfig.input_ranges.
const QUESTIONS = {
  light: { quantity: 'light', unit: 'lux', min: 0, max: 100_000, step: 1 },
  temperature: { quantity: 'temperature', unit: '°C', min: -20, max: 50, step: 0.5 },
  humidity: { quantity: 'humidity', unit: '% RH', min: 0, max: 100, step: 1 },
  distance_object: { quantity: 'distance', unit: 'cm', min: 0, max: 400, step: 1 },
  distance_you: { quantity: 'distance', unit: 'cm', min: 0, max: 400, step: 1 },
};

// Per level: backend/game GameConfig.levels.
const LEVELS = {
  easy: { factor: 1.5, hints: true, questions: ['light', 'temperature', 'distance_object'], last: [] },
  normal: {
    factor: 1,
    hints: false,
    questions: ['light', 'temperature', 'humidity', 'distance_object'],
    last: [],
  },
  hard: {
    factor: 0.75,
    hints: false,
    questions: ['light', 'temperature', 'humidity', 'distance_object', 'distance_you'],
    last: ['distance_you'],
  },
};

const NICKNAME = /^[A-Za-z0-9_-]{3,16}$/;

// ---------------------------------------------------------------- game rules

/** Round half up, like backend/game round_half_up (Math.round would send -x.5 down). */
export function roundHalfUp(value) {
  return Math.floor(Number(value.toFixed(9)) + 0.5);
}

function tolerance(questionId, actual, difficulty) {
  const { quantity } = QUESTIONS[questionId];
  const base = {
    temperature: 2,
    humidity: 10,
    distance: 20,
    light: Math.max(0.3 * Math.abs(actual), 10),
  }[quantity];
  return base * LEVELS[difficulty].factor;
}

export function baseScore(questionId, guess, actual, difficulty) {
  const error = Math.abs(guess - actual);
  return roundHalfUp(100 * Math.max(0, 1 - error / tolerance(questionId, actual, difficulty)));
}

function streakMultiplier(streak) {
  return streak >= 5 ? 1.5 : streak >= 3 ? 1.2 : 1.0;
}

/** Scores one guess exactly like GameSession.play. `actual` null = void round. */
export function playRound(session, questionId, guess, actual) {
  const { unit } = QUESTIONS[questionId];
  if (actual === null) {
    return {
      question: questionId, guess, actual: null, unit, void: true, base_score: 0, hit: false,
      whisperer: false, streak: session.streak, multiplier: 1.0, bonus: 0, points: 0,
    };
  }
  const score = baseScore(questionId, guess, actual, session.difficulty);
  const hit = score >= 50;
  session.streak = hit ? session.streak + 1 : 0;
  session.bestStreak = Math.max(session.bestStreak, session.streak);
  const multiplier = streakMultiplier(session.streak);
  const whisperer = score >= 90;
  const bonus = whisperer ? 20 : 0;
  const points = roundHalfUp(score * multiplier) + bonus;
  session.total += points;
  return {
    question: questionId, guess, actual, unit, void: false, base_score: score, hit, whisperer,
    streak: session.streak, multiplier, bonus, points,
  };
}

// ------------------------------------------------------------- fake station

/** A plausible reading for a sunny-ish day in a Bilbao park. */
function measure(questionId) {
  const random = Math.random();
  switch (questionId) {
    case 'temperature': return Math.round((13 + random * 7) * 10) / 10;
    case 'humidity': return Math.round(60 + random * 25);
    case 'light': return Math.round(10 ** (3 + random * 1.4));
    case 'distance_object': return Math.round(100 + random * 60);
    default: return Math.round(30 + random * 150);
  }
}

// ----------------------------------------------------------------- database

const fresh = () => ({ sessions: {}, players: {} });

function load() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) ?? fresh();
  } catch {
    return fresh();
  }
}

const db = load();

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  } catch {
    // Storage full or blocked (private mode): the game still works until reload.
  }
}

const iso = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z');

function questionOf(id) {
  return { id, ...QUESTIONS[id] };
}

function shuffled(items) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

/** The Session object of the contract. Never includes the current real value. */
function view(s) {
  const level = LEVELS[s.difficulty];
  const finished = s.rounds.length === s.order.length;
  return {
    id: s.id,
    nickname: s.nickname,
    difficulty: s.difficulty,
    spot: SPOT,
    status: finished ? 'finished' : 'in_progress',
    hints: level.hints,
    started_at: iso(s.startedAt),
    expires_at: iso(s.startedAt + SESSION_MS),
    round: finished ? s.order.length : s.rounds.length + 1,
    rounds_total: s.order.length,
    total: s.total,
    streak: s.streak,
    question: finished ? null : questionOf(s.order[s.rounds.length]),
    summary: finished
      ? { total: s.total, whisperer_count: s.rounds.filter((r) => r.whisperer).length,
          best_streak: s.bestStreak, rounds: s.rounds }
      : null,
  };
}

function find(id) {
  const session = db.sessions[id];
  if (!session) throw new ApiError({ code: 'session_not_found', status: 404, message: 'unknown session' });
  return session;
}

function validation(field, message) {
  return new ApiError({ code: 'validation_error', status: 422, message, details: { field } });
}

// ----------------------------------------------------------------- endpoints

function postSession({ body }) {
  const nickname = body?.nickname;
  if (typeof nickname !== 'string' || !NICKNAME.test(nickname)) {
    throw validation('nickname', 'nickname must be 3-16 letters, digits, _ or -');
  }
  if (!(body?.difficulty in LEVELS)) throw validation('difficulty', 'unknown difficulty');

  // Case-insensitive identity: the first spelling is the one that is kept.
  const stored = (db.players[nickname.toLowerCase()] ??= nickname);
  const level = LEVELS[body.difficulty];
  const order = [...shuffled(level.questions.filter((q) => !level.last.includes(q))), ...level.last];
  const session = {
    id: Math.random().toString(16).slice(2, 10),
    nickname: stored, difficulty: body.difficulty, startedAt: Date.now(), order,
    rounds: [], streak: 0, bestStreak: 0, total: 0, finishedAt: null,
  };
  db.sessions[session.id] = session;
  save();
  return view(session);
}

/** The session, or the 404 / 410 the contract defines for unknown and abandoned ones. */
function findActive(id) {
  const session = find(id);
  if (Date.now() > session.startedAt + SESSION_MS && session.finishedAt === null) {
    throw new ApiError({ code: 'session_expired', status: 410, message: 'session expired' });
  }
  return session;
}

function getSession({ params: [id] }) {
  return view(findActive(id));
}

function postGuess({ params: [id], body }) {
  const session = findActive(id);
  if (session.rounds.length === session.order.length) {
    throw new ApiError({ code: 'session_finished', status: 409, message: 'no questions left' });
  }
  const current = session.order[session.rounds.length];
  if (body?.question !== current) {
    throw new ApiError({ code: 'question_mismatch', status: 409, message: 'not the current question',
      details: { current } });
  }
  if (typeof body.value !== 'number' || !Number.isFinite(body.value)) {
    throw validation('value', 'value must be a number');
  }
  const { min, max, step } = QUESTIONS[current];
  const steps = body.value / step;
  if (body.value < min || body.value > max || Math.abs(steps - Math.round(steps)) > 1e-9) {
    throw new ApiError({ code: 'invalid_guess', status: 422, details: { min, max, step },
      message: `${current}: the guess must be between ${min} and ${max}, in steps of ${step}` });
  }

  const isVoid = config.mock.voidRound === session.rounds.length + 1;
  const actual = isVoid ? null : measure(current);
  const result = playRound(session, current, body.value, actual);
  session.rounds.push(result);
  if (session.rounds.length === session.order.length) session.finishedAt = Date.now();
  save();
  return { result, session: view(session) };
}

// A few players so the leaderboard is not empty. Dates are relative, so some
// are always "today".
const HOUR = 3_600_000;
const SEED = [
  { nickname: 'Miren', total: 498, whisperer_count: 3, best_streak: 4, difficulty: 'normal', ago: 2 * HOUR },
  { nickname: 'Luca', total: 455, whisperer_count: 2, best_streak: 4, difficulty: 'hard', ago: 5 * HOUR },
  { nickname: 'Xabi_7', total: 301, whisperer_count: 1, best_streak: 3, difficulty: 'easy', ago: 30 * HOUR },
  { nickname: 'Nerea', total: 240, whisperer_count: 1, best_streak: 3, difficulty: 'normal', ago: 52 * HOUR },
];

const madridDay = (ms) =>
  new Date(ms).toLocaleDateString('sv-SE', { timeZone: 'Europe/Madrid' });

/** Every game, seeded or played here, with the totals only a finished one has. */
function allGames(now) {
  return [
    ...SEED.map(({ ago, ...s }) => ({ ...s, status: 'finished', startedAt: now - ago - 240_000,
      finishedAt: now - ago })),
    ...Object.values(db.sessions).map((s) => ({
      nickname: s.nickname, difficulty: s.difficulty, startedAt: s.startedAt, finishedAt: s.finishedAt,
      status: s.finishedAt !== null ? 'finished'
        : now > s.startedAt + SESSION_MS ? 'abandoned' : 'in_progress',
      total: s.total, whisperer_count: s.rounds.filter((r) => r.whisperer).length,
      best_streak: s.bestStreak,
    })),
  ];
}

// Ties broken like the game design: points, then Nature Whisperers, then who got there first.
const better = (a, b) =>
  b.total - a.total || b.whisperer_count - a.whisperer_count || a.finishedAt - b.finishedAt;

function leaderboard({ query }) {
  const scope = query.scope ?? 'all';
  const period = query.period ?? 'all_time';
  const now = Date.now();

  const finished = allGames(now).filter((s) => s.status === 'finished'
    && (period !== 'today' || madridDay(s.finishedAt) === madridDay(now)));

  // Each player once, with their best session.
  const best = new Map();
  for (const entry of finished) {
    const key = entry.nickname.toLowerCase();
    if (!best.has(key) || better(entry, best.get(key)) < 0) best.set(key, entry);
  }
  const ranked = [...best.values()].sort(better).map((e, i) => ({
    position: i + 1, nickname: e.nickname, total: e.total, whisperer_count: e.whisperer_count,
    best_streak: e.best_streak, difficulty: e.difficulty, finished_at: iso(e.finishedAt),
  }));

  const me = query.nickname
    ? ranked.find((e) => e.nickname.toLowerCase() === query.nickname.toLowerCase()) ?? null
    : null;
  return { scope, period, spot: scope === 'spot' ? SPOT : null, entries: ranked.slice(0, 10), me };
}

function history({ params: [encoded] }) {
  const nickname = decodeURIComponent(encoded);
  if (!NICKNAME.test(nickname)) {
    throw validation('nickname', 'nickname must be 3-16 letters, digits, _ or -');
  }
  const key = nickname.toLowerCase();
  const games = allGames(Date.now())
    .filter((s) => s.nickname.toLowerCase() === key)
    .sort((a, b) => b.startedAt - a.startedAt);
  const finished = games.filter((s) => s.status === 'finished');
  const sum = (field) => finished.reduce((total, s) => total + s[field], 0);
  const max = (field) => Math.max(0, ...finished.map((s) => s[field]));

  return {
    nickname: db.players[key] ?? games[0]?.nickname ?? nickname,
    games_finished: finished.length,
    best_total: max('total'),
    best_streak: max('best_streak'),
    whisperer_count: sum('whisperer_count'),
    sessions: games.slice(0, 20).map((s) => {
      const done = s.status === 'finished';
      return {
        status: s.status, difficulty: s.difficulty, spot: SPOT, started_at: iso(s.startedAt),
        finished_at: done ? iso(s.finishedAt) : null,
        total: done ? s.total : null,
        whisperer_count: done ? s.whisperer_count : null,
        best_streak: done ? s.best_streak : null,
      };
    }),
  };
}

function conditions() {
  const level = config.mock.conditions;
  // Like the API: `unknown` means there is no recent reading, so there is no time either.
  return { level, ts: level === 'unknown' ? null : iso(Date.now()) };
}

// The seeded spots of backend/storage/seed/spots.json. The mock plays every game
// at SPOT, the station's spot, so only that one has scores. Europa also has live
// (simulated) readings, so the map shows more than one kind of marker.
const SPOTS = [
  { id: 'dona-casilda', name: 'Parque de Doña Casilda de Iturrizar', lat: 43.2657937, lon: -2.941587 },
  { id: 'europa', name: 'Parque Europa', lat: 43.2538482, lon: -2.9047895 },
  { id: 'etxebarria', name: 'Parque Etxebarria', lat: 43.2620088, lon: -2.9192213 },
  { id: 'miribilla', name: 'Parque Miribilla', lat: 43.2528937, lon: -2.9278927 },
  { id: 'artxanda', name: 'Parque Mirador de Artxanda', lat: 43.2745115, lon: -2.9212222 },
];

function spots() {
  const now = Date.now();
  const winner = allGames(now).filter((s) => s.status === 'finished').sort(better)[0];
  const level = config.mock.conditions;

  const conditionsOf = (spot) => {
    if (spot.id === SPOT.id) {
      // Like the API: `unknown` has no verdict, and no time either if nothing was ever read.
      return { level, ts: level === 'unknown' ? null : iso(now - 20_000), simulated: false };
    }
    if (spot.id === 'europa') return { level: 'fair', ts: iso(now - 90_000), simulated: true };
    return { level: 'unknown', ts: null, simulated: false };
  };

  return {
    readings_available: true,
    spots: SPOTS.map((spot) => ({
      ...spot,
      current: spot.id === SPOT.id,
      conditions: conditionsOf(spot),
      best_score: spot.id === SPOT.id && winner
        ? { nickname: winner.nickname, total: winner.total, difficulty: winner.difficulty }
        : null,
    })),
  };
}

// What /api/external answers for the station's spot (#37): invented numbers in the shape
// of docs/api-contract.md. `?external=off` is what the real API says with no internet.
function external() {
  const mode = config.mock.external;
  const spot = { id: SPOT.id, name: SPOT.name };
  if (mode === 'off') return { spot, forecast: null, air_quality: null, comparison: null };
  const stale = mode === 'stale';
  return {
    spot,
    forecast: {
      source: 'Open-Meteo', attribution: 'Weather data by Open-Meteo.com',
      ts: iso(Date.now() - 10 * 60_000), stale,
      temperature: 13.4, humidity: 70, uv_index: 1.25, uv_level: 'low',
    },
    air_quality: {
      source: 'Open Data Euskadi', attribution: 'Air quality: Open Data Euskadi',
      ts: iso(Date.now() - 5 * 3_600_000), stale, index: 'Muy buena', level: 'good',
      station: { id: '60', name: 'Mazarredo', distance_km: 0.56 },
    },
    comparison: stale ? null : {
      temperature: { station: 14.1, forecast: 13.4, difference: 0.7, unit: '°C' },
      humidity: { station: 68, forecast: 70, difference: -2, unit: '%' },
    },
  };
}

const ROUTES = [
  ['POST', /^\/sessions$/, 'start', postSession],
  ['GET', /^\/sessions\/([^/]+)$/, 'session', getSession],
  ['POST', /^\/sessions\/([^/]+)\/guesses$/, 'guess', postGuess],
  ['GET', /^\/leaderboard$/, 'leaderboard', leaderboard],
  ['GET', /^\/players\/([^/]+)\/history$/, 'history', history],
  ['GET', /^\/conditions$/, 'conditions', conditions],
  ['GET', /^\/spots$/, 'spots', spots],
  ['GET', /^\/external$/, 'external', external],
];

// ------------------------------------------------------------------ transport

let remainingFailures = config.mock.failures;

/** Failure injection (?mock&fail=guess) to see the error states without breaking anything. */
function injectFailure(name) {
  if (!config.mock.fail || remainingFailures <= 0) return;
  if (config.mock.fail === 'network') {
    remainingFailures--;
    throw new ApiError({ code: 'network_error', message: 'mock: network down' });
  }
  if (config.mock.fail === name) {
    remainingFailures--;
    throw new ApiError({ code: 'internal_error', status: 500, message: `mock: ${name} failed` });
  }
}

/** Same signature as the real transport in api.js. */
export async function request(method, path, { body, query = {} } = {}) {
  await new Promise((resolve) => setTimeout(resolve, config.mock.latency));
  for (const [routeMethod, pattern, name, handler] of ROUTES) {
    const match = routeMethod === method && pattern.exec(path);
    if (!match) continue;
    injectFailure(name);
    // A JSON round trip, like a real response: the UI can never mutate the mock's state.
    return JSON.parse(JSON.stringify(handler({ params: match.slice(1), body, query })));
  }
  throw new ApiError({ code: 'not_found', status: 404, message: `${method} ${path}` });
}

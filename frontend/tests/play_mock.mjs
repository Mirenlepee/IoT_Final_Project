// Plays random games against the browser mock and prints them as JSON, so that
// check_mock_parity.py can replay every round through backend/game.
// Usage: node play_mock.mjs <path to the frontend/ folder>

const frontend = process.argv[2];
// The mock reads its settings from the page URL; there is no page here.
globalThis.location = { search: '?mock&latency=0' };
const { request } = await import(`${frontend}/js/mock/server.js`);

const GAMES = 400;
const random = (low, high) => low + Math.random() * (high - low);
const snap = (value, step) => Math.round(value / step) * step;

// Typical real values per question, to build guesses around them.
const CENTRE = {
  light: () => random(100, 20_000),
  temperature: () => random(10, 25),
  humidity: () => random(40, 90),
  distance_object: () => random(90, 170),
  distance_you: () => random(30, 200),
};
// From near-perfect to wild, so that every score band (0, 50, 90, 100) shows up.
const SPREADS = [0.02, 0.2, 0.6, 1.5, 4];

const games = [];
for (let i = 0; i < GAMES; i++) {
  const difficulty = ['easy', 'normal', 'hard'][i % 3];
  let session = await request('POST', '/sessions', { body: { nickname: `parity_${i}`, difficulty } });
  const order = [];
  const rounds = [];

  while (session.status === 'in_progress') {
    const { id, min, max, step } = session.question;
    order.push(id);
    const spread = SPREADS[Math.floor(Math.random() * SPREADS.length)];
    const wobble = 1 + (Math.random() - 0.5) * spread;
    const guess = Math.min(max, Math.max(min, snap(CENTRE[id]() * wobble, step)));
    const reply = await request('POST', `/sessions/${session.id}/guesses`, {
      body: { question: id, value: guess },
    });
    rounds.push(reply.result);
    session = reply.session;
  }
  games.push({ difficulty, order, rounds, summary: session.summary });
}

console.log(JSON.stringify(games));

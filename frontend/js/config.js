// Runtime settings of the web UI, read from the page URL so nothing has to be
// built or edited to switch between the real API and the mock.
//
//   /                                   real API (same origin, under /api)
//   /?mock                              in-browser mock of docs/api-contract.md
//   /?mock&latency=1500                 slow network, to see the loading states
//   /?mock&fail=guess                   first guess fails (start | guess | session |
//                                       conditions | leaderboard | history | spots |
//                                       network); add &failures=3 to fail the first
//                                       three calls
//   /?mock&void=2                       round 2 is void (the station cannot measure)
//   /?mock&conditions=poor              verdict returned by /api/conditions, and
//                                       shown for the station's spot on the map
//                                       (good | fair | poor | unknown)
//   /?mock&external=off                 no forecast and no air quality, as with no
//                                       internet (the "Outside right now" block is
//                                       not shown); `stale` shows older data
//
// `globalThis` and optional chaining keep this module importable outside a
// browser, which is how the mock is checked against the game logic.

const params = new URLSearchParams(globalThis.location?.search ?? '');

function numberParam(name, fallback) {
  const value = Number(params.get(name));
  return params.has(name) && Number.isFinite(value) ? value : fallback;
}

export const config = {
  // The UI is served by the API itself, so a relative path is enough and no
  // CORS is needed. During development, define window.NATURE_GUESS_API_BASE
  // (for example "http://localhost:8000/api") before loading main.js.
  apiBase: globalThis.NATURE_GUESS_API_BASE ?? '/api',
  useMock: params.has('mock'),
  // A phone on the park's hotspot can be slow; give up instead of spinning forever.
  requestTimeoutMs: 10_000,
  // Map background. It needs internet, so on the station's own hotspot the map
  // shows the markers over a plain background and the list carries the rest.
  mapTileUrl: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  mock: {
    latency: numberParam('latency', 350),
    fail: params.get('fail'),
    failures: numberParam('failures', 1),
    voidRound: numberParam('void', 0),
    conditions: params.get('conditions') ?? 'good',
    external: params.get('external') ?? 'on',
  },
};

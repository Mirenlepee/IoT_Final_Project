# frontend/

Mobile-first web UI: play a round from your phone, leaderboard, player history
and the map of play spots.

Static HTML, CSS and JavaScript modules with **no build step and no CDN**, as
decided in [ADR-4](../docs/architecture.md#adr-4-front-end-stack-static-html--vanilla-javascript-no-build-step):
the Pi serves it with no internet. In production FastAPI serves this folder next
to the API, so the UI calls the API with relative URLs (`/api/...`).

## Try it without the API

The UI ships with an in-browser mock of the
[game API contract](../docs/api-contract.md), so a whole game can be played
before the API exists. From the repository root:

```bash
python -m http.server 8080 --directory frontend
```

Open <http://localhost:8080/?mock>. A yellow strip reminds you that the numbers
are invented. To try it on a phone, use the laptop's address on the same Wi-Fi
(for example `http://192.168.1.20:8080/?mock`).

The mock reads its options from the URL, to see states that are hard to provoke
on purpose:

| Add to the URL | Effect |
|----------------|--------|
| `&latency=1500` | Slow network: shows the loading states |
| `&fail=guess` | The first guess fails (`start`, `guess`, `session`, `conditions`, `leaderboard` or `network`) so the error and the retry can be seen. `&failures=3` fails the first three calls |
| `&void=2` | Round 2 is void: the station could not measure |
| `&conditions=poor` | Verdict returned by `/api/conditions` (`good`, `fair`, `poor`) |

Reloading the page in the middle of a game resumes it, like the real API does.
The mock keeps its data in the browser's `localStorage`; clearing it starts from
scratch.

## Use the real API

Without `?mock` the UI talks to `/api` on the same origin. During development,
when the UI and the API run on different ports, define the base URL before the
script loads (the API must allow that origin through CORS, issue #25):

```html
<script>window.NATURE_GUESS_API_BASE = "http://localhost:8000/api";</script>
```

## Layout

| Path | What it is |
|------|------------|
| `index.html` | The only page. Screens are drawn into `#app` by JavaScript |
| `css/base.css` | Colours, type and the rules of the look (read it before changing a colour) |
| `css/screens.css` | Layout and components |
| `js/main.js` | Entry point: which screen to show, and the moves between them |
| `js/views/` | One module per screen (`start`, `question`, `reveal`, `summary`) and the shared `parts.js`. They build DOM and call actions; they never fetch |
| `js/api.js` | The five calls of the contract. The only place that knows about HTTP |
| `js/mock/server.js` | The mock of the contract, loaded only with `?mock` |
| `js/copy.js` | Every word the player reads, so the UI can be translated |
| `js/config.js`, `errors.js`, `storage.js`, `dom.js`, `format.js` | Settings, the `ApiError` type, what the phone remembers, DOM helpers, number formatting |

The API sends ids and numbers, never copy: the wording of the questions and the
hints live in `js/copy.js`, and the valid range of each guess comes from the API.

## Checking the mock

The mock must score exactly like [`backend/game`](../backend/game). This plays
400 random games against it and replays every round through the real module
(needs Node.js, only for this check):

```bash
python frontend/tests/check_mock_parity.py
```

## Design notes

Read outdoors, in sunlight, with one hand, often by children. That is why it is
light only (a dark screen disappears in the sun), has 60 px touch targets, the
main button fixed at the bottom where the thumb rests, text never below 16 px
and no result shown by colour alone: a word and an icon always go with it.

The look borrows from the waymarks of the hiking trails of the Basque Country
(a white band over a coloured one), and the colours keep their meaning: green is
a hit, yellow a Nature Whisperer or the current question, red a miss.

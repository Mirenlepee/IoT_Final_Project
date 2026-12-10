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
without the API or the station. From the repository root:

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
| `&fail=guess` | The first guess fails (`start`, `guess`, `session`, `conditions`, `leaderboard`, `history`, `spots`, `external` or `network`) so the error and the retry can be seen. `&failures=3` fails the first three calls |
| `&void=2` | Round 2 is void: the station could not measure |
| `&external=off` | No official forecast or air quality, like the real API with no internet: the *Outside right now* block of the map is not shown. `&external=stale` shows it marked as older data |
| `&conditions=poor` | Verdict returned by `/api/conditions`, and shown for the station's spot on the map (`good`, `fair`, `poor`, `unknown`) |

Reloading the page in the middle of a game resumes it, like the real API does.
The mock keeps its data in the browser's `localStorage`; clearing it starts from
scratch.

## Use the real API

Without `?mock` the UI talks to `/api` on the same origin, and the API serves
this folder at `/`. To play a whole game on a laptop, with simulated sensors,
from the repository root (virtual environment with
[`backend/requirements.txt`](../backend/requirements.txt) installed):

```bash
docker compose -f deploy/docker-compose.yml up -d           # Mosquitto, Telegraf, InfluxDB, Grafana
python -m station.daemon.mqtt_daemon --mode simulated       # in its own terminal
cd backend                                                  # in another one
export GAME_DB_PATH=data/game.db
python -m storage.init_db
uvicorn app.main:app --no-access-log
```

Then open <http://127.0.0.1:8000/>. Without the daemon the game still runs, but
every round is void ("No reading this time"). More about the API in the
[backend README](../backend/README.md#run-the-api).

If you serve the UI on its own port instead, define the base URL before the
script loads (the API must allow that origin through `CORS_ORIGINS`):

```html
<script>window.NATURE_GUESS_API_BASE = "http://localhost:8000/api";</script>
```

## Play from a phone

The API only listens on its own computer by default. Add `--host 0.0.0.0` to the
`uvicorn` command, connect the phone to the same network and open
`http://<address-of-that-computer>:8000/`.

**In the park, with no Wi-Fi around**, the Pi can be the access point. These
commands use NetworkManager, the default on Raspberry Pi OS; they have not been
tried on our station yet. The Pi leaves its current Wi-Fi while the hotspot is
on, so do not run them over an SSH session that goes through that Wi-Fi.

```bash
sudo nmcli device wifi hotspot ifname wlan0 con-name nature-guess \
  ssid NatureGuess password '<at-least-8-characters>'
sudo nmcli connection down nature-guess                     # to switch it off
```

In this mode the Pi's address is `10.42.0.1`, so the game is at
`http://10.42.0.1:8000/`.

**QR codes** for a sign next to the station, one to join the Wi-Fi and one to
open the game (`sudo apt install qrencode`, or `brew install qrencode` on macOS):

```bash
qrencode -s 10 -o join-wifi.png 'WIFI:T:WPA;S:NatureGuess;P:<hotspot-password>;;'
qrencode -s 10 -o play.png 'http://10.42.0.1:8000/'
```

The first image contains the password: print it, but do not commit it.

## Leaderboard and history

Both open from the start and the results screens, and **Back** returns there.

- **Leaderboard:** all parks or the station's park, all time or today; the
  player's own row is marked, and shown below the top 10 when they are not in it.
- **My games:** the Nature Whisperer badge, best score and streak, and the latest
  games of the last nickname used on the phone.

Streaks start at 0 in every game, so the current one is on the question and
reveal screens, and "My games" shows the best ones.

## Map of play spots

**Map of spots**, next to those two buttons, shows the seeded parks of Bilbao on
an [OpenStreetMap](https://www.openstreetmap.org/copyright) map made with
[Leaflet](https://leafletjs.com). Each marker is a pill with an icon and a word
(*Good*, *Fair*, *Poor*, *No data*), so the verdict never depends on its colour;
tapping it opens the spot's conditions, when they were measured and its best
score. Under the map the same information comes as a list, with a **Show on map**
button on each spot. The station's spot comes first.

- **Only a spot with a station has live data.** The verdicts are computed from the
  readings tagged with each spot, so the others say *No data* instead of
  guessing.
- **Outside right now (#37).** The card of the station's spot also shows what official
  sources say: the Open-Meteo forecast next to the station's own reading ("Station
  14.1 °C, forecast 13.4 °C"), the UV index, and the air-quality index of the nearest
  official station, each with its time and the attribution its licence asks for. It
  comes from `GET /api/external`, which takes it from third-party services, so it
  appears a moment after the card and is **not there at all** with no internet (the
  block is hidden, nothing is reported as an error). The forecast is a model, and the
  page says so. Try it with `?mock`, `?mock&external=off` and `?mock&external=stale`.
- **Without internet** the map background does not load, which is the normal case
  on the station's own hotspot. The markers stay over a grey background, a note
  says why, and the list works as usual. If Leaflet itself cannot load, the list
  is shown alone.
- **Leaflet is vendored** in [`vendor/leaflet/`](vendor/leaflet/README.md) (no CDN, see
  ADR-4) and only downloaded when the map opens.
- **No "nearest spot" button.** Phone geolocation only works over HTTPS, and the
  station serves plain HTTP on its hotspot, so the browser would always refuse it.

## Layout

| Path | What it is |
|------|------------|
| `index.html` | The only page. Screens are drawn into `#app` by JavaScript |
| `css/base.css` | Colours, type and the rules of the look (read it before changing a colour) |
| `css/screens.css` | Layout and components |
| `js/main.js` | Entry point: which screen to show, and the moves between them |
| `js/views/` | One module per screen (`start`, `question`, `reveal`, `summary`, `leaderboard`, `history`, `map`) and the shared `parts.js`. They build DOM and call actions; they never fetch |
| `js/api.js` | The calls of the contract. The only place that knows about HTTP |
| `js/mock/server.js` | The mock of the contract, loaded only with `?mock` |
| `js/leaflet-loader.js`, `vendor/leaflet/` | The map library, copied here and loaded only when the map opens |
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

## Accessibility

Checked in #42 on every screen (start, both question screens, reveal, results,
leaderboard, history and map with its popup), at 360 × 640 and 390 × 844 px:

| Check | Result |
|-------|--------|
| Lighthouse 13 (accessibility, start screen) | **100**, goal ≥ 90 |
| axe-core 4 (WCAG 2.0 A/AA, 2.1 A/AA, 2.2 AA and best practices) | 0 violations |
| Touch targets (every button, link, radio card, input and map control) | all at least 44 × 44 px |
| Reflow at 320 px wide | no horizontal scrolling |
| Keyboard | every control is reachable in a sensible order with a visible ring, there is no trap in the map, Enter opens a marker and Esc closes it |

How each point of the issue is met:

- **Contrast:** ink on white is 18:1, secondary text 8:1, white on the green and red
  buttons 6:1 or more. The UI is light only on purpose (a dark screen is unreadable
  in the sun). The map markers have a solid fill, so they do not depend on the tiles.
- **Not by colour alone:** a hit, a miss, the walk verdict and every map marker
  carry an icon and a word next to the colour.
- **Numbers, not sliders:** every guess is typed into a numeric field with the
  right keypad, so there is no slider to replace.
- **Labels:** every field has a visible label, errors are announced
  (`role="alert"`), the screen heading takes the focus on each change, and a
  marker's name starts with the words it shows (WCAG 2.5.3).
- **Touch targets:** 60 px buttons, and the map's zoom buttons, popup close button
  and OpenStreetMap credit are made 44 px (Leaflet's own are 30 px and 24 px).

To repeat the Lighthouse run (needs Chrome and Node.js; serve the UI as in *Try it
without the API* first):

```bash
npx lighthouse "http://localhost:8080/?mock" --only-categories=accessibility --view
```

The map and the other screens need a browser session to reach, so for those use the
[axe DevTools](https://www.deque.com/axe/devtools/) extension or `axe-core` with
Playwright on each screen.

## Design notes

Read outdoors, in sunlight, with one hand, often by children. That is why it is
light only (a dark screen disappears in the sun), has 60 px touch targets, the
main button fixed at the bottom where the thumb rests, text never below 16 px
and no result shown by colour alone: a word and an icon always go with it.

The look borrows from the waymarks of the hiking trails of the Basque Country
(a white band over a coloured one), and the colours keep their meaning: green is
a hit, yellow a Nature Whisperer or the current question, red a miss.

# Nature Guess v1.0

First complete version of **Geo-Adventure "Nature Guess"**, the final project of
*Desarrollo de Aplicaciones para Internet de las Cosas* (Deusto, 2026-27).

A Raspberry Pi 5 station measures light, temperature, humidity and distance. Instead
of only showing the numbers, a web game on the phone asks the player to guess them
first, then reveals the real measurement and scores the guess.

## What is in this version

**The game, on any phone** (no app, no account)
- Sessions of 3, 4 or 5 questions at three levels, scored with streak multipliers and
  the *Nature Whisperer* bonus. The real value is measured when the guess is sent.
- Leaderboard (all spots or this one, all time or today) and a personal history.
- A walk verdict (good, fair or poor) with its reasons, shown after each round.
- A map of the play spots with the conditions and best score of each. It works as a
  list without internet.
- Made for sunlight and one hand: large targets, nothing shown by colour alone,
  keyboard and screen reader support. Lighthouse accessibility: 100.

**The station**
- Grove sensors (light, temperature and humidity, ultrasonic distance) with a
  simulated mode for every one of them. Median of several samples, per-sensor status.
- Red LED and buzzer react to the walk conditions.
- Telemetry over MQTT every 10 s, stored in InfluxDB through Telegraf.

**For the station keeper**
- A Grafana dashboard with the live readings and the Raspberry Pi's health.
- A daily report per spot (averages, medians, trends).
- Everything starts at boot with systemd, and the game database is backed up daily.

**For developers**
- REST API documented in Swagger (`/docs`) and in [`docs/api-contract.md`](api-contract.md).
- 408 automatic tests, lint and the same checks on every pull request.
- A smoke test that plays a whole game against a running system
  (`backend/scripts/smoke_test.py`).
- The whole system runs on a laptop with simulated sensors.

## How to run it

- **Look at the UI in one command:** `python -m http.server 8080 --directory frontend`,
  then open `http://localhost:8080/?mock`.
- **The whole system on a laptop**, or **on the Raspberry Pi** with the real
  sensors: follow the [README](../README.md#quickstart).
- To check a running system: `python backend/scripts/smoke_test.py`.

## Known limitations

Not in this version:

- **Battery power and the outdoor field test.** The team has no battery, so the
  station needs a cable. It has been run indoors only.
- **Notifications** (Telegram or ntfy) and **edge-AI anomaly detection.**
- **The LCD display.**
- **Game feedback on the station** (#35): the API publishes the result of each guess,
  but the station does not light the LED or beep for it yet. The LED and buzzer only
  follow the walk conditions.
- **Third-party weather and air-quality data in the product** (#37). The sources are
  chosen and documented in [`docs/external-data.md`](external-data.md), and the verdict
  can use them, but today it is computed from the station's sensors only.

Things to know:

- The real temperature sensor can be slow, and the station answers within 3 s. A slower
  answer makes the round count as "no reading" (no points, the streak is safe). Play
  one phone at a time in a demo, and run the smoke test first.
- The light sensor needs a calibration with a phone light meter to give exact lux.
- Only a spot with a station has live conditions; the other spots on the map say
  "No data right now".
- The map background needs internet. On the Pi's own hotspot it shows the markers and
  the list only.
- The development passwords (`admin`, `adminadmin`, `nature-guess-dev-token`) are
  public. Change them in `.env` before putting the Pi on a network other people use.
- Open bugs and risks, with their severity: [`docs/qa.md`](qa.md#4-bugs-and-risks).

## Verified

- 320 backend and 88 station tests, lint, and the UI mock against the real game logic
  (400 games, 0 differences).
- The whole chain with a simulated station in Docker, and the README steps on an empty
  computer: [`docs/qa.md`](qa.md).
- Failure of the station, of InfluxDB and of the broker: the game degrades and says why.
- The web UI on emulated iPhone and Android sizes. **Real devices and the real sensors
  are listed in the QA document as the remaining checks.**

## Team

Miren Lepee, Lucas Echeverria, Sara Regalado Aramendi and Luca. Who did what:
[wiki](https://github.com/Mirenlepee/IoT_Final_Project/wiki/Team-and-contributions).

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

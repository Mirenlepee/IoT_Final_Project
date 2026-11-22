# External data sources

Findings of the spike [#30](https://github.com/Mirenlepee/IoT_Final_Project/issues/30):
which third-party data the product uses, what for, and how to call it. It
prepares [#37](https://github.com/Mirenlepee/IoT_Final_Project/issues/37)
(integrate the source into the product) and user story US-08 (*put local
readings in context with a trusted external source*).

All calls were tested on **12 November 2026**. The working example is
[`backend/scripts/external_data_spike.py`](../backend/scripts/external_data_spike.py)
and the responses it saved are in [`samples/external-data/`](samples/external-data/).

## Decision

| Source | Data | Key | Decision | Used for |
|--------|------|-----|----------|----------|
| [Open Data Euskadi — air quality](https://opendata.euskadi.eus/api-air-quality/) | Official hourly air quality per station | No | **Adopted** | Show the official air-quality index of the nearest station next to the game (US-08), and factor it into the walk conditions ([#21](https://github.com/Mirenlepee/IoT_Final_Project/issues/21)) |
| [Open-Meteo](https://open-meteo.com/) | Modelled temperature, humidity and UV index for any point | No | **Adopted** | Compare the station's readings with the forecast ("our sensor says 16.8 °C, the forecast says 16.3 °C") and show the UV index, which the station does not measure |
| [OpenStreetMap (Overpass API)](https://wiki.openstreetmap.org/wiki/Overpass_API) | Named parks of Bilbao with coordinates | No | **Adopted, one-off** | Seed the play spots ([#24](https://github.com/Mirenlepee/IoT_Final_Project/issues/24)) and the map ([#34](https://github.com/Mirenlepee/IoT_Final_Project/issues/34), which already uses OSM tiles) |
| [Euskalmet](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/) | Official weather observations and forecasts | Yes (RS256 JWT) | **Optional, key to request** | Would replace Open-Meteo with official observations if the key arrives in time. Not on the critical path |
| [Bilbao Open Data](https://www.bilbao.eus/opendata/es/catalogo) | Municipal datasets | No | **Discarded** | It has no parks or green-spaces dataset (see below) |

**Why these:** the three adopted sources work today without registration, so
nothing blocks Sprint 2 and Sprint 3 while waiting for an approval. Air quality
and the weather comparison are exactly the "context" US-08 asks for. Parks come
from OSM because the city does not publish them.

## Open Data Euskadi — air quality

- **Base URL:** `https://api.euskadi.eus/air-quality` · **Auth:** none ·
  **Licence:** Open Data Euskadi terms (reuse allowed with attribution).
- **Stations** (GeoJSON): `GET /stations?lang=SPANISH`
- **Hourly readings:** `GET /measurements/hourly/stations/{id}/from/{YYYY-MM-DD}/to/{YYYY-MM-DD}?lang=SPANISH`
- Daily averages: `GET /measurements/daily/stations/{id}/from/{date}/to/{date}?lang=SPANISH`

Stations in Bilbao (id, name): 60 Mazarredo (next to Doña Casilda park and the
Guggenheim), 81 M.ª Díaz de Haro, 62 Europa (Parque Europa), 92 Arraiz (Monte),
211 and 212 (mobile units). 87 Banderas and 88 Feria are tagged "(meteo)" and
only measure weather: 87 returns temperature, humidity and wind, 88 returned no
data.

Example (station 60, 12 Nov 2026 12:00 UTC): index **"Muy buena"**; NO2 9,
PM10 5, PM2.5 2, SO2 5 µg/m³, all "Muy buena".

**Quirks found:**

- **Timestamps are UTC** (`2026-11-12T12:00:00Z`): convert to Europe/Madrid
  before showing them.
- **Data arrive about 2–3 hours late.** At 15:30 local time the latest reading
  was from 13:00 local time (12:00 UTC).
- **Future hours are padded** with `0.0` values and no `airQualityStation` key.
  The latest real reading is the last hour *with* an index, not the last
  element. `"Sin datos"` means the index of that hour is missing.
- Only the pollutants that carry an `airquality` field count towards the index.
- Station detail (`/stations/{id}`) returns 404: use the station list.

**Use in the product:** pick the nearest non-"(meteo)" station to the spot
(haversine distance, done once per spot), fetch every 30 minutes, and show the
index with its time ("Air quality: very good, 13:00, Mazarredo station").
Proposal for #21: if the index is worse than "Buena", the walk conditions
cannot be "good".

## Open-Meteo

- **URL:** `https://api.open-meteo.com/v1/forecast?latitude=43.2658&longitude=-2.9416&current=temperature_2m,relative_humidity_2m,uv_index&timezone=Europe/Madrid`
- **Auth:** none · **Licence:** data under CC BY 4.0, free for non-commercial
  use (fewer than 10 000 calls a day). Attribution "Weather data by
  Open-Meteo.com" in the UI.
- Updated every 15 minutes; `current.time` is already in local time with
  `timezone=Europe/Madrid`.

Example (Doña Casilda, 12 Nov 2026 15:30): 16.3 °C, 85 % humidity, UV 0.05.

**Use in the product:** fetch every 15 minutes and show the forecast next to
the station's reading. It is a *model*, not a measurement, so the UI must say
"forecast". It also gives the station keeper a sanity check of the sensors: a
gap of several degrees for hours points to a sensor in the sun or a fault.

## OpenStreetMap — parks of Bilbao

- **URL:** `POST https://overpass-api.de/api/interpreter` with the query in
  [`external_data_spike.py`](../backend/scripts/external_data_spike.py)
  (`leisure=park` with a name, inside the Bilbao administrative area).
- **Auth:** none, but a descriptive `User-Agent` is expected · **Licence:**
  ODbL, attribution "© OpenStreetMap contributors".
- Result: **113 named parks** with the coordinates of their centre, saved in
  [`osm-bilbao-parks.json`](samples/external-data/osm-bilbao-parks.json).
  Names are mostly in Basque ("Iturrizar Doña Casilda parkea").

**Quirks found:** the public servers are slow (30–40 s for this query) and
often answer 502 or time out. The script retries on a mirror, but **this source
must not be called at runtime.** Run the query once, review the list by hand
(merge parks split into several ways, keep the few spots the team will really
visit) and store them as seed data of the `spots` table.

## Euskalmet

Official observations and forecasts of the Basque Meteorological Agency. Tested
without credentials: `GET https://api.euskadi.eus/euskalmet/stations` answers
`403 NULL_JWT_BEARER`.

How access works, according to the
[how-to page](https://opendata.euskadi.eus/api-euskalmet/-/how-to-use-meteo-rest-services/):

1. Log in and request the API keys at
   <https://api.euskadi.eus/met01uiApiKeyUsersWar/index.jsp>. The documentation
   does not say how long the approval takes. Questions: opendata@euskadi.eus.
2. Every request carries `Authorization: Bearer <JWT>`, a JWT signed with
   **RS256** using the private key, with the claims `aud: "met01.apikey"`,
   `version: "1.0.0"`, `iss` (free text, e.g. the app name), `iat`, `exp` and
   `email` of the key owner.
3. Production base URL: `https://api.euskadi.eus`; the documentation examples
   use the sandbox `https://api.sandbox.euskadi.eus`.

The endpoint paths for Bilbao observations and forecasts could not be checked
without a key. The documentation pages are rendered with JavaScript.

**Decision:** request the key now, since it costs nothing. If it arrives
before Sprint 3, add the Euskalmet call to #37 for official observations;
otherwise Open-Meteo covers the need. Credentials go in `.env`
(`EUSKALMET_EMAIL`, `EUSKALMET_PRIVATE_KEY_PATH`, see
[`.env.example`](../.env.example)), and the private key file stays out of the
repository (`*.pem` is in `.gitignore`).

## Bilbao Open Data — discarded

The full catalogue (356 datasets, read from its RDF export
`https://www.bilbao.eus/opendata/es/catalogo/rdf`) has **no parks, gardens or
green-spaces dataset**. The only nature-related entries are the *Anillo verde
de Bilbao* (GR 228) hiking routes in GPX/KMZ. They could be a later "Could" for
the map, but not a list of spots.

## Rules for the integration (#37)

- **Backend only.** The backend calls the sources, never the browser, so that
  timeouts, caching and future keys stay in one place.
- **Cache** each response (air quality 30 min, Open-Meteo 15 min) so the
  station stays far below any rate limit and works on a slow mobile connection.
- **Never block the game.** Use a short timeout (5 s). If a source is down,
  the UI hides that block. The game itself only depends on the station's
  sensors.
- **Show the source and time** of every external value, and the attributions
  required by each licence.

## How to run the example

From the repository root, with Python 3.11 or newer and no dependencies:

```bash
python backend/scripts/external_data_spike.py                       # Doña Casilda park
python backend/scripts/external_data_spike.py --lat 43.2538 --lon -2.9048   # Parque Europa
python backend/scripts/external_data_spike.py --save-samples docs/samples/external-data
```

## Next steps

- [ ] Request the Euskalmet API key (owner: to be agreed in the team).
- [ ] Choose the real spots from the OSM list and add them as seed data (#24).
- [ ] Integrate air quality and Open-Meteo in the backend and the UI (#37).
- [ ] Agree with #21 whether air quality affects the walk conditions.

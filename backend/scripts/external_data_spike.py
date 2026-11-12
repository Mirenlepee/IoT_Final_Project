"""Spike (#30): call the third-party data sources chosen in docs/external-data.md.

Calls, with no API key:

- Open Data Euskadi air quality: nearest official station to a point and its
  latest real hourly reading (index + pollutants).
- Open-Meteo: current modelled temperature, humidity and UV index at a point,
  to compare with the station's own sensors.
- OpenStreetMap (Overpass API): named parks of Bilbao, to seed the play spots.

Standard library only, so it runs anywhere without installing anything:

    python backend/scripts/external_data_spike.py
    python backend/scripts/external_data_spike.py --lat 43.2538 --lon -2.9048
    python backend/scripts/external_data_spike.py --save-samples docs/samples/external-data

Euskalmet is not called yet: it needs an API key that has been requested (see
docs/external-data.md).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

AIR_QUALITY_API = "https://api.euskadi.eus/air-quality"
OPEN_METEO_API = "https://api.open-meteo.com/v1/forecast"
# Public Overpass servers are often overloaded (HTTP 502/504): try a mirror next.
OVERPASS_SERVERS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

# Overpass asks automated clients to identify themselves.
USER_AGENT = "nature-guess-iot-student-project/0.1"
TIMEOUT_S = 60

# Default point: Doña Casilda Iturrizar park (Bilbao).
DEFAULT_LAT, DEFAULT_LON = 43.2658, -2.9416

# The air-quality API reports "Sin datos" when an hour has no index yet.
NO_INDEX = "Sin datos"


def get_json(url: str, params: dict | None = None, data: dict | None = None, timeout: float = TIMEOUT_S):
    """GET (or POST form ``data``) a URL and decode its JSON body."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    body = urllib.parse.urlencode(data).encode() if data else None
    request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points (haversine formula)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(a))


# --- Open Data Euskadi: air quality -----------------------------------------


def air_quality_stations() -> dict:
    """All air-quality stations of the Basque Country, as GeoJSON."""
    return get_json(f"{AIR_QUALITY_API}/stations", {"lang": "SPANISH"})


def nearest_air_quality_station(stations: dict, lat: float, lon: float) -> dict:
    """The station closest to the point, with its distance in km.

    Stations tagged "(meteo)" only measure weather (no air-quality index), so
    they are skipped.
    """
    candidates = []
    for feature in stations["features"]:
        props = feature["properties"]
        if "(meteo)" in props["name"]:
            continue
        station_lon, station_lat = feature["geometry"]["coordinates"]
        candidates.append(
            {
                "id": props["id"],
                "name": props["name"],
                "municipality": props["location"]["municipality"],
                "distance_km": round(distance_km(lat, lon, station_lat, station_lon), 2),
            }
        )
    return min(candidates, key=lambda s: s["distance_km"])


def air_quality_hourly(station_id: str, today: date) -> list:
    """Hourly readings of a station for yesterday and today (UTC timestamps)."""
    yesterday = today - timedelta(days=1)
    path = f"measurements/hourly/stations/{station_id}/from/{yesterday}/to/{today}"
    return get_json(f"{AIR_QUALITY_API}/{path}", {"lang": "SPANISH"})


def latest_air_quality(hours: list) -> dict | None:
    """The most recent hour that has a real air-quality index.

    The API pads the hours that have not happened yet with zeros and no index,
    and the data arrives with a delay of a few hours, so the last element is not
    the latest reading.
    """
    for hour in reversed(hours):
        station = hour["station"][0] if hour["station"] else {}
        index = station.get("airQualityStation")
        if index and index != NO_INDEX:
            return {
                "time_utc": hour["date"],
                "index": index,
                "pollutants": {
                    m["name"]: {"value": m["value"], "unit": m["unit"], "level": m.get("airquality")}
                    for m in station["measurements"]
                    if "airquality" in m  # only the ones that count towards the index
                },
            }
    return None


# --- Open-Meteo: weather and UV ---------------------------------------------


def open_meteo_current(lat: float, lon: float) -> dict:
    """Current modelled temperature (°C), relative humidity (%) and UV index."""
    return get_json(
        OPEN_METEO_API,
        {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,uv_index",
            "timezone": "Europe/Madrid",
        },
    )


# --- OpenStreetMap: parks of Bilbao -----------------------------------------

BILBAO_PARKS_QUERY = """
[out:json][timeout:60];
area["name"="Bilbao"]["admin_level"="8"]->.bilbao;
(
  way["leisure"="park"]["name"](area.bilbao);
  relation["leisure"="park"]["name"](area.bilbao);
);
out center tags;
"""


def bilbao_parks() -> list[dict]:
    """Named parks of Bilbao with the coordinates of their centre, sorted by name.

    A park split into several OSM ways appears once per way; duplicates by name
    are kept apart here and merged by hand when seeding the spots.
    """
    errors = []
    for server in OVERPASS_SERVERS * 2:  # two rounds: overloads are usually short
        try:
            data = get_json(server, data={"data": BILBAO_PARKS_QUERY}, timeout=120)
            break
        except (urllib.error.URLError, TimeoutError) as error:
            errors.append(f"{server}: {error}")
    else:
        raise RuntimeError("every Overpass server failed:\n  " + "\n  ".join(errors))
    parks = [
        {
            "osm_id": f"{element['type']}/{element['id']}",
            "name": element["tags"].get("name:es", element["tags"]["name"]),
            "lat": element["center"]["lat"],
            "lon": element["center"]["lon"],
        }
        for element in data["elements"]
    ]
    return sorted(parks, key=lambda p: p["name"])


# --- Command line -----------------------------------------------------------


def save(directory: Path, name: str, content) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  saved {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lat", type=float, default=DEFAULT_LAT, help="latitude of the spot")
    parser.add_argument("--lon", type=float, default=DEFAULT_LON, help="longitude of the spot")
    parser.add_argument("--save-samples", type=Path, help="directory where trimmed sample responses are written")
    args = parser.parse_args()
    # The Windows console is not UTF-8 by default and would garble "µg/m3" and "°C".
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    print(f"Spot: {args.lat}, {args.lon}\n")

    stations = air_quality_stations()
    station = nearest_air_quality_station(stations, args.lat, args.lon)
    hours = air_quality_hourly(station["id"], date.today())
    latest = latest_air_quality(hours)
    print(f"Air quality — nearest station: {station['name']} ({station['distance_km']} km)")
    if latest:
        print(f"  {latest['time_utc']}: {latest['index']}")
        for name, p in latest["pollutants"].items():
            print(f"    {name}: {p['value']} {p['unit']} ({p['level']})")
    else:
        print("  no reading with an index in the last two days")

    weather = open_meteo_current(args.lat, args.lon)
    current = weather["current"]
    print(f"\nOpen-Meteo at {current['time']} (local time)")
    print(f"  temperature {current['temperature_2m']} °C, humidity {current['relative_humidity_2m']} %, UV {current['uv_index']}")

    parks = bilbao_parks()
    print(f"\nOpenStreetMap: {len(parks)} named parks in Bilbao, e.g.")
    for park in parks[:5]:
        print(f"  {park['name']} ({park['lat']:.4f}, {park['lon']:.4f})")

    if args.save_samples:
        print()
        save(args.save_samples, "air-quality-stations.json", {**stations, "features": stations["features"][:3]})
        # The latest real hour and the last (padded, future) hour show the quirks.
        real = [h for h in hours if latest and h["date"] == latest["time_utc"]]
        save(args.save_samples, "air-quality-hourly.json", real + hours[-1:])
        save(args.save_samples, "open-meteo-current.json", weather)
        save(args.save_samples, "osm-bilbao-parks.json", parks)


if __name__ == "__main__":
    main()

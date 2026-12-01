"""
weather.py - nedēļas laika prognoze izvēlētai pilsētai un rajonam.

Izmanto bezmaksas Open-Meteo API (nav nepieciešama API atslēga):
  - ģeokodēšana: https://geocoding-api.open-meteo.com
  - prognoze:    https://api.open-meteo.com

Izmanto tikai Python standarta bibliotēku.
"""

import json
import sys
import urllib.parse
import urllib.request
from datetime import date

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

DAYS_LV = ["Pirmdiena", "Otrdiena", "Trešdiena", "Ceturtdiena",
           "Piektdiena", "Sestdiena", "Svētdiena"]

# WMO laika apstākļu kodi -> apraksts latviski
WEATHER_CODES = {
    0: "Skaidrs",
    1: "Pārsvarā skaidrs", 2: "Daļēji mākoņains", 3: "Apmācies",
    45: "Migla", 48: "Sarma un migla",
    51: "Viegla smidzināšana", 53: "Smidzināšana", 55: "Stipra smidzināšana",
    56: "Salstoša smidzināšana", 57: "Stipra salstoša smidzināšana",
    61: "Neliels lietus", 63: "Lietus", 65: "Stiprs lietus",
    66: "Salstošs lietus", 67: "Stiprs salstošs lietus",
    71: "Neliels sniegs", 73: "Sniegs", 75: "Stiprs sniegs",
    77: "Sniega graudi",
    80: "Īslaicīgs lietus", 81: "Lietusgāzes", 82: "Spēcīgas lietusgāzes",
    85: "Sniegputenis", 86: "Stiprs sniegputenis",
    95: "Pērkona negaiss", 96: "Negaiss ar krusu", 99: "Stiprs negaiss ar krusu",
}


def fetch_json(url, params):
    """Nosūta GET pieprasījumu un atgriež JSON atbildi."""
    full_url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full_url, headers={"User-Agent": "weather-py/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_city(name):
    """Atrod pilsētas pēc nosaukuma (līdz 10 rezultātiem)."""
    data = fetch_json(GEO_URL, {"name": name, "count": 10,
                                "language": "lv", "format": "json"})
    return data.get("results", [])


def describe_place(p):
    """Pilsētas apraksts: nosaukums, rajons/novads, reģions, valsts."""
    parts = [p.get("name")]
    for key in ("admin2", "admin1", "country"):
        value = p.get(key)
        if value and value not in parts:
            parts.append(value)
    return ", ".join(parts)


def choose_place(places):
    """Ļauj lietotājam izvēlēties konkrēto pilsētu un rajonu."""
    if len(places) == 1:
        return places[0]

    print("\nAtrastas vairākas vietas:")
    for i, p in enumerate(places, 1):
        print(f"  {i:2}. {describe_place(p)}")

    while True:
        choice = input(f"Izvēlies numuru (1-{len(places)}): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(places):
            return places[int(choice) - 1]
        print("Nepareiza izvēle, mēģini vēlreiz.")


def get_forecast(lat, lon, timezone):
    """Iegūst 7 dienu prognozi koordinātām."""
    return fetch_json(FORECAST_URL, {
        "latitude": lat,
        "longitude": lon,
        "timezone": timezone or "auto",
        "forecast_days": 7,
        "wind_speed_unit": "ms",
        "daily": ",".join([
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "precipitation_probability_max",
            "wind_speed_10m_max",
        ]),
    })


def show_forecast(place, forecast):
    """Attēlo nedēļas prognozi tabulā."""
    d = forecast["daily"]
    title = f"Laika prognoze nedēļai: {describe_place(place)}"
    width = 92

    print("\n" + "=" * width)
    print(title.center(width))
    print(f"(koordinātas: {place['latitude']:.2f}, {place['longitude']:.2f})".center(width))
    print("=" * width)
    print(f"{'Diena':<12}{'Datums':<12}{'Min °C':>8}{'Max °C':>8}"
          f"{'Nokr. mm':>10}{'Varb. %':>9}{'Vējš m/s':>10}   Apraksts")
    print("-" * width)

    for i, day_str in enumerate(d["time"]):
        day = date.fromisoformat(day_str)
        code = d["weather_code"][i]
        prob = d["precipitation_probability_max"][i]
        print(f"{DAYS_LV[day.weekday()]:<12}"
              f"{day.strftime('%d.%m.%Y'):<12}"
              f"{d['temperature_2m_min'][i]:>8.1f}"
              f"{d['temperature_2m_max'][i]:>8.1f}"
              f"{d['precipitation_sum'][i]:>10.1f}"
              f"{(prob if prob is not None else 0):>9}"
              f"{d['wind_speed_10m_max'][i]:>10.1f}"
              f"   {WEATHER_CODES.get(code, f'Kods {code}')}")
    print("=" * width)


def main():
    # Nodrošina pareizu latviešu burtu izvadi Windows konsolē
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=== Nedēļas laika prognoze ===")
    while True:
        city = input("\nIevadi pilsētas nosaukumu (vai Enter, lai izietu): ").strip()
        if not city:
            print("Uz redzēšanos!")
            break

        try:
            places = search_city(city)
            if not places:
                print(f"Pilsēta '{city}' netika atrasta. Mēģini citu nosaukumu.")
                continue

            place = choose_place(places)
            forecast = get_forecast(place["latitude"], place["longitude"],
                                    place.get("timezone"))
            show_forecast(place, forecast)
        except OSError as e:
            print(f"Tīkla kļūda: {e}")
        except (KeyError, ValueError) as e:
            print(f"Neizdevās apstrādāt datus: {e}")


if __name__ == "__main__":
    main()

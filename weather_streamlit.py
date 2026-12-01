"""
weather_streamlit.py - laika prognozes aplikācija latviešu valodā.

Palaišana:
    streamlit run weather_streamlit.py

Datu avoti (bez API atslēgām):
  - Open-Meteo ģeokodēšana, prognoze (līdz 16 d.), ansambļa prognoze (17.-30. d.)
  - Open-Meteo Marine API - jūras ūdens virsmas temperatūra
  - EUMETSAT View (MTG / MSG ģeostacionārie satelīti) - reāllaika attēli
  - NASA GIBS (VIIRS) - vakardienas patiesās krāsas attēls
"""

from datetime import date, timedelta
from io import BytesIO
import math

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from PIL import Image, ImageDraw

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
EUMETSAT_WMS = "https://view.eumetsat.int/geoserver/wms"
GIBS_WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"

MAX_DETERMINISTIC_DAYS = 16  # Open-Meteo parastā prognoze

DAYS_LV = ["P", "O", "T", "C", "Pk", "S", "Sv"]

WEATHER_CODES = {
    0: ("Skaidrs", "☀️"), 1: ("Pārsvarā skaidrs", "🌤️"),
    2: ("Daļēji mākoņains", "⛅"), 3: ("Apmācies", "☁️"),
    45: ("Migla", "🌫️"), 48: ("Sarma un migla", "🌫️"),
    51: ("Viegla smidzināšana", "🌦️"), 53: ("Smidzināšana", "🌦️"),
    55: ("Stipra smidzināšana", "🌧️"), 56: ("Salstoša smidzināšana", "🌧️"),
    57: ("Stipra salstoša smidzināšana", "🌧️"),
    61: ("Neliels lietus", "🌦️"), 63: ("Lietus", "🌧️"), 65: ("Stiprs lietus", "🌧️"),
    66: ("Salstošs lietus", "🌧️"), 67: ("Stiprs salstošs lietus", "🌧️"),
    71: ("Neliels sniegs", "🌨️"), 73: ("Sniegs", "🌨️"), 75: ("Stiprs sniegs", "❄️"),
    77: ("Sniega graudi", "🌨️"),
    80: ("Īslaicīgs lietus", "🌦️"), 81: ("Lietusgāzes", "🌧️"),
    82: ("Spēcīgas lietusgāzes", "⛈️"),
    85: ("Sniegputenis", "🌨️"), 86: ("Stiprs sniegputenis", "❄️"),
    95: ("Pērkona negaiss", "⛈️"), 96: ("Negaiss ar krusu", "⛈️"),
    99: ("Stiprs negaiss ar krusu", "⛈️"),
}

SATELLITE_LAYERS = {
    "Infrasarkanais 10,5 µm (MTG, diena un nakts)": "mtg_fd:ir105_hrfi",
    "Dabīgās krāsas / GeoColour (MTG)": "mtg_fd:rgb_geocolour",
    "Gaisa masas RGB (MSG)": "msg_fes:rgb_airmass",
    "Ūdens tvaiks 6,2 µm (MSG)": "msg_fes:wv062",
    "Nokrišņu intensitāte (MSG H60B)": "msg_fes:h60b",
}

st.set_page_config(page_title="Laika prognoze", page_icon="🌦️", layout="wide")


# ---------------------------------------------------------------- dati
def get_json(url, params):
    resp = requests.get(url, params=params, timeout=20,
                        headers={"User-Agent": "weather-streamlit/1.0"})
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def search_city(name):
    data = get_json(GEO_URL, {"name": name, "count": 10, "language": "lv", "format": "json"})
    return data.get("results", [])


def weather_label(code):
    if pd.isna(code):
        return "–"
    desc, icon = WEATHER_CODES.get(int(code), (f"Kods {int(code)}", "🌡️"))
    return f"{icon} {desc}"


def describe_place(p):
    parts = [p.get("name")]
    for key in ("admin2", "admin1", "country"):
        if p.get(key) and p[key] not in parts:
            parts.append(p[key])
    return ", ".join(parts)


@st.cache_data(ttl=1800, show_spinner=False)
def get_forecast(lat, lon, days):
    data = get_json(FORECAST_URL, {
        "latitude": lat, "longitude": lon, "timezone": "auto",
        "forecast_days": min(days, MAX_DETERMINISTIC_DAYS),
        "wind_speed_unit": "ms",
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,surface_pressure",
        "hourly": "temperature_2m,apparent_temperature,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "apparent_temperature_max,apparent_temperature_min,"
                 "precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
    })
    daily = pd.DataFrame(data["daily"])
    daily["time"] = pd.to_datetime(daily["time"])
    daily["avots"] = "Prognoze"
    hourly = pd.DataFrame(data["hourly"])
    hourly["time"] = pd.to_datetime(hourly["time"])
    return data.get("current", {}), daily, hourly


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def get_long_range(lat, lon, days):
    """17.-30. diena: GFS ansambļa (31 dalībnieks) vidējais un izkliede."""
    data = get_json(ENSEMBLE_URL, {
        "latitude": lat, "longitude": lon, "timezone": "auto", "models": "gfs05",
        "forecast_days": days,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
    })
    raw = pd.DataFrame(data["daily"])
    out = pd.DataFrame({"time": pd.to_datetime(raw["time"])})
    for var in ("temperature_2m_max", "temperature_2m_min", "precipitation_sum"):
        members = raw[[c for c in raw.columns if c == var or c.startswith(var + "_member")]]
        out[var] = members.mean(axis=1)
        out[var + "_lo"] = members.quantile(0.1, axis=1)
        out[var + "_hi"] = members.quantile(0.9, axis=1)
    out["avots"] = "Ansamblis"
    return out


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def get_water_temperature(lat, lon):
    """Jūras virsmas temperatūra. Ja punkts ir uz sauszemes, meklē tuvāko jūras punktu."""
    offsets = [(0, 0)] + [(r * math.cos(a), r * math.sin(a))
                          for r in (0.25, 0.5, 1.0) for a in
                          [i * math.pi / 4 for i in range(8)]]
    for dlat, dlon in offsets:
        data = get_json(MARINE_URL, {
            "latitude": lat + dlat, "longitude": lon + dlon, "timezone": "auto",
            "hourly": "sea_surface_temperature", "forecast_days": 16,
        })
        df = pd.DataFrame(data.get("hourly", {}))
        if df.empty or df["sea_surface_temperature"].isna().all():
            continue
        df["time"] = pd.to_datetime(df["time"])
        df = df.dropna()
        dist = math.hypot(dlat * 111, dlon * 111 * math.cos(math.radians(lat)))
        return df, data["latitude"], data["longitude"], dist
    return None, None, None, None


def bbox(lat, lon, half_lat):
    half_lon = min(half_lat / max(math.cos(math.radians(lat)), 0.2) * 1.0, 40)
    return (max(lat - half_lat, -89), max(lon - half_lon, -180),
            min(lat + half_lat, 89), min(lon + half_lon, 180))


def mark_center(img_bytes, lat, lon, box):
    """Uzzīmē sarkanu punktu izvēlētās pilsētas vietā."""
    img = Image.open(BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    x = (lon - box[1]) / (box[3] - box[1]) * w
    y = (box[2] - lat) / (box[2] - box[0]) * h
    d = ImageDraw.Draw(img)
    d.ellipse([x - 7, y - 7, x + 7, y + 7], outline="red", width=3)
    d.ellipse([x - 2, y - 2, x + 2, y + 2], fill="red")
    return img


@st.cache_data(ttl=900, show_spinner=False)
def get_eumetsat_image(layer, lat, lon, zoom):
    box = bbox(lat, lon, zoom)
    resp = requests.get(EUMETSAT_WMS, timeout=30, params={
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
        "LAYERS": f"{layer},backgrounds:ne_10m_coastline,backgrounds:ne_boundary_lines_land",
        "STYLES": "", "CRS": "EPSG:4326", "BBOX": ",".join(f"{v:.4f}" for v in box),
        "WIDTH": 900, "HEIGHT": 600, "FORMAT": "image/png",
    })
    resp.raise_for_status()
    if not resp.headers.get("content-type", "").startswith("image"):
        raise ValueError("Serveris neatgrieza attēlu")
    return mark_center(resp.content, lat, lon, box)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_gibs_image(lat, lon, today):
    """Mēģina vakardienu un aizvakardienu, NOAA-20 un Suomi NPP satelītus.
    Atgriež (attēls, datums, satelīts)."""
    box = bbox(lat, lon, 2.5)
    last_error = None
    for back in (1, 2):
        day = today - timedelta(days=back)
        for sat, layer in (("NOAA-20", "VIIRS_NOAA20_CorrectedReflectance_TrueColor"),
                           ("Suomi NPP", "VIIRS_SNPP_CorrectedReflectance_TrueColor")):
            try:
                resp = requests.get(GIBS_WMS, timeout=30, params={
                    "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
                    "LAYERS": f"{layer},Coastlines_15m", "STYLES": "", "CRS": "EPSG:4326",
                    "BBOX": ",".join(f"{v:.4f}" for v in box),
                    "WIDTH": 900, "HEIGHT": 600, "FORMAT": "image/jpeg",
                    "TIME": day.isoformat(),
                })
                resp.raise_for_status()
                if resp.headers.get("content-type", "").startswith("image"):
                    return mark_center(resp.content, lat, lon, box), day, sat
                last_error = ValueError("Serveris neatgrieza attēlu")
            except requests.RequestException as e:
                last_error = e
    raise last_error


# ---------------------------------------------------------------- grafiki
def daily_chart(df):
    fig = go.Figure()
    ens = df[df["avots"] == "Ansamblis"]
    if not ens.empty:
        fig.add_trace(go.Scatter(
            x=pd.concat([ens["time"], ens["time"][::-1]]),
            y=pd.concat([ens["temperature_2m_max_hi"], ens["temperature_2m_min_lo"][::-1]]),
            fill="toself", fillcolor="rgba(150,150,150,0.2)", line=dict(width=0),
            name="Ansambļa izkliede (10–90 %)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=df["time"], y=df["temperature_2m_max"], name="Maks. °C",
                             mode="lines+markers", line=dict(color="#e4572e", width=3)))
    fig.add_trace(go.Scatter(x=df["time"], y=df["temperature_2m_min"], name="Min. °C",
                             mode="lines+markers", line=dict(color="#2e86de", width=3),
                             fill="tonexty", fillcolor="rgba(228,87,46,0.08)"))
    if "apparent_temperature_max" in df:
        fig.add_trace(go.Scatter(x=df["time"], y=df["apparent_temperature_max"],
                                 name="Sajūtu maks. °C", line=dict(color="#e4572e", dash="dot")))
        fig.add_trace(go.Scatter(x=df["time"], y=df["apparent_temperature_min"],
                                 name="Sajūtu min. °C", line=dict(color="#2e86de", dash="dot")))
    if not ens.empty:
        fig.add_vline(x=ens["time"].iloc[0] - pd.Timedelta(hours=12),
                      line_dash="dash", line_color="gray")
        fig.add_annotation(x=ens["time"].iloc[0], y=1.02, yref="paper", showarrow=False,
                           text="ilgtermiņa ansamblis →", xanchor="left")
    fig.add_hline(y=0, line_color="lightgray")
    fig.update_layout(title="Dienas temperatūra", yaxis_title="°C", hovermode="x unified",
                      height=430, legend=dict(orientation="h", y=-0.2),
                      margin=dict(t=50, b=10))
    fig.update_xaxes(tickformat="%d.%m")
    return fig


def hourly_chart(df):
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df["time"], y=df["precipitation"], name="Nokrišņi, mm",
                         marker_color="rgba(46,134,222,0.45)", yaxis="y2"))
    fig.add_trace(go.Scatter(x=df["time"], y=df["temperature_2m"], name="Temperatūra °C",
                             line=dict(color="#e4572e", width=2)))
    fig.add_trace(go.Scatter(x=df["time"], y=df["apparent_temperature"], name="Sajūtu °C",
                             line=dict(color="#f0a202", dash="dot")))
    fig.update_layout(title="Temperatūra pa stundām", hovermode="x unified", height=400,
                      yaxis=dict(title="°C"),
                      yaxis2=dict(title="mm", overlaying="y", side="right", showgrid=False,
                                  rangemode="tozero"),
                      legend=dict(orientation="h", y=-0.2), margin=dict(t=50, b=10))
    fig.update_xaxes(tickformat="%d.%m %H:%M")
    return fig


def precip_chart(df):
    fig = go.Figure(go.Bar(x=df["time"], y=df["precipitation_sum"], name="mm",
                           marker_color=["#2e86de" if a == "Prognoze" else "#9bb7d4"
                                         for a in df["avots"]]))
    fig.update_layout(title="Nokrišņu daudzums dienā", yaxis_title="mm", height=300,
                      margin=dict(t=50, b=10))
    fig.update_xaxes(tickformat="%d.%m")
    return fig


def water_chart(df):
    daily = df.set_index("time")["sea_surface_temperature"].resample("D").agg(["min", "mean", "max"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["time"], y=df["sea_surface_temperature"],
                             name="Ūdens °C", line=dict(color="#0fa3b1", width=3),
                             fill="tozeroy", fillcolor="rgba(15,163,177,0.1)"))
    fig.update_layout(title="Jūras ūdens virsmas temperatūra", yaxis_title="°C",
                      hovermode="x unified", height=350, margin=dict(t=50, b=10))
    fig.update_xaxes(tickformat="%d.%m")
    return fig, daily


# ---------------------------------------------------------------- UI
st.title("🌦️ Laika prognoze")

with st.sidebar:
    st.header("Iestatījumi")
    city = st.text_input("Pilsēta", value="Rīga")
    days = st.slider("Prognozes ilgums (dienas)", 1, 30, 7)
    st.caption(f"1.–{MAX_DETERMINISTIC_DAYS}. diena: detalizēta prognoze. "
               f"{MAX_DETERMINISTIC_DAYS + 1}.–30. diena: GFS ansambļa vidējais "
               "(orientējoša tendence).")

if not city.strip():
    st.info("Ievadi pilsētas nosaukumu sānjoslā.")
    st.stop()

try:
    places = search_city(city.strip())
except requests.RequestException as e:
    st.error(f"Tīkla kļūda: {e}")
    st.stop()

if not places:
    st.warning(f"Pilsēta “{city}” netika atrasta.")
    st.stop()

with st.sidebar:
    idx = st.selectbox("Vieta / rajons", range(len(places)),
                       format_func=lambda i: describe_place(places[i]))
place = places[idx]
lat, lon = place["latitude"], place["longitude"]

st.subheader(describe_place(place))
st.caption(f"Koordinātas: {lat:.3f}, {lon:.3f} · augstums: {place.get('elevation', '–')} m")

try:
    with st.spinner("Ielādē prognozi..."):
        current, daily, hourly = get_forecast(lat, lon, days)
        # pēdējā prognozes dienā dažkārt trūkst datu - tādas dienas izmetam
        daily = daily.dropna(subset=["temperature_2m_max", "temperature_2m_min"]).head(days)
        if len(daily) < days:
            long = get_long_range(lat, lon, days)
            long = long[long["time"] > daily["time"].max()]
            daily = pd.concat([daily, long], ignore_index=True)
except requests.RequestException as e:
    st.error(f"Neizdevās ielādēt prognozi: {e}")
    st.stop()

# --- pašreizējie laikapstākļi
if current:
    desc, icon = WEATHER_CODES.get(current.get("weather_code"), ("–", "🌡️"))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Tagad", f"{current['temperature_2m']:.1f} °C", f"{icon} {desc}",
              delta_color="off")
    c2.metric("Sajūtu temperatūra", f"{current['apparent_temperature']:.1f} °C")
    c3.metric("Mitrums", f"{current['relative_humidity_2m']} %")
    c4.metric("Vējš", f"{current['wind_speed_10m']:.1f} m/s")
    c5.metric("Spiediens", f"{current['surface_pressure']:.0f} hPa")

tab_fc, tab_water, tab_sat = st.tabs(["📈 Prognoze", "🌊 Ūdens temperatūra", "🛰️ Satelīta attēli"])

with tab_fc:
    st.plotly_chart(daily_chart(daily), width="stretch")

    hours = hourly[hourly["time"] < hourly["time"].min() + pd.Timedelta(days=min(days, 7))]
    st.plotly_chart(hourly_chart(hours), width="stretch")
    if days > 7:
        st.caption("Stundu grafiks rāda pirmās 7 dienas.")

    st.plotly_chart(precip_chart(daily), width="stretch")

    table = pd.DataFrame({
        "Datums": daily["time"].dt.strftime("%d.%m.%Y"),
        "Diena": daily["time"].dt.weekday.map(lambda d: DAYS_LV[d]),
        "Laiks": daily["weather_code"].map(weather_label),
        "Min °C": daily["temperature_2m_min"].round(1),
        "Maks °C": daily["temperature_2m_max"].round(1),
        "Nokrišņi mm": daily["precipitation_sum"].round(1),
        "Nokr. varb. %": daily.get("precipitation_probability_max"),
        "Vējš m/s": daily.get("wind_speed_10m_max"),
        "Avots": daily["avots"],
    })
    st.dataframe(table, hide_index=True, width="stretch")

with tab_water:
    try:
        with st.spinner("Meklē ūdens temperatūru..."):
            water, wlat, wlon, dist = get_water_temperature(lat, lon)
    except requests.RequestException as e:
        water = None
        st.error(f"Neizdevās ielādēt ūdens temperatūru: {e}")
    if water is None:
        st.info("Šai vietai tuvumā (līdz ~110 km) nav jūras ūdens temperatūras datu.")
    else:
        fig, wdaily = water_chart(water)
        now_val = water["sea_surface_temperature"].iloc[0]
        c1, c2, c3 = st.columns(3)
        c1.metric("Ūdens temperatūra tagad", f"{now_val:.1f} °C")
        c2.metric("Prognozes min / maks",
                  f"{wdaily['min'].min():.1f} / {wdaily['max'].max():.1f} °C")
        c3.metric("Mērījumu punkts", f"{wlat:.2f}, {wlon:.2f}",
                  f"~{dist:.0f} km no pilsētas" if dist > 1 else "pie pilsētas",
                  delta_color="off")
        st.plotly_chart(fig, width="stretch")
        st.caption("Avots: Open-Meteo Marine API (jūras virsmas temperatūra, "
                   "pieejama ~10 dienas uz priekšu). Ezeru un upju temperatūra nav iekļauta.")

with tab_sat:
    col_a, col_b = st.columns([2, 1])
    layer_name = col_a.selectbox("Satelīta kanāls", list(SATELLITE_LAYERS))
    zoom = col_b.select_slider("Apgabals", options=[2, 4, 6, 10, 15], value=6,
                               format_func=lambda z: f"±{z}°")
    try:
        with st.spinner("Ielādē satelīta attēlu..."):
            img = get_eumetsat_image(SATELLITE_LAYERS[layer_name], lat, lon, zoom)
        st.image(img, caption=f"EUMETSAT – {layer_name}, jaunākais pieejamais attēls "
                              "(atjaunojas ik 10–15 min). Sarkanais aplis – izvēlētā vieta.",
                 width="stretch")
    except (requests.RequestException, ValueError, OSError) as e:
        st.warning(f"EUMETSAT attēls nav pieejams: {e}")
    st.caption("EUMETSAT ģeostacionārie satelīti pārklāj Eiropu, Āfriku un Atlantijas okeānu; "
               "citiem reģioniem izmanto NASA attēlu zemāk.")

    st.markdown("#### NASA VIIRS – patiesās krāsas (pēdējais dienas pārlidojums)")
    try:
        with st.spinner("Ielādē NASA attēlu..."):
            gimg, gday, gsat = get_gibs_image(lat, lon, date.today())
        st.image(gimg, caption=f"NASA GIBS, {gsat} VIIRS, {gday:%d.%m.%Y}. "
                               "Ziemā ziemeļu platuma grādos attēls var būt tumšs.",
                 width="stretch")
    except (requests.RequestException, ValueError, OSError) as e:
        st.warning(f"NASA attēls nav pieejams: {e}")

st.caption("Dati: Open-Meteo.com, EUMETSAT, NASA GIBS.")

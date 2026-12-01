# weather_satelite

Laika prognozes aplikācijas latviešu valodā. Datus ņem no bezmaksas avotiem, un API atslēgas nav vajadzīgas.

## Aplikācijas

### `weather.py` – konsoles versija
Prasa ievadīt pilsētu un parāda 7 dienu laika prognozi tabulā. Ja ir vairākas vietas ar tādu nosaukumu, ļauj izvēlēties vajadzīgo (novads, reģions, valsts). Izmanto tikai Python standarta bibliotēku.

```bash
python weather.py
```

### `weather_streamlit.py` – tīmekļa versija (Streamlit)
- Pilsētas un konkrētās vietas vai novada izvēle
- Prognoze no **1 līdz 30 dienām**:
  - 1.–16. diena: detalizēta prognoze
  - 17.–30. diena: GFS ansambļa vidējais un izkliede (aptuvena tendence)
- Temperatūras grafiki: dienas maksimums un minimums, sajūtu temperatūra, temperatūra pa stundām, nokrišņi
- **Jūras ūdens temperatūra.** Ja vieta nav pie jūras, tiek meklēts tuvākais jūras punkts.
- **Satelītattēli:**
  - EUMETSAT reāllaika attēli: infrasarkanais, GeoColour, gaisa masas, ūdens tvaiks, nokrišņi
  - NASA VIIRS patiesās krāsas attēls

```bash
pip install -r requirements.txt
streamlit run weather_streamlit.py
```

## Datu avoti
- [Open-Meteo](https://open-meteo.com): ģeokodēšana, prognoze, ansambļa prognoze, Marine API
- [EUMETSAT View](https://view.eumetsat.int): MTG un MSG ģeostacionāro satelītu attēli
- [NASA GIBS](https://earthdata.nasa.gov/gibs): VIIRS attēli

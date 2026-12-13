<div align="center">

# 💧 RainWise: Rooftop Rainwater Harvesting & Recharge Assessment

**Stand on a roof, answer a few questions, and get the water it can collect, the best structure to build, its size, and a 3D picture of how it works.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![JavaScript](https://img.shields.io/badge/Frontend-HTML%20%7C%20CSS%20%7C%20JS-F7DF1E?logo=javascript&logoColor=black)
![Status](https://img.shields.io/badge/status-research%20prototype-orange)

[**Deploy to Render**](https://render.com/deploy?repo=https://github.com/yash20parab/rtrwh-assessment) · [Quick start](#quick-start) · [How it works](#how-it-works) · [API](#api) · [Limitations](#assumptions-and-limitations)

<!-- Add your live link here once deployed, for example: [**Live demo**](https://your-service.onrender.com) -->

<img src="docs/images/results-3d.png" alt="RainWise result: recommendation, headline numbers and an interactive 3D cutaway" width="430">

</div>

---

## Contents

- [Why this project](#why-this-project)
- [Features](#features)
- [Quick start](#quick-start)
- [Using the app](#using-the-app)
- [How it works](#how-it-works)
- [API](#api)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Testing and validation](#testing-and-validation)
- [Deployment](#deployment)
- [Assumptions and limitations](#assumptions-and-limitations)
- [Data sources and credits](#data-sources-and-credits)
- [Roadmap](#roadmap)
- [Authors](#authors)
- [Licence and disclaimer](#licence-and-disclaimer)

## Why this project

Groundwater is under pressure across India, and rooftop rainwater harvesting (RTRWH) with artificial recharge (AR) is one of the simplest ways to put water back. But deciding **whether a roof should feed a recharge pit, a trench, a well or a tank, and how big that structure must be**, normally needs an engineer, rainfall records and several design manuals. Householders, housing societies and field workers rarely have these on site.

RainWise turns that procedure into a web app that works on a phone. It combines a location-based rainfall lookup, the runoff formula, a rules engine of editable design norms and a visual explanation layer, so the answer is **sized, justified and understandable by someone with no technical background**.

> This is an indicative **planning aid**, not a construction design. See [Assumptions and limitations](#assumptions-and-limitations).

## Features

| | |
|---|---|
| **Fast, on-the-spot inputs** | Location by GPS, map pin or typed coordinates. Roof area typed or **drawn as a polygon on the satellite map**. Roof type, open space, ground type, groundwater depth, existing well, household size and goal. |
| **Real rainfall data** | A typed value, or a 20-year daily archive for the point from [Open-Meteo](https://open-meteo.com), or an offline table of 17 Indian cities when there is no internet. |
| **Runoff and first flush** | Harvest = rainfall × roof area × runoff coefficient, with a first-flush deduction and a monthly breakdown. |
| **Six options evaluated** | Recharge pit, recharge trench, trench with recharge well, existing dugwell, existing tubewell and a storage tank. Each is accepted or rejected **with a stated reason**. |
| **Sizing** | Structures sized from a design-storm volume inside typical dimension ranges. Tank sized from a monthly water balance with a practical minimum and cap. |
| **Interactive 3D cutaway** | Roof, rain, pipes, settling tank, filter, the recommended structure, soil layers and the water table, drawn in the browser with **no 3D library**. Drag to rotate. |
| **Plain-language results** | A one-sentence recommendation, headline numbers, a "where the water goes" bar and a numbered legend that explains every part. |
| **Editable norms** | Every design number lives in [`backend/rules.json`](backend/rules.json) and is tagged as *from source* or *assumption*, so a guide or engineer can change it without touching code. |
| **Regulation hint** | A Greater Mumbai (DP-2034) note when the location and developed plot area apply. |
| **Records and reports** | SQLite history of assessments and a printable report per assessment (save as PDF from the browser). |
| **Phone friendly** | Mobile-first glass-style interface, automatic dark mode, and an HTTPS helper so the phone's GPS button works. |

<p align="center">
  <img src="docs/images/3d-recharge-well.png" alt="3D view of a trench with a recharge well through a clay layer" width="420">
  <img src="docs/images/mobile-results.png" alt="Results on a phone-sized screen" width="190">
</p>

## Quick start

**Requirements:** Python 3.10 or newer.

```bash
git clone https://github.com/yash20parab/rtrwh-assessment.git
cd rtrwh-assessment

python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS / Linux:  source .venv/bin/activate

pip install -r requirements.txt
python -m uvicorn backend.app:app --reload --port 8002
```

Open **http://localhost:8002**. The interactive API documentation is at `/docs`.

To work offline (for example in a lab with no internet), skip the online rainfall lookup:

```bash
# macOS / Linux
RTRWH_ONLINE=0 python -m uvicorn backend.app:app --port 8002
# Windows PowerShell
$env:RTRWH_ONLINE="0"; python -m uvicorn backend.app:app --port 8002
```

### Using it on a phone

1. Connect the phone to the **same Wi-Fi** as the computer and start the server with `--host 0.0.0.0`.
2. Find the computer's address (`ipconfig` on Windows, `ip a` on Linux) and open `http://<that-address>:8002` on the phone. Allow the port in the firewall for private networks if asked.
3. **GPS needs HTTPS.** Phone browsers block the *Use my GPS* button on plain `http://` pages. Either tap the map to drop a pin, or run the bundled HTTPS helper:

   ```bash
   pip install cryptography          # one time
   python scripts/run_https.py       # prints https://<your-address>:8443
   ```

   Open the printed address, tap **Advanced → Proceed** past the certificate warning (it is a certificate made for your own computer), then press **Use my GPS**.

## Using the app

1. **Where is the building?** Press *Use my GPS*, tap the map, or type coordinates. To get the roof area, press *Draw roof on map*, switch to the satellite layer and tap each corner of the roof.
2. **Your roof:** area and roof type.
3. **Ground and space:** open space for a structure, existing well, ground type, depth to groundwater.
4. **Water use and goal:** household size, litres per person per day, and whether you want recharge, storage or both (or let the app decide).
5. Press **Assess this site**. A status line under the location buttons tells you exactly what happened if GPS or the map cannot supply a value.

**Which inputs lead to which result?** Verified with Mumbai rainfall (about 2,200 mm), 5 people, groundwater at 9 m:

| To get | Roof | Ground type | Existing well | Open space |
|---|---|---|---|---|
| Recharge pit | up to 150 m² (e.g. 100) | Soil or rock that water soaks into | none | a few m² or more |
| Recharge trench | over 150 m² (e.g. 200) | Soil or rock that water soaks into | none | about 8 m² or more |
| Trench with recharge well | any (e.g. 150) | Hard clay on top, sandy layer below (depth entered, ≤ 20 m) | none | about 20 m² or more |
| Existing dugwell recharge | any | any | dugwell | a few m² or more (settling tank and filter) |
| Existing tubewell recharge | any | solid hard rock | tubewell | a few m² or more (settling tank and filter) |
| Storage tank only | any | solid hard rock, or no open space, or groundwater shallower than 3 m | none | any |

## How it works

```mermaid
flowchart LR
    A["Site inputs<br/>GPS, map, form"] --> B["Rainfall lookup<br/>typed, Open-Meteo, offline table"]
    B --> C["Runoff<br/>rain x area x coefficient<br/>minus first flush"]
    C --> D["Design storm<br/>volume to hold"]
    D --> E["Rules engine<br/>feasibility of 5 structures + tank"]
    E --> F["Recommendation and size"]
    F --> G["Plain-language result<br/>3D cutaway, report, history"]
```

### The calculation

1. **Runoff:** `gross (m³) = rainfall (m) × roof area (m²) × runoff coefficient`. Coefficients by roof type are 0.80 (RCC), 0.75 (tiled), 0.90 (metal sheet) and 0.85 (asbestos sheet), all inside the 0.75–0.95 rooftop range of the source material.
2. **First flush:** 2 mm of runoff per rain event is thrown away, giving the **net** harvest.
3. **Design storm:** the runoff of a heavy shower held for 15 minutes (40 / 60 / 75 mm/h by annual-rainfall band) is the volume to hold. Dividing by the 30% void ratio of the gravel fill gives the filled volume the structure needs.
4. **Sizing:** each structure gets the number of units and the length that cover that volume while staying inside typical dimensions.
5. **Tank:** a monthly water balance finds the smallest tank that delivers 95% of the achievable supply. The recommended size is the smaller of that and 5 days of demand, with a 10% margin and a practical minimum of one day of demand, rounded up to 0.5 m³.

### Structure selection

| Structure | Suits | Typical size used | Other limits |
|---|---|---|---|
| Recharge pit | Roof up to ~150 m², permeable ground | 1.5 × 2.5 m section, length 2–3 m | At most 2 pits; base ≥ 1 m above the water table |
| Recharge trench | Roof ~150–500 m², permeable ground | 0.75 × 1.25 m section, length 10–20 m | Base ≥ 1 m above the water table |
| Trench with recharge well | Impervious top layer, permeable strata within 20 m | 2.0 × 1.5 m section, length 10–30 m, well at the centre | Depth to the permeable layer must be entered |
| Existing dugwell | Shallow aquifer | Settling tank and filter chamber | An existing dugwell must be reported |
| Existing tubewell | Deeper aquifers | Settling tank and filter chamber | An existing tubewell must be reported |
| Storage tank | Fallback, or when storage is requested | 2 m deep, sized as above | Needs a household demand |

Among feasible structures the engine prefers those whose roof-size band fits, then picks by priority: dugwell, pit, trench, trench with well, tubewell. If none is feasible it falls back to storage and explains why recharge was skipped. Every recharge system also lists the **common parts**: roof mesh, settling chamber, first-flush bypass and filter media.

## API

The backend is a small FastAPI service. Full interactive docs are served at `/docs`.

| Route | Method | Purpose |
|---|---|---|
| `/health` | GET | Service status and rules version |
| `/api/rules` | GET | Rules, roof types and ground types used by the form |
| `/api/rainfall?lat=&lon=` | GET | Rainfall summary for a location |
| `/api/selftest` | GET | Reproduces the published worked example (96 m³, 219 m³, ~44%) |
| `/api/assess` | POST | Validates inputs, runs the engine, saves and returns the result |
| `/api/assessments` | GET | Recent assessments |
| `/api/assessments/{id}` | GET | One saved assessment |
| `/report/{id}` | GET | Printable HTML report |

**Example**

```bash
curl -X POST http://localhost:8002/api/assess \
  -H "Content-Type: application/json" \
  -d '{"site_name":"Plot 14","lat":19.076,"lon":72.878,"roof_area_m2":100,
       "roof_type":"rcc","open_space_m2":40,"persons":5,"lpcd":120,
       "soil":"permeable","water_level_m":9,"existing_well":"none","purpose":"auto"}'
```

Abridged response (offline rainfall table, Mumbai):

```json
{
  "id": 1,
  "result": {
    "recommendation": { "mode": "recharge", "summary": "Recharge pit" },
    "runoff": { "coefficient": 0.8, "gross_m3_per_year": 176.0,
                "first_flush_loss_m3": 12.0, "net_m3_per_year": 164.0 },
    "demand": { "annual_m3": 219.0, "coverage_gross_pct": 80.4, "rating": "high" },
    "components": [{
      "name": "Recharge pit",
      "spec": ["1 pit(s), each 1.5 m wide x 2.5 m deep x 2 m long",
               "Total filled volume 7.5 m3 (needed 5.0 m3 at 30% voids)"]
    }]
  }
}
```

Invalid input (zero area, unknown soil, latitude out of range, a missing location and rainfall) returns HTTP 422 with a message.

## Configuration

| Setting | Where | Effect |
|---|---|---|
| `RTRWH_ONLINE=0` | environment | Skip the online rainfall lookup and use the offline table |
| `RTRWH_DB=/path/to/file.db` | environment | Location of the SQLite database (default `data/rtrwh.db`) |
| Design norms | [`backend/rules.json`](backend/rules.json) | Coefficients, design storm, void ratio, structure dimensions, tank rules, regulation text |
| Offline rainfall | [`backend/data/city_rainfall.json`](backend/data/city_rainfall.json) | Indicative annual rainfall and monthly pattern for 17 cities |

Each value in `rules.json` records its `source`, either the reference material or an explicit *assumption*. Edit the file, restart the server, and the engine uses the new norms.

## Project structure

```
rtrwh-assessment/
├── backend/
│   ├── app.py               FastAPI routes and request validation
│   ├── engine.py            Pure-Python sizing and decision engine (no web or DB imports)
│   ├── rainfall.py          Rainfall lookup: typed, Open-Meteo archive, offline table
│   ├── db.py                SQLite assessment history
│   ├── report.py            Printable HTML report
│   ├── rules.json           Editable design norms
│   └── data/city_rainfall.json
├── frontend/
│   ├── index.html  style.css  app.js     Form, map, results
│   ├── scene3d.js           Dependency-free interactive 3D cutaway
│   └── vendor/leaflet/      Bundled map library
├── scripts/
│   ├── run_https.py         Serve over HTTPS on the LAN so phone GPS works
│   └── validate_manual.py   Compare app output with hand calculations
├── tests/                   pytest suite (engine, API, data)
├── validation/sample_sites.csv
├── docs/images/             README screenshots
├── render.yaml              One-click deployment blueprint for Render
└── requirements.txt
```

The engine is deliberately independent of the web layer, so it can be tested and reused directly:

```python
from backend.engine import SiteInput, assess

site = SiteInput(roof_area_m2=100,
                 rainfall={"annual_mm": 1200, "monthly_mm": [1] * 12},
                 runoff_coefficient=0.80, persons=5, lpcd=120)
print(assess(site)["runoff"]["gross_m3_per_year"])   # 96.0
```

## Testing and validation

```bash
python -m pytest tests -q            # 66 tests: engine, API, rainfall, report
python scripts/validate_manual.py    # app vs hand calculations, 0.5% tolerance
```

- **Worked example:** the app reproduces the source example exactly: a 100 m² roof, 1,200 mm rain and coefficient 0.80 give **96 m³** a year, against a demand of **219 m³** for five people (about 44%). `GET /api/selftest` runs it.
- **Hand-calculation check:** `validate_manual.py` compares five sample sites in [`validation/sample_sites.csv`](validation/sample_sites.csv) and writes a deviation report. All are within tolerance.
- **Automated tests** cover the runoff formula, structure selection and sizing limits, infeasibility reasons, the tank water balance (including a practical minimum), input validation, rainfall fallbacks, report escaping and the 3D data contract. Tests run with the online lookup switched off so they never touch the network.

**What this does and does not show.** The comparison confirms the code implements its formulas. The sample sites are illustrative and the hand values were prepared by the project team, so it does **not** show that the norms suit a given real site. Testing on surveyed buildings, local rainfall records and a user trial is still open (see [Roadmap](#roadmap)).

## Deployment

GitHub Pages cannot run a Python backend, so host the app on a service that runs Python and let it deploy from this repository. A ready blueprint is included.

1. Push this repository to GitHub.
2. On [Render](https://render.com), choose **New → Blueprint**, select the repository and click **Apply** (or use the *Deploy to Render* link at the top).
3. Render reads [`render.yaml`](render.yaml), installs `requirements.txt` and starts `uvicorn backend.app:app --host 0.0.0.0 --port $PORT`.

The deployed address is HTTPS, so **GPS works on phones**. On Render's free plan the service sleeps after about 15 minutes idle (the first request then takes up to a minute), and saved history is lost on each restart or redeploy because the free disk is temporary.

## Assumptions and limitations

Please read these before relying on any number.

- **Planning estimate only.** Not a construction design, site survey or hydrogeological study. Confirm with a qualified engineer or the local authority.
- **Working assumptions.** The roof coefficients per roof type, design-storm intensity bands (40/60/75 mm/h) and 15-minute duration, 30% void ratio, 3 m minimum water-table depth, filter rate, 2 mm first flush, 5-day tank cap and the preferred roof-size bands are **assumptions** inside ranges from the source material. They are marked as such in `rules.json` and should be confirmed against the CGWB manual.
- **Design storm.** The source material says design should use maximum daily rainfall. The app sizes on the peak-intensity assumption above and only *reports* the wettest-day runoff.
- **Rainfall data.** The online source is gridded reanalysis data and can understate local extreme storms. The offline table is approximate. Neither replaces IMD station records.
- **Monthly tank balance.** It smooths out individual storms. A household that needs more water than the roof yields in every month gets a practical minimum tank (about one day of demand), and the app says so.
- **Regulation note.** The Greater Mumbai thresholds come from secondary sources, differ between sources, and are flagged *verify* in the app.
- **Water quality.** Harvested water is treated as non-potable unless it is properly treated and tested.
- **3D view.** An illustration; proportions are not to scale.
- **Privacy and security.** Coordinates are stored with each saved assessment. There is no authentication, so do not expose a public deployment with sensitive data. Add user accounts and record deletion before wider use.
- **Not field-validated.** No real surveyed buildings or user trial yet.

## Data sources and credits

- **Design norms and worked example:** National Water Mission orientation material on rooftop rainwater harvesting (2020); CGWB *Manual on Artificial Recharge of Ground Water* and CGWB standard designs for roof top rainwater harvesting (Delhi, 2007).
- **Rainfall:** weather data by [Open-Meteo.com](https://open-meteo.com) (CC BY 4.0).
- **Maps:** [Leaflet](https://leafletjs.com) (BSD-2-Clause, bundled), map tiles © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, satellite imagery © Esri.
- **Regulation summaries:** Citizen Matters (2024) and the Centre for Science and Environment, on Greater Mumbai DP-2034 and rainwater harvesting legislation.

## Roadmap

- [ ] Confirm all design values against the full CGWB manual and settle the design storm on maximum daily rainfall.
- [ ] Use IMD station rainfall instead of gridded data.
- [ ] Daily (not monthly) water-balance simulation for tank sizing.
- [ ] Validate against surveyed buildings and expert designs; run a small user trial.
- [ ] Estimate cost and the likely groundwater-level effect of recharge.
- [ ] Detect roof area automatically from imagery or building footprints.
- [ ] User accounts, access control and deletion of stored locations.
- [ ] Regulations and standard designs for more cities.

## Authors

Developed as a **Research Project (MCARP31)** for the **Master of Computer Application, Semester III (2026–27)**, University of Mumbai, at **NCRD's Sterling Institute of Management Studies**, Nerul, Navi Mumbai.

- **Yash Parab** ([@yash20parab](https://github.com/yash20parab))
- **Aniket Lad**

Under the guidance of **Prof. Sushma Sumant**.

## Licence and disclaimer

No open-source licence has been chosen yet, so all rights are reserved by the authors until a `LICENSE` file is added. If you want others to reuse the code, add one (for example MIT).

The software is provided as is, as an indicative planning aid. The authors accept no liability for decisions or construction based on its output.

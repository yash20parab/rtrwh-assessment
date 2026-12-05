# On-Spot RTRWH & Artificial Recharge Assessment App

Software solution for the MCARP31 project: *Designing and development of an application for on-spot assessment of roof top rain water harvesting and artificial recharge potential and size of RTRWH and AR.*

Stack mirrors the Smart Waste project: **Python + FastAPI backend, HTML/CSS/JavaScript frontend, SQLite history, pytest tests.**

## Run

```bash
pip install -r requirements.txt
python -m uvicorn backend.app:app --reload --port 8002
# open http://localhost:8002  (works on a phone on the same network: http://<pc-ip>:8002)
python -m pytest tests -q            # 63 tests
python scripts/validate_manual.py    # app vs hand calculations (H1)
```
Set `RTRWH_ONLINE=0` to skip the online rainfall source.

## What it does (maps to your slides)

| Slide 13 block | Implementation |
|---|---|
| Inputs: GPS, roof area (typed or drawn), roof type, open space, demand, soil, water level | `frontend/` mobile-first form; Leaflet map with GPS and tap-to-draw roof polygon (geodesic area) |
| Rainfall lookup | `backend/rainfall.py`: user value, else Open-Meteo 20-year daily archive (annual, monthly pattern, rain days, wettest day), else offline city table |
| Runoff = rainfall × area × coefficient | `engine.runoff_volume_m3`; coefficients per roof type in `rules.json` |
| Rules: store or recharge | `engine.assess`: evaluates every structure, explains why each is or isn't feasible, picks one by priority |
| Size pit / trench / trench+well / dugwell / tubewell / tank | Sized from design-storm volume against the slide's typical dimension ranges; tank from a monthly water balance |
| Outputs + short report | Harvestable m³/yr, recommended structure and size, water balance, monthly chart, printable report at `/report/<id>` |

Rules are data (`backend/rules.json`), as slide 15 proposes, so the guide can edit norms without touching code.

## GPS on a phone

Phone browsers only allow the **Use my GPS** button on secure (https) pages, so it does not work on `http://192.168.x.x:8002`. Pick one:

1. **HTTPS helper (recommended).** Once: `pip install cryptography`. Then run `python scripts/run_https.py` and open the printed `https://<your-pc-ip>:8443` address on the phone. Tap *Advanced* then *Proceed* past the certificate warning (it is your own computer's self-signed certificate), and press *Use my GPS*. The first run may need the Windows Firewall prompt allowed for Private networks.
2. **Tap the map.** No GPS is needed: tap the building on the map (switch to Satellite) to drop the pin, or type the coordinates.
3. **Chrome flag (Android, testing only).** Open `chrome://flags`, search *Insecure origins treated as secure*, add `http://<your-pc-ip>:8002`, enable it and relaunch Chrome.

On a PC the button needs the browser's location permission and, on Windows, *Settings > Privacy & security > Location* turned on. The app now shows the exact reason next to the buttons if it cannot get a position, and it retries with lower accuracy before giving up.

The Leaflet map library is bundled in `frontend/vendor/leaflet`, so only the map tiles and rainfall lookup need internet.

## Visual design and 3D view

- Apple-style frosted-glass interface (translucent blurred cards, soft gradient background, automatic dark mode, reduced-motion support).
- Results open with a plain-language recommendation, four headline numbers, then an **interactive 3D cutaway** (`frontend/scene3d.js`, no libraries, works offline). It shows the roof, rain, downpipe, settling tank, filter, the recommended structure (pit, trench, trench with recharge well, dugwell, tubewell, and/or storage tank), the soil layers, and the water table, with water flowing through. Drag to rotate, or use Pause spin / See-through ground / Reset view.
- Numbered pins link to a "What you are looking at" legend that explains each part in everyday words. Sizes shown on the model come from the engine (`dimensions` in the API result); the drawing is illustrative, not to scale.
- A "Where the water goes each year" bar splits the harvest into thrown away, used at home, refilling groundwater and overflow.

## How sizing works

1. `Gross = rainfall(mm)/1000 × roof area × coefficient`. This reproduces the slide example (100 m², 1,200 mm, 0.80 → **96 m³**, demand 219 m³, ~44%).
2. First flush (2 mm per rain event) is deducted to get **net** harvest.
3. **Design storm**: peak intensity × 15 min → runoff to hold → ÷ void ratio (30%) = filled volume needed.
4. Each structure is sized to that volume inside the slide's ranges (pit 1–2 × 2–3 × 2–3 m; trench 0.5–1 × 1–1.5 × 10–20 m; trench+well 1.5–3 m wide, 10–30 m long, strata ≤ 20 m). If one unit is too small, more units are added; if space, soil or water table rule it out, it says why.
5. **Tank**: monthly water balance over a repeating year. Result is the smaller of "95% of achievable supply" and 5 days of demand (+10% margin), since a tank bridging a monsoon dry season is impractical. The full-reliability size is shown for comparison.
6. `purpose=auto`: recharge if any structure is feasible, otherwise storage.

## Assumptions to confirm with your guide (all in `rules.json`)

These are **not** from your slides; they are my working defaults:
- Roof coefficients per type (rcc 0.80, tiled 0.75, metal 0.90, asbestos 0.85), all inside the slide's 0.75–0.95 range.
- Design intensity 40/60/75 mm/h by annual rainfall band, 15 min retention, 30% void ratio.
- Minimum water table depth 3 m for recharge, 1 m clearance below pit/trench.
- Preferred roof bands (pit ≤ 150 m², trench 150–500 m²) interpolated from "about 100 m²" and "200–300 m²".
- Filter rate 5 m/h, 2 mm first flush, tank cap of 5 days.
- Offline city rainfall table is **indicative only**; online data is gridded reanalysis and can understate extreme storms. Use IMD data for real designs. Your slide says design should use maximum daily intensity; the app reports the wettest-day runoff but sizes on the storm assumption above, so settle this against the CGWB Manual [1].
- Mumbai thresholds (500 m² under DP-2034) are copied from your secondary sources and flagged "verify".

## Testing (slide 16)

- **Formula checks**: `GET /api/selftest` and tests reproduce the 96 m³ example.
- **Sample-site comparison (H1)**: `scripts/validate_manual.py` compares app output with hand-worked values in `validation/sample_sites.csv` and writes `validation_report.csv`. The five rows are illustrative; replace them with real surveyed buildings and compute `manual_*` independently. Current deviation 0.00%, which only shows the code matches the formula, not that the norms are right.
- **User trial**: not built-in; run it with the form and record time per assessment.

## Limitations

- Planning estimate, not a construction design; no groundwater-level rise or cost model yet.
- Monthly tank simulation smooths storms; daily data would be better.
- No authentication (local demo).
- Roof area from a drawn outline is as accurate as the imagery and your taps.
- Map tiles and the online rainfall source need internet; typed inputs work offline.

## Layout

```
backend/  app.py engine.py rainfall.py db.py report.py rules.json data/city_rainfall.json
frontend/ index.html app.js scene3d.js style.css
tests/    test_engine.py test_api_and_data.py conftest.py
scripts/  validate_manual.py run_https.py      validation/ sample_sites.csv
```

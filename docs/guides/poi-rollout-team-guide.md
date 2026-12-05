# Voyage POI Rollout — 5-Person Team Guide (`VOY-140`)

We are populating the remaining **31 of 35** destinations in parallel across 5 machines (4 cities are already live in Supabase: `bucharest`, `rome`, `palma-de-mallorca`, `interlaken`).

Running on 5 separate IPs finishes everything in **~30–40 minutes** instead of 3+ hours and keeps each person well below Google Maps rate limits.

Each batch writes to its own Supabase Storage folder (`poi-images/<slug>/`), its own PostgreSQL rows (`points_of_interest` / `destination_poi_coverage`), and its **own named report file** (`data/validation/poi_coverage_report_batchN.{json,md}`), so all 5 people can run simultaneously with **zero database or git conflicts**.

---

## 1. One-time setup (~3 minutes)

Make sure **Docker Desktop** is installed and running, and Python **3.12+** is available.

### Switch to the branch and install dependencies

**Windows (PowerShell):**
```powershell
git fetch origin
git checkout base-feat/points-of-interest
git pull
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

**macOS / Linux:**
```bash
git fetch origin
git checkout base-feat/points-of-interest
git pull
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Verify `backend/.env`

Make sure `backend/.env` (gitignored) contains these 3 hosted Supabase keys:
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

### Pre-pull the scraper image (optional — Docker pulls it automatically on first run)
```bash
docker pull gosom/google-maps-scraper
```

---

## 2. Batch assignments (31 remaining cities)

Each batch is balanced with **3 large cities + 3–4 medium/small cities** (~25–40 min total per person, including a 60s cooldown between Google Maps scrapes):

| Batch | Cities | Count | Report files written |
|---|---|---:|---|
| **Batch 1** *(Adrian)* | `paris`, `florence`, `budapest`, `santorini`, `zakynthos`, `bled`, `poiana-brasov` | 7 | `poi_coverage_report_batch1.{json,md}` |
| **Batch 2** | `barcelona`, `prague`, `athens`, `dubai`, `ibiza`, `bansko` | 6 | `poi_coverage_report_batch2.{json,md}` |
| **Batch 3** | `madrid`, `vienna`, `istanbul`, `miami`, `mykonos`, `val-thorens` | 6 | `poi_coverage_report_batch3.{json,md}` |
| **Batch 4** | `lisbon`, `venice`, `tokyo`, `antalya`, `punta-cana`, `cortina-dampezzo` | 6 | `poi_coverage_report_batch4.{json,md}` |
| **Batch 5** | `amsterdam`, `new-york-city`, `marrakech`, `tenerife`, `mamaia`, `tromso` | 6 | `poi_coverage_report_batch5.{json,md}` |

*(Already live in Supabase: `bucharest`, `rome`, `palma-de-mallorca`, `interlaken`.)*

---

## 3. Run your batch

Replace `N` with your batch number (`1`–`5`).

**Preview first (optional — zero scraping / zero DB writes):**
```powershell
.\.venv\Scripts\python.exe -m data.importers.rollout_city --batch N --dry-run
```

**Run your batch end-to-end (scrape + OSM/Wikidata + WebP photos + live Supabase upsert + report):**

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\python.exe -m data.importers.rollout_city --batch N
  ```
- **macOS / Linux:**
  ```bash
  .venv/bin/python -m data.importers.rollout_city --batch N
  ```

*(You can also customize the report suffix with `--report-tag yourname`, e.g. `--batch 2 --report-tag alex` -> writes `poi_coverage_report_alex.{json,md}`.)*

### What happens automatically per city
1. Generates `data/importers/queries/<slug>.txt` (18 search phrases)
2. Runs `gosom/google-maps-scraper` in Docker (~2–5 min/city)
3. Fetches Overpass + Wikidata sights (with automatic 429 retry/backoff)
4. Tags places (29 canonical tags), selects `<= 200` deterministically, resizes & uploads WebP photos (`<= 640px`) to `poi-images/<slug>/`
5. Upserts POIs and eligibility into live Supabase (`points_of_interest` & `destination_poi_coverage`)
6. Writes your separate report `data/validation/poi_coverage_report_batchN.{json,md}`
7. Waits `60s` before starting the next city's Google Maps scrape

### If it stops or gets interrupted
Everything is **cached and resumable**. If Docker hiccups, Wi-Fi drops, or you press `Ctrl+C`:
- Just re-run the **exact same command** (`--batch N`).
- Completed cities are skipped automatically, and any city whose `.jsonl` / OSM / Wikidata files already downloaded will reuse them instead of scraping again.
- If the runner aborts with `detected 'captcha'` or `unusual traffic`, wait ~15–30 minutes (or pass `--cooldown 120`) and re-run `--batch N`.

---

## 4. Commit and push your report

When your batch finishes, commit **only** your own report files (do not touch `poi_coverage_report.json` or `.md`):

```bash
git add data/validation/poi_coverage_report_batchN.json data/validation/poi_coverage_report_batchN.md
git commit -m "data(VOY-140): add POI coverage report for batch N"
git pull --rebase origin base-feat/points-of-interest
git push origin base-feat/points-of-interest
```

You can also inspect any of your cities live immediately by starting the backend + frontend locally and opening `http://localhost:3000/destinations/<slug>`.

---

## 5. Final merge (once all 5 batches are pushed)

One person runs the merge command to combine all `poi_coverage_report*.json` files into the single unified 35-city `data/validation/poi_coverage_report.{json,md}`:

```powershell
git pull origin base-feat/points-of-interest
.\.venv\Scripts\python.exe -m data.importers.rollout_city --merge-reports
```

Then commit the unified `data/validation/poi_coverage_report.{json,md}` (and optionally remove the intermediate `poi_coverage_report_batch*.{json,md}` files once verified).

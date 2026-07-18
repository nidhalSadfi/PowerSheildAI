# PowerShield AI

Industrial **decision-support** platform for predictive maintenance and safe
recovery after power disturbances — hackathon MVP.

> ⚠️ Decision support only. This application does **not** control real
> industrial equipment, and all telemetry, model results and financial figures
> are **simulated** for demonstration.

## Demo narrative

A cold-chain factory runs normally → Compressor B develops bearing degradation
→ vibration and motor temperature rise → an Isolation Forest flags the
abnormal multivariable pattern → machine health drops → undervoltage, then an
outage → the 180 kW generator cannot carry every load → the recovery engine
starts safe, high-priority machines (Cold Storage B is fed by Compressor A at
reduced capacity) → **Compressor B is held for inspection instead of being
restarted** → the dashboard shows the recommendation and the estimated avoided
loss.

## Stack

- **Backend**: Python 3.11, FastAPI, SQLAlchemy + SQLite, Pydantic,
  pandas/NumPy, scikit-learn (Isolation Forest), pytest
- **Frontend**: React 18 + TypeScript + Vite, Recharts, react-i18next
  (English/French), morning & black themes
- **Communication**: REST; an internal deterministic simulator replaces
  hardware (see [docs/WOKWI_INTEGRATION.md](docs/WOKWI_INTEGRATION.md) for the
  optional ESP32 path)

## Quick start

### Backend (port 8000)

```bash
# from the repo root — the virtualenv in .venv already has all dependencies
cd backend
../.venv/bin/uvicorn app.main:app --reload --port 8000
```

The database is created and seeded automatically on startup
(`factory-1` — Smart Cold Chain Factory, 6 machines).

The anomaly-model artifacts are committed; to regenerate them:

```bash
../.venv/bin/python -m app.ai.generate_dataset          # >=5000 normal samples + abnormal regimes
../.venv/bin/python -m app.ai.train_isolation_forest    # trains on NORMAL data only
../.venv/bin/python -m app.ai.evaluate_isolation_forest # per-regime behaviour report
```

Without a trained artifact the API returns an explicit `MODEL_UNAVAILABLE`
state — never random scores.

### Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev        # proxies /api to localhost:8000
```

### Tests

```bash
cd backend && ../.venv/bin/python -m pytest     # 43 tests incl. the e2e scenario
cd frontend && npm test                          # i18n, themes, formatting, layout
```

### Running the demo

1. Open http://localhost:5173, go to **Simulator**, press **Start**.
2. Step through scenarios: `NORMAL` → `EARLY_BEARING_DEGRADATION` (watch
   Compressor B Details: anomaly score, trends, health) → `UNDERVOLTAGE` →
   `OUTAGE` → `POWER_RESTORED` → `GENERATOR_MODE`.
3. On **Recovery Plan**, press **Calculate** — Compressor B is excluded
   (`INSPECTION_REQUIRED`), Cold Storage B runs on Compressor A with a
   dependency warning, Packaging is delayed, and 180/180 kW is allocated.
4. **Financial Impact** shows the simulated estimated avoided loss.

Speed ×5 or ×10 makes scenario transitions quicker; **Reset** restores a
clean, deterministic demo (fixed random seeds).

## Power-source model

Grid and Backup Generator are first-class assets (`GET /api/power-assets`,
`/api/power-assets/{id}/telemetry/*`, `/api/power-assets/{id}/health`), with a
factory power-source state machine (`GET /api/power/source`):
`GRID → NONE → TRANSFER_TO_GENERATOR → GENERATOR → TRANSFER_TO_GRID → GRID`.

On an outage the simulated generator walks `STANDBY → STARTING → STABILIZING →
RUNNING` (configurable timings, no blocking sleeps); once it feeds the bus,
recovery analysis runs **automatically** (`AUTO_RECOVERY_ANALYSIS=true`) and
produces a plan plus `PROPOSED` recommendations — advice only, equipment is
never controlled (`AUTO_EQUIPMENT_CONTROL=false`). Transfer back to the grid
requires sustained stable voltage, then the generator cools down to STANDBY.
Generator fault scenarios (`GENERATOR_START_FAILURE`, `GENERATOR_LOW_FUEL`,
`GENERATOR_OVERLOAD`, `GENERATOR_UNSTABLE_OUTPUT`, `GENERATOR_OVERHEATING`,
`GENERATOR_UNAVAILABLE`) drive deterministic generator rules; when no backup
power exists, `POST /api/recovery/calculate` returns a
`NO_BACKUP_POWER_AVAILABLE` emergency procedure instead of an allocation.

## Architecture

```
backend/app
├── api/          # thin FastAPI routers (no business logic)
├── services/     # simulator, ingestion, rules, trends, health,
│                 # power events, restart risk, allocation,
│                 # recommendations, financial
├── ai/           # dataset generator, IF training/evaluation/inference
├── config.py     # every threshold, weight and cost is configuration
├── models.py     # SQLAlchemy ORM
└── schemas.py    # Pydantic request/response models

frontend/src
├── api/          # single typed API client
├── components/   # StatusBadge, MetricCard, HealthGauge, ChartCard, …
├── hooks/        # usePolling (2 s), useFormatters (locale-aware)
├── i18n/         # en + fr translation catalogs
├── theme/        # ThemeProvider (morning / black, CSS variables)
└── pages/        # Dashboard, Factory, Compressor B, Power, Recovery,
                  # Simulator, Financial, Settings
```

Key design rules:

- One telemetry pipeline for `MOCK` / `WOKWI` / `REAL` sources
  (`POST /api/telemetry`).
- Every score returns its penalty/reason breakdown — the UI translates stable
  backend codes (`INSPECTION_REQUIRED`, `RECENT_UNDERVOLTAGE`, …).
- Degradation is assessed on the last *running* telemetry, so an outage never
  masks a damaged bearing.
- The Isolation Forest is trained on normal-operation data only and detects
  abnormal behaviour; it does not identify failure types. Synthetic-data
  results do not represent production performance.
- UTC timestamps everywhere; recommendations are derived from computed
  results (no LLM, no hard-coded outcomes).

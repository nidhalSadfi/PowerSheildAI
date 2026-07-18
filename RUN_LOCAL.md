# Running PowerShield entirely on this PC (no Node required)

Everything runs locally: FastAPI backend, the pre-built React frontend, and the
Control Dashboard. All three talk to the **same local backend**, so they stay in
sync in real time. (Node/npm aren't installed here, so the frontend is served
from its committed `dist/` build via a tiny Python static+proxy server.)

## One-time setup (already done)
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Start the three services (each in its own terminal)

**1 — Backend (port 8000)**
```bash
cd backend
../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Seeds `factory-1` (6 machines) and loads the Isolation-Forest model on startup.

**2 — Frontend (port 5173)** — serves `dist/` and proxies `/api` to the backend
```bash
cd frontend
python3 serve.py
```
Open **http://localhost:5173**.

**3 — Control Dashboard (port 8090)** — drives the backend simulator, shows live state
```bash
cd wokwi-http
python3 control_server.py
```
Open **http://localhost:8090**.

> Ports are overridable with env vars, e.g. `BACKEND=http://localhost:8000 PORT=8090 python3 control_server.py`.

## How it fits together
```
Control Dashboard (:8090) ──POST /api/simulation/*──┐
                                                     ▼
                                            Backend (:8000)  ── simulator, rules,
                                                     ▲          Isolation Forest,
React frontend (:5173) ──GET /api/*───────────────────┘        health, recovery
```
Both UIs read/drive the one backend — change a scenario on the Control Dashboard
and the React app reflects it within its 2 s poll, and vice-versa.

## Drive the demo (from the Control Dashboard)
1. Pick **Start**, scenario **EARLY** → **ADVANCED**; use **×5 / ×10** to speed
   up. Watch Compressor B: vibration/temperature rise, health falls, decision
   goes `SAFE_TO_RESTART → RESTART_WITH_MONITORING → INSPECTION_REQUIRED`.
2. **UNDERVOLTAGE → OUTAGE** — the backend auto-starts the generator
   (GENERATOR_MODE) and runs recovery analysis; Compressor B becomes `BLOCKED`.
3. **Reset** returns a clean, deterministic state.

## Notes
- If you install Node later, `cd frontend && npm install && npm run dev` gives
  the hot-reload dev server instead of `serve.py` (same result, live rebuild).
- `serve.py` and `control_server.py` are stdlib-only (no pip installs needed).
- Everything is **decision support only** — no equipment is controlled; all
  telemetry, scores and money figures are simulated.

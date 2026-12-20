# Passive CAPTCHA v2 — Design

Date: 2026-12-19
Status: Approved (user said "just go" to the proposed design)

## Intent

Turn the existing passive-CAPTCHA prototype into a deployed, portfolio-grade project
that is clickable from a resume and defensible in interviews for **ML, SDE, full-stack
and data roles**. Each role should find something substantial:

- **ML / data:** honest dataset, behavioral feature engineering, model comparison,
  evaluation on bot types the model never saw, a written results report.
- **SDE / backend:** a real API with a token-verification protocol (reCAPTCHA v3-style),
  database, auth, rate limiting, tests, CI.
- **Full-stack:** an embeddable JS widget, a live demo site, an admin dashboard.
- **DevOps-ish:** Docker, GitHub Actions, live deployment.

## What exists today (v1)

- Flask app (`backend/app.py`) serving a demo "Aadhaar" form, `/submit-data`
  (predict + append to CSV), `/stats`, `/dashboard-data`, `/download-data`, `/dashboard`.
- `script.js` records mousemove/click/scroll events; posts them on submit/unload.
- RandomForest on 4 count features (`timeOnPage`, mouse/click/scroll counts).
- Data: `user_data.csv`, ~704 rows. **Findings:**
  - Only ~33 rows are real human browser sessions; ~300 "human" rows come from
    `simulate_human.py`; 20 rows labeled human carry `FakeBotAgent/1.0`.
  - All 342 bots come from `simulate_bots.py` and have **zero** events, so the
    classes are trivially separable and the reported accuracy is meaningless.
  - Header has 9 columns; the last 8 rows have 10 (a `timestamp` column was added
    later), so `pd.read_csv` fails on the current file.
- Security bugs: client-supplied `label` overrides the model; dashboard and CSV
  download are unauthenticated; CORS `*`; Flask debug mode.
- Repo hygiene: `chromedriver.exe`, model pickles and data files are committed/untracked
  at root; hardcoded absolute Windows path in `selenium_bot.py`; no README,
  requirements, or tests.
- Privacy: the demo collects Aadhaar numbers.

## Goals

1. Server never trusts client-supplied labels or scores.
2. Embeddable widget + token protocol: `assess` → signed one-time token → `verify`.
3. Behavioral feature set computed from raw event streams, shared by training and serving.
4. Honest evaluation: real humans only in the human test set; multiple bot families;
   leave-one-bot-family-out generalization results; precision/recall/ROC-AUC reported.
5. Persistent storage in Postgres; admin-only dashboard.
6. Live deployment with a public demo page, a "run a bot against me" demo, CI, Docker.
7. README that sells it: architecture diagram, results table, live link, screenshots.

## Non-goals

- Competing with commercial bot detection (no device fingerprinting network, no IP
  reputation feeds).
- Multi-tenant self-serve signup / billing. Sites are created by the admin via CLI.
- Mobile/touch-specific modeling (touch events are recorded, not modeled specially).
- Real-time model retraining. Retraining is an offline script run by hand.

## Anti-goals (would make this a failure even if it works)

- Inflated metrics from synthetic-vs-synthetic data. Every reported number must say
  what data it came from.
- Any real PII collected by the public demo (no Aadhaar, no names stored, IPs hashed).
- A live link that's broken or blank when a recruiter clicks it.
- Over-engineering that never ships: each phase must leave a deployable app.

## Approaches considered

1. **Polish the Flask monolith in place** (add DB, auth, better model). Cheapest, but
   the result still looks like a class project and offers little for SDE/full-stack.
2. **Rebuild as a CAPTCHA *service*: FastAPI API + embeddable widget + token
   verification + React dashboard, ML pipeline as its own package.** More work, but
   every role gets a story, and it mirrors how real products (reCAPTCHA v3, Turnstile)
   work. **← chosen**
3. **Microservices (separate inference service, queue, etc.).** Impressive on paper,
   unjustified at this scale; adds deploy cost and fragility. Rejected.

## Architecture

```
 3rd-party page                      Passive CAPTCHA service (one deployable)
 ┌──────────────────┐   POST /api/v1/assess   ┌───────────────────────────────┐
 │ <script widget>  │ ─────────────────────▶  │ FastAPI                       │
 │ collects events  │ ◀── {token} ─────────── │  ├─ features.py (shared w/ ML) │
 └────────┬─────────┘                         │  ├─ model.joblib               │
          │ form submit carries token         │  ├─ token signer (HMAC, 2 min) │
 ┌────────▼─────────┐   POST /api/v1/verify   │  ├─ admin API (JWT cookie)     │
 │ site's backend   │ ─────────────────────▶  │  └─ static: demo + dashboard   │
 └──────────────────┘ ◀─ {success,score,...}  └──────────────┬────────────────┘
                                                             │ SQLAlchemy
                                                       ┌─────▼─────┐
                                                       │ Postgres  │
                                                       └───────────┘
```

### Repo layout (monorepo)

```
api/            FastAPI app (app/main.py, routers/, models.py, db.py, security.py,
                settings.py), alembic/, tests/
ml/             passive_captcha_ml package: features.py, dataset.py, train.py,
                evaluate.py; reports/ (generated metrics + figures); tests/
bots/           bot families: playwright_bot.py, synthetic.py (linear, bezier,
                replay, no-interaction)
widget/         TypeScript embeddable script (built to one small JS file)
dashboard/      React + Vite + TypeScript admin dashboard
demo/           static demo site (signup form + "run a bot" button)
data/           raw/ (legacy CSV, gitignored large files), README on provenance
docs/           specs, architecture diagram
Dockerfile, docker-compose.yml, .github/workflows/ci.yml, README.md
```

The feature extractor lives in `ml/` and is imported by the API, so training and
serving can never drift.

### Token protocol

- `POST /api/v1/assess` — body: `{site_key, events: {moves[], clicks[], scrolls[],
  keys[] (timing only, no key values), focus[]}, meta: {screen, lang, ua, tz}, page_ms}`.
  Server: validates size limits, extracts features, scores (probability human 0–1),
  stores the assessment, returns `{token}` (HMAC-signed via `itsdangerous`, contains
  assessment id, site id, score, issued-at; TTL 120 s). The score is **not** returned
  to the browser in production mode (the demo site can show it via verify).
- `POST /api/v1/verify` — body: `{secret_key, token}`. Server checks signature, TTL,
  site match, and one-time use (marks assessment `verified_at`). Returns
  `{success, score, action_hint: "allow"|"challenge"|"block", assessed_at}`.
  Thresholds per site (defaults: ≥0.7 allow, 0.3–0.7 challenge, <0.3 block).
- Request body cap 256 KB; events truncated to last N=2000 moves server-side.
- Rate limit (slowapi): 30 req/min/IP on assess, 60 on verify.

### Features (v2)

From the move stream: count, duration, mean/std/max speed, mean/std acceleration,
jerk, path straightness (displacement / path length), curvature / angle-change stats,
pause count and longest pause, fraction of identical-timestamp or perfectly regular
intervals (inter-event time std), unique positions ratio. From clicks: count, time
from page load to first click, click-to-previous-move distance (teleport clicks).
From keys: count, inter-key interval mean/std. From scrolls: count, speed stats.
Plus page time and screen size bucket. Missing streams → explicit zero + flag features.
The original 4 features are kept as the **baseline** model for comparison.

### Data plan

- **Legacy data:** loader handles the 9/10-column mismatch; tags each row with
  `source` = `real_human` | `simulated_human` | `simulated_bot` | `suspect` (human label
  + bot UA). Suspect rows are excluded.
- **New real human data:** the demo site has a short "help train the model" mode
  (fill a fake signup form) that labels sessions human-collected. Target ≥ 300 real
  sessions before the headline evaluation; ask friends/classmates. Until then the
  README states the current n honestly.
- **Bot families** (generated by `bots/`): no-interaction (legacy), linear-path mover,
  Bézier+jitter mover, human-trace replay with noise, Playwright real-browser bot
  with scripted mouse paths. Each tagged with its family.
- Labels used for training come only from data provenance, never from model output.

### ML evaluation

- Models: baseline RF(4 features), Logistic Regression, RandomForest, LightGBM on v2 features.
- Splits: stratified, grouped so the same generator run doesn't land in train and test.
- Reports: precision, recall, F1, ROC-AUC, confusion matrix, false-positive rate on
  real humans (the metric that matters for a CAPTCHA), **leave-one-bot-family-out**
  table, feature importance / SHAP summary. Saved to `ml/reports/` as JSON + PNG, and
  summarized in the README.
- Model artifact saved with a metadata JSON (feature list, version, training data
  hash, metrics); API refuses to load a model whose feature list doesn't match.

### Data model (Postgres, SQLAlchemy 2 + Alembic)

- `sites(id, name, site_key, secret_key_hash, allowed_origins[], thresholds, created_at)`
- `assessments(id uuid, site_id, created_at, score, model_version, features jsonb,
  raw_events jsonb, ip_hash, ua, verified_at null, label_source null)`
- `admin_users(id, email, password_hash)` — one seeded from env vars.

Retention: raw_events kept 90 days (cleanup command), features kept.

### Admin dashboard (React)

Login → overview (assessments/day, score histogram, allow/challenge/block split,
verify rate), recent assessments table (click a row to replay the mouse path on a
canvas), model card page (current version + metrics), CSV export of features
(authenticated). Served as static build by FastAPI under `/admin`.

### Demo site

`/` — explains the project in two sentences, a neutral signup form (name/email fields
that are **not stored**), submit → the demo backend route calls verify and shows the
score with an explanation. A "Watch a bot try" button triggers a server-side
synthetic bot run against assess and shows its score side-by-side. Link to GitHub
and the results report.

### Deployment

- Single Docker image (multi-stage: build widget + dashboard with Node, then Python
  slim runtime with uvicorn). `docker-compose.yml` for local Postgres.
- Hosting: Render (web service, free tier) + Neon (free Postgres). Free tier cold
  starts (~30–50 s) are mitigated by a GitHub Actions cron ping during daytime and a
  note in the README; can move to Fly.io later.
- GitHub Actions: ruff + pytest (API and ML, SQLite/Postgres service), widget and
  dashboard typecheck/build, Docker build. Deploy via Render auto-deploy on `main`.
- Secrets via env vars: `DATABASE_URL`, `TOKEN_SECRET`, `ADMIN_EMAIL`,
  `ADMIN_PASSWORD_HASH`, `IP_HASH_SALT`.

### Security & privacy

No PII stored; IP stored as salted hash; keystroke timing only, never key values;
CORS limited to each site's allowed origins for assess (verify is server-to-server);
admin auth via httpOnly JWT cookie; secrets hashed; no debug mode in prod.

## Phasing (each phase ends deployable)

1. **Foundation:** repo restructure, hygiene (.gitignore, remove chromedriver/pickles
   from tracking), legacy data loader with provenance tags, FastAPI skeleton with
   Postgres, tests, Docker, CI. Port v1 behavior minus the label bypass.
2. **ML v2:** feature extractor, bot families, training/eval pipeline, reports.
3. **Protocol + widget:** assess/verify, sites, rate limiting, TS widget, demo site.
4. **Dashboard:** React admin with auth, charts, session replay.
5. **Deploy + polish:** Render/Neon, README, architecture diagram, data-collection drive.

## Decisions left to the builder (Claude's calls, user may override)

- FastAPI over Flask (typed request models, auto OpenAPI docs — good for SDE story).
- LightGBM as the gradient-boosting choice; Playwright over Selenium for the browser bot.
- `itsdangerous` signed tokens rather than JWT for the CAPTCHA token (simpler, no alg
  confusion); JWT only for admin session.
- Chart library in dashboard: Recharts.
- Exact thresholds and feature list may be tuned after the first evaluation.

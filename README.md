# SilentVerify — a passive CAPTCHA

SilentVerify tells humans from bots **without a puzzle**. A small script watches how a visitor
moves the mouse, clicks and scrolls; the server turns those signals into behavioral features and
a model returns a *human score* between 0 and 1. The visitor never sees a challenge.

> **Status: Phase 1 of 5 (foundation).** The service, database, demo and CI are in place with the
> original 4-feature baseline model. The next phase replaces the model and the training data —
> see [Roadmap](#roadmap) and the honest data note below.

## How it works

```
 browser (demo page)                    SilentVerify API (FastAPI)
 ┌───────────────────────┐  POST /api/v1/assess   ┌──────────────────────────────────┐
 │ records moves, clicks,│ ─────────────────────▶ │ validate + cap body (256 KB)     │
 │ scrolls (no form data)│                        │ keep last 2000 moves             │
 │                       │ ◀── {score, label} ─── │ features (shared with training)  │
 └───────────────────────┘                        │ model → P(human)                 │
                                                  │ store assessment (IP hashed)     │
                                                  └────────────────┬─────────────────┘
                                                                   ▼
                                                              PostgreSQL
```

- **The server never trusts the client's verdict.** Any `label`/`score` the browser sends is ignored.
- **One feature extractor** (`ml/passive_captcha_ml/features.py`) is used for both training and
  serving, and the API refuses to start if the model was trained on a different feature list.
- **Privacy:** form fields never leave the browser; IPs are stored only as salted SHA-256 hashes.

## Quickstart

With Docker:

```bash
docker compose up --build
# open http://localhost:8000
```

Without Docker (Python 3.12, SQLite):

```bash
pip install -e "ml[dev]" -e "api[dev]"
python -m alembic -c api/alembic.ini upgrade head
python -m uvicorn app.main:create_app --factory --app-dir api --reload
```

### Configuration

| Variable         | Default               | Notes |
|------------------|-----------------------|-------|
| `DATABASE_URL`   | `sqlite:///./dev.db`  | `postgres://…` URLs (Render, Neon) are accepted and converted |
| `IP_HASH_SALT`   | `dev-salt`            | **Required** with Postgres: a secret of 16+ characters, or the app refuses to start |
| `MODEL_PATH`     | `models/baseline`     | Directory with `model.joblib` and `metadata.json` |
| `DEMO_DIR`       | `demo`                | Static demo page served at `/` |
| `CORS_ORIGINS`   | none                  | JSON list, e.g. `["https://example.com"]` |

Run the checks:

```bash
ruff check .
pytest ml/tests api/tests
```

## Deploy (Render + Neon, free tiers)

1. Create a free Postgres database on [Neon](https://neon.tech) and copy its connection string.
2. On [Render](https://render.com): **New → Blueprint**, pick this repo. It reads `render.yaml`.
3. Paste the Neon string as `DATABASE_URL`. Render generates `IP_HASH_SALT`.
4. Share `https://<your-app>.onrender.com/?collect=1` with friends: those sessions are tagged
   `volunteer` for training (the tag never changes a score).

The free Render plan sleeps after 15 minutes idle; the first visit after that takes ~30–50 s.

## API

`POST /api/v1/assess`

```bash
curl -X POST localhost:8000/api/v1/assess \
  -H 'content-type: application/json' \
  -d '{"events": {"moves": [{"x": 10, "y": 20, "t": 16}], "clicks": [], "scrolls": []},
       "meta": {"lang": "en-GB", "screen_w": 1536, "screen_h": 864},
       "page_ms": 4200}'
# → {"assessment_id": "…", "score": 0.57, "label": "human"}
```

`GET /healthz` → `{"status": "ok", "model_version": "baseline-2026.12.19"}`

Interactive docs: `http://localhost:8000/docs`.

## The data, honestly

The v1 prototype's 704 sessions ([data/README.md](data/README.md)) turned out to be mostly
synthetic: **41** real human sessions, 300 simulated humans, and 342 simulated bots that have
**zero** mouse, click or scroll events. Any model separates that perfectly — the baseline scores
1.0 on accuracy, precision, recall and ROC-AUC — which says nothing about real bots. Phase 2 fixes
the data before claiming any accuracy.

## Repository layout

| Path      | What it is |
|-----------|------------|
| `api/`    | FastAPI service, SQLAlchemy models, Alembic migrations, tests |
| `ml/`     | `passive_captcha_ml`: data loading with provenance, features, training |
| `models/` | Versioned model artifacts (`model.joblib` + `metadata.json`) |
| `demo/`   | The public demo page |
| `data/`   | Legacy dataset and its provenance notes |
| `legacy/` | The original Flask prototype, kept for reference |
| `docs/`   | Design and implementation plans |

## Roadmap

1. **Foundation** — FastAPI + Postgres, tests, Docker, CI. ✅
2. **ML v2** — trajectory features (speed, acceleration, curvature, pauses), realistic bot
   families (linear, Bézier, replay, Playwright), model comparison and leave-one-bot-family-out
   evaluation.
3. **Embeddable widget + token protocol** — site keys, signed one-time tokens, `/verify` for site
   backends (reCAPTCHA v3-style), rate limiting.
4. **Admin dashboard** — React + TypeScript, charts, mouse-path replay.
5. **Deployment** — live on Render + Neon with results in this README.

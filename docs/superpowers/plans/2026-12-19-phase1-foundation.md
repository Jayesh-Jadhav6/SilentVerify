# Passive CAPTCHA v2 — Phase 1: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Flask prototype with a clean, tested FastAPI service + ML package on Postgres that scores sessions with the (ported) baseline model, never trusts client labels, and runs in Docker with CI.

**Architecture:** Monorepo. `ml/` is an installable package (`passive_captcha_ml`) owning data loading, feature extraction and training; `api/` is a FastAPI app (`app`) that imports the feature extractor from `ml/` so training and serving share one code path. Postgres via SQLAlchemy 2 + Alembic; SQLite in tests. The old code moves to `legacy/` for reference.

**Tech Stack:** Python 3.12, FastAPI, pydantic v2 + pydantic-settings, SQLAlchemy 2, Alembic, psycopg 3, pandas, scikit-learn, joblib, pytest, httpx, ruff, Docker, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-19-passive-captcha-v2-design.md` (Phase 1 of 5; phases 2–5 get their own plans).

## Global Constraints

- Server never trusts client-supplied labels or scores; any such fields are ignored.
- No PII stored: no names/emails/ID numbers; IP stored only as salted SHA-256 hash (`IP_HASH_SALT`).
- Request body cap 256 KB; moves truncated server-side to the last 2000.
- Label encoding everywhere: human = 1, bot = 0. Score = probability of human, 0–1.
- Secrets/config only via env vars: `DATABASE_URL`, `IP_HASH_SALT`, `MODEL_PATH`.
- Every reported metric states its data source (`source` provenance tags).
- No debug mode; CORS not opened to `*`.
- Do not delete the user's untracked data files; move them to `data/raw/archive/` (gitignored).

## Review Focus

1. Payload containing `label`, `score` or `prediction` fields → ignored; stored result comes from the model only. (Task 5)
2. Session with zero moves/clicks/scrolls and `page_ms` 0 → features all zero, valid score, no crash. (Tasks 3, 5)
3. Body > 256 KB → 413; 5000 moves → only last 2000 stored and featurized. (Task 5)
4. `DATABASE_URL` given as `postgres://…` (Render/Neon style) → normalized to `postgresql+psycopg://…`. (Task 4)
5. Model file missing or its metadata feature list ≠ extractor's → app fails at startup with a clear message, not on first request. (Tasks 3, 4)

---

## File Structure

```
.gitignore                         new
legacy/                            git mv of backend/ (reference only)
data/raw/legacy_user_data.csv      git mv of user_data.csv
data/raw/archive/                  untracked old files moved here (gitignored)
data/README.md                     provenance notes
ml/pyproject.toml
ml/passive_captcha_ml/__init__.py
ml/passive_captcha_ml/dataset.py   legacy CSV loader + provenance tagging
ml/passive_captcha_ml/features.py  Events dataclass, baseline feature extractor
ml/passive_captcha_ml/model.py     ModelArtifact save/load with metadata check
ml/passive_captcha_ml/train.py     CLI: train baseline, write artifact + metrics
ml/tests/fixtures/legacy_sample.csv
ml/tests/test_dataset.py, test_features.py, test_model.py
models/baseline/model.joblib, models/baseline/metadata.json   (tracked artifact)
api/pyproject.toml
api/app/settings.py, db.py, models.py, schemas.py, scoring.py, main.py
api/app/routers/assess.py, api/app/routers/health.py
api/alembic.ini, api/alembic/env.py, api/alembic/versions/0001_initial.py
api/tests/conftest.py, test_settings.py, test_health.py, test_assess.py
demo/index.html, demo/demo.js, demo/style.css
Dockerfile, docker-compose.yml, .github/workflows/ci.yml, README.md
```

---

### Task 1: Repo hygiene and layout

**Files:** Create `.gitignore`, `data/README.md`; move `backend/` → `legacy/`, `user_data.csv` → `data/raw/legacy_user_data.csv`; untrack `legacy/chromedriver.exe`, `passive_captcha_model.pkl`.

- [ ] **Step 1:** `git mv backend legacy` and `git mv user_data.csv data/raw/legacy_user_data.csv`.
- [ ] **Step 2:** Move untracked `user_data_old.csv`, `user_data.xlsx`, `passive_captcha_model_old.pkl` into `data/raw/archive/` (plain move, not delete).
- [ ] **Step 3:** `git rm --cached legacy/chromedriver.exe passive_captcha_model.pkl`, then move `passive_captcha_model.pkl` into `data/raw/archive/`.
- [ ] **Step 4:** Write `.gitignore`: `__pycache__/`, `*.pyc`, `.venv/`, `.env`, `*.exe`, `*.pkl`, `data/raw/archive/`, `node_modules/`, `dist/`, `.pytest_cache/`, `.ruff_cache/`, `*.db`. Do **not** ignore `models/**/*.joblib`.
- [ ] **Step 5:** Write `data/README.md`: what `legacy_user_data.csv` is, the 9/10-column mismatch, and the provenance findings (≈33 real human, 300 simulated human, 342 simulated bot with zero events, 20 suspect rows).
- [ ] **Step 6:** Verify `git status` shows only renames, the two removals, and the new files; `ls data/raw/archive` lists 4 files.
- [ ] **Step 7:** Commit `chore: restructure repo, move legacy code and data`.

---

### Task 2: Legacy dataset loader with provenance

**Files:** Create `ml/pyproject.toml`, `ml/passive_captcha_ml/__init__.py`, `ml/passive_captcha_ml/dataset.py`, `ml/tests/fixtures/legacy_sample.csv`, `ml/tests/test_dataset.py`.

**Interfaces:**
- Produces: `load_legacy_csv(path: str | Path) -> pd.DataFrame` with columns `timestamp` (str|None), `user_agent`, `language`, `screen_w`, `screen_h`, `page_ms` (int, = timeOnPage*1000), `moves`, `clicks`, `scrolls` (each `list[dict]`), `label` (int 1/0), `source` (str).
- Source values: `"real_human"`, `"simulated_human"`, `"simulated_bot"`, `"suspect"`.

Tagging rules: label bot + UA `FakeBotAgent/1.0` → `simulated_bot`; label human + UA `FakeBotAgent/1.0` → `suspect`; label human + UA exactly `"Mozilla/5.0 (Windows NT 10.0; Win64; x64)"` or `"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"` → `simulated_human`; label human + any other UA → `real_human`; label bot + real-browser UA → `suspect`.

- [ ] **Step 1:** `ml/pyproject.toml`: name `passive-captcha-ml`, requires-python `>=3.12`, deps `pandas>=2.2`, `numpy>=1.26`, `scikit-learn>=1.5`, `joblib>=1.4`; optional `dev = ["pytest>=8", "ruff>=0.6"]`. `pip install -e "ml[dev]"`.
- [ ] **Step 2:** Fixture CSV with the 9-column header and 7 rows: (1) human, Chrome UA, timeOnPage `7.756`; (2) human, UA `Mozilla/5.0 (Windows NT 10.0; Win64; x64)`; (3) human, UA `…x64) AppleWebKit/537.36`; (4) bot, `FakeBotAgent/1.0`, empty events; (5) human, `FakeBotAgent/1.0`; (6) bot, Chrome UA; (7) a 10-column row (leading ISO timestamp), human, Chrome UA.
- [ ] **Step 3: Write failing tests**

```python
def test_loads_mixed_column_counts():
    df = load_legacy_csv(FIXTURE)
    assert len(df) == 7
    assert df.loc[df.timestamp.notna()].shape[0] == 1

def test_provenance_tags():
    df = load_legacy_csv(FIXTURE)
    assert df.source.value_counts().to_dict() == {
        "real_human": 2, "simulated_human": 2, "simulated_bot": 1, "suspect": 2}

def test_events_parsed_and_page_ms_int():
    df = load_legacy_csv(FIXTURE)
    row = df.iloc[0]
    assert isinstance(row.moves, list) and row.page_ms == 7756
    assert set(df.label.unique()) <= {0, 1}

def test_real_file_loads():  # skip if data/raw/legacy_user_data.csv missing
    df = load_legacy_csv(REAL)
    assert len(df) == 704 and (df.source == "simulated_bot").sum() == 342
```

- [ ] **Step 4:** Run `pytest ml/tests/test_dataset.py -v` → FAIL (import error).
- [ ] **Step 5:** Implement with `csv.reader` (set `csv.field_size_limit` high); a 10-field row's first field is `timestamp`, rest map to the 9-column header.
- [ ] **Step 6:** Run tests → PASS.
- [ ] **Step 7:** Commit `feat(ml): legacy dataset loader with provenance tags`.

---

### Task 3: Baseline features, model artifact, training CLI

**Files:** Create `ml/passive_captcha_ml/features.py`, `model.py`, `train.py`; tests `test_features.py`, `test_model.py`; output `models/baseline/{model.joblib,metadata.json}`.

**Interfaces:**
- Consumes: `load_legacy_csv` (Task 2).
- Produces:
  - `@dataclass Events: moves: list[dict]; clicks: list[dict]; scrolls: list[dict]; page_ms: int`
  - `BASELINE_FEATURES: tuple[str, ...] = ("page_s", "mouse_count", "click_count", "scroll_count")`
  - `baseline_features(ev: Events) -> dict[str, float]`
  - `class ModelArtifact: model; metadata: dict` with `save(dir: Path)`, `@classmethod load(dir: Path, expected_features: tuple[str, ...]) -> ModelArtifact` (raises `ModelLoadError` if files missing or `metadata["features"] != list(expected_features)`), `predict_proba_human(rows: list[dict[str, float]]) -> list[float]`.
  - metadata keys: `version` (str, e.g. `"baseline-2026.12.19"`), `features`, `trained_at`, `data_sha256`, `train_sources`, `metrics` (`{"accuracy","precision","recall","roc_auc","n_test","test_sources"}`).
  - CLI: `python -m passive_captcha_ml.train --data data/raw/legacy_user_data.csv --out models/baseline`

Training uses sources `real_human`, `simulated_human`, `simulated_bot` (excludes `suspect`); stratified 80/20 split, `random_state=42`, `RandomForestClassifier(n_estimators=200, random_state=42)`. Metrics computed on test split and also **separately on real_human rows of the test split** (`metrics["real_human_recall"]`). Print a warning that bots are all zero-event and the numbers are not meaningful yet.

- [ ] **Step 1: Failing tests**

```python
def test_empty_session_all_zero():
    f = baseline_features(Events([], [], [], 0))
    assert f == {"page_s": 0.0, "mouse_count": 0.0, "click_count": 0.0, "scroll_count": 0.0}

def test_counts_and_seconds():
    f = baseline_features(Events([{"x":1,"y":1,"t":0}]*3, [{}], [], 2500))
    assert f["page_s"] == 2.5 and f["mouse_count"] == 3 and f["click_count"] == 1

def test_artifact_roundtrip(tmp_path): ...  # train tiny RF, save, load, proba in [0,1]
def test_load_rejects_feature_mismatch(tmp_path):
    with pytest.raises(ModelLoadError): ModelArtifact.load(tmp_path, ("other",))
def test_load_missing_dir_raises(tmp_path):
    with pytest.raises(ModelLoadError): ModelArtifact.load(tmp_path / "nope", BASELINE_FEATURES)
def test_train_cli_on_fixture(tmp_path):  # run main([...]) on fixture → files exist, metadata["features"] == list(BASELINE_FEATURES)
```

- [ ] **Step 2:** Run `pytest ml/tests -v` → new tests FAIL.
- [ ] **Step 3:** Implement `features.py`, `model.py` (joblib for model, json for metadata), `train.py` (argparse `main(argv=None)`).
- [ ] **Step 4:** Run `pytest ml/tests -v` → PASS.
- [ ] **Step 5:** Train the real artifact: `python -m passive_captcha_ml.train --data data/raw/legacy_user_data.csv --out models/baseline`; expect `metadata.json` with metrics and warning printed.
- [ ] **Step 6:** Commit `feat(ml): baseline features, model artifact and training CLI` (include `models/baseline/*`).

---

### Task 4: API skeleton — settings, DB, migration, health

**Files:** Create `api/pyproject.toml`, `api/app/{settings,db,models,main}.py`, `api/app/routers/health.py`, `api/alembic.ini`, `api/alembic/env.py`, `api/alembic/versions/0001_initial.py`, `api/tests/{conftest,test_settings,test_health}.py`.

**Interfaces:**
- Consumes: `ModelArtifact.load`, `BASELINE_FEATURES` (Task 3).
- Produces:
  - `class Settings(BaseSettings)`: `database_url: str = "sqlite:///./dev.db"`, `ip_hash_salt: str = "dev-salt"`, `model_path: Path = Path("models/baseline")`, `cors_origins: list[str] = []`, `max_body_bytes: int = 262_144`, `max_moves: int = 2000`. Validator normalizes `postgres://` and `postgresql://` → `postgresql+psycopg://`.
  - `get_settings() -> Settings` (lru_cache).
  - `db.py`: `Base(DeclarativeBase)`, `make_engine(url) -> Engine`, `get_session()` FastAPI dependency.
  - `models.Assessment`: `id: UUID pk`, `created_at: datetime (UTC, server default)`, `score: float`, `model_version: str`, `features: JSON`, `raw_events: JSON`, `ip_hash: str | None`, `user_agent: str | None`, `verified_at: datetime | None`, `label_source: str | None`. (Use `sqlalchemy.JSON` with `.with_variant(JSONB, "postgresql")`.)
  - `create_app(settings: Settings | None = None) -> FastAPI`: loads model once in lifespan via `ModelArtifact.load(settings.model_path, BASELINE_FEATURES)` → stored on `app.state.model`; failure raises at startup.
  - `GET /healthz` → `{"status": "ok", "model_version": str}`.

- [ ] **Step 1:** `api/pyproject.toml`: name `passive-captcha-api`, deps `fastapi>=0.115`, `uvicorn[standard]>=0.30`, `pydantic-settings>=2.4`, `sqlalchemy>=2.0`, `alembic>=1.13`, `psycopg[binary]>=3.2`, `passive-captcha-ml`; dev `pytest`, `httpx`, `ruff`. `pip install -e ml -e "api[dev]"`.
- [ ] **Step 2: Failing tests**

```python
def test_postgres_scheme_normalized():
    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"

def test_healthz(client):
    r = client.get("/healthz"); assert r.status_code == 200 and r.json()["model_version"].startswith("baseline")

def test_startup_fails_without_model(tmp_path):
    with pytest.raises(ModelLoadError):
        with TestClient(create_app(Settings(model_path=tmp_path, database_url="sqlite://"))): pass
```

`conftest.py`: `client` fixture builds `create_app` with an in-memory SQLite (`StaticPool`), `Base.metadata.create_all`, repo `models/baseline`.
- [ ] **Step 3:** Run `pytest api/tests -v` → FAIL.
- [ ] **Step 4:** Implement settings, db, models, main, health router.
- [ ] **Step 5:** Run tests → PASS.
- [ ] **Step 6:** Alembic: `env.py` reads URL from `get_settings()` and `target_metadata = Base.metadata`; write `0001_initial.py` creating `assessments` (autogenerate then review). Verify: `cd api && alembic upgrade head` against sqlite creates the table.
- [ ] **Step 7:** Commit `feat(api): FastAPI skeleton with settings, DB, migration and health check`.

---

### Task 5: `POST /api/v1/assess` (Phase-1 form, no token yet)

**Files:** Create `api/app/schemas.py`, `api/app/scoring.py`, `api/app/routers/assess.py`, `api/tests/test_assess.py`; modify `api/app/main.py` (include router, body-size middleware).

**Interfaces:**
- Consumes: `Events`, `baseline_features` (Task 3); `Assessment`, `get_session`, `Settings` (Task 4).
- Produces (Phase 3 will add `site_key` and swap the response for a token):
  - `class EventsIn(BaseModel)`: `moves: list[Point] = []`, `clicks: list[Point] = []`, `scrolls: list[ScrollPoint] = []`; `Point{x: float, y: float, t: float}`, `ScrollPoint{y: float, t: float}`.
  - `class MetaIn`: `ua: str | None`, `lang: str | None`, `screen_w: int | None`, `screen_h: int | None` (all `max_length`/bounds sane).
  - `class AssessRequest`: `events: EventsIn`, `meta: MetaIn = MetaIn()`, `page_ms: int = Field(ge=0, le=86_400_000)`; `model_config = ConfigDict(extra="ignore")`.
  - `class AssessResponse`: `assessment_id: UUID`, `score: float`, `label: Literal["human", "bot"]` (human iff score ≥ 0.5).
  - `score_events(model: ModelArtifact, ev: Events) -> tuple[float, dict[str, float]]` in `scoring.py`.
  - `hash_ip(ip: str | None, salt: str) -> str | None` (sha256 hex of `salt + ip`).

Middleware: reject `Content-Length` > `max_body_bytes` with 413 (also check actual body length when header absent). Router truncates `moves` to last `max_moves` before featurizing and storing.

- [ ] **Step 1: Failing tests**

```python
def test_assess_stores_and_returns_score(client, session): ...  # 200, 0<=score<=1, row exists, ip_hash != raw ip
def test_client_label_ignored(client):
    body = bot_like_body() | {"label": "human", "score": 1.0, "prediction": "human"}
    r = client.post("/api/v1/assess", json=body)
    assert r.json()["label"] == client.post("/api/v1/assess", json=bot_like_body()).json()["label"]
    # and stored Assessment.label_source is None
def test_empty_session_scores(client):
    r = client.post("/api/v1/assess", json={"events": {}, "page_ms": 0}); assert r.status_code == 200
def test_body_too_large_413(client):
    r = client.post("/api/v1/assess", content=b"{" + b" " * 300_000 + b"}", headers={"content-type": "application/json"})
    assert r.status_code == 413
def test_moves_truncated(client, session):
    body = {"events": {"moves": [{"x": i % 500, "y": 1, "t": i} for i in range(5000)]}, "page_ms": 5000}
    client.post("/api/v1/assess", json=body)  # ~125 KB, under the cap
    stored = session.query(Assessment).one()
    assert len(stored.raw_events["moves"]) == 2000 and stored.features["mouse_count"] == 2000
def test_invalid_page_ms_422(client):
    assert client.post("/api/v1/assess", json={"events": {}, "page_ms": -1}).status_code == 422
```

- [ ] **Step 2:** Run `pytest api/tests/test_assess.py -v` → FAIL.
- [ ] **Step 3:** Implement schemas, scoring, router, middleware.
- [ ] **Step 4:** Run `pytest api/tests -v` → PASS.
- [ ] **Step 5:** Commit `feat(api): assess endpoint that scores sessions server-side only`.

---

### Task 6: Demo page

**Files:** Create `demo/index.html`, `demo/demo.js`, `demo/style.css`; modify `api/app/main.py` to mount `demo/` at `/` (StaticFiles, `html=True`) **after** API routes; test in `api/tests/test_health.py`.

Page copy: title "Passive CAPTCHA demo"; two-sentence intro ("This form checks whether you're human by how you move, click and scroll — no puzzles. Nothing you type is stored."); fields Name and Email (never sent to the server); Submit → `demo.js` POSTs `{events, meta, page_ms}` to `/api/v1/assess` and shows "Human score: 0.87 → Verified human" or "… → Looks like a bot". Event collection ported from `legacy/static/script.js` but in the new payload shape (`scrolls` use `{y, t}`), with `t` relative to page load (ms), and no `beforeunload` beacon.

- [ ] **Step 1:** Failing test: `client.get("/")` returns 200 and body contains `"Passive CAPTCHA demo"` and no `"aadhaar"` (case-insensitive).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement page and mount. **Step 4:** Run → PASS.
- [ ] **Step 5:** Manual check: `uvicorn app.main:app --reload` (from repo root with `MODEL_PATH=models/baseline`), open `http://127.0.0.1:8000/`, move the mouse, submit → a score appears; a row exists in `dev.db`.
- [ ] **Step 6:** Commit `feat(demo): neutral demo form using the assess API`.

---

### Task 7: Docker, CI, README

**Files:** Create `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.github/workflows/ci.yml`, `README.md`, `api/start.sh`.

- `Dockerfile`: `python:3.12-slim`; copy `ml/`, `api/`, `models/`, `demo/`; `pip install --no-cache-dir ./ml ./api`; non-root user; `CMD ["sh", "api/start.sh"]` where `start.sh` runs `alembic -c api/alembic.ini upgrade head` then `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`. Ensure `create_app()` is exposed as module-level `app`.
- `docker-compose.yml`: `db` (postgres:16, healthcheck) and `api` (build ., `DATABASE_URL=postgres://captcha:captcha@db/captcha`, depends_on healthy db, port 8000).
- `ci.yml`: on push/PR to `main`; job `test`: setup-python 3.12, `pip install -e "ml[dev]" -e "api[dev]"`, `ruff check .`, `pytest ml/tests api/tests`; job `docker`: `docker build .`. Add a Postgres service and run `alembic upgrade head` against it as a migration smoke test.
- `README.md`: one-paragraph pitch, current status ("Phase 1 of 5"), quickstart (`docker compose up`), API example (curl to `/api/v1/assess`), honest data note (link `data/README.md`), roadmap of phases 2–5.

- [ ] **Step 1:** Write files.
- [ ] **Step 2:** Verify `docker compose up --build` → `curl localhost:8000/healthz` returns ok; POST a sample body to `/api/v1/assess` → 200; `docker compose down -v`.
- [ ] **Step 3:** Verify `ruff check .` and `pytest ml/tests api/tests` pass locally.
- [ ] **Step 4:** Commit `build: Docker, compose, CI and README`.

---

## Later phases (separate plans, written after Phase 1 lands)

2. ML v2 — behavioral features, bot families (`bots/`), LightGBM/LogReg comparison, leave-one-bot-family-out evaluation, reports.
3. Protocol + widget — sites table, `site_key`/`secret_key`, signed one-time tokens, `/verify`, rate limiting, per-site CORS, TypeScript widget.
4. Admin dashboard — React + Vite + TS, JWT-cookie login, charts, session replay, feature CSV export.
5. Deploy + polish — Render + Neon, cold-start ping, architecture diagram, results in README, real-human data collection drive.

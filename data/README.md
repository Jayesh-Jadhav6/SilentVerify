# Data

## `raw/legacy_user_data.csv`

Sessions collected by the v1 prototype (Flask app, now in `legacy/`), 704 rows.

**Schema quirk:** the header has 9 columns (`userAgent, language, screenWidth, screenHeight,
timeOnPage, mouseMoves, clicks, scrolls, label`). The last 8 rows have 10 fields because a
leading `timestamp` column was added to the writer later without rewriting the header.
`passive_captcha_ml.dataset.load_legacy_csv` handles both shapes.

**Provenance (what the rows really are):**

| Source tag        | Rows | How identified |
|-------------------|-----:|----------------|
| `simulated_bot`   | 342  | label bot, UA `FakeBotAgent/1.0` — from `legacy/simulate_bots.py`, **zero** mouse/click/scroll events |
| `simulated_human` | 300  | label human, truncated UA from `legacy/simulate_human.py` |
| `real_human`      | ~34  | label human, full real-browser UA |
| `suspect`         | ~21  | contradictory: human label with bot UA, or bot label with real-browser UA — excluded from training |

Because every simulated bot has no events at all, any model separates these classes
trivially. Accuracy on this data says nothing about real bots; Phase 2 adds realistic bot
families and more real human sessions.

## `raw/archive/` (gitignored)

Older local copies (`user_data_old.csv`, `user_data.xlsx`, old model pickles). Kept on disk, not in git.

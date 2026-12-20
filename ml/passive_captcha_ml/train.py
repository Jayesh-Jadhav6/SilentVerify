"""Train the baseline model on the legacy data and write a versioned artifact.

    python -m passive_captcha_ml.train --data data/raw/legacy_user_data.csv --out models/baseline
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from .dataset import load_legacy_csv
from .features import BASELINE_FEATURES, Events, baseline_features
from .model import ModelArtifact

TRAIN_SOURCES = ("real_human", "simulated_human", "simulated_bot")


def _featurize(df: pd.DataFrame) -> pd.DataFrame:
    rows = [
        baseline_features(Events(r.moves, r.clicks, r.scrolls, r.page_ms))
        for r in df.itertuples()
    ]
    return pd.DataFrame(rows, columns=list(BASELINE_FEATURES), index=df.index)


def _metrics(y_true: pd.Series, y_pred, y_prob, sources: pd.Series) -> dict:
    roc = roc_auc_score(y_true, y_prob) if y_true.nunique() == 2 else None
    real = sources == "real_human"
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "roc_auc": None if roc is None else float(roc),
        "real_human_recall": float(y_pred[real.to_numpy()].mean()) if real.any() else None,
        "n_test": int(len(y_true)),
        "test_sources": {k: int(v) for k, v in sources.value_counts().items()},
    }


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    df = load_legacy_csv(args.data)
    df = df[df.source.isin(TRAIN_SOURCES)].reset_index(drop=True)
    X, y = _featurize(df), df.label

    stratify = y if y.value_counts().min() >= 2 else None
    X_tr, X_te, y_tr, y_te, _, src_te = train_test_split(
        X, y, df.source, test_size=0.2, random_state=42, stratify=stratify
    )
    model = RandomForestClassifier(n_estimators=200, random_state=42).fit(X_tr, y_tr)
    human_col = list(model.classes_).index(1) if 1 in model.classes_ else None
    y_prob = model.predict_proba(X_te)[:, human_col] if human_col is not None else [0.0] * len(X_te)
    metrics = _metrics(y_te, model.predict(X_te), y_prob, src_te)

    now = datetime.now(UTC)
    metadata = {
        "version": f"baseline-{now:%Y.%m.%d}",
        "features": list(BASELINE_FEATURES),
        "sklearn_version": sklearn.__version__,
        "trained_at": now.isoformat(),
        "data_sha256": hashlib.sha256(args.data.read_bytes()).hexdigest(),
        "train_sources": {k: int(v) for k, v in df.source.value_counts().items()},
        "metrics": metrics,
    }
    ModelArtifact(model, metadata).save(args.out)

    print(f"Saved {metadata['version']} to {args.out}")
    headline = ("accuracy", "precision", "recall", "roc_auc", "real_human_recall")
    print({k: metrics[k] for k in headline})
    print(
        "WARNING: every simulated bot in the legacy data has zero events, so these numbers "
        "do not reflect performance against real bots."
    )
    return metadata


if __name__ == "__main__":
    main()

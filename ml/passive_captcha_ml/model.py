"""A trained model plus the metadata that says what it expects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
import sklearn

MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"


class ModelLoadError(RuntimeError):
    """The model artifact is missing, unreadable, or doesn't match the feature extractor."""


class ModelArtifact:
    def __init__(self, model: Any, metadata: dict):
        self.model = model
        self.metadata = metadata

    @property
    def features(self) -> list[str]:
        return list(self.metadata["features"])

    def save(self, directory: Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.model, directory / MODEL_FILE)
        metadata_json = json.dumps(self.metadata, indent=2)
        (directory / METADATA_FILE).write_text(metadata_json, encoding="utf-8")

    @classmethod
    def load(cls, directory: Path, expected_features: tuple[str, ...]) -> ModelArtifact:
        directory = Path(directory)
        model_path, meta_path = directory / MODEL_FILE, directory / METADATA_FILE
        if not model_path.is_file() or not meta_path.is_file():
            raise ModelLoadError(f"model artifact not found in {directory.resolve()}")
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ModelLoadError(f"unreadable {METADATA_FILE} in {directory}: {exc}") from exc
        # Pickled models only load reliably in the scikit-learn version that saved them.
        saved_with = metadata.get("sklearn_version")
        if saved_with and saved_with != sklearn.__version__:
            raise ModelLoadError(
                f"model was saved with scikit-learn {saved_with} but {sklearn.__version__} "
                "is installed; install the pinned version or retrain"
            )
        try:
            model = joblib.load(model_path)
        except Exception as exc:  # noqa: BLE001 - surface any load failure as one error type
            raise ModelLoadError(f"could not load model from {directory}: {exc}") from exc
        if metadata.get("features") != list(expected_features):
            raise ModelLoadError(
                f"model features {metadata.get('features')} do not match "
                f"extractor features {list(expected_features)}"
            )
        return cls(model, metadata)

    def predict_proba_human(self, rows: list[dict[str, float]]) -> list[float]:
        frame = pd.DataFrame(rows, columns=self.features)
        human_col = list(self.model.classes_).index(1)
        return [float(p) for p in self.model.predict_proba(frame)[:, human_col]]

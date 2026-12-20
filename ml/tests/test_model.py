import json
from pathlib import Path

import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from passive_captcha_ml.features import BASELINE_FEATURES
from passive_captcha_ml.model import ModelArtifact, ModelLoadError
from passive_captcha_ml.train import main as train_main

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample.csv"


def _tiny_artifact() -> ModelArtifact:
    rows = pd.DataFrame(
        [[0, 0, 0, 0], [10, 200, 2, 3], [1, 0, 0, 0], [8, 150, 1, 0]],
        columns=list(BASELINE_FEATURES),
    )
    model = RandomForestClassifier(n_estimators=5, random_state=0).fit(rows, [0, 1, 0, 1])
    return ModelArtifact(model, {"version": "baseline-test", "features": list(BASELINE_FEATURES)})


def test_artifact_roundtrip(tmp_path):
    _tiny_artifact().save(tmp_path)
    loaded = ModelArtifact.load(tmp_path, BASELINE_FEATURES)
    probs = loaded.predict_proba_human([dict.fromkeys(BASELINE_FEATURES, 0.0)])
    assert len(probs) == 1 and 0.0 <= probs[0] <= 1.0
    assert loaded.metadata["version"] == "baseline-test"


def test_load_rejects_feature_mismatch(tmp_path):
    _tiny_artifact().save(tmp_path)
    with pytest.raises(ModelLoadError):
        ModelArtifact.load(tmp_path, ("other",))


def test_load_missing_dir_raises(tmp_path):
    with pytest.raises(ModelLoadError):
        ModelArtifact.load(tmp_path / "nope", BASELINE_FEATURES)


def test_train_cli_on_fixture(tmp_path):
    train_main(["--data", str(FIXTURE), "--out", str(tmp_path)])
    meta = json.loads((tmp_path / "metadata.json").read_text())
    assert (tmp_path / "model.joblib").exists()
    assert meta["features"] == list(BASELINE_FEATURES)
    assert meta["version"].startswith("baseline-")
    assert "suspect" not in meta["train_sources"]
    for key in ("accuracy", "precision", "recall", "roc_auc", "n_test", "test_sources"):
        assert key in meta["metrics"]


def test_load_rejects_sklearn_version_mismatch(tmp_path):
    artifact = _tiny_artifact()
    artifact.metadata["sklearn_version"] = "0.0.1"
    artifact.save(tmp_path)
    with pytest.raises(ModelLoadError, match="scikit-learn"):
        ModelArtifact.load(tmp_path, BASELINE_FEATURES)


def test_train_records_sklearn_version(tmp_path):
    import sklearn

    train_main(["--data", str(FIXTURE), "--out", str(tmp_path)])
    meta = json.loads((tmp_path / "metadata.json").read_text())
    assert meta["sklearn_version"] == sklearn.__version__

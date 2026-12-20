import hashlib

from passive_captcha_ml.features import Events, baseline_features
from passive_captcha_ml.model import ModelArtifact

HUMAN_THRESHOLD = 0.5


def score_events(model: ModelArtifact, ev: Events) -> tuple[float, dict[str, float]]:
    features = baseline_features(ev)
    return model.predict_proba_human([features])[0], features


def hash_ip(ip: str | None, salt: str) -> str | None:
    if not ip:
        return None
    return hashlib.sha256((salt + ip).encode()).hexdigest()

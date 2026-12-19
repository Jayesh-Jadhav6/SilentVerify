from passive_captcha_ml.features import BASELINE_FEATURES, Events, baseline_features


def test_empty_session_all_zero():
    f = baseline_features(Events([], [], [], 0))
    assert f == {"page_s": 0.0, "mouse_count": 0.0, "click_count": 0.0, "scroll_count": 0.0}


def test_counts_and_seconds():
    f = baseline_features(Events([{"x": 1, "y": 1, "t": 0}] * 3, [{}], [], 2500))
    assert f["page_s"] == 2.5 and f["mouse_count"] == 3 and f["click_count"] == 1


def test_feature_order_matches_constant():
    assert tuple(baseline_features(Events([], [], [], 0))) == BASELINE_FEATURES

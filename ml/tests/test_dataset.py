from pathlib import Path

import pytest

from passive_captcha_ml.dataset import load_legacy_csv

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample.csv"
REAL = Path(__file__).resolve().parents[2] / "data" / "raw" / "legacy_user_data.csv"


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


def test_ten_column_row_maps_fields():
    row = load_legacy_csv(FIXTURE).iloc[6]
    assert row.timestamp == "2025-11-24T15:24:22.204288"
    assert row.language == "en-GB" and row.page_ms == 6250 and row.label == 1


@pytest.mark.skipif(not REAL.exists(), reason="legacy data not present")
def test_real_file_loads():
    df = load_legacy_csv(REAL)
    assert len(df) == 704 and (df.source == "simulated_bot").sum() == 342

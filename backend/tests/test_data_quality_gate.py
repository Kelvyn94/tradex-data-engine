import pandas as pd

from backend.services.aggregation_service import AggregationService
from backend.services.validation_service import ValidationService


def candles(rows):
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def test_valid_candles_pass():
    df = candles([
        ("2026-01-01 00:00", 10, 12, 9, 11, 100),
        ("2026-01-01 01:00", 11, 13, 10, 12, 110),
    ])
    assert ValidationService().validate(df)["status"] == "PASS"


def test_impossible_ohlc_fails_even_in_large_dataset():
    rows = [
        (pd.Timestamp("2026-01-01") + pd.Timedelta(hours=i), 10, 12, 9, 11, 100)
        for i in range(100)
    ]
    rows[50] = (pd.Timestamp("2026-01-03 02:00"), 10, 8, 9, 11, 100)
    report = ValidationService().validate(candles(rows))
    assert report["bad_ohlc_rows"] == 1
    assert report["status"] == "FAIL"


def test_missing_columns_fail():
    df = pd.DataFrame({"timestamp": pd.to_datetime(["2026-01-01"]), "open": [1]})
    assert ValidationService().validate(df)["status"] == "FAIL"


def test_duplicate_timestamp_fails():
    df = candles([
        ("2026-01-01 00:00", 10, 12, 9, 11, 100),
        ("2026-01-01 00:00", 11, 13, 10, 12, 110),
    ])
    assert ValidationService().validate(df)["status"] == "FAIL"


def test_empty_data_fails():
    df = candles([])
    assert ValidationService().validate(df)["status"] == "FAIL"


def test_4h_aggregation_discards_incomplete_buckets():
    timestamps = pd.date_range("2026-01-01 00:00", periods=8, freq="h").delete(2)
    df = pd.DataFrame({
        "timestamp": timestamps,
        "open": range(10, 10 + len(timestamps)),
        "high": range(12, 12 + len(timestamps)),
        "low": range(9, 9 + len(timestamps)),
        "close": range(11, 11 + len(timestamps)),
        "volume": [100] * len(timestamps),
    })
    result = AggregationService.aggregate_4h(df)
    assert result is not None
    assert len(result) == 1
    assert result.iloc[0]["timestamp"] == pd.Timestamp("2026-01-01 04:00:00")


def test_synthetic_cross_rates_are_marked_synthetic():
    from backend.services.synthetic_service import SyntheticService

    xauusd = candles([
        ("2026-01-01 00:00", 2045, 2055, 2040, 2050, 1000),
    ])
    eurusd = candles([
        ("2026-01-01 00:00", 1.105, 1.11, 1.10, 1.108, 0),
    ])

    xaueur = SyntheticService.create_xaueur(xauusd, eurusd, "1h")
    xaugpb = SyntheticService.create_xaugbp(xauusd, eurusd, "1h")

    assert xaueur is not None and xaueur["is_synthetic"].all()
    assert xaugpb is not None and xaugpb["is_synthetic"].all()

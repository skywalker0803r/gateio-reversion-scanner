from typing import Iterable

import numpy as np
import pandas as pd


def closed_candles(rows: Iterable) -> pd.DataFrame:
    rows = list(rows)
    if not rows:
        return pd.DataFrame(columns=["timestamp", "quote_volume", "close", "high", "low", "open"])

    parsed = []
    for row in rows:
        if len(row) >= 7:
            timestamp, quote_volume, close, high, low, open_, base_volume, *rest = row
            parsed.append([timestamp, quote_volume, close, high, low, open_])
        else:
            timestamp, quote_volume, close, high, low, open_, *rest = row
            parsed.append([timestamp, quote_volume, close, high, low, open_])

    frame = pd.DataFrame(parsed, columns=["timestamp", "quote_volume", "close", "high", "low", "open"])
    frame = frame.apply(pd.to_numeric, errors="coerce")
    frame = frame.dropna()
    frame = frame.sort_values("timestamp").drop_duplicates("timestamp", keep="last")
    # Gate.io may include the in-progress candle. Drop it conservatively; signal is t=-2.
    if len(frame) > 1:
        frame = frame.iloc[:-1]
    return frame


def wilder_rsi(series: pd.Series, length: int) -> pd.Series:
    delta = series.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    avg_loss = losses.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def analyze(frame: pd.DataFrame, bb_len: int = 20, bb_std: float = 2.5, rsi_len: int = 14):
    if len(frame) < max(bb_len, rsi_len) + 1:
        return None

    frame = frame.copy()
    frame["bb_mid"] = frame["close"].rolling(bb_len).mean()
    frame["bb_std"] = frame["close"].rolling(bb_len).std(ddof=0)
    frame["bb_upper"] = frame["bb_mid"] + bb_std * frame["bb_std"]
    frame["bb_lower"] = frame["bb_mid"] - bb_std * frame["bb_std"]
    frame["rsi"] = wilder_rsi(frame["close"], rsi_len)

    candle_range = (frame["high"] - frame["low"]).clip(lower=1e-12)
    frame["lower_wick"] = (
        frame[["open", "close"]].min(axis=1) - frame["low"]
    ).clip(lower=0) / candle_range
    frame["upper_wick"] = (
        frame["high"] - frame[["open", "close"]].max(axis=1)
    ).clip(lower=0) / candle_range

    if len(frame) < 2:
        return None
    row = frame.iloc[-1]
    previous = frame.iloc[-2]
    if pd.isna(row[["bb_mid", "bb_std", "rsi"]]).any():
        return None

    std = float(row["bb_std"])
    if std <= 0:
        return None

    z_score = abs(float(row["close"]) - float(row["bb_mid"])) / std
    oversold = (
        (float(row["low"]) < float(row["bb_lower"]) or float(previous["low"]) < float(previous["bb_lower"]))
        and (
            float(row["close"]) >= float(row["bb_lower"])
            or float(row["lower_wick"]) >= 0.45
        )
        and (
            float(row["rsi"]) <= 28
            or (
                float(previous["rsi"]) <= 25
                and float(row["rsi"]) > float(previous["rsi"])
            )
        )
    )
    overbought = (
        (float(row["high"]) > float(row["bb_upper"]) or float(previous["high"]) > float(previous["bb_upper"]))
        and (
            float(row["close"]) <= float(row["bb_upper"])
            or float(row["upper_wick"]) >= 0.45
        )
        and (
            float(row["rsi"]) >= 72
            or (
                float(previous["rsi"]) >= 75
                and float(row["rsi"]) < float(previous["rsi"])
            )
        )
    )

    if not oversold and not overbought:
        return None

    side = "long" if oversold else "short"
    rsi_extreme = (35 - float(row["rsi"])) / 10 if side == "long" else (float(row["rsi"]) - 65) / 10
    wick = float(row["lower_wick"] if side == "long" else row["upper_wick"])
    score = z_score * 1.5 + rsi_extreme * 1.5 + wick * 2.0
    return {
        "side": side,
        "close": float(row["close"]),
        "rsi": float(row["rsi"]),
        "z_score": z_score if side == "long" else -z_score,
        "wick_ratio": wick,
        "score": score,
    }

from __future__ import annotations

import numpy as np
import pandas as pd

from quant_lab.data import normalize_prices, validate_no_future_data
from quant_lab.factor_registry import factor_ids


TECHNICAL_FACTOR_COLUMNS = factor_ids()


def compute_technical_factors(prices: pd.DataFrame) -> pd.DataFrame:
    prices = normalize_prices(prices)
    frames = []
    for _, group in prices.sort_values(["symbol", "date"]).groupby("symbol", group_keys=False):
        frames.append(_compute_symbol(group.copy()))
    data = pd.concat(frames, ignore_index=True)
    validate_no_future_data(data)
    cols = ["date", "as_of_date", "symbol", "industry", "market_cap", "tradable", "is_st", "limit_up", "limit_down"] + TECHNICAL_FACTOR_COLUMNS
    for col in TECHNICAL_FACTOR_COLUMNS:
        if col not in data.columns:
            data[col] = np.nan
    return data[cols].sort_values(["date", "symbol"]).reset_index(drop=True)


def _compute_symbol(group: pd.DataFrame) -> pd.DataFrame:
    close = group["close"].astype(float)
    high = group["high"].astype(float)
    low = group["low"].astype(float)
    open_ = group["open"].astype(float)
    volume = group["volume"].astype(float)
    amount = close * volume
    ret = close.pct_change()
    features: dict[str, pd.Series] = {}

    # ---- EXISTING FACTORS (unchanged) ----

    for window in [5, 10, 20, 60, 120, 250]:
        sma = close.rolling(window, min_periods=max(2, window // 3)).mean()
        ema = close.ewm(span=window, adjust=False, min_periods=max(2, window // 3)).mean()
        rolling_high = high.rolling(window, min_periods=max(2, window // 3)).max()
        rolling_low = low.rolling(window, min_periods=max(2, window // 3)).min()
        vol = ret.rolling(window, min_periods=max(2, window // 3)).std()
        atr = _atr(high, low, close, window)
        features[f"momentum_{window}"] = close / close.shift(window) - 1.0
        features[f"reversal_{window}"] = -features[f"momentum_{window}"]
        features[f"sma_distance_{window}"] = close / sma - 1.0
        features[f"sma_reversion_{window}"] = -features[f"sma_distance_{window}"]
        features[f"ema_distance_{window}"] = close / ema - 1.0
        features[f"volatility_{window}"] = -vol
        features[f"atr_pct_{window}"] = -(atr / close)
        features[f"volume_zscore_{window}"] = _zscore(volume, window)
        features[f"amount_momentum_{window}"] = amount / amount.shift(window) - 1.0
        features[f"price_position_{window}"] = _safe_div(close - rolling_low, rolling_high - rolling_low)
        features[f"donchian_breakout_{window}"] = close / rolling_high - 1.0
        features[f"drawdown_recovery_{window}"] = close / rolling_high - 1.0

    for fast, slow in [(5, 20), (10, 20), (10, 60), (20, 60), (20, 120), (60, 120), (60, 250)]:
        sma_fast = close.rolling(fast, min_periods=max(2, fast // 3)).mean()
        sma_slow = close.rolling(slow, min_periods=max(2, slow // 3)).mean()
        ema_fast = close.ewm(span=fast, adjust=False, min_periods=max(2, fast // 3)).mean()
        ema_slow = close.ewm(span=slow, adjust=False, min_periods=max(2, slow // 3)).mean()
        features[f"sma_cross_{fast}_{slow}"] = sma_fast / sma_slow - 1.0
        features[f"ema_cross_{fast}_{slow}"] = ema_fast / ema_slow - 1.0
        features[f"ma_compression_{fast}_{slow}"] = -(sma_fast / sma_slow - 1.0).abs()

    for window in [6, 9, 14, 20, 30]:
        rsi = _rsi(close, window)
        features[f"rsi_{window}"] = rsi
        features[f"rsi_reversal_{window}"] = 1.0 - rsi

    for window in [10, 20, 60]:
        mid = close.rolling(window, min_periods=max(2, window // 3)).mean()
        std = close.rolling(window, min_periods=max(2, window // 3)).std()
        z = _safe_div(close - mid, std)
        features[f"bollinger_z_{window}"] = z
        features[f"bollinger_reversion_{window}"] = -z
        features[f"bollinger_width_{window}"] = -_safe_div(4.0 * std, mid)

    ema12 = close.ewm(span=12, adjust=False, min_periods=4).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=9).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9, adjust=False, min_periods=3).mean()
    features["macd_hist"] = dif - dea
    features["macd_cross_strength"] = dif - dea

    low9 = low.rolling(9, min_periods=3).min()
    high9 = high.rolling(9, min_periods=3).max()
    rsv = 100 * _safe_div(close - low9, high9 - low9)
    k = rsv.ewm(alpha=1 / 3, adjust=False).mean()
    d = k.ewm(alpha=1 / 3, adjust=False).mean()
    j = 3 * k - 2 * d
    features["kdj_k"] = k / 100.0
    features["kdj_j"] = j / 100.0
    features["kdj_reversal"] = -features["kdj_j"]

    direction = np.sign(close.diff()).fillna(0.0)
    obv = (direction * volume).cumsum()
    features["obv_momentum_20"] = _safe_div(obv - obv.shift(20), obv.abs().rolling(20, min_periods=5).mean())
    features["volume_price_confirm_20"] = features["momentum_20"] + features["amount_momentum_20"]
    features["volume_price_divergence_20"] = -features["momentum_20"] + features["amount_momentum_20"]
    features["gap_up_1"] = open_ / close.shift(1) - 1.0
    features["gap_down_reversal_1"] = -features["gap_up_1"]
    features["intraday_strength"] = _safe_div(close - low, high - low)
    features["upper_shadow"] = -_safe_div(high - pd.concat([open_, close], axis=1).max(axis=1), close)
    features["lower_shadow"] = _safe_div(pd.concat([open_, close], axis=1).min(axis=1) - low, close)
    features["trend_quality_60"] = _safe_div(features["momentum_60"], features["volatility_60"].abs())
    features["trend_quality_120"] = _safe_div(features["momentum_120"], features["volatility_120"].abs())

    # ---- NEW: Classic Oscillators ----

    # CCI (Commodity Channel Index)
    tp = (high + low + close) / 3.0
    for window in [14, 20, 60]:
        tp_ma = tp.rolling(window, min_periods=max(2, window // 3)).mean()
        tp_md = (tp - tp_ma).abs().rolling(window, min_periods=max(2, window // 3)).mean()
        features[f"cci_{window}"] = _safe_div(tp - tp_ma, 0.015 * tp_md)

    # WR (Williams %R) - normalized to 0~1 range (lower = more overbought)
    for window in [14, 20]:
        hh = high.rolling(window, min_periods=max(2, window // 3)).max()
        ll = low.rolling(window, min_periods=max(2, window // 3)).min()
        features[f"wr_{window}"] = _safe_div(hh - close, hh - ll)

    # SKDJ (Slow Stochastic)
    low9sk = low.rolling(9, min_periods=3).min()
    high9sk = high.rolling(9, min_periods=3).max()
    rsv_sk = _safe_div(close - low9sk, high9sk - low9sk)
    sk = rsv_sk.rolling(3, min_periods=2).mean()
    sd = sk.rolling(3, min_periods=2).mean()
    features["skdj_k"] = sk
    features["skdj_d"] = sd

    # BIAS (Bias Ratio)
    for window in [6, 12, 24]:
        ma = close.rolling(window, min_periods=max(2, window // 3)).mean()
        features[f"bias_{window}"] = _safe_div(close - ma, ma)

    # DMI (Directional Movement Index)
    plus_dm = (high - high.shift(1)).clip(lower=0)
    minus_dm = (low.shift(1) - low).clip(lower=0)
    condition = (high - high.shift(1)) > (low.shift(1) - low)
    plus_dm = plus_dm.where(condition, 0.0)
    minus_dm = minus_dm.where(~condition, 0.0)
    atr14 = _atr(high, low, close, 14)
    plus_di = 100 * _safe_div(plus_dm.ewm(alpha=1.0 / 14, adjust=False).mean(), atr14)
    minus_di = 100 * _safe_div(minus_dm.ewm(alpha=1.0 / 14, adjust=False).mean(), atr14)
    dx = 100 * _safe_div((plus_di - minus_di).abs(), plus_di + minus_di)
    adx = dx.ewm(alpha=1.0 / 14, adjust=False).mean()
    features["dmi_pdi"] = plus_di / 100.0
    features["dmi_mdi"] = minus_di / 100.0
    features["dmi_adx"] = adx / 100.0

    # ROC (Rate of Change)
    for window in [12, 24]:
        features[f"roc_{window}"] = _safe_div(close - close.shift(window), close.shift(window))

    # TRIX (Triple Exponential)
    for window in [12, 24]:
        tr1 = close.ewm(span=window, adjust=False).mean()
        tr2 = tr1.ewm(span=window, adjust=False).mean()
        tr3 = tr2.ewm(span=window, adjust=False).mean()
        features[f"trix_{window}"] = tr3.pct_change()

    # MTM (Momentum)
    for window in [12, 24]:
        features[f"mtm_{window}"] = close - close.shift(window)

    # DPO (Detrended Price Oscillator)
    for window in [20, 60]:
        half = window // 2 + 1
        ma_win = close.rolling(window, min_periods=max(2, window // 3)).mean()
        features[f"dpo_{window}"] = close.shift(half) - ma_win

    # ---- NEW: Sentiment / Energy ----

    # AR (BR/CR) - 26 day
    ar_high_open = (high - open_).rolling(26, min_periods=10).sum()
    ar_open_low = (open_ - low).rolling(26, min_periods=10).sum()
    features["ar"] = _safe_div(ar_high_open, ar_open_low)

    br_high_prev_close = (high - close.shift(1)).rolling(26, min_periods=10).sum()
    br_prev_close_low = (close.shift(1) - low).rolling(26, min_periods=10).sum()
    features["br"] = _safe_div(br_high_prev_close, br_prev_close_low)

    cr_mid = (high + low + close) / 3.0
    cr_mid_prev = cr_mid.shift(1)
    cr_up = (cr_mid - cr_mid_prev).clip(lower=0).rolling(26, min_periods=10).sum()
    cr_down = (cr_mid_prev - cr_mid).clip(lower=0).rolling(26, min_periods=10).sum()
    features["cr"] = _safe_div(cr_up, cr_down)

    # EMV (Ease of Movement)
    for window in [14, 20]:
        mid_price = (high + low) / 2.0
        box_ratio = _safe_div(volume, (high - low) * 10000)
        emv_raw = (mid_price - mid_price.shift(1)) * box_ratio
        features[f"emv_{window}"] = emv_raw.rolling(window, min_periods=max(2, window // 3)).mean()

    # WVAD (Williams Variable Accumulation Distribution)
    for window in [12, 24]:
        wvad_raw = _safe_div(close - open_, high - low) * volume
        features[f"wvad_{window}"] = wvad_raw.rolling(window, min_periods=max(2, window // 3)).sum()

    # OBV Slope
    for window in [20, 60]:
        features[f"obv_slope_{window}"] = _safe_div(obv - obv.shift(window), obv.abs().rolling(window, min_periods=5).std() * np.sqrt(window))

    # ---- NEW: Moving Average Systems ----

    # BBI (Bull and Bear Index)
    bbi = (close.rolling(3, min_periods=2).mean() + close.rolling(6, min_periods=3).mean() +
           close.rolling(12, min_periods=6).mean() + close.rolling(24, min_periods=12).mean()) / 4.0
    features["bbi"] = _safe_div(close - bbi, bbi)

    # DKX (多空线)
    mid_val = (3 * close + low + open_ + high) / 6.0
    dkx_ma = mid_val.rolling(20, min_periods=10).mean()
    features["dkx"] = _safe_div(close - dkx_ma, dkx_ma)

    # LWR (LW Williams %R)
    for window in [14, 20]:
        hh = high.rolling(window, min_periods=max(2, window // 3)).max()
        ll = low.rolling(window, min_periods=max(2, window // 3)).min()
        features[f"lwr_{window}"] = -_safe_div(close - ll, hh - ll)

    # EXPMA Cross 12/50
    expma12 = close.ewm(span=12, adjust=False, min_periods=6).mean()
    expma50 = close.ewm(span=50, adjust=False, min_periods=25).mean()
    features["expma_cross_12_50"] = _safe_div(expma12 - expma50, expma50)

    # ---- NEW: Volume-Price Factors ----

    # VWAP Distance
    cum_amount = amount.cumsum()
    cum_volume = volume.cumsum()
    vwap = _safe_div(cum_amount, cum_volume)
    features["vwap_distance"] = _safe_div(close - vwap, vwap)

    # Volume Ratio
    vol_ma5 = volume.rolling(5, min_periods=3).mean()
    features["volume_ratio"] = _safe_div(volume, vol_ma5)

    # Amplitude
    for window in [5, 10, 20]:
        features[f"amplitude_{window}"] = _safe_div(high.rolling(window, min_periods=max(2, window // 3)).max() - low.rolling(window, min_periods=max(2, window // 3)).min(), close)

    # Turnover Rate Proxy
    for window in [5, 10, 20]:
        features[f"turnover_rate_proxy_{window}"] = volume.rolling(window, min_periods=max(2, window // 3)).mean() / volume.rolling(60, min_periods=20).mean()

    # ---- NEW: K-Line Pattern Recognition (0.0 / 1.0) ----

    body = (close - open_).abs()
    full_range = high - low
    is_bullish = close > open_
    is_bearish = close < open_

    # Doji (十字星)
    body_threshold = full_range * 0.1
    features["pattern_doji"] = (body <= body_threshold).astype(float)

    # Hammer (锤头线)
    lower_body = pd.concat([open_, close], axis=1).min(axis=1)
    upper_body = pd.concat([open_, close], axis=1).max(axis=1)
    lower_wick = lower_body - low
    upper_wick = high - upper_body
    features["pattern_hammer"] = ((lower_wick >= 2 * body) & (upper_wick <= body * 0.3) & is_bullish).astype(float)

    # Hanging Man (上吊线)
    features["pattern_hanging_man"] = ((lower_wick >= 2 * body) & (upper_wick <= body * 0.3) & is_bearish).astype(float)

    # Bullish Engulfing (看涨吞没)
    prev_open = open_.shift(1)
    prev_close = close.shift(1)
    features["pattern_engulfing_bull"] = (
        (prev_close < prev_open) & is_bullish &
        (close > prev_open) & (open_ < prev_close)
    ).astype(float)

    # Bearish Engulfing (看跌吞没)
    features["pattern_engulfing_bear"] = (
        (prev_close > prev_open) & is_bearish &
        (open_ > prev_close) & (close < prev_open)
    ).astype(float)

    # Morning Star (早晨之星)
    prev2_close = close.shift(2)
    prev2_open = open_.shift(2)
    features["pattern_morning_star"] = (
        (prev2_close < prev2_open) &  # day -2 bearish
        (body.shift(1) <= body.shift(1).rolling(10, min_periods=3).mean() * 0.3) &  # day -1 small body
        is_bullish & (close > (prev2_open + prev2_close) / 2)  # day 0 bullish recovery
    ).astype(float)

    # Evening Star (黄昏之星)
    features["pattern_evening_star"] = (
        (prev2_close > prev2_open) &  # day -2 bullish
        (body.shift(1) <= body.shift(1).rolling(10, min_periods=3).mean() * 0.3) &  # day -1 small body
        is_bearish & (close < (prev2_open + prev2_close) / 2)  # day 0 bearish reversal
    ).astype(float)

    # Dark Cloud (乌云盖顶)
    features["pattern_dark_cloud"] = (
        (prev_close > prev_open) & is_bearish &
        (open_ > prev_close) & (close < (prev_open + prev_close) / 2) &
        (close > prev_open)
    ).astype(float)

    # Piercing (刺透形态)
    features["pattern_piercing"] = (
        (prev_close < prev_open) & is_bullish &
        (open_ < prev_close) & (close > (prev_open + prev_close) / 2) &
        (close < prev_open)
    ).astype(float)

    # Three White Soldiers (红三兵)
    features["pattern_three_white_soldiers"] = (
        (close > open_) & (close.shift(1) > open_.shift(1)) & (close.shift(2) > open_.shift(2)) &
        (close > close.shift(1)) & (close.shift(1) > close.shift(2))
    ).astype(float)

    # Three Black Crows (三只乌鸦)
    features["pattern_three_black_crows"] = (
        (close < open_) & (close.shift(1) < open_.shift(1)) & (close.shift(2) < open_.shift(2)) &
        (close < close.shift(1)) & (close.shift(1) < close.shift(2))
    ).astype(float)

    # Rising Three Methods (上升三法)
    features["pattern_rising_three"] = (
        (close.shift(4) > open_.shift(4)) &  # big bullish
        is_bullish & (close > close.shift(4)) &  # final bullish
        ((close.shift(3) < open_.shift(3)).astype(int) +
         (close.shift(2) < open_.shift(2)).astype(int) +
         (close.shift(1) < open_.shift(1)).astype(int) >= 2)  # 2+ small bearish inside
    ).astype(float)

    # Falling Three Methods (下降三法)
    features["pattern_falling_three"] = (
        (close.shift(4) < open_.shift(4)) &  # big bearish
        is_bearish & (close < close.shift(4)) &  # final bearish
        ((close.shift(3) > open_.shift(3)).astype(int) +
         (close.shift(2) > open_.shift(2)).astype(int) +
         (close.shift(1) > open_.shift(1)).astype(int) >= 2)  # 2+ small bullish inside
    ).astype(float)

    # Shooting Star (射击之星)
    features["pattern_shooting_star"] = ((upper_wick >= 2 * body) & (lower_wick <= body * 0.3) & is_bearish).astype(float)

    # Inverted Hammer (倒转锤头)
    features["pattern_inverted_hammer"] = ((upper_wick >= 2 * body) & (lower_wick <= body * 0.3) & is_bullish).astype(float)

    # Spinning Top (纺锤线)
    features["pattern_spinning_top"] = (
        (body <= full_range * 0.25) & (lower_wick >= body * 0.5) & (upper_wick >= body * 0.5)
    ).astype(float)

    # Marubozu Bull (光头光脚阳线)
    features["pattern_marubozu_bull"] = (
        is_bullish & (upper_wick <= body * 0.05) & (lower_wick <= body * 0.05) & (body > full_range * 0.7)
    ).astype(float)

    # Marubozu Bear (光头光脚阴线)
    features["pattern_marubozu_bear"] = (
        is_bearish & (upper_wick <= body * 0.05) & (lower_wick <= body * 0.05) & (body > full_range * 0.7)
    ).astype(float)

    # Tweezer Top (镊子顶)
    features["pattern_tweezer_top"] = (
        ((high - high.shift(1)).abs() <= high * 0.005) &
        is_bearish & (close.shift(1) > open_.shift(1))
    ).astype(float)

    # Tweezer Bottom (镊子底)
    features["pattern_tweezer_bottom"] = (
        ((low - low.shift(1)).abs() <= low * 0.005) &
        is_bullish & (close.shift(1) < open_.shift(1))
    ).astype(float)

    # Harami Bull (看涨孕育线)
    features["pattern_harami_bull"] = (
        (prev_close < prev_open) & is_bullish &
        (open_ > prev_close) & (close < prev_open)
    ).astype(float)

    # Harami Bear (看跌孕育线)
    features["pattern_harami_bear"] = (
        (prev_close > prev_open) & is_bearish &
        (open_ < prev_close) & (close > prev_open)
    ).astype(float)

    # Volume Patterns
    vol_ma20 = volume.rolling(20, min_periods=10).mean()
    features["pattern_kickup_volume"] = ((volume > 2 * vol_ma20) & is_bullish).astype(float)
    features["pattern_shrink_sell"] = ((volume < 0.5 * vol_ma20) & is_bearish).astype(float)
    features["pattern_volume_price_up"] = (
        (close > close.shift(1)) & (volume > volume.shift(1)) &
        (close.shift(1) > close.shift(2)) & (volume.shift(1) > volume.shift(2))
    ).astype(float)
    features["pattern_volume_price_diverge"] = (
        (close > close.shift(1)) & (volume < volume.shift(1) * 0.8)
    ).astype(float)

    feature_frame = pd.DataFrame(features, index=group.index)
    return pd.concat([group, feature_frame], axis=1).replace([np.inf, -np.inf], np.nan)


def _safe_div(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    return numerator / denominator.replace(0, np.nan)


def _zscore(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window, min_periods=max(2, window // 3)).mean()
    std = series.rolling(window, min_periods=max(2, window // 3)).std()
    return _safe_div(series - mean, std)


def _rsi(close: pd.Series, window: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window, min_periods=max(2, window // 3)).mean()
    loss = (-delta.clip(upper=0)).rolling(window, min_periods=max(2, window // 3)).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100.0 / (100.0 + 100.0 / rs)


def _atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int) -> pd.Series:
    prev_close = close.shift(1)
    true_range = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return true_range.rolling(window, min_periods=max(2, window // 3)).mean()
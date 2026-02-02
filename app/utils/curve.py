"""
Helpers for handling market data and building a discount curve.
The default curve now bootstraps the SOFR OIS term structure from data/SOFR_Swap_Rates.csv.
"""

import math
from typing import List, Dict, Tuple

from utils.sofr import load_sofr_swap_rates

def normalize_rate(rate: float) -> float:
    """
    Accept both percentage inputs (e.g. 2.5) and decimals (0.025).
    """
    return rate / 100.0 if rate > 1.0 else rate


def interpolate(points: List[Tuple[float, float]], t: float) -> float:
    """Linear interpolation on a list of (maturity, value) sorted by maturity."""
    if not points:
        return 1.0
    if t <= points[0][0]:
        return points[0][1]
    for i in range(1, len(points)):
        t1, v1 = points[i - 1]
        t2, v2 = points[i]
        if t <= t2:
            w = (t - t1) / (t2 - t1)
            return v1 * (1 - w) + v2 * w
    return points[-1][1]


def bootstrap_curve(market_data: List[Dict[str, float]] = None) -> List[Dict[str, float]]:
    """
    Bootstrap a discount curve from SOFR OIS swaps (or supplied data).
    If market_data is None, loads data/SOFR_Swap_Rates.csv.
    """
    market_data = market_data or load_sofr_swap_rates()
    sorted_data = sorted(market_data, key=lambda x: x["maturity"])
    known_dfs: List[Tuple[float, float]] = []

    def df_at(t: float) -> float:
        # Check if already computed.
        for m, df in known_dfs:
            if abs(m - t) < 1e-8:
                return df
        # Otherwise interpolate.
        return interpolate(known_dfs, t)

    for item in sorted_data:
        maturity = float(item["maturity"])
        rate = normalize_rate(float(item["rate"]))
        # Short end treated as deposits; longer tenors as par OIS swaps.
        if item["type"] == "deposit":
            df = 1.0 / (1.0 + rate * maturity)
            known_dfs.append((maturity, df))
        elif item["type"] in ("swap", "ois_swap"):
            freq = int(item.get("frequency", 1)) or 1  # assume annual fixed OIS leg
            n_payments = max(1, int(math.ceil(maturity * freq)))
            delta = maturity / n_payments
            fixed_leg = 0.0
            for i in range(1, n_payments):
                t_i = i * delta
                fixed_leg += delta * df_at(t_i)
            df_T = (1.0 - rate * fixed_leg) / (1.0 + rate * delta)
            known_dfs.append((maturity, df_T))
        else:
            continue

    known_dfs = sorted(known_dfs, key=lambda x: x[0])
    curve = []
    for t, df in known_dfs:
        zero_rate = -math.log(df) / t if t > 0 else 0.0
        curve.append({"maturity": t, "df": df, "zero_rate": zero_rate})
    return curve


def get_df_from_curve(curve: List[Dict[str, float]], t: float) -> float:
    """Interpolate discount factor from a bootstrapped curve."""
    points = sorted([(c["maturity"], c["df"]) for c in curve], key=lambda x: x[0])
    return interpolate(points, t)


def get_default_sofr_curve() -> List[Dict[str, float]]:
    """Bootstrap the SOFR OIS curve from the bundled CSV."""
    return bootstrap_curve()

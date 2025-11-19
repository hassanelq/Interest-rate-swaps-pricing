"""Yield curve utilities for synthetic zero-coupon rates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Tuple

import numpy as np


@dataclass
class YieldCurve:
    """Simple linear zero-coupon yield curve."""

    tenors: List[float]
    rates: List[float]

    def __init__(self, points: Iterable[Tuple[float, float]] | None = None) -> None:
        """Initialize with tenor-rate points, using a synthetic curve if omitted."""
        if points is None:
            points = [
                (1, 0.02),
                (2, 0.022),
                (3, 0.024),
                (5, 0.027),
                (7, 0.029),
                (10, 0.032),
                (15, 0.035),
                (20, 0.037),
                (25, 0.039),
                (30, 0.04),
            ]
        self.tenors, self.rates = map(
            list, zip(*sorted(points, key=lambda p: p[0]))
        )

    def zero_rate(self, T: float) -> float:
        """Return zero rate for maturity T via linear interpolation."""
        if T <= 0:
            return self.rates[0]
        tenor_arr = np.array(self.tenors, dtype=float)
        rate_arr = np.array(self.rates, dtype=float)
        if T <= tenor_arr[0]:
            return float(rate_arr[0])
        if T >= tenor_arr[-1]:
            return float(rate_arr[-1])
        return float(np.interp(T, tenor_arr, rate_arr))

    def discount_factor(self, T: float) -> float:
        """Compute discount factor exp(-rT) using interpolated zero rate."""
        r = self.zero_rate(T)
        return float(np.exp(-r * T))

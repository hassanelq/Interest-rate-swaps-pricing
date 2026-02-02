"""Yield curve utilities with bootstrapping from par yields."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Tuple

import numpy as np


def bootstrap_yield_curve(maturities: np.ndarray, par_yields: np.ndarray, freq: int = 2) -> np.ndarray:
    """
    Bootstraps a Zero-Coupon Curve from Par Yields.
    Uses linear interpolation for missing rates during coupon valuation.
    
    Args:
        maturities: Array of maturities in years
        par_yields: Array of par yields (continuously compounded)
        freq: Payment frequency (2 = semi-annual, 1 = annual)
    
    Returns:
        Array of zero-coupon spot rates
    """
    spot_rates = np.zeros_like(maturities)
    
    for i, T in enumerate(maturities):
        rate_par = par_yields[i]
        
        # CASE A: Short End (Bills, T <= 1 year) - Assumed Zero Coupon
        if T <= 1.0:
            spot_rates[i] = rate_par
            
        # CASE B: Long End (Notes/Bonds, T > 1 year) - Pays Coupons
        else:
            # 1. Generate Cash Flow Dates (e.g. 0.5, 1.0, 1.5 ... T)
            coupon_dates = np.arange(1/freq, T + 0.001, 1/freq) 
            
            # 2. Interpolate spot rates for past dates
            interpolated_rates = np.interp(coupon_dates[:-1], maturities[:i], spot_rates[:i])
            
            # 3. Calculate Present Value of known Coupons
            coupon_payment = rate_par / freq
            pv_coupons = np.sum(coupon_payment * np.exp(-interpolated_rates * coupon_dates[:-1]))
            
            # 4. Solve for the current Spot Rate at T
            df_T = (1.0 - pv_coupons) / (1.0 + coupon_payment)
            
            # Convert Discount Factor to Continuously Compounded Rate
            spot_rates[i] = -np.log(df_T) / T

    return spot_rates


@dataclass
class YieldCurve:
    """Zero-coupon yield curve with bootstrapping support."""

    tenors: List[float]
    rates: List[float]
    par_yields: List[float] | None = None

    def __init__(self, points: Iterable[Tuple[float, float]] | None = None, 
                 par_yields_data: Iterable[Tuple[float, float]] | None = None) -> None:
        """Initialize with tenor-rate points or bootstrap from par yields.
        
        Args:
            points: List of (tenor, zero_rate) tuples
            par_yields_data: List of (tenor, par_yield) tuples for bootstrapping
        """
        if par_yields_data is not None:
            # Bootstrap from par yields
            par_data = sorted(par_yields_data, key=lambda p: p[0])
            tenors_arr = np.array([p[0] for p in par_data])
            par_arr = np.array([p[1] for p in par_data])
            
            zero_rates = bootstrap_yield_curve(tenors_arr, par_arr)
            
            self.tenors = tenors_arr.tolist()
            self.rates = zero_rates.tolist()
            self.par_yields = par_arr.tolist()
        elif points is None:
            # Default synthetic curve
            points = [
                (0.083, 0.0404), (0.125, 0.0402), (0.167, 0.0402), 
                (0.25, 0.0394), (0.333, 0.0386), (0.5, 0.0379),
                (1, 0.0365), (2, 0.0355), (3, 0.0356), 
                (5, 0.0368), (7, 0.0387), (10, 0.0410), 
                (20, 0.0468), (30, 0.0473)
            ]
            self.tenors, self.par_yields = map(
                list, zip(*sorted(points, key=lambda p: p[0]))
            )
            # Bootstrap to get zero rates
            tenors_arr = np.array(self.tenors)
            par_arr = np.array(self.par_yields)
            zero_rates = bootstrap_yield_curve(tenors_arr, par_arr)
            self.rates = zero_rates.tolist()
        else:
            self.tenors, self.rates = map(
                list, zip(*sorted(points, key=lambda p: p[0]))
            )
            self.par_yields = None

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

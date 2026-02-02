"""
Vasicek short rate model.

dr_t = a (b - r_t) dt + sigma dW_t
Closed-form zero-coupon bond price:
P(0,T) = A(T) * exp(-B(T) * r0)
"""

import math
from typing import List, Dict


def vasicek_b(a: float, t: float) -> float:
    """Helper for the duration-like term B(T)."""
    if a == 0:
        return t
    return (1.0 - math.exp(-a * t)) / a


def vasicek_a(a: float, b: float, sigma: float, t: float) -> float:
    """Helper for level term A(T)."""
    b_term = vasicek_b(a, t)
    sigma_term = (sigma ** 2) / (2 * (a ** 2))
    return math.exp((b - sigma_term) * (b_term - t) - (sigma ** 2) * (b_term ** 2) / (4 * a))


def zero_coupon_price(a: float, b: float, sigma: float, r0: float, maturity: float) -> float:
    """
    Price a zero-coupon bond at t=0 with maturity T under Vasicek.
    """
    a_term = vasicek_a(a, b, sigma, maturity)
    b_term = vasicek_b(a, maturity)
    return a_term * math.exp(-b_term * r0)


def calibration_objective(params: List[float], market_dfs: List[Dict[str, float]], r0: float) -> float:
    """
    Simple squared error between model DFs and market DFs.
    params: [a, b, sigma]
    market_dfs: list of dicts with 'maturity' and 'df'.
    """
    a, b, sigma = params
    # Basic guards to keep the search sane.
    if a <= 0 or b < 0 or sigma <= 0:
        return 1e6
    error = 0.0
    for point in market_dfs:
        model_df = zero_coupon_price(a, b, sigma, r0, point["maturity"])
        diff = model_df - point["df"]
        error += diff * diff
    return error

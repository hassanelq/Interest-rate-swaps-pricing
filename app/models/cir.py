"""
CIR short rate model.

dr_t = a (b - r_t) dt + sigma sqrt(r_t) dW_t
Closed-form zero-coupon bond price:
P(0,T) = A(T) * exp(-B(T) * r0)
"""

import math
from typing import List, Dict


def cir_gamma(a: float, sigma: float) -> float:
    return math.sqrt(a * a + 2 * sigma * sigma)


def cir_b(a: float, sigma: float, t: float) -> float:
    gamma = cir_gamma(a, sigma)
    numerator = 2 * (math.exp(gamma * t) - 1)
    denominator = (gamma + a) * (math.exp(gamma * t) - 1) + 2 * gamma
    return numerator / denominator


def cir_a(a: float, b: float, sigma: float, t: float) -> float:
    gamma = cir_gamma(a, sigma)
    numerator = 2 * gamma * math.exp((a + gamma) * t / 2)
    denominator = (gamma + a) * (math.exp(gamma * t) - 1) + 2 * gamma
    power = (2 * a * b) / (sigma * sigma)
    return (numerator / denominator) ** power


def zero_coupon_price(a: float, b: float, sigma: float, r0: float, maturity: float) -> float:
    """
    Price a zero-coupon bond at t=0 with maturity T under CIR.
    """
    if r0 < 0:
        r0 = 0.0
    a_term = cir_a(a, b, sigma, maturity)
    b_term = cir_b(a, sigma, maturity)
    return a_term * math.exp(-b_term * r0)


def calibration_objective(params: List[float], market_dfs: List[Dict[str, float]], r0: float) -> float:
    """
    Squared error objective for CIR.
    params: [a, b, sigma]
    """
    a, b, sigma = params
    if a <= 0 or b <= 0 or sigma <= 0:
        return 1e6
    error = 0.0
    for point in market_dfs:
        model_df = zero_coupon_price(a, b, sigma, r0, point["maturity"])
        diff = model_df - point["df"]
        error += diff * diff
    return error

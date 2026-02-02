"""
One-factor Hull-White short rate model.

dr_t = (theta(t) - a r_t) dt + sigma dW_t

In practice theta(t) is chosen so the model fits the initial yield curve,
which implies P(0,T) from the model matches the bootstrapped market discount factors.
Below we provide light helpers that reuse the market curve and document the assumptions.
"""

import math
from typing import List, Dict


def b_term(a: float, t: float) -> float:
    """Duration-like B(0,T)."""
    if a == 0:
        return t
    return (1.0 - math.exp(-a * t)) / a


def instantaneous_forward(curve: List[Dict[str, float]], t: float) -> float:
    """
    Approximate instantaneous forward rate f(0,t) using finite differences on ln P(0,t).
    This is a rough approximation for educational purposes.
    """
    # Find neighboring points in the curve.
    points = sorted(curve, key=lambda x: x["maturity"])
    # If t is outside range, fall back to nearest zero rate as flat extrapolation.
    if t <= points[0]["maturity"]:
        p = points[0]["df"]
        return -math.log(p) / points[0]["maturity"]
    if t >= points[-1]["maturity"]:
        p = points[-1]["df"]
        return -math.log(p) / points[-1]["maturity"]
    for i in range(1, len(points)):
        if points[i]["maturity"] >= t:
            t1, p1 = points[i - 1]["maturity"], points[i - 1]["df"]
            t2, p2 = points[i]["maturity"], points[i]["df"]
            # Linear interpolation for ln P.
            w = (t - t1) / (t2 - t1)
            ln_p = math.log(p1) * (1 - w) + math.log(p2) * w
            # Central difference slope for ln P ~ -integral f dt; here we approximate df/dt by segment slope.
            slope = (math.log(p2) - math.log(p1)) / (t2 - t1)
            return -slope  # f(0,t) ~ -d/dt ln P(0,t)
    return 0.0


def theta_schedule(a: float, sigma: float, curve: List[Dict[str, float]]) -> List[Dict[str, float]]:
    """
    Compute a discretized theta(t) that would roughly fit the initial curve.
    theta(t) ≈ df/dt + a * f(0,t) + (sigma^2 / (2a)) * (1 - e^{-2at})
    """
    schedule = []
    for point in curve:
        t = point["maturity"]
        fwd = instantaneous_forward(curve, t)
        drift = (sigma * sigma / (2 * a)) * (1 - math.exp(-2 * a * t)) if a > 0 else 0.0
        theta_t = a * fwd + drift
        schedule.append({"t": t, "theta": theta_t})
    return schedule


def zero_coupon_price_from_curve(a: float, sigma: float, market_curve: List[Dict[str, float]], maturity: float) -> float:
    """
    Bond price at t=0 under Hull-White when theta(t) is set to fit the initial curve.
    In that case the model reproduces the observed market discount factor, so we simply
    interpolate the market P(0,T). This keeps the code simple and highlights the idea.
    """
    points = sorted(market_curve, key=lambda x: x["maturity"])
    if maturity <= points[0]["maturity"]:
        return points[0]["df"]
    for i in range(1, len(points)):
        t1, df1 = points[i - 1]["maturity"], points[i - 1]["df"]
        t2, df2 = points[i]["maturity"], points[i]["df"]
        if maturity <= t2:
            w = (maturity - t1) / (t2 - t1)
            return df1 * (1 - w) + df2 * w
    return points[-1]["df"]


def calibration_stub(a: float, sigma: float, market_curve: List[Dict[str, float]]) -> Dict[str, object]:
    """
    Hull-White calibration is implicit via theta(t) that matches the initial curve.
    We return the parameters and the theta schedule for transparency.
    """
    theta = theta_schedule(a, sigma, market_curve)
    modeled_curve = [
        {"maturity": pt["maturity"], "df": zero_coupon_price_from_curve(a, sigma, market_curve, pt["maturity"])}
        for pt in market_curve
    ]
    return {"a": a, "sigma": sigma, "theta": theta, "dfs": modeled_curve}

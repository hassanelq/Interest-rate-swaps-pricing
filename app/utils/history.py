"""
Historical (real-world) parameter estimation using daily SOFR time series.
Simple regression on daily changes:
    dR = alpha + beta * R_t + noise,  dt = 1/252
For Vasicek: k = -beta/dt, theta = alpha / (-beta), sigma from residuals.
For CIR: same drift regression; sigma scaled by sqrt(r_t) in residuals.
"""

import math
from typing import Dict, List, Tuple


def _regression_coeffs(rates: List[float], dt: float) -> Tuple[float, float, List[float]]:
    """Return alpha, beta, residuals for dR = alpha + beta R_t + e."""
    if len(rates) < 3:
        return 0.0, 0.0, []
    r0 = rates[:-1]
    r1 = rates[1:]
    dR = [r1[i] - r0[i] for i in range(len(r0))]
    n = len(r0)
    sum_r = sum(r0)
    sum_rr = sum(x * x for x in r0)
    sum_dr = sum(dR)
    sum_rdr = sum(r0[i] * dR[i] for i in range(n))
    denom = (n * sum_rr - sum_r * sum_r) or 1e-8
    beta = (n * sum_rdr - sum_r * sum_dr) / denom
    alpha = (sum_dr - beta * sum_r) / n
    residuals = [dR[i] - (alpha + beta * r0[i]) for i in range(n)]
    return alpha, beta, residuals


def estimate_vasicek_real_world(rates: List[float], dt: float = 1 / 252) -> Dict[str, float]:
    """Estimate Vasicek drift/vol from daily SOFR levels (real-world measure)."""
    rates = [r for r in rates if r is not None]
    alpha, beta, residuals = _regression_coeffs(rates, dt)
    kappa = max(1e-6, -beta / dt)
    theta = (alpha / (-beta)) if beta != 0 else rates[-1] if rates else 0.01
    var = sum(res * res for res in residuals) / (len(residuals) - 2) if len(residuals) > 2 else 0.0
    sigma = math.sqrt(max(var, 0.0)) / math.sqrt(dt)
    return {"a_rw": kappa, "b_rw": theta, "sigma_rw": sigma}


def estimate_cir_real_world(rates: List[float], dt: float = 1 / 252) -> Dict[str, float]:
    """Estimate CIR parameters; drift via same regression, sigma scaled by sqrt(r)."""
    rates = [max(r, 1e-6) for r in rates if r is not None]
    alpha, beta, residuals = _regression_coeffs(rates, dt)
    kappa = max(1e-6, -beta / dt)
    theta = (alpha / (-beta)) if beta != 0 else rates[-1] if rates else 0.01
    # Scale residuals by sqrt(r_t) to proxy CIR diffusion term.
    if len(rates) < 2:
        return {"a_rw": kappa, "b_rw": theta, "sigma_rw": 0.0}
    scaled_res = []
    for i, res in enumerate(residuals):
        scale = math.sqrt(max(rates[i], 1e-6))
        scaled_res.append(res / scale)
    var = sum(x * x for x in scaled_res) / (len(scaled_res) - 2) if len(scaled_res) > 2 else 0.0
    sigma = math.sqrt(max(var, 0.0)) / math.sqrt(dt)
    return {"a_rw": kappa, "b_rw": theta, "sigma_rw": sigma}

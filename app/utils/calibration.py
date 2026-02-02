"""
Lightweight least-squares calibration for short-rate models.
This is intentionally simple: a random grid search is used instead of heavy optimizers,
keeping the code short and beginner-friendly.
"""

import math
import random
from typing import List, Dict, Callable, Tuple

from models.vasicek import calibration_objective as vasicek_obj, zero_coupon_price as vasicek_price
from models.cir import calibration_objective as cir_obj, zero_coupon_price as cir_price
from utils.curve import get_default_sofr_curve
from utils.sofr import load_sofr_history
from utils.history import estimate_vasicek_real_world, estimate_cir_real_world


def random_search(
    objective: Callable[[List[float]], float],
    bounds: List[Tuple[float, float]],
    samples: int = 150,
) -> List[float]:
    best_params = None
    best_error = float("inf")
    for _ in range(samples):
        candidate = [random.uniform(lo, hi) for lo, hi in bounds]
        err = objective(candidate)
        if err < best_error:
            best_error = err
            best_params = candidate
    return best_params


def refine(
    objective: Callable[[List[float]], float],
    start: List[float],
    step: List[float],
    iters: int = 40,
) -> List[float]:
    current = start[:]
    best_err = objective(current)
    for _ in range(iters):
        trial = [max(1e-6, current[i] + random.uniform(-step[i], step[i])) for i in range(len(current))]
        err = objective(trial)
        if err < best_err:
            current, best_err = trial, err
    return current


def modeled_curve(
    params: List[float], price_fn: Callable[[float, float, float, float, float], float], market_curve: List[Dict[str, float]]
) -> List[Dict[str, float]]:
    a, b, sigma = params
    r0 = -math.log(market_curve[0]["df"]) / market_curve[0]["maturity"] if market_curve and market_curve[0]["maturity"] > 0 else 0.01
    curve = []
    for pt in market_curve:
        df = price_fn(a, b, sigma, r0, pt["maturity"])
        curve.append({"maturity": pt["maturity"], "df": df, "zero_rate": (-math.log(df) / pt["maturity"]) if pt["maturity"] > 0 else 0.0})
    return curve


def calibrate_vasicek(market_curve: List[Dict[str, float]] = None) -> Dict[str, object]:
    market_curve = market_curve or get_default_sofr_curve()
    r0 = -math.log(market_curve[0]["df"]) / market_curve[0]["maturity"] if market_curve and market_curve[0]["maturity"] > 0 else 0.01

    def obj(params):
        return vasicek_obj(params, market_curve, r0)

    coarse = random_search(obj, [(0.01, 1.0), (0.0, 0.1), (0.005, 0.2)])
    fine = refine(obj, coarse, [0.05, 0.01, 0.01])
    curve = modeled_curve(fine, vasicek_price, market_curve)
    history = load_sofr_history()
    real_world = estimate_vasicek_real_world(history) if history else {}
    return {"a": fine[0], "b": fine[1], "sigma": fine[2], "r0": r0, "dfs": curve, "real_world": real_world}


def calibrate_cir(market_curve: List[Dict[str, float]] = None) -> Dict[str, object]:
    market_curve = market_curve or get_default_sofr_curve()
    r0 = -math.log(market_curve[0]["df"]) / market_curve[0]["maturity"] if market_curve and market_curve[0]["maturity"] > 0 else 0.01

    def obj(params):
        return cir_obj(params, market_curve, r0)

    coarse = random_search(obj, [(0.01, 1.0), (0.0, 0.1), (0.005, 0.3)])
    fine = refine(obj, coarse, [0.05, 0.01, 0.02])
    curve = modeled_curve(fine, cir_price, market_curve)
    history = load_sofr_history()
    real_world = estimate_cir_real_world(history) if history else {}
    return {"a": fine[0], "b": fine[1], "sigma": fine[2], "r0": r0, "dfs": curve, "real_world": real_world}

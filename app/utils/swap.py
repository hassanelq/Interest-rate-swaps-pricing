"""
Plain-vanilla fixed-for-floating swap pricer using discount factors.
Assumes par floating leg starting at par; floating leg PV = notional * (1 - P(0,T)).
"""

from typing import List, Dict, Callable
from utils.curve import get_df_from_curve


def payment_times(maturity: float, frequency: int) -> List[float]:
    delta = 1.0 / frequency
    n_payments = int(round(maturity * frequency))
    return [i * delta for i in range(1, n_payments + 1)]


def price_swap_curve(
    curve: List[Dict[str, float]], notional: float, maturity: float, fixed_rate: float, frequency: int, payer: bool
) -> Dict[str, float]:
    """
    Price using a deterministic discount curve.
    payer=True means pay fixed, receive float.
    """
    times = payment_times(maturity, frequency)
    fixed_leg = sum((1.0 / frequency) * get_df_from_curve(curve, t) for t in times) * fixed_rate * notional
    float_leg = notional * (1.0 - get_df_from_curve(curve, maturity))
    pv = float_leg - fixed_leg if payer else fixed_leg - float_leg
    denom = sum((1.0 / frequency) * get_df_from_curve(curve, t) for t in times)
    fair_rate = (1.0 - get_df_from_curve(curve, maturity)) / denom if denom > 0 else 0.0
    return {"pv": pv, "fair_rate": fair_rate}


def price_with_discount_func(
    discount_func: Callable[[float], float], notional: float, maturity: float, fixed_rate: float, frequency: int, payer: bool
) -> Dict[str, float]:
    """Same as above but with a custom discount function."""
    times = payment_times(maturity, frequency)
    fixed_leg = sum((1.0 / frequency) * discount_func(t) for t in times) * fixed_rate * notional
    float_leg = notional * (1.0 - discount_func(maturity))
    pv = float_leg - fixed_leg if payer else fixed_leg - float_leg
    denom = sum((1.0 / frequency) * discount_func(t) for t in times)
    fair_rate = (1.0 - discount_func(maturity)) / denom if denom > 0 else 0.0
    return {"pv": pv, "fair_rate": fair_rate}

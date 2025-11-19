"""Interest Rate Swap pricing utilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Protocol

import numpy as np


class BondModel(Protocol):
    """Protocol for models providing bond prices."""

    def bond_price(self, T: float) -> float:  # pragma: no cover - protocol definition
        """Return discount factor P(0, T)."""
        ...


def generate_schedule(maturity_years: float, frequency: str) -> List[float]:
    """Generate payment times in years for a given maturity and frequency."""
    freq = frequency.lower()
    if freq not in {"annual", "annuelle", "annuel", "semestrielle", "semiannual"}:
        freq = "annual"

    payments_per_year = 2 if "semi" in freq else 1
    step = 1.0 / payments_per_year
    num_payments = int(round(maturity_years * payments_per_year))

    return [step * (i + 1) for i in range(num_payments)]


@dataclass
class SwapLegValues:
    """Container for swap valuation outputs."""

    fixed_leg: float
    floating_leg: float
    par_rate: float
    net_value: float


def price_swap(
    notional: float,
    maturity_years: float,
    frequency: str,
    fixed_rate: float,
    model: BondModel,
) -> SwapLegValues:
    """
    Price a fixed-for-floating payer swap (pay fixed, receive float).

    Returns:
        SwapLegValues with floating leg, fixed leg, par rate, and net value.
    """
    schedule = generate_schedule(maturity_years, frequency)
    if not schedule:
        return SwapLegValues(0.0, 0.0, 0.0, 0.0)

    # Calculate time deltas (alphas) between payment dates
    alphas = [schedule[0]]  # First period: 0 to schedule[0]
    for i in range(1, len(schedule)):
        alphas.append(schedule[i] - schedule[i - 1])

    # Get discount factors for each payment date
    discounts = np.array([model.bond_price(t) for t in schedule], dtype=float)

    # Floating leg: N * (1 - P(0, Tn))
    P_Tn = discounts[-1]
    floating_leg = notional * (1.0 - P_Tn)

    # Fixed leg: N * K * sum(alpha_i * P(0, Ti))
    fixed_leg = notional * fixed_rate * float(np.dot(alphas, discounts))

    # Par swap rate: (1 - P(0, Tn)) / sum(alpha_i * P(0, Ti))
    denominator = float(np.dot(alphas, discounts))
    par_rate = 0.0 if denominator == 0 else (1 - P_Tn) / denominator

    # Net value (from payer perspective: receive floating, pay fixed)
    net_value = floating_leg - fixed_leg

    return SwapLegValues(
        fixed_leg=fixed_leg,
        floating_leg=floating_leg,
        par_rate=par_rate,
        net_value=net_value,
    )

"""Short-rate models and bond pricing formulas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from quant.curve import YieldCurve


@dataclass
class VasicekModel:
    """Vasicek model with closed-form bond prices."""

    a: float
    b: float
    sigma: float
    r0: float

    def bond_price(self, T: float) -> float:
        """Return P(0, T) for the Vasicek model."""
        if T <= 0:
            return 1.0
        B = (1 - np.exp(-self.a * T)) / self.a
        A = np.exp(
            (self.b - (self.sigma**2) / (2 * self.a**2)) * (B - T)
            - (self.sigma**2 / (4 * self.a)) * (B**2)
        )
        return float(A * np.exp(-B * self.r0))

    def simulate_paths(self, T: float, n_steps: int = 100, n_paths: int = 10) -> tuple:
        """Simulate short rate paths using Euler-Maruyama scheme.

        Returns:
            (time_grid, paths) where paths has shape (n_paths, n_steps+1)
        """
        dt = T / n_steps
        time_grid = np.linspace(0, T, n_steps + 1)
        paths = np.zeros((n_paths, n_steps + 1))
        paths[:, 0] = self.r0

        for i in range(n_steps):
            dW = np.random.randn(n_paths) * np.sqrt(dt)
            paths[:, i + 1] = (
                paths[:, i] + self.a * (self.b - paths[:, i]) * dt + self.sigma * dW
            )

        return time_grid, paths


@dataclass
class CIRModel:
    """Cox-Ingersoll-Ross model bond pricing."""

    a: float
    b: float
    sigma: float
    r0: float

    def bond_price(self, T: float) -> float:
        """Return P(0, T) using the affine CIR solution."""
        if T <= 0:
            return 1.0

        # CIR bond pricing formula
        gamma = np.sqrt(self.a**2 + 2 * self.sigma**2)

        # Check for numerical stability
        gamma_T = gamma * T

        # Use stable computation
        if gamma_T > 50:  # For large values, use approximation
            # exp(gamma*T) >> 1, so simplify
            B = 2.0 / (self.a + gamma)
            log_A_term = (2 * self.a * self.b / self.sigma**2) * (
                np.log(2 * gamma) - np.log(self.a + gamma) + (self.a + gamma) * T / 2
            )
        else:
            # Standard formula
            exp_gamma_T = np.exp(gamma_T)
            denominator = (self.a + gamma) * (exp_gamma_T - 1) + 2 * gamma
            B = 2 * (exp_gamma_T - 1) / denominator

            log_A_term = (2 * self.a * self.b / self.sigma**2) * (
                np.log(2 * gamma) + (self.a + gamma) * T / 2 - np.log(denominator)
            )

        # Compute bond price
        price = np.exp(log_A_term - B * self.r0)

        # Sanity check to avoid unrealistic values
        return float(np.clip(price, 0.001, 1.5))

    def simulate_paths(self, T: float, n_steps: int = 100, n_paths: int = 10) -> tuple:
        """Simulate short rate paths using Euler-Maruyama scheme with reflection.

        Returns:
            (time_grid, paths) where paths has shape (n_paths, n_steps+1)
        """
        dt = T / n_steps
        time_grid = np.linspace(0, T, n_steps + 1)
        paths = np.zeros((n_paths, n_steps + 1))
        paths[:, 0] = self.r0

        for i in range(n_steps):
            dW = np.random.randn(n_paths) * np.sqrt(dt)
            drift = self.a * (self.b - paths[:, i]) * dt
            diffusion = self.sigma * np.sqrt(np.maximum(paths[:, i], 0)) * dW
            paths[:, i + 1] = np.maximum(paths[:, i] + drift + diffusion, 1e-6)

        return time_grid, paths


@dataclass
class HullWhiteModel:
    """Hull-White (1-factor) model calibrated to an input curve."""

    a: float
    sigma: float
    r0: float
    curve: Optional[YieldCurve] = None

    def __post_init__(self) -> None:
        if self.curve is None:
            self.curve = YieldCurve()

    def bond_price(self, T: float) -> float:
        """Approximate P(0, T) using convexity-adjusted discounting."""
        if T <= 0:
            return 1.0
        B = (1 - np.exp(-self.a * T)) / self.a
        base_df = self.curve.discount_factor(T)
        # Approximate integral_0^T B(u)^2 du for HW with constant parameters.
        variance = (self.sigma**2 / (2 * self.a**3)) * (
            2 * self.a * T + 4 * np.exp(-self.a * T) - np.exp(-2 * self.a * T) - 3
        )
        adjustment = np.exp(0.5 * variance - B * self.r0)
        return float(base_df * adjustment)

    def simulate_paths(self, T: float, n_steps: int = 100, n_paths: int = 10) -> tuple:
        """Simulate short rate paths using Euler-Maruyama scheme.

        Note: Simplified simulation without time-dependent theta(t).

        Returns:
            (time_grid, paths) where paths has shape (n_paths, n_steps+1)
        """
        dt = T / n_steps
        time_grid = np.linspace(0, T, n_steps + 1)
        paths = np.zeros((n_paths, n_steps + 1))
        paths[:, 0] = self.r0

        # Approximate theta as constant (simplified)
        theta = self.r0 * self.a

        for i in range(n_steps):
            dW = np.random.randn(n_paths) * np.sqrt(dt)
            paths[:, i + 1] = (
                paths[:, i] + (theta - self.a * paths[:, i]) * dt + self.sigma * dW
            )

        return time_grid, paths

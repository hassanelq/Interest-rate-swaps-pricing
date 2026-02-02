"""Short-rate models and bond pricing formulas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from quant.curve import YieldCurve


@dataclass
class VasicekModel:
    """Vasicek model with closed-form bond prices."""

    kappa: float  # mean reversion speed (renamed from 'a')
    theta: float  # long-term mean (renamed from 'b')
    sigma: float
    r0: float

    def bond_price(self, T: float) -> float:
        """Return P(0, T) for the Vasicek model."""
        if T <= 0:
            return 1.0
        B = (1 - np.exp(-self.kappa * T)) / self.kappa
        term1 = (self.theta - (self.sigma**2) / (2 * self.kappa**2)) * (B - T)
        term2 = (self.sigma**2 / (4 * self.kappa)) * (B**2)
        A = np.exp(term1 - term2)
        return float(A * np.exp(-B * self.r0))
    
    def discount_factor(self, T: float) -> float:
        """Alias for bond_price for consistency."""
        return self.bond_price(T)
    
    def zero_rate(self, T: float) -> float:
        """Return zero rate R(0,T) from discount factor."""
        if T == 0:
            return self.r0
        P = self.bond_price(T)
        return float(-np.log(P) / T)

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
                paths[:, i] + self.kappa * (self.theta - paths[:, i]) * dt + self.sigma * dW
            )

        return time_grid, paths


@dataclass
class CIRModel:
    """Cox-Ingersoll-Ross model bond pricing."""

    kappa: float  # mean reversion speed (renamed from 'a')
    theta: float  # long-term mean (renamed from 'b')
    sigma: float
    r0: float

    def bond_price(self, T: float) -> float:
        """Return P(0, T) using the affine CIR solution."""
        if T <= 0:
            return 1.0
        
        k, theta, s = self.kappa, self.theta, self.sigma
        h = np.sqrt(k**2 + 2*s**2)
        
        exp_hT = np.exp(h * T)
        numerator = 2*h * np.exp((k + h) * T / 2)
        denominator = 2*h + (k + h) * (exp_hT - 1)
        
        A = (numerator / denominator) ** (2*k*theta / s**2)
        B = (2 * (exp_hT - 1)) / denominator
        
        return float(A * np.exp(-B * self.r0))
    
    def discount_factor(self, T: float) -> float:
        """Alias for bond_price for consistency."""
        return self.bond_price(T)
    
    def zero_rate(self, T: float) -> float:
        """Return zero rate R(0,T) from discount factor."""
        if T == 0:
            return self.r0
        P = self.bond_price(T)
        return float(-np.log(P) / T)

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
            drift = self.kappa * (self.theta - paths[:, i]) * dt
            diffusion = self.sigma * np.sqrt(np.maximum(paths[:, i], 0)) * dW
            paths[:, i + 1] = np.maximum(paths[:, i] + drift + diffusion, 1e-6)

        return time_grid, paths


@dataclass
class HullWhiteModel:
    """Hull-White (1-factor) model with constant theta (simplified)."""

    a: float  # mean reversion speed
    sigma: float
    theta: float  # constant theta (simplified version)
    r0: float
    curve: Optional[YieldCurve] = None

    def __post_init__(self) -> None:
        if self.curve is None:
            self.curve = YieldCurve()

    def bond_price(self, T: float) -> float:
        """Return P(0, T) using simplified HW with constant theta."""
        if T <= 0:
            return 1.0
        a, s, theta = self.a, self.sigma, self.theta
        B = (1 - np.exp(-a * T)) / a
        
        # Using Vasicek-like form with constant theta
        term1 = (theta - (s**2)/(2*a**2)) * (B - T)
        term2 = (s**2)/(4*a) * (B**2)
        A = np.exp(term1 - term2)
        
        return float(A * np.exp(-B * self.r0))
    
    def discount_factor(self, T: float) -> float:
        """Alias for bond_price for consistency."""
        return self.bond_price(T)
    
    def zero_rate(self, T: float) -> float:
        """Return zero rate R(0,T) from discount factor."""
        if T == 0:
            return self.r0
        P = self.bond_price(T)
        return float(-np.log(P) / T)

    def simulate_paths(self, T: float, n_steps: int = 100, n_paths: int = 10) -> tuple:
        """Simulate short rate paths using Euler-Maruyama scheme.

        Note: Simplified simulation with constant theta.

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
                paths[:, i] + (self.theta - self.a * paths[:, i]) * dt + self.sigma * dW
            )

        return time_grid, paths

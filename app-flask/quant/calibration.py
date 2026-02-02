"""Calibration utilities and market data ingestion for short-rate models."""

from __future__ import annotations

import base64
import io
import os
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from quant.curve import YieldCurve
from quant.models import CIRModel, HullWhiteModel, VasicekModel

# Make matplotlib optional for Vercel deployment
try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


@dataclass
class MarketCurve:
    """Container for market zero rates."""

    tenors: List[float]
    rates: List[float]
    source: str


def fetch_market_curve() -> MarketCurve:
    """
    Load the latest Treasury yield curve from local CSV file.
    Falls back to a synthetic curve if the file cannot be read.
    """
    try:
        csv_path = os.path.join(os.path.dirname(__file__), "daily-treasury-rates.csv")
        df = pd.read_csv(csv_path)

        # Tenor mapping
        mapping = {
            "1 Mo": 1 / 12,
            "2 Mo": 2 / 12,
            "3 Mo": 3 / 12,
            "4 Mo": 4 / 12,
            "6 Mo": 6 / 12,
            "1 Yr": 1.0,
            "2 Yr": 2.0,
            "3 Yr": 3.0,
            "5 Yr": 5.0,
            "7 Yr": 7.0,
            "10 Yr": 10.0,
            "20 Yr": 20.0,
            "30 Yr": 30.0,
        }

        # Use only the most recent date
        latest = df.iloc[0]
        tenors, rates = [], []
        for col, tenor in mapping.items():
            if col in latest and not pd.isna(latest[col]):
                tenors.append(tenor)
                rates.append(float(latest[col]) / 100.0)

        if not tenors:
            raise ValueError("No valid tenor columns found")

        date_str = latest.get("Date", "dernière date")
        source = f"U.S. Treasury ({date_str})"

        return MarketCurve(tenors=tenors, rates=rates, source=source)
    except Exception as e:
        # Fallback to default US Treasury par yields
        maturities = [0.083, 0.125, 0.167, 0.25, 0.333, 0.5, 1, 2, 3, 5, 7, 10, 20, 30]
        par_yields = [0.0404, 0.0402, 0.0402, 0.0394, 0.0386, 0.0379,
                      0.0365, 0.0355, 0.0356, 0.0368, 0.0387, 0.0410, 0.0468, 0.0473]
        
        # Bootstrap to get zero rates
        from quant.curve import bootstrap_yield_curve
        zero_rates = bootstrap_yield_curve(np.array(maturities), np.array(par_yields))
        
        return MarketCurve(
            tenors=maturities,
            rates=zero_rates.tolist(),
            source="U.S. Treasury (Default Data - Bootstrapped from Par Yields)",
        )


def _fit_vasicek(tenors: List[float], discounts: np.ndarray) -> VasicekModel:
    """Calibrate Vasicek model by least-squares on discount factors."""

    def objective(x: np.ndarray) -> np.ndarray:
        kappa, theta, sigma, r0 = x
        model = VasicekModel(kappa=abs(kappa), theta=theta, sigma=abs(sigma), r0=r0)
        model_df = np.array([model.bond_price(t) for t in tenors])
        
        # Penalize invalid discount factors
        if np.any(model_df <= 0) or np.any(model_df > 1):
            return np.ones_like(discounts) * 1e10
        
        # Weighted error (more weight on longer maturities)
        weights = np.sqrt(tenors)
        return weights * (model_df - discounts)

    # Estimate r0 from the first discount factor
    first_discount = discounts[0]
    first_tenor = tenors[0]

    if np.isnan(first_discount) or first_discount <= 0:
        first_discount = 0.95

    r0_estimate = -np.log(first_discount) / first_tenor if first_tenor > 0 else 0.04
    r0_init = np.clip(r0_estimate, 0.01, 0.1)

    # Initial guess: [kappa, theta, sigma, r0]
    x0 = np.array([0.3, 0.045, 0.02, r0_init])

    # Bounds: [lower bounds], [upper bounds]
    res = least_squares(
        objective, x0, bounds=([0.01, 0.02, 0.005, 0.01], [3.0, 0.08, 0.15, 0.1]),
        max_nfev=500
    )
    kappa, theta, sigma, r0 = res.x
    return VasicekModel(
        kappa=float(abs(kappa)), theta=float(theta), sigma=float(abs(sigma)), r0=float(r0)
    )


def _fit_cir(tenors: List[float], discounts: np.ndarray) -> CIRModel:
    """Calibrate CIR model parameters."""

    def objective(x: np.ndarray) -> np.ndarray:
        kappa, theta, sigma, r0 = x
        model = CIRModel(kappa=abs(kappa), theta=abs(theta), sigma=abs(sigma), r0=abs(r0))
        model_df = np.array([model.bond_price(t) for t in tenors])
        
        # Penalize invalid discount factors
        if np.any(model_df <= 0) or np.any(model_df > 1):
            return np.ones_like(discounts) * 1e10
        
        # Weighted error
        weights = np.sqrt(tenors)
        return weights * (model_df - discounts)

    first_discount = discounts[0]
    r0_init = np.clip(-np.log(first_discount) / tenors[0], 0.01, 0.1)
    x0 = np.array([0.5, 0.045, 0.08, r0_init])
    res = least_squares(
        objective, x0, bounds=([0.01, 0.02, 0.01, 0.01], [3.0, 0.08, 0.3, 0.1]),
        max_nfev=500
    )
    kappa, theta, sigma, r0 = res.x
    return CIRModel(
        kappa=float(abs(kappa)), theta=float(abs(theta)), sigma=float(abs(sigma)), r0=float(abs(r0))
    )


def _fit_hw(
    tenors: List[float], discounts: np.ndarray, base_curve: YieldCurve
) -> HullWhiteModel:
    """Calibrate Hull-White model volatility and mean reversion."""

    def objective(x: np.ndarray) -> np.ndarray:
        a, sigma, theta = x
        model = HullWhiteModel(
            a=abs(a), sigma=abs(sigma), theta=theta, r0=base_curve.rates[0], curve=base_curve
        )
        model_df = np.array([model.bond_price(t) for t in tenors])
        
        # Penalize invalid discount factors
        if np.any(model_df <= 0) or np.any(model_df > 1):
            return np.ones_like(discounts) * 1e10
        
        # Weighted error
        weights = np.sqrt(tenors)
        return weights * (model_df - discounts)

    x0 = np.array([0.2, 0.015, 0.045])
    res = least_squares(
        objective, x0, bounds=([0.01, 0.005, 0.02], [2.0, 0.1, 0.08]),
        max_nfev=500
    )
    a, sigma, theta = res.x
    return HullWhiteModel(
        a=float(abs(a)),
        sigma=float(abs(sigma)),
        theta=float(theta),
        r0=base_curve.rates[0],
        curve=base_curve,
    )


def calibrate_all_models(curve: MarketCurve) -> Dict[str, object]:
    """Calibrate Vasicek, CIR, and Hull-White models to the market curve."""
    rates = np.array(curve.rates)
    tenors = curve.tenors

    # Compute discount factors from zero rates
    discounts = np.exp(-rates * np.array(tenors))

    # Create base yield curve for Hull-White
    base_curve = YieldCurve(points=zip(tenors, rates))

    # Calibrate all three models
    vas = _fit_vasicek(tenors, discounts)
    cir = _fit_cir(tenors, discounts)
    hw = _fit_hw(tenors, discounts, base_curve)

    return {"Vasicek": vas, "CIR": cir, "Hull-White": hw, "curve": base_curve}


def make_curve_plots(
    curve: MarketCurve, calibrated: Dict[str, object]
) -> Tuple[str, str]:
    """Return base64-encoded PNGs for zero rates and discount factors."""
    if not MATPLOTLIB_AVAILABLE:
        return "", ""

    import matplotlib.pyplot as plt

    tenors = np.array(curve.tenors)
    market_rates = np.array(curve.rates)
    market_df = np.exp(-market_rates * tenors)

    # Zero-rate plot
    fig1, ax1 = plt.subplots()
    ax1.plot(tenors, market_rates * 100, "o-", label="Marché")
    for name, model in calibrated.items():
        if name == "curve":
            continue
        model_rates = []
        for t in tenors:
            df = model.bond_price(t)
            rate = -np.log(df) / t if t > 0 else market_rates[0]
            model_rates.append(rate * 100)
        ax1.plot(tenors, model_rates, label=name)
    ax1.set_xlabel("Échéance (années)")
    ax1.set_ylabel("Taux zéro (%)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    buf1 = io.BytesIO()
    fig1.tight_layout()
    fig1.savefig(buf1, format="png")
    plt.close(fig1)
    plot1 = base64.b64encode(buf1.getvalue()).decode()

    # Discount factor plot
    fig2, ax2 = plt.subplots()
    ax2.plot(tenors, market_df, "o-", label="DF marché")
    for name, model in calibrated.items():
        if name == "curve":
            continue
        model_df = [model.bond_price(t) for t in tenors]
        ax2.plot(tenors, model_df, label=f"DF {name}")
    ax2.set_xlabel("Échéance (années)")
    ax2.set_ylabel("Facteur d'actualisation")
    ax2.legend()
    ax2.grid(alpha=0.3)
    buf2 = io.BytesIO()
    fig2.tight_layout()
    fig2.savefig(buf2, format="png")
    plt.close(fig2)
    plot2 = base64.b64encode(buf2.getvalue()).decode()

    return plot1, plot2


def make_short_rate_plots(
    calibrated: Dict[str, object], T: float = 10.0
) -> Dict[str, str]:
    """Generate short rate simulation plots for each model.

    Args:
        calibrated: Dictionary of calibrated models
        T: Time horizon for simulation (years)

    Returns:
        Dictionary mapping model names to base64-encoded PNG plots
    """
    if not MATPLOTLIB_AVAILABLE:
        return {}

    import matplotlib.pyplot as plt

    plots = {}
    n_paths = 10
    n_steps = 200

    for name, model in calibrated.items():
        if name == "curve":
            continue

        # Simulate paths
        time_grid, paths = model.simulate_paths(T=T, n_steps=n_steps, n_paths=n_paths)

        # Create plot
        fig, ax = plt.subplots(figsize=(8, 5))
        for i in range(n_paths):
            ax.plot(time_grid, paths[i, :] * 100, alpha=0.6, linewidth=1.5)

        # Add mean path
        mean_path = np.mean(paths, axis=0)
        ax.plot(time_grid, mean_path * 100, "k--", linewidth=2, label="Moyenne")

        ax.set_xlabel("Temps (années)")
        ax.set_ylabel("Taux court r(t) (%)")
        ax.set_title(f"Simulation de {n_paths} chemins - {name}")
        ax.legend()
        ax.grid(alpha=0.3)

        # Convert to base64
        buf = io.BytesIO()
        fig.tight_layout()
        fig.savefig(buf, format="png", dpi=100)
        plt.close(fig)
        plots[name] = base64.b64encode(buf.getvalue()).decode()

    return plots

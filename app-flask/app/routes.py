"""Web routes for the IRS pricing demo."""

from __future__ import annotations

from flask import Blueprint, render_template, request

from quant import (
    calibrate_all_models,
    fetch_market_curve,
    make_curve_plots,
    make_short_rate_plots,
    price_swap,
)

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Homepage with French description."""
    return render_template("index.html")


@main_bp.route("/pricing", methods=["GET", "POST"])
def pricing():
    """Pricing page with separate calibration and swap valuation."""
    # Fetch market curve
    market = fetch_market_curve()

    # Parse input values from form (or defaults for GET request)
    inputs = {
        "notional": float(request.form.get("notional", "1000000")),
        "maturity": float(request.form.get("maturity", "5")),
        "frequency": request.form.get("frequency", "annual"),
        "fixed_rate": float(request.form.get("fixed_rate", "0.03")),
    }

    calibrated_models = {}
    plots = {"rates": "", "discounts": ""}
    short_rate_plots = {}
    swap_values = {}
    action = request.form.get("action", "")

    # Handle calibration
    if action == "calibrate":
        calibrated_models = calibrate_all_models(market)
        plots["rates"], plots["discounts"] = make_curve_plots(market, calibrated_models)
        short_rate_plots = make_short_rate_plots(calibrated_models, T=10.0)

    # Handle swap pricing
    elif action == "price_swap":
        calibrated_models = calibrate_all_models(market)
        plots["rates"], plots["discounts"] = make_curve_plots(market, calibrated_models)
        short_rate_plots = make_short_rate_plots(calibrated_models, T=10.0)

        # Price the swap using calibrated models
        for name, model in calibrated_models.items():
            if name != "curve":
                swap_values[name] = price_swap(
                    notional=inputs["notional"],
                    maturity_years=inputs["maturity"],
                    frequency=inputs["frequency"],
                    fixed_rate=inputs["fixed_rate"],
                    model=model,
                )

    return render_template(
        "pricing.html",
        market=market,
        calibrated=calibrated_models,
        plots=plots,
        short_rate_plots=short_rate_plots,
        swap_values=swap_values,
        inputs=inputs,
    )

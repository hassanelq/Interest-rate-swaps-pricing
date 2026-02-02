import math
from flask import Flask, render_template, request, jsonify

from utils.curve import bootstrap_curve, get_df_from_curve, get_default_sofr_curve
from utils.swap import price_swap_curve, price_with_discount_func
from utils.calibration import calibrate_vasicek, calibrate_cir
from models.hull_white import zero_coupon_price_from_curve, calibration_stub
from models.vasicek import zero_coupon_price as vasicek_price
from models.cir import zero_coupon_price as cir_price
from utils.sofr import load_sofr_swap_rates, load_sofr_history

app = Flask(__name__)


# Home page renders the dashboard.
@app.route("/")
def index():
    return render_template("index.html")


# Build the deterministic discount curve from user market data.
@app.route("/api/data/sofr_swap", methods=["GET"])
def api_data_sofr_swap():
    """Return the SOFR OIS par swap curve raw points."""
    data = load_sofr_swap_rates()
    return jsonify({"data": data})


@app.route("/api/data/sofr_history", methods=["GET"])
def api_data_sofr_history():
    """Return historical SOFR daily time series for real-world estimation."""
    data = load_sofr_history(with_dates=True)
    return jsonify({"data": data})


@app.route("/api/curve/bootstrap", methods=["POST"])
def api_bootstrap_curve():
    data = request.get_json(force=True, silent=True) or {}
    market_data = data.get("market_data")
    curve = bootstrap_curve(market_data)
    return jsonify({"curve": curve})


# Price swap using deterministic bootstrapped curve.
@app.route("/api/swap/price_curve", methods=["POST"])
def api_price_curve():
    data = request.get_json(force=True, silent=True) or {}
    curve = data.get("curve") or get_default_sofr_curve()
    params = data.get("swap", {})
    try:
        notional = float(params.get("notional", 1_000_000))
        maturity = float(params.get("maturity", 5.0))
        fixed_rate = float(params.get("fixed_rate", 0.02))
        frequency = int(params.get("frequency", 1))
        payer = bool(params.get("payer", True))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid swap inputs"}), 400
    result = price_swap_curve(curve, notional, maturity, fixed_rate, frequency, payer)
    return jsonify(result)


# Calibrate short-rate model parameters to the bootstrapped curve.
@app.route("/api/calibrate/<model>", methods=["POST"])
def api_calibrate(model):
    data = request.get_json(force=True, silent=True) or {}
    curve = data.get("curve") or get_default_sofr_curve()

    model = model.lower()
    if model == "vasicek":
        calib = calibrate_vasicek(curve)
    elif model == "cir":
        calib = calibrate_cir(curve)
    elif model in ("hullwhite", "hull_white"):
        # Hull-White is already fitted to the curve via theta(t); no numerical calibration.
        calib = calibration_stub(a=0.1, sigma=0.01, market_curve=curve)
    else:
        return jsonify({"error": "Unknown model"}), 400
    return jsonify(calib)


def discount_from_model(model_name: str, params: dict, curve: list):
    """Create a discount function for pricing from calibrated parameters."""
    model_name = model_name.lower()
    if model_name == "vasicek":
        a, b, sigma, r0 = params["a"], params["b"], params["sigma"], params.get("r0", 0.01)

        def df(t):
            return vasicek_price(a, b, sigma, r0, t)

    elif model_name == "cir":
        a, b, sigma, r0 = params["a"], params["b"], params["sigma"], params.get("r0", 0.01)

        def df(t):
            return cir_price(a, b, sigma, r0, t)

    else:

        def df(t):
            return zero_coupon_price_from_curve(params.get("a", 0.1), params.get("sigma", 0.01), curve, t)

    return df


def bump_curve(curve: list, bump: float) -> list:
    """
    Parallel bump in yield (in absolute terms, e.g. 0.001 = 10 bps).
    We convert the bump to discount factor adjustments.
    """
    bumped = []
    for pt in curve:
        t = pt["maturity"]
        df = pt["df"] * math.exp(-bump * t)
        bumped.append({"maturity": t, "df": df, "zero_rate": (-math.log(df) / t) if t > 0 else 0.0})
    return bumped


# Price using a chosen model and report sensitivities.
@app.route("/api/swap/price_model", methods=["POST"])
def api_price_model():
    data = request.get_json(force=True, silent=True) or {}
    curve = data.get("curve") or get_default_sofr_curve()
    params = data.get("swap", {})
    try:
        notional = float(params.get("notional", 1_000_000))
        maturity = float(params.get("maturity", 5.0))
        fixed_rate = float(params.get("fixed_rate", 0.02))
        frequency = int(params.get("frequency", 1))
        payer = bool(params.get("payer", True))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid swap inputs"}), 400

    model = data.get("model", "vasicek").lower()
    # Calibrate or build model curves.
    if model == "vasicek":
        calib = calibrate_vasicek(curve)
    elif model == "cir":
        calib = calibrate_cir(curve)
    else:
        calib = calibration_stub(a=0.1, sigma=0.01, market_curve=curve)

    discount_fn = discount_from_model(model, calib, curve)
    model_price = price_with_discount_func(discount_fn, notional, maturity, fixed_rate, frequency, payer)
    base_curve_price = price_swap_curve(curve, notional, maturity, fixed_rate, frequency, payer)

    # Simple bump-and-reprice sensitivities.
    bumped_up_curve = bump_curve(curve, 0.001)  # +10 bps
    bumped_down_curve = bump_curve(curve, -0.001)  # -10 bps
    up_price = price_swap_curve(bumped_up_curve, notional, maturity, fixed_rate, frequency, payer)
    down_price = price_swap_curve(bumped_down_curve, notional, maturity, fixed_rate, frequency, payer)

    param_bump = 0.01
    param_up_price = model_price["pv"]
    param_down_price = model_price["pv"]
    if model in ("vasicek", "cir"):
        bumped_params = dict(calib)
        bumped_params["a"] = calib["a"] + param_bump
        bumped_params["sigma"] = calib["sigma"] + param_bump
        discount_fn_up = discount_from_model(model, bumped_params, curve)
        up = price_with_discount_func(discount_fn_up, notional, maturity, fixed_rate, frequency, payer)
        param_up_price = up["pv"]

        bumped_params_dn = dict(calib)
        bumped_params_dn["a"] = max(0.0001, calib["a"] - param_bump)
        bumped_params_dn["sigma"] = max(0.0001, calib["sigma"] - param_bump)
        discount_fn_dn = discount_from_model(model, bumped_params_dn, curve)
        dn = price_with_discount_func(discount_fn_dn, notional, maturity, fixed_rate, frequency, payer)
        param_down_price = dn["pv"]

    sensitivities = {
        "curve_up_10bps": up_price["pv"] - base_curve_price["pv"],
        "curve_down_10bps": down_price["pv"] - base_curve_price["pv"],
        "param_up": param_up_price - model_price["pv"],
        "param_down": param_down_price - model_price["pv"],
    }

    return jsonify(
        {
            "model": model,
            "calibration": calib,
            "model_price": model_price,
            "deterministic_price": base_curve_price,
            "pv_difference": model_price["pv"] - base_curve_price["pv"],
            "sensitivities": sensitivities,
        }
    )


if __name__ == "__main__":
    app.run(debug=True)

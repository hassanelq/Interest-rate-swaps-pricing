"""
Data helpers for SOFR market inputs.
- SOFR_Swap_Rates.csv: SOFR OIS par swap curve (tenor + rate)
- SOFR.csv: historical daily SOFR time series (used for real-world estimation)
"""

import csv
import os
from typing import List, Dict

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def normalize_percent(rate: float) -> float:
    """Convert percentages to decimals; leave decimals untouched."""
    return rate / 100.0 if rate > 1.0 else rate


def tenor_to_years(tenor: str) -> float:
    """
    Convert tenor strings like 1D, 1W, 3M, 5Y, 37M into year fractions.
    Days -> 365 convention, Weeks -> 52, Months -> 12.
    """
    text = tenor.strip().upper()
    num_str = "".join([ch for ch in text if ch.isdigit() or ch == "."])
    if not num_str:
        return 0.0
    try:
        num = float(num_str)
    except ValueError:
        return 0.0
    if text.endswith("D"):
        return num / 360.0  # day-count for OIS short tenors (keep off x=0)
    if text.endswith("W"):
        return num / 52.0
    if text.endswith("M"):
        return num / 12.0
    if text.endswith("Y"):
        return num
    # Fallback: assume years if suffix unknown.
    return num


def load_sofr_swap_rates(path: str = None) -> List[Dict[str, float]]:
    """
    Load SOFR OIS par swap curve from CSV.
    Returns a list of dicts with maturity (years), rate (decimal), type, and frequency.
    Short tenors (<= 0.5y) are treated as deposits for bootstrapping convenience.
    """
    path = path or os.path.join(BASE_DIR, "data", "SOFR_Swap_Rates.csv")
    data = []
    if not os.path.exists(path):
        return data
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            tenor_key = next((k for k in row.keys() if "tenor" in k.lower()), "Tenor")
            rate_key = next((k for k in row.keys() if "rate" in k.lower()), "Rate")
            tenor = row.get(tenor_key) or ""
            rate_str = row.get(rate_key) or "0"
            rate_clean = rate_str.replace("%", "").strip()
            try:
                rate_val = normalize_percent(float(rate_clean))
            except ValueError:
                continue
            maturity = tenor_to_years(tenor)
            if maturity <= 0:
                continue
            entry_type = "deposit" if maturity <= 0.5 else "swap"
            # Light rounding for readability; internal calculations still use these values.
            maturity = round(maturity, 6)
            rate_val = round(rate_val, 6)
            data.append({"type": entry_type, "maturity": maturity, "rate": rate_val, "frequency": 1})
    return data


def load_sofr_history(path: str = None, with_dates: bool = False):
    """
    Load daily SOFR history. Values in the CSV are percentages; converted to decimals.
    If with_dates=True, returns list of {date, rate}; otherwise list of rates.
    """
    path = path or os.path.join(BASE_DIR, "data", "SOFR.csv")
    if not os.path.exists(path):
        return []
    records = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rate_raw = row.get("SOFR")
            if rate_raw is None or rate_raw.strip() == "":
                continue
            try:
                rate_val = normalize_percent(float(rate_raw))
            except ValueError:
                continue
            if with_dates:
                records.append({"date": row.get("observation_date", ""), "rate": rate_val})
            else:
                records.append(rate_val)
    return records

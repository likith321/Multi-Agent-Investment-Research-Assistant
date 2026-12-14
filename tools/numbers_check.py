"""Verifies numerical figures reported by the LLM against raw source data.
Prevents financial hallucinations by comparing each key figure to yfinance inputs
with a small tolerance for standard rounding.
"""
import math
from typing import Union

ABS_TOLERANCE = 0.05  # absolute difference tolerance (e.g. 0.25 vs 0.248)
REL_TOLERANCE = 0.03  # 3% relative tolerance for slight rounding variations


def is_figure_close(reported: Union[float, int, None], source: Union[float, int, None]) -> bool:
    """Compare two numbers allowing for minor rounding differences."""
    if reported is None or source is None:
        return False
    try:
        r_val, s_val = float(reported), float(source)
        return math.isclose(r_val, s_val, rel_tol=REL_TOLERANCE, abs_tol=ABS_TOLERANCE)
    except (ValueError, TypeError):
        return str(reported).strip().lower() == str(source).strip().lower()


def verify_figures(report_data: dict, source_data: dict) -> dict:
    """Compare report key_figures list against raw source data fields."""
    key_figures = report_data.get("key_figures", []) if isinstance(report_data, dict) else []
    details = []
    verified_count = 0
    mismatched_count = 0
    not_found_count = 0

    for item in key_figures:
        if not isinstance(item, dict):
            continue
        label = item.get("label", "Figure")
        reported_val = item.get("value")
        data_key = item.get("data_key", "")

        source_val = source_data.get(data_key) if source_data else None

        if data_key not in source_data or source_val is None:
            status = "not_found"
            not_found_count += 1
            msg = f"Key '{data_key}' not found in source data."
        elif is_figure_close(reported_val, source_val):
            status = "verified"
            verified_count += 1
            msg = f"Verified ({reported_val} matches source {source_val})."
        else:
            status = "mismatched"
            mismatched_count += 1
            msg = f"Mismatched! Reported {reported_val}, but source data has {source_val}."

        details.append({
            "label": label,
            "data_key": data_key,
            "reported_value": reported_val,
            "source_value": source_val,
            "status": status,
            "message": msg,
        })

    total = len(details)
    passed = (mismatched_count == 0) and (not_found_count == 0) and (total > 0)

    return {
        "total": total,
        "verified": verified_count,
        "mismatched": mismatched_count,
        "not_found": not_found_count,
        "passed": passed,
        "details": details,
    }

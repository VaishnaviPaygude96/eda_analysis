#!/usr/bin/env python3
"""Reproducible chunk-based cleaning pipeline for the Indian E-Commerce EDA capstone.

The pipeline preserves the source columns, deduplicates transaction_id globally,
normalizes categories/states/dates, repairs invalid monetary fields, and writes
an auditable cleaning profile. It does not silently infer a delivery SLA.
"""
from __future__ import annotations
import argparse, json, os, re, sys
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

try:
    from .date_utils import parse_mixed_date
except ImportError:  # Direct execution: python scripts/data_cleaning.py
    from date_utils import parse_mixed_date

STATE_MAP = {
    "MH": "Maharashtra", "MAHARASHTRA": "Maharashtra",
    "DL": "Delhi", "DELHI": "Delhi", "NCT OF DELHI": "Delhi",
    "KA": "Karnataka", "KARNATAKA": "Karnataka",
    "TN": "Tamil Nadu", "TAMIL NADU": "Tamil Nadu",
    "GJ": "Gujarat", "GUJARAT": "Gujarat",
    "AP": "Andhra Pradesh", "ANDHRA PRADESH": "Andhra Pradesh",
    "UP": "Uttar Pradesh", "UTTAR PRADESH": "Uttar Pradesh",
    "WB": "West Bengal", "WEST BENGAL": "West Bengal",
    "HR": "Haryana", "HARYANA": "Haryana",
    "PN": "Punjab", "PB": "Punjab", "PUNJAB": "Punjab",
    "RJ": "Rajasthan", "RAJASTHAN": "Rajasthan",
    "MP": "Madhya Pradesh", "MADHYA PRADESH": "Madhya Pradesh",
    "OTHERS": "Others", "OTHER": "Others",
}
GST_RATE_BY_CATEGORY = {
    # Rates inferred from the median GST / (final_price * quantity) among
    # non-negative, positive-base observations in the supplied raw dataset.
    "Books": 0.05, "Clothing": 0.05, "Groceries": 0.05,
    "Home": 0.12,
    "Beauty": 0.18, "Electronics": 0.18, "Furniture": 0.18, "Sports": 0.18,
}

TEXT_COLS = ["transaction_id", "product_id", "product_category", "sub_category",
             "payment_mode", "order_status", "return_reason", "buyer_state",
             "seller_state", "customer_segment", "device_type", "browser_type",
             "loyalty_member"]
DATE_COLS = ["transaction_date", "delivery_date", "return_date"]
NUMERIC_COLS = ["user_id", "product_price", "discount_percent", "final_price", "quantity",
                "delivery_days", "return_flag", "seller_rating", "customer_rating",
                "gst_amount", "shipping_cost", "refund_amount", "session_duration_min",
                "has_reviews"]


def _strip_text(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})


def _norm_title(s: pd.Series) -> pd.Series:
    return _strip_text(s).str.replace(r"\s+", " ", regex=True).str.title()


def _norm_state(s: pd.Series) -> pd.Series:
    raw = _strip_text(s).str.upper().str.replace(r"\s+", " ", regex=True)
    return raw.map(STATE_MAP).fillna(raw.str.title()).fillna("Unknown")


def _jsonable(v):
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating,)): return float(v)
    if isinstance(v, (np.bool_,)): return bool(v)
    return v


def collect_reference_values(input_path: Path, chunksize: int = 100_000):
    """Profile raw data and calculate stable category / category-state medians."""
    value_columns = ["product_price", "discount_percent", "seller_rating",
                     "customer_rating", "shipping_cost"]
    values = {k: {} for k in value_columns}
    rating_state_values = {"seller_rating": {}, "customer_rating": {}}
    raw_nulls = Counter()
    raw_anomalies = Counter()
    category_counts = Counter()
    gst_zero_counts = Counter()
    price_over_50k_counts = Counter()
    price_over_500k_counts = Counter()
    raw_count = 0

    for chunk in pd.read_csv(input_path, chunksize=chunksize, low_memory=False):
        raw_count += len(chunk)
        raw_nulls.update(chunk.isna().sum().to_dict())
        cat = _norm_title(chunk["product_category"]).fillna("Unknown")
        buyer_state = _norm_state(chunk["buyer_state"]).fillna("Unknown")
        seller_state = _norm_state(chunk["seller_state"]).fillna("Unknown")
        category_counts.update(cat.value_counts().to_dict())

        numeric = {c: pd.to_numeric(chunk[c], errors="coerce") for c in NUMERIC_COLS}
        return_binary = _binary_series(chunk["return_flag"])
        valid_rules = {
            "product_price": numeric["product_price"].gt(0),
            "discount_percent": numeric["discount_percent"].between(0, 100),
            "seller_rating": numeric["seller_rating"].between(1, 5),
            "customer_rating": numeric["customer_rating"].between(1, 5),
            "shipping_cost": numeric["shipping_cost"].between(0, 500),
        }
        for col in value_columns:
            tmp = pd.DataFrame({"cat": cat, "val": numeric[col]})
            tmp = tmp.loc[valid_rules[col] & tmp["val"].notna()]
            for name, group in tmp.groupby("cat")["val"]:
                values[col].setdefault(name, []).append(group.to_numpy(dtype="float64"))

        for col, state in [("seller_rating", seller_state), ("customer_rating", buyer_state)]:
            tmp = pd.DataFrame({"cat": cat, "state": state, "val": numeric[col]})
            tmp = tmp.loc[tmp["val"].between(1, 5)]
            for (category, state_name), group in tmp.groupby(["cat", "state"])["val"]:
                key = f"{category}||{state_name}"
                rating_state_values[col].setdefault(key, []).append(group.to_numpy(dtype="float64"))

        raw_anomalies["discount_negative"] += int(numeric["discount_percent"].lt(0).sum())
        raw_anomalies["discount_over_100"] += int(numeric["discount_percent"].gt(100).sum())
        raw_anomalies["final_price_recalculation_mismatch_gt_0_01"] += int(
            (numeric["final_price"] - numeric["product_price"] *
             (1 - numeric["discount_percent"] / 100)).abs().gt(0.01).sum())
        raw_anomalies["negative_product_price"] += int(numeric["product_price"].lt(0).sum())
        raw_anomalies["negative_final_price"] += int(numeric["final_price"].lt(0).sum())
        raw_anomalies["negative_gst"] += int(numeric["gst_amount"].lt(0).sum())
        raw_anomalies["zero_gst"] += int(numeric["gst_amount"].eq(0).sum())
        raw_anomalies["negative_shipping_cost"] += int(numeric["shipping_cost"].lt(0).sum())
        raw_anomalies["shipping_cost_over_500"] += int(numeric["shipping_cost"].gt(500).sum())
        raw_anomalies["negative_refund_amount"] += int(numeric["refund_amount"].lt(0).sum())
        raw_anomalies["delivery_before_transaction"] += int(
            (parse_mixed_date(chunk["delivery_date"]) <
             parse_mixed_date(chunk["transaction_date"])).sum())
        raw_anomalies["return_date_before_transaction"] += int(
            (parse_mixed_date(chunk["return_date"]) <
             parse_mixed_date(chunk["transaction_date"])).sum()
        )
        raw_anomalies["delivery_date_missing"] += int(chunk["delivery_date"].isna().sum())
        raw_anomalies["return_reason_without_return_flag"] += int(
            (chunk["return_reason"].notna() & return_binary.eq(0)).sum()
        )
        raw_anomalies["return_date_without_return_flag"] += int(
            (chunk["return_date"].notna() & return_binary.eq(0)).sum())
        raw_anomalies["return_status_flag_conflicts"] += int(
            ((chunk["order_status"].astype("string").str.strip().str.lower() == "returned") !=
             (return_binary == 1)).sum())
        raw_anomalies["product_price_over_50k"] += int(numeric["product_price"].gt(50_000).sum())
        raw_anomalies["product_price_over_500k"] += int(numeric["product_price"].gt(500_000).sum())
        raw_anomalies["session_duration_over_300"] += int(numeric["session_duration_min"].gt(300).sum())
        raw_anomalies["session_duration_over_600"] += int(numeric["session_duration_min"].gt(600).sum())
        raw_anomalies["delivery_days_mismatch_gt_0_01"] += int(
            ((numeric["delivery_days"] -
              (parse_mixed_date(chunk["delivery_date"]) -
               parse_mixed_date(chunk["transaction_date"])).dt.total_seconds() / 86400).abs() > 0.01).sum()
        )
        gst_zero_counts.update(cat.loc[numeric["gst_amount"].eq(0)].value_counts().to_dict())
        price_over_50k_counts.update(cat.loc[numeric["product_price"].gt(50_000)].value_counts().to_dict())
        price_over_500k_counts.update(cat.loc[numeric["product_price"].gt(500_000)].value_counts().to_dict())

    medians = {}
    for col, bycat in values.items():
        medians[col] = {}
        all_groups = []
        for category, arrays in bycat.items():
            combined = np.concatenate(arrays) if arrays else np.array([], dtype=float)
            medians[col][category] = float(np.median(combined)) if combined.size else None
            if combined.size:
                all_groups.append(combined)
        overall = np.concatenate(all_groups) if all_groups else np.array([], dtype=float)
        medians[col]["__overall__"] = float(np.median(overall)) if overall.size else 0.0

    rating_state_medians = {}
    rating_state_counts = {}
    for col, groups in rating_state_values.items():
        rating_state_medians[col] = {}
        rating_state_counts[col] = {}
        for key, arrays in groups.items():
            combined = np.concatenate(arrays) if arrays else np.array([], dtype=float)
            rating_state_medians[col][key] = float(np.median(combined)) if combined.size else None
            rating_state_counts[col][key] = int(combined.size)

    category_quality = []
    for category, total in sorted(category_counts.items()):
        category_quality.append({
            "product_category": category,
            "raw_rows": int(total),
            "zero_gst_rows": int(gst_zero_counts.get(category, 0)),
            "zero_gst_pct": float(gst_zero_counts.get(category, 0) / total * 100) if total else 0.0,
            "inferred_gst_rate": float(GST_RATE_BY_CATEGORY.get(category, 0.18)),
            "product_price_over_50k_rows": int(price_over_50k_counts.get(category, 0)),
            "product_price_over_500k_rows": int(price_over_500k_counts.get(category, 0)),
            "high_price_review": (
                "Retain as category-plausible; validate SKU-level evidence"
                if category == "Furniture" and price_over_500k_counts.get(category, 0) else
                "High-risk category mismatch; verify SKU, units, and source price before use"
                if category == "Clothing" and price_over_500k_counts.get(category, 0) else
                "Flag for manual review; do not auto-delete"
                if price_over_500k_counts.get(category, 0) else
                "No >₹500,000 source-price records"
            ),
        })

    return {
        "row_count_raw": int(raw_count),
        "raw_null_counts": dict(raw_nulls),
        "raw_anomalies": dict(raw_anomalies),
        "category_counts_raw": dict(category_counts),
        "category_medians": medians,
        "rating_category_state_medians": rating_state_medians,
        "rating_category_state_counts": rating_state_counts,
        "raw_category_quality": category_quality,
    }

def _binary_series(series: pd.Series) -> pd.Series:
    """Normalize common boolean spellings and numeric 0/1 values to int8."""
    text = series.astype("string").str.strip().str.lower()
    mapped = text.map({
        "true": 1, "t": 1, "yes": 1, "y": 1, "1": 1,
        "false": 0, "f": 0, "no": 0, "n": 0, "0": 0,
    })
    numeric = pd.to_numeric(series, errors="coerce")
    result = mapped.fillna(numeric.where(numeric.isin([0, 1])))
    return result.fillna(0).clip(0, 1).astype("int8")


def clean_chunk(chunk: pd.DataFrame, medians: dict, counters: Counter) -> pd.DataFrame:
    df = chunk.copy()

    # Trim every object/string column, not only the known business dimensions.
    text_rows_changed = pd.Series(False, index=df.index)
    for c in df.select_dtypes(include=["object", "string"]).columns:
        original_text = df[c].astype("string")
        cleaned_text = _strip_text(df[c])
        text_rows_changed |= original_text.fillna("\\0").ne(cleaned_text.fillna("\\0"))
        df[c] = cleaned_text
    counters["rows_with_string_values_normalized"] += int(text_rows_changed.sum())

    payment_missing = _strip_text(df["payment_mode"]).isna()
    loyalty_missing = _strip_text(df["loyalty_member"]).isna()
    counters["payment_mode_missing_labeled_unknown"] += int(payment_missing.sum())
    counters["loyalty_member_missing_labeled_unknown"] += int(loyalty_missing.sum())

    df["product_category"] = _norm_title(df["product_category"]).fillna("Unknown")
    df["sub_category"] = _norm_title(df["sub_category"]).fillna("Unknown")
    for c in ["payment_mode", "order_status", "customer_segment", "device_type", "browser_type"]:
        df[c] = _norm_title(df[c]).fillna("Unknown")
    df["return_reason"] = _norm_title(df["return_reason"])
    df["loyalty_member"] = (
        _strip_text(df["loyalty_member"]).str.lower()
        .map({"yes": "Yes", "y": "Yes", "true": "Yes", "1": "Yes",
              "no": "No", "n": "No", "false": "No", "0": "No"})
        .fillna("Unknown")
    )
    df["buyer_state"] = _norm_state(df["buyer_state"])
    df["seller_state"] = _norm_state(df["seller_state"])

    # Parse all date fields using ISO and day-first mixed-format support.
    for c in DATE_COLS:
        df[c] = parse_mixed_date(df[c])

    raw_return_flag = df["return_flag"].copy()
    raw_has_reviews = df["has_reviews"].copy()
    for c in NUMERIC_COLS:
        if c in {"return_flag", "has_reviews"}:
            continue
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Preserve original monetary fields before any imputation/recalculation.
    # These are audit columns, not analytical substitutes for cleaned values.
    df["shipping_cost_source_value"] = df["shipping_cost"].copy()
    df["gst_amount_source_value"] = df["gst_amount"].copy()
    df["refund_amount_source_value"] = df["refund_amount"].copy()

    # A negative product_price is intrinsically invalid; a negative source
    # final_price may be derivative of an invalid discount and is checked later.
    negative_product = df["product_price"].lt(0)
    counters["negative_product_price_rows_dropped"] += int(negative_product.sum())
    df = df.loc[~negative_product].copy()

    # Keep source anomaly flags before repairing values.
    df["final_price_negative_source_flag"] = df["final_price"].lt(0).astype("int8")
    counters["negative_final_price_source_repaired"] += int(
        df["final_price_negative_source_flag"].sum()
    )
    df["discount_negative_flag"] = df["discount_percent"].lt(0).astype("int8")
    df["discount_over_100_flag"] = df["discount_percent"].gt(100).astype("int8")
    df["shipping_cost_negative_flag"] = df["shipping_cost"].lt(0).astype("int8")
    df["refund_amount_negative_source_flag"] = (
        df["refund_amount_source_value"].lt(0).astype("int8")
    )
    df["gst_zero_source_flag"] = df["gst_amount"].eq(0).astype("int8")
    df["gst_negative_source_flag"] = df["gst_amount"].lt(0).astype("int8")
    df["product_price_over_50k_flag"] = df["product_price"].gt(50_000).astype("int8")
    df["product_price_over_500k_flag"] = df["product_price"].gt(500_000).astype("int8")
    df["session_over_300_flag"] = df["session_duration_min"].gt(300).astype("int8")
    df["session_over_600_flag"] = df["session_duration_min"].gt(600).astype("int8")
    counters["product_price_over_50k_flagged_review"] += int(df["product_price_over_50k_flag"].sum())
    counters["product_price_over_500k_flagged"] += int(df["product_price_over_500k_flag"].sum())
    counters["session_over_300_flagged_not_dropped"] += int(df["session_over_300_flag"].sum())
    counters["session_over_600_flagged_not_dropped"] += int(df["session_over_600_flag"].sum())

    # Discount contract is 0-100%. Negative values are not assumed to be surcharges.
    bad_discount = df["discount_percent"].isna() | ~df["discount_percent"].between(0, 100)
    counters["discount_negative_imputed"] += int(df["discount_percent"].lt(0).sum())
    counters["discount_over_100_imputed"] += int(df["discount_percent"].gt(100).sum())
    counters["discount_missing_imputed"] += int(df["discount_percent"].isna().sum())
    counters["discount_invalid_imputed"] += int(bad_discount.sum())
    for cat, idx in df.loc[bad_discount].groupby("product_category").groups.items():
        med = medians["discount_percent"].get(cat, medians["discount_percent"]["__overall__"])
        df.loc[idx, "discount_percent"] = med if med is not None else 0.0

    # A zero product price is not in scope for the negative-price drop rule; flag and repair.
    zero_price = df["product_price"].eq(0) | df["product_price"].isna()
    counters["zero_or_missing_product_price_imputed"] += int(zero_price.sum())
    for cat, idx in df.loc[zero_price].groupby("product_category").groups.items():
        med = medians["product_price"].get(cat, medians["product_price"]["__overall__"])
        df.loc[idx, "product_price"] = med if med is not None else 0.0

    expected_final = df["product_price"] * (1 - df["discount_percent"] / 100.0)
    mismatch = df["final_price"].notna() & (df["final_price"] - expected_final).abs().gt(0.01)
    counters["final_price_mismatch_recalculated"] += int(mismatch.sum())
    counters["final_price_recalculated"] += len(df)
    df["final_price"] = expected_final

    # Only drop a negative final_price if it remains negative after discount
    # validation and deterministic recalculation.
    irreparable_final = df["final_price"].lt(0)
    counters["negative_final_price_after_recalculation_dropped"] += int(
        irreparable_final.sum()
    )
    df = df.loc[~irreparable_final].copy()

    bad_qty = df["quantity"].isna() | ~df["quantity"].gt(0)
    counters["quantity_invalid_set_to_1"] += int(bad_qty.sum())
    df.loc[bad_qty, "quantity"] = 1

    # Delivery-date nulls are kept: a missing timestamp does not prove non-delivery.
    df["delivery_date_missing_flag"] = df["delivery_date"].isna().astype("int8")
    missing_delivery = int(df["delivery_date_missing_flag"].sum())
    counters["delivery_date_missing_retained"] += missing_delivery
    invalid_delivery = df["delivery_date"].notna() & (df["delivery_date"] < df["transaction_date"])
    df["delivery_date_before_transaction_flag"] = invalid_delivery.astype("int8")
    counters["delivery_before_transaction_cleared"] += int(invalid_delivery.sum())
    df.loc[invalid_delivery, "delivery_date"] = pd.NaT

    # transaction_date is required for time-based analysis.
    missing_txn_date = df["transaction_date"].isna()
    counters["transaction_date_missing_dropped"] += int(missing_txn_date.sum())
    df = df.loc[~missing_txn_date].copy()

    # Preserve the mismatch count, then recompute delivery duration from the dates.
    derived_delivery_days = (
        df["delivery_date"] - df["transaction_date"]
    ).dt.total_seconds() / 86400
    delivery_days_mismatch = (
        df["delivery_days"].notna() & derived_delivery_days.notna() &
        (df["delivery_days"] - derived_delivery_days).abs().gt(0.01)
    )
    counters["delivery_days_mismatch_recalculated"] += int(delivery_days_mismatch.sum())
    df["delivery_days"] = derived_delivery_days

    # Phase 3: return metadata must be absent on non-return transactions.
    counters["return_flag_missing_defaulted_zero"] += int(raw_return_flag.isna().sum())
    df["return_flag"] = _binary_series(raw_return_flag)
    nonreturn = df["return_flag"].eq(0)
    reason_conflict = nonreturn & df["return_reason"].notna()
    date_conflict = nonreturn & df["return_date"].notna()
    df["return_reason_without_return_flag"] = reason_conflict.astype("int8")
    df["return_date_without_return_flag"] = date_conflict.astype("int8")
    counters["return_reason_removed_from_nonreturn"] += int(reason_conflict.sum())
    counters["return_date_removed_from_nonreturn"] += int(date_conflict.sum())
    df.loc[reason_conflict, "return_reason"] = pd.NA
    df.loc[date_conflict, "return_date"] = pd.NaT

    invalid_return_date = df["return_date"].notna() & (df["return_date"] < df["transaction_date"])
    df["return_date_invalid_flag"] = invalid_return_date.astype("int8")
    counters["return_before_transaction_cleared"] += int(invalid_return_date.sum())
    df.loc[invalid_return_date, "return_date"] = pd.NaT
    missing_reason_return = df["return_flag"].eq(1) & df["return_reason"].isna()
    counters["return_reason_missing_on_return"] += int(missing_reason_return.sum())
    df.loc[missing_reason_return, "return_reason"] = "Unknown"

    # Ratings: use category + relevant state median when >=30 source observations;
    # otherwise fall back to category median, then the overall median.
    for col, state_col in [("seller_rating", "seller_state"),
                           ("customer_rating", "buyer_state")]:
        invalid = df[col].notna() & ~df[col].between(1, 5)
        counters[f"{col}_out_of_range_replaced"] += int(invalid.sum())
        df.loc[invalid, col] = np.nan
        missing = df[col].isna()
        counters[f"{col}_missing_imputed"] += int(missing.sum())
        for (category, state), idx in df.loc[missing].groupby(
                ["product_category", state_col]).groups.items():
            key = f"{category}||{state}"
            count = medians["rating_category_state_counts"].get(col, {}).get(key, 0)
            state_value = medians["rating_category_state_medians"].get(col, {}).get(key)
            category_value = medians[col].get(category, medians[col]["__overall__"])
            value = state_value if count >= 30 and state_value is not None else category_value
            df.loc[idx, col] = value if value is not None else medians[col]["__overall__"]

    # GST source zeros / negatives are flagged before applying dataset-inferred rates.
    counters["gst_zero_source_rows_recalculated"] += int(df["gst_zero_source_flag"].sum())
    counters["gst_negative_source_rows_recalculated"] += int(df["gst_negative_source_flag"].sum())
    rates = df["product_category"].map(GST_RATE_BY_CATEGORY).fillna(0.18)
    df["gst_amount"] = df["final_price"] * df["quantity"] * rates
    counters["gst_recalculated"] += len(df)

    # Negative shipping may be an adjustment/refund, but no linkage field exists.
    # Retain an audit flag and repair it for fulfilment-cost analysis.
    bad_ship = df["shipping_cost"].isna() | (df["shipping_cost"] < 0) | (df["shipping_cost"] > 500)
    counters["shipping_cost_negative_imputed"] += int(df["shipping_cost"].lt(0).sum())
    counters["shipping_cost_missing_or_over_500_imputed"] += int(
        (df["shipping_cost"].isna() | df["shipping_cost"].gt(500)).sum())
    for cat, idx in df.loc[bad_ship].groupby("product_category").groups.items():
        value = medians["shipping_cost"].get(cat, medians["shipping_cost"]["__overall__"])
        df.loc[idx, "shipping_cost"] = value if value is not None else medians["shipping_cost"]["__overall__"]

    negative_refund = df["refund_amount"] < 0
    counters["negative_refund_cleared"] += int(negative_refund.sum())
    df.loc[negative_refund, "refund_amount"] = np.nan
    refund_missing_return = (df["return_flag"] == 1) & df["refund_amount"].isna()
    counters["refund_amount_missing_or_invalid_imputed"] += int(refund_missing_return.sum())
    df.loc[refund_missing_return, "refund_amount"] = (
        df.loc[refund_missing_return, "final_price"] * df.loc[refund_missing_return, "quantity"]
    )
    df.loc[df["return_flag"] == 0, "refund_amount"] = np.nan

    counters["has_reviews_missing_defaulted_zero"] += int(raw_has_reviews.isna().sum())
    df["has_reviews"] = _binary_series(raw_has_reviews)
    df["session_duration_min"] = df["session_duration_min"].where(
        df["session_duration_min"].ge(0)
    )

    # Analytical fields and explicit quality flags are retained for audit / review.
    df["order_value"] = df["final_price"] * df["quantity"]
    df["revenue_incl_gst"] = df["order_value"] + df["gst_amount"]
    df["return_lead_days"] = (
        df["return_date"] - df["transaction_date"]
    ).dt.total_seconds() / 86400
    df["cross_state_order"] = (df["buyer_state"] != df["seller_state"]).astype("int8")
    df["delivery_within_7d_proxy"] = np.where(
        df["delivery_days"].notna(), (df["delivery_days"] <= 7).astype("int8"), np.nan
    )
    return df

def run_cleaning(input_path: str, output_path: str, profile_path: str, chunksize: int = 100_000):
    src = Path(input_path)
    out = Path(output_path)
    prof = Path(profile_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prof.parent.mkdir(parents=True, exist_ok=True)

    refs = collect_reference_values(src, chunksize)
    medians = {
        **refs["category_medians"],
        "rating_category_state_medians": refs["rating_category_state_medians"],
        "rating_category_state_counts": refs["rating_category_state_counts"],
    }
    counters = Counter()
    seen = set()
    raw_duplicates = 0
    rows_written = 0

    # Ensure a clean rerun never appends to a previous artifact.
    if out.exists():
        out.unlink()
    first = True
    for chunk in pd.read_csv(src, chunksize=chunksize, low_memory=False):
        ids = _strip_text(chunk["transaction_id"])
        keep_mask = np.ones(len(chunk), dtype=bool)
        for i, value in enumerate(ids.tolist()):
            if pd.isna(value):
                continue
            if value in seen:
                keep_mask[i] = False
                raw_duplicates += 1
            else:
                seen.add(value)
        counters["duplicate_transactions_removed"] = raw_duplicates
        chunk = chunk.loc[keep_mask].copy()
        cleaned = clean_chunk(chunk, medians, counters)
        cleaned.to_csv(
            out, mode="w" if first else "a", header=first,
            index=False, date_format="%Y-%m-%d"
        )
        first = False
        rows_written += len(cleaned)
        print(f"Processed {rows_written:,} cleaned rows", flush=True)

    actions = dict(counters)
    raw_rows = int(refs["row_count_raw"])
    decisions = [
        ("Phase 1", "transaction_id", "Duplicate transaction IDs",
         raw_duplicates, "Remove duplicate rows; retain the first occurrence for each non-null transaction_id.",
         "The transaction identifier is the dataset's transaction-level key."),
        ("Phase 1", "delivery_date", "Missing delivery timestamps",
         actions.get("delivery_date_missing_retained", 0),
         "Retain as missing and add delivery_date_missing_flag=1; do not label as undelivered.",
         "A missing timestamp alone cannot distinguish an undelivered order from a missing source-system event."),
        ("Phase 1", "seller_rating / customer_rating", "Missing or out-of-range ratings",
         actions.get("seller_rating_missing_imputed", 0) + actions.get("customer_rating_missing_imputed", 0) +
         actions.get("seller_rating_out_of_range_replaced", 0) + actions.get("customer_rating_out_of_range_replaced", 0),
         "Impute from category + seller_state for seller_rating, or category + buyer_state for customer_rating when group n>=30; otherwise use category median, then global median.",
         "The two-stage median hierarchy preserves local variation while avoiding unstable small-group medians."),
        ("Phase 1", "payment_mode", "Missing payment mode",
         actions.get("payment_mode_missing_labeled_unknown", 0),
         "Keep the row and label missing values Unknown; do not mode-impute.",
         "Mode imputation would manufacture a payment choice and distort payment-share analysis."),
        ("Phase 2", "date columns", "Mixed date formats",
         raw_rows,
         "Parse transaction_date, delivery_date, and return_date to datetime; support ISO and day-first mixed formats.",
         "A common datetime representation is required for chronology and duration calculations."),
        ("Phase 2", "categorical columns", "Whitespace and inconsistent category casing",
         actions.get("rows_with_string_values_normalized", 0),
         "Trim whitespace on every string column; standardize business labels to Title Case and states to canonical names.",
         "Consistent labels prevent duplicate groups caused by case, spacing, or state abbreviations."),
        ("Phase 2", "return_flag / has_reviews / loyalty_member", "Boolean representation and missing boolean labels",
         actions.get("return_flag_missing_defaulted_zero", 0) + actions.get("has_reviews_missing_defaulted_zero", 0) +
         actions.get("loyalty_member_missing_labeled_unknown", 0),
         "Normalize return_flag and has_reviews to int8 0/1; default missing flags to 0; normalize loyalty_member to Yes/No/Unknown.",
         "Downstream logic requires explicit boolean labels; missing loyalty membership remains Unknown rather than being inferred."),
        ("Phase 3", "delivery_date", "Delivery timestamp earlier than transaction",
         actions.get("delivery_before_transaction_cleared", 0),
         "Set delivery_date to missing; retain the transaction and persist delivery_date_before_transaction_flag.",
         "An impossible chronology is invalid evidence, but deleting the entire transaction would discard otherwise usable facts."),
        ("Phase 3", "final_price", "Price / discount formula mismatch",
         actions.get("final_price_mismatch_recalculated", 0),
         "Recalculate final_price as product_price × (1 - discount_percent / 100) after discount validation.",
         "The documented price formula is deterministic and consistent with the discount field."),
        ("Phase 3", "discount_percent", "Negative, missing, or greater-than-100 discount",
         actions.get("discount_invalid_imputed", 0),
         "Flag negative and >100 values; replace invalid values with the valid category median.",
         "The source has no surcharge field; negative discounts are treated as invalid discounts, not assumed to be surcharges."),
        ("Phase 3", "return_reason", "Return reason present when return_flag=0",
         actions.get("return_reason_removed_from_nonreturn", 0),
         "Clear return_reason and persist return_reason_without_return_flag.",
         "Return metadata must not describe a transaction that is not marked as returned."),
        ("Phase 3", "return_date", "Return date present when return_flag=0",
         actions.get("return_date_removed_from_nonreturn", 0),
         "Clear return_date and persist return_date_without_return_flag.",
         "Return metadata must not describe a transaction that is not marked as returned."),
        ("Phase 3", "return_date", "Return date earlier than transaction date",
         actions.get("return_before_transaction_cleared", 0),
         "Clear the invalid return_date and retain return_date_invalid_flag=1; keep the transaction.",
         "A return cannot precede the transaction; clearing the timestamp prevents invalid return-lead calculations without discarding the transaction."),
        ("Phase 3", "refund_amount", "Negative source refund amount",
         actions.get("negative_refund_cleared", 0),
         "Preserve the original amount in refund_amount_source_value, clear the negative analytical value, and classify it as invalid for refund aggregation.",
         "A negative refund is not a valid positive refund amount; retaining the source value preserves the evidence for audit."),
        ("Phase 3", "refund_amount", "Missing or invalid refund amount on returned transaction",
         actions.get("refund_amount_missing_or_invalid_imputed", 0),
         "For return_flag=1 only, replace a missing/negative refund amount with final_price × quantity; keep non-return refund_amount missing.",
         "The source describes refunds as return-linked sale amounts. This is an explicit full-refund assumption, not a verified settlement amount; the original source value remains available for review."),
        ("Phase 3", "delivery_days", "Stored duration inconsistent with dates",
         actions.get("delivery_days_mismatch_recalculated", 0),
         "Recalculate delivery_days from delivery_date minus transaction_date; retain null when delivery date is missing.",
         "The date difference is the reproducible source of truth for elapsed delivery duration."),
        ("Phase 4", "shipping_cost", "Negative shipping amount",
         actions.get("shipping_cost_negative_imputed", 0),
         "Persist shipping_cost_negative_flag and replace the value with its category median for fulfilment-cost analysis.",
         "A negative amount could represent a refund/adjustment, but no linked adjustment identifier or reason is present; preserve the signal and avoid treating it as a valid negative fulfilment cost."),
        ("Phase 3", "final_price", "Negative source final_price before discount reconciliation",
         actions.get("negative_final_price_source_repaired", 0),
         "Retain the row, record final_price_negative_source_flag, repair invalid discounts, and recalculate final_price. Drop only if the recalculated value remains negative.",
         "final_price is derived from product_price and discount_percent; a negative source value caused by an invalid discount is a repairable formula consequence, not independent evidence that the product price is invalid."),
        ("Phase 4", "product_price", "Negative product_price",
         actions.get("negative_product_price_rows_dropped", 0),
         "Drop rows with negative product_price; count them in the cleaning profile.",
         "A negative product base price cannot represent a valid sale price under this dataset's business definition."),
        ("Phase 4", "session_duration_min", "Session duration greater than 300 minutes (5 hours)",
         actions.get("session_over_300_flagged_not_dropped", 0),
         "Retain the transaction and set session_over_300_flag=1; also retain the separate >600-minute flag.",
         "A long session is a review indicator, not proof of automation or fraud."),
        ("Phase 4", "product_price", "Product price greater than ₹50,000",
         actions.get("product_price_over_50k_flagged_review", 0),
         "Retain the transaction and persist product_price_over_50k_flag for manual price plausibility review.",
         "₹50,000 is the business-question review threshold, not an automatic deletion threshold."),
        ("Phase 4", "session_duration_min", "Session duration greater than 600 minutes",
         actions.get("session_over_600_flagged_not_dropped", 0),
         "Retain the transaction and set session_over_600_flag=1 for the stricter 10-hour review threshold.",
         "A long session is an anomaly indicator, not proof of automation or fraud."),
        ("Phase 4", "gst_amount", "Zero or negative GST in source",
         actions.get("gst_zero_source_rows_recalculated", 0) + actions.get("gst_negative_source_rows_recalculated", 0),
         "Export category-level raw zero-GST counts; persist source flags; recalculate GST using the dataset-inferred category rates.",
         "The category rates are inferred from this dataset and are not validated against an external statutory tax schedule."),
        ("Phase 4", "product_price", "Product price greater than ₹500,000",
         actions.get("product_price_over_500k_flagged", 0),
         "Persist product_price_over_500k_flag; retain Furniture values as category-plausible, treat Clothing values as high-risk mismatches, and flag all categories for SKU-level review without automatic deletion.",
         "Price plausibility depends on category and product identity; the threshold is a review trigger, not a universal invalidity rule."),
    ]

    decision_rows = []
    for stage, field, issue, affected, action, rationale in decisions:
        decision_rows.append({
            "stage": stage,
            "field": field,
            "issue": issue,
            "original_row_count": raw_rows,
            "affected_rows": int(affected),
            "action": action,
            "rationale": rationale,
            "resulting_cleaned_row_count": int(rows_written),
        })
    decision_log_path = prof.parent / "cleaning_decision_log.csv"
    pd.DataFrame(decision_rows).to_csv(decision_log_path, index=False)

    category_quality_path = prof.parent / "raw_category_quality.csv"
    pd.DataFrame(refs["raw_category_quality"]).to_csv(category_quality_path, index=False)

    profile = {
        **refs,
        "duplicate_transaction_ids_removed": int(raw_duplicates),
        "unique_transaction_ids_seen": int(len(seen)),
        "rows_written_cleaned": int(rows_written),
        "rows_dropped_negative_price": int(
            actions.get("negative_product_price_rows_dropped", 0) +
            actions.get("negative_final_price_after_recalculation_dropped", 0)
        ),
        "negative_final_price_source_rows_repaired": int(
            actions.get("negative_final_price_source_repaired", 0)
        ),
        "cleaning_actions": actions,
        "decision_log_path": str(decision_log_path.relative_to(prof.parent.parent)),
        "raw_category_quality_path": str(category_quality_path.relative_to(prof.parent.parent)),
        "rating_imputation_policy": {
            "seller_rating": "product_category + seller_state median when n>=30; otherwise product_category median; then overall median",
            "customer_rating": "product_category + buyer_state median when n>=30; otherwise product_category median; then overall median",
            "minimum_category_state_group_size": 30,
        },
        "gst_rate_by_category": GST_RATE_BY_CATEGORY,
        "derived_fields": {
            "order_value": "final_price * quantity (merchandise value after discount)",
            "revenue_incl_gst": "order_value + gst_amount; excludes shipping to keep tax and fulfilment separate",
            "return_lead_days": "return_date - transaction_date in days",
            "cross_state_order": "1 when buyer_state differs from seller_state",
            "delivery_within_7d_proxy": "1 when delivery_days <= 7; illustrative proxy, not a contractual SLA",
            "delivery_date_missing_flag": "1 when delivery_date is absent; does not prove the order is undelivered",
            "delivery_date_before_transaction_flag": "1 when the source delivery date precedes transaction_date; invalid date is cleared",
            "return_reason_without_return_flag": "1 when return_reason was populated but return_flag was 0; reason cleared",
            "return_date_without_return_flag": "1 when return_date was populated but return_flag was 0; date cleared",
            "shipping_cost_source_value": "Original numeric shipping_cost captured before any imputation; use to review source negatives, zeros, and >₹500 values",
            "gst_amount_source_value": "Original numeric gst_amount captured before GST recalculation",
            "refund_amount_source_value": "Original numeric refund_amount captured before any return/refund reconciliation",
            "shipping_cost_negative_flag": "1 when shipping_cost_source_value was negative; repaired shipping_cost uses category median",
            "discount_negative_flag": "1 when the source discount_percent was negative; repaired value uses category median",
            "discount_over_100_flag": "1 when source discount_percent exceeded 100%; repaired value uses category median",
            "session_over_300_flag": "1 when source session_duration_min exceeded 300; retained for 5-hour review",
            "session_over_600_flag": "1 when source session_duration_min exceeded 600; retained for 10-hour review",
            "gst_zero_source_flag": "1 when source GST was zero before recalculation",
            "gst_negative_source_flag": "1 when source GST was negative before recalculation",
            "product_price_over_50k_flag": "1 when source product_price exceeded ₹50,000; retained for category/SKU review",
            "product_price_over_500k_flag": "1 when source product_price exceeded ₹500,000; retained for category/SKU review",
        },
        "cleaning_policy_notes": [
            "transaction_id is the deduplication key; first occurrence retained. Null transaction IDs are not treated as equal keys.",
            "Missing delivery_date is retained and flagged; it is not automatically classified as undelivered.",
            "Missing payment_mode is labeled Unknown rather than mode-imputed.",
            "Rating imputation uses category + relevant state when at least 30 valid observations exist; otherwise category median, then global median.",
            "Negative discounts are treated as invalid percentages, not assumed surcharges; the source has no surcharge semantic field.",
            "Original shipping_cost, GST and refund_amount values are retained in separate *_source_value audit columns before any repair/recalculation.",
            "Negative refund_amount values are cleared from the analytical field but retained in refund_amount_source_value; if the transaction is marked returned, final_price × quantity is used as an explicitly assumed full-refund fallback when the amount is missing or invalid.",
            "Negative return-date chronology is cleared and flagged; the original transaction is retained.",
            "Negative shipping values may be refunds or adjustments, but no linkage field proves that interpretation; use the preserved amount and return overlap for investigation, not definitive classification.",
            "Prices above ₹50,000 and sessions above 300 minutes are review thresholds; values are retained rather than deleted.",
            "Negative product_price rows are dropped. Negative source final_price values are not dropped before discount repair; final_price is recomputed and only a negative recalculated result is dropped. Extreme positive prices are retained and flagged for category/SKU validation.",
            "GST category rates are inferred from valid rows in the supplied raw dataset, not sourced from an external tax-law schedule.",
            "Sessions above 600 minutes are flagged for review, not classified as confirmed bot activity.",
            "No promised_delivery_date or SLA field exists; <=7-day delivery is shown only as a proxy, not contractual on-time delivery.",
        ],
        "decision_log": decision_rows,
    }
    with prof.open("w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, default=_jsonable)

    return profile

def main():
    ap = argparse.ArgumentParser(description="Clean the e-commerce capstone dataset")
    ap.add_argument("--input", default="data/raw/ecommerce-transactions-raw.csv")
    ap.add_argument("--output", default="data/processed/ecommerce-transactions-cleaned.csv")
    ap.add_argument("--profile", default="data/processed/cleaning_profile.json")
    ap.add_argument("--chunksize", type=int, default=100_000)
    args = ap.parse_args()
    profile = run_cleaning(args.input, args.output, args.profile, args.chunksize)
    print(json.dumps({k: profile[k] for k in ["row_count_raw", "duplicate_transaction_ids_removed", "rows_written_cleaned"]}, indent=2))

if __name__ == "__main__": main()

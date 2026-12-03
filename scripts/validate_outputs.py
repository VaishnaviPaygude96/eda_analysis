#!/usr/bin/env python3
"""Validate cleaned data and export reproducible before/after quality comparisons."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from .date_utils import parse_mixed_date
except ImportError:  # Direct execution: python scripts/validate_outputs.py
    from date_utils import parse_mixed_date

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
raw_profile_path = PROCESSED / "cleaning_profile.json"
clean_path = PROCESSED / "ecommerce-transactions-cleaned.csv"

if not raw_profile_path.exists():
    raise FileNotFoundError(
        f"{raw_profile_path} not found. Run scripts/data_cleaning.py first."
    )
if not clean_path.exists():
    raise FileNotFoundError(
        f"{clean_path} not found. Run scripts/data_cleaning.py first."
    )

raw_profile = json.loads(raw_profile_path.read_text(encoding="utf-8"))
raw_null_counts = raw_profile["raw_null_counts"]
raw_rows = int(raw_profile["row_count_raw"])

nulls = Counter()
category_counts = Counter()
payments = Counter()
loyalty = Counter()
flag_counts = Counter()
unique_ids = set()

rows = 0
returns = 0
negative_product_price = 0
negative_final_price = 0
negative_gst = 0
negative_shipping = 0
negative_refund_after = 0
negative_refund_source_preserved = 0
missing_refund_on_return_after = 0
zero_gst = 0
zero_gst_on_positive_taxable_base = 0
delivery_before_transaction = 0
return_before_transaction = 0
return_reason_on_nonreturn = 0
return_date_on_nonreturn = 0
rating_out_of_range = 0
date_parse_failures = Counter()
binary_invalid_values = Counter()
untrimmed_string_values = 0
uncased_categorical_values = Counter()
missing_payment_mode_after = 0
missing_loyalty_after = 0
delivery_flag_inconsistencies = 0
delivery_days_null_mismatches = 0
quality_flag_mismatches = Counter()
discount_min = float("inf")
discount_max = float("-inf")
discount_negative_after = 0
discount_over_100_after = 0
max_price_formula_diff = 0.0
max_delivery_days_diff = 0.0
product_price_over_50k_by_category = Counter()
product_price_over_500k_by_category = Counter()

headers = pd.read_csv(clean_path, nrows=0).columns.tolist()
required_original = {
    "transaction_id", "user_id", "product_id", "product_category", "sub_category",
    "product_price", "discount_percent", "final_price", "quantity", "transaction_date",
    "payment_mode", "order_status", "delivery_date", "delivery_days", "return_flag",
    "return_reason", "return_date", "seller_rating", "customer_rating", "buyer_state",
    "seller_state", "customer_segment", "gst_amount", "shipping_cost", "refund_amount",
    "device_type", "browser_type", "session_duration_min", "has_reviews", "loyalty_member",
}
required_flags = {
    "delivery_date_missing_flag", "delivery_date_before_transaction_flag",
    "final_price_negative_source_flag",
    "return_reason_without_return_flag", "return_date_without_return_flag",
    "return_date_invalid_flag", "shipping_cost_negative_flag", "refund_amount_negative_source_flag",
    "discount_negative_flag", "discount_over_100_flag",
    "session_over_600_flag", "gst_zero_source_flag", "gst_negative_source_flag",
    "product_price_over_50k_flag", "product_price_over_500k_flag",
    "session_over_300_flag",
}
required_source_audit_columns = {
    "shipping_cost_source_value", "gst_amount_source_value", "refund_amount_source_value"
}

for chunk in pd.read_csv(clean_path, chunksize=100_000, low_memory=False):
    rows += len(chunk)
    nulls.update(chunk.isna().sum().to_dict())
    returns += int(pd.to_numeric(chunk["return_flag"], errors="coerce").fillna(0).sum())
    unique_ids.update(chunk["transaction_id"].dropna().astype(str).tolist())

    discount = pd.to_numeric(chunk["discount_percent"], errors="coerce")
    price = pd.to_numeric(chunk["product_price"], errors="coerce")
    final_price = pd.to_numeric(chunk["final_price"], errors="coerce")
    qty = pd.to_numeric(chunk["quantity"], errors="coerce")
    gst = pd.to_numeric(chunk["gst_amount"], errors="coerce")
    ship = pd.to_numeric(chunk["shipping_cost"], errors="coerce")

    discount_min = min(discount_min, float(discount.min()))
    discount_max = max(discount_max, float(discount.max()))
    discount_negative_after += int(discount.lt(0).sum())
    discount_over_100_after += int(discount.gt(100).sum())
    negative_product_price += int(price.lt(0).sum())
    negative_final_price += int(final_price.lt(0).sum())
    negative_gst += int(gst.lt(0).sum())
    negative_shipping += int(ship.lt(0).sum())
    refund_values = pd.to_numeric(chunk["refund_amount"], errors="coerce")
    refund_source_values = pd.to_numeric(chunk["refund_amount_source_value"], errors="coerce")
    returned_mask = pd.to_numeric(chunk["return_flag"], errors="coerce").eq(1)
    negative_refund_after += int(refund_values.lt(0).sum())
    negative_refund_source_preserved += int(refund_source_values.lt(0).sum())
    missing_refund_on_return_after += int((returned_mask & refund_values.isna()).sum())
    zero_gst += int(gst.eq(0).sum())
    zero_gst_on_positive_taxable_base += int((gst.eq(0) & (final_price * qty).gt(0)).sum())

    expected_final = price * (1 - discount / 100)
    price_diff = (final_price - expected_final).abs()
    if price_diff.notna().any():
        max_price_formula_diff = max(max_price_formula_diff, float(price_diff.max()))

    txn_date = parse_mixed_date(chunk["transaction_date"])
    delivery_date = parse_mixed_date(chunk["delivery_date"])
    return_date_parsed = parse_mixed_date(chunk["return_date"])
    bad_delivery = delivery_date.lt(txn_date)
    bad_return_date = return_date_parsed.lt(txn_date)
    delivery_before_transaction += int(bad_delivery.sum())
    return_before_transaction += int(bad_return_date.sum())
    calculated_delivery_days = (delivery_date - txn_date).dt.total_seconds() / 86400
    stored_delivery_days = pd.to_numeric(chunk["delivery_days"], errors="coerce")
    delivery_diff = (stored_delivery_days - calculated_delivery_days).abs()
    if delivery_diff.notna().any():
        max_delivery_days_diff = max(max_delivery_days_diff, float(delivery_diff.max()))

    # Phase 2 type/format validation: all non-empty date strings must parse.
    for date_col in ["transaction_date", "delivery_date", "return_date"]:
        date_text = chunk[date_col].astype("string").str.strip()
        nonempty_date = date_text.notna() & date_text.ne("")
        parsed_date = parse_mixed_date(chunk[date_col])
        date_parse_failures[date_col] += int((nonempty_date & parsed_date.isna()).sum())

    # Boolean fields must contain only 0/1 after cleaning.
    for boolean_col in ["return_flag", "has_reviews"]:
        values = pd.to_numeric(chunk[boolean_col], errors="coerce")
        binary_invalid_values[boolean_col] += int((~values.isin([0, 1])).sum())

    loyalty_values = chunk["loyalty_member"].astype("string")
    binary_invalid_values["loyalty_member"] += int(
        (~loyalty_values.isin(["Yes", "No", "Unknown"])).sum()
    )

    # Check string trimming and categorical title-case normalization.
    for string_col in chunk.select_dtypes(include=["object", "string"]).columns:
        values = chunk[string_col].astype("string")
        trimmed = values.str.strip()
        untrimmed_string_values += int(
            (values.notna() & values.ne(trimmed)).sum()
        )

    categorical_cols = [
        "product_category", "sub_category", "payment_mode", "order_status",
        "return_reason", "customer_segment", "device_type", "browser_type",
        "buyer_state", "seller_state",
    ]
    for categorical_col in categorical_cols:
        values = chunk[categorical_col].dropna().astype("string")
        uncased_categorical_values[categorical_col] += int(
            values.ne(values.str.title()).sum()
        )

    missing_payment_mode_after += int(chunk["payment_mode"].isna().sum())
    missing_loyalty_after += int(chunk["loyalty_member"].isna().sum())

    missing_delivery_flag = pd.to_numeric(
        chunk["delivery_date_missing_flag"], errors="coerce"
    ).fillna(-1)
    invalid_delivery_flag = pd.to_numeric(
        chunk["delivery_date_before_transaction_flag"], errors="coerce"
    ).fillna(-1)
    delivery_date_missing = chunk["delivery_date"].isna()
    delivery_flag_inconsistencies += int(
        (delivery_date_missing & ~missing_delivery_flag.eq(1) &
         ~invalid_delivery_flag.eq(1)).sum()
    )
    delivery_days_values = pd.to_numeric(chunk["delivery_days"], errors="coerce")
    delivery_days_null_mismatches += int(
        (delivery_date_missing != delivery_days_values.isna()).sum()
    )

    return_flag = pd.to_numeric(chunk["return_flag"], errors="coerce").fillna(0).eq(1)
    return_reason_on_nonreturn += int((~return_flag & chunk["return_reason"].notna()).sum())
    return_date_on_nonreturn += int((~return_flag & chunk["return_date"].notna()).sum())

    seller_rating = pd.to_numeric(chunk["seller_rating"], errors="coerce")
    customer_rating = pd.to_numeric(chunk["customer_rating"], errors="coerce")
    rating_out_of_range += int((~seller_rating.between(1, 5)).sum())
    rating_out_of_range += int((~customer_rating.between(1, 5)).sum())

    categories = chunk["product_category"].fillna("Unknown").astype(str)
    category_counts.update(categories.value_counts().to_dict())
    payments.update(chunk["payment_mode"].fillna("Unknown").astype(str).value_counts().to_dict())
    loyalty.update(chunk["loyalty_member"].fillna("Unknown").astype(str).value_counts().to_dict())
    product_price_over_50k_by_category.update(
        categories.loc[price.gt(50_000)].value_counts().to_dict()
    )
    product_price_over_500k_by_category.update(
        categories.loc[price.gt(500_000)].value_counts().to_dict()
    )

    for flag in required_flags.intersection(chunk.columns):
        flag_values = pd.to_numeric(chunk[flag], errors="coerce").fillna(-1)
        flag_counts[flag] += int(flag_values.eq(1).sum())
        if not flag_values.isin([0, 1]).all():
            quality_flag_mismatches[f"{flag}_not_binary"] += int(
                (~flag_values.isin([0, 1])).sum()
            )

    # Source-value audit columns must preserve the values behind their flags.
    source_shipping = pd.to_numeric(chunk["shipping_cost_source_value"], errors="coerce")
    source_gst = pd.to_numeric(chunk["gst_amount_source_value"], errors="coerce")
    source_ship_flag = pd.to_numeric(chunk["shipping_cost_negative_flag"], errors="coerce").fillna(-1)
    source_gst_zero_flag = pd.to_numeric(chunk["gst_zero_source_flag"], errors="coerce").fillna(-1)
    source_gst_negative_flag = pd.to_numeric(chunk["gst_negative_source_flag"], errors="coerce").fillna(-1)
    source_refund_negative_flag = pd.to_numeric(
        chunk["refund_amount_negative_source_flag"], errors="coerce"
    ).fillna(-1)
    quality_flag_mismatches["shipping_source_value_flag_mismatch"] += int(
        source_ship_flag.ne(source_shipping.lt(0).astype("int8")).sum()
    )
    quality_flag_mismatches["gst_source_zero_flag_mismatch"] += int(
        source_gst_zero_flag.ne(source_gst.eq(0).astype("int8")).sum()
    )
    quality_flag_mismatches["gst_source_negative_flag_mismatch"] += int(
        source_gst_negative_flag.ne(source_gst.lt(0).astype("int8")).sum()
    )
    quality_flag_mismatches["refund_source_negative_flag_mismatch"] += int(
        source_refund_negative_flag.ne(refund_source_values.lt(0).astype("int8")).sum()
    )

    # Quality flags must agree with the cleaned values / recorded cleaning actions.
    session_values = pd.to_numeric(chunk["session_duration_min"], errors="coerce")
    session_300_flag = pd.to_numeric(chunk["session_over_300_flag"], errors="coerce").fillna(-1)
    quality_flag_mismatches["session_over_300_flag_mismatch"] += int(
        session_300_flag.ne(session_values.gt(300).astype("int8")).sum()
    )
    session_flag_values = pd.to_numeric(chunk["session_over_600_flag"], errors="coerce").fillna(-1)
    quality_flag_mismatches["session_over_600_flag_mismatch"] += int(
        session_flag_values.ne(session_values.gt(600).astype("int8")).sum()
    )
    price_50k_flag = pd.to_numeric(chunk["product_price_over_50k_flag"], errors="coerce").fillna(-1)
    quality_flag_mismatches["product_price_over_50k_flag_mismatch"] += int(
        price_50k_flag.ne(price.gt(50_000).astype("int8")).sum()
    )
    price_flag_values = pd.to_numeric(chunk["product_price_over_500k_flag"], errors="coerce").fillna(-1)
    quality_flag_mismatches["product_price_over_500k_flag_mismatch"] += int(
        price_flag_values.ne(price.gt(500_000).astype("int8")).sum()
    )

# Missingness comparison is restricted to the original source fields.
comparison_rows = []
for col, before in raw_null_counts.items():
    after = int(nulls.get(col, 0))
    comparison_rows.append({
        "column": col,
        "missing_before": int(before),
        "missing_before_pct": float(before / raw_rows * 100) if raw_rows else 0.0,
        "missing_after": after,
        "missing_after_pct": float(after / rows * 100) if rows else 0.0,
        "missing_change_rows": after - int(before),
    })
pd.DataFrame(comparison_rows).sort_values(
    "missing_before", ascending=False
).to_csv(PROCESSED / "data_quality_before_after.csv", index=False)

# Compare source anomaly counts with cleaning actions, retained flags, and final violations.
raw_anomalies = raw_profile.get("raw_anomalies", {})
actions = raw_profile.get("cleaning_actions", {})
post_violations = {
    "Negative product price": negative_product_price,
    "Negative source final price": negative_final_price,
    "Negative discount": discount_negative_after,
    "Discount above 100%": discount_over_100_after,
    "Negative shipping cost": negative_shipping,
    "Zero source GST": zero_gst_on_positive_taxable_base,
    "Negative source GST": negative_gst,
    "Delivery before transaction": delivery_before_transaction,
    "Return date before transaction": return_before_transaction,
    "Negative refund amount": negative_refund_after,
    "Return reason without return flag": return_reason_on_nonreturn,
    "Return date without return flag": return_date_on_nonreturn,
}
outlier_map = [
    ("Negative product price", "negative_product_price", "negative_product_price_rows_dropped", None),
    ("Negative source final price", "negative_final_price", "negative_final_price_source_repaired", "final_price_negative_source_flag"),
    ("Negative discount", "discount_negative", "discount_negative_imputed", "discount_negative_flag"),
    ("Discount above 100%", "discount_over_100", "discount_over_100_imputed", "discount_over_100_flag"),
    ("Negative shipping cost", "negative_shipping_cost", "shipping_cost_negative_imputed", "shipping_cost_negative_flag"),
    ("Zero source GST", "zero_gst", "gst_zero_source_rows_recalculated", "gst_zero_source_flag"),
    ("Negative source GST", "negative_gst", "gst_negative_source_rows_recalculated", "gst_negative_source_flag"),
    ("Delivery before transaction", "delivery_before_transaction", "delivery_before_transaction_cleared", "delivery_date_before_transaction_flag"),
    ("Return date before transaction", "return_date_before_transaction", "return_before_transaction_cleared", "return_date_invalid_flag"),
    ("Negative refund amount", "negative_refund_amount", "negative_refund_cleared", "refund_amount_negative_source_flag"),
    ("Return reason without return flag", "return_reason_without_return_flag", "return_reason_removed_from_nonreturn", "return_reason_without_return_flag"),
    ("Return date without return flag", "return_date_without_return_flag", "return_date_removed_from_nonreturn", "return_date_without_return_flag"),
    ("Session above 300 minutes", "session_duration_over_300", "session_over_300_flagged_not_dropped", "session_over_300_flag"),
    ("Session above 600 minutes", "session_duration_over_600", "session_over_600_flagged_not_dropped", "session_over_600_flag"),
    ("Product price above ₹50,000", "product_price_over_50k", "product_price_over_50k_flagged_review", "product_price_over_50k_flag"),
    ("Product price above ₹500,000", "product_price_over_500k", "product_price_over_500k_flagged", "product_price_over_500k_flag"),
]
outlier_rows = []
for label, raw_key, action_key, flag in outlier_map:
    raw_count = int(raw_anomalies.get(raw_key, 0))
    action_count = int(actions.get(action_key, 0))
    preserved_flag_count = int(flag_counts.get(flag, 0)) if flag else 0
    outlier_rows.append({
        "quality_issue": label,
        "raw_source_count": raw_count,
        "cleaned_source_flag_count": preserved_flag_count,
        "rows_removed_or_repaired_or_flagged": action_count,
        "post_cleaning_violation_count": post_violations.get(label),
        "interpretation": (
            "Removed from cleaned transactions" if action_key.endswith("_dropped") else
            "Retained and flagged for review" if flag in {
                "session_over_300_flag", "session_over_600_flag",
            "product_price_over_50k_flag", "product_price_over_500k_flag"
            } else "Repaired; source anomaly flag retained"
        ),
    })
pd.DataFrame(outlier_rows).to_csv(
    PROCESSED / "data_quality_outliers_before_after.csv", index=False
)

decision_log = PROCESSED / "cleaning_decision_log.csv"
category_audit = PROCESSED / "raw_category_quality.csv"
decision_log_valid = decision_log.exists() and pd.read_csv(decision_log).shape[0] >= 10
category_audit_valid = category_audit.exists() and pd.read_csv(category_audit).shape[0] > 0
all_required_flags_present = required_flags.issubset(set(headers))

validation = {
    "raw_rows": raw_rows,
    "cleaned_rows": rows,
    "rows_removed_total": raw_rows - rows,
    "unique_transaction_ids": len(unique_ids),
    "column_count": len(headers),
    "original_columns_preserved": required_original.issubset(set(headers)),
    "source_monetary_audit_columns_present": required_source_audit_columns.issubset(set(headers)),
    "required_quality_flags_present": all_required_flags_present,
    "return_count": returns,
    "return_rate": returns / rows if rows else None,
    "discount_min": discount_min,
    "discount_max": discount_max,
    "negative_product_price_rows": negative_product_price,
    "negative_final_price_rows": negative_final_price,
    "negative_gst_rows_after_cleaning": negative_gst,
    "zero_gst_rows_after_cleaning": zero_gst,
    "zero_gst_on_positive_taxable_base_after_cleaning": zero_gst_on_positive_taxable_base,
    "negative_shipping_rows_after_cleaning": negative_shipping,
    "negative_refund_rows_after_cleaning": negative_refund_after,
    "negative_refund_source_rows_preserved": negative_refund_source_preserved,
    "missing_refund_on_return_rows_after_cleaning": missing_refund_on_return_after,
    "delivery_before_transaction_rows": delivery_before_transaction,
    "return_before_transaction_rows": return_before_transaction,
    "return_reason_on_nonreturn_rows": return_reason_on_nonreturn,
    "return_date_on_nonreturn_rows": return_date_on_nonreturn,
    "ratings_out_of_range_rows": rating_out_of_range,
    "date_parse_failures": dict(date_parse_failures),
    "invalid_boolean_or_loyalty_values": dict(binary_invalid_values),
    "untrimmed_string_values": untrimmed_string_values,
    "uncased_categorical_values": dict(uncased_categorical_values),
    "missing_payment_mode_after_cleaning": missing_payment_mode_after,
    "missing_loyalty_member_after_cleaning": missing_loyalty_after,
    "delivery_flag_inconsistencies": delivery_flag_inconsistencies,
    "delivery_days_null_mismatches": delivery_days_null_mismatches,
    "quality_flag_mismatches": dict(quality_flag_mismatches),
    "max_abs_final_price_formula_difference": max_price_formula_diff,
    "max_abs_delivery_days_difference": max_delivery_days_diff,
    "missing_values_after_cleaning": {
        k: int(v) for k, v in nulls.items() if v
    },
    "quality_flag_counts": dict(flag_counts),
    "category_counts": dict(category_counts),
    "payment_mode_counts": dict(payments),
    "loyalty_counts": dict(loyalty),
    "product_price_over_50k_by_category": dict(product_price_over_50k_by_category),
    "product_price_over_500k_by_category": dict(product_price_over_500k_by_category),
    "decision_log_generated": decision_log_valid,
    "raw_category_quality_generated": category_audit_valid,
    "checks_passed": {
        "transaction_ids_unique": len(unique_ids) == rows,
        "original_30_columns_preserved": required_original.issubset(set(headers)),
        "source_monetary_audit_columns_present": required_source_audit_columns.issubset(set(headers)),
        "required_quality_flags_present": all_required_flags_present,
        "discounts_in_valid_range": discount_min >= 0 and discount_max <= 100,
        "no_negative_product_price": negative_product_price == 0,
        "no_negative_final_price": negative_final_price == 0,
        "no_negative_gst": negative_gst == 0,
        "no_zero_gst_on_positive_taxable_base": zero_gst_on_positive_taxable_base == 0,
        "no_negative_shipping_after_repair": negative_shipping == 0,
        "no_negative_refund_after_cleaning": negative_refund_after == 0,
        "negative_refund_source_values_preserved": negative_refund_source_preserved
            == int(actions.get("negative_refund_cleared", 0)),
        "all_returned_rows_have_refund_amount": missing_refund_on_return_after == 0,
        "no_delivery_before_transaction": delivery_before_transaction == 0,
        "no_return_date_before_transaction": return_before_transaction == 0,
        "return_reason_absent_on_nonreturns": return_reason_on_nonreturn == 0,
        "return_date_absent_on_nonreturns": return_date_on_nonreturn == 0,
        "ratings_within_1_to_5": rating_out_of_range == 0,
        "all_nonempty_dates_parse": all(v == 0 for v in date_parse_failures.values()),
        "boolean_fields_are_0_1_and_loyalty_yes_no_unknown": all(v == 0 for v in binary_invalid_values.values()),
        "all_string_values_trimmed": untrimmed_string_values == 0,
        "categorical_values_title_case": all(v == 0 for v in uncased_categorical_values.values()),
        "payment_mode_missing_values_labeled_unknown": missing_payment_mode_after == 0,
        "loyalty_missing_values_labeled_unknown": missing_loyalty_after == 0,
        "delivery_missing_flags_consistent": delivery_flag_inconsistencies == 0,
        "delivery_days_nulls_match_delivery_date_nulls": delivery_days_null_mismatches == 0,
        "quality_flags_are_binary_and_high_risk_flags_match_values": all(
            v == 0 for v in quality_flag_mismatches.values()
        ),
        "recorded_repair_counts_match_preserved_source_flags": (
            flag_counts.get("final_price_negative_source_flag", 0)
            == int(actions.get("negative_final_price_source_repaired", 0))
            and flag_counts.get("discount_negative_flag", 0)
            == int(actions.get("discount_negative_imputed", 0))
            and flag_counts.get("discount_over_100_flag", 0)
            == int(actions.get("discount_over_100_imputed", 0))
            and flag_counts.get("shipping_cost_negative_flag", 0)
            == int(actions.get("shipping_cost_negative_imputed", 0))
            and flag_counts.get("refund_amount_negative_source_flag", 0)
            == int(actions.get("negative_refund_cleared", 0))
            and flag_counts.get("delivery_date_before_transaction_flag", 0)
            == int(actions.get("delivery_before_transaction_cleared", 0))
            and flag_counts.get("return_date_invalid_flag", 0)
            == int(actions.get("return_before_transaction_cleared", 0))
            and flag_counts.get("return_reason_without_return_flag", 0)
            == int(actions.get("return_reason_removed_from_nonreturn", 0))
            and flag_counts.get("return_date_without_return_flag", 0)
            == int(actions.get("return_date_removed_from_nonreturn", 0))
            and flag_counts.get("session_over_300_flag", 0)
            == int(actions.get("session_over_300_flagged_not_dropped", 0))
            and flag_counts.get("session_over_600_flag", 0)
            == int(actions.get("session_over_600_flagged_not_dropped", 0))
            and flag_counts.get("product_price_over_50k_flag", 0)
            == int(actions.get("product_price_over_50k_flagged_review", 0))
            and flag_counts.get("product_price_over_500k_flag", 0)
            == int(actions.get("product_price_over_500k_flagged", 0))
        ),
        "final_price_reconciled": max_price_formula_diff < 0.01,
        "delivery_days_reconciled": max_delivery_days_diff < 0.01,
        "decision_log_created": decision_log_valid,
        "category_quality_audit_created": category_audit_valid,
    },
}
validation["all_checks_passed"] = all(validation["checks_passed"].values())
(PROCESSED / "validation_report.json").write_text(
    json.dumps(validation, indent=2), encoding="utf-8"
)

print(json.dumps({
    "all_checks_passed": validation["all_checks_passed"],
    "checks": validation["checks_passed"],
    "raw_rows": raw_rows,
    "cleaned_rows": rows,
    "unique_ids": len(unique_ids),
    "outlier_comparison": str(PROCESSED / "data_quality_outliers_before_after.csv"),
}, indent=2))

"""Focused regression tests for the five-phase cleaning rules.

Run from the repository root with:
    python -m unittest discover -s tests -v
"""
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.data_cleaning import clean_chunk, parse_mixed_date, run_cleaning
from scripts.audit_dataset_spec import parse_dates


def make_row(transaction_id, **overrides):
    row = {
        "transaction_id": transaction_id,
        "user_id": 1,
        "product_id": f"SKU-{transaction_id}",
        "product_category": "Books",
        "sub_category": "General",
        "payment_mode": "UPI",
        "order_status": "Delivered",
        "return_reason": None,
        "buyer_state": "MH",
        "seller_state": "DL",
        "customer_segment": "Regular",
        "device_type": "Mobile",
        "browser_type": "Chrome",
        "loyalty_member": "yes",
        "transaction_date": "2024-01-01",
        "delivery_date": "2024-01-05",
        "return_date": None,
        "product_price": 100.0,
        "discount_percent": 10.0,
        "final_price": 90.0,
        "quantity": 1,
        "delivery_days": 4.0,
        "return_flag": "No",
        "seller_rating": 4.0,
        "customer_rating": 5.0,
        "gst_amount": 4.5,
        "shipping_cost": 25.0,
        "refund_amount": None,
        "session_duration_min": 60.0,
        "has_reviews": "True",
    }
    row.update(overrides)
    return row


def reference_medians():
    return {
        "product_price": {"Books": 100.0, "Clothing": 100.0, "Furniture": 600001.0, "__overall__": 100.0},
        "discount_percent": {"Books": 10.0, "Clothing": 15.0, "Furniture": 0.0, "__overall__": 10.0},
        "seller_rating": {"Books": 4.0, "Clothing": 4.0, "Furniture": 4.0, "__overall__": 4.0},
        "customer_rating": {"Books": 5.0, "Clothing": 5.0, "Furniture": 5.0, "__overall__": 5.0},
        "shipping_cost": {"Books": 25.0, "Clothing": 30.0, "Furniture": 50.0, "__overall__": 25.0},
        "rating_category_state_medians": {
            "seller_rating": {"Books||Delhi": 4.5},
            "customer_rating": {"Books||Maharashtra": 4.8},
        },
        "rating_category_state_counts": {
            "seller_rating": {"Books||Delhi": 50},
            "customer_rating": {"Books||Maharashtra": 50},
        },
    }


class CleaningPipelineTests(unittest.TestCase):
    def test_mixed_date_formats(self):
        parsed = parse_mixed_date(pd.Series([
            "2024-01-05", "05/01/2024", "05-01-2024"
        ]))
        self.assertEqual(parsed.dt.strftime("%Y-%m-%d").tolist(), [
            "2024-01-05", "2024-01-05", "2024-01-05"
        ])

    def test_shared_audit_and_cleaner_date_parser(self):
        values = pd.Series([
            "2024-01-05", "05/01/2024", "05-01-2024",
            "2024-03-01", "01/03/2024",
        ])
        cleaner_dates = parse_mixed_date(values)
        audit_dates = parse_dates(values)
        self.assertTrue(cleaner_dates.equals(audit_dates))
        self.assertEqual(
            cleaner_dates.dt.strftime("%Y-%m-%d").tolist(),
            ["2024-01-05", "2024-01-05", "2024-01-05", "2024-03-01", "2024-03-01"],
        )

    def test_global_transaction_id_dedup_and_audit_files(self):
        rows = [
            make_row("DUP-1"),
            make_row("DUP-1", product_price=120, final_price=108),
            make_row("UNIQUE-2"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "raw.csv"
            cleaned = root / "cleaned.csv"
            profile = root / "processed" / "cleaning_profile.json"
            pd.DataFrame(rows).to_csv(raw, index=False)

            result = run_cleaning(str(raw), str(cleaned), str(profile), chunksize=1)
            output = pd.read_csv(cleaned)
            self.assertEqual(len(output), 2)
            self.assertEqual(result["duplicate_transaction_ids_removed"], 1)
            self.assertTrue((profile.parent / "cleaning_decision_log.csv").exists())
            self.assertTrue((profile.parent / "raw_category_quality.csv").exists())
            saved_profile = json.loads(profile.read_text(encoding="utf-8"))
            self.assertEqual(saved_profile["rows_written_cleaned"], 2)

    def test_phase_rules_and_audit_flags(self):
        rows = [
            make_row("T1", delivery_days=99),
            make_row(
                "T2",
                transaction_date="02/01/2024",
                delivery_date=None,
                delivery_days=None,
                payment_mode=None,
                seller_rating=None,
                customer_rating=None,
                buyer_state="MH",
                seller_state="DL",
                has_reviews="False",
            ),
            make_row(
                "T3",
                product_category="Clothing",
                transaction_date="01-03-2024",
                delivery_date="28-02-2024",
                return_flag="No",
                return_reason="Damaged",
                return_date="05-03-2024",
                discount_percent=-10,
                final_price=110,
                shipping_cost=-7,
                gst_amount=0,
                session_duration_min=700,
            ),
            make_row(
                "T4",
                product_category="Furniture",
                product_price=600001,
                final_price=600001,
                discount_percent=0,
                gst_amount=0,
                return_flag="Yes",
                return_reason="Damaged",
                return_date="2024-01-10",
            ),
            make_row(
                "T5",
                product_price=-10,
                final_price=-10,
            ),
            # This reproduces the raw-data defect: a 120% discount makes
            # source final_price negative, but the base product price is valid.
            make_row(
                "T6",
                product_price=2500,
                discount_percent=120,
                final_price=-500,
            ),
            make_row(
                "T7",
                product_price=100000,
                discount_percent=10,
                final_price=90000,
                session_duration_min=301,
            ),
            make_row(
                "T8",
                return_flag="Yes",
                return_reason="Quality Issue",
                return_date="2023-12-31",
                transaction_date="2024-01-01",
                refund_amount=-25.0,
            ),
        ]
        source = pd.DataFrame(rows)
        counters = Counter()
        cleaned = clean_chunk(source, reference_medians(), counters)

        self.assertEqual(set(cleaned["transaction_id"]), {"T1", "T2", "T3", "T4", "T6", "T7", "T8"})
        by_id = cleaned.set_index("transaction_id")

        # Missing delivery timestamps are retained, not assumed to be undelivered.
        self.assertEqual(int(by_id.loc["T2", "delivery_date_missing_flag"]), 1)
        self.assertTrue(pd.isna(by_id.loc["T2", "delivery_date"]))

        # Impossible delivery chronology is cleared but the row is kept and flagged.
        self.assertEqual(int(by_id.loc["T3", "delivery_date_before_transaction_flag"]), 1)
        self.assertTrue(pd.isna(by_id.loc["T3", "delivery_date"]))

        # Delivery duration is recomputed from the date difference.
        self.assertAlmostEqual(float(by_id.loc["T1", "delivery_days"]), 4.0)
        self.assertEqual(counters["delivery_days_mismatch_recalculated"], 1)

        # Category + state median is used when the group is sufficiently large.
        self.assertAlmostEqual(float(by_id.loc["T2", "seller_rating"]), 4.5)
        self.assertAlmostEqual(float(by_id.loc["T2", "customer_rating"]), 4.8)

        # Negative discounts and shipping are flagged before category-median repair.
        self.assertEqual(int(by_id.loc["T3", "discount_negative_flag"]), 1)
        self.assertAlmostEqual(float(by_id.loc["T3", "discount_percent"]), 15.0)
        self.assertAlmostEqual(float(by_id.loc["T3", "final_price"]), 85.0)
        self.assertEqual(int(by_id.loc["T3", "shipping_cost_negative_flag"]), 1)
        self.assertAlmostEqual(float(by_id.loc["T3", "shipping_cost"]), 30.0)
        self.assertAlmostEqual(float(by_id.loc["T3", "shipping_cost_source_value"]), -7.0)
        self.assertAlmostEqual(float(by_id.loc["T3", "gst_amount_source_value"]), 0.0)

        # Return metadata on non-return rows is cleared but the conflicts remain auditable.
        self.assertEqual(int(by_id.loc["T3", "return_reason_without_return_flag"]), 1)
        self.assertEqual(int(by_id.loc["T3", "return_date_without_return_flag"]), 1)
        self.assertTrue(pd.isna(by_id.loc["T3", "return_reason"]))
        self.assertTrue(pd.isna(by_id.loc["T3", "return_date"]))

        # Return dates before purchase are cleared and retained as a source anomaly flag.
        self.assertEqual(int(by_id.loc["T8", "return_date_invalid_flag"]), 1)
        self.assertTrue(pd.isna(by_id.loc["T8", "return_date"]))
        self.assertEqual(int(counters["return_before_transaction_cleared"]), 1)

        # Invalid negative refunds preserve their source value and use the documented
        # full-refund fallback only because this row is marked as returned.
        self.assertAlmostEqual(float(by_id.loc["T8", "refund_amount_source_value"]), -25.0)
        self.assertEqual(int(by_id.loc["T8", "refund_amount_negative_source_flag"]), 1)
        self.assertAlmostEqual(float(by_id.loc["T8", "refund_amount"]), 90.0)
        self.assertEqual(int(counters["negative_refund_cleared"]), 1)
        self.assertEqual(int(counters["refund_amount_missing_or_invalid_imputed"]), 2)
        self.assertAlmostEqual(float(by_id.loc["T4", "refund_amount"]), 600001.0)

        # Bool-like strings are normalized correctly, and high-risk observations are flagged.
        self.assertEqual(int(by_id.loc["T4", "return_flag"]), 1)
        self.assertEqual(int(by_id.loc["T2", "has_reviews"]), 0)
        self.assertEqual(by_id.loc["T2", "payment_mode"], "Unknown")
        self.assertEqual(by_id.loc["T1", "loyalty_member"], "Yes")
        self.assertEqual(int(by_id.loc["T3", "gst_zero_source_flag"]), 1)
        self.assertEqual(int(by_id.loc["T3", "session_over_600_flag"]), 1)
        self.assertEqual(int(by_id.loc["T4", "product_price_over_500k_flag"]), 1)
        self.assertEqual(int(by_id.loc["T4", "product_price_over_50k_flag"]), 1)
        self.assertEqual(int(by_id.loc["T7", "product_price_over_50k_flag"]), 1)
        self.assertEqual(int(by_id.loc["T7", "product_price_over_500k_flag"]), 0)
        self.assertEqual(int(by_id.loc["T7", "session_over_300_flag"]), 1)
        self.assertEqual(int(by_id.loc["T7", "session_over_600_flag"]), 0)

        # Negative product-price rows are dropped.
        self.assertEqual(counters["negative_product_price_rows_dropped"], 1)

        # Negative source final_price caused by a >100% discount is repaired.
        self.assertEqual(int(by_id.loc["T6", "final_price_negative_source_flag"]), 1)
        self.assertEqual(int(by_id.loc["T6", "discount_over_100_flag"]), 1)
        self.assertAlmostEqual(float(by_id.loc["T6", "discount_percent"]), 10.0)
        self.assertAlmostEqual(float(by_id.loc["T6", "final_price"]), 2250.0)
        self.assertEqual(counters["negative_final_price_source_repaired"], 1)
        self.assertEqual(counters["negative_final_price_after_recalculation_dropped"], 0)


if __name__ == "__main__":
    unittest.main()

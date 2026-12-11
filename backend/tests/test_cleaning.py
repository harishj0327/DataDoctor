import json
import unittest

import pandas as pd
from pydantic import ValidationError

from app.schemas import CleanRequest
from app.services.analyzer import analyze_frame, json_safe
from app.services.cleaner import (
    InvalidNumericCleaningError,
    apply_invalid_numeric_operation,
)


class CleanRequestTests(unittest.TestCase):
    def test_rejects_unknown_cleaning_option(self):
        with self.assertRaises(ValidationError):
            CleanRequest(operations={"unknown_cleaning_flag": True})

    def test_rejects_invalid_fill_and_outlier_modes(self):
        for operations in (
            {"fill_missing": "not-a-fill-mode"},
            {"outliers": "winsorize"},
        ):
            with self.subTest(operations=operations):
                with self.assertRaises(ValidationError):
                    CleanRequest(operations=operations)

    def test_accepts_cleaning_options_exposed_by_the_ui(self):
        request = CleanRequest(
            operations={
                "drop_missing": False,
                "fill_missing": "mean",
                "custom_value": "still retained by the UI",
                "drop_duplicates": True,
                "drop_empty_columns": False,
                "trim_whitespace": True,
                "standardize_columns": False,
                "outliers": "cap",
            }
        )
        self.assertEqual(request.operations["outliers"], "cap")

    def test_accepts_valid_invalid_numeric_operation(self):
        request = CleanRequest(
            operations={
                "invalid_numeric": {
                    "strategy": "custom",
                    "columns": ["amount"],
                    "custom_value": 5.5,
                }
            }
        )

        self.assertEqual(
            request.operations["invalid_numeric"]["custom_value"], 5.5
        )

    def test_rejects_non_numeric_custom_value_and_duplicate_columns(self):
        invalid_operations = (
            {
                "invalid_numeric": {
                    "strategy": "custom",
                    "custom_value": "not a number",
                }
            },
            {
                "invalid_numeric": {
                    "strategy": "mean",
                    "columns": ["amount", "amount"],
                }
            },
        )
        for operations in invalid_operations:
            with self.subTest(operations=operations):
                with self.assertRaises(ValidationError):
                    CleanRequest(operations=operations)


class EmptyDatasetAnalysisTests(unittest.TestCase):
    def test_empty_columns_have_finite_missing_percentages(self):
        result = analyze_frame(pd.DataFrame(columns=["name", "score"]))

        self.assertEqual(result["rows"], 0)
        self.assertEqual(
            [column["missing_percent"] for column in result["columns_detail"]],
            [0.0, 0.0],
        )
        self.assertEqual(json.loads(json_safe(result))["quality_score"], 0.0)


class InvalidNumericCleaningTests(unittest.TestCase):
    def test_mean_replaces_only_invalid_values(self):
        frame = pd.DataFrame({"amount": ["10", "bad", "20"]})

        changed = apply_invalid_numeric_operation(
            frame, {"strategy": "mean"}
        )

        self.assertEqual(changed, 1)
        self.assertEqual(frame["amount"].tolist(), ["10", 15.0, "20"])

    def test_median_replaces_invalid_values(self):
        frame = pd.DataFrame({"amount": ["10", "bad", "30"]})

        changed = apply_invalid_numeric_operation(
            frame, {"strategy": "median"}
        )

        self.assertEqual(changed, 1)
        self.assertEqual(frame.loc[1, "amount"], 20.0)

    def test_custom_number_replaces_invalid_values(self):
        frame = pd.DataFrame({"amount": ["10", "bad", "20"]})

        changed = apply_invalid_numeric_operation(
            frame, {"strategy": "custom", "custom_value": 7.5}
        )

        self.assertEqual(changed, 1)
        self.assertEqual(frame["amount"].tolist(), ["10", 7.5, "20"])

    def test_drop_rows_counts_invalid_values(self):
        frame = pd.DataFrame({"amount": ["10", "bad", "20", "unknown"]})

        changed = apply_invalid_numeric_operation(
            frame, {"strategy": "drop_rows"}
        )

        self.assertEqual(changed, 2)
        self.assertEqual(frame["amount"].tolist(), ["10", "20"])

    def test_rejects_unknown_column_names(self):
        frame = pd.DataFrame({"amount": ["10", "bad", "20"]})

        with self.assertRaisesRegex(InvalidNumericCleaningError, "Unknown column"):
            apply_invalid_numeric_operation(
                frame, {"strategy": "mean", "columns": ["missing"]}
            )

    def test_rejects_all_invalid_columns_without_modifying_them(self):
        frame = pd.DataFrame({"amount": ["bad", "unknown"]})
        original = frame.copy(deep=True)

        with self.assertRaisesRegex(
            InvalidNumericCleaningError, "not detected as numeric-like"
        ):
            apply_invalid_numeric_operation(
                frame, {"strategy": "mean", "columns": ["amount"]}
            )

        pd.testing.assert_frame_equal(frame, original)

    def test_empty_dataset_is_a_safe_no_op(self):
        frame = pd.DataFrame(columns=["amount"])

        changed = apply_invalid_numeric_operation(frame, {"strategy": "mean"})

        self.assertEqual(changed, 0)
        self.assertEqual(len(frame), 0)

    def test_dataset_without_invalid_values_is_unchanged(self):
        frame = pd.DataFrame({"amount": ["10", "20"]})
        original = frame.copy(deep=True)

        changed = apply_invalid_numeric_operation(frame, {"strategy": "mean"})

        self.assertEqual(changed, 0)
        pd.testing.assert_frame_equal(frame, original)


if __name__ == "__main__":
    unittest.main()

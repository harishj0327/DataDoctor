from pydantic import BaseModel, field_validator
from typing import Optional, Any
import math

class UploadResponse(BaseModel):
    id: str
    filename: str
    rows: int
    columns: int
    file_size: int

class CleanRequest(BaseModel):
    operations: dict[str, Any]

    @field_validator("operations")
    @classmethod
    def validate_operations(cls, operations: dict[str, Any]) -> dict[str, Any]:
        boolean_options = {
            "drop_missing",
            "drop_duplicates",
            "drop_empty_columns",
            "trim_whitespace",
            "standardize_columns",
        }
        allowed_options = boolean_options | {"fill_missing", "custom_value", "outliers", "invalid_numeric"}
        unknown_options = set(operations) - allowed_options
        if unknown_options:
            raise ValueError(f"Unknown cleaning option(s): {', '.join(sorted(unknown_options))}")

        for option in boolean_options & operations.keys():
            if not isinstance(operations[option], bool):
                raise ValueError(f"{option} must be a boolean")

        fill_mode = operations.get("fill_missing")
        if fill_mode is not None and not isinstance(fill_mode, str):
            raise ValueError("fill_missing must be a string")
        if fill_mode not in (None, "", "mean", "median", "mode", "custom"):
            raise ValueError("fill_missing must be mean, median, mode, or custom")
        outlier_mode = operations.get("outliers")
        if outlier_mode is not None and not isinstance(outlier_mode, str):
            raise ValueError("outliers must be a string")
        if outlier_mode not in (None, "", "remove", "cap"):
            raise ValueError("outliers must be remove or cap")

        custom_value = operations.get("custom_value")
        if custom_value is not None and not isinstance(custom_value, (str, int, float, bool)):
            raise ValueError("custom_value must be a scalar value")

        invalid_numeric = operations.get("invalid_numeric")
        if invalid_numeric is not None:
            if not isinstance(invalid_numeric, dict):
                raise ValueError("invalid_numeric must be an object")
            allowed_invalid_keys = {"strategy", "columns", "custom_value"}
            unknown_invalid_keys = set(invalid_numeric) - allowed_invalid_keys
            if unknown_invalid_keys:
                raise ValueError(
                    "Unknown invalid_numeric option(s): "
                    + ", ".join(sorted(unknown_invalid_keys))
                )
            strategy = invalid_numeric.get("strategy")
            if not isinstance(strategy, str) or strategy not in {
                "mean",
                "median",
                "custom",
                "drop_rows",
            }:
                raise ValueError(
                    "invalid_numeric strategy must be mean, median, custom, or drop_rows"
                )
            columns = invalid_numeric.get("columns")
            if columns is not None and (
                not isinstance(columns, list)
                or any(not isinstance(column, str) for column in columns)
            ):
                raise ValueError("invalid_numeric columns must be a list of strings")
            if columns is not None and len(columns) != len(set(columns)):
                raise ValueError("invalid_numeric columns must not contain duplicates")
            if strategy == "custom":
                value = invalid_numeric.get("custom_value")
                try:
                    is_finite = math.isfinite(value)
                except (TypeError, OverflowError):
                    is_finite = False
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not is_finite
                ):
                    raise ValueError(
                        "invalid_numeric custom_value must be a finite number"
                    )
            elif "custom_value" in invalid_numeric:
                raise ValueError(
                    "invalid_numeric custom_value is only valid for custom strategy"
                )

        return operations

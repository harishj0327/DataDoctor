import pandas as pd

from .analyzer import detect_invalid_numeric_values


class InvalidNumericCleaningError(ValueError):
    pass


def apply_invalid_numeric_operation(
    df: pd.DataFrame, operation: dict | None
) -> int:
    if not operation:
        return 0

    detected_masks = detect_invalid_numeric_values(df)
    available_columns = {str(column): column for column in df.columns}
    requested_columns = operation.get("columns")
    if requested_columns is None:
        requested_columns = [
            column for column, mask in detected_masks.items() if mask.any()
        ]

    unknown_columns = set(requested_columns) - available_columns.keys()
    if unknown_columns:
        raise InvalidNumericCleaningError(
            f"Unknown column(s): {', '.join(sorted(unknown_columns))}"
        )

    undetected_columns = set(requested_columns) - detected_masks.keys()
    if undetected_columns:
        raise InvalidNumericCleaningError(
            "Column(s) are not detected as numeric-like: "
            + ", ".join(sorted(undetected_columns))
        )

    strategy = operation["strategy"]
    if strategy == "drop_rows":
        rows_to_drop = pd.Series(False, index=df.index)
        invalid_count = 0
        for column in requested_columns:
            mask = detected_masks[column]
            rows_to_drop |= mask
            invalid_count += int(mask.sum())
        df.drop(index=df.index[rows_to_drop.to_numpy()], inplace=True)
        return invalid_count

    invalid_values_changed = 0
    for column in requested_columns:
        mask = detected_masks[column]
        invalid_count = int(mask.sum())
        if invalid_count == 0:
            continue

        if strategy == "custom":
            replacement = operation["custom_value"]
        else:
            actual_column = available_columns[column]
            valid_values = pd.to_numeric(
                df.loc[~mask, actual_column].dropna().astype("string").str.strip(),
                errors="coerce",
            ).dropna()
            if valid_values.empty:
                raise InvalidNumericCleaningError(
                    f"Column '{column}' has no valid numeric values for {strategy} replacement"
                )
            replacement = (
                valid_values.mean() if strategy == "mean" else valid_values.median()
            )

        df.loc[mask, available_columns[column]] = replacement
        invalid_values_changed += invalid_count

    return invalid_values_changed

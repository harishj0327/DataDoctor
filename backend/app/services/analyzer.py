import json
import numpy as np
import pandas as pd

def analyze_frame(df: pd.DataFrame) -> dict:
    rows, cols = df.shape
    total_cells = max(rows * cols, 1)
    missing_by_column = df.isna().sum()
    missing = int(missing_by_column.sum())
    duplicates = int(df.duplicated().sum()) if rows else 0
    outlier_by_column = {}
    numeric = df.select_dtypes(include=[np.number])
    for name in numeric.columns:
        series = numeric[name].dropna()
        if series.empty:
            outlier_by_column[name] = 0
            continue
        q1, q3 = series.quantile(.25), series.quantile(.75)
        iqr = q3 - q1
        outlier_by_column[name] = int(((series < q1 - 1.5 * iqr) | (series > q3 + 1.5 * iqr)).sum())
    outliers = sum(outlier_by_column.values())
    empty_columns = [str(c) for c in df.columns if df[c].isna().all()]
    constant_columns = [str(c) for c in df.columns if df[c].nunique(dropna=True) <= 1 and c not in empty_columns]
    whitespace_by_column = {str(c): int(df[c].astype("string").str.strip().ne(df[c].astype("string")).fillna(False).sum()) for c in df.columns}
    invalid_by_column = {
        column: int(mask.sum())
        for column, mask in detect_invalid_numeric_values(df).items()
    }
    missing_pct = missing / total_cells * 100
    duplicate_pct = duplicates / max(rows, 1) * 100
    outlier_pct = outliers / max(rows * max(len(numeric.columns), 1), 1) * 100
    invalid_pct = min(100, (len(empty_columns) + (sum(whitespace_by_column.values()) + sum(invalid_by_column.values())) / max(rows, 1)) / max(cols, 1) * 100)
    penalties = {"missing": missing_pct * .40, "duplicates": duplicate_pct * .25, "outliers": outlier_pct * .25, "invalid": invalid_pct * .10}
    score = 0.0 if rows == 0 or cols == 0 else round(max(0, min(100, 100 - sum(penalties.values()))), 1)
    column_stats = []
    for c in df.columns:
        s = df[c]
        missing_percent = float(s.isna().sum() / max(len(s), 1) * 100)
        item = {"name": str(c), "dtype": str(s.dtype), "unique": int(s.nunique(dropna=True)), "missing": int(s.isna().sum()), "missing_percent": round(missing_percent, 2)}
        if pd.api.types.is_numeric_dtype(s):
            for key, val in (("mean", s.mean()), ("median", s.median()), ("min", s.min()), ("max", s.max()), ("std", s.std())):
                item[key] = None if pd.isna(val) else float(val)
        column_stats.append(item)
    return {"rows": rows, "columns": cols, "missing_values": missing, "missing_percent": round(missing_pct, 2), "missing_by_column": {str(k): int(v) for k, v in missing_by_column.items()}, "duplicate_count": duplicates, "duplicate_percent": round(duplicate_pct, 2), "outlier_count": outliers, "outlier_percent": round(outlier_pct, 2), "outlier_by_column": outlier_by_column, "empty_columns": empty_columns, "constant_columns": constant_columns, "invalid_by_column": invalid_by_column, "whitespace_by_column": whitespace_by_column, "columns_detail": column_stats, "quality_score": score, "score_category": "Excellent" if score >= 90 else "Good" if score >= 75 else "Fair" if score >= 55 else "Needs attention", "penalties": {k: round(v, 2) for k, v in penalties.items()}}

def detect_invalid_numeric_values(df: pd.DataFrame) -> dict[str, pd.Series]:
    invalid_masks = {}
    for c in df.select_dtypes(include=["object", "string"]).columns:
        values = df[c].dropna().astype(str).str.strip()
        if values.empty:
            continue
        parsed = pd.to_numeric(values, errors="coerce")
        # Only flag malformed values where the column is otherwise predominantly numeric.
        if parsed.notna().mean() >= .5:
            invalid_values = np.zeros(len(df), dtype=bool)
            invalid_values[np.flatnonzero(df[c].notna().to_numpy())] = parsed.isna().to_numpy()
            invalid_masks[str(c)] = pd.Series(invalid_values, index=df.index)
    return invalid_masks

def json_safe(data):
    return json.dumps(data, allow_nan=False)

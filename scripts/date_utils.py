"""Shared, deterministic date parsing for the capstone pipeline."""
from __future__ import annotations

import pandas as pd


def parse_mixed_date(series: pd.Series) -> pd.Series:
    """Parse ISO and day-first mixed date strings consistently across all stages."""
    text = series.astype("string").str.strip().replace(
        {"": pd.NA, "nan": pd.NA, "None": pd.NA}
    )
    parsed = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    iso_mask = text.str.match(r"^\d{4}-\d{1,2}-\d{1,2}", na=False)
    if iso_mask.any():
        parsed.loc[iso_mask] = pd.to_datetime(
            text.loc[iso_mask], format="ISO8601", errors="coerce"
        )
    mixed_mask = text.notna() & ~iso_mask
    if mixed_mask.any():
        parsed.loc[mixed_mask] = pd.to_datetime(
            text.loc[mixed_mask], format="mixed", dayfirst=True, errors="coerce"
        )
    return parsed

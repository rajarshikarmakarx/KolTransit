"""Missing-value standardization, categorical normalization, and dtype enforcement."""

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

import pandas as pd

from pipeline.config import (
    ITALIC_TRANSLATION,
    ROUTES_DIRECTIONS_DTYPES,
    UNAMBIGUOUS_STOP_CANONICAL_MAP,
)
from pipeline.logger import TransformationLogger


def _clean_text_syntax(val: object) -> Optional[str]:
    """Normalize NBSP, Unicode italics, stray punctuation, and whitespace without altering meaning."""
    if val is None or pd.isna(val):
        return None
    s = str(val).replace("\xa0", " ").translate(ITALIC_TRANSLATION)
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if s != "" else None


def _clean_stop_syntax(val: object) -> Optional[str]:
    """Clean syntactic noise in stop names (italics, leading dots, trailing pipes, NBSP)."""
    s = _clean_text_syntax(val)
    if s is None:
        return None
    # Remove stray leading '. ' (routes4 L24) and trailing '|' (routes4 L146)
    s = re.sub(r"^[.\s]+", "", s)
    s = re.sub(r"[|\s]+$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if s != "" else None


def _canonicalize_stop(val: object) -> Optional[str]:
    """Apply conservative, unambiguous stop spelling standardization."""
    s = _clean_stop_syntax(val)
    if s is None:
        return None
    return UNAMBIGUOUS_STOP_CANONICAL_MAP.get(s, s)


def standardize_datasets(
    dirs_df: pd.DataFrame,
    stops_df: pd.DataFrame,
    schedules_df: pd.DataFrame,
    checkpoints_df: pd.DataFrame,
    logger: TransformationLogger,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Apply documented missing-value rules, categorical cleanups, and nullable Pandas dtypes."""
    dirs = dirs_df.copy()
    stops = stops_df.copy()
    schedules = schedules_df.copy()
    checkpoints = checkpoints_df.copy()

    # 1. Standardize missing image_path (no imputation onto return records)
    img_stripped = dirs["image_path_raw"].fillna("").astype(str).str.strip()
    dirs["image_path"] = img_stripped.replace("", pd.NA).astype("string")
    dirs["has_image"] = dirs["image_path"].notna().astype("boolean")
    missing_img_count = int((~dirs["has_image"]).sum())
    logger.log_step(
        stage="standardize",
        action="normalize_missing_images",
        description="Converted empty/whitespace image_path strings to pd.NA (no imputation)",
        rows_before=len(dirs),
        rows_after=len(dirs),
        affected_count=missing_img_count,
    )

    # 2. Standardize timing_clean and missing/placeholder schedule rules
    timing_syntax = dirs["timing_raw"].apply(_clean_text_syntax)
    # Strip trailing delimiter comma in routes4 timings (e.g., '9.20 am,' -> '9.20 am')
    is_r4 = dirs["source_file"] == "routes4"
    timing_syntax = timing_syntax.where(
        ~is_r4, timing_syntax.astype("string").str.rstrip(",").str.strip()
    )
    is_coming_soon = dirs["schedule_status"] == "coming_soon"
    dirs["timing_clean"] = timing_syntax.where(~is_coming_soon, pd.NA).astype("string")
    coming_soon_cnt = int(is_coming_soon.sum())
    logger.log_step(
        stage="standardize",
        action="normalize_coming_soon_schedules",
        description="Mapped 'Coming Soon'/'Coming soon' to schedule_status='coming_soon' and timing_clean=pd.NA",
        rows_before=len(dirs),
        rows_after=len(dirs),
        affected_count=coming_soon_cnt,
    )

    # 3. Clean direction titles, operator names, and origin/destination labels
    dirs["direction_title_clean"] = dirs["direction_title_raw"].apply(_clean_text_syntax).astype("string")
    dirs["operator_name"] = dirs["operator_name"].apply(_clean_text_syntax).astype("string")
    dirs["origin_parsed"] = dirs["origin_parsed"].apply(_canonicalize_stop).astype("string")
    dirs["destination_parsed"] = dirs["destination_parsed"].apply(_canonicalize_stop).astype("string")

    # 4. Clean and conservatively standardize stop names in route_stops
    stops["stop_name_clean"] = stops["stop_name_raw"].apply(_clean_stop_syntax).astype("string")
    stops["stop_name_standardized"] = stops["stop_name_clean"].apply(_canonicalize_stop).astype("string")
    stops["stop_seq"] = stops["stop_seq"].astype("Int64")

    syntax_changed = stops[stops["stop_name_raw"] != stops["stop_name_clean"]]
    canon_changed = stops[stops["stop_name_clean"] != stops["stop_name_standardized"]]
    canon_examples = [
        {"from": r.stop_name_clean, "to": r.stop_name_standardized}
        for r in canon_changed[["stop_name_clean", "stop_name_standardized"]].drop_duplicates().head(10).itertuples(index=False)
    ]
    logger.log_step(
        stage="standardize",
        action="standardize_stop_names",
        description="Applied syntactic normalization and conservative canonical stop-name mapping",
        rows_before=len(stops),
        rows_after=len(stops),
        affected_count=int(len(syntax_changed) + len(canon_changed)),
        examples=canon_examples,
        metadata={
            "syntactic_cleanups": int(len(syntax_changed)),
            "canonical_mappings": int(len(canon_changed)),
        },
    )

    # Update standardized first/last stops on parent directions table
    if not stops.empty:
        first_map = stops[stops["stop_seq"] == 1].set_index("record_uid")["stop_name_standardized"]
        last_idx = stops.groupby("record_uid")["stop_seq"].idxmax()
        last_map = stops.loc[last_idx].set_index("record_uid")["stop_name_standardized"]
        dirs["first_stop"] = dirs["record_uid"].map(first_map).astype("string")
        dirs["last_stop"] = dirs["record_uid"].map(last_map).astype("string")
    else:
        dirs["first_stop"] = pd.Series(pd.NA, index=dirs.index, dtype="string")
        dirs["last_stop"] = pd.Series(pd.NA, index=dirs.index, dtype="string")

    # 5. Clean checkpoint stop names in routes4 checkpoints table
    if not checkpoints.empty:
        checkpoints["stop_name_clean"] = checkpoints["stop_name_raw"].apply(_clean_stop_syntax).astype("string")
        checkpoints["stop_name_standardized"] = checkpoints["stop_name_clean"].apply(_canonicalize_stop).astype("string")
        checkpoints["checkpoint_seq"] = checkpoints["checkpoint_seq"].astype("Int64")
        checkpoints["minutes_from_midnight"] = checkpoints["minutes_from_midnight"].astype("Int64")
        checkpoints["leg_duration_mins"] = checkpoints["leg_duration_mins"].astype("Int64")
        for col in ("record_uid", "checkpoint_raw", "stop_name_raw", "event_type", "time_raw", "time_24h", "checkpoint_flags"):
            checkpoints[col] = checkpoints[col].astype("string")

    # 6. Enforce nullable dtypes on trip_schedules
    if not schedules.empty:
        schedules["headway_mins"] = schedules["headway_mins"].astype("Int64")
        schedules["trip_count"] = schedules["trip_count"].astype("Int64")
        for col in ("record_uid", "schedule_raw", "first_bus_24h", "last_bus_24h", "operating_days", "departure_times_24h"):
            schedules[col] = schedules[col].astype("string")

    # 7. Enforce explicit dtypes on core route_directions columns (placeholders before validation)
    for col in (
        "record_uid", "source_file", "route_key_raw", "route_code", "operator_name",
        "service_tier", "board_color", "route_qualifier", "bus_number_primary",
        "bus_number_all", "direction_title_raw", "direction_title_clean",
        "origin_parsed", "destination_parsed", "first_stop", "last_stop",
        "schedule_status", "timing_raw", "timing_clean", "image_path",
    ):
        if col in dirs.columns:
            dirs[col] = dirs[col].astype("string")

    for col in ("source_line", "bus_number_count", "stop_count"):
        dirs[col] = dirs[col].astype("Int64")
    dirs["is_circular"] = dirs["is_circular"].astype("boolean")

    logger.log_step(
        stage="standardize",
        action="enforce_schema_dtypes",
        description="Enforced explicit Pandas nullable dtypes across all normalized tables",
        rows_before=len(dirs),
        rows_after=len(dirs),
        affected_count=len(dirs),
    )
    return dirs, stops, schedules, checkpoints

"""Reproducible CLI entrypoint for the KolTransit data-cleaning pipeline."""

import argparse
from pathlib import Path
from typing import Dict

from pipeline.config import DEFAULT_OUTPUT_DIR, MISSING_VALUE_RULES, RAW_FILES
from pipeline.exporter import export_cleaned_outputs
from pipeline.extractor import extract_all_sources
from pipeline.logger import TransformationLogger
from pipeline.parser import parse_raw_records
from pipeline.standardizer import standardize_datasets
from pipeline.validator import validate_and_deduplicate


def run_pipeline(
    raw_files: Dict[str, Path] = RAW_FILES,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> Dict[str, object]:
    """Execute the full end-to-end data-cleaning pipeline."""
    out_dir = Path(output_dir)
    logger = TransformationLogger(out_dir / "logs")
    logger.register_rules("missing_value_rules", MISSING_VALUE_RULES)

    # Stage 1: Read-only extraction
    raw_df, commented_df = extract_all_sources(raw_files, logger)

    # Stage 2: Structural parsing
    dirs_df, stops_df, schedules_df, checkpoints_df = parse_raw_records(raw_df, logger)

    # Stage 3: Missing-value normalization, categorical cleanup & dtype enforcement
    dirs_df, stops_df, schedules_df, checkpoints_df = standardize_datasets(
        dirs_df, stops_df, schedules_df, checkpoints_df, logger
    )

    # Stage 4: Conservative deduplication & suspicious record flagging
    (
        dirs_df,
        stops_df,
        schedules_df,
        checkpoints_df,
        quarantined_df,
        dq_flags_df,
        candidates_df,
    ) = validate_and_deduplicate(dirs_df, stops_df, schedules_df, checkpoints_df, logger)

    # Stage 5: Separate export of normalized tables & audit logs
    tables = {
        "routes_directions": dirs_df,
        "route_stops": stops_df,
        "trip_schedules": schedules_df,
        "trip_checkpoints": checkpoints_df,
        "quarantined_duplicates": quarantined_df,
        "commented_records_archive": commented_df,
        "dq_flags": dq_flags_df,
        "stop_variant_candidates": candidates_df,
    }
    exported = export_cleaned_outputs(out_dir, tables, logger)

    return {
        "tables": tables,
        "exported_paths": exported,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the reproducible KolTransit data-cleaning pipeline."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Destination directory for cleaned CSVs and transformation logs.",
    )
    args = parser.parse_args()
    result = run_pipeline(output_dir=args.output_dir)
    tables = result["tables"]
    print(f"Pipeline completed. Outputs written to: {args.output_dir}")
    for name, df in tables.items():
        print(f"  - {name}.csv: {len(df)} rows, {len(df.columns)} cols")


if __name__ == "__main__":
    main()

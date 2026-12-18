"""Export module writing cleaned normalized datasets separately from raw sources."""

from pathlib import Path
from typing import Dict

import pandas as pd

from pipeline.logger import TransformationLogger


def export_cleaned_outputs(
    output_dir: Path,
    tables: Dict[str, pd.DataFrame],
    logger: TransformationLogger,
) -> Dict[str, Path]:
    """Write all cleaned CSV tables and audit artifacts into a separate output directory."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    exported_paths: Dict[str, Path] = {}
    for table_name, df in tables.items():
        csv_path = out_dir / f"{table_name}.csv"
        df.to_csv(csv_path, index=False, encoding="utf-8")
        exported_paths[table_name] = csv_path
        logger.log_step(
            stage="export",
            action="write_csv",
            description=f"Exported '{table_name}' to {csv_path.name}",
            rows_before=len(df),
            rows_after=len(df),
            affected_count=len(df),
            metadata={"path": str(csv_path), "columns": list(df.columns)},
        )

    log_path = logger.save()
    exported_paths["transformation_log"] = log_path
    return exported_paths

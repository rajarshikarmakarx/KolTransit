"""Read-only extraction of active JS array records and commented-out lines."""

import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from pipeline.logger import TransformationLogger


def _eval_js_array(var_name: str, file_path: Path) -> List[str]:
    """Evaluate a JS file in an isolated Node VM and return the target array."""
    node_script = (
        "const fs = require('fs');"
        "const vm = require('vm');"
        f"const code = fs.readFileSync({json.dumps(str(file_path))}, 'utf8');"
        "const sandbox = {};"
        "vm.runInNewContext(code, sandbox);"
        f"const arr = sandbox[{json.dumps(var_name)}];"
        "if (!Array.isArray(arr)) { throw new Error('Expected array variable: ' + "
        f"{json.dumps(var_name)}); }}"
        "console.log(JSON.stringify(arr));"
    )
    output = subprocess.check_output(["node", "-e", node_script], text=True)
    records = json.loads(output)
    return records


def _scan_line_map(file_path: Path) -> Tuple[List[int], List[Dict[str, object]]]:
    """Map active JS element lines and extract commented-out records separately."""
    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    active_lines: List[int] = []
    commented_items: List[Dict[str, object]] = []
    in_block = False

    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if in_block:
            is_end = "*/" in stripped
            # Record non-structural content lines inside block comments
            if stripped and stripped not in ("*/",) and not stripped.startswith("var "):
                commented_items.append({
                    "source_file": file_path.stem,
                    "source_line": line_no,
                    "comment_type": "block_comment_record" if stripped.startswith('"') else "block_comment_other",
                    "raw_text": stripped.rstrip(",").strip('"') if stripped.startswith('"') else stripped,
                })
            if is_end:
                in_block = False
            continue

        if stripped.startswith("/*"):
            if "*/" not in stripped[2:]:
                in_block = True
            continue

        if stripped.startswith("//"):
            body = stripped[2:].strip()
            # Distinguish commented-out route strings from section headers
            is_record = '"' in body
            if is_record:
                m = re.search(r'"(.*)"', body)
                cleaned_text = m.group(1) if m else body
            else:
                cleaned_text = body
            commented_items.append({
                "source_file": file_path.stem,
                "source_line": line_no,
                "comment_type": "line_comment_record" if is_record else "section_header",
                "raw_text": cleaned_text,
            })
            continue

        if stripped.startswith('"') or stripped.startswith("'"):
            active_lines.append(line_no)

    return active_lines, commented_items


def extract_all_sources(
    raw_files: Dict[str, Path], logger: TransformationLogger
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Read all JS source files without modifying originals and return raw & commented DataFrames."""
    active_rows: List[Dict[str, object]] = []
    comment_rows: List[Dict[str, object]] = []

    for source_name, path in raw_files.items():
        records = _eval_js_array(source_name, path)
        active_lines, commented = _scan_line_map(path)

        if len(records) != len(active_lines):
            raise ValueError(
                f"Line mapping mismatch in {path.name}: {len(records)} JS elements vs "
                f"{len(active_lines)} active string lines"
            )

        for line_no, raw_rec in zip(active_lines, records):
            if not isinstance(raw_rec, str):
                raise TypeError(f"Non-string record in {source_name} L{line_no}: {type(raw_rec)}")
            active_rows.append({
                "record_uid": f"{source_name}:L{line_no:04d}",
                "source_file": source_name,
                "source_line": line_no,
                "raw_record": raw_rec,
            })

        comment_rows.extend(commented)
        logger.log_step(
            stage="extract",
            action="load_js_source",
            description=f"Extracted active records and comments from {path.name} (read-only)",
            rows_before=0,
            rows_after=len(records),
            affected_count=len(records),
            metadata={
                "source_file": path.name,
                "commented_items_archived": len(commented),
            },
        )

    raw_df = pd.DataFrame(active_rows)
    raw_df["source_line"] = raw_df["source_line"].astype("Int64")

    commented_df = pd.DataFrame(comment_rows)
    if not commented_df.empty:
        commented_df["source_line"] = commented_df["source_line"].astype("Int64")

    logger.log_step(
        stage="extract",
        action="combine_sources",
        description="Combined active JS records across all 4 source files",
        rows_before=len(raw_df),
        rows_after=len(raw_df),
        affected_count=len(raw_df),
        metadata={"total_comment_lines_archived": len(commented_df)},
    )
    return raw_df, commented_df

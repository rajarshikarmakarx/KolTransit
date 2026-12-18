"""Structured transformation logger writing both JSON audit logs and human-readable logs."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class TransformationLogger:
    """Records every pipeline step, transformation count, and sample diff."""

    def __init__(self, log_dir: Path) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.run_started_at = datetime.now(timezone.utc).isoformat()
        self.events: List[Dict[str, Any]] = []
        self.rules: Dict[str, Any] = {}

        self._logger = logging.getLogger("koltransit_pipeline")
        self._logger.setLevel(logging.INFO)
        for existing in list(self._logger.handlers):
            existing.close()
            self._logger.removeHandler(existing)

        self._file_handler = logging.FileHandler(self.log_dir / "pipeline.log", mode="w", encoding="utf-8")
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        self._file_handler.setFormatter(formatter)
        self._logger.addHandler(self._file_handler)

    def register_rules(self, name: str, rules: Dict[str, Any]) -> None:
        """Store documented policy rules (e.g., missing-value rules) in the JSON log."""
        self.rules[name] = rules
        self._logger.info("Registered policy ruleset '%s' (%d entries)", name, len(rules))

    def log_step(
        self,
        stage: str,
        action: str,
        description: str,
        rows_before: Optional[int] = None,
        rows_after: Optional[int] = None,
        affected_count: Optional[int] = None,
        examples: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Append a structured transformation event and emit a readable log line."""
        entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "stage": stage,
            "action": action,
            "description": description,
            "rows_before": rows_before,
            "rows_after": rows_after,
            "affected_count": affected_count,
            "examples": examples or [],
            "metadata": metadata or {},
        }
        self.events.append(entry)
        self._logger.info(
            "[%s] %s | %s (before=%s, after=%s, affected=%s)",
            stage,
            action,
            description,
            rows_before,
            rows_after,
            affected_count,
        )

    def save(self) -> Path:
        """Persist the full transformation log as formatted JSON."""
        out_path = self.log_dir / "transformation_log.json"
        payload = {
            "run_started_at": self.run_started_at,
            "run_completed_at": datetime.now(timezone.utc).isoformat(),
            "documented_rules": self.rules,
            "total_events": len(self.events),
            "events": self.events,
        }
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        self._logger.info("Transformation log written to %s", out_path)
        self._file_handler.flush()
        self._file_handler.close()
        self._logger.removeHandler(self._file_handler)
        return out_path

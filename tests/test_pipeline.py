"""Automated tests for the KolTransit reproducible data-cleaning pipeline."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from pipeline.config import RAW_FILES
from run_pipeline import run_pipeline


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestKolTransitPipeline(unittest.TestCase):
    """Integration and invariant tests for the end-to-end cleaning pipeline."""

    def test_end_to_end_pipeline_invariants_and_reproducibility(self) -> None:
        raw_hashes_before = {k: _sha256(p) for k, p in RAW_FILES.items()}

        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            res1 = run_pipeline(output_dir=Path(tmp1))
            res2 = run_pipeline(output_dir=Path(tmp2))

            # 1. Original raw JS files must remain byte-for-byte untouched
            raw_hashes_after = {k: _sha256(p) for k, p in RAW_FILES.items()}
            self.assertEqual(raw_hashes_before, raw_hashes_after)

            tables = res1["tables"]
            dirs = tables["routes_directions"]
            stops = tables["route_stops"]
            quarantined = tables["quarantined_duplicates"]
            dq_flags = tables["dq_flags"]
            checkpoints = tables["trip_checkpoints"]

            # 2. Row-accounting invariant: 1,919 active = 1,918 kept + 1 quarantined
            self.assertEqual(len(dirs) + len(quarantined), 1919)
            self.assertEqual(len(quarantined), 1)
            self.assertEqual(quarantined.loc[0, "record_uid"], "routes1:L0508")
            self.assertEqual(quarantined.loc[0, "duplicate_of_uid"], "routes1:L0505")

            # 3. Partial-match non-duplicates must NOT be deleted
            preserved_uids = set(dirs["record_uid"])
            for uid in (
                "routes1:L0541", "routes1:L1215",  # S-68 opposite loop directions
                "routes1:L0377", "routes1:L0378",  # Basirhat to Gadiara distinct corridors
                "routes1:L0035", "routes1:L0036",  # 24B vs 28 potential aliases
                "routes4:L0493", "routes4:L0502",  # Kailash 8899 distinct morning trips
            ):
                self.assertIn(uid, preserved_uids)

            # 4. Missing values follow documented non-imputing rules
            r1_returns = dirs[(dirs["source_file"] == "routes1") & (dirs["source_line"] > 677)]
            self.assertTrue(r1_returns["image_path"].isna().all())
            self.assertTrue((~r1_returns["has_image"]).all())

            coming_soon_rows = dirs[dirs["schedule_status"] == "coming_soon"]
            self.assertEqual(len(coming_soon_rows), 1479)  # 1,480 minus 1 quarantined S-30A
            self.assertTrue(coming_soon_rows["timing_clean"].isna().all())

            dhamakhali = dirs[dirs["record_uid"].isin(["routes3:L0012", "routes3:L0141"])]
            self.assertTrue(dhamakhali["operator_name"].isna().all())

            # 5. Suspicious records are flagged, never silently deleted
            self.assertIn("routes1:L0719", preserved_uids)
            flags_by_uid = dq_flags.groupby("record_uid")["flag_code"].apply(set).to_dict()
            self.assertIn("SCRAMBLED_BIDIRECTIONAL_PAIR", flags_by_uid["routes1:L0719"])
            self.assertIn("CHRONOLOGICAL_BACKWARD_TIME", flags_by_uid["routes4:L0005"])
            self.assertIn("CHAINED_RETURN_LEG", flags_by_uid["routes4:L0047"])
            self.assertIn("UNPARSEABLE_CHECKPOINT", flags_by_uid["routes4:L0231"])
            self.assertIn("NON_ENGLISH_TIME_TYPO", flags_by_uid["routes1:L0870"])
            self.assertIn("UNICODE_ITALIC_TEXT", flags_by_uid["routes3:L0056"])
            self.assertIn("EMPTY_STOP_TOKEN", flags_by_uid["routes1:L0316"])

            # Verify CHAINED_RETURN_LEG does not false-positive on intermediate hub halts
            chained_uids = {u for u, fset in flags_by_uid.items() if "CHAINED_RETURN_LEG" in fset}
            self.assertEqual(chained_uids, {"routes4:L0047"})

            # 6. Stop syntactic cleanup preserved raw vs standardized lineage
            ilambazar_rows = stops[stops["record_uid"] == "routes3:L0056"]
            self.assertIn("Ilambazar", set(ilambazar_rows["stop_name_standardized"]))
            self.assertIn("𝘐𝘭𝘢𝘮𝘣𝘢𝘻𝘢𝘳", set(ilambazar_rows["stop_name_raw"]))

            # 7. Checkpoints table retains routes4 backward times flagged rather than guessed
            l5_cps = checkpoints[checkpoints["record_uid"] == "routes4:L0005"]
            self.assertTrue(
                l5_cps["checkpoint_flags"].fillna("").str.contains("CHRONOLOGICAL_BACKWARD_TIME").any()
            )

            # 8. Transformation log exists and records all stages + rules
            log_path = Path(tmp1) / "logs" / "transformation_log.json"
            self.assertTrue(log_path.exists())
            log_data = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertIn("missing_value_rules", log_data["documented_rules"])
            stages = {ev["stage"] for ev in log_data["events"]}
            self.assertEqual(stages, {"extract", "parse", "standardize", "validate", "export"})

            # 9. Deterministic reproducibility across independent runs
            for name in tables:
                csv1 = (Path(tmp1) / f"{name}.csv").read_bytes()
                csv2 = (Path(tmp2) / f"{name}.csv").read_bytes()
                self.assertEqual(csv1, csv2, f"Non-deterministic CSV output for {name}")


if __name__ == "__main__":
    unittest.main()

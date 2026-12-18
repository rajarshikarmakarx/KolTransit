"""Conservative duplicate handling, suspicious record flagging, and variant candidate detection."""

import hashlib
import re
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

from pipeline.config import ROUTES_DIRECTIONS_DTYPES
from pipeline.logger import TransformationLogger


def _make_flag(
    uid: str, source_file: str, source_line: int, severity: str, flag_code: str, detail: str
) -> Dict[str, Any]:
    return {
        "record_uid": uid,
        "source_file": source_file,
        "source_line": source_line,
        "severity": severity,
        "flag_code": flag_code,
        "detail": detail,
    }


def _severity_for_parse_flag(code: str) -> str:
    if code in (
        "MISSING_VIA_BLOCK",
        "EMPTY_STOP_TOKEN",
        "CHRONOLOGICAL_BACKWARD_TIME",
        "UNPARSEABLE_CHECKPOINT",
        "INVALID_TIME_VALUE",
        "NON_ENGLISH_TIME_TYPO",
        "MALFORMED_TIME_SEPARATOR",
        "CHAINED_RETURN_LEG",
        "MISSING_AMPM_QUALIFIER",
    ):
        return "ERROR"
    if code in (
        "MISSING_CHECKPOINT_COMMA",
        "MISSING_CHECKPOINT_ROLE",
        "GLUED_CHECKPOINT_ROLE",
        "ZERO_MINUTE_INTERSTOP_LEG",
        "EXTREME_LEG_DURATION_GT_4H",
        "CONTAINS_NBSP_0xA0",
        "IMPLICIT_24H_DOT_TIME_FORMAT",
        "SHORTHAND_SHARED_SUFFIX_TIMES",
    ):
        return "WARNING"
    return "INFO"


def validate_and_deduplicate(
    dirs_df: pd.DataFrame,
    stops_df: pd.DataFrame,
    schedules_df: pd.DataFrame,
    checkpoints_df: pd.DataFrame,
    logger: TransformationLogger,
) -> Tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
]:
    """Conservatively quarantine exact duplicates and flag all suspicious records without deleting."""
    dirs = dirs_df.copy()
    stops = stops_df.copy()
    schedules = schedules_df.copy()
    checkpoints = checkpoints_df.copy()

    # 1. Conservative Exact Deduplication (exact raw_record or exact whitespace/case-normalized match)
    dirs["norm_raw_tmp"] = dirs["raw_record"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip().str.lower()
    dup_mask = dirs.duplicated(subset=["norm_raw_tmp"], keep="first")

    quarantined_list: List[Dict[str, Any]] = []
    if dup_mask.any():
        first_lookup = (
            dirs[~dup_mask]
            .drop_duplicates(subset=["norm_raw_tmp"])
            .set_index("norm_raw_tmp")["record_uid"]
            .to_dict()
        )
        for row in dirs[dup_mask].itertuples(index=False):
            quarantined_list.append({
                "record_uid": row.record_uid,
                "duplicate_of_uid": first_lookup[row.norm_raw_tmp],
                "source_file": row.source_file,
                "source_line": int(row.source_line),
                "dedup_reason": "EXACT_NORMALIZED_RECORD_MATCH",
                "raw_record": row.raw_record,
            })

    quarantined_df = pd.DataFrame(quarantined_list)
    if not quarantined_df.empty:
        quarantined_df["source_line"] = quarantined_df["source_line"].astype("Int64")

    rows_before_dedup = len(dirs)
    kept_uids: Set[str] = set(dirs.loc[~dup_mask, "record_uid"].tolist())
    dirs = dirs.loc[~dup_mask].drop(columns=["norm_raw_tmp"]).reset_index(drop=True)
    stops = stops[stops["record_uid"].isin(kept_uids)].reset_index(drop=True)
    if not schedules.empty:
        schedules = schedules[schedules["record_uid"].isin(kept_uids)].reset_index(drop=True)
    if not checkpoints.empty:
        checkpoints = checkpoints[checkpoints["record_uid"].isin(kept_uids)].reset_index(drop=True)

    logger.log_step(
        stage="validate",
        action="quarantine_exact_duplicates",
        description="Quarantined exact duplicate records while preserving partial-match variants",
        rows_before=rows_before_dedup,
        rows_after=len(dirs),
        affected_count=len(quarantined_df),
        examples=[
            {"quarantined": q["record_uid"], "duplicate_of": q["duplicate_of_uid"]}
            for q in quarantined_list
        ],
    )

    # Track per-record flags in a normalized dq_flags list
    dq_records: List[Dict[str, Any]] = []
    uid_flags: Dict[str, Set[str]] = defaultdict(set)

    def add_flag(uid: str, sfile: str, sline: int, sev: str, code: str, detail: str) -> None:
        uid_flags[uid].add(code)
        dq_records.append(_make_flag(uid, sfile, sline, sev, code, detail))

    uid_meta = {
        r.record_uid: (r.source_file, int(r.source_line))
        for r in dirs[["record_uid", "source_file", "source_line"]].itertuples(index=False)
    }

    # 2. Import parser flags into normalized dq_flags
    for r in dirs.itertuples(index=False):
        if pd.notna(r.parse_flags) and str(r.parse_flags):
            for code in str(r.parse_flags).split("|"):
                add_flag(
                    r.record_uid, r.source_file, int(r.source_line),
                    _severity_for_parse_flag(code), code, f"Parser detected {code}",
                )

    # 3. Missing operator / bus ID checks
    for r in dirs.itertuples(index=False):
        if r.source_file == "routes3" and pd.isna(r.operator_name):
            add_flag(
                r.record_uid, r.source_file, int(r.source_line),
                "WARNING", "MISSING_OPERATOR_TAG",
                f"Expected (SBSTC) operator tag missing in '{r.direction_title_raw}'",
            )
        if r.source_file == "routes4":
            if int(r.bus_number_count) == 0:
                add_flag(
                    r.record_uid, r.source_file, int(r.source_line),
                    "INFO", "MISSING_BUS_ID",
                    f"No 4-digit bus ID present in prefix '{r.route_key_raw}'",
                )
            elif int(r.bus_number_count) > 1:
                add_flag(
                    r.record_uid, r.source_file, int(r.source_line),
                    "INFO", "MULTI_BUS_RECORD",
                    f"Multiple bus IDs packed into one record: {r.bus_number_all}",
                )

    # 4. Stop-level anomalies: Unicode italics, stray punctuation, consecutive & backtracking duplicates
    for uid, grp in stops.groupby("record_uid", sort=False):
        sfile, sline = uid_meta[uid]
        raw_list = grp["stop_name_raw"].tolist()
        std_list = grp["stop_name_standardized"].tolist()

        for raw_st, clean_st in zip(raw_list, grp["stop_name_clean"].tolist()):
            if raw_st != clean_st:
                if any(ord(c) > 127 for c in raw_st):
                    add_flag(uid, sfile, sline, "WARNING", "UNICODE_ITALIC_TEXT", f"Non-ASCII stop text '{raw_st}' -> '{clean_st}'")
                elif raw_st.startswith(".") or raw_st.endswith("|"):
                    add_flag(uid, sfile, sline, "WARNING", "STRAY_STOP_PUNCTUATION", f"Stray punctuation in stop '{raw_st}' -> '{clean_st}'")
                else:
                    add_flag(uid, sfile, sline, "INFO", "EXTRA_WHITESPACE_IN_STOP", f"Normalized internal whitespace in stop '{raw_st}' -> '{clean_st}'")

        # Consecutive duplicate stops
        for idx in range(len(std_list) - 1):
            if std_list[idx].lower() == std_list[idx + 1].lower():
                add_flag(
                    uid, sfile, sline, "ERROR", "CONSECUTIVE_DUPLICATE_STOP",
                    f"Consecutive duplicate stop '{std_list[idx]}' at positions {idx+1}-{idx+2}",
                )

        # Non-consecutive duplicate stops (excluding valid circular terminal repeat first==last)
        seen_pos: Dict[str, int] = {}
        for idx, st_name in enumerate(std_list):
            key = st_name.lower()
            if key in seen_pos and seen_pos[key] != idx - 1:
                is_circular_end = (seen_pos[key] == 0 and idx == len(std_list) - 1)
                if not is_circular_end:
                    add_flag(
                        uid, sfile, sline, "WARNING", "BACKTRACK_DUPLICATE_STOP",
                        f"Stop '{st_name}' repeated non-consecutively at positions {seen_pos[key]+1} and {idx+1}",
                    )
            seen_pos[key] = idx

    # 5. Identical stop-sequence grouping & potential route aliases
    stop_tuple_map = (
        stops.sort_values(["record_uid", "stop_seq"])
        .groupby("record_uid")["stop_name_standardized"]
        .apply(lambda s: tuple(x.lower() for x in s))
        .to_dict()
    )

    group_key_by_uid: Dict[str, str] = {}
    same_stops_buckets: Dict[Tuple[str, Tuple[str, ...]], List[str]] = defaultdict(list)
    for uid, stup in stop_tuple_map.items():
        sfile = uid_meta[uid][0]
        digest = hashlib.md5(("|".join(stup)).encode("utf-8")).hexdigest()[:10]
        group_key_by_uid[uid] = f"{sfile}:{digest}"
        same_stops_buckets[(sfile, stup)].append(uid)

    dirs["identical_stops_group_id"] = dirs["record_uid"].map(group_key_by_uid).astype("string")

    uid_tier = dirs.set_index("record_uid")["service_tier"].to_dict()
    alias_uids: Set[str] = set()
    for (sfile, _stup), uids in same_stops_buckets.items():
        if len(uids) > 1:
            # Flag as potential alias if >=2 routes in the same file & same service_tier have identical stops
            by_tier: Dict[str, List[str]] = defaultdict(list)
            for u in uids:
                by_tier[str(uid_tier.get(u, ""))].append(u)
            for tier, tier_uids in by_tier.items():
                if len(tier_uids) > 1:
                    for u in tier_uids:
                        alias_uids.add(u)
                        sf, sl = uid_meta[u]
                        others = [x for x in tier_uids if x != u]
                        add_flag(
                            u, sf, sl, "INFO", "POTENTIAL_ROUTE_ALIAS",
                            f"Identical stops and tier '{tier}' shared with {others}",
                        )

    dirs["potential_alias_flag"] = dirs["record_uid"].isin(alias_uids).astype("boolean")

    # 6. Route-code collision flag (routes1: same route_code across distinct OD corridors)
    code_ods: Dict[str, Set[Tuple[str, str]]] = defaultdict(set)
    for r in dirs.itertuples(index=False):
        if pd.notna(r.route_code) and pd.notna(r.origin_parsed) and pd.notna(r.destination_parsed):
            od_pair = tuple(sorted([str(r.origin_parsed).lower(), str(r.destination_parsed).lower()]))
            code_ods[str(r.route_code).lower()].add(od_pair)

    colliding_codes = {k for k, v in code_ods.items() if len(v) > 1}
    prefix_collision_uids: Set[str] = set()
    for r in dirs.itertuples(index=False):
        if pd.notna(r.route_code) and str(r.route_code).lower() in colliding_codes:
            prefix_collision_uids.add(r.record_uid)
            add_flag(
                r.record_uid, r.source_file, int(r.source_line),
                "INFO", "ROUTE_CODE_COLLISION",
                f"Route code '{r.route_code}' maps to multiple distinct corridors in {r.source_file}",
            )
    dirs["prefix_collision_flag"] = dirs["record_uid"].isin(prefix_collision_uids).astype("boolean")

    # 7. Bus ID collision flag in routes4 (same 4-digit ID across distinct operator/corridors)
    bus_prefix_map: Dict[str, Set[str]] = defaultdict(set)
    for r in dirs[dirs["source_file"] == "routes4"].itertuples(index=False):
        if pd.notna(r.bus_number_all):
            clean_pref = re.sub(r"\s+", " ", str(r.route_key_raw).strip().lower())
            for bnum in str(r.bus_number_all).split(", "):
                bus_prefix_map[bnum].add(clean_pref)

    colliding_buses = {b for b, pset in bus_prefix_map.items() if len(pset) > 1}
    bus_collision_uids: Set[str] = set()
    for r in dirs[dirs["source_file"] == "routes4"].itertuples(index=False):
        if pd.notna(r.bus_number_all):
            bnums = str(r.bus_number_all).split(", ")
            hits = [b for b in bnums if b in colliding_buses]
            if hits:
                bus_collision_uids.add(r.record_uid)
                add_flag(
                    r.record_uid, r.source_file, int(r.source_line),
                    "WARNING", "BUS_ID_COLLISION",
                    f"Bus number(s) {hits} appear under multiple operators/corridors",
                )
    dirs["bus_id_collision_flag"] = dirs["record_uid"].isin(bus_collision_uids).astype("boolean")

    # 8. Endpoint mismatches & botched bidirectional reversals
    for r in dirs.itertuples(index=False):
        if pd.notna(r.origin_parsed) and pd.notna(r.first_stop):
            orig_l = str(r.origin_parsed).lower()
            fs_l = str(r.first_stop).lower()
            if orig_l not in fs_l and fs_l not in orig_l:
                # Distinguish 'Kolkata' -> 'Esplanade' terminus convention from genuine errors
                if orig_l == "kolkata" and "esplanade" in fs_l:
                    pass
                else:
                    add_flag(
                        r.record_uid, r.source_file, int(r.source_line),
                        "WARNING", "ORIGIN_STOP_MISMATCH",
                        f"Title origin '{r.origin_parsed}' mismatches first stop '{r.first_stop}'",
                    )
        if pd.notna(r.destination_parsed) and pd.notna(r.last_stop):
            dest_l = str(r.destination_parsed).lower()
            ls_l = str(r.last_stop).lower()
            if dest_l not in ls_l and ls_l not in dest_l:
                if dest_l == "kolkata" and "esplanade" in ls_l:
                    pass
                else:
                    add_flag(
                        r.record_uid, r.source_file, int(r.source_line),
                        "WARNING", "DESTINATION_STOP_MISMATCH",
                        f"Title destination '{r.destination_parsed}' mismatches last stop '{r.last_stop}'",
                    )

    # Check scrambled reversal pairs (same file, same route_code, count==2, non-circular, identical endpoints)
    non_circ = dirs[~dirs["is_circular"] & dirs["route_code"].notna()]
    for (sfile, rcode), grp in non_circ.groupby(["source_file", "route_code"]):
        if len(grp) == 2:
            a, b = grp.iloc[0], grp.iloc[1]
            if (
                pd.notna(a["first_stop"]) and pd.notna(b["first_stop"])
                and str(a["first_stop"]).lower() == str(b["first_stop"]).lower()
                and str(a["last_stop"]).lower() == str(b["last_stop"]).lower()
            ):
                for row_item in (a, b):
                    add_flag(
                        row_item["record_uid"], sfile, int(row_item["source_line"]),
                        "ERROR", "SCRAMBLED_BIDIRECTIONAL_PAIR",
                        f"Route '{rcode}' outbound/return pair has non-reversed endpoints ({a['first_stop']} -> {a['last_stop']})",
                    )

    # 9. Shared image paths & image filename mismatches
    img_counts = dirs[dirs["has_image"]].groupby(["source_file", "image_path"])["record_uid"].apply(list)
    for (sfile, img_p), uids in img_counts.items():
        if len(uids) > 1:
            for u in uids:
                add_flag(
                    u, sfile, uid_meta[u][1], "INFO", "SHARED_IMAGE_PATH",
                    f"Image '{img_p}' is shared across {len(uids)} active records",
                )

    for r in dirs[dirs["has_image"]].itertuples(index=False):
        img_s = str(r.image_path)
        if "_to_" in img_s.lower() and pd.notna(r.destination_parsed):
            base = img_s.split("/")[-1].rsplit(".", 1)[0].lower()
            parts = base.split("_to_")
            if len(parts) == 2:
                img_dest = re.sub(r"_\d+$", "", parts[1]).replace("_", " ")
                title_l = str(r.direction_title_clean).lower()
                if img_dest not in title_l and img_dest not in str(r.route_key_raw).lower():
                    add_flag(
                        r.record_uid, r.source_file, int(r.source_line),
                        "WARNING", "IMAGE_FILENAME_MISMATCH",
                        f"Image filename '{img_s}' mismatches route title '{r.direction_title_clean}'",
                    )

    # 10. routes4 checkpoint stop-name membership check against [via:...]
    if not checkpoints.empty:
        for uid, cp_grp in checkpoints.groupby("record_uid", sort=False):
            via_set = {s.lower() for s in stop_tuple_map.get(uid, ())}
            sfile, sline = uid_meta[uid]
            for cp in cp_grp.itertuples(index=False):
                if pd.isna(cp.stop_name_standardized) or (pd.notna(cp.checkpoint_flags) and "UNPARSEABLE_CHECKPOINT" in str(cp.checkpoint_flags)):
                    continue
                sn_l = str(cp.stop_name_standardized).lower()
                if not any(sn_l in v or v in sn_l for v in via_set):
                    add_flag(
                        uid, sfile, sline, "WARNING", "CHECKPOINT_STOP_NOT_IN_VIA",
                        f"Schedule stop '{cp.stop_name_standardized}' not found in [via:] list",
                    )

    # 11. Attach summary flag columns to directions table
    dirs["dq_flags"] = dirs["record_uid"].map(
        lambda u: "|".join(sorted(uid_flags[u])) if uid_flags.get(u) else pd.NA
    ).astype("string")
    dirs["dq_flag_count"] = dirs["record_uid"].map(lambda u: len(uid_flags.get(u, ()))).astype("Int64")
    dirs["is_suspicious"] = (dirs["dq_flag_count"] > 0).astype("boolean")

    # Drop temporary parser helper column and enforce column order & dtypes
    if "parse_flags" in dirs.columns:
        dirs = dirs.drop(columns=["parse_flags"])
    if "first_stop_raw" in dirs.columns:
        dirs = dirs.drop(columns=["first_stop_raw", "last_stop_raw"])

    ordered_cols = list(ROUTES_DIRECTIONS_DTYPES.keys())
    dirs = dirs[ordered_cols].copy()
    for col, dtype in ROUTES_DIRECTIONS_DTYPES.items():
        dirs[col] = dirs[col].astype(dtype)

    dq_flags_df = pd.DataFrame(dq_records)
    if not dq_flags_df.empty:
        dq_flags_df["source_line"] = dq_flags_df["source_line"].astype("Int64")
        dq_flags_df = dq_flags_df.drop_duplicates().sort_values(["source_file", "source_line", "flag_code"]).reset_index(drop=True)

    # 12. Build unmerged high-similarity stop spelling candidates for human review
    stop_freq = stops["stop_name_standardized"].value_counts().to_dict()
    unique_stops = sorted(stop_freq.keys())
    buckets: Dict[str, List[str]] = defaultdict(list)
    for st in unique_stops:
        clean_alpha = re.sub(r"[^a-z]", "", st.lower())
        if len(clean_alpha) >= 4:
            buckets[clean_alpha[:3]].append(st)

    candidates: List[Dict[str, Any]] = []
    seen_pairs: Set[Tuple[str, str]] = set()
    for blist in buckets.values():
        for i in range(len(blist)):
            for j in range(i + 1, len(blist)):
                a, b = blist[i], blist[j]
                al, bl = a.lower(), b.lower()
                if al == bl:
                    continue
                if re.sub(r"\d+", "", al) == re.sub(r"\d+", "", bl):
                    continue
                if abs(len(al) - len(bl)) > 3:
                    continue
                ratio = SequenceMatcher(None, al, bl).ratio()
                if ratio >= 0.87:
                    pair = (min(a, b), max(a, b))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        candidates.append({
                            "stop_a": pair[0],
                            "count_a": int(stop_freq[pair[0]]),
                            "stop_b": pair[1],
                            "count_b": int(stop_freq[pair[1]]),
                            "similarity_ratio": round(ratio, 4),
                        })

    candidates_df = pd.DataFrame(candidates)
    if not candidates_df.empty:
        candidates_df = candidates_df.sort_values(["similarity_ratio", "count_a"], ascending=[False, False]).reset_index(drop=True)
        candidates_df["count_a"] = candidates_df["count_a"].astype("Int64")
        candidates_df["count_b"] = candidates_df["count_b"].astype("Int64")

    logger.log_step(
        stage="validate",
        action="flag_suspicious_records",
        description="Validated records, flagged suspicious entries without deleting, and extracted stop variant candidates",
        rows_before=len(dirs),
        rows_after=len(dirs),
        affected_count=int(dirs["is_suspicious"].sum()),
        metadata={
            "total_dq_flags_emitted": len(dq_flags_df),
            "suspicious_records": int(dirs["is_suspicious"].sum()),
            "clean_records": int((~dirs["is_suspicious"]).sum()),
            "unmerged_stop_variant_candidates": len(candidates_df),
        },
    )

    return dirs, stops, schedules, checkpoints, quarantined_df, dq_flags_df, candidates_df

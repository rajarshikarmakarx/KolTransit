"""Structural parser splitting flat encoded strings into normalized tables."""

import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from pipeline.config import AGENCY_TAGS, BOARD_COLORS
from pipeline.logger import TransformationLogger

VIA_PATTERN = re.compile(r"\[\s*via\s*:(.*?)\]", re.IGNORECASE | re.DOTALL)
CHECKPOINT_PATTERN = re.compile(
    r"^\s*(.+?)\s+(Dep\.?|Arr\.?)?\s*([–\-])\s*(\d{1,2})([.:])(\d{2})\s*(am|pm)?\s*$",
    re.IGNORECASE,
)


def _to_24h_and_minutes(hour_s: str, min_s: str, ampm: Optional[str]) -> Tuple[Optional[str], Optional[int]]:
    """Convert parsed hour/minute/ampm tokens to ('HH:MM', minutes_since_midnight)."""
    hour = int(hour_s)
    minute = int(min_s) if min_s else 0
    if minute < 0 or minute > 59:
        return None, None
    if ampm:
        ap = ampm.lower()
        if hour < 1 or hour > 12:
            return None, None
        if ap == "am":
            hour_24 = 0 if hour == 12 else hour
        else:
            hour_24 = 12 if hour == 12 else hour + 12
    else:
        if hour < 0 or hour > 23:
            return None, None
        hour_24 = hour
    return f"{hour_24:02d}:{minute:02d}", hour_24 * 60 + minute


def _extract_prefix_and_title_metadata(
    source_file: str, prefix_raw: str, title_raw: str
) -> Dict[str, Any]:
    """Parse route code, operator, service tier, board color, bus numbers, and origin/destination."""
    prefix = prefix_raw.strip()
    title = title_raw.strip()

    operator_name: Optional[str] = None
    service_tier = "ordinary"
    board_color: Optional[str] = None
    route_code: Optional[str] = None
    route_qualifier: Optional[str] = None
    bus_numbers: List[str] = []

    # 1. Extract operator tag from title parentheses when explicitly present
    for tag in AGENCY_TAGS:
        if re.search(rf"\(\s*{tag}\s*\)", title, re.IGNORECASE):
            operator_name = tag
            break

    # 2. Extract board color tags in routes1 (e.g., 211 / 211A / 211B)
    for key_lower, label in BOARD_COLORS.items():
        if re.search(rf"\(\s*{re.escape(key_lower)}\s*\)", title, re.IGNORECASE):
            board_color = label
            break

    # 3. Extract service tier conservatively from explicit prefixes/keywords
    combined_meta = f"{prefix} {title}"
    if re.search(r"\bAC\s+Rocket\s+Premium\b", combined_meta, re.IGNORECASE):
        service_tier = "ac_rocket_premium"
    elif re.search(r"\bAC\s+Rocket\b", combined_meta, re.IGNORECASE):
        service_tier = "ac_rocket"
    elif re.search(r"\bAC\s+Premium\b", combined_meta, re.IGNORECASE):
        service_tier = "ac_premium"
    elif re.search(r"\bAC\s+CNG\b", combined_meta, re.IGNORECASE):
        service_tier = "ac_cng"
    elif re.search(r"\bRocket(\s+Service)?\b", combined_meta, re.IGNORECASE):
        service_tier = "rocket"
    elif re.search(r"\(\s*Mini\s*\)", title, re.IGNORECASE):
        service_tier = "mini"
    elif re.search(r"\(\s*Shuttle\s*\)", title, re.IGNORECASE):
        service_tier = "shuttle"
    elif re.search(r"^(AC|ACT|ACS|VS|V)-", prefix, re.IGNORECASE):
        service_tier = "ac"
    elif re.search(r"^(E|BE)-", prefix, re.IGNORECASE):
        service_tier = "express"
    elif re.search(r"\bSpl\b", prefix, re.IGNORECASE):
        service_tier = "special"

    # 4. Extract route_code / operator / bus numbers per file convention
    if source_file == "routes1":
        if " to " not in prefix.lower():
            route_code = prefix
    elif source_file == "routes4":
        # Check for trailing 4-digit bus ID(s): e.g. '0035', '7004 and 3204'
        bus_numbers = re.findall(r"\b\d{4}\b", prefix)
        # Extract operator substring preceding the corridor '<Origin> to <Dest>'
        prefix_no_bus = re.sub(r"(?:\s+\d{4}(?:\s+and\s+\d{4})?)\s*$", "", prefix).strip()
        prefix_no_bus = re.sub(r"\s+67D$", "", prefix_no_bus).strip()
        # Separate known leading operator name if corridor follows
        m_op = re.match(
            r"^(SBSTC|Maharaj/Nabarupa|Baba\s+Taraknath|Maa\s+Kokondeshwari|Maa\s+Jagadhatri|"
            r"Maa\s+Manasa|Maa\s+Bhawani|Maa\s+Jahura|Maa\s+Laxmi|Maa\s+Sarada|"
            r"Joy\s+Maa\s+Tara|Joy\s+Mata\s+Di|Tanveer\s+Line|Radha\s+Damodar|"
            r"Akash\s+Bangla|Sonar\s+Tori|Devi\s+Laxmi|Devi\s+Parul|New\s+Nabarupa|"
            r"Dada\s+Bhai|Jugal\s+Smriti|Md\s+Labib|Nasrin\s+Nargis|Pather\s+Dabi|"
            r"Pather\s+Sathi|Ram\s+Krishna|Tara\s+Maa|The\s+Popular|"
            r"[A-Za-z]+)\s+(.+?\s+to\s+.+?)$",
            prefix_no_bus,
            re.IGNORECASE,
        )
        if m_op:
            operator_name = m_op.group(1).strip()
        if "67D" in prefix:
            route_code = "67D"

    # 5. Extract route qualifiers like (Via Dunlop), (Salt Lake version), (No Bata), etc.
    all_parens = re.findall(r"\(([^)]+)\)", title)
    qualifiers = []
    for p_txt in all_parens:
        low = p_txt.strip().lower()
        if low in {t.lower() for t in AGENCY_TAGS} or low in BOARD_COLORS:
            continue
        if low in {"mini", "shuttle", "ac cng", "circular"}:
            continue
        qualifiers.append(p_txt.strip())
    via_phrase = re.search(r"\bvia\s+([^()]+?)(?:\(|$)", title, re.IGNORECASE)
    if via_phrase:
        q_via = via_phrase.group(1).strip()
        # Strip trailing service words accidentally captured after 'via ...'
        q_via = re.sub(r"\b(AC\s+Premium)\b", "", q_via, flags=re.IGNORECASE).strip()
        if q_via:
            qualifiers.append(f"via {q_via}")
    if qualifiers:
        route_qualifier = "; ".join(dict.fromkeys(qualifiers))

    # 6. Extract origin and destination from direction title
    clean_for_od = re.sub(r"\([^)]*\)", "", title)
    clean_for_od = re.sub(r"\bvia\b.*$", "", clean_for_od, flags=re.IGNORECASE)
    clean_for_od = re.sub(
        r"\bAC\s+Rocket(\s+Premium)?\b|\bAC\s+Premium\b|\bRocket(\s+Service)?\b",
        "",
        clean_for_od,
        flags=re.IGNORECASE,
    )
    clean_for_od = re.sub(r"\s+", " ", clean_for_od).strip()
    origin_parsed: Optional[str] = None
    destination_parsed: Optional[str] = None
    m_od = re.match(r"^(.+?)\s+to\s+(.+?)$", clean_for_od, re.IGNORECASE)
    if m_od:
        origin_parsed = m_od.group(1).strip()
        destination_parsed = m_od.group(2).strip()

    is_circular = bool(
        re.search(r"\(Circular\)", title, re.IGNORECASE)
        or (
            origin_parsed
            and destination_parsed
            and origin_parsed.lower() == destination_parsed.lower()
        )
    )

    return {
        "route_code": route_code,
        "operator_name": operator_name,
        "service_tier": service_tier,
        "board_color": board_color,
        "route_qualifier": route_qualifier,
        "bus_number_primary": bus_numbers[0] if bus_numbers else None,
        "bus_number_all": ", ".join(bus_numbers) if bus_numbers else None,
        "bus_number_count": len(bus_numbers),
        "origin_parsed": origin_parsed,
        "destination_parsed": destination_parsed,
        "is_circular": is_circular,
    }


def _parse_routes4_checkpoints(
    record_uid: str, timing_str: str
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse stop-level Dep/Arr schedules from a routes4 record without guessing repairs."""
    flags: List[str] = []
    checkpoints: List[Dict[str, Any]] = []

    raw_segments = [seg.strip() for seg in timing_str.split(",") if seg.strip()]
    expanded_segments: List[str] = []

    for seg in raw_segments:
        time_hits = list(re.finditer(r"\b\d{1,2}[.:]\d{2}\s*(?:am|pm)?", seg, re.IGNORECASE))
        if len(time_hits) > 1:
            flags.append("MISSING_CHECKPOINT_COMMA")
            parts = re.split(r"(?<=\b(?:am|pm))\s+(?=[A-Z])", seg, flags=re.IGNORECASE)
            expanded_segments.extend([p.strip() for p in parts if p.strip()])
        else:
            expanded_segments.append(seg)

    prev_mins: Optional[int] = None
    prev_stop: Optional[str] = None
    seen_arr = False

    for idx, seg in enumerate(expanded_segments, start=1):
        m = CHECKPOINT_PATTERN.match(seg)
        cp_flags: List[str] = []
        if not m:
            flags.append("UNPARSEABLE_CHECKPOINT")
            cp_flags.append("UNPARSEABLE_CHECKPOINT")
            checkpoints.append({
                "record_uid": record_uid,
                "checkpoint_seq": idx,
                "checkpoint_raw": seg,
                "stop_name_raw": seg,
                "event_type": None,
                "time_raw": None,
                "time_24h": None,
                "minutes_from_midnight": None,
                "leg_duration_mins": None,
                "checkpoint_flags": "|".join(cp_flags),
            })
            continue

        stop_name, role, _dash, hh, sep, mm, ampm = m.groups()
        stop_name = stop_name.strip()
        time_raw = f"{hh}{sep}{mm}{(' ' + ampm) if ampm else ''}"

        # Handle glued suffix like 'Nabadwip RailgateDep.'
        if role is None and re.search(r"(Dep|Arr)\.?$", stop_name, re.IGNORECASE):
            m_glued = re.match(r"^(.*?)(Dep|Arr)\.?$", stop_name, re.IGNORECASE)
            if m_glued:
                stop_name = m_glued.group(1).strip()
                role = m_glued.group(2)
                cp_flags.append("GLUED_CHECKPOINT_ROLE")
                flags.append("GLUED_CHECKPOINT_ROLE")

        event_type: Optional[str] = None
        if role:
            r_clean = role.rstrip(".").upper()
            if r_clean in ("DEP", "ARR"):
                event_type = r_clean
                if role != f"{role[0].upper()}{role[1:].lower()}" or not role.endswith("."):
                    cp_flags.append("NONSTANDARD_ROLE_FORMAT")
        else:
            cp_flags.append("MISSING_CHECKPOINT_ROLE")
            flags.append("MISSING_CHECKPOINT_ROLE")

        if event_type == "ARR":
            seen_arr = True
        if seen_arr and event_type == "DEP" and idx == len(expanded_segments):
            # Ending the schedule with a departure after an arrival indicates a chained onward/return leg (e.g., L0047)
            flags.append("CHAINED_RETURN_LEG")
            cp_flags.append("CHAINED_RETURN_LEG")

        time_24h, mins = _to_24h_and_minutes(hh, mm, ampm)
        if time_24h is None:
            cp_flags.append("INVALID_TIME_VALUE")
            flags.append("INVALID_TIME_VALUE")

        leg_dur: Optional[int] = None
        if prev_mins is not None and mins is not None:
            leg_dur = mins - prev_mins
            if leg_dur < 0:
                cp_flags.append("CHRONOLOGICAL_BACKWARD_TIME")
                flags.append("CHRONOLOGICAL_BACKWARD_TIME")
            elif leg_dur == 0 and prev_stop and stop_name.lower() != prev_stop.lower():
                cp_flags.append("ZERO_MINUTE_INTERSTOP_LEG")
                flags.append("ZERO_MINUTE_INTERSTOP_LEG")
            elif leg_dur > 240:
                cp_flags.append("EXTREME_LEG_DURATION_GT_4H")
                flags.append("EXTREME_LEG_DURATION_GT_4H")

        if mins is not None:
            prev_mins = mins
        prev_stop = stop_name

        checkpoints.append({
            "record_uid": record_uid,
            "checkpoint_seq": idx,
            "checkpoint_raw": seg,
            "stop_name_raw": stop_name,
            "event_type": event_type,
            "time_raw": time_raw,
            "time_24h": time_24h,
            "minutes_from_midnight": mins,
            "leg_duration_mins": leg_dur,
            "checkpoint_flags": "|".join(sorted(set(cp_flags))) if cp_flags else None,
        })

    return checkpoints, sorted(set(flags))


def _parse_summary_schedule(record_uid: str, timing_str: str) -> Tuple[Dict[str, Any], List[str]]:
    """Parse free-text timings in routes1/routes2/routes3 conservatively."""
    flags: List[str] = []
    t_norm = timing_str.replace("\xa0", " ").strip()

    if re.search(r"\bta\b", t_norm, re.IGNORECASE):
        flags.append("NON_ENGLISH_TIME_TYPO")
    if re.search(r"\d;\d|\d,\d{2}", t_norm):
        flags.append("MALFORMED_TIME_SEPARATOR")

    first_bus: Optional[str] = None
    last_bus: Optional[str] = None
    headway_mins: Optional[int] = None
    operating_days: Optional[str] = None
    trip_count: Optional[int] = None
    departure_list: Optional[str] = None

    # Extract First / Last bus timestamps when labeled
    m_first = re.search(
        r"first(?:\s+bus)?(?:\s+from\s+[\w\s.]+?)?\s*(?:at|-|around)?\s*(\d{1,2}[.:]\d{2}|\d{1,2})\s*(am|pm)",
        t_norm,
        re.IGNORECASE,
    )
    if m_first:
        hh_mm = m_first.group(1)
        hh, mm = hh_mm.replace(":", ".").split(".") if ("." in hh_mm or ":" in hh_mm) else (hh_mm, "00")
        first_bus, _ = _to_24h_and_minutes(hh, mm, m_first.group(2))

    m_last = re.search(
        r"(?:last(?:\s+bus)?(?:\s+from\s+[\w\s.]+?)?\s*(?:at|-|around)?\s*(\d{1,2}[.:]\d{2}|\d{1,2})\s*(am|pm)"
        r"|(\d{1,2}[.:]\d{2}|\d{1,2})\s*(am|pm)\s+last\s+bus)",
        t_norm,
        re.IGNORECASE,
    )
    if m_last:
        hh_mm = m_last.group(1) or m_last.group(3)
        ap_last = m_last.group(2) or m_last.group(4)
        hh, mm = hh_mm.replace(":", ".").split(".") if ("." in hh_mm or ":" in hh_mm) else (hh_mm, "00")
        last_bus, _ = _to_24h_and_minutes(hh, mm, ap_last)

    # Extract frequency / headway
    m_freq = re.search(
        r"(?:(?:every|frequency)\s*(\d{1,3})\s*(?:-\s*\d{1,3}\s*)?min|(\d{1,3})\s*min(?:s|utes?)?\s*(?:frequency|gap))",
        t_norm,
        re.IGNORECASE,
    )
    if m_freq:
        headway_mins = int(m_freq.group(1) or m_freq.group(2))

    # Extract explicit trip count
    m_trips = re.search(r"\b(\d+)\s+trips?\b", t_norm, re.IGNORECASE)
    if m_trips:
        trip_count = int(m_trips.group(1))

    # Extract day-of-week qualifiers
    m_days = re.search(
        r"\b(everyday|weekend\s+spl|sat\s+sun|fri,\s*sat|friday\s+to\s+monday|monday\s+to\s+friday|saturday\s+and\s+sunday)\b",
        t_norm,
        re.IGNORECASE,
    )
    if m_days:
        operating_days = m_days.group(1)

    # Extract standalone departure lists (only when not a first/last range description)
    if not m_first and not m_last:
        times_12h = re.findall(r"\b(\d{1,2})(?:[.:](\d{2}))?\s*(am|pm)\b", t_norm, re.IGNORECASE)
        times_24h = re.findall(r"\b(\d{2})[.](\d{2})\b(?!\s*(?:am|pm))", t_norm, re.IGNORECASE)
        if re.search(r"\b\d+(?:\.\d+)?,\s*\d+(?:\.\d+)?.*(?:am|pm)\b", t_norm, re.IGNORECASE) and not re.search(r"\d+(?:am|pm),", t_norm, re.IGNORECASE):
            flags.append("SHORTHAND_SHARED_SUFFIX_TIMES")
        elif times_12h:
            conv = [_to_24h_and_minutes(h, m or "00", ap)[0] for h, m, ap in times_12h]
            conv_valid = [c for c in conv if c is not None]
            if conv_valid:
                departure_list = ", ".join(conv_valid)
        elif times_24h and len(times_24h) >= 2:
            conv = [_to_24h_and_minutes(h, m, None)[0] for h, m in times_24h]
            conv_valid = [c for c in conv if c is not None]
            if conv_valid:
                departure_list = ", ".join(conv_valid)
                flags.append("IMPLICIT_24H_DOT_TIME_FORMAT")

    # Detect dangling numbers without am/pm in time ranges
    if re.search(r"\bto\s+9\.40\b|8\.20-25", t_norm):
        flags.append("MISSING_AMPM_QUALIFIER")

    row = {
        "record_uid": record_uid,
        "schedule_raw": timing_str,
        "first_bus_24h": first_bus,
        "last_bus_24h": last_bus,
        "headway_mins": headway_mins,
        "trip_count": trip_count,
        "operating_days": operating_days,
        "departure_times_24h": departure_list,
    }
    return row, sorted(set(flags))


def parse_raw_records(
    raw_df: pd.DataFrame, logger: TransformationLogger
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Parse raw records into structured directions, stops, summary schedules, and checkpoints."""
    dir_rows: List[Dict[str, Any]] = []
    stop_rows: List[Dict[str, Any]] = []
    schedule_rows: List[Dict[str, Any]] = []
    checkpoint_rows: List[Dict[str, Any]] = []

    formatting_flag_counts: Dict[str, int] = {}

    for rec in raw_df.itertuples(index=False):
        uid = rec.record_uid
        sfile = rec.source_file
        sline = int(rec.source_line)
        raw_str = rec.raw_record
        row_flags: List[str] = []

        if "\xa0" in raw_str:
            row_flags.append("CONTAINS_NBSP_0xA0")

        m_via = VIA_PATTERN.search(raw_str)
        if not m_via:
            row_flags.append("MISSING_VIA_BLOCK")
            dir_rows.append({
                "record_uid": uid,
                "source_file": sfile,
                "source_line": sline,
                "raw_record": raw_str,
                "route_key_raw": None,
                "direction_title_raw": None,
                "timing_raw": None,
                "image_path_raw": None,
                "parse_flags": "|".join(row_flags),
            })
            continue

        via_header = raw_str[m_via.start(): raw_str.find(":", m_via.start()) + 1]
        if via_header not in ("[via:", "[via: "):
            row_flags.append("NONSTANDARD_VIA_DELIMITER")

        before = raw_str[: m_via.start()]
        via_body = m_via.group(1)
        after = raw_str[m_via.end() :]

        if ":" not in before:
            row_flags.append("MISSING_PREFIX_COLON")
            prefix_raw, title_raw = before, ""
        else:
            prefix_raw, title_raw = before.split(":", 1)

        if prefix_raw != prefix_raw.strip():
            row_flags.append("PREFIX_WHITESPACE")

        last_colon = after.rfind(":")
        if last_colon == -1:
            row_flags.append("MISSING_TRAILING_DELIMITERS")
            timing_section = after
            image_raw = ""
        else:
            timing_section = after[:last_colon]
            image_raw = after[last_colon + 1 :]

        first_colon_after = timing_section.find(":")
        if first_colon_after == -1:
            timing_raw = timing_section
            row_flags.append("MISSING_TIMING_COLON")
        else:
            if not timing_section[:first_colon_after].startswith(" "):
                row_flags.append("MISSING_SPACE_BEFORE_TIMING_COLON")
            timing_raw = timing_section[first_colon_after + 1 :]

        if timing_raw.rstrip().endswith(","):
            row_flags.append("TRAILING_COMMA_BEFORE_IMAGE_COLON")

        meta = _extract_prefix_and_title_metadata(sfile, prefix_raw, title_raw)

        # Parse stops inside [via:...]
        raw_stop_tokens = [st.strip() for st in via_body.split(",")]
        seq = 0
        non_empty_stops: List[str] = []
        for tok in raw_stop_tokens:
            if tok == "":
                row_flags.append("EMPTY_STOP_TOKEN")
                continue
            seq += 1
            non_empty_stops.append(tok)
            stop_rows.append({
                "record_uid": uid,
                "source_file": sfile,
                "stop_seq": seq,
                "stop_name_raw": tok,
            })

        # Determine schedule_status & parse nested schedule details
        t_clean = timing_raw.replace("\xa0", " ").strip()
        if sfile == "routes4" and t_clean.endswith(","):
            t_clean_for_parse = t_clean.rstrip(",").strip()
        else:
            t_clean_for_parse = t_clean

        if t_clean_for_parse == "":
            schedule_status = "missing"
        elif t_clean_for_parse.lower() == "coming soon":
            schedule_status = "coming_soon"
            if t_clean_for_parse != "Coming Soon":
                row_flags.append("INCONSISTENT_COMING_SOON_CASING")
        else:
            schedule_status = "scheduled"
            if sfile == "routes4":
                cps, cp_flags = _parse_routes4_checkpoints(uid, t_clean_for_parse)
                checkpoint_rows.extend(cps)
                row_flags.extend(cp_flags)
            else:
                sched_row, s_flags = _parse_summary_schedule(uid, t_clean_for_parse)
                schedule_rows.append(sched_row)
                row_flags.extend(s_flags)

        for flg in set(row_flags):
            formatting_flag_counts[flg] = formatting_flag_counts.get(flg, 0) + 1

        dir_rows.append({
            "record_uid": uid,
            "source_file": sfile,
            "source_line": sline,
            "raw_record": raw_str,
            "route_key_raw": prefix_raw,
            "direction_title_raw": title_raw,
            "timing_raw": timing_raw,
            "image_path_raw": image_raw,
            "schedule_status": schedule_status,
            "stop_count": len(non_empty_stops),
            "first_stop_raw": non_empty_stops[0] if non_empty_stops else None,
            "last_stop_raw": non_empty_stops[-1] if non_empty_stops else None,
            "parse_flags": "|".join(sorted(set(row_flags))) if row_flags else None,
            **meta,
        })

    dirs_df = pd.DataFrame(dir_rows)
    stops_df = pd.DataFrame(stop_rows)
    schedules_df = pd.DataFrame(schedule_rows)
    checkpoints_df = pd.DataFrame(checkpoint_rows)

    logger.log_step(
        stage="parse",
        action="split_encoded_strings",
        description="Parsed flat JS strings into normalized directions, stops, schedules, and checkpoints",
        rows_before=len(raw_df),
        rows_after=len(dirs_df),
        affected_count=len(dirs_df),
        metadata={
            "route_stops_rows": len(stops_df),
            "trip_schedules_rows": len(schedules_df),
            "trip_checkpoints_rows": len(checkpoints_df),
            "parse_flag_counts": formatting_flag_counts,
        },
    )
    return dirs_df, stops_df, schedules_df, checkpoints_df

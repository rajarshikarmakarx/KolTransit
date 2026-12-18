"""Configuration, schemas, and explicit cleaning rules for the KolTransit pipeline."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "raw"
DEFAULT_OUTPUT_DIR = BASE_DIR / "cleaned"

RAW_FILES = {
    "routes1": RAW_DIR / "routes1.js",
    "routes2": RAW_DIR / "routes2.js",
    "routes3": RAW_DIR / "routes3.js",
    "routes4": RAW_DIR / "routes4.js",
}

# Explicit, non-imputing missing-value rules (documented in transformation_log.json)
MISSING_VALUE_RULES = {
    "image_path": (
        "Empty or whitespace-only trailing image fields are mapped to pd.NA. "
        "Return-direction records are NOT imputed from outbound records."
    ),
    "timing_coming_soon": (
        "Case-insensitive 'Coming Soon' placeholders are mapped to schedule_status='coming_soon' "
        "with timing_clean=pd.NA (raw string preserved in timing_raw)."
    ),
    "timing_unparseable": (
        "Malformed timestamps (e.g., '6.30 ta', '6;30', '5,30am', missing am/pm, or backward times) "
        "are NOT guessed or auto-flipped; parsed time fields are set to pd.NA and flagged in dq_flags."
    ),
    "operator_name": (
        "Records without an explicit operator tag (e.g., routes1 private/untagged buses or "
        "routes3 Dhamakhali records) are left as pd.NA rather than imputed."
    ),
    "bus_number_routes4": (
        "routes4 records without a 4-digit bus identifier (12 records) receive bus_number=pd.NA "
        "and bus_number_count=0; multi-bus prefixes retain full bus_number_list."
    ),
    "empty_stop_token": (
        "Empty tokens produced by double commas (e.g. ', ,') are excluded from route_stops "
        "sequences and explicitly flagged on the parent direction record as EMPTY_STOP_TOKEN."
    ),
    "checkpoint_event_type": (
        "routes4 timing entries missing 'Dep.' or 'Arr.' keep event_type=pd.NA and are flagged "
        "as MISSING_CHECKPOINT_ROLE."
    ),
}

# Known operator tokens appearing in titles or prefixes
AGENCY_TAGS = ("WBTC", "WBSTC", "NBSTC", "SBSTC")

# Known board color tags in routes1 (e.g., route 211 / 211A / 211B)
BOARD_COLORS = {
    "white board": "White Board",
    "yellow board": "Yellow Board",
    "green board": "Green Board",
    "blue board": "Blue Board",
    "red board": "Red Board",
}

# Unicode mathematical sans-serif italic character mapping (observed in '𝘐𝘭𝘢𝘮𝘣𝘢𝘻𝘢𝘳')
ITALIC_TRANSLATION = str.maketrans({
    "𝘐": "I", "𝘭": "l", "𝘢": "a", "𝘮": "m",
    "𝘣": "b", "𝘻": "z", "𝘳": "r",
})

# Conservative, unambiguous stop-name spelling/casing standardizations observed in the audit.
# Ambiguous locality pairs (e.g., Chandipur/Chandpur, Rajapur/Rajpur, Kalitala/Kaltala)
# are intentionally excluded and surfaced in stop_variant_candidates.csv for human review.
UNAMBIGUOUS_STOP_CANONICAL_MAP = {
    "Airport 3No.": "Airport 3no.",
    "Barddhaman station": "Barddhaman Station",
    "Bardhhaman Station": "Barddhaman Station",
    "Bardhaman Station": "Barddhaman Station",
    "Bardhhaman": "Barddhaman",
    "Bardhaman": "Barddhaman",
    "Bardhhaman Bypass": "Barddhaman Bypass",
    "Barddhaman(Nawabhat Bus Stand)": "Barddhaman Nawabhat Bus Stand",
    "Esplanade (halt)": "Esplanade (Halt)",
    "Esplanade(halt)": "Esplanade (Halt)",
    "Durgapur City Centre": "Durgapur City Center",
    "Medninpur": "Medinipur",
    "Dhubilia": "Dhubulia",
    "Ntutanhat": "Nutanhat",
    "Natunhat": "Nutanhat",
    "Natuhat": "Nutanhat",
    "Abhirmapur": "Abhirampur",
    "Daihat": "Dainhat",
    "Krishanangar": "Krishnanagar",
    "Saltlake P.N.B": "Saltlake PNB",
    "Liluah ( Don Bosco)": "Liluah (Don Bosco)",
    "KharagpurChowrangee": "Kharagpur Chowringhee",
    "Kharagpur Chowrangee": "Kharagpur Chowringhee",
    "Barasat Champadali More": "Barasat Chapadali More",
    "Tarakeswar": "Tarakeshwar",
    "Godapiasal": "Godapiashal",
    "Raghunathgunj": "Raghunathganj",
    "Hatgobindopur": "Hatgobindapur",
    "Manteswar": "Manteshwar",
    "Panshkura": "Panskura",
    "Dhulian": "Dhuliyan",
    "Sekhdighi": "Sheikhdighi",
    "Sedighi": "Sheikhdighi",
    "Moregram": "Morgram",
    "Bhawani Bhawan": "Bhabani Bhawan",
    "Sakherbazar": "Sakher Bazar",
    "Mallickbazar": "Mallick Bazar",
    "Dhrubabazar": "Dhruba Bazar",
    "Kanthal Beria": "Kanthalberia",
    "Bakrahat": "Bakhrahat",
    "Raspunja": "Rasapunja",
    "Baguihati": "Baguiati",
    "Bishpuriya": "Bishpuria",
    "Purandapur": "Purandarpur",
    "Esplande": "Esplanade",
    "Khiddirpur": "Khidderpore",
    "Dakshineswar": "Dakshineshwar",
    "Midnapur": "Midnapore",
}

# Explicit Pandas nullable dtypes for exported tables
ROUTES_DIRECTIONS_DTYPES = {
    "record_uid": "string",
    "source_file": "string",
    "source_line": "Int64",
    "route_key_raw": "string",
    "route_code": "string",
    "operator_name": "string",
    "service_tier": "string",
    "board_color": "string",
    "route_qualifier": "string",
    "bus_number_primary": "string",
    "bus_number_all": "string",
    "bus_number_count": "Int64",
    "direction_title_raw": "string",
    "direction_title_clean": "string",
    "origin_parsed": "string",
    "destination_parsed": "string",
    "is_circular": "boolean",
    "stop_count": "Int64",
    "first_stop": "string",
    "last_stop": "string",
    "schedule_status": "string",
    "timing_raw": "string",
    "timing_clean": "string",
    "image_path": "string",
    "has_image": "boolean",
    "identical_stops_group_id": "string",
    "potential_alias_flag": "boolean",
    "prefix_collision_flag": "boolean",
    "bus_id_collision_flag": "boolean",
    "is_suspicious": "boolean",
    "dq_flag_count": "Int64",
    "dq_flags": "string",
}

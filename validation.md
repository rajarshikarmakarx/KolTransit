# KolTransit Post-Cleaning Validation Report

**Scope:** Independent verification of [`cleaned/`](cleaned/) against [`raw/`](raw/) (`routes1.js`–`routes4.js`).  
**Verdict:** **Not yet clean.** Row accounting, referential integrity, and non-imputing missing-value rules held up, but direct diffing uncovered **one active parser bug corrupting `last_bus_24h` on 4 rows**, **multiple schedule-extraction gaps**, **CSV type-inference risks on reload**, and **710 source records with unresolved data-quality flags**.

---

## 1. Record Counts (Before vs. After Cleaning)

| Source / Table | Raw Active | Cleaned Kept | Quarantined | Difference |
| --- | ---: | ---: | ---: | ---: |
| [`routes1.js`](raw/routes1.js) | 1,295 | 1,294 | 1 (`routes1:L0508`) | 0 |
| [`routes2.js`](raw/routes2.js) | 56 | 56 | 0 | 0 |
| [`routes3.js`](raw/routes3.js) | 262 | 262 | 0 | 0 |
| [`routes4.js`](raw/routes4.js) | 306 | 306 | 0 | 0 |
| **Total Active Records** | **1,919** | **1,918** | **1** | **0** |

- **Key-level parity:** The union of `(source_file, source_line)` across [`routes_directions.csv`](cleaned/routes_directions.csv) (`1,918`) and [`quarantined_duplicates.csv`](cleaned/quarantined_duplicates.csv) (`1`) matches the `1,919` active raw JS entries identically.
- **Child-table coverage & referential integrity (`0` orphan `record_uid`s):**
  - [`route_stops.csv`](cleaned/route_stops.csv): `39,899` rows covering all `1,918` kept records (`39,901` raw stop tokens minus `2` empty `, ,` tokens at `routes1:L0316` and `routes1:L0992`).
  - [`trip_schedules.csv`](cleaned/trip_schedules.csv): `133` rows matching all `133` scheduled non-`routes4` records (`118` in `routes1`, `6` in `routes2`, `9` in `routes3`).
  - [`trip_checkpoints.csv`](cleaned/trip_checkpoints.csv): `1,490` rows covering all `306` `routes4` records.
  - [`commented_records_archive.csv`](cleaned/commented_records_archive.csv): `325` rows (`53` in `routes1`, `4` in `routes2`, `198` in `routes3`, `70` in `routes4`). Note: `routes3` includes `1` structural closing token `];` ([line 470](raw/routes3.js#L470)) alongside the `197` commented `time3` lines.

---

## 2. Missing-Value Counts & Rule Compliance

Missing values match the documented non-imputing `missing_value_rules` in [`transformation_log.json`](cleaned/logs/transformation_log.json):

- **[`routes_directions.csv`](cleaned/routes_directions.csv) (`1,918` rows):**
  - `timing_clean`: `1,479` null (`77.1%` — all `"Coming Soon"`/`"Coming soon"` rows; raw values kept in `timing_raw`).
  - `image_path`: `1,240` null (`64.7%` — no imputation from outbound rows).
  - `operator_name`: `1,224` null (`63.8%` — `1,222` untagged `routes1` rows + `2` missing-tag `routes3` Dhamakhali rows; `0` missing in `routes2`/`routes4`).
  - `bus_number_primary` / `bus_number_all`: `1,624` null (`84.7%` — `1,612` non-`routes4` rows + `12` `routes4` rows without 4-digit IDs).
  - `route_code`: `766` null (`39.9%`), `board_color`: `1,902` null (`99.2%`), `route_qualifier`: `1,720` null (`89.7%`), `dq_flags`: `1,208` null (`63.0%` clean records).
- **[`trip_checkpoints.csv`](cleaned/trip_checkpoints.csv) (`1,490` rows):**
  - `time_raw` / `time_24h` / `minutes_from_midnight`: `4` null (`routes4:L0231` `Barddhaman`, `routes4:L0412` `Suri Arr` & `- 9.45 am`, `routes4:L0413` `Barddhaman Arr. 4.30 pm` — unparseable checkpoints kept null rather than guessed).
  - `event_type`: `7` null (`4` unparseable + `3` missing role at `routes4:L0187`, `L0528`).
  - `leg_duration_mins`: `310` null (`306` initial checkpoints + `4` unparseable/post-unparseable rows).
- **[`trip_schedules.csv`](cleaned/trip_schedules.csv) (`133` rows):**
  - Null counts: `first_bus_24h` (`86`), `last_bus_24h` (`75`), `headway_mins` (`120`), `trip_count` (`130`), `operating_days` (`128`), `departure_times_24h` (`69`).

---

## 3. Duplicate Counts & Schema / Data Type Consistency

- **Duplicate checks in cleaned tables:**
  - `0` duplicate `record_uid`s in `routes_directions.csv`.
  - `0` duplicate `(record_uid, stop_seq)` in `route_stops.csv`, `0` duplicate `(record_uid, checkpoint_seq)` in `trip_checkpoints.csv`, `0` duplicate rows in `dq_flags.csv`.
  - `4` pairs (`8` rows) share `(route_key_raw, direction_title_raw, timing_raw)` in `routes_directions.csv` (`34B` L0043/L0719, `Basirhat to Gadiara` L0377/L0378 and L1053/L1054, `S-68` L0541/L1215) — verified all 4 pairs have **distinct** stop sequences (`identical_stops_group_id`), so preserving them is correct.
- **Schema consistency:**
  - `routes_directions.csv` columns match `ROUTES_DIRECTIONS_DTYPES` in [`pipeline/config.py`](pipeline/config.py) (`32` columns, `origin_parsed` and `destination_parsed` populated for `100%` of rows, `0` missing `routes4` operator splits).
  - **CSV Reload Type-Loss Warning:** Although the CSV text preserves leading zeros (e.g., `routes4:L0004` writes `0035`), loading `routes_directions.csv` with default `pd.read_csv()` (without `dtype=ROUTES_DIRECTIONS_DTYPES`) infers `bus_number_primary` as **`float64` (`35.0`)**, stripping leading zeros on `0035`, `0092`, `0141`, `0395`, `0557`, etc.

---

## 4. Transformation Log Verification & Unexpected Information Loss

- **Transformation log audit:** All `20` logged events across `extract` (`5`), `parse` (`1`), `standardize` (`4`), `validate` (`2`), and `export` (`8`) reconcile cleanly. Note that `standardize_stop_names` logged `affected_count=485` (`8` syntactic + `477` canonical edits) over `39,913` stops *before* Stage 4 quarantined `routes1:L0508` (`14` stops -> `39,899` exported rows).
- **Information loss / omission findings:**
  1. `raw_record` and raw `image_path_raw` (leading/trailing spaces) and raw `[via : ]` delimiter spacing were dropped when projecting `routes_directions.csv` to `ROUTES_DIRECTIONS_DTYPES` (though `source_file` + `source_line` + `route_key_raw` + `direction_title_raw` + `timing_raw` remain).
  2. In `trip_schedules.csv`, origin/stand names inside `schedule_raw` (e.g., `Aquatica`, `Greenfield`, `Ghatakpukur`, `Durgapur`) and upper bounds of frequency ranges (e.g., `15` in `"10-15mins"` at `routes1:L0233`, `45` in `"30-45 mins"` at `L1264`) are not captured into structured columns (only retained in `schedule_raw`).

---

## 5. Remaining Issues & Defects Found in `cleaned/`

### Pipeline Defects Requiring Fixes

1. **High — `last_bus_24h` Regex Corruption (`4` rows in [`trip_schedules.csv`](cleaned/trip_schedules.csv)):**
   - In `routes1:L0048` (`"From VIP Bazar first bus 5am last bus 7pm"`), `routes1:L0288` (`"From Amtala first bus 6.00 AM last bus 6.30 PM"`), `routes1:L0724` (`"From Howrah Station first bus 6.30am last bus 9pm"`), and `routes1:L0785` (`"From Babughat first bus 6.40 AM Last bus 8PM, Frequency 30 mins"`), the second alternation of `m_last` in [`parser.py`](pipeline/parser.py) matched `<first_time> last bus`, **corrupting `last_bus_24h` to equal `first_bus_24h`** (`05:00`, `06:00`, `06:30`, `06:40` instead of `19:00`, `18:30`, `21:00`, `20:00`).
2. **Medium — Missed / Dropped Schedule Values (`trip_schedules.csv`):**
   - `first_bus_24h` is `NaN` on `routes1:L0068` (`"6am first bus"`), `routes1:L0443` (`"First and last bus 8.25am"`), and `routes1:L0771` (`"first bus approx 7.30 am"`).
   - Multi-trip / secondary times are dropped on `routes1:L0027` (`7am`), `L0352` (`7AM from Battala`), and `L1202` (`afternoon bus 3.30pm`), and shorthand shared-suffix lists (`L0429`, `L1105`) remain unparsed (`departure_times_24h=NaN`).
3. **Low — CSV Schema Portability & Archive Noise:**
   - No companion `schema.json` (or typed Parquet export) is generated to prevent `pd.read_csv()` from converting `bus_number_primary` to `float64`.
   - `commented_records_archive.csv` includes the trailing `];` token from `routes3.js` L470 as `block_comment_other`.

### Unresolved Source-Data Issues Intentionally Flagged for Manual Resolution

- **`710` suspicious direction records (`1,151` rows in [`dq_flags.csv`](cleaned/dq_flags.csv))**, including:
  - `12` chronological backward-time AM/PM flips and `3` unparseable checkpoints (`L0231`, `L0412`, `L0413`) plus `1` chained return leg (`L0047`) in `trip_checkpoints.csv`.
  - `2` scrambled `34B` reversal rows (`routes1:L0043`/`L0719`), `36` origin and `39` destination stop mismatches (including `routes4:L0407` copy-pasted stops), `6` consecutive duplicate stops, `61` backtrack stops, `38` `routes4` bus ID collisions, and `262` potential route aliases.
- **`72` unmerged stop-spelling variant pairs** in [`stop_variant_candidates.csv`](cleaned/stop_variant_candidates.csv) requiring domain confirmation before merging.

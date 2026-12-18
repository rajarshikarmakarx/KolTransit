# KolTransit Raw Dataset — Data Quality Audit

**Scope:** [`routes1.js`](raw/routes1.js), [`routes2.js`](raw/routes2.js), [`routes3.js`](raw/routes3.js), [`routes4.js`](raw/routes4.js)  
**Policy:** Read-only audit; original dataset files were not modified.

---

## 1. Dataset Structure & Architecture

Each file defines a single top-level global JavaScript array (`var routes1`–`var routes4`) containing **flat, delimiter-encoded strings** rather than structured objects or JSON. Across all four files there are **1,919 active records** (every active element is `typeof === "string"`, `0` JS `null`/`undefined` values), totaling **39,915 stop mentions** across **2,171 unique stop strings**, plus **254 commented-out records** (`53` in `routes1`, `4` in `routes2`, and `197` in a separate commented array in `routes3`).

| File | Bytes | Lines | Line Endings | Active Records | Comment Lines / Dead Records | Non-ASCII Chars |
| --- | ---: | ---: | --- | ---: | --- | ---: |
| [`routes1.js`](raw/routes1.js) | 453,788 | 1,352 | CRLF | 1,295 | 53 `//` commented records | 9 (`\xa0` NBSP) |
| [`routes2.js`](raw/routes2.js) | 20,387 | 63 | CRLF | 56 | 4 `//` commented records | 0 |
| [`routes3.js`](raw/routes3.js) | 97,866 | 471 | CRLF | 262 | 204-line `/* var time3 = [...] */` block (197 records) | 18 (italic `𝘐𝘭𝘢𝘮𝘣𝘢𝘻𝘢𝘳`) |
| [`routes4.js`](raw/routes4.js) | 160,428 | 534 | LF | 306 | 70 `//` corridor section headers | 1,426 (`–` en-dash) |

### Logical Record Schema (Encoded Flat Strings)

All 1,919 active records follow a brittle positional string template with 5 logical components:

```text
"<Field1_Prefix>:<Field2_DirectionTitle> [via:<Field3_CommaSeparatedStops>] : <Field4_TimingOrStatus> : <Field5_ImagePath>"
```

- **Directional pairing layout:**
  - [`routes1.js`](raw/routes1.js): Outbound routes occupy [lines 3–677](raw/routes1.js#L3-L677) (`651` records, all with `bus_main/*.jpg`), and return directions occupy [lines 679–1351](raw/routes1.js#L679-L1351) (`644` records, all missing image paths).
  - [`routes2.js`](raw/routes2.js): Outbound (`28` records, [lines 2–30](raw/routes2.js#L2-L30), all with `NBSTC/*.jpg`) vs. return (`28` records, [lines 33–61](raw/routes2.js#L33-L61), no image paths).
  - [`routes3.js`](raw/routes3.js): Outbound (`131` records, [lines 2–132](raw/routes3.js#L2-L132)) vs. return (`131` records, [lines 134–264](raw/routes3.js#L134-L264)); none have image paths.
  - [`routes4.js`](raw/routes4.js): Interleaved outbound/return pairs grouped under `//` corridor comments (mostly private intercity operators with stop-level `Dep.`/`Arr.` timetables).

---

## 2. Inconsistent Field Names and Structures

1. **Cross-file schema drift in `Field1_Prefix`:**
   - [`routes1.js`](raw/routes1.js) mixes route codes (`1`, `12C/1A`, `S-30A`, `ACT-17`) with full corridor strings (`144` unnumbered records like `"Amta to Esplanade"`, [lines 353–428](raw/routes1.js#L353-L428) and their return counterparts).
   - [`routes2.js`](raw/routes2.js) and [`routes3.js`](raw/routes3.js) use `<Origin> to <Dest> <Tier?>` as the prefix.
   - [`routes4.js`](raw/routes4.js) packs `<Operator> <Corridor> <4DigitBusNo>` into `Field1` (e.g., `"Taraknath Nabadwip to Asansol 0035"`), **except** 12 records omit the 4-digit bus ID ([lines 141–146](raw/routes4.js#L141-L146), [389–399](raw/routes4.js#L389-L399)), and 4 records pack **two** bus IDs (`"7004 and 3204"` at [lines 337–338](raw/routes4.js#L337-L338), `"4949 and 4296"` at [lines 341–342](raw/routes4.js#L341-L342)).
2. **Incompatible schema in commented `var time3`:** [`routes3.js` lines 268–471](raw/routes3.js#L268-L471) contain a completely different semicolon-delimited timetable schema (`"<Origin> to <Dest> (<Via?>);timings-<city> <times>"`) with no `[via:]` list or image slot.
3. **Inconsistent operator/metadata placement:**
   - Prefix inside `Field2`: `(NBSTC)` (`routes2`), `(WBTC)`/`(WBSTC)`/`(Mini)`/`(Shuttle)` (`routes1`).
   - Suffix inside `Field2`: `(SBSTC)` (`routes3`, with `0`, `1`, `2`, or `3` leading spaces).
   - Inside `Field1`: `SBSTC`, `Maharaj/Nabarupa`, and private bus names (`routes4`).
4. **Delimiter & spacing inconsistencies:**
   - `[via:` header appears in 7 spacing variants: `[via:`, `[via: `, `[via:  `, `[via : `, `[ via : `, `[via  : `, `[via :`.
   - `routes4` places a stray comma before the final colon (`",: "`) in `289/306` records, omits the space after `:` in `11` records (e.g., [lines 166–184](raw/routes4.js#L166-L184), [288](raw/routes4.js#L288)), and omits the space before `:` in [`routes1.js` lines 482 & 671](raw/routes1.js#L482).
   - `Field4_TimingOrStatus` switches unpredictably between free-text English (`"First bus 5.30am..."`), space-separated 24-hour times (`routes3` [lines 165–166](raw/routes3.js#L165-L166)), comma-separated 12-hour times, and stop-by-stop `Dep.`/`Arr.` lists (`routes4`).
   - `Field1_Prefix` has leading/trailing whitespace in `54/56` `routes2` records, `6/1,295` `routes1` records, and `1/262` `routes3` records.

---

## 3. Missing and Null Values

Although there are **0 JavaScript `null`/`undefined` values**, missing data is heavily represented via empty/whitespace strings, placeholders, or structural omissions:

- **Missing image paths (`1,240 / 1,919` = `64.6%` of active records):**
  - `routes1`: `644/1,295` (all return-direction records, [lines 679–1351](raw/routes1.js#L679-L1351)).
  - `routes2`: `28/56` (all return-direction records, [lines 33–61](raw/routes2.js#L33-L61)).
  - `routes3`: `262/262` (`100%`).
  - `routes4`: `306/306` (`100%`).
- **Missing schedule data via `"Coming Soon"` placeholder (`1,480 / 1,919` = `77.1%`):**
  - `routes1`: `1,177/1,295` (`90.9%`), `routes2`: `50/56` (`89.3%`), `routes3`: `253/262` (`96.6%`), `routes4`: `0/306`.
  - In `routes3`'s commented `time3` block, `6` records have empty/dot-only timings ([lines 270, 271, 453, 459, 460, 468](raw/routes3.js#L270-L271)).
- **Empty stop tokens:** Double comma `, ,` creates a blank stop entry in [`routes1.js` line 316](raw/routes1.js#L316) and [line 992](raw/routes1.js#L992) (`Kankurgachi, , Ultadanga`).
- **Missing operator tags:** [`routes3.js` lines 12 & 141](raw/routes3.js#L12) (`Kolkata to Dhamakhali` / `Dhamakhali to Kolkata`) omit `(SBSTC)`; most non-WBTC routes in `routes1` omit operator tags.
- **Missing bus IDs / schedule event roles (`routes4`):** `12` records lack the 4-digit bus ID; `4` timing checkpoints omit or glue `Dep.`/`Arr.` ([line 115](raw/routes4.js#L115) `RailgateDep.`, [line 187](raw/routes4.js#L187) `Nabadwip Railgate – 9.45 am`, and [line 528](raw/routes4.js#L528) `Bengai - 2:35 pm`, `Arambagh - 3:00 pm`).
- **Unpaired directional records:**
  - `routes1`: `91B` ([L117](raw/routes1.js#L117)), `241` ([L169](raw/routes1.js#L169)), `S-102` ([L176](raw/routes1.js#L176)), plus `211 (Blue Board)` ([L134](raw/routes1.js#L134)) and `211A (Blue Board)` ([L136](raw/routes1.js#L136)) lack active return records because their return lines were commented out ([L793, L810, L812, L845, L852](raw/routes1.js#L793-L852)).
  - `routes4`: `4` single-prefix records ([L149](raw/routes4.js#L149), [L234](raw/routes4.js#L234), [L454](raw/routes4.js#L454), [L455](raw/routes4.js#L455)), three of which are due to mislabeled operator/route prefixes.

---

## 4. Duplicate Records (Distinguishing True Duplicates from Partial Matches)

Matching route numbers, titles, bus IDs, or even identical stop lists frequently represent **distinct entities** rather than duplicates:

### True Duplicates & Dead-Record Overlaps

- **1 exact active duplicate pair:** [`routes1.js` lines 505 & 508](raw/routes1.js#L505-L508) (`"S-30A:Ultadanga to Ultadanga (Circular) ... : Coming Soon : bus_main/s30a.jpg"` are byte-for-byte identical).
- **Commented-out vs. active overlap:** In `routes1`, `10` commented-out lines share a route code with active records (including route `1` at [L331/L1007](raw/routes1.js#L331), `ST-29` at [L562/L1236](raw/routes1.js#L562), `E-75` at [L651/L1325](raw/routes1.js#L651), and the commented-out return directions of `91B`, `211`, `211A`, `241`, `S-102`).

### Partial Matches That Are **Not** Duplicates (or Require Domain Disambiguation)

1. **Same `(prefix, title)` representing distinct trips or loops (`11` non-duplicate groups across `routes1` and `routes4`):**
   - `routes1` [L541 vs. L1215](raw/routes1.js#L541) (`S-68:Hazra More to Hazra More`) are opposite loop directions (clockwise vs. counter-clockwise stops), not duplicates.
   - `routes1` [L377 vs. L378](raw/routes1.js#L377-L378) (`Basirhat to Gadiara`) and their returns [L1053–1054](raw/routes1.js#L1053-L1054) have identical titles and images but completely different corridors (`54` stops via Howrah Station vs. `40` stops via Dunlop Bridge).
   - `routes4` [L493–494 & L502–503](raw/routes4.js#L493-L503) (`Kailash Kharagpur To Tarakeshwar 8899`) are two distinct daily round-trips by the same bus; similarly `Maharaj/Nabarupa Barddhaman To Berhampore` ([L389–399](raw/routes4.js#L389-L399)) encodes `4` distinct departures per direction, and `Radha Damodar 7565` ([L229 vs. L235](raw/routes4.js#L229-L235)) encodes two distinct return trips.
2. **Same route code across different districts (`routes1`):** `13A`, `13C`, `17`, `18A`, `23`, `72`, `73`, `75`, `77A`, `78`, `96C`, `M-14`, `E-32`, and `E-44` each collide between Kolkata/Howrah routes and Hooghly/regional routes (e.g., `17:Chetla Park to Howrah Station` at [L24](raw/routes1.js#L24) vs. `17:Tarakeswar to Chinsurah Court` at [L343](raw/routes1.js#L343)).
3. **Identical `[via:]` stop sequences (`57` outbound/equivalent groups in `routes1`, `138` across both directions):**
   - **Legitimate service/operator variants:** AC vs. non-AC (`S-7`/`AC-6`, `S-9`/`AC-9`, `S-30`/`AC-30S`, `S-31`/`AC-31`, `S-37`/`AC-37`), Regular vs. Mini (`55`/`RT-6`, `69`/`RT-24`, `73`/`RT-38`, `75`/`RT-3`), or WBSTC vs. WBTC vs. Express (`ST-31`/`ACT-6`, `ACT-15`/`ACS-3`).
   - **Likely route aliases / redundant entries (same tier & identical stops):** `24B` ([L35](raw/routes1.js#L35)) & `28` ([L36](raw/routes1.js#L36)), `E-40` ([L623](raw/routes1.js#L1297)) & `E-40/1` ([L624](raw/routes1.js#L1298)), `S-159` ([L205](raw/routes1.js#L205)) & `S-164` ([L208](raw/routes1.js#L208)), `S-176` ([L217](raw/routes1.js#L217)) & `S-189` ([L224](raw/routes1.js#L224)), `RT-1` ([L226](raw/routes1.js#L226)) & `RT-2` ([L228](raw/routes1.js#L228)), `K-1` ([L310](raw/routes1.js#L310)) & `KB-24` ([L319](raw/routes1.js#L319)).
4. **4-digit bus ID collisions in `routes4` (`10` IDs):** IDs `6638`, `4949`, `1165`, `3223`, `7004`, `9478`, `7337`, `4296`, `5978`, and `0557` appear across different operator names or routes (e.g., `Gurjot 6638` vs. `Veer 6638`, `Bijoykrishna 0557` vs. `Rajaram 0557`, `Maa Jagadhatri 9478` vs. `Priya 9478`).
5. **Cross-file OD overlaps (`26` corridor pairs):** Routes between the same Origin–Destination appear across `routes1` (WBTC), `routes2` (NBSTC), and `routes3` (SBSTC)—distinct operators with different stop lists and zero identical stop sequences across files.
6. **Shared image paths:** `10` image files in `routes1` and `1` in `routes2` (`NBSTC/Kolkata_to_Malda_AC_Rocket.jpg` shared by [L8 & L9](raw/routes2.js#L8-L9)) are reused across different routes/variants.

---

## 5. Incorrect Data Types

- **Everything typed as raw `string`:** Identifiers, arrays, schedules, frequencies, flags, and file paths have no native JS types.
- **Leading-zero IDs stored in mixed text:** Codes like `"007"`, `"0035"`, `"0395"`, `"0557"` would corrupt if parsed as integers; others are alphanumeric (`"12C/1A"`, `"67D 7337"`) or multi-value (`"4949 and 4296"`).
- **Ordered arrays stored as delimited text:** Stop lists (`4` to `67` stops) are comma-separated strings inside `[via:...]`.
- **Temporal & numeric fields stored as unstandardized free text:**
  - `6` incompatible time formats: `5.30am` (12h dot), `7:30pm` (12h colon), `05.35` (24h dot, [`routes3` L165–166](raw/routes3.js#L165-L166)), `05:05` (24h colon in `time3`), `10:30 HRS` (`time3` [L350–351](raw/routes3.js#L350-L351)), and shared-suffix lists (`3,3.30,4,...,6pm` at [`routes1` L1105](raw/routes1.js#L1105)).
  - Frequencies, trip counts (`"2 trips"`, `"24 trips"`), and day-of-week rules (`"Sat Sun"`, `"Fri, Sat"`, `"Friday to Monday"`, `"weekend spl"`) are embedded inside schedule strings.
- **Booleans / enums embedded in titles:** `AC`, `AC Premium`, `Rocket`, `Shuttle`, `(Mini)`, `(AC CNG)` live inside free-text labels.

---

## 6. Inconsistent Categorical Values

- **Status placeholder casing:** `"Coming Soon"` (`1,477` active records) vs. `"Coming soon"` (`3` records in `routes1`: [L540](raw/routes1.js#L540), [L541](raw/routes1.js#L541), [L1215](raw/routes1.js#L1215)).
- **Schedule event & separator variants (`routes4`):** `Dep.` (`1,301`), `Arr.` (`181`), `dep.` (`2` at [L277, L280](raw/routes4.js#L277)), `Arr,` (`1` at [L412](raw/routes4.js#L412)); en-dash `–` (`1,426`) vs. ASCII hyphen `-` (`60`); dot time separator (`1,460`) vs. colon (`26`).
- **Direction & tag casing/spacing:** `to` vs. `To` vs. `TO`; `(Salt Lake version)` ([L366](raw/routes1.js#L366)) vs. `(Salt Lake Version)` ([L1042](raw/routes1.js#L1042)); `Rocket` vs. `Rocket Service`; `(SBSTC)` spacing (`0`–`3` leading spaces).
- **Stop & city naming fragmentation (`115` high-similarity variant pairs):**
  - Case/formatting variants: `Airport 3no.` (`180`) vs. `Airport 3No.` (`12`); `Barddhaman Station` (`66`) vs. `Barddhaman station` (`48`); `Esplanade (Halt)` (`8`) vs. `Esplanade (halt)` (`2`) vs. `Esplanade(halt)` (`4`); `Durgapur City Center` (`52`) vs. `Durgapur City Centre` (`94`); `Saltlake PNB` vs. `Saltlake P.N.B`.
  - Spelling & transliteration variants: `Barddhaman` / `Bardhhaman` / `Bardhaman` / `Burdwan`; `Medinipur` / `Medninpur` / `Midnapore` / `Midnapur`; `Tarakeshwar` / `Tarakeswar`; `Illambazar` / `Ilambazar` / `𝘐𝘭𝘢𝘮𝘣𝘢𝘻𝘢𝘳`; `Kharagpur Chowringhee` / `Kharagpur Chowrangee` / `KharagpurChowrangee`; `Nutanhat` / `Natunhat` / `Natuhat` / `Ntutanhat`; `Abhirampur` / `Abhirmapur`; `Krishnanagar` / `Krishanangar`; `Dhubulia` / `Dhubilia`; `Dainhat` / `Daihat`; `Dhuliyan` / `Dhulian`; `Sheikhdighi` / `Sekhdighi` / `Sedighi`; `Panskura` / `Panshkura`; `Berhampore` / `Baharampur`; `Omarpur` / `Umarpur`; `Bhabani Bhawan` / `Bhawani Bhawan`; `Sakher Bazar` / `Sakherbazar`; `Mallick Bazar` / `Mallickbazar`; `Esplanade` / `Esplande`; `Khidderpore` / `Khiddirpur`; `Contai` / `Kanthi`; `Barasat Chapadali More` / `Barasat Champadali More`.

---

## 7. Invalid or Malformed Records

### Encoding, Stray Characters & Syntax Errors

- **Non-breaking spaces (`\xa0`):** `9` occurrences in `routes1` ([L233, L363, L542, L1158, L1191](raw/routes1.js#L233)).
- **Unicode Mathematical Sans-Serif Italic characters:** `𝘐𝘭𝘢𝘮𝘣𝘢𝘻𝘢𝘳` in [`routes3.js` lines 56 & 188](raw/routes3.js#L56).
- **Stray punctuation in stop names:** `Nabadwip,. Hematpur More` ([`routes4` L24](raw/routes4.js#L24)) and `Katwa Bus Stand|` ([`routes4` L146](raw/routes4.js#L146)).
- **Commented `time3` syntax/formatting corruption (`routes3`):** Unclosed string literal at [line 469](raw/routes3.js#L469) (`"Durgapur to Kolkata;`), `3` literal tab characters ([L270, L298, L328](raw/routes3.js#L270)), glued tokens (`SARSUNA6AMESPLANADE6:55AM` at [L387](raw/routes3.js#L387), `Sonamukhi7:30AM` at [L343](raw/routes3.js#L343)), range typo `6:05-20PM` ([L342](raw/routes3.js#L342)), truncated AM/PM (`8:45a` [L369](raw/routes3.js#L369), `6:55A` [L388](raw/routes3.js#L388)), and typo `kolkatar4:45pm` ([L345](raw/routes3.js#L345)).

### Corrupted Route Reversals, Cross-Contaminated Metadata & Truncations

- **Botched return-route reversal ([`routes1.js` L719](raw/routes1.js#L719), route `34B`):** Title stayed `"Dunlop More to Esplanade"` instead of reversing, and only the interior stops were reversed—leaving `Dunlop More` first and `Esplanade` last (`Dunlop More, Chandni Market, ..., Bonhooghly, Esplanade`).
- **Mismatched `[via:]` stop list ([`routes4.js` L407](raw/routes4.js#L407)):** `"New Nabarupa Barddhaman To Suri 4296:Suri To Barddhaman"` has stops copy-pasted from a **Berhampore to Barddhaman** route (`Berhampore, Jibanti, Gokarna, Kandi, ...`), omitting both `Suri` and `Kirnahar` which appear in its timings.
- **Prefix / Title / Stop / Image contradictions:**
  - `routes1` [L360](raw/routes1.js#L360): Prefix & image say `Baburhat to Dankuni`, title & stops go to `Rajabazar`.
  - `routes1` [L400](raw/routes1.js#L400): Prefix says `Howrah Station to Dihibhursut`, title says `Dihibhursut to Howrah Station`, image says `Howrah_to_Garh_Bhowanipore.jpg`.
  - `routes1` [L371](raw/routes1.js#L371) (`Barasat to Uluberia` w/ `Barasat_to_Dhulagarh.jpg`) and [L396](raw/routes1.js#L396) (`Ghatakpukur to Rajchandrapur` w/ `Ghatakpukur_to_Bagbazar.jpg`).
  - `routes1` [L634 & L1308](raw/routes1.js#L1308) (`Barasat to Digha` / `E-55` stops start/end at `Madhyamgram`, missing `Barasat`).
  - `routes3` [L59](raw/routes3.js#L59) (`Digha to Lagola`), [L115](raw/routes3.js#L115) (`Digha to Kudgha`), [L253](raw/routes3.js#L253) (`Nagar to Digha` starts at `Kuli`), [L23](raw/routes3.js#L23) (`Kolkata to Tarapith` ends at `Barshal`), [L56 & L188](raw/routes3.js#L56) (`Kudghat to Tarapith` stops start/end at `Tollygunge`).
  - `routes4` [L87–88](raw/routes4.js#L87-L88) (`Nabadwip to Asansol` w/ `Krishnanagar` stops/timings), [L149–150](raw/routes4.js#L149-L150) (`Katwa` vs. `Dainhat`), [L158](raw/routes4.js#L158) (`Katwa to Barakar` timing ends with `Rupnarayanpur Arr.`), [L192 & L195](raw/routes4.js#L192) (`Bongaon to Krishanangar` stops end at `Karimpur`), [L198–199](raw/routes4.js#L198-L199) (`Ranar Karimpur to Bongaon` vs. `Joyrampur To Ranaghat`), [L454–455](raw/routes4.js#L454-L455) (`Bijoykrishna Kalna to Benachity 0557` vs. `Rajaram Kalna to Bankura 0557`).
- **Malformed schedule entries:**
  - `routes1`: `6.30 ta` ([L870](raw/routes1.js#L870)), `6;30` ([L411](raw/routes1.js#L411)), `5,30am` ([L432](raw/routes1.js#L432)), missing `am`/`pm` at [L518](raw/routes1.js#L518) (`to 9.40`) and [L1064](raw/routes1.js#L1064) (`8.20-25`).
  - `routes4`: Truncated final checkpoint `Barddhaman,` ([L231](raw/routes4.js#L231)), `Suri Arr, - 9.45 am` ([L412](raw/routes4.js#L412)), missing dash `Barddhaman Arr. 4.30 pm` ([L413](raw/routes4.js#L413)), `14` missing commas between checkpoints (e.g., [L7, L20, L49, L60, L88, L235, L237, L238](raw/routes4.js#L7)), and an extra return leg appended to an outbound trip at [L47](raw/routes4.js#L47) (`Benachity Arr. – 4.20 pm, Benachity Dep.- 6.05 pm, ...`).
- **Consecutive & backtracking duplicate stops:**
  - Consecutive duplicates: `Bankura, Bankura` ([`routes3` L17 & L149](raw/routes3.js#L17)), `Ramnagar, Ramnagar` ([`routes3` L120 & L180](raw/routes3.js#L120)), `Bishpuria, Bishpuria` ([`routes4` L287 & L288](raw/routes4.js#L287-L288)).
  - Accidental mid-route backtracks/loops: `Salap More, Ballyhalt, Salap More` ([`routes1` L1309 & L1311](raw/routes1.js#L1309)), `Kolaghat` repeated in [`routes3` L60](raw/routes3.js#L60), `Domjur` repeated in [`routes3` L131](raw/routes3.js#L131).

---

## 8. Suspicious Numerical Values and Potential Outliers

1. **Chronological / backward-time anomalies in `routes4` (`12` records):**

| Line | Route Prefix | Anomalous Timestamp Sequence | Computed Delta | Likely Error |
| --- | --- | --- | ---: | --- |
| [L5](raw/routes4.js#L5) | `Taraknath ... 0035` | `10.00 am -> 11.10 pm -> 1.10 pm` | `-600 min` | `11.10 pm` should be `11.10 am` |
| [L57](raw/routes4.js#L57) | `Sweety ... 9311` | `10.55 am -> 12.20 am -> 12.40 pm` | `-635 min` | `12.20 am` should be `12.20 pm` |
| [L77](raw/routes4.js#L77) | `Chiranjit ... 3535` | `8.20 am -> 6.00 am -> 10.15 am` | `-140 min` | `6.00 am` (likely `9.00`/`9.30 am`) |
| [L87](raw/routes4.js#L87) | `Veer ... 6638` | `5.40 am -> 5.35 am` | `-5 min` | Swapped/mistyped minutes (`5.15`/`5.40`) |
| [L202](raw/routes4.js#L202) | `Pratidin ... 9151` | `6.45 am -> 4.30 pm -> 9.20 am` | `-430 min` | `4.30 pm` copy-pasted from L199 |
| [L280](raw/routes4.js#L280) | `Boroma ... 8684` | `9.30 am -> 1.50 am` | `-460 min` | `1.50 am` (likely `10.50 am` / `11.50 am`) |
| [L281](raw/routes4.js#L281) | `Boroma ... 8684` | `3.45 pm -> 4.05 am -> 5.00 pm` | `-700 min` | `4.05 am` should be `4.05 pm` |
| [L293](raw/routes4.js#L293) | `Ishika ... 8198` | `11.10 am -> 11.50 pm -> 1.10 pm` | `-640 min` | `11.50 pm` should be `11.50 am` |
| [L371](raw/routes4.js#L371) | `Ghosh ... 1155` | `10.25 am -> 12.20 am -> 1.45 pm` | `-605 min` | `12.20 am` should be `12.20 pm` |
| [L387](raw/routes4.js#L387) | `Nabarupa ... 5296` | `4.20 pm -> 4.55 am` | `-685 min` | `4.55 am` should be `4.55 pm` |
| [L458](raw/routes4.js#L458) | `Bijoykrishna ... 0655` | `9.30 am -> 1.35 am -> 11.05 am` | `-475 min` | `1.35 am` should be `10.35 am` |
| [L512](raw/routes4.js#L512) | `Baba Taraknath ... 6662` | `8.25 pm -> 9.35 am` | `-650 min` | `8.25 pm` should be `8.25 am` |

2. **Zero-minute & extreme leg durations (`routes4`):**
   - **0-minute leg:** [L83](raw/routes4.js#L83) lists `Nabadwip Railgate Dep. – 12.15 pm, Krishnanagar Arr. – 12.15 pm` (two distinct places with identical timestamp).
   - **Extreme leg outliers:** Corrupted AM/PM flips inflate single-leg durations to `570–805 min`; legitimate long-distance gaps reach `265–295 min` ([L342, L386, L432](raw/routes4.js#L386)), and full-route durations range from `30 min` (partial checkpoint span at [L493](raw/routes4.js#L493)) to `560 min` (9h 20m at [L341–342](raw/routes4.js#L341-L342)).
3. **Out-of-order departure lists (`routes3` `time3`):** Non-monotonic departure lists at [L435](raw/routes3.js#L435) (`1:50pm, 3:20pm, 2:45pm`), [L444](raw/routes3.js#L444) (`2:00pm, 2:30pm, 2:15pm`), and [L400](raw/routes3.js#L400) (`6:00am, 5:15am`), plus reversed multi-stop times copied from return trips ([L337, L338, L340, L343, L353](raw/routes3.js#L338)).
4. **Stop-count & early-hour outliers:** Stop counts range from **4** stops (`routes1` route `64` at [L78/L754](raw/routes1.js#L78)) to **67** stops (`routes3` `Nainan to Malda via Kolkata` at [L58/L190](raw/routes3.js#L58)); earliest departures occur at `2.55 am` (`routes4` [L53](raw/routes4.js#L53)) and `3.30AM` (`routes1` [L139–140](raw/routes1.js#L139-L140)).

---

## 9. Nested Structures Requiring Flattening

Every record embeds **4–5 nested levels** inside a single flat string:

1. **Record root:** `<RouteKey / Operator+Corridor+BusID>` + `<DirectionMetadata>` + `<StopList>` + `<Schedule>` + `<AssetPath>`
2. **Inside `Field1` & `Field2`:**
   - Operator (`WBTC`, `NBSTC`, `SBSTC`, private operator)
   - Service class / board color (`AC`, `AC Premium`, `Rocket`, `Mini`, `Shuttle`, `White/Yellow/Green/Blue/Red Board`)
   - Origin, Destination, and Via-branch qualifier (`via Dunlop`, `Salt Lake version`)
   - Bus registration 4-digit ID(s) (`0035`, `4949 and 4296`)
3. **Inside `[via: ...]`:** An ordered **1-to-many array of stops** (with parenthetical aliases embedded inside stop names like `Contai (Kanthi)` or `Esplanade (Halt)`).
4. **Inside `Field4` (Timings):**
   - In `routes4`: an ordered **1-to-many array of checkpoint timing tuples** `{ stop_name, event_type ("Dep"|"Arr"), time_24h }` (and at [L47](raw/routes4.js#L47), two trips chained together).
   - In `routes1`–`routes3`: compound free-text containing `{ origin_stand, first_bus, last_bus, headway_mins, departure_times[], operating_days, trip_count }`.

### Recommended Normalized Target Tables (Flattened Schema)

- **`routes`** (`route_uid`, `source_file`, `route_code`, `operator`, `service_tier`, `board_color`, `is_circular`, `image_path`)
- **`route_directions`** (`direction_id`, `route_uid`, `direction_type`, `origin_name`, `destination_name`, `via_qualifier`, `schedule_status`)
- **`stops`** (`canonical_stop_id`, `canonical_name`, `aliases[]`) & **`route_direction_stops`** (`direction_id`, `stop_seq`, `canonical_stop_id`)
- **`trips` / `trip_checkpoints`** (`trip_id`, `direction_id`, `bus_reg_suffix`, `operating_days`, `first_bus_time`, `last_bus_time`, `headway_mins`) and (`trip_id`, `checkpoint_seq`, `canonical_stop_id`, `event_type`, `time_24h`)

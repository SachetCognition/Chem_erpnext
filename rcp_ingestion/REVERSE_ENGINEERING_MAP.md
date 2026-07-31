# Apparel Master Worksheet — Reverse-Engineering Map & RCP Ingestion

End-to-end analysis of the `ARSL*.xlsm` "Apparel Master Worksheet" lab-report workbooks
(`ARSL3085333`, `ARSL3083546`, `ARSL3087476`), covering the embedded VBA project, the
layout-generation mechanism, per-supplement layout signatures, and the ingestion path
into the RCP Standard Data Model (one row per test result).

---

## 1. VBA project inventory

Extracted with `olevba` from `xl/vbaProject.bin` (34–45 modules per workbook; the module
count grows with the number of supplements imported, because every supplement tab carries
its own `SheetNN.cls` event module).

| Module | Kind | Role |
|---|---|---|
| `ThisWorkbook.cls` | class | Open/close hooks; kicks off ribbon + data push |
| `Sheet1.cls` ("A") | class | Control-sheet events; `addRequiredTrueToProgramList` builds the required-program list from column BL flags |
| `CreationlModule.bas` | std | **Layout generator.** `Supplements()` creates every supplement file; `Overwrite_Control_Sheet()`, `removeSupplement()`, `Revise_APC()`; NABL logo stamping (`AddNABLToCreatedSheet`, `Save_Object_As_Picture`) |
| `CompletionControls.bas` | std | **Assembler.** `CheckSupplementProgess`, `ImportSupplements()/ImportSupplements2()` copy finished supplement sheets back into the master; `MoveSupplementBeforePhotoSheet[NABL]` fixes tab order; `SignOffCheckForm` |
| `RibbonControls.bas` | std | Custom ribbon: `Control_Sheet` (create), `Check_For_Completion` (import), `Create_PDF`, `SendToWebNoPDF`, `LabNumberChange`, `Revision`, NABL add/remove, tab show/hide toggles |
| `FunctionControls.bas` | std | `FileExists`, `SheetExists`, hide/unhide tab helpers, Infinity (IE) scraping: `GetDataUsingIE`, `getInfiniyColorSize` |
| `APC.bas` | std | **Data push.** `ProcessTechnicalWorksheetDataPush` serialises the Abstract + supplement registry to XML and POSTs to the lab web service; `GetSupplementCodeFromName` (canonical name→code map); obfuscated password getters (workbook `014`, sheets `410`, overwrite `oops`) |
| `TW_General.bas` | std | Web-service config (`sheetName="Abstract"`, `FirstSheetName="A"`, service key, URL, timeouts), `GetAutofillData` |
| `ImagePushFunctions.bas` | std | Pushes Photo Sheet images to the service |
| Forms (`DecorationForm`, `ElasticForm`, `OrnamentationForm`, `HideUnhideForm`, `SignOffForm`, `StrengthDataSheet`, `SeamSlippageData`, …) | frm | Data-entry dialogs used by analysts on specific supplements |
| `SheetNN.cls` (one per tab) | class | Per-tab `Worksheet_Change`/button handlers (ratings recalc, show/hide of overflow blocks) |

## 2. How the workbook layout gets generated

The layout is **not** built cell-by-cell at run time. It is assembled from a library of
pre-formatted template workbooks:

1. **Master template**: an "Apparel Master Worksheet" holds control sheet `A` plus the
   permanently present tabs (`Photo Sheet`, `Photo Sheet 2`, `Data Sheet`, `Data Sheet 2`,
   hidden `Abstract`, hidden `Online_Content`).
2. **Create** (`RibbonControls.Control_Sheet` → `CreationlModule.Supplements`):
   * Sheet `A` named ranges drive everything: `LabNumberReference` (=A!J101),
     `ItemDescriptionReference` (=A!J110), `ColorListReference` (=A!J114:J143),
     `RequiredProgram` (=A!R254:R292), `AllSupplement{Created,Done,Imported,Deleted}Column`
     (BE/BF/BG/BK 254:292).
   * For each registry row 254–291 with `Req.=1`, the matching template
     `S:\Apparel Supplements\<name>.xlsm` is opened, the lab number is written into that
     template's designated cell (e.g. `Weight!H37`, `Colorfastness_Washing!G38`,
     `Fiber_Content!I37`, `Strength_Performance!J37`, `Color_Approval!M44`,
     `Childrens_Construction_4-20!I92` …), the colour list is pasted (e.g. into `B4` of
     the colorfastness templates), the NABL logo is stamped if `A!X96=1` and the file name
     starts with `INSL`, and the file is saved as
     `S:\Apparel\<discipline>\<LabNumber><CODE>.xlsm` (retrying up to 25×).
   * Creation timestamps land in `A!BU254+`, and the C/D/I/K status flags flip to 1.
3. **Analysts fill in the standalone supplement files** (forms + sheet code compute
   averages, shrinkage %, ratings, and write `SUPPLEMENT RATING`/`ENTRY DATE`).
4. **Import** (`Check_For_Completion` → `CompletionControls.ImportSupplements`):
   each finished file is opened from `S:\Apparel\<discipline>\Finished\` and its report
   sheet(s) are `Sheets(...).Copy After:=` into the master — including conditional
   overflow sheets (`Fiber_Content_2/_3`, `FC_Worksheet_*`, `Micron Count (n)`,
   `TP_Data`, `Prop_65`, `Treated_Product`, `Weight (2)`, …) whose presence is signalled
   by flag cells such as `DA1`, `DB1`, `DA3`, `IA1`. Page-setup zoom is normalised
   (88–93 %), tabs are re-ordered before the Photo Sheets.
5. **Push** (`APC.ProcessTechnicalWorksheetDataPush`): on save, the hidden `Abstract`
   sheet is (re)built (`SetAbstractStyle`; A2=worksheet number, A5=lab report number,
   A8=overall rating, A12=server document key, audit trail appended below) and an XML
   payload (`service_key`, `document_key`, `lab_report_number`, `overall_rating`,
   `item_description`, plus one `<rowNNN>` per required supplement with
   name/code/created/done/imported/rating read from `A` rows 254–291, cols H/BE/BF/BG and
   N&P) is POSTed to the internal web service.

So the workbook you receive = master template + N imported supplement sheets, each of
which is a fill-in of a fixed, versioned template. That is why layout signatures are
stable per supplement type.

## 3. Supplement enumeration (registry on sheet `A`, rows 254–291)

| Row | Supplement (col H) | Code (BQ) | Save folder (BP) | Lab-No anchor in template |
|---|---|---|---|---|
| 254 | Labeling | `L` | S:\Apparel\Labeling\ | `Labeling!M937` |
| 255 | Fiber Content | `FC` | S:\Apparel\Fiber Content\ | `Fiber_Content!I37` |
| 256 | Colorfastness - Washing | `CW` | S:\Apparel\Colorfastness Washing\ | `Colorfastness_Washing!G38` |
| 257 | Colorfastness - Performance | `CP` | S:\Apparel\Colorfastness Performance\ | `Colorfastness_Performance!G37` |
| 258 | Workmanship / Appearance | `WA` | S:\Apparel\Workmanship, Appearance\ | `Workmanship_Appearance!I212` |
| 259 | Weight | `W` | S:\Apparel\Weight\ | `Weight!H37` |
| 260 | Thread / Yarn Count | `TC` | S:\Apparel\Thread Count\ | `Thread_Count!H37` |
| 261 | Strength Performance | `SP` | S:\Apparel\Strength Performance\ | `Strength_Performance!J37` |
| 262 | Color Approval | `CA` | S:\Apparel\Color Approval\ | `Color_Approval!M44` |
| 263 | Dimensional Stability | `DS` | S:\Apparel\Dimensional Stability\ | `Dimensional_Stability!M37` |
| 264 | Socks/Hosiery | `SO` | S:\Apparel\Sock\ | `Sock_Hosiery!K40` |
| 265 | Zipper Strength | `Z` | S:\Apparel\Zipper Strength\ | `Zipper!H37` |
| 266 | Wicking/Breathability/Quick Dry | `WI` | S:\Apparel\Wicking\ | `Wicking!G37` |
| 267 | Stain Properties | `S` | S:\Apparel\Stain Properties\ | `Stain_Properties!H37` |
| 268 | Smoothness Appearance | `SA` | S:\Apparel\Smoothness Appearance\ | `Smoothness_Appearance!K37` |
| 269 | Flammability | `FL` | S:\Apparel\Flammability\ | `Flammability!K37` |
| 270 | pH (Chem lab) | `CH` | S:\Apparel\Chem lab\ | `pH_Lead!E37` |
| 271 | Water Performance | `WP` | S:\Apparel\Water Performance\ | `Water_Performance!G37` |
| 272 | Pilling / Snagging Resistance | `P` | S:\Apparel\Pilling\ | `Pilling!G37` |
| 273 | Seam, Button, Bra Analysis | `SB` | S:\Apparel\Seam, Button Analysis\ | `Seam_Button_Bra!G37` |
| 274 | Fabric / Sweater Analysis | `SW` | S:\Apparel\Sweater Analysis\ | `Fabric_Sweater!L154` |
| 275 | Formaldehyde/Silvadur | `F` | S:\Apparel\Formaldehyde\ | `Formaldehyde!G37` |
| 276 | Safety 0-5T (+ RSHC 0-5T) | `CSY` | S:\Apparel\Safety 0_5T\ | `Childrens_Construction_0-5T!I92` |
| 277 | Safety 4-20 (+ RSHC 4-20) | `CSO` | S:\Apparel\Safety 4_18\ | `Childrens_Construction_4-20!I92` |
| 278 | Measurement - Accessories | `A` | S:\Apparel\Accessories\ | `Accessories!K28` |
| 279 | Measurement - Toddler | `M` (`M_NIT`) | S:\Apparel\Measurement\ | Measurement_NIT |
| 280 | Measurement - Boy/Girl | `M` (`M_BOY_GIRL`) | S:\Apparel\Measurement\ | Measurement_BG |
| 281 | Measurement - Men's | `M` (`M_MENS`) | S:\Apparel\Measurement\ | Measurement_M |
| 282 | Measurement - Women's | `M` (`M_WOMENS`) | S:\Apparel\Measurement\ | Measurement_MWJ |
| 283 | Measurement - Sock / Misc. | `M` (`M_MISC`) | S:\Apparel\Measurement\ | Measurement_Misc |
| 284–287 | CPSC Measurement Infant/Toddler/Boy/Girl | `M` (`M_CPSC_*`) | S:\Apparel\CPSC_Measurement\ | CPSC_* |
| 288 | Stretch Properties | `ST` | S:\Apparel\Stretch Properties\ | Stretch_Properties |
| 289 | RSHC - Adult Acc / Prop 65 | `RC` | S:\Apparel\RSHC\ | RSHC |
| 290 | Moisture Management / UV | `UV` | S:\Apparel\Moisture_UV\ | Moisture_UV |
| 291 | Blanket Flammability | `BF` | S:\Apparel\Blanket Flammability\ | Blanket_Flammability |

Conditional companion tabs imported alongside a supplement: `TP_Data`, `Prop_65`,
`Treated_Product` (Labeling, flags `Labeling!DA1/DB1/DB2`); `FC_Worksheet[_2/_3]`,
`Fiber_Content_2/_3`, `Micron Count (n)` (Fiber Content, flags `DA3/DA4`, `IA1`);
`Safety_Data_4-20`, `RSHC_4-20`, `RSHC_4-20-Data-PreviousTesting` (Safety);
`Weight (2)` (second fabric weight block).

## 4. Shared layout grammar (all supplement tabs)

```
rows 1..~34   STAGING GRID (off-print, mostly hidden): raw instrument entries,
              per-colour sample grids, pick-lists, boolean flags, die sizes, etc.
              The printable report references these via formulas.
row ~35..46   ANCHOR BLOCK:
              "SUPPLEMENT RATING:"  -> value right of label (PASS/FAIL/MONITOR)
              "LAB REPORT No.:"     -> value right of label (= file name, e.g. ARSL3087476)
              "ENTRY DATE:"         -> value right of label (analyst save timestamp)
              (the LAB REPORT cell is exactly the one CreationlModule wrote at creation)
row ~47+      REPORT BODY: repeating DATA BLOCKS
              header row  = row containing a cell whose text is exactly "RATING";
                            sibling labels name the columns (TEST CONDUCTED, RESULT,
                            REQUIREMENT, ACTUAL, SPECIFIED, Observation n, COMMENTS, …)
              banner rows = label-only rows: UPPERCASE => section, otherwise specimen
                            (colour / "Colour - Size: M" / "SIZE:" + size)
              data rows   = one row per test result; requirement often split as
                            comparator cell ("≥", "≤") + numeric cell to its right
footer        "Textile Specialist Initials:" / "Tech Initials:" sign-off + NABL logo
far-right     hidden helper columns (AA..EA): mirrored values, P/F flags, 0/1 counters
              feeding the SUPPLEMENT RATING roll-up
```

**Null markers**: `---` (empty slot / not tested), `N/A`, blank, and bare comparators
(`≥` with no number). Untested template rows may still carry a pre-filled `P` in the
RATING column — a row counts as a *result* only if its ACTUAL/RESULT cell is non-null.
**Rating domain**: `P` (pass), `F` (fail), `M` (monitor), `N/A`; supplement-level
`PASS`/`FAIL`/`MONITOR`.

## 5. Per-supplement layout signatures

Header fingerprint = the labels on the RATING header row; anchors = label cells located
by text search (value in nearest non-empty cell to the right). Machine-readable version:
`layout_signatures.json` (generated by `rcp_ingest.py --signatures`).

| Tab | Anchors (label→value cell, typical) | Header fingerprint (first block, row ≈47) | Data-block grammar |
|---|---|---|---|
| `Labeling` | rating per section only | `RATING` @ L; label col D | Checklist: label rows + `***OVERALL <topic> RATING` roll-ups per section (Country of Origin, Manufacturer ID, Fiber Content, Care, …) |
| `Online_Content` (hidden) | `LABORATORY REPORT No.` @ P104 | `LABELED CLAIM | VERIFICATION METHOD | RATING | COMMENTS` @ B/F/M/P120 | Claim rows, one per labelled claim |
| `Fiber_Content` | SR @ D35/K35, Lab @ I37, Date @ I39 | `Sample Material Evaluated | % | Labeled Fiber Content | % | Actual Fiber Content | RATING` @ B/D/F/H/I/T47 | One row per material/fibre; overflow tabs `Fiber_Content_2/3` |
| `Colorfastness_Washing` | SR @ G37, Lab @ G38, Date @ G39 | `TEST CONDUCTED | RESULT | REQUIREMENT | RATING` @ B/D/G/I47 | Per colour: banner, then grade rows (SHADE CHANGE, MULTI-FIBER ACETATE…WOOL, CROCKING DRY/WET); req = `≥`(G) + grade(H) |
| `Colorfastness_Performance` | SR @ G36, Lab @ G37, Date @ G39 | same as CW | Sections per exposure (Perspiration AATCC 15, Light, Water, Crocking AATCC 8/116, Accelerated Laundering AATCC 61…) |
| `Workmanship_Appearance` | Lab @ I212 | `RATING` @ K; label col B | Checklist sections (Construction/Workmanship, Color Defect, Fabric Defect, General Appearance after Laundering) + `***OVERALL` roll-ups |
| `Weight` | SR @ H35, Lab @ H37, Date @ H39 | `TEST CONDUCTED | ACTUAL (oz/yd²) | ACTUAL (g/m²) | SPECIFIED (oz/yd²) | SPECIFIED (g/m²) | ACTUAL<or>SPECIFIED | RATING` @ B/C/D/E/H/K/M47 | One row per colour; staging grid rows 3–33 holds 5 die-cut specimen weights; second block `UNIT WEIGHT` (G-label rows, H/J/K/M) |
| `Thread_Count` | SR @ H35, Lab @ H37, Date @ H39 | `TEST CONDUCTED | ACTUAL | SPECIFIED | DIFFERENCE (±) | REQUIRED TOLERANCE (%) | RATING` @ B/D/G/H/I/J47 | Ends-and-picks rows per colour; second block @ ~202 |
| `Strength_Performance` | SR @ J35, Lab @ J37, Date @ J39 | `TEST CONDUCTED | RESULT | REQUIREMENT | RATING` @ B/G/J/M47 | Per test (Tensile ASTM D5034, Seam ASTM D1683, Tear…), per colour: WARP 1..3/WARP:, FILL 1..3/FILL:; result G + unit I, req `≥`(J)+value(K)+unit(L) |
| `Color_Approval` | SR @ M42, Lab @ M44, Date @ M46 | `TEST CONDUCTED | RATING` @ B/O49 | Shade band / approval rows per colour |
| `Dimensional_Stability` | SR @ M35 area, Lab @ M37, Date @ M39 | `TEST CONDUCTED | Original Size (in.) | Size After Washing (In.) | Shrinkage / Growth | Requirement | RATING` @ B/G/K/M/N/Q47 | Per specimen (`Colour - Size: X` banner): Length/Width (+After Ironing); staging trio #1..#3 + AW #1..#3 at T..AC; 2nd block Dry Cleaning @ ~232; skewing blocks (`GARMENT SKEWING`, `FABRIC SKEWING`) use Width/Length/Torque cols |
| `Smoothness_Appearance` | SR @ K35, Lab @ K37, Date @ K39 | `TEST CONDUCTED | Observation 1 | Observation 2 | Observation 3 | Average | Requirement | RATING` @ B/G/I/K/M/O/Q47 | Per colour; blocks repeat @ 172/297 for other fabric/garment variants |
| `Pilling` | SR @ G35, Lab @ G37, Date @ G39 | `TEST CONDUCTED | AFTER WASH | REQUIREMENT | RATING` @ B/D/G/I47 | GRADE: row per colour; blocks @ 172 (GRADE) and 327 (RESISTANCE/snagging) |
| `Formaldehyde` | SR @ G35, Lab @ G37, Date @ G39 | `TEST CONDUCTED | SPOT TEST AATCC 94 | FREE FORMALDEHYDE (ppm) JIS L 1041 | RATING` @ B/D/G/I47 | Row per colour; block 2 = previous-testing references (Description/Report No./Date), block 3 = Silvadur |
| `Flammability` | two SR anchors @ J34/J36, Lab @ K37, Date @ K39 | per-section grids (1610/1611 + children's sleepwear) | Specimen grids with burn times, Face/Back, Original vs After 50 Launderings |
| `Measurement_*` / `CPSC_*` | SR @ S26, Lab @ S28, Date @ S30 | `Tolerance -/+ | POM # | Measurement Location | Measurement Description | Mfg. Spec.(in.) | Actual Flat | Actual Circ. | Difference +/- | RATING` @ A/D/H/I/M/Q/S/T/U/V + repeated per size block (rows 39/90/141/192/243…) | One block per garment size (`#n` + `SIZE:` banner); one row per point-of-measure |
| `Childrens_Construction_*` / `Childrens_Safety_*` | SR @ I91, Lab @ I92, Date @ I93 | `RATING | COMMENTS` @ G/H102 | Regulatory checklist rows grouped by UPPERCASE requirement banners (small parts, cords, labeling, flammability…) |
| `RSHC_*` | SR @ J34, Lab @ J35 | `RATING | COMMENTS` @ I/J40 | Restricted-substances checklist (lead, phthalates, Prop 65…), pointers to chemistry report / previous-testing data table |
| `Safety_Data_4-20`, `RSHC_4-20-Data-PreviousTesting`, `FC_Worksheet*` | — | — | Raw data/staging companions, excluded from result extraction |
| `A`, `Abstract`, `Photo Sheet*`, `Data Sheet*` | — | — | Control, push target, media — no test results |

## 6. RCP Standard Data Model landing (one row per test result)

`rcp_ingest.py` lands every workbook into a flat `rcp_test_results.csv` fact table:

| Column | Source |
|---|---|
| `source_file` | ingested workbook |
| `lab_report_number` | named range `LabNumberReference` (A!J101); cross-checked against each tab's LAB REPORT No. anchor |
| `item_description` | named range `ItemDescriptionReference` (A!J110) |
| `overall_rating` | overall-rating anchor on sheet `A` |
| `supplement_tab` / `supplement_code` / `supplement_name` | tab name + registry/`GetSupplementCodeFromName` mapping |
| `supplement_rating`, `entry_date` | tab anchor block |
| `section` | nearest UPPERCASE banner (test method, e.g. `PERSPIRATION - AATCC 15`) |
| `specimen` | colour / size banner row (`Black Soot`, `Black - Size: M`, size from `SIZE:` rows) |
| `test_name` | row label (TEST CONDUCTED / Measurement Location / claim / requirement text) |
| `property` | secondary descriptor (POM #, Measurement Description) |
| `actual_value` | RESULT / ACTUAL / GRADE / observation / measured value |
| `specified_value` | REQUIREMENT / SPECIFIED / Mfg. Spec (comparator + value merged, e.g. `≥ 3.5`) |
| `tolerance`, `difference` | tolerance and difference columns where present |
| `rating` | P / F / M (invalid or pre-filled template ratings blanked) |
| `comments` | COMMENTS column where present |
| `source_row`, `source_cells` | full lineage back to the workbook cells |

Grain rules: a row is a test result iff it has a label and a non-null ACTUAL value (or,
for checklist-style blocks without a value column, a valid RATING). `---`/`N/A`/bare-
comparator slots, `***OVERALL` roll-ups, size banners and sign-off rows are excluded.

Run:

```bash
python3 rcp_ingestion/rcp_ingest.py ARSL3085333.xlsm ARSL3083546.xlsm ARSL3087476.xlsm \
    -o rcp_test_results.csv --signatures layout_signatures.json
```

Results for the three provided workbooks: **190 test-result rows**
(ARSL3085333: 26, ARSL3083546: 76, ARSL3087476: 88 — `samples/rcp_test_results.csv`),
spot-validated per-tab against independent counts of rows carrying both a non-null
ACTUAL cell and a P/F/M rating (e.g. CP 14/14, Measurement MWJ 32/32, SP 2/2).
Untested supplements (e.g. wb3 Fiber Content, where actual fibre content is `---`/NR)
correctly yield zero result rows.

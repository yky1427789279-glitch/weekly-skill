# Failure playbook

Every failure mode below is handled by the pipeline with an explicit exception; your job is to
choose the best available action and keep the result honest. `status` is `partial` when a core
check fails — that is the correct output when something essential is missing, not a reason to
hide the failure.

## Environment

| Situation | What the pipeline does | What you do |
|---|---|---|
| `python-pptx` / `pymupdf` / `pillow` missing | `doctor` attempts `pip install` (short timeout) and reports the outcome; `build` raises `DeckBuildError` if python-pptx is still missing | install manually (`pip install python-pptx pymupdf pillow`), rerun `doctor`; if install is impossible, report the blocker in the final answer — no PPTX can be produced |
| LibreOffice missing | `export` writes `EXPORT_TOOL_MISSING` (error), no PDF/previews, render checks `skipped`, `export_artifact.exists=false`, result `partial` | check for `soffice`/`libreoffice` in the runtime, set `OFFICE_BIN` if it lives in a non-standard path (env `OFFICE_BIN=/path/to/soffice`), rerun `export` + `finalize`; if the runtime exposes an `office-renderer` tool only, convert `presentation.pptx` to PDF with it and run `export --pdf-source /path/external.pdf`; otherwise deliver the PPTX + records and state the missing PDF |
| LibreOffice present but conversion fails | `EXPORT_FAILED` with soffice stderr tail in `render_report.export.stderr_tail` | rerun once (first run may race a profile lock); check disk space and that the PPTX opens (`static_package_qa` would fail on a corrupt package); try `soffice --headless --convert-to pdf` manually with a temp `-env:UserInstallation` |
| `pdftoppm`/`pdftotext`/`pdffonts` missing but PyMuPDF present | previews and PDF inspection use PyMuPDF; poppler is only a fallback | nothing |
| No CJK font on the system | build still works (theme font names are kept); PDF export substitutes | `render_fonts` warns and lists the PDF fonts; disclose in `uncertainty`; do not change the theme font |
| `pip`/network blocked | `doctor` reports `auto_install.ok=false` | use what is installed; if python-pptx is missing, stop and report |

## Inputs

| Situation | What the pipeline does | What you do |
|---|---|---|
| No `target-template.pptx` | neutral 16:9 template generated at runtime, `TEMPLATE_MISSING` (warning), `build_template_profile.json` is written from it; `template_inheritance` compares against it | proceed; state in `uncertainty` that no template was supplied |
| Template contains sample slides | removed before composing; `TEMPLATE_SAMPLE_SLIDES_REMOVED` (info) | if a sample page was actually required, add it to the plan as a normal slide with evidence |
| No `artifacts/slide-workorder.json` | `WORKORDER_MISSING` (warning); mode/count from `case.json`/`task.md`/defaults; `open_questions` lists gaps | infer from `task.md`; record the inference in the plan `uncertainty`; do not invent per-slide instructions |
| Edit/adapt requested but starting deck missing | downgrade to build, `STARTING_DECK_MISSING` (error → `partial`) | check `editing/` and `adaptation/` names; pass `--starting-deck PATH` if it exists elsewhere; otherwise deliver the build and say so |
| Starting deck is a scanned PDF instead of PPTX | PDF is indexed as evidence, not as deck; edit mode has no base → same as above | report; with no base deck, edit mode is impossible |
| PDF has no extractable text (scanned) | `PDF_TEXT_EMPTY` (warning), few or no units; figures may still be extracted by page region render | rely on other sources (notes, tables, supplied images); if nothing else exists, keep the deck minimal (cover + clearly labelled open question) and put the gap in `uncertainty`; never invent paper content |
| Paper PDF plus a conference abstract with different numbers | both indexed; numeric audit checks each slide against its own cited ids | cite the primary paper for slide numbers; note the discrepancy in `uncertainty` |
| Multiple candidate templates/decks | hint-based selection (`template`, `master`, `editing`, `starting`, `adaptation`), then first/second fallback; candidates listed in `case_brief.pptx_candidates` | inspect the brief; override with `inspect --template PATH --starting-deck PATH` if the choice is wrong |
| Requested slide count smaller than the natural narrative | `suggest_roles(n)` compresses (≤5 slides: cover–background–method–result–conclusion; 6–7 adds agenda/closing) | merge result slides, drop agenda; keep one takeaway per remaining slide and move detail to notes |
| Very large slide count (≥16) | `suggest_roles` expands with extra result/discussion slots; `auto-plan` max 14 unless `requested_slide_count` says more | group results into sections with `section` slides; reuse the same evidence ids |

## Plan and build

| Situation | What the pipeline does | What you do |
|---|---|---|
| `validate-plan` reports `plan.unmatched_number` | the token is not in the cited evidence, metadata or exemptions | quote the number as in the evidence (`91.4%` not `91%`), cite the right unit, add a `derived_numbers` entry with formula, or remove the number; never add an exemption for a data number |
| `plan.unknown_evidence` / `plan.unknown_figure` | typo or asset not extracted | list ids from `find-evidence` / `figure_index.json`; a figure without an extracted `file` cannot be placed — use the caption as bullet evidence |
| `plan.edit_slide_without_evidence` / `plan.missing_evidence` | new/updated content has no ids | add the ids you used; if the change is purely stylistic (e.g. typo fix), keep the original evidence ids on the slide |
| `plan.locked_slide_modified` | a locked slide has content fields or a non-`keep` action | set `edit.action: "keep"` and remove the fields, or ask whether the lock applies via `change_requests` note (`not_applicable`) |
| `plan.title_long` / `bullet_long` warnings | text above target width units | shorten to ≤48 / ≤66 units; the builder can shrink, but smaller text is worse than shorter text |
| `LAYOUT_WARNING` + `FONT_AUTOSHRINK` | bullets still overflow at the 11 pt floor | split the slide, cut 1–2 bullets, or move detail to notes; rebuild |
| `plan.unknown_layout` | layout name not in the template | use `auto` or a name printed in `template_profile.json` |
| `plan.figure_placement` | placement not in `right/left/top/bottom` | fix the value |
| `plan.unsupported_edit_op` | op name not in the supported set | use a supported op or field-level update; check the skipped op in the change record |
| `plan.table_truncated` / `TABLE_ROWS_TRUNCATED` | data table has more rows than `max_rows` | raise `max_rows` (≤10) or accept and disclose |
| `plan.language_mismatch` | zh/en plan with mostly the other language on content slides | translate titles/bullets/notes or set `language` to the deck's real language |
| `plan.instruction_unmapped` | workorder instruction not in `change_requests` | add `{instruction_id, status, detail}` for every instruction |
| `plan.internal_leak` / `editorial_label` | workflow words or editorial labels on slides | rewrite as a direct statement; move meta commentary to notes |

## Render and finalize

| Situation | What the pipeline does | What you do |
|---|---|---|
| `render_text_fidelity` warn/fail | PDF page text missing some paragraph text (usually clipping, autofit overflow, or glyph issues) | open `preview/slide-XX.png` for the listed slides; shorten text or split; check unsupported glyphs (emoji, rare symbols) |
| `render_overflow_clipping` warn | a text block touches a page edge | shorten title/bullets or change placement |
| `render_overflow_clipping` fail (`blank page`) | a slide rendered empty (e.g. only an image that failed to load, or no text) | check the slide has visible content; fix the figure asset or add text; rebuild |
| `render_fonts` warn | PDF uses substituted fonts (e.g. Carlito for Calibri, Liberation Sans for Arial) | expected under LibreOffice with metric-compatible substitutes; disclose in `uncertainty`; if a CJK font is missing and CJK glyphs are dropped (fidelity fail), install a CJK font and re-export |
| `figure_policy` fail (crop / PPI <48) | picture cropped or too low resolution | the builder never crops; a crop means an edit op or template picture was kept — replace it; lower PPI → use `placement: right` or a smaller figure |
| `static_package_qa` fail (`pptx.invalid_zip` etc.) | package corrupt or invalid relationship | rebuild; if the template itself is corrupt, the build may fail earlier — report |
| `edit_scope_preservation` fail | a locked slide or a `keep` slide changed | remove the offending plan fields/ops; locked and unchanged slides must be `keep` with no content fields; rebuild (each build starts from the starting deck, so this is recoverable) |
| `workorder_coverage` fail / warn | fail: an instruction is unmapped or `not_applicable`; warn: `partial` | map every workorder `slide_instructions[i]` in `change_requests` with status `applied`/`partial` and a `how`/`note`; actually address the instruction on the named slide, or genuinely declare `partial` with a reason |
| Result is `partial` after everything | one or more core checks failed | read `partial_reasons`, fix the fixable ones within budget; if none remain, report `partial` with the exceptions and limitations as the honest outcome |

## Budget exhaustion

If you are running out of requests/time, prioritise in this order: (1) every workorder
`slide_instruction` mapped and its slide content actually addressed, (2) numbers, captions and
figure fidelity, (3) a valid `presentation.pptx` with a built version, `export` and `finalize`
so `result.json` exists, (4) version/diff records and extra checks. `all` writes a preliminary
`result.json` right after build and skips export when `SLIDESKILL_BUDGET_SECONDS` (default 900)
is nearly exhausted; an honest `partial` result with a clean PPTX beats an unfinished run, but
do not trade instruction coverage or page quality for bookkeeping. `status` tells you which
stage is missing.

## What never to do

- Do not write a PDF or PNG by hand and present it as an export.
- Do not edit `result.json`, `compliance_report.json` or `plan_validation.json` by hand to turn
  a fail into a pass; fix the plan and rerun.
- Do not add `number_exemptions` for data numbers that are not in the evidence.
- Do not delete failing checks or skip `finalize`.
- Do not fabricate evidence ids, quotes, locators, authors, years or numbers.
- Do not change the template's master/layout/theme to make a slide fit; shorten the text.

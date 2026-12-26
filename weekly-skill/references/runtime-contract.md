# Runtime contract

## Inputs (read-only)

| Path | Used for |
|---|---|
| `/input/case.json` | `case_id`, task text, optional `mode` / `language` / `slide_count` / `sources` / `output_contract` |
| `/input/task.md` | user instruction; parsed for slide count, language, mode, title hints (metadata, never evidence) |
| `/input/material.json` | title, authors, venue, year, source file mapping |
| `/input/artifacts/slide-workorder.json` | `mode`, `desired_slide_count`, `template`, `starting_deck`, `locked_slides`, `slide_instructions[]`, `language`, `audience`, `footer`, `preserve`, `constraints` |
| `/input/target-template.pptx` | build mode: template (master / layouts / theme / slide size inherited) |
| `/input/editing/starting-deck.pptx`, `/input/adaptation/starting-deck.pptx` | edit/adapt mode: the deck under revision |
| `/input/resources/**` | paper PDF, notes (md/txt/tex), CSV/XLSX, DOCX, images, JSON |

Discovery rules (`sslib/intake.py`): all files under `/input` are classified by extension; files
whose basename is `case.json`, `material.json`, `slide-workorder.json`, `workorder.json`,
`config.json`, `challenge.json`, `resources.yaml`, `task.md`, `instruction.md`, `prompt.md`
and everything under `environment/` are **metadata** and never indexed as
evidence. Other files under `artifacts/` (e.g. supplementary PDFs or tables placed there) are
indexed as normal sources; only the known metadata basenames are excluded. The template and
starting deck are excluded from evidence. Everything else is a source `S1, S2, …`, ordered
pdf → docx → text → table → image → json → other.

Contract interpretation precedence (`case_brief.json` records the source of each field):
workorder field → case.json field → task.md regex → default. Key matching is case- and
separator-insensitive (`desired_slide_count`, `slideCount`, `slide_count` all normalise to the
same key). CLI flags `--mode --slides --template --starting-deck` override everything and say so
in `mode_source` / `slide_count_source`. Anything that could not be determined is written to
`open_questions` and reported in `checks.inputs_and_contract` (warn, never silently guessed).

`output_contract` is read from `case.json` whether it is a list of field names, a dict keyed by
field names, or a dict with `fields` / `required_fields` / `properties`. `finalize` checks the
case contract plus the seven default root fields; a case-required field the pipeline does not
populate natively is emitted as `null` and disclosed in `uncertainty`.

## Working files (`/app/work`)

| File | Produced by | Content |
|---|---|---|
| `state.json` | every command | stage timeline, exceptions, events, current version |
| `env_report.json` | doctor | tool availability, verdict flags |
| `case_brief.json` | inspect | interpreted contract, assets, sources, metadata files, workorder, open questions, exceptions |
| `template_profile.json` | inspect | template geometry: slide size, theme fonts/colours, sha256, layouts with placeholder boxes, fingerprint |
| `starting_deck_profile.json` | inspect (edit) | per-slide titles, layouts, shape names, notes, pictures |
| `starting_deck_struct_profile.json` | inspect (edit) | same structure as `template_profile` → used for inheritance comparison |
| `evidence_index.json` | prepare | sources, units (`E-…`), stats, exceptions |
| `figure_index.json` | prepare | `FIG-…` figure assets, `TAB-…` PDF table captions, `DATA-…` data tables (with `rows`), supplied images |
| `outline.md` | prepare | source sections, captions, figure/table inventory, frequent numeric tokens |
| `slide_plan.json` | plan-template / auto-plan / you | the authored plan (single source of truth for the deck) |
| `plan_validation.json` | validate-plan / build / finalize | errors, warnings, stats, per-slide numeric audit |
| `build_template_profile.json` | build | profile actually used for inheritance (template, starting deck, or generated default) |
| `versions/<diff>.json`, `versions.json`, `change_records.json` | build / rollback | page-level diffs, snapshots index, change record rounds |
| `render_report.json` | export | LibreOffice invocation, PDF pages/blocks/fonts, preview paths, exceptions |
| `compliance_report.json` | finalize | all checks with status/expected/actual |
| `figures/*.png` | prepare | extracted figure images |

## Deliverables (`/app/output`)

`presentation.pptx` (editable, template-inheriting), `presentation.pdf` (real export when
LibreOffice is available), `preview/slide-XX.png` + `preview/montage.png`,
`plan.json`, `claim_source_map.json`, `time_record.json`, `change_records.json`,
`versions.json` + `versions/vN_presentation.pptx` snapshots + `versions/diff_*.json`,
`compliance_report.json`, `render_report.json`, `DELIVERY_NOTES.md`, `result.json`.

### `result.json` root fields

| Field | Type | Content |
|---|---|---|
| `case_id` | string | from case.json / workorder / material / input dir |
| `status` | `ok` \| `partial` \| `failed` | derived from checks; `partial` lists `partial_reasons` |
| `editable_source` | object | `path`, `rel_path`, `editable`, `sha256`, `bytes`, `slide_count`, `slide_size_in`, `inheritance` (reference, fingerprints, theme fonts/colours, layouts used), `current_version`, `versions` |
| `export_artifact` | object \| null | when exported: `path`, `sha256`, `bytes`, `pages`, `page_size_pt`, `engine`, `preview_dir`, `previews[]`, `montage`, `render_report`; otherwise `{exists:false, reason, exceptions}` |
| `content_map` | array | one entry per delivered slide: `slide`, `role`, `title`, `claim`, `claims[]` (field, text, evidence, cited, verification, lexical_overlap), `evidence[]` (id, source_id, locator, page, section, kind, quote), `figures[]`, `tables[]`, `speaker_notes`, `notes_present`, `source_anchor`, `time_sec`, `plan_ref`, `edit`, `evidence_status` |
| `compliance_checks` | object | `overall` (`pass`/`pass_with_warnings`/`fail`), `summary{pass,warn,fail,skipped}`, `checks[]` with `id`, `title`, `status`, `expected`, `actual`, `detail` |
| `exceptions` | array | `{code, severity, message, effect, mitigation, where}` — deduplicated |
| `provenance` | object | skill name/version/dir, mode and its source, language, audience, input file records with sha256, pipeline engines |
| `plan` | object | plan path, roles, requested vs delivered count, policy, `slide_count_matches_workorder`, `change_requests` |
| `claim_source_map` | object | path + counts (`entries`, `with_evidence`, `cited`, `cited_low_overlap`, `untouched_not_reverified`) and a `wording_note`: `cited` means an evidence id is attached and a quote sentence is provided — a citation check, not a semantic entailment check |
| `time_record` | object | started_at/finished_at, per-stage durations from `state.json` |
| `change_records` | object | path, rounds, current round (what changed, diff summary, changed slides, rollback command) |
| `versions` | object | path, current version, items (version, created_at, label, reason, snapshot, sha256, slide_count, changed_slides) |
| `uncertainty` | array of strings | plan-declared uncertainty + check-derived caveats (untouched slides not re-verified, font substitution, autoshrink, missing export) |
| `limitations` | array of strings | method limits (numeric audit checks presence not scientific truth; visual quality needs preview inspection; figure redraw policy) |
| `metrics` | object | slides, roles, evidence refs, numeric checked/matched/rate, claims cited / cited_low_overlap / untouched_not_reverified, notes present, compliance summary |
| `workorder` | object | interpreted contract subset + open questions |
| `human_review` | object | `unverified_slides`, `unmatched_numbers`, `low_overlap_claims`, `exempted_numbers` (token, reason, auditable), `derived_numbers` (text, formula, evidence, auditable), `low_ppi_figures`, `open_questions`, `preview_hint` |
| `deliverables` | array | every output file (rel_path, kind, bytes, sha256) |

### Status semantics

- `ok` — PPTX built, all core checks pass (warnings allowed).
- `partial` — at least one core check failed (missing/failed/stale export, count mismatch, numeric
  mismatch, template drift, static QA error, edit-scope violation, hash mismatch, unmapped or
  `not_applicable` workorder instruction) or the contract fields are incomplete.
  `partial_reasons` names the failed check ids.
- `failed` — no readable `presentation.pptx`.
- Adapt mode on a distinct target template: slides are rebuilt on the target template and the
  template is the inheritance reference (`ADAPT_ON_TARGET_TEMPLATE`, info). If `finalize` raises,
  a minimal contract-shaped `result.json` with `status: partial` and `FINALIZE_FALLBACK` is
  still written; `all` writes such a preliminary result right after build.

A `skipped` check means the precondition was absent (usually no PDF); it is never counted as a
pass and its cause is listed in `exceptions` and `limitations`.

### Exception codes (selection)

| Code | Severity | Meaning / effect |
|---|---|---|
| `TEMPLATE_MISSING` | warning | no template found → neutral 16:9 template generated |
| `STARTING_DECK_MISSING` | error | edit/adapt requested without a starting deck → downgraded to build, result partial |
| `WORKORDER_MISSING` | warning | contract derived from case.json/task.md/defaults |
| `MATERIAL_JSON_MISSING` | info | sources discovered by extension |
| `TEMPLATE_SAMPLE_SLIDES_REMOVED` | info | template contained sample slides; removed so only planned slides remain (master/layouts kept) |
| `ADAPT_ON_TARGET_TEMPLATE` | info | adapt mode with a distinct target template: every slide rebuilt on that template, empty plan fields seeded from the starting deck |
| `FINALIZE_FALLBACK` | error | finalize crashed; a minimal contract-shaped `result.json` (`status: partial`) was written |
| `RESULT_SKELETON` | info | written by `prepare`: result-first skeleton before build (status `partial`, null deliverables); `finalize` replaces it |
| `EXPORT_STALE` | error | `export_pdf` failed because the render report's `pptx_sha256` does not match the current `presentation.pptx` (re-run `export`) |
| `PDF_TEXT_EMPTY` | warning | scanned/image-only PDF; no text evidence extracted |
| `SOURCE_INDEX_FAILED` | warning | a source could not be indexed; other sources remain |
| `FIG_EXTRACT_FAILED`, `FIG_NO_IMAGE` | warning | figure asset unavailable as image |
| `EDIT_SOURCE_SLIDE_MISSING` | error | plan references a slide that does not exist |
| `TABLE_ROWS_TRUNCATED` | info | large data table shown with first `max_rows` rows (also an event) |
| `FONT_AUTOSHRINK` | info | bullets shrunk from base size to fit |
| `LAYOUT_WARNING` | warning | bullet text still overflows at the floor size |
| `EXPORT_TOOL_MISSING` | error | LibreOffice not found → no PDF, render checks skipped, partial |
| `EXPORT_FAILED` | error | LibreOffice produced no usable PDF |
| `PREVIEW_*` | warning | preview render fallback/failure |
| `CHECK_FAILED:<id>` | error | compliance check failed (detail in message) |
| `CHECK_WARN:<id>` | warning | compliance check warned |
| static QA codes | error/warning | `pptx.invalid_zip`, `pptx.shape_outside`, `pptx.possible_text_overlap`, `pptx.low_image_ppi`, `pptx.internal_term`, `pptx.external_relationship`, … |

## Tooling assumptions

Runtime tools that the skill can use: `python` (scientific-python), `pdf-text-tool` /
`pdf-render-tool` equivalents (PyMuPDF, poppler), `office-renderer` (LibreOffice `soffice`),
`font-discovery`. The scripts degrade explicitly when a tool is absent: PyMuPDF missing →
evidence indexing records `PYMUPDF_MISSING` (no PDF text is indexed; a scanned/empty PDF records
`PDF_TEXT_EMPTY`); preview rendering falls back to `pdftoppm`/`pdftotext` where present;
`soffice` → `EXPORT_TOOL_MISSING`.
`pip`-installable modules (`python-pptx`, `pymupdf`, `pillow`) are auto-installed by `doctor`
when missing (short timeout, best effort); a failure is reported, never hidden.

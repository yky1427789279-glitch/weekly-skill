# QA and compliance checks

`finalize` runs every check below against the delivered files and writes
`compliance_report.json` (embedded in `result.json.compliance_checks`). Each check is
`{id, title, status: pass|warn|fail|skipped, expected?, actual?, detail, ...}`.

Status derivation: `failed` if `presentation.pptx` is missing/unreadable; `partial` if any
check fails (core check or not) or the output contract is incomplete (`partial_reasons` names
the failed ids); otherwise `ok` (warnings allowed). `skipped` never counts as `pass`.

## Core checks (failure ⇒ `partial`)

| id | Verifies | Pass / warn / fail |
|---|---|---|
| `slide_count` | delivered slide count vs requested count and policy (`exact` → equal; `range`; edit: effective plan count == deck count) | fail on mismatch |
| `plan_validation` | `plan_validation.json` has no errors (structure, evidence ids, numeric audit, edit scope, instruction mapping, visible-text filter, language) | fail if errors |
| `template_inheritance` | final deck profile vs template profile (build, or adapt on a distinct target template) or starting deck profile (edit): slide size, theme sha256 (`theme.sha256`), theme fonts, master count, layout set, layouts used, fingerprint equality | fail on any drift or unprofiled deck |
| `numeric_audit` | `stats.numeric.unmatched == 0` over visible text, native table cells and `edit.ops` replacement text | fail otherwise |
| `static_package_qa` | adapted `qa_pptx.py` (profile `group-meeting`) on the final PPTX; in edit mode only **new** issues relative to the starting deck count | fail on errors, warn on warnings, skipped if module/PPTX unavailable |
| `export_pdf` | PDF exists and parses; pages == deck slides; page size == slide size (±1.5 pt); render report `pptx_sha256` == current PPTX sha256 (stale PDF → `EXPORT_STALE`) | fail if missing/failed/mismatch/stale |
| `render_text_fidelity` | every paragraph/table cell in the final deck (≥2 chars) is found in the corresponding PDF page text (whitespace/punctuation-insensitive, with a 60% chunk fallback for reordered runs) | ≥99% pass; ≥85% warn; <85% fail |
| `render_overflow_clipping` | PDF text blocks within 1 pt of a page edge; blank pages (text <5 chars, no image, ≤1 vector drawing) | edge blocks → warn; blank page → fail |
| `edit_scope_preservation` | edit only (adapt-on-template is rebuilt): per-slide fingerprint vs starting deck — locked slides identical, `action: keep` slides identical, only targeted slides differ; mapping listed | fail on locked-slide change or changed keep slide |
| `version_and_change_records` | versions + change-record rounds exist and the current version snapshot sha256 equals the delivered `presentation.pptx` | fail otherwise |
| `workorder_coverage` | every workorder `slide_instructions[i]` mapped in `change_requests` with status `applied` / `partial` / `not_applicable` and note | fail if unmapped or `not_applicable`; warn if `partial`; pass if all applied |
| `output_contract` | `result.json` contains all contract root fields: the case's own `output_contract` (list or dict) plus the seven default fields (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`) | fail if missing |

## Warn-level checks (review; fix when practical)

| id | Verifies | Resolution |
|---|---|---|
| `inputs_and_contract` | mode/slide count/template/starting deck interpreted from files; lists `open_questions` | resolve from task.md or record in plan `uncertainty` |
| `narrative_roles` | cover first, conclusion/discussion/closing present in a ≥6-slide deck | add the missing role |
| `content_map_completeness` | one content-map entry per delivered slide with role and title, and every planned visible text (title, claim, effective bullets, callouts, captions, table cells) actually present on the rendered slide; a planned-but-missing text fails with `missing_rendered` | rebuild/finalize after fixing the plan or the builder |
| `evidence_integrity` | all cited ids exist (fail on unknown); new content slides cite ≥1 id (warn) | cite ids or fix typos |
| `footer_and_page_numbers` | page numbers on content slides when the template defines a slide-number placeholder | build mode adds them automatically; in edit mode keep whatever the deck had |
| `speaker_notes` | talk track (text before `—— 证据与定位 ——`) ≥10 chars on every slide; evidence blocks reported separately | write a concrete talk track |
| `figure_policy` | pictures uncropped; effective PPI ≥96 (warn) / ≥48 (fail); captions present | re-place at a smaller size, add caption, or choose another asset |
| `table_policy` | table ids traceable; row truncation disclosed | keep `max_rows` ≥ 5, disclose truncation |
| `render_fonts` | theme + explicit run fonts present in the PDF font list (case-insensitive, spaces ignored); substituted/missing fonts listed with the PDF fonts actually used | expected when LibreOffice substitutes (e.g. Calibri→Carlito); disclose, do not change the theme |
| `render_previews` | one PNG per slide; montage created | rerun `export` |
| `visible_text_filter` | no leaked internal terms / placeholders (fail) / editorial labels (warn) | rewrite the slide text; move notes to speaker notes |

## Static QA codes (adapted from `qa_pptx.py`)

Package: `pptx.invalid_zip`, `pptx.crc`, `pptx.required_part`, `pptx.presentation_xml`,
`pptx.presentation_relationships`, `pptx.relationship_xml`, `pptx.broken_relationship`,
`pptx.external_relationship`, `pptx.embedded_content`, `pptx.canvas`, `pptx.no_slides`,
`pptx.slide_xml`, `pptx.slide_relationship*`, `pptx.duplicate_slide_reference`,
`pptx.orphan_slide_part`.
Slide geometry/content: `pptx.shape_extent`, `pptx.shape_outside`, `pptx.shape_bleed`,
`pptx.possible_empty_slide`, `pptx.possible_flattened_slide`, `pptx.possible_text_overlap`,
`pptx.low_image_ppi`, `pptx.internal_term`, `pptx.disallowed_presentation_label`,
`pptx.visible_production_note`, `pptx.model_meta_language`, `pptx.review_icon_font`,
`pptx.disallowed_commercial_icon_glyph`, `pptx.disallowed_editorial_prefix`.

Errors fail `static_package_qa`; warnings lower it to `warn` and are copied into
`exceptions` (first 10). `finalize` always runs the module with the `group-meeting` profile so
results are comparable across runs; `audit` uses the same call.

## Plan validation codes (`validate-plan`, `plan_validation.json`)

Errors: `plan.no_slides`, `plan.too_few_slides`, `plan.slide_count_mismatch`,
`plan.slide_count_out_of_range`, `plan.first_slide_not_cover`, `plan.edit_without_starting_deck`,
`plan.remove_missing_target`, `plan.source_slide_out_of_range`, `plan.duplicate_source_slide`,
`plan.locked_slide_modified`, `plan.title_too_long`, `plan.missing_title`, `plan.missing_claim`,
`plan.too_many_bullets`, `plan.empty_bullet`, `plan.bullet_too_long`, `plan.empty_slide`,
`plan.missing_notes`, `plan.missing_evidence`, `plan.unknown_evidence`, `plan.figure_missing_id`,
`plan.unknown_figure`, `plan.figure_file_missing`, `plan.table_not_structured`,
`plan.unknown_table`, `plan.inline_table_no_evidence`, `plan.table_empty`,
`plan.bad_edit_op`, `plan.bad_replace_op`, `plan.bad_delete_op`, `plan.unmatched_number`,
`plan.internal_leak`.

Warnings: `plan.slide_count_override`, `plan.no_conclusion`, `plan.unknown_role`,
`plan.new_slide_without_action`, `plan.edit_empty_title`, `plan.title_long`, `plan.claim_long`,
`plan.many_bullets`, `plan.bullet_long`, `plan.bullet_level`, `plan.notes_short`,
`plan.edit_slide_without_evidence`, `plan.figure_caption_missing`, `plan.figure_placement`,
`plan.table_truncated`, `plan.table_caption_missing`, `plan.table_no_evidence`,
`plan.unknown_layout`, `plan.unsupported_edit_op`, `plan.editorial_label`,
`plan.instruction_unmapped`, `plan.instruction_bad_status`, `plan.instruction_no_note`,
`plan.language_mismatch`.

## Interpreting results in context

- `partial` is the honest state when LibreOffice is absent (`export_pdf` fail,
  `EXPORT_TOOL_MISSING`), when the plan cannot cite evidence for a claim, when a locked slide or
  a `keep` slide was changed, or when a workorder instruction is unmapped / `not_applicable`.
  Always keep `partial` rather than removing the failing check.
- `warn` items are not failures: e.g. `workorder_coverage` warn when an instruction is only
  `partial` (it carries a note); `workorder_coverage` fail when it is `not_applicable`.
- `human_review` lists what automation cannot close: `unverified_slides` (untouched base slides
  in edit mode), `unmatched_numbers` (per-slide/field/token), `low_overlap_claims`,
  `exempted_numbers`, `derived_numbers`, `low_ppi_figures`, `open_questions` and the preview hint.
- `metrics` summarises the run: slides, roles, evidence refs, numeric checked/matched/rate,
  claims cited / cited_low_overlap / untouched_not_reverified, notes present, compliance summary.
  Plan-level quality warnings are listed in `compliance_checks.checks[plan_validation].warnings`:
  `plan.title_generic`, `plan.thin_slide`, `plan.exemption_bare_token`,
  `plan.exemption_without_reason`, `plan.many_exemptions`, `plan.derived_incomplete`.
  `template_inheritance` fails only on hard fields (size, theme hash, masters, theme fonts,
  layout set); a package-fingerprint-only difference is reported as a soft `warn` note.

# Changelog

## 2.0.1 — 2026-12-26

- `finalize`: `content_map` and `result.slides[]` now fill `bullets` from the rendered deck's
  body paragraphs when the plan does not list them (sparse edit plans, untouched slides). A real
  dsh A/B run on the edit proxy case showed `bullets: []` even though the deck body was intact;
  the reported slide view now matches the deck. No change to validation or the PPTX.
- `SKILL.md`: new rule on figure labels conflicting with evidence tables (redraw/omit and
  record the conflict), plus a plain statement that `status: ok` covers mechanical checks only.
- Verified with a local DeepSeek Harness 0.2.1-rc.2 Agent A/B on the three public proxy cases
  (results in `repo/RESULTS.md`): with the skill, all three runs delivered `presentation.pptx`,
  a real PDF and `result.json` with `status: ok` and 22 checks passing; without the skill, the
  baseline delivered only a PPTX (plus notes/report) and no PDF or `result.json`.

## 2.0.0 — 2026-12-26

Quality revision aimed at the actual deck rather than more bookkeeping. No new commands.

### No silent content loss
- `plan.effective_bullets/dropped_bullets`: one shared view of the bullets actually rendered
  (exact duplicates of the title/claim are dropped). Validation, numeric audit, builder and
  `content_map` now use it, so `plan.empty_slide`/`plan.thin_slide` are judged on rendered
  content and dropped bullets are reported (`plan.bullet_duplicate_removed`).
- `finalize`: `content_map_completeness` now also verifies that every planned visible text
  (title, claim, bullets, callouts, captions, table cells) is present on the rendered slide; a
  missing planned text fails the check (`missing_rendered` in the check detail).
- Evidence extractor: full sentences carrying measurements are no longer misclassified as
  section headings (they shadowed the real section title and broke result/conclusion pools).

### Role-specific layouts (native, editable, template untouched)
- `method` and `conclusion` slides with 2–4 text-only bullets render as numbered cards
  (`CARD_*`, `CARD_BAR_*`, `CARD_TEXT_*`, labels `STEP n` / `KEY n`) instead of a plain bullet
  list; >4 bullets or a visual fall back to bullets.
- Result/figure/table slides give the exhibit 58–62% of the content width; the claim band is
  sized below the title (`min(body*0.88, title*0.56)`), so the title leads the visual hierarchy.
- `_auto_plan` result slides pick support sentences by metric keywords and caption overlap
  (main result first, ablation/cost after), not by page alone; pools and fallback filling are
  section-aware and sentences are never reused across slides (`used_texts`).
- Auto-plan talk tracks are now concrete: takeaway, one supporting point, evidence locator and
  a transition to the next slide (replacing generic "state the takeaway" prompts).

### Result-first and speaker notes
- `prepare` writes a contract-shaped `result.json` skeleton (`status: partial`, exception
  `RESULT_SKELETON`) before any build; `finalize` replaces it.
- `result.json` gains a compact top-level `slides[]` (role, title, claim, bullets, figure/table
  ids, `notes_talk`, `time_sec`); `content_map` entries gain `bullets[]` and `notes_talk`.
- Speaker notes checks (`plan.notes_short`, compliance `speaker_notes`) measure only the talk
  track before `—— 证据与定位 ——`; an evidence block no longer hides an empty talk track.

### Editing and adapt fidelity
- `replace_text` edits inside runs: text outside the matched span keeps its own formatting
  (previously the whole paragraph was rewritten into the first run).
- Adapt-on-target-template seeding now carries title, subtitle, claim, bullets, notes, inferred
  role and the slide picture (`ADAPT-FIG-<n>` in `work/figures`), recovers evidence ids from the
  starting deck's notes when still valid, and marks rebuilt slides `edit.action: adapt_rebuild`.
  `finalize` in adapt mode always reads `work/plan_built.json` for `content_map`.

### Docs and tests
- `SKILL.md` rewritten for v2.0.0: result-first 7-call path, plan-quality rules (result/method/
  conclusion), role/layout table, talk-track rules, adapt carry-over.
- Selftest 100 → **103 assertions**: result skeleton after prepare, role cards rendered on
  method/conclusion slides, adapt carries bullets/figures/evidence.

## 1.3.0 — 2026-12-26

Correctness revision after a code-level audit (no score change had been achieved by 1.2.0/1.2.1;
three scored attempts: 63, 62, 64). No new commands; existing contract fixed.

### Input contract
- `intake`: all key sets are normalised with `_norm_key` before comparison, and
  `desired_slide_count` (plus aliases) is recognised — previously the workorder's primary slide
  count was silently `unmapped` and `requested_slide_count` stayed `None` when case.json did not
  repeat it.
- `output_contract` is parsed from `case.json` whether it is a list, a dict keyed by field names
  or a dict with `fields`/`required_fields`/`properties`; `finalize` checks the case contract in
  addition to the seven default fields and emits unknown extra fields as `null` (disclosed in
  `uncertainty`).
- Only known metadata basenames (and `environment/`) are excluded from evidence; other files
  under `artifacts/` are indexed as sources.

### Edit data model
- `plan.normalise_plan` trusts an existing `_provided` list (plus keys outside the injected
  default set) instead of re-deriving it from defaults; `versioning.strip_internal_plan` keeps
  `_provided` so rollback restores edit intent.
- `finalize`/`all` no longer overwrite `work/slide_plan.json` with the resolved plan (written to
  `work/plan_resolved.json`), so a sparse plan stays sparse through `validate → build → finalize
  → revise`.
- `plan-template` in edit/adapt mode writes a sparse skeleton (`index`, `role`, `edit`);
  `_auto_plan_edit` emits sparse entries only (title edits add `title` + `set_title`; kept slides
  have no content fields) — a title-only edit no longer clears bullets, figures or notes.
- Figure replacement/removal now also handles plain `Picture` shapes (the skill's `FIGURE_`
  shapes or the slide's largest picture), not only skill-named shapes.

### Workorder coverage and status
- `auto-plan` build mode routes simple keyword/role workorder instructions to the matching
  slides (`applied` + `how`), leaving the rest `not_applicable`.
- `workorder_coverage` is now a core check: unmapped or `not_applicable` → fail → `partial`;
  `partial` → warn. Selftest asserts that auto-edit with unapplied instructions yields `partial`.
- Selftest A now expects 3/3 instructions applied by auto-plan.

### Finalize robustness and audit coverage
- Fixed `TypeError` when `numeric.unmatched` is an int > 0: `human_review.unmatched_numbers` is
  built from `plan.unmatched_number` error details (slide/field/token) with a per-slide fallback.
- `finalize` is wrapped: any crash still writes a contract-shaped `result.json`
  (`status: partial`, `FINALIZE_FALLBACK`). `all` writes a preliminary result right after build
  and guards export with `SLIDESKILL_BUDGET_SECONDS` (default 900 s).
- Numeric audit now includes native table cells (data-table rows resolved from
  `figure_index.data_tables`; inline rows audited against cited evidence) and `edit.ops`
  replacement text (`replace_text`/`set_title`/`set_callout`/`set_bullets`).
- `claim_source_map` maps each bullet/callout/figure/table to its own `evidence` ids (slide ids
  only as fallback).
- `edit_scope_preservation` fails when an `action: keep` non-locked slide changes.
- `template_inheritance` compares `theme.sha256` (the previous top-level `theme_sha256` was
  never populated, so theme drift went undetected).
- `export_pdf` fails when the render report's `pptx_sha256` differs from the current PPTX
  (`EXPORT_STALE`); successful `export_artifact` carries `exists: true`, so `DELIVERY_NOTES.md`
  no longer reports a produced PDF as "NOT produced".

### Adapt on a distinct target template
- `adapt` mode with a supplied `target-template.pptx` different from the starting deck rebuilds
  every slide on the target template (`ADAPT_ON_TARGET_TEMPLATE`), seeds empty
  `title`/`bullets`/`speaker_notes` from the matching starting slide (`plan_built.json` feeds
  `content_map`), and treats the template as the inheritance reference; `edit_scope_preservation`
  reports the rebuild instead of a fingerprint mismatch.

### Docs and tests
- Selftest 78 → **100 assertions**: new case G (workorder-only count, contract extras, sparse
  plan after finalize, title-only auto edit, table-cell numeric audit, finalize with unmatched
  numbers, stale render report) and case H (adapt on target template); baseline subprocess uses
  UTF-8; CJK export check accepts the no-exporter path.
- `SKILL.md` adds workorder-coverage and priority rules; references updated to match the code
  (runtime-contract, workflow, slide-plan-schema, evidence-and-numeric-audit, qa-and-compliance,
  failure-playbook, evaluation, innovation-and-boundaries, design-rules); SUBMISSION trimmed and
  synchronised with version 1.3.0.

## 1.2.1 — 2026-12-25

- `auto_plan.assign_text_slide(..., extra_pool=...)`: when the title and the claim consume every
  sentence of a slide (common with short Chinese paragraphs), up to two more sentences are pulled
  from the same section pool so the body is not empty; the extractive baseline therefore keeps at
  least one substantive bullet per text slide while still never repeating the title or claim.
- `SKILL.md` §9/§10 and SUBMISSION 3.6 list the local baseline and the new
  `references/innovation-and-boundaries.md` (capability delta vs bare Agent, python-pptx/PptxGenJS
  and the reference skill; explicit stop conditions).

## 1.2.0 — 2026-12-25

Revision after the first scored submission (attempt 181650: 63/100, "Solid — refine for a more
complete and rigorous solution"). Targets completeness, CJK output quality and gain evidence.

### CJK content quality
- `plan.SENTENCE_SPLIT_RE` and `finalize._best_quote` split on Chinese/Japanese full-width
  punctuation (`。！？；`) without requiring trailing whitespace, while ASCII `.!?;` still need a
  space (so decimals such as `91.4%` are never split). Previously the regex required `\s+`, so
  Chinese sentences never split: auto-plan titles were multi-sentence chunks and bullets were
  over-long. Case C now asserts single-sentence CJK titles and bullets ≤ 66 width units.

### Export fallback for tool-only runtimes
- `render.adopt_pdf` + `export --pdf-source PATH`: adopt an externally rendered PDF (for example
  from a runtime `office-renderer` tool when no `soffice` binary is reachable). The PDF is copied
  to `presentation.pdf`, previews are rendered, the same PDF inspection runs, and the report
  records `engine: external:adopted` with the source path. `finalize` treats it like a normal
  export (status `ok` when page count and size match).
- `SKILL.md` §8 documents the flow; `all`/`inspect`/`prepare` already run automatically inside
  `all --auto`, now stated as the two-command emergency path.

### Local A/B baseline
- `scripts/local_baseline.py` builds a naive "without skill" deck (default template, raw
  sentences, no notes/claims/evidence/audit) from `work/evidence_index.json`, and `audit` now
  loads `figure_index.json` for plan validation (previously it passed an empty figure index, so a
  valid plan reported 1 error). selftest case F compares both decks on the same synthetic input.
- Selftest 69 → **78 assertions**.

## 1.1.1 — 2026-12-25

Fix for a skill-loading defect found after the first scored submission (attempt 181553, 0 points).

### Skill loading
- `SKILL.md` frontmatter `description` was a plain YAML scalar containing `Commands: ...`. A strict
  YAML parser reads that `: ` as a nested mapping and fails with `ScannerError: mapping values are
  not allowed here`, which is exactly how a harness (DeepSeek Harness local skill provider, etc.)
  parses a skill bundle; the skill could therefore be rejected or left out of the catalog.
  The value is now a `>-` folded block (like the reference skill) and trimmed to 390 characters,
  under the harness catalog bound (default 500).
- `core.skill_frontmatter_issues()` (new): validates the frontmatter the way a loader does —
  PyYAML `safe_load` when installed, otherwise a conservative line parser that still rejects
  `: ` inside a plain scalar — and enforces kebab-case `name` (≤ 64) and `description`
  (≤ 500 chars).
- `slideskill.py check-package` uses the new validator, so an invalid frontmatter can no longer
  pass the package lint.
- `selftest` case E: packaged `SKILL.md` parses; the 1.1.0 plain-scalar defect is rejected; a
  599-char description is rejected; a folded block is accepted. Total 65 → **69 assertions**.

## 1.1.0 — 2026-12-25

Revision after an internal adversarial review against the task statement. No interface breaks:
all existing plans, commands and result fields still work; fields renamed are listed below.

### Robustness (intake, evidence, export)
- `intake`: slide instructions with `action: keep|lock|preserve|unchanged` or wording such as
  "keep slide 5 as is / 保持不变 / 锁定 / 不改" now lock those slides (`locked_from_instructions`);
  a starting deck under `editing/` or `adaptation/` with no template and no explicit mode now
  selects `edit`/`adapt` with `mode_source` starting `heuristic:`; language is inferred from
  task/case/material text + source names instead of defaulting to `zh`; unrecognised workorder
  keys (scalars, dicts, lists) are reported in `interpreted.unmapped` and printed by `inspect`.
- `evidence`: two-column PDF detection (`_page_columns`), column-aware reading order
  (`(band, column, y, x)`), figure/table bands restricted to the caption's column.
- `core.find_soffice` / `doctor` / `export`: wider binary discovery (libreoffice aliases,
  `/usr/lib/libreoffice*`, `/opt`, snap, flatpak, conda, versioned Program Files), `office_renderer`
  probe, and an `OFFICE_BIN` hint in `EXPORT_TOOL_MISSING`.

### Quality and honesty
- `auto-plan`: claim-style titles from the first fresh sentence (duplicate titles across slides
  avoided), claim band from the next sentence, 4 candidate bullets (deck dedupes title/claim
  duplicates), multi-sentence bullets per evidence unit, short conclusion paragraphs are reused,
  `slide_count_policy=range` when the workorder gives a span, a second result slide when two
  assets (figure + data table) exist.
- `validate-plan` warnings: `plan.title_generic`, `plan.thin_slide`,
  `plan.exemption_bare_token`, `plan.exemption_without_reason`, `plan.many_exemptions`,
  `plan.derived_incomplete`.
- `number_exemptions` accepts objects `{token, reason}` (strings still accepted, with warning);
  `human_review.exempted_numbers` / `derived_numbers` list every exemption with its reason and
  an `auditable` flag.
- Claim accounting renamed from `verified` to `cited` with `quotes` (best supporting sentence),
  `lexical_overlap` and `verification` = `evidence_cited | cited_low_overlap |
  untouched_slide_not_reverified | no_evidence_cited`; `human_review.low_overlap_claims`.
- `template_inheritance`: hard fields (size, theme hash, masters, theme fonts, layout set,
  layouts used) decide pass/fail; a package-fingerprint-only difference is a soft `warn`.
- `footer_and_page_numbers` treats untouched edit-mode decks with original page numbers as pass;
  `render_text_fidelity` skips units with sub/superscript or math symbols and reports the count.
- `deck`: a bullet identical to the slide title is dropped (unless it is the only bullet);
  dead code removed. `finalize`: a duplicate full deck parse removed.

### Self-test and package
- `selftest` is now 65 assertions: new case D (intake variants, language inference, mode
  inference, two-column PDF reading order and figure band); case C now exports and finalizes
  (`ok` when a PDF is produced).
- Examples regenerated from the 1.1.0 selftest with absolute paths scrubbed (`<selftest>/`,
  `<skill>/`). Docs updated (SKILL.md, references, README, SUBMISSION.md).

## 1.0.0 — 2026-12-25

First complete version of `weekly-skill` (academic slides with evidence, versions and honest
checks).

### Pipeline
- `slideskill.py` CLI with 19 commands: `doctor`, `inspect`, `prepare`, `outline`,
  `find-evidence`, `evidence`, `plan-template`, `validate-plan`, `auto-plan`, `build`, `export`,
  `finalize`, `all`, `diff`, `rollback`, `audit`, `status`, `selftest`, `check-package`.
- `intake`: input discovery and contract interpretation (workorder → case.json → task.md →
  default, each field's source recorded), metadata exclusion, template/starting-deck profiling,
  asset selection with hints and fallbacks, `STARTING_DECK_MISSING` downgrade.
- `evidence`: PDF/text/DOCX/CSV/XLSX/JSON/image indexing; evidence unit ids with page/line/
  section/bbox/number vocabulary; figure extraction (`embedded_image` / `page_region_render`);
  table captions and data tables; `outline.md`.
- `plan`: full schema normalisation; validation (counts, roles, width budgets, evidence ids,
  figure/table policy, edit scope, locked slides, workorder instruction mapping, visible-text
  filter, language); numeric audit with normalisation, year/label/locator exemptions and
  explicit derived numbers; plan skeleton (`suggest_roles`) and deterministic extractive
  `auto-plan` (build and edit).
- `deck`: template-inheriting build and in-place edit via python-pptx; claim band, callout
  band, autofit bullets, contain-fit figures with captions and source notes, native tables,
  footer/page numbers, speaker notes with `—— 证据与定位 ——` blocks; edit ops `set_title`,
  `replace_text`, `set_bullets`, `set_callout`, `set_notes`, `delete_shape`, `replace_picture`;
  stable shape naming for QA and diffing.
- `static_qa`: adapted `qa_pptx.py` from the reference `academic-ppt-cn` skill (package
  integrity, geometry, overlap, bleed, low PPI, internal terms, external relationships);
  baseline-relative comparison in edit mode so pre-existing issues are not attributed to the edit.
- `versioning`: per-slide fingerprints (shapes, text, tables, image hashes, crops, notes, layout),
  page-level diff (unchanged/moved/modified/added/removed with text before/after), snapshots,
  change-record rounds, rollback with plan restoration.
- `render`: LibreOffice headless export with isolated profile, PNG previews and montage
  (PyMuPDF with poppler fallback), PDF inspection (pages, sizes, text, blocks, fonts, images).
- `finalize`: 23 compliance checks and `result.json` assembly (contract fields + provenance,
  plan, claim map, time record, change records, versions, uncertainty, limitations, metrics,
  workorder, human review, deliverables); status derivation `ok | partial | failed`.
- `selftest`: synthetic end-to-end run (build EN from PDF+CSV, edit with locked slides and
  cumulative v2, diff, rollback, CJK build without template) — 55 assertions.

### Fixes found by the self-test (during 1.0.0 development)
- Body placeholder is now moved onto the computed text region, so bullets no longer overlap
  the claim band on layouts whose body placeholder starts at the top of the content area.
- A bullet identical to the visible claim sentence is dropped (no duplicated claim/bullet).
- `task.md`, `instruction.md`, `prompt.md`, `challenge.md` and files under `artifacts/` or
  `environment/` are never indexed as evidence.
- Locator-like strings (`p.5`, `page 5-6`, `slide 3`, `line 12`, `L0012`) and caption labels are
  stripped before numeric extraction; they no longer trip the numeric audit.
- Auto-plan figure titles/captions strip a duplicated leading label (`Fig. 1：Fig. 1. …`),
  author lists are joined instead of `str(list)`, and the cover slide now receives its notes.
- Edit mode with only a starting deck reuses it as the template authority
  (`template.source = starting_deck`); `build_template_profile.json` is always written so the
  inheritance check also works for the generated default template.
- Canvas/zip/relative-path robustness in the adapted static QA module (`Path` coercion,
  `load_json` alias).

### Documentation
- `SKILL.md` (runtime contract, golden rules, fast path, plan/editing rules, checks, fallbacks),
  8 references, examples from the self-test, `SUBMISSION.md`, `README.md`, `LICENSES.md`,
  `manifest.json`.

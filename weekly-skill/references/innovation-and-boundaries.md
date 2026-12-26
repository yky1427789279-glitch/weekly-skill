# What this skill adds, and where it stops

A short boundary note for reviewers comparing `weekly-skill` with a bare Agent, the
`python-pptx` / `PptxGenJS` libraries, and the reference `academic-ppt-cn` skill. The columns
for a bare Agent and a raw library describe what those setups provide out of the box (no
runtime guarantee), not measured failure rates; only the `weekly-skill` column lists
mechanisms implemented and checked in this package.

## Capability delta

| Capability | Bare Agent (no runtime guarantee) | `python-pptx` / `PptxGenJS` | `weekly-skill` |
|---|---|---|---|
| Editable deck that inherits the supplied template or starting deck | no built-in check that the template is kept; depends on the agent's code | provides primitives only | `build` composes on the template / edits in place (adapt with a distinct target template rebuilds on it); `template_inheritance` checks slide size, theme hash (`theme.sha256`), masters, theme fonts and layout set as hard fields |
| Claim → evidence binding | no enforced binding | none | every bullet carries `evidence` ids and `claim_source_map` maps each bullet/callout/figure/table to its own ids; `validate-plan` rejects unknown ids and uncited new slides; each entry stores the evidence id, locator and a supporting quote sentence |
| Numeric truth | no mechanical check | none | `numeric_audit` tokenises numbers in visible text, native table cells and edit-op replacement text and requires each in the cited evidence text; derived numbers carry a formula and evidence; legitimate non-data numbers need an explicit exemption with a reason |
| Workorder instruction coverage | no coverage record | none | every `slide_instructions[i]` is mapped in `change_requests`; unmapped or `not_applicable` instructions fail `workorder_coverage` and the result is `partial` |
| Figure / table honesty | no policy | can insert images | figures are extracted from the PDF with aspect-ratio-preserving contain-fit; redrawn charts only from structured CSV/XLSX rows; captions keep `Source: p.N` |
| Page-level versioning | no version log by default | none | every build snapshots a version, writes a page-level diff against the previous version and appends a change record; `rollback --version vN --re-export` restores a snapshot (plan `_provided` intact) |
| Export and render verification | no verification by default | none | real PDF export, per-slide PNG previews, PDF text fidelity, page count/size match, render-report ↔ current PPTX hash match (`EXPORT_STALE`), font inventory; missing LibreOffice is recorded as `EXPORT_TOOL_MISSING`, never faked |
| Reading order and extraction | no column logic | — | page/column-aware text units (`_page_columns`), figure/table bands bounded to the caption's column, CJK-aware sentence splitting and title fitting |
| Determinism and cost | depends on the agent's code | code-level control | 19 CLI commands, no network, ~10 shell calls per case, JSON state under `work/`, `status`/`audit` for reproducible checks |

Relative to `academic-ppt-cn` (the supplied reference), this skill keeps the same domain
(academic decks, template DNA, editable output) and adds: a single deterministic CLI with a
validated plan schema, evidence-id and numeric auditing bound to the plan (including table
cells), hard-field template inheritance checks, per-slide fingerprints with diff/rollback,
PDF render fidelity/geometry/hash checks, an explicit exception taxonomy and
`ok|partial|failed` status in `result.json`, a 103-assertion synthetic self-test, a local
naive-baseline audit (`local_baseline.py`) and a strict-YAML frontmatter validator.
`static_qa.py` is adapted from the reference `qa_pptx.py` and is credited in `LICENSES.md`.

## Where it stops

- It does not read papers for you: the model still decides the storyline, claim-style titles
  and evidence selection; `auto-plan` is an extractive fallback, not a narrative generator.
- It does not invent figures, curves or numbers; when data rows are absent it cites the
  original figure or leaves the gap open.
- It does not certify scientific interpretation: the numeric audit proves "this number
  appears in the cited evidence", not that the claim follows from it; `cited_low_overlap`
  flags weak word-level overlap for human review.
- It does not replace a visual designer: automated checks cover geometry, text fidelity,
  fonts and image boxes; taste and legibility still need a reader (preview PNGs are exported
  for that).
- It is not the platform's official benchmark: the local baseline, the A/B audit and the
  self-test use synthetic inputs and a naive local script, not the organizer's baseline Agent;
  no page-quality or efficiency gain is claimed from them. The platform runs its own comparison.

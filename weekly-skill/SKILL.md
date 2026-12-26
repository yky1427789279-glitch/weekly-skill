---
name: weekly-skill
description: >-
  Evidence-bound academic PPT generation and editing from /input case.json, material.json,
  slide-workorder.json and a template or starting deck: editable /app/output/presentation.pptx,
  real PDF, plan and claim-source records, and a contract-shaped result.json. Commands:
  slideskill.py inspect, prepare, plan-template, validate-plan, all (or build/export/finalize),
  plus audit/diff/rollback.
---

# Academic slides: evidence-bound generation and editing (`weekly-skill`)

Version 2.0.0 (see `CHANGELOG.md`). A deterministic pipeline (Python + python-pptx) turns a
paper/notes package into an **editable** `.pptx` that inherits the supplied template or starting
deck, plus a **real PDF export**, a slide plan, a claim→source map, page-level version/change
records, and a contract-compliant `result.json` that states compliance honestly.

The scripts do the mechanical work (text fitting, evidence ids, numeric audit, package QA, PDF
text fidelity, versioning). The model does the intellectual work: reading the sources, deciding
the storyline, writing claim-style titles, choosing evidence, writing a real talk track, and
saying what is uncertain. **Never write slide text that you cannot trace to an evidence id.**

## 1. Runtime contract (what exists when you are invoked)

| Path | Meaning |
|---|---|
| `/input/case.json` | case metadata: `case_id`, task text, sometimes `mode`, `language`, `slide_count`, `sources`, `output_contract` |
| `/input/task.md` | the user's instruction (may carry slide count / language / mode) |
| `/input/material.json` | paper metadata (title, authors, venue, source files) |
| `/input/artifacts/slide-workorder.json` | structured workorder: `mode`, `desired_slide_count`, `template`, `starting_deck`, `locked_slides`, `slide_instructions[]`, language/audience, output contract extras |
| `/input/target-template.pptx` | build mode: template whose master/layouts/theme/slide size must be inherited. adapt with a distinct target template: the deck is rebuilt on this template, content seeded from the starting deck |
| `/input/editing/starting-deck.pptx` or `/input/adaptation/starting-deck.pptx` | edit/adapt mode: the deck being revised; in edit mode (no separate target template) it is the visual authority |
| `/input/resources/...` | paper PDF(s), notes, CSV/XLSX tables, supplied images |
| `/app/work` | working directory: plan, evidence index, versions, logs |
| `/app/output` | deliverables: `presentation.pptx`, `presentation.pdf`, `preview/*.png`, `plan.json`, `claim_source_map.json`, `time_record.json`, `change_records.json`, `versions.json`, `compliance_report.json`, `render_report.json`, `result.json`, `DELIVERY_NOTES.md` |

Budget: 64 model requests, 900 s, 16384 tokens. The pipeline runs in **5–7 shell calls** (§3).

`result.json` root fields required by the contract: `case_id`, `status` (`ok|partial|failed`),
`editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions` — plus
`slides[]` (compact per-slide view), `provenance`, `plan`, `claim_source_map`, `time_record`,
`change_records`, `versions`, `uncertainty`, `limitations`, `metrics`, `human_review`,
`deliverables`, and any extra `output_contract` field (emitted as `null` if unsupported).
`prepare` writes a result-first skeleton immediately; `finalize` replaces it with the full report.

## 2. Golden rules

1. **Read the real inputs first**: `inspect` records the source of every decision in
   `work/case_brief.json` (`mode_source`, `slide_count_source`, ...). Never trust a filename.
2. **Author the plan; do not ship a draft**: `auto-plan` is an extractive fallback (verbatim
   sentences, cropped titles). Use it only as a starting point or when the budget is exhausted;
   when workorder instructions cannot be routed it leaves the result `partial`. A delivered plan
   is written by you: retitle every slide as a claim, regroup sentences into a story, and check
   that `validate-plan` reports no `plan.title_generic`, `plan.thin_slide`, `plan.bullet_duplicate_removed`
   or `plan.empty_slide`.
3. **Template/starting deck is authority**: never restyle masters, layouts, theme fonts/colours
   or slide size. `template_inheritance` hard-checks slide size, theme part hash, masters, theme
   fonts and layout set.
4. **Evidence ids are the currency**: every content slide cites `evidence` ids; every bullet
   carries its own ids. `validate-plan` fails on unknown ids, uncited new slides, and any numeric
   token not found in the cited evidence (visible text, **native table cells**, and `edit.ops`
   replacement text). A stale PDF (hash mismatch with the current PPTX) fails `export_pdf`.
5. **Workorder instructions are part of the task**: map every `slide_instructions[i]` in
   `plan.change_requests` as `applied|partial|not_applicable` with `how`/`note`. Unmapped or
   `not_applicable` makes `workorder_coverage` fail and the result `partial`.
6. **One idea per slide, claim-style title**: the title states the takeaway; `claim` is a
   one-sentence key message in a band under the title (rendered smaller than the title and
   non-bold only by size). Never repeat title/claim as bullets — duplicates are dropped and
   reported. Plan `role` drives the layout (§5).
7. **Figures are evidence, not decoration**: use `FIG-...` assets as extracted (aspect ratio
   kept, no crop). Redraw only from structured data rows; never invent curves or numbers.
8. **Numbers are audited mechanically**: quote numbers exactly; derived numbers go in
   `derived_numbers` (`{"text","formula","evidence"}`); legitimate non-data numbers go in
   `number_exemptions` (`{"token","reason"}`); years are exempt. Exemptions are disclosed in
   `human_review.exempted_numbers`.
9. **Speaker notes are a talk track, not prompts**: first person, specific to this slide's
   claim and evidence, plus a transition to the next slide; the builder appends the
   `—— 证据与定位 ——` block. Only the text before that block counts as talk track (length checks
   ignore the evidence block). Set `time_sec` when the workorder gives timing.
10. **Honest failure and priority**: missing LibreOffice → `EXPORT_TOOL_MISSING`, render checks
    `skipped`, `status: partial`, explicit `limitations`; never fake a PDF or hide a failed check.
    When time is short: (1) workorder + storyline, (2) numbers/captions/figure fidelity, (3) an
    openable PPTX and real PDF, (4) records. A valid PPTX with honest `partial` beats an
    unfinished run.
11. **Your plan file is yours**: `finalize` writes resolved defaults to `work/plan_resolved.json`
    and never rewrites `work/slide_plan.json`; `_provided` survives so sparse edit plans stay
    sparse across `validate → build → finalize → revise`.
12. **Figure labels are evidence too**: if a supplied figure visibly prints numbers that conflict
    with the data table or cited evidence (e.g. bars 81/86/91 vs table 84.1/91.4/94.0), do not put
    it on a quantitative result slide as-is. Prefer the evidence table, redraw from the table
    values, or omit the figure, and record the conflict in the notes and `human_review`.
13. **`status: ok` is mechanical**: it means the checks passed, not that the story or the visual
    design is optimal. Say what was verified and what still needs a human look.

## 3. Fast path (build or edit, ~6 shell calls)

```bash
cd /app
SKILL=/skills/weekly-skill               # installed skill directory (use its absolute path)
python3 $SKILL/scripts/slideskill.py doctor     # 1  capability probe → work/env_report.json
python3 $SKILL/scripts/slideskill.py inspect    # 2  inputs → case_brief.json, template/deck profiles
python3 $SKILL/scripts/slideskill.py prepare    # 3  evidence index, figures, outline.md, result.json skeleton
python3 $SKILL/scripts/slideskill.py outline    # 4  read outline.md (or the file tool)
python3 $SKILL/scripts/slideskill.py plan-template   # 5  skeleton → work/slide_plan.json
#     → write work/slide_plan.json yourself (§4; cite ids you read with `evidence --ids ...` or `find-evidence`)
python3 $SKILL/scripts/slideskill.py validate-plan   # 6  must report 0 errors; fix warnings that shape quality
python3 $SKILL/scripts/slideskill.py all             # 7  validate → build → export → finalize in one call
```

`all` (with no `--plan`) uses `work/slide_plan.json`; it runs `inspect`+`prepare` first when their
work files are missing, writes a preliminary result right after build and guards export with
`SLIDESKILL_BUDGET_SECONDS` (default 900 s). `all --auto` generates the extractive plan — a
zero-read emergency path only.

After `export`, **if you have an image tool**, look at `/app/output/preview/montage.png` and 1–2
`slide-XX.png`: fix overflow, tiny figures, empty halves or weak titles in the plan and rebuild
(`build --label v2 --reason "..."` then `export` and `finalize`, or `all` again). Without an
image tool, rely on `compliance_report.json`, `content_map`, `slides[]` and `human_review`, and
state in `uncertainty` that previews were not visually inspected.

## 4. Writing the plan (the main intellectual step)

Reference: `references/slide-plan-schema.md`. Minimal build entry:

```json
{
  "index": 5,
  "role": "result",
  "layout": "auto",
  "title": "Verification lifts accuracy from 72.0% to 91.4%",
  "claim": "Method M reaches 91.4% accuracy, +19.4 points over the best baseline.",
  "bullets": [
    {"text": "Ablation: without verification, accuracy falls to 84.1%.", "evidence": ["E-S1-P4-03"]},
    {"text": "Runtime is 2.6 s per sample, 1.8x faster than the baseline.", "evidence": ["E-S1-P5-03"]}
  ],
  "figure": {"id": "FIG-S1-1", "caption": "Fig. 1 | Accuracy of the four methods.", "placement": "right", "source_note": "p.5", "evidence": ["E-S1-P5-03"]},
  "callout": {"text": "91.4% accuracy · +19.4 points", "evidence": ["E-S1-P4-02"]},
  "speaker_notes": "Verification is what buys the gain: 91.4% vs 72.0% for the baseline, and dropping verification costs 7.3 points (84.1%). Point to the M4 bar in Fig. 1, then note the 2.6 s runtime. Next: where this does not hold.",
  "time_sec": 60,
  "evidence": ["E-S1-P4-02", "E-S1-P4-03", "E-S1-P5-03"]
}
```

Quality rules beyond validity:

- **Result slide**: one main result in the claim (usually the primary metric with its comparison),
  at most 2–3 support bullets (ablation, cost, robustness). The exhibit is enlarged (62/38
  split); keep the title about the exhibit/claim and give the figure a short caption with
  `source_note`.
- **Method slide**: 2–4 short step/input-output bullets; results do not belong on the method
  page. No visual → cards (`STEP 1..n`) are rendered automatically.
- **Conclusion slide**: 2–3 takeaways (claim + cards `KEY 1..n`) and one boundary/next step;
  it must answer the question opened on the background slide.
- **Background/gap**: context first, then the specific shortcoming and the question; avoid a
  results sentence here.
- **Cover**: title, subtitle, `meta_lines` (authors, venue/year) from `material.json`/`case.json`
  or the paper's first page; no bullets.
- **Edit plan**: sparse entries `{index, role, edit:{source_slide, action, ops, reason}}` plus
  only the fields you change; `_provided` limits what is applied.

## 5. Roles and layouts (what the builder does)

| role | layout behaviour |
|---|---|
| `cover` | center title + subtitle + meta lines; no claim band |
| `agenda` | numbered bullets |
| `background`, `gap`, `question`, `discussion`, `limitation`, `section`, `content` | claim band + bullets (+ optional figure/table) |
| `method` | 2–4 text-only bullets → numbered `STEP` cards; 1 bullet or >4 → bullets |
| `result`, `figure`, `table` | exhibit gets 58–62% width (across/right/left/top/bottom via `figure.placement`), bullets 1–3; table native and editable |
| `conclusion` | 2–4 text-only bullets → `KEY` cards; 1 or >4 → bullets |
| `closing` | title + optional claim (e.g. thank-you), no bullets |

Cards, claim bars and callouts are native editable shapes on the template's own layouts —
masters, theme and slide size never change. Titles auto-shrink to fit their placeholder;
the claim band is smaller than the title. If a `plan.title_generic` or `plan.thin_slide`
warning remains, fix the plan rather than the renderer.

## 6. Speaker notes

Each slide's `speaker_notes` is the talk track: (1) the takeaway in speakable language,
(2) one or two sentences of evidence or "what to look at" in the figure/table, (3) a transition
to the next slide, or the limitation when it is the last content slide. `time_sec` records the
planned duration. The builder appends `—— 证据与定位 ——` with locators and quotes (evidence is
never used for visible text). `validate-plan` and the `speaker_notes` compliance check measure
only the talk track before the marker; empty or < 24 chars warns (`plan.notes_short`), and
fewer than 10 chars fails the compliance check.

## 7. Editing and adapt

- Author sparse entries: `{"index": 3, "role": "result", "title": "New claim title", "claim": "...", "bullets": [{"text": "...", "evidence": ["E-..."]}], "edit": {"source_slide": 3, "action": "update", "ops": [], "reason": "sharpen claim"}}`.
  Only provided fields are applied; a title-only edit keeps body, figure and notes.
- `ops`: `set_title`, `replace_text` (find/replace inside runs, keeping formatting outside the
  match), `set_bullets`, `set_callout`, `set_notes`, `delete_shape`, `replace_picture`.
- Locked slides and `action: keep` slides are fingerprint-checked; any change fails
  `edit_scope_preservation`. Untouched starting slides are appended unless
  `drop_unreferenced: true`.
- **adapt with a distinct target template**: every slide is rebuilt on the target template;
  title, subtitle, claim, bullets, notes, role and the picture are carried over from the
  corresponding starting slide (picture registered as `ADAPT-FIG-<n>`), evidence ids are
  recovered from the starting deck's notes when they still exist in the evidence index.
- `edit.action` values: `keep`, `update`, `new`, `remove`; `adapt_rebuild` marks rebuilt slides
  in the built plan.

## 8. Quality loop, checks and degradation

`validate-plan` (errors block build; warnings guide quality):
`plan.title_long/generic`, `plan.claim_long`, `plan.bullet_long`, `plan.thin_slide`,
`plan.notes_short`, `plan.bullet_duplicate_removed`, `plan.many_exemptions`. Numeric audit runs
on visible text, table cells and edit ops.

`finalize` runs 23 compliance checks (inputs, slide count, narrative roles, plan validation,
content map completeness **including "planned text is actually on the rendered slide"**, evidence
integrity, numeric audit, template inheritance, footer/page numbers, speaker notes, figure and
table policy, static package QA, export PDF hash/current, render text fidelity, overflow/clipping,
fonts, previews, edit scope, workorder coverage, visible-text filter, version/change records,
output contract). `status` is `ok` only when no check fails; otherwise `partial` with
`partial_reasons`; `failed` when no usable PPTX exists.

- **Missing tools**: `EXPORT_TOOL_MISSING` + skipped render checks + `partial`; if an external
  renderer exists, `export --pdf-source PATH` adopts its PDF (`engine: external:adopted`).
- **Fallbacks**: `finalize` crashes still write a contract-shaped partial `result.json`
  (`FINALIZE_FALLBACK`); `prepare` already wrote `RESULT_SKELETON`; a stale PDF is `EXPORT_STALE`.
- **Repair commands**: `diff --from v1 --to v2`, `diff --old old.pptx --new new.pptx`,
  `rollback --version v1 --re-export`, `audit --pptx ... --plan ... --pdf ...`,
  `status`, `doctor`, `selftest`, `check-package`.

## 9. References

- `references/runtime-contract.md` — inputs, outputs, result.json fields, status semantics, exception codes
- `references/workflow.md` — command-by-command flow and revision loops
- `references/slide-plan-schema.md` — every plan field, edit/adapt semantics, validation rules
- `references/evidence-and-numeric-audit.md` — evidence units, tables, figure assets, numeric audit
- `references/design-rules.md` — layout, typography, CJK, figure/table design rules
- `references/qa-and-compliance.md` — what each compliance check does and how to fix failures
- `references/failure-playbook.md` — failure → cause → fix table, budget priorities
- `references/evaluation.md` — acceptance criteria and selftest mapping
- `references/innovation-and-boundaries.md` — capability delta and explicit non-goals

## 10. Self-check before delivering

```bash
python3 scripts/slideskill.py selftest        # 103 assertions: build, edit, CJK, intake, YAML, baseline A/B, regressions, adapt
python3 scripts/slideskill.py check-package   # submission lint (text-only, size, strict YAML frontmatter, SUBMISSION sections)
```

Final gate: `result.json.status` is `ok` (or `partial` only for a real missing tool/limitation),
`workorder_coverage` is `pass`, `content_map_completeness` is `pass` (no planned text missing
from the deck), `numeric_audit` is `pass`, `template_inheritance` is `pass`,
`edit_scope_preservation` is `pass` in edit/adapt, and `human_review.unmatched_numbers` is empty.

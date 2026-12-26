# weekly-skill — academic slides with evidence, versions and honest checks

A text-only Skill package for the **学术 PPT 生成与编辑** task. It turns a case directory
(`/input`: case.json, task.md, material.json, artifacts/slide-workorder.json, a paper PDF or
notes, a template or a starting deck) into an editable `.pptx` that inherits the template,
a real PDF export, preview PNGs, and an auditable record of what was claimed, from which
evidence, what changed between versions, and what could not be verified.

## Install

```bash
# the evaluator installs the package at /skills/weekly-skill
cp -r weekly-skill /skills/weekly-skill           # or unzip the package there
python3 /skills/weekly-skill/scripts/slideskill.py doctor
```

Requirements: Python 3.10+ with `python-pptx`, `PyMuPDF` (`pymupdf`), `Pillow` (auto-installed
by `doctor` when pip is available); LibreOffice (`soffice`) for PDF export; optional poppler
(`pdftotext`, `pdftoppm`, `pdffonts`) as a fallback. No Node.js, no binary assets.

## Quick start

```bash
cd /app
SKILL=/skills/weekly-skill
python3 $SKILL/scripts/slideskill.py inspect          # read the real inputs → work/case_brief.json
python3 $SKILL/scripts/slideskill.py prepare          # evidence index, figures, tables, outline.md
python3 $SKILL/scripts/slideskill.py plan-template    # skeleton → work/slide_plan.json
#   write the plan (see references/slide-plan-schema.md), citing evidence ids from outline / find-evidence
python3 $SKILL/scripts/slideskill.py validate-plan    # 0 errors required
python3 $SKILL/scripts/slideskill.py build            # → output/presentation.pptx (+ v1 snapshot, diff, change record)
python3 $SKILL/scripts/slideskill.py export           # → output/presentation.pdf + preview/*.png
python3 $SKILL/scripts/slideskill.py finalize         # → output/result.json + compliance + records
```

One-shot variant: `slideskill.py all --auto` (inspect → prepare → auto-plan → build → export →
finalize). `--auto` is the extractive baseline: use it as a first pass or fallback, then write
the plan and rerun build/export/finalize for delivery quality. Iterate by editing
`work/slide_plan.json` and re-running `validate-plan`, `build` (creates `v2` with a page-level
diff), `export`, `finalize`; `diff --from v1 --to v2` shows the changes; `rollback --version v1
--re-export` restores an earlier deck.

## Commands

`doctor`, `inspect`, `prepare`, `outline`, `find-evidence`, `evidence`, `plan-template`,
`validate-plan`, `auto-plan`, `build`, `export`, `finalize`, `all`, `diff`, `rollback`, `audit`,
`status`, `selftest`, `check-package`. Global options `--input DIR --work DIR --output DIR`
(defaults `/input`, `/app/work`, `/app/output`). `slideskill.py --help` lists everything.

## What it guarantees

- **Template authority**: the deck keeps the template's (or starting deck's) master, layouts,
  theme (including `theme.sha256`), fonts, colours and slide size — checked against the profile
  (`template_inheritance`). Adapt mode with a distinct target template rebuilds on that template.
- **Evidence traceability**: every new content slide cites evidence ids; numbers in visible
  text, native table cells and edit-op replacement text are checked against the cited evidence
  (`numeric_audit`); `claim_source_map` maps each bullet/callout/figure/table to its own ids.
- **Rendered content matches the plan**: bullets that repeat the title/claim are dropped and
  reported; validation, audit, builder and `content_map` share one `effective_bullets` view,
  and `content_map_completeness` fails if any planned text is missing from the final slide.
- **Role layouts**: method and conclusion slides with 2–4 text-only bullets render as editable
  `STEP`/`KEY` cards; result slides give the exhibit 58–62% width; claim text is smaller than
  the title. Masters, theme and slide size never change.
- **Talk track and result-first**: `prepare` writes a contract-shaped `result.json` skeleton;
  speaker-notes checks measure only the talk track before `—— 证据与定位 ——`; `result.json`
  includes a compact `slides[]` view.
- **Workorder coverage**: every `slide_instructions[i]` is mapped in `change_requests`; unmapped
  or `not_applicable` instructions fail `workorder_coverage` and the result becomes `partial`.
- **Edit scope**: locked slides and `action: keep` slides stay unchanged, only targeted slides
  differ — checked per-slide against the starting deck; sparse plans keep their intent
  (`_provided`) across `finalize` and `rollback`; adapt on a distinct target template carries
  title, claim, bullets, notes, role and pictures from the starting deck.
- **Real export checks**: PDF page count/size, render-report ↔ current PPTX sha256
  (`EXPORT_STALE`), per-paragraph text fidelity, edge overflow, blank pages, font substitution —
  all recorded in `render_report.json` and `compliance_report.json`.
- **Versions and change records**: snapshot per build, page-level diff (text before/after per
  shape, added/removed shapes, images, notes), rollback, hash consistency check.
- **Honest degradation**: missing LibreOffice → `EXPORT_TOOL_MISSING`, render checks `skipped`,
  `status: partial`, explicit `limitations`; missing template/deck/scanned PDF → explicit codes.

## Repository layout

```
SKILL.md                 skill entry (loaded by the harness)
scripts/slideskill.py    CLI
scripts/sslib/           pipeline modules (core, intake, evidence, plan, deck, static_qa,
                         versioning, render, finalize, selftest)
references/              9 engineering references (contract, workflow, schema, evidence & numeric
                         audit, design rules, QA & compliance, failure playbook, evaluation,
                         innovation & boundaries)
examples/                real outputs of the synthetic self-test (build plan, edit plan, trimmed result.json)
SUBMISSION.md            task-facing statement (好任务 / 好作品 / 好效果)
CHANGELOG.md  LICENSES.md  manifest.json
```

## Self-test

```bash
python3 scripts/slideskill.py selftest        # synthetic build + edit + CJK-no-template + diff/rollback
python3 scripts/slideskill.py check-package   # submission constraints lint (incl. strict YAML frontmatter)
python3 scripts/local_baseline.py --work WORK --out WORK/baseline   # naive "without skill" deck for a local A/B audit
```

`selftest` builds a synthetic paper PDF (text + embedded figure + table caption) and CSV, runs
the full pipeline in build mode, then uses the output as a starting deck for an edit-mode run
with locked slides, a second cumulative build, a diff and a rollback, a Chinese no-template build,
intake/two-column variants, a strict-YAML check of `SKILL.md` frontmatter, a local naive-baseline
A/B, correctness regressions (workorder-only slide count, contract extras, sparse/auto edit,
table-cell numeric audit, finalize with unmatched numbers, stale PDF), adapt-on-target-template
(rebuild, content/figure carry-over), role cards and the result skeleton (103 assertions with
LibreOffice available).
`check-package` parses the frontmatter with the same strict YAML validator (PyYAML when installed)
and enforces the 500-character description bound used by harness skill catalogs.

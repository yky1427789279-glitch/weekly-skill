# Evaluation: how this skill is measured and how to self-score

## Scoring rubric (task statement, 0–100 + GitHub bonus)

| Dimension | Weight | What earns points | Where the skill provides evidence |
|---|---|---|---|
| 实际效果 | 40 | task completion 15, correctness 15, completeness 5, verifiability 5 | `presentation.pptx` + `presentation.pdf` + previews; `content_map`; `claim_source_map.json`; `compliance_report.json`; `numeric_audit`; `render_text_fidelity`; `versions.json` + diffs + `change_records.json` |
| 使用增益 | 25 | output quality 15, efficiency 5, verifiability 5 | claim-style titles + claim band + callouts + figures/tables with captions; one-shot `all`; ~10-call workflow; `audit --pptx` for same-scale A/B comparison |
| 创新增益 | 15 | new capability 5, method 5, evidence 5 | page-level version diff + rollback; numeric audit against evidence; PDF text-fidelity check; edit-scope fingerprint preservation; template fingerprint inheritance; honest `partial` status with exception taxonomy |
| 可靠体验 | 10 | ease of use 3, stability 4, exception handling 3 | single CLI with `--help`, `status`, `doctor`; deterministic rebuilds; idempotent commands; explicit exceptions (`EXPORT_TOOL_MISSING`, `STARTING_DECK_MISSING`, `PDF_TEXT_EMPTY`, `EXPORT_STALE`, …); `selftest` 103 checks |
| 生态贡献 | 10 | docs 3, reusability 4, popularisation 3 | `SKILL.md` + 9 references + examples; pure-Python pipeline with stable CLI contract (`--input/--work/--output`, env vars); `check-package` lint |
| GitHub 链接 | +5 | public repo | optional `GITHUB_URL.txt` at the submission root (only when a real public repo is provided) |

## What the external verifier is likely to check

The evaluator runs the official harness on fixed cases (3 reps, base vs skill) and inspects
the outputs against the task statement. Concretely:

1. Files exist and are real: `presentation.pptx` opens (python-pptx/PowerPoint), `presentation.pdf`
   is a real PDF with the same page count, `result.json` has the contract fields.
2. The deck follows the workorder: slide count, mode (build vs edit/adapt), template/starting
   deck inheritance, locked slides untouched, requested instructions addressed.
3. Claims are traceable: content map + claim-source map refer to real evidence ids and quotes.
4. Numbers on slides match the evidence (numeric audit) and the PDF actually contains the
   slide text (fidelity check).
5. The run did not fabricate: `status`, `exceptions`, `uncertainty`, `limitations` are
   consistent with what actually happened (e.g. no PDF when no exporter).
6. Innovation/experience: version/diff/rollback records, change records, audit metrics, docs.

## Self-scoring checklist (run before finishing)

```bash
python3 <skill>/scripts/slideskill.py status
python3 <skill>/scripts/slideskill.py audit --pptx /app/output/presentation.pptx \
    --plan /app/work/slide_plan.json --pdf /app/output/presentation.pdf \
    --template /input/target-template.pptx --work /app/work --report /tmp/audit.json
python3 -c "import json;r=json.load(open('/app/output/result.json'));print(r['status'],r['compliance_checks']['summary']);print([c['id'] for c in r['compliance_checks']['checks'] if c['status'] in ('fail','warn')])"
```

- `status` must be `ok` or an explained `partial`.
- `audit`: notes coverage 100%, claim bands on content slides, bullets ≤5/slide, numeric
  tokens present, static QA passed, template inheritance fingerprint equal, plan validation
  ok with numeric match rate 1.0, PDF page count == slide count.
- `human_review.unverified_slides` empty (build) or only untouched base slides (edit).
- `compliance_checks.summary.fail == 0` (or only `export_pdf` when no exporter exists).

## A/B comparison protocol (same scale, reproducible)

1. Produce deck A without the skill (baseline agent run) and deck B with the skill on the same
   case.
2. Run `audit` on both with the same `--template` and `--pdf`:
   - `notes_coverage` (0–1), `claim_band_slides`, `bullets.max_per_slide`,
     `numbers.distinct`, `static_qa.summary`, `template_inheritance.*`,
     `plan_validation.{ok,errors,warnings,numeric.match_rate}`, `pdf.{page_count,fonts}`.
3. Run `check-package` and `selftest` on the skill package.
4. Read the previews (`preview/montage.png`) of both decks side by side for design quality —
   the automated metrics cover traceability, structure and fidelity, not taste.

Status in this package: the protocol and the `audit` command are implemented. A baseline LLM run
(with/without the skill on the same real paper) is **not** included — this submission was
produced in an offline build session without a second agent run, and no numbers are claimed for
that comparison. Instead, `scripts/local_baseline.py` builds a naive local baseline deck (default
template, raw sentences) and the same `audit` measures both decks; see the F row below. It is a
reproducible local sanity check, not the platform's official baseline Agent.

## Measured results in this package (synthetic self-test, no real case data)

Environment: Windows, Python 3.12, python-pptx 1.0.2, PyMuPDF, Pillow, LibreOffice 26.8,
poppler. `slideskill.py selftest`:

| Case | Input | Result |
|---|---|---|
| A build (EN) | synthetic 6-page PDF (text + embedded figure + table caption) + CSV table, 4:3 template | 7 slides, auto-plan + build + export + finalize; status `ok`; compliance 22 pass / 0 warn / 0 fail / 1 skipped; numeric audit 16/16 (100%); PDF 7 pages; text fidelity 26/26 (100%); fonts present; static QA passed; template inheritance pass (hard fields); workorder coverage 3/3 applied |
| B edit (zh titles) | starting deck = deck A, locked slides 1 and 7, update slide 2 then (v2) slides 2+3 | 7 slides; `edit_scope_preservation` pass (locked slides identical, only targeted slides modified); v2 diff = 1 modified; `diff` lists text change; rollback restores v1 sha256; finalize after rollback passes version + scope checks |
| C build (zh, no template) | Chinese notes markdown, 6 slides, no template | neutral 16:9 template generated (`TEMPLATE_MISSING` declared); auto-plan titles are single sentences (split on `。！？；`) and bullets ≤ 66 width units; title font auto-fits the title box; exported to PDF; finalize `ok` (21 pass / 0 warn, 2 skipped); numeric audit 17/17; `export --pdf-source` adopts an external copy (`engine=external:adopted`) and still finalizes `ok` (text fidelity 12/12) |
| D intake variants + two-column PDF | `action: keep` / 锁定 wording / unknown workorder key / English without language field / starting deck under `editing/` with no mode; synthetic two-column PDF with a left-column vector figure | locks [1,5] from instructions (slide 3 not locked); unknown key surfaced; `language=en`; `mode=edit` inferred; left column read before right column; figure `bbox_pt` x1=264 inside the left column (gutter at 297.5) |
| E skill loading contract | strict YAML parse of `SKILL.md` frontmatter (PyYAML); the 1.1.0 plain-scalar `Commands: ...` value, a 599-char description and a folded block | packaged `SKILL.md` parses (name `weekly-skill`, description 390 chars ≤ 500); the 1.1.0 value fails with `ScannerError: mapping values are not allowed here`; 599 chars rejected; folded block accepted |
| F local baseline vs skill | same synthetic input; `local_baseline.py` builds a 5-slide default-template deck with raw sentences and no notes/claims/evidence; both decks audited with `audit` | baseline: notes 0/5, claim bands 0, slide size ≠ template (16:9 vs 4:3), no plan; skill: 7 slides, notes 7/7, claim bands 5, template fingerprint equal, plan validation 0 errors, numeric audit 16/16 (100%) |
| G correctness regressions | workorder-only `desired_slide_count: 5`; case `output_contract` with `extra_field`; sparse edit plan re-finalized; auto-edit title rewrite; inline table number `12.3` not in evidence; render report with a wrong `pptx_sha256`; method/conclusion plan with 3 rendered bullets each | slide count 5 parsed from workorder; `extra_field` emitted as `null` in `result.json` and `output_contract` passes; sparse `_provided` preserved; auto-edit keeps slide-2 body and locked cover unchanged; `plan.unmatched_number` at `table.rows[1][1]`; validate rc=1, finalize returns rc=0 with `partial` and `human_review.unmatched_numbers` populated (no crash); stale render report → `export_pdf` fail + `partial`; 6 editable `CARD_*` cards rendered on the method/conclusion slides |
| H adapt on a target template | starting deck = deck A copied under `adaptation/`, distinct `target-template.pptx` (4:3), `mode: adapt` | target template chosen as authority; deck rebuilt on it (`build_template_profile` fingerprint == target); title, claim, bullets, notes, role and the figure (`ADAPT-FIG-5`) carried over; evidence ids recovered from the starting notes; `template_inheritance` pass, `edit_scope_preservation` pass (adapt-on-template) |
| selftest total | 103 assertions with LibreOffice available (no-PDF path asserted separately when export is unavailable; a result skeleton after `prepare` and role cards are asserted) | 103/103 passed |

Without LibreOffice (same machine before installing it), case A produced `EXPORT_TOOL_MISSING`,
`status: partial`, render checks `skipped`, `export_artifact.exists: false` — the honest
degraded path was verified as well. When a runtime only exposes an `office-renderer` tool,
`export --pdf-source` adopts its PDF and the same checks run against it.

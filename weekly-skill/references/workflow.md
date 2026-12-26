# Workflow and command reference

All commands: `python3 <skill>/scripts/slideskill.py <command> [--input DIR] [--work DIR]
[--output DIR]`. Defaults: `/input`, `/app/work`, `/app/output` (env `SLIDESKILL_INPUT`,
`SLIDESKILL_WORK`, `SLIDESKILL_OUTPUT`). `SLIDESKILL_DEBUG=1` prints tracebacks.

## Decision tree (first 3 calls)

1. `doctor` → if `can_build_pptx` is false, `pip install python-pptx pymupdf pillow` and rerun;
   if `can_export_pdf` is false, continue (the pipeline records `EXPORT_TOOL_MISSING`).
2. `inspect` → read the printed brief:
   - `mode=build` → template is the authority; `build_template_profile` is the target template.
   - `mode=edit|adapt` → starting deck is the base; `template` is the starting deck (or the
     supplied target template when both exist). If `mode=adapt` and a supplied
     `target-template.pptx` differs from the starting deck, `build` rebuilds every slide on
     the target template and seeds empty plan fields from the starting deck
     (`ADAPT_ON_TARGET_TEMPLATE`); otherwise the starting deck is the visual authority
     (the starting deck is still the edit base).
   - `requested_slide_count` from workorder → case.json → task.md; if still `None`, choose
     8–14 slides for a 10–20 min talk and set `requested_slide_count` in the plan with
     `slide_count_policy: "free"`.
   - `open_questions` non-empty → resolve from the input text if possible; otherwise keep them
     in the plan `uncertainty`.
3. `prepare` → read `outline.md` and `figure_index.json`; run `find-evidence` only for the
   3–6 concepts/numbers you plan to put on slides.

## Planning

| Command | Purpose |
|---|---|
| `plan-template [--out PATH] [--force]` | build: full skeleton with `suggest_roles(n)` slots, role-specific speaker notes, limits and guide; edit/adapt: sparse skeleton (`index`, `role`, `edit` only — add only the fields you change) |
| `auto-plan [--out PATH] [--force]` | deterministic extractive baseline (verbatim source sentences, numeric audit passes by construction; build mode routes simple keyword/role workorder instructions to slides and marks the rest `not_applicable`; edit mode keeps the deck and maps simple title edits). It is a fallback, not the target quality |
| `validate-plan [--plan PATH] [--strict]` | structure, count/roles, evidence ids, numeric audit, figure/table policy, edit scope, instruction mapping, visible-text filter, language; writes `plan_validation.json`; exit 1 on errors |
| `find-evidence --query "…" [--top N] [--kind paragraph|caption|heading|table_row|…] [--numbers-only] [--json]` | ranked evidence units with ids, locators and numeric tokens |
| `evidence --ids E-…,E-…` | full text, numbers, locator of specific units (use before quoting) |
| `outline` | prints `work/outline.md` |

Authoring order: read `outline.md` → pick narrative (10–14 slides: cover, agenda (optional),
background/gap, method(s), 2–4 result slides with figures/tables, discussion/limitation,
conclusion, closing) → for each slide write title (takeaway), claim (one sentence), 2–4
bullets with ids, optional callout, figure/table with caption + source_note, notes (talk track,
60–90 chars) → map workorder instructions in `change_requests` → `validate-plan` → fix errors
until 0.

## Build / export / finalize

| Command | Purpose |
|---|---|
| `build [--plan PATH] [--label TEXT] [--reason TEXT] [--ignore-validation]` | validates (refuses on errors unless ignored), composes slides, saves `output/presentation.pptx`, creates snapshot `versions/vN_presentation.pptx`, page-level diff vs previous version or baseline, change-record round, updates state |
| `export [--pdf-source PATH]` | LibreOffice → `output/presentation.pdf`, PNG previews + montage, PDF inspection → `work/render_report.json`; with `--pdf-source` an externally rendered PDF (e.g. from an office-renderer tool) is adopted instead, report engine `external:adopted` |
| `finalize [--plan PATH]` | runs all compliance checks, writes `result.json`, `plan.json`, `claim_source_map.json`, `change_records.json`, `versions.json`, `compliance_report.json`, `render_report.json`, `DELIVERY_NOTES.md` |
| `all [--plan PATH] [--auto] [--label] [--reason] [--mode]` | inspect/prepare if needed → validate → build → export → finalize. `--auto` uses the extractive baseline: first-pass fallback only — author the plan for delivery quality. Writes a preliminary contract-shaped `result.json` after build, and skips export when `SLIDESKILL_BUDGET_SECONDS` (default 900) is within ~90 s of exhaustion so finalize still records an honest `partial` |
| `status` | one-screen state: brief, evidence, plan/validation, versions, output files, result status, exception codes |
| `diff [--from vN] [--to vM] [--old P --new P] [--out FILE] [--json]` | page-level diff: unchanged/modified/added/removed/moved, per-shape text changes, added/removed shapes, image/notes/layout changes |
| `rollback --version vN [--reason TEXT] [--re-export]` | copies snapshot back to `presentation.pptx`, restores the plan snapshot to `work/slide_plan.json`, appends a rollback change record; `--re-export` reruns export + finalize |
| `audit --pptx FILE [--plan FILE] [--template FILE] [--pdf FILE] [--evidence-index FILE] [--report FILE]` | deterministic metrics for any deck (A/B comparison) |
| `selftest [--keep] [--verbose]` | synthetic build + edit + CJK-no-template + v2 + diff + rollback + intake/two-column + strict YAML frontmatter + local baseline A/B + correctness regressions (workorder count, contract extras, sparse/auto edit, table numbers, stale PDF) + adapt-on-target-template + role cards + result skeleton (103 assertions) |
| `check-package [--dir DIR]` | lint this package: text-only, ≤50 files, ≤500 KB each, ≤2 MB total, no binaries, SKILL.md frontmatter, SUBMISSION.md sections, no credential literals |

## Revision loop (second round and later)

```
edit work/slide_plan.json
validate-plan            # 0 errors
build --label "revise-…" --reason "…"   # → v2, diff vs v1 recorded
export                   # re-render PDF/previews of the new deck
finalize                 # result.json refers to the new current version
diff --from v1 --to v2   # optional: show what changed
rollback --version v1 --re-export        # optional: restore earlier version
```

In **build mode**, each `build` starts from the template and regenerates every slide, so the
plan is the complete deck. In **edit/adapt mode**, each `build` starts from the starting deck
and applies the cumulative plan (referenced slides mutated, new slides added, unreferenced
appended) — keep earlier edits in the plan when you iterate. Only fields explicitly authored
(`_provided`) are applied, and your `work/slide_plan.json` is never rewritten with defaults
(`finalize` writes the resolved plan to `work/plan_resolved.json`), so sparse plans stay
sparse; `rollback` restores a snapshot plan with its `_provided` intact. The version diff then
reports exactly which slides changed relative to the previous delivered version.

## Budget plan (64 model requests / 900 s)

| Phase | Calls | Notes |
|---|---|---|
| doctor + inspect + prepare | 3 | one shell call each; read `outline.md` in the same call if convenient |
| evidence lookups | 3–6 | `find-evidence` by concept/metric; one `evidence --ids` with all ids before writing |
| plan authoring + validate | 2–4 | write the JSON plan, `validate-plan`, fix once or twice |
| build + export + finalize | 1–3 | `all` does all three in one call |
| preview inspection | 1–2 | open `preview/montage.png`, then at most 1–2 single slides |
| optional revision | 2–4 | plan edit → validate → build/export/finalize |
| repo work | 0–2 | `git clone` for `GITHUB_URL.txt` if an upload target is configured |

Time: `prepare` on a 10-page PDF ≈ 1–3 s; `build` ≈ 1–2 s; `export` ≈ 5–20 s (first LibreOffice
run may take ~30 s creating its profile); `finalize` ≈ 1–2 s; `selftest` ≈ 30–60 s.

## State and recovery

- Every command is idempotent with respect to its outputs; re-running `prepare` rebuilds the
  index, re-running `build` adds a new version, re-running `finalize` refreshes `result.json`.
- `state.json` keeps `timeline` (stage, start/end, duration), `exceptions`, `events` and
  `current_version`. `finalize` merges these with fresh check-derived exceptions.
- If a run is interrupted, `status` shows which stage is missing; resume from that command.
- Never delete `work/versions.json` or `output/versions/`: rollback and the version check rely on
  the snapshot hashes.

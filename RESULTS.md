# Results (v2.0.0, local synthetic run)

Environment: Windows, Python 3.12.10, python-pptx 1.0.2, PyMuPDF, Pillow, PyYAML, LibreOffice
26.8, poppler. Reproduce with:

```bash
python weekly-skill/scripts/slideskill.py selftest --work /tmp/weekly-skill-selftest
```

## End-to-end self-test: 103/103 assertions passed

| Case | Input | Measured result |
|---|---|---|
| A build (EN) | synthetic 6-page paper PDF (text + embedded figure + table caption) + CSV data table, 4:3 template, 3 workorder instructions | 7 slides; `status=ok`; compliance 22 pass / 0 warn / 0 fail / 1 skipped; numeric audit 12/12 (100%); PDF 7 pages; text fidelity 26/26; template inheritance pass; `workorder_coverage` 3/3 applied; result page claim = main result 91.4% |
| B edit (zh titles) | deck A as starting deck, locked slides 1 and 7, cumulative v2 edit | locked and keep slides unchanged; v2 diff = 1 modified; rollback restores v1 sha256; sparse `_provided` preserved across finalize |
| C build (zh, no template) | Chinese notes markdown, 6 slides, no template | default 16:9 template generated (`TEMPLATE_MISSING` declared); titles single sentences; `status=ok`; compliance 21 pass / 0 warn / 2 skipped; numeric audit 13/13; external PDF adoption (`export --pdf-source`) finalizes `ok` |
| D intake + two-column PDF | keep instructions, unknown workorder keys, language/mode inference, two-column PDF | locked [1,5]; unknown key listed; `language=en`; `mode=edit` inferred; left column read before right; figure box stays in the left column |
| E skill loading contract | strict YAML frontmatter parse | packaged `SKILL.md` parses; plain-scalar `Commands: ...` rejected (`ScannerError`); 599-char description rejected; folded block accepted |
| F local naive baseline A/B | same synthetic input; `local_baseline.py` vs skill deck, both measured with `audit` | baseline: notes 0/5, claim bands 0, slide size ≠ template, no plan; skill: notes 7/7, claim bands 5, template fingerprint equal, plan validation 0 errors, numeric audit 16/16 |
| G correctness regressions | workorder-only slide count, output-contract extras, sparse edit, table-cell number `12.3`, stale render report, method/conclusion cards | all pass; 6 editable `CARD_*` cards rendered; unmatched numbers recorded as `partial` without crash; stale PDF fails `export_pdf` |
| H adapt on target template | deck A under `adaptation/` + distinct 4:3 target template | rebuilt on target template; title/claim/bullets/notes/role and figure `ADAPT-FIG-5` carried over; inheritance pass; scope pass; only `export_pdf` fails (no export run in this case) |

## Coverage of the three proxy cases in this repository

`cases/build`, `cases/edit` and `cases/adapt` are the same synthetic fixtures used by cases A/B/H
of the self-test. They are provided so the deterministic results above can be reproduced from a
clean checkout. They are **not** the hidden evaluation cases.

## Local DeepSeek Harness Agent A/B on the three proxy cases (2.0.x)

Setup: the DeepSeek Harness bundled with a local install (`dsh` 0.2.1-rc.2, `headless` profile,
isolated `DSH_HOME`, no change to the user's sessions/settings). Both conditions received the same
prompt ("complete this academic slide task autonomously; input/work/output paths; do not ask
questions"). The skill condition also told the agent to call the `skill` tool for `weekly-skill`
and followed `SKILL.md`; the base condition had no skill installed. One run per condition, not
the official harness or the hidden cases.

Models: unisound `u2-flash` (skill build/edit/adapt; base build) and SCNet `SCNet-Max`
(DeepSeek-V4.1-Flash route; base edit/adapt) after the unisound quota window was reached.

| Case | Condition | Delivered | Result | Effort |
|---|---|---|---|---|
| build | skill | `presentation.pptx`, `presentation.pdf` (7 pages), `result.json` + plan/claim map/previews | `status=ok`; 22 pass / 0 warn / 0 fail / 1 skipped; numeric 35/35; workorder 3/3 applied; v2 after visual review fixed a callout overlap | 47 steps, 46 tool calls |
| build | base | `Method_M_Benchmark_Group_Meeting.pptx` + `build_notes.md` only (no PDF, no `result.json`, no plan/claim map) | self-reported QA 27/27; flagged a real figure/CSV conflict (see below) | 144 steps, >10 min (hit the 600 s timeout, finished after resume) |
| edit | skill | `presentation.pptx`, `presentation.pdf`, `result.json` + records | `status=ok`; 22 pass / 1 warn / 0 fail / 0 skipped (`inputs_and_contract` warn: edit mode); `edit_scope_preservation` pass; locked slides unchanged | 358 events, ~4 min |
| edit | base | `edited-deck.pptx` only | no PDF, no `result.json`, no plan; audit: 7/7 notes, template match | 560 events, >10 min |
| adapt | skill | `presentation.pptx`, `presentation.pdf`, `result.json` + records | `status=ok`; 22 pass / 0 warn / 0 fail / 1 skipped; numeric 23/23; figure `FIG-S1-1` carried; target-template inheritance pass | 262 events, ~3 min |
| adapt | base | `adapted-deck.pptx`, `adaptation-report.md`, `contact-sheet.png` | no PDF, no `result.json`, no plan; audit: 7/7 notes, 12 bullets, 5 claim-band slides, target-template match | 581 events, ~10 min |

What this shows: on these three synthetic proxy cases the skill condition produced the complete
contract (PPTX + real PDF + `result.json` + plan/claim map) with every automated check passing,
while the same local harness without the skill produced only a PPTX (plus notes/report) and took
several times longer. It does not show that the skill is better on the hidden evaluation cases.

Known limitation found by the A/B: the synthetic `figure_source.png` in this repository prints
72/81/86/91 % while `results.csv` says 72.0/84.1/91.4/94.0 %. The base build noticed the conflict
and redrew the chart from the CSV; the skill build reused the supplied figure on the result slide
(the numeric audit covers text and table cells, not pixels inside an image). `SKILL.md` now has a
rule to redraw or omit a figure whose labels conflict with the evidence table. Treat this as a
limitation of the synthetic fixture and of the skill's image-level audit, not as a skill win.

## What is not proven here

- No official platform score is claimed. The hidden cases, official harness configuration and
  per-case scoring log are not public.
- No public-agent A/B with the **official** DeepSeek Harness + DeepSeek model was run; the local
  A/B above used a local dsh install with unisound and SCNet-Max routes (one run per cell).
- Visual quality (aesthetics, legibility judgement) still needs a human or multimodal review of
  `preview/montage.png`; automated checks cover geometry, text fidelity, fonts, overflow and
  structural completeness only.

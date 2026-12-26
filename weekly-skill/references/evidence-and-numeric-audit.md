# Evidence index, citations and numeric audit

## Evidence units

`prepare` reads every non-metadata source and stores units in `work/evidence_index.json`:

| Unit id pattern | Source | Granularity |
|---|---|---|
| `E-S{sid}-P{page}-{seq}` | PDF | paragraph / line block per page |
| `E-S{sid}-L{line}-{seq}` | text/markdown/tex | paragraph |
| `E-S{sid}-T{ti}-R{row}` | PDF table | caption + one row per unit (when structured) |
| `E-S{sid}-D{ri}` | CSV/XLSX | one row per unit |
| `E-S{sid}-J001` | JSON | whole document (truncated) |
| `E-META-01` | case.json / material.json | title, authors, year, venue, doi (exempt from numeric audit) |

Each unit carries `text`, `numbers` (normalised numeric tokens), `page`/`line_start`,
`section` (nearest heading), `kind` (`paragraph`, `abstract`, `heading`, `caption`,
`table_row`, `data_row`, `metadata`), and optionally `label` (`Fig. 1`, `Table 2`, `图 1`,
`表 1`) and `bbox` (PDF points). Figures are separate assets in `figure_index.json`:
`FIG-S{sid}-{n}` (caption label + page + extracted PNG + `method`: `embedded_image` or
`page_region_render` + `redrawable` + `redraw_reason`), `TAB-S{sid}-{n}` (PDF table captions,
`structured` rows when parseable), `DATA-S{sid}-{n}` (CSV/XLSX tables with `headers`, `rows`,
`n_rows`, `n_cols`), `IMG-S{n}` (supplied images).

Reading sources:

```bash
slideskill.py outline
slideskill.py find-evidence --query "accuracy baseline" --top 6
slideskill.py find-evidence --query "91.4" --numbers-only --top 4
slideskill.py evidence --ids E-S1-P4-01,E-S1-P4-03
```

`find-evidence` scores units by query tokens (CJK bigrams + words + numbers) with boosts for
number matches, captions and headings. The unit text is your wording bank: **quote it exactly**,
paraphrase around the numbers rather than changing them.

## Citation rules enforced by `validate-plan`

1. Every content slide (build mode, or `new`/`update` with provided content in edit mode) must
   cite at least one existing id in `slide.evidence`, a bullet/callout/figure/table `evidence`
   list, or `figure.evidence`. Unknown ids are errors (`plan.unknown_evidence`).
2. Every numeric token in visible text (title, subtitle, claim, bullets, callout, captions,
   `source_note`, table caption, cover meta lines, **native table cells** and `edit.ops`
   replacement text) must appear either
   - in the text/number vocabulary of the ids cited **on that slide**, or
   - in the global context: `E-META-01`, plan `title`/`subtitle`/`audience`/`deck_meta`/`footer`,
     `cover.meta_lines` (numbers such as year/venue), or
   - in `number_exemptions` / `derived_numbers` (global or slide level).
3. Tokens are normalised before comparison: NFKC, full-width digits → ASCII, `−` → `-`,
   thousands separators removed, `%`/`％`/`‰` unified, `x`/`×`/`倍` → `×`, spaces removed,
   trailing `±` kept. Matching is exact-token against the normalised vocabulary **or** substring
   with digit boundaries (`(?<![\d.,])token(?![\d])`), so `91.4%` matches "91.4%" and `19.4`
   matches "19.4 个百分点" but `19.4` does not match `119.4`.
4. Exemptions: years 1900–2100 without `%`/`×` (`is_year_like`) are counted as `years_exempt`.
   Labels such as `Fig. 2`, `Table 1`, `图 1`, `表 1` and locators `p.5`, `page 5`, `slide 3`,
   `L0012` are stripped before extraction, so caption labels and `source_note` locators do not
   need evidence for their digits.
5. `derived_numbers` entries (`{text, formula, evidence[]}`) allow a computed value (e.g. a
   percentage-point difference) **only** if `text` equals the shown token; record the formula
   and the evidence ids used, and add a sentence in `uncertainty` when the derivation is
   approximate.
6. `number_exemptions` (`"3"` for "three stages") are counted separately in
   `stats.numeric.exempt`; use them sparingly and never to bypass a data number that is
   actually wrong.

The audit is per slide (`stats.numeric.per_slide`) and overall (`checked`, `matched`, `exempt`,
`years_exempt`, `derived`, `unmatched`, `match_rate`). Any `unmatched` entry is a validation
error (`plan.unmatched_number`) and a failed `numeric_audit` check.

Tables: a `DATA-…` table's rendered cells are the first `max_rows` source rows, so the audit
resolves those rows and accepts numbers that appear in them; an inline `table.rows` table must
match the evidence ids cited on its `table.evidence`. Edit `ops` text (`replace_text`/
`set_title`/`set_callout`/`set_bullets`) is audited against the slide's evidence ids as well.

## What the numeric audit does and does not prove

It proves that every number **on the slides** appears in the evidence cited **on that slide**
(or in the metadata/exemptions). It does not prove that the sentence around the number is a
faithful interpretation, that the evidence id is the best source, or that the paper is correct.
Those remain your judgement and should be reflected in `uncertainty` when relevant (e.g. a
number taken from the abstract while the table reports a slightly different value).

## Figures and tables policy

- Use `FIG-…` assets that have a real `file` (extracted from the source PDF page or embedded
  image). `redrawable: false` means no structured data rows were supplied: **do not redraw**;
  place the extracted figure. A redraw is allowed only when the asset provides `data_rows`
  (structured values from a CSV/XLSX or an inline table with evidence).
- Placement is contain-fit (`_fit_rect`): aspect ratio preserved, never cropped
  (`figure_policy` fails on any crop > 0.001). Effective PPI = pixel width / displayed width in
  inches; the builder warns below 96 PPI and fails below 48 PPI. Prefer `placement: right` for
  a 4:3-ish figure with 2–3 bullets, `top`/`bottom` for wide figures, and omit bullets when
  the figure needs the full width.
- Caption: keep the source label (`Fig. 1 | …`, `图 1｜…`); `source_note` adds `Source: p.5`
  (or `来源：p.5`) automatically. Captions and source notes are part of the numeric audit.
- Data tables (`DATA-…`) render as native, editable PPTX tables (`max_rows` default 7; larger
  tables are truncated with a recorded exception `TABLE_ROWS_TRUNCATED` / `table_rows_truncated`
  event and a `plan.table_truncated` warning). PDF tables need structured rows; otherwise cite
  the table caption as evidence and describe it in bullets, or place the page region as a
  figure if one was extracted.
- Inline tables: `{"headers": [...], "rows": [[...]], "evidence": [ids]}`; every cell value is
  audited against the cited evidence, so copy values exactly.
- Tables and figures count as slide content: a content slide needs bullets, a figure, a table
  or a callout (`plan.empty_slide` otherwise).

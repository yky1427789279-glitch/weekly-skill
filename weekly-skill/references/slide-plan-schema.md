# `slide_plan.json` schema

One JSON object describes the complete delivered deck. `validate-plan` checks it; `build`
renders it. `plan-template` writes a skeleton with these keys, `auto-plan` a conservative
extractive baseline.

## Plan-level fields

| Field | Type | Meaning |
|---|---|---|
| `schema` | string | `slide-plan/v1` (set automatically) |
| `case_id` | string | copied from the brief if omitted |
| `mode` | `build` \| `edit` \| `adapt` | copied from the brief if omitted |
| `language` | `zh` \| `en` | titles/bullets/notes language; validator warns on mismatch |
| `audience` | string | e.g. `组会`, `seminar`, `grant review` (used in notes/agenda only) |
| `title`, `subtitle` | strings | cover title/subtitle (fallback to brief) |
| `requested_slide_count` | int | required count (fallback to brief) |
| `slide_count_policy` | `exact` (default) \| `range` \| `free` | `exact` → effective count must equal `requested_slide_count`; `range` uses the brief's range; `free` allows any count with a warning |
| `allow_no_cover` | bool | default false; cover must be first |
| `template` | path | optional override; normally taken from the brief |
| `starting_deck` | path | edit/adapt only; normally taken from the brief |
| `locked_slides` | int[] | 1-based starting-deck slide numbers that must stay `keep` (also read from the workorder) |
| `drop_unreferenced` | bool | edit/adapt: remove starting slides not referenced by the plan (default false → appended unchanged) |
| `preserve_unmentioned` | bool | default true (recorded for provenance) |
| `cover.meta_lines` | string[] | lines under the cover subtitle (authors, venue, date) |
| `deck_meta` | object | `authors`, `affiliation`, `venue`, `date`, `footer`, `short_title` |
| `footer` | object | `{enabled, text, page_numbers, format: "{n}", show_total}` |
| `number_exemptions` | object[] `{token, reason}` (bare strings still work but warn) | numeric tokens allowed without evidence, e.g. `{"token": "3", "reason": "three steps counted on the slide"}`; a missing `reason` gives `plan.exemption_bare_token` / `plan.exemption_without_reason`, and more than two entries gives `plan.many_exemptions`. Listed in `result.json.human_review.exempted_numbers` |
| `derived_numbers` | object[] | `{text, formula, evidence[]}` for numbers computed from evidence; a missing `formula` or `evidence` gives `plan.derived_incomplete` |
| `change_requests` | object[] | workorder instruction mapping (edit and build): `{instruction_id, status: applied\|partial\|not_applicable, detail/note}` |
| `change_records` | object[] | author's change log: `{slide, change, reason, evidence[]}` |
| `uncertainty` | string[] | caveats surfaced in `result.json.uncertainty` |
| `slides` | object[] | the deck order |

## Slide fields

| Field | Type | Notes |
|---|---|---|
| `role` | string | `cover, agenda, section, background, gap, question, objective, method, result, figure, table, comparison, discussion, limitation, conclusion, closing, references, content, custom` (aliases: `title→cover`, `results→result`, `summary→conclusion`, `thanks→closing`, `toc→agenda`, …) |
| `layout` | `auto` (default) or a layout name from the template profile | `auto` picks title/cover/section/content with the best placeholder match; unknown names warn and fall back to auto |
| `title` | string | claim-style takeaway; ≤48 width units target, 72 hard |
| `subtitle` | string \| null | cover subtitle or content sub-line |
| `claim` | string | one-sentence key message; rendered as a band under the title when it differs from the title (or `show_claim: true`). Required on content slides (build/new); if it equals a bullet the duplicate bullet is dropped |
| `show_claim` | bool \| null | force/disable the claim band |
| `bullets` | object[] \| string[] | `{text, level: 0\|1, evidence: [ids]}`; ≤5 target, 7 hard; ≤66 units target, 110 hard |
| `callout` | object \| string | `{text, evidence: [ids]}` — a bottom band for the key number/takeaway |
| `figure` | object \| id string | `{id: "FIG-S1-1", caption, placement: right\|left\|top\|bottom, source_note, evidence: [ids]}` — contain-fit, never cropped; caption keeps the source label ("Fig. 1 \| …"), `source_note` renders as "Source: p.5" / "来源：p.5" |
| `table` | object \| id string | data table: `{id: "DATA-S2-1", caption, max_rows: 7, source_note, evidence}`; PDF table: `{id: "TAB-S1-1", caption, max_rows}` (only if structured rows exist); inline: `{headers: [...], rows: [[...]], caption, source_note, evidence: [ids]}` — inline rows require evidence ids |
| `speaker_notes` | string | talk track; builder appends the `—— 证据与定位 ——` block from the slide/bullet evidence. Required on new slides (≥24 chars recommended) |
| `evidence` | string[] | slide-level evidence ids (union with bullet/callout/figure/table ids is validated) |
| `meta_lines` | string[] | cover only, extra lines |
| `source_anchor` | string | human locator, e.g. `Sec. 3.2, p.4`; goes to `content_map` (not shown on slides) |
| `time_sec` | int | speaking time budget |
| `number_exemptions`, `derived_numbers`, `uncertainty` | arrays | slide-level versions of the plan-level fields |
| `edit` | object | edit/adapt: `{source_slide, action: keep\|update\|new\|remove, ops: [...], reason}` |
| `reason` | string | why this slide exists/changed (edit) |

## Edit ops (`edit.ops`)

Applied before field-level updates. Supported:

| `op` | Arguments | Effect |
|---|---|---|
| `set_title` | `text` | replace the title text keeping its box/style |
| `replace_text` | `find`, `replace`, optional `name` (shape name) or `scope` | string replace in all text shapes (or one shape); returns count |
| `set_bullets` | `bullets` | rewrite the body placeholder/textbox bullets with autofit |
| `set_callout` | `text` | set/update the callout band (empty removes it) |
| `set_notes` | `text` | replace speaker notes verbatim |
| `delete_shape` | `name` | remove shapes with that exact name |
| `replace_picture` | `figure`, `caption`, `source_note` | replace/insert the figure from an indexed asset |

Field-level updates (independent of `ops`): any of `title`, `subtitle`, `claim` (`show_claim:
false` removes the band), `bullets`, `callout`, `figure` (`null` removes it — the skill's
`FIGURE_` shapes or the slide's largest plain picture), `table`, `speaker_notes` that is
**explicitly authored** in the entry is applied to the referenced slide. Fields absent from the
entry are left as they are in the starting deck. `auto-plan`/`plan-template` write a sparse
skeleton so adding a title never clears body, figure or notes; `_provided` records intent and
survives `finalize` and `rollback` (`finalize` never rewrites your `work/slide_plan.json`; it
writes `work/plan_resolved.json`). Adding `evidence` ids to an updated slide appends the
evidence block to its notes and records its claims as `cited` (with a supporting quote sentence) in `claim_source_map`.

`action: "keep"` ignores all other fields and leaves the slide unchanged (locked slides must
use it; `edit_scope_preservation` fails if a locked or `keep` slide's content fingerprint
changes). `action: "remove"` deletes the slide (requires `source_slide`). `action: "new"`
(no `source_slide`) builds a new slide on a layout of the starting deck, appended at the
position where the entry appears in `slides`.

## Build example (excerpt)

```json
{
  "schema": "slide-plan/v1",
  "mode": "build", "language": "zh", "audience": "组会",
  "requested_slide_count": 10, "slide_count_policy": "exact",
  "title": "基于证据核验的学术幻灯片生成流程",
  "cover": {"meta_lines": ["张三 · 示例大学", "组会 · 2026-12"]},
  "footer": {"enabled": true, "text": "组会报告", "page_numbers": true, "format": "{n}"},
  "slides": [
    {"role": "cover", "title": "基于证据核验的学术幻灯片生成流程", "subtitle": "从论文到可编辑汇报稿",
     "speaker_notes": "开场说明题目与汇报主线：背景—方法—结果—结论。", "evidence": ["E-META-01"]},
    {"role": "background", "title": "现有汇报流程缺少证据溯源",
     "claim": "已有工作在相同基准上报告 68.5% 的准确率，但缺少逐条证据核验。",
     "bullets": [{"text": "已有工作报告 68.5% 的准确率，但未给出证据定位。", "evidence": ["E-S1-P2-02"]}],
     "speaker_notes": "先交代背景，再点明证据不可追溯的问题。", "evidence": ["E-S1-P2-02"], "time_sec": 45},
    {"role": "result", "title": "核验阶段将准确率提升至 91.4%",
     "claim": "移除核验阶段后准确率降至 84.1%，增益并非只来自检索。",
     "bullets": [{"text": "方法 M 的准确率为 91.4%，基线为 72.0%。", "evidence": ["E-S1-P4-01"]}],
     "figure": {"id": "FIG-S1-1", "caption": "Fig. 1 | 四种方法在合成基准上的准确率对比。", "placement": "right", "source_note": "p.5", "evidence": ["E-S1-P5-02"]},
     "callout": {"text": "91.4% · 2.6 秒/样本", "evidence": ["E-S1-P4-01", "E-S1-P5-01"]},
     "speaker_notes": "先给结论，再指向图中四根柱子的对比。", "evidence": ["E-S1-P4-01", "E-S1-P5-02"], "time_sec": 60}
  ],
  "change_requests": [{"instruction_id": 1, "status": "applied", "detail": "第 4 页按要求替换为结果页"}],
  "change_records": [{"slide": 4, "change": "新增结果页并引用图 1", "reason": "workorder 第 1 条", "evidence": ["E-S1-P4-01"]}],
  "uncertainty": ["基准为合成数据，外推需谨慎。"]
}
```

## Edit example (excerpt)

```json
{
  "schema": "slide-plan/v1", "mode": "edit", "language": "zh",
  "requested_slide_count": 12, "slide_count_policy": "exact",
  "locked_slides": [1, 12], "drop_unreferenced": false,
  "slides": [
    {"role": "cover", "edit": {"source_slide": 1, "action": "keep"}},
    {"role": "result", "edit": {"source_slide": 5, "action": "update",
      "ops": [{"op": "set_title", "text": "核验阶段把准确率从 72.0% 提升到 91.4%"}],
      "reason": "workorder：标题改为结论式表述"},
     "title": "核验阶段把准确率从 72.0% 提升到 91.4%",
     "evidence": ["E-S1-P4-01"]},
    {"role": "discussion", "edit": {"source_slide": 9, "action": "update",
      "ops": [{"op": "replace_text", "find": "可能", "replace": "在合成基准上"}]},
     "reason": "弱化不确定措辞"},
    {"role": "conclusion", "title": "三点结论", "claim": "核验阶段是准确率提升的主要来源。",
     "bullets": [{"text": "核验阶段将准确率从 72.0% 提升到 91.4%。", "evidence": ["E-S1-P4-01"]}],
     "speaker_notes": "用两条结论收束，回到开场的证据可追溯问题。",
     "evidence": ["E-S1-P4-01"], "edit": {"action": "new", "reason": "新增收束页"}},
    {"role": "closing", "edit": {"source_slide": 12, "action": "keep"}}
  ]
}
```

Notes on edit semantics:

- Slide order in `slides` is the delivered order; follow it with the kept slides in their
  original order unless you intend to reorder.
- A slide you do not mention is appended unchanged at the end (unless `drop_unreferenced`).
- `title`/`claim`/`bullets` in an `update` entry are **new content** and must satisfy the same
  rules as build slides (length, evidence, numeric audit) — cite the evidence you used.
- Numeric audit checks the visible text of every updated slide — including `title`/`claim`/
  `bullets` authored in the plan, inline or data-table **cells**, and `edit.ops` replacement
  text (`set_title`/`replace_text`/`set_callout`/`set_bullets`) — against the slide's evidence
  ids. `claim_source_map` uses each bullet/callout/figure/table's own `evidence` (falling back
  to the slide ids only when that field has none). Untouched slides are recorded as
  `untouched_base_slide` (not re-verified) and listed in `human_review.unverified_slides` only
  when they carry no evidence.
- `change_requests` should cover every workorder `slide_instructions[i]` by its `index`;
  `status` `applied`/`partial`/`not_applicable` with a `detail`/`note`/`how`. An unmapped or
  `not_applicable` instruction makes `workorder_coverage` fail and the result `partial`; a
  `partial` instruction is a warning.
- **Adapt with a target template**: if `mode=adapt` and `brief.template.path` differs from the
  starting deck, every slide is rebuilt on the target template; fields left empty in the plan
  are seeded from the matching starting slide (title, subtitle, claim, bullets, notes, inferred
  role, picture registered as `ADAPT-FIG-<n>`), evidence ids are recovered from the starting
  notes when still valid, and rebuilt slides are marked `edit.action: adapt_rebuild`.
  `finalize` reads `work/plan_built.json` for `content_map`.

## Effective bullets, role cards and rebuild semantics

- **Effective bullets**: a bullet whose compact text equals the visible title or claim is dropped
  on the slide and reported (`plan.bullet_duplicate_removed`). `validate-plan`, numeric audit,
  `deck.build_deck`, `content_map` and `result.slides[]` all read the same `effective_bullets`
  view, so `plan.empty_slide`/`plan.thin_slide` reflect what a reader sees. `plan.thin_slide`
  counts effective bullets plus a visible claim as rendered lines.
- **Role cards**: `method` and `conclusion` slides with 2–4 text-only effective bullets render
  as `CARD_n` / `CARD_BAR_n` / `CARD_TEXT_n` shapes (`STEP n` / `KEY n` labels) on the
  template's own layout; >4 bullets or a figure/table/callout use the plain bullet box. Text
  stays native and audited; the layout is recorded in `slide_events.autofit[].layout`.
- **Result slides** give the exhibit 58–62% of the content width; the claim band font is
  `min(body*0.88, title*0.56)`, always below the title.
- **`replace_text`** edits inside runs: text outside the match keeps its run formatting; the
  replacement takes the formatting of the run where the match starts.

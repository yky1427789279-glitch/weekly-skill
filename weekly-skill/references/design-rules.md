# Design rules (distilled, deterministic where possible)

The builder implements these rules; the notes explain the intent so plan text can be written to
fit them. Nothing here overrides the template/starting deck: colours, fonts, title/body sizes,
placeholder boxes and the slide size come from the template profile, not from constants.

## Layout blueprint (build and new slides)

`compute_regions(profile, layout_info)` derives the content region from the chosen layout's
placeholders (title box, body box, footer/date/slide-number boxes, margins), falling back to
fixed 16:9 or 4:3 proportions when a layout has no usable boxes. The composition order is:

1. **Title** in the title placeholder (or a textbox at the title region), size = template
   title size clamped to `[20, 40]` pt, theme text colour, left aligned, 1–2 lines.
2. **Claim band** (when `claim` is visible): accent-coloured vertical bar + bold accent text
   at `0.92 × body size`, height = estimated lines × line height (6.2%–13% of slide height).
   The content region shrinks by the band height + 0.8% gap.
3. **Callout band** (optional): rounded rectangle tinted 14% accent at the bottom of the
   remaining region, bold dark text, height 6%–12% of slide height.
4. **Media** (figure/table) and **bullets** share the remaining region:
   - figure with bullets: `right` (default) → 52% width media, text 48% minus gap; `left`
     mirrored; `top`/`bottom` → 52% height media;
   - figure without bullets: media uses the whole region (figure gets the full width);
   - captions sit under the media (11 pt, max 4.5%–11% of slide height) and are included in
     the figure area, so the picture never collides with its caption.
5. **Bullets** in the body placeholder (moved to the computed text rectangle) or a textbox
   named `BODY_<title>`; sizes start at the template body size (clamped 12–24 pt) and shrink in
   steps to fit (`fit_bullets`, floor 11 pt), with `FONT_AUTOSHRINK` events and
   `LAYOUT_WARNING` when the floor still overflows. Paragraph spacing 0.5 × size, line spacing
   1.06, dot bullets (numbered on `agenda`), level 1 allowed.
6. **Footer / page number** in the template's footer and slide-number boxes when the layout
   has them (or 16% × 4.5% region bottom-right), page number on all non-cover slides when the
   template declares a slide-number placeholder; footer text = `plan.footer.text` or the
   template's footer defaults.

Shape names are stable and used by checks and edit ops: `TITLE_*`, `CLAIM_BAR`,
`CLAIM_key_message`, `CALLOUT_band`, `CALLOUT_key_number`, `BODY_*`, `FIGURE_<id>`,
`CAPTION_<label>`, `TABLE_<id>`, `CAPTION_<id>`, `FOOTER_*`, `PAGE_NUMBER_`.

## Typography

- Fonts: keep the theme fonts (latin + East Asian). Do not set a different font family in plan
  text; there is no font field in the plan. The PDF export may substitute (e.g. Calibri →
  Carlito); `render_fonts` reports it and the PPTX keeps the theme names.
- Sizes: title ≥ 20 pt (template value if higher), bullets ≥ 12 pt (shrink floor 11 pt), claim
  ≥ 13 pt, callout ≥ 13 pt, captions 11 pt, footer/page number = template or 10 pt.
- Text width is measured in **width units**: CJK/fullwidth = 1.0, ASCII lowercase ≈ 0.52,
  uppercase ≈ 0.62, digits ≈ 0.52, space 0.30. Targets: title ≤ 48, claim ≤ 66, bullet ≤ 66,
  callout ≤ 40; hard limits 72 / 66 / 110 / none. One line of 24 pt text ≈ 0.55 in per 1.3
  units at 13.33 in width — when in doubt count units, not characters.
- Chinese typography: use full-width punctuation (，。；：、) in Chinese text, half-width for
  numbers/units (`91.4%`, `2.6 s`), a space between Chinese and Latin/digits is optional but be
  consistent; avoid starting a line with `，。、；：）` (the renderer wraps, keep bullets short
  enough that this rarely matters); do not end a title with a period; no double punctuation
  (`。。`, `，，`); use `·` not `•` inside text.
- One message per title: a claim, not a label. "Verification lifts accuracy to 91.4%" beats
  "Results". Titles with numbers must pass the numeric audit like any other text.
- A slide should read in one pass: title (what) → claim band (why it matters) → 2–4 bullets or
  a figure (evidence) → callout (the number to remember).

## Density budgets

| Slide kind | Bullets | Words per bullet (en) | Characters per bullet (zh) | Media |
|---|---|---|---|---|
| cover / closing | 0 | — | — | none |
| agenda | 4–5 sections | 2–5 | 4–10 | none |
| text slide | 3–4 | 8–16 | 14–30 | none / small |
| figure slide (right) | 2–3 | 6–12 | 10–22 | ~52% width |
| full figure slide | 0–1 | ≤12 | ≤22 | full region |
| table slide | 1–2 | 6–12 | 10–22 | table `max_rows` 5–7 |

If a bullet needs two sentences, split into two bullets or move the detail to speaker notes.

## Figures and tables

- Figures: contain-fit, never cropped; keep source label in the caption; add `source_note`
  locator (`p.5`); do not upscale a small raster to full width — check `effective_ppi` in
  `content_map`/`figure_policy` and use a smaller placement (`right`) when pixel width is
  limited.
- Tables: native PPTX tables (editable), header row from the data file, ≤7 data rows shown;
  truncation is disclosed automatically; numeric cells are strings copied from the source.
- Do not draw decorative shapes, icons, emoji, gradients or shadows beyond the claim-bar and
  callout band the builder places. The template's look is the design.

## Colours

All colours come from the template theme (`accent1`, `dk1`, `dk2`, `lt1`, `lt2`); the builder
derives the callout tint by blending accent with white at 14% and uses dark text for body.
Never hard-code colours on slides. If the template has an unusual palette, the deck still
matches it because every colour lookup goes through the theme.

## Speaker notes

- 1–3 sentences of talk track per slide: what to say first, what to point at, what not to
  oversell. Cover: opening and storyline. Closing: invitation for questions.
- The builder appends `—— 证据与定位 ——` followed by `[id] locator: "quote"` lines and a note
  that numbers must trace to these locators. Do not remove it; do not copy it onto the slide.
- Notes are not visible text: they are not checked by the visible-text filter or the numeric
  audit, but they are part of `content_map.speaker_notes`.

## Edit-mode design rules

- The starting deck's look (layout per slide, fonts, sizes, colours, master) is preserved; the
  builder mutates text in place and only reuses `BODY_*`/`TITLE_*` shapes it created itself or
  the slide's own placeholders. Unknown shapes are never deleted unless `delete_shape` names
  them.
- Prefer the smallest change that satisfies the instruction: `set_title` for a wording change,
  bullets only when the content changes, `replace_picture` when the figure must change.
- Keep the slide's original layout; do not move a slide to a different layout unless the
  workorder asks for restructuring (`edit.action: new` on a different layout is the way to add
  a redesigned slide while keeping the original untouched).
- When the instruction adds numbers or a claim, cite the evidence so the updated slide stays
  auditable; when the instruction removes content, say so in `change_requests.detail`.
- Locked slides and `action: keep` slides are verified by content fingerprint: any accidental
  change (font, text, picture) fails `edit_scope_preservation`.

## What the visible-text filter forbids

Slide-visible text (title, subtitle, claim, bullets, callout, captions, cover meta) must not
contain: evidence ids (`E-S1-P4-02`), figure/table ids (`FIG-…`, `TAB-…`, `DATA-…`), workflow
terms (`template DNA`, `QA note`, `slide plan`, `placeholder`, `source gap`, `内部路线`,
`占位符`, `待补充`, …), model phrases (`作为一个语言模型`, `以下是为你生成的`, `示例文本`, …),
editorial labels (`读图要点`, `一句话结论`, `证据锚点`, `本页重点`, …) or `[证据]` markers.
These belong in notes, `source_anchor` or `claim_source_map`. The static QA module additionally
flags internal terms, editorial prefixes and commercial icon glyphs in the PPTX XML.

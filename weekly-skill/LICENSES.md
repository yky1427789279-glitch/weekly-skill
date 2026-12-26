# Licenses and attribution

## This package

`weekly-skill` (SKILL.md, scripts/slideskill.py, scripts/sslib/*.py except `static_qa.py`,
references/*, examples/*, SUBMISSION.md, README.md, CHANGELOG.md) is released under the MIT
License:

```
MIT License

Copyright (c) 2026 weekly-skill authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Adapted material

`scripts/sslib/static_qa.py` is adapted from `scripts/qa_pptx.py` of the reference skill
`academic-ppt-cn` supplied with task `ppt-6ad93034`. The issue codes, QA profiles and static
checks are kept; the adaptations are: package-relative import (`from .core import …`),
`Path` coercion in `inspect_pptx`, and none of the reference's binary assets, Node scripts or
design-studio workflows are included. The reference package ships no license file; if a
different license applies to that file, it supersedes the MIT statement above for
`static_qa.py`.

The design and QA references of `academic-ppt-cn` informed `references/design-rules.md` and
`references/qa-and-compliance.md` (CJK typography, evidence asset rules, visible-text filter,
edit rules, narrative presets, static QA codes). The runtime contract, evidence index, numeric
audit, versioning, rendering checks, compliance assembly and documentation were written for
this package.

## Runtime dependencies (not bundled)

| Dependency | Purpose | License (upstream) |
|---|---|---|
| python-pptx | PPTX read/write | MIT |
| PyMuPDF (pymupdf) | PDF text, images, fonts, previews | AGPL-3.0 / commercial (used as an installed runtime tool) |
| Pillow | PNG previews, montage | HPND |
| python-docx, openpyxl | DOCX/XLSX sources | MIT |
| LibreOffice (`soffice`) | PDF export (invoked as an external process) | MPL-2.0 |
| poppler (`pdftotext`, `pdftoppm`, `pdffonts`) | PDF fallback tooling | GPL-2.0/3.0 (external process) |

No third-party code is vendored in this package; all dependencies are invoked from the
runtime environment.

"""Synthetic end-to-end self test for the academic-slides skill.

Runs full pipelines on synthetic inputs (no real user data):
  A. build mode: synthetic paper PDF (text + figure + table caption) + CSV data
     → inspect → prepare → auto-plan → validate → build → export → finalize
  B. edit/adapt mode: starting deck = deck from A; workorder asks to revise one
     slide while locking cover/closing → inspect → prepare → edit plan →
     validate → build (v1) → revise (v2) → diff → rollback → finalize
  C. CJK build without a template (generated default template) → export → finalize
  D. intake variants (keep-instructions, unknown workorder keys, language and
     mode inference) + a two-column synthetic PDF (reading order, figure band)
  E. SKILL.md frontmatter parsed as strict YAML (the loader contract)
  F. local naive baseline (local_baseline.py) vs the skill deck on the same synthetic input,
     compared with `slideskill.py audit`

The test asserts on artifacts, contract fields, version/diff/rollback behaviour
and edit-scope preservation. It never pretends to have exported a PDF when
LibreOffice is unavailable: the export step reports EXPORT_TOOL_MISSING and the
result is expected to be `partial` in that case.
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import traceback
from pathlib import Path
from typing import Any

from .core import read_json, sha256_file, skill_frontmatter_issues, text_units, write_json, write_text


def _make_figure_png(path: Path) -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (900, 520), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([60, 40, 880, 490], outline=(210, 210, 210), width=2)
    bars = [(100, 72), (320, 81), (540, 86), (760, 91)]
    for i, (x, v) in enumerate(bars):
        h = int((v - 55) / 45 * 330)
        d.rectangle([x - 45, 450 - h, x + 45, 450], fill=(64, 110, 165))
        d.text((x - 18, 430 - h - 16), f"{v}%", fill=(40, 40, 40))
        d.text((x - 40, 462), f"M{i + 1}", fill=(60, 60, 60))
    d.text((70, 52), "Accuracy by method (%)", fill=(30, 30, 30))
    img.save(path)


def _make_paper_pdf(pdf_path: Path, figure_png: Path) -> None:
    try:
        import pymupdf as fitz
    except Exception:
        import fitz

    doc = fitz.open()
    pages = [
        [
            "Synthetic Benchmark of Method M for Automated Slide Analysis",
            "Abstract. We evaluate a synthetic method M on a controlled benchmark. "
            "Method M reaches 91.4% accuracy with a runtime of 2.6 s per sample, compared with 72.0% for the baseline.",
            "Keywords: synthetic benchmark; ablation; accuracy",
        ],
        [
            "1. Introduction",
            "Automated slide analysis is limited by evidence traceability. Prior work reports 68.5% accuracy on the same benchmark split.",
            "Our contributions are: (i) a controlled benchmark with 4 methods; (ii) an ablation study; (iii) an open protocol.",
        ],
        [
            "2. Method",
            "Method M combines a retrieval stage with a verification stage. The retrieval stage uses 3 candidate windows and a window size of 512 tokens.",
            "The verification stage rejects 12.5% of candidates and keeps the remaining evidence for generation.",
        ],
        [
            "3. Results",
            "Table 1. Accuracy and runtime of the four methods on the synthetic benchmark.",
            "Method M achieves 91.4% accuracy, an improvement of 19.4 percentage points over the baseline (72.0%).",
            "Ablation: removing the verification stage lowers accuracy to 84.1%.",
        ],
        [
            "3.1 Robustness and cost",
            "Runtime is 2.6 s per sample, 1.8x faster than the baseline. Memory use stays below 3.2 GB across all 4 methods.",
            "Fig. 1. Accuracy of the four methods on the synthetic benchmark.",
        ],
        [
            "4. Conclusion",
            "Method M improves accuracy by 19.4 percentage points while reducing runtime to 2.6 s per sample.",
            "Limitations: the benchmark is synthetic and covers a single task family; external validity remains to be tested.",
        ],
    ]
    for pi, lines in enumerate(pages):
        page = doc.new_page(width=595, height=842)
        y = 72
        for line in lines:
            rect = fitz.Rect(60, y, 535, y + 120)
            page.insert_textbox(rect, line, fontsize=11, fontname="helv")
            y += 26 + 13 * max(0, len(line) // 78)
        if pi == 4:
            page.insert_image(fitz.Rect(90, 420, 500, 657), filename=str(figure_png))
    doc.set_metadata({"title": "Synthetic Benchmark of Method M", "author": "Selftest"})
    doc.save(str(pdf_path))
    doc.close()


def _input_build(root: Path) -> None:
    (root / "artifacts").mkdir(parents=True, exist_ok=True)
    (root / "resources").mkdir(parents=True, exist_ok=True)
    fig = root / "resources" / "figure_source.png"
    _make_figure_png(fig)
    _make_paper_pdf(root / "resources" / "paper.pdf", fig)
    write_text(
        root / "resources" / "results.csv",
        "method,accuracy_pct,runtime_s\nBaseline,72.0,4.7\nM w/o verification,84.1,2.8\nM (ours),91.4,2.6\nOracle,94.0,9.1\n",
    )
    write_json(
        root / "case.json",
        {
            "case_id": "SELFTEST-BUILD",
            "task": "Build an academic presentation from the paper and data table.",
            "mode": "build",
            "language": "en",
            "slide_count": 7,
            "sources": ["resources/paper.pdf", "resources/results.csv"],
        },
    )
    write_text(root / "task.md", "Build a 7-slide academic presentation (English) from the supplied paper PDF and CSV table using the target template.\n")
    write_json(root / "material.json", {"title": "Synthetic Benchmark of Method M", "authors": ["Selftest"], "source": "resources/paper.pdf"})
    write_json(
        root / "artifacts" / "slide-workorder.json",
        {
            "mode": "build",
            "desired_slide_count": 7,
            "language": "en",
            "audience": "group meeting",
            "template": "target-template.pptx",
            "slide_instructions": [
                {"index": 1, "action": "keep", "detail": "Cover with title and venue line"},
                {"index": 3, "action": "keep", "detail": "Method overview with the two stages"},
                {"index": 4, "action": "keep", "detail": "Results slide shows the main accuracy numbers"},
            ],
        },
    )
    try:
        from pptx import Presentation

        prs = Presentation()  # default 4:3 template as a non-trivial target template
        prs.save(str(root / "target-template.pptx"))
    except Exception:
        pass


def _run(argv: list[str], verbose: bool) -> tuple[int, str]:
    from slideskill import main as cli_main

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli_main(argv)
    out = buf.getvalue()
    if verbose:
        print(out)
    return rc, out


def run_selftest(work_dir: Path | None = None, keep: bool = False, verbose: bool = False) -> int:
    base = Path(tempfile.mkdtemp(prefix="ss_selftest_")) if work_dir is None else Path(work_dir) / "selftest"
    if base.exists() and work_dir is not None:
        shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

    print(f"selftest workspace: {base}")
    # ------------------------------------------------------------------ case A
    print("A. build mode (EN, PDF + CSV sources, 4:3 template)")
    in_a, work_a, out_a = base / "in_build", base / "work_build", base / "out_build"
    _input_build(in_a)
    rc, _ = _run(["inspect", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    check("inspect rc=0", rc == 0)
    brief = read_json(work_a / "case_brief.json") or {}
    check("brief mode=build", brief.get("mode") == "build", str(brief.get("mode")))
    check("brief requested_slide_count=7", brief.get("requested_slide_count") == 7, str(brief.get("requested_slide_count")))
    check("template profiled", (brief.get("template") or {}).get("fingerprint") is not None, str((brief.get("template") or {}).get("fingerprint", ""))[:16])
    rc, _ = _run(["prepare", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    check("prepare rc=0", rc == 0)
    skel = read_json(out_a / "result.json") or {}
    check(
        "result-first: prepare writes a contract-shaped result skeleton",
        skel.get("status") == "partial" and "skeleton" in str((skel.get("provenance") or {}).get("generated_by", "")) and all(k in skel for k in ("case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions")),
        f"status={skel.get('status')} by={(skel.get('provenance') or {}).get('generated_by')}",
    )
    idx = read_json(work_a / "evidence_index.json") or {}
    stats = idx.get("stats", {})
    check("evidence units extracted", stats.get("units", 0) >= 8, f"units={stats.get('units')} figures={stats.get('figures')} tables={stats.get('pdf_tables')} data_tables={stats.get('data_tables')}")
    figs = read_json(work_a / "figure_index.json") or {}
    check("figure extracted from PDF", len(figs.get("figures", [])) >= 1, str([f["id"] for f in figs.get("figures", [])]))
    check("data table from CSV", len(figs.get("data_tables", [])) >= 1, str([t["id"] for t in figs.get("data_tables", [])]))
    rc, _ = _run(["auto-plan", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    check("auto-plan rc=0", rc == 0)
    plan_a = read_json(work_a / "slide_plan.json") or {}
    check("auto-plan 7 slides", len(plan_a.get("slides", [])) == 7, str([s.get("role") for s in plan_a.get("slides", [])]))
    rc, _ = _run(["validate-plan", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    val_a = read_json(work_a / "plan_validation.json") or {}
    check("validate-plan rc=0", rc == 0, f"errors={len(val_a.get('errors', []))} warnings={len(val_a.get('warnings', []))} numeric={val_a.get('stats', {}).get('numeric', {})}")
    rc, _ = _run(["build", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a), "--label", "initial", "--reason", "selftest build"], verbose)
    check("build rc=0", rc == 0)
    check("presentation.pptx exists", (out_a / "presentation.pptx").is_file(), str(out_a / "presentation.pptx"))
    versions_a = read_json(work_a / "versions.json") or {}
    check("version v1 recorded", versions_a.get("current") == "v1" and len(versions_a.get("items", [])) == 1)
    rc, _ = _run(["export", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    render_a = read_json(work_a / "render_report.json") or {}
    exported = bool((render_a.get("export") or {}).get("ok"))
    print(f"  export available: {exported}" + ("" if exported else " (LibreOffice missing → expected partial)"))
    rc, _ = _run(["finalize", "--input", str(in_a), "--work", str(work_a), "--output", str(out_a)], verbose)
    check("finalize rc=0", rc == 0)
    result_a = read_json(out_a / "result.json") or {}
    required = ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]
    check("result.json has contract fields", all(k in result_a for k in required), str([k for k in required if k not in result_a]))
    check("result status ok/partial", result_a.get("status") in {"ok", "partial"}, f"{result_a.get('status')} — {result_a.get('status_reason')}")
    if not exported:
        check("no-PDF run marked partial with EXPORT_TOOL_MISSING", result_a.get("status") == "partial" and any(e.get("code") == "EXPORT_TOOL_MISSING" for e in result_a.get("exceptions", [])))
    comp_a = result_a.get("compliance_checks", {})
    allowed_fail = set() if exported else {"export_pdf"}
    unexpected_fail = [c for c in comp_a.get("checks", []) if c.get("status") == "fail" and c.get("id") not in allowed_fail]
    check("no unexpected failed checks", not unexpected_fail, str(comp_a.get("summary")) + " " + "; ".join(f"{c['id']}:{c['detail'][:80]}" for c in unexpected_fail))
    cmap = result_a.get("content_map", [])
    check("content_map has 7 slides", len(cmap) == 7, str([c.get("role") for c in cmap]))
    check("claim_source_map written", (out_a / "claim_source_map.json").is_file() and len((read_json(out_a / "claim_source_map.json") or {}).get("entries", [])) > 0)
    check("compliance_report + plan + change_records written", all((out_a / f).is_file() for f in ["plan.json", "compliance_report.json", "change_records.json", "versions.json", "render_report.json"]))
    build_checks = {c["id"]: c["status"] for c in comp_a.get("checks", [])}
    check("template inheritance check pass", build_checks.get("template_inheritance") == "pass", str(build_checks.get("template_inheritance")))
    check("numeric audit pass", build_checks.get("numeric_audit") == "pass", str(build_checks.get("numeric_audit")))
    check("notes coverage pass", build_checks.get("speaker_notes") == "pass", str(build_checks.get("speaker_notes")))
    check("static QA not failed", build_checks.get("static_package_qa") in {"pass", "warn"}, str(build_checks.get("static_package_qa")))

    # ------------------------------------------------------------------ case B
    print("B. edit mode (starting deck from A, locked slides, revise one slide, v2, diff, rollback)")
    in_b, work_b, out_b = base / "in_edit", base / "work_edit", base / "out_edit"
    (in_b / "editing").mkdir(parents=True, exist_ok=True)
    shutil.copy2(out_a / "presentation.pptx", in_b / "editing" / "starting-deck.pptx")
    (in_b / "resources").mkdir(parents=True, exist_ok=True)
    shutil.copy2(in_a / "resources" / "paper.pdf", in_b / "resources" / "paper.pdf")
    n_start = len(plan_a.get("slides", []))
    write_json(
        in_b / "case.json",
        {
            "case_id": "SELFTEST-EDIT",
            "task": "Revise the existing deck: update slide 2 title and add a takeaway on slide 3; keep all other slides unchanged.",
            "mode": "edit",
            "language": "zh",
            "sources": ["resources/paper.pdf"],
        },
    )
    write_text(in_b / "task.md", "Edit the provided starting deck. Keep cover and closing slides locked. Update slide 2 and slide 3 only.\n")
    write_json(in_b / "material.json", {"title": "Synthetic Benchmark of Method M"})
    write_json(
        in_b / "artifacts" / "slide-workorder.json",
        {
            "mode": "edit",
            "starting_deck": "editing/starting-deck.pptx",
            "language": "zh",
            "locked_slides": [1, n_start],
            "slide_instructions": [
                {"index": 1, "action": "keep", "detail": "封面保持不变"},
                {"index": 2, "action": "replace", "detail": "把第2页标题改为中文修订标题，正文保持不变"},
                {"index": 3, "action": "replace", "detail": "第3页改为中文标题并保留原文证据"},
            ],
        },
    )
    rc, _ = _run(["inspect", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    brief_b = read_json(work_b / "case_brief.json") or {}
    check("inspect rc=0 (edit)", rc == 0)
    check("brief mode=edit", brief_b.get("mode") == "edit", str(brief_b.get("mode")) + " via " + str(brief_b.get("mode_source")))
    check("starting deck detected", bool((brief_b.get("starting_deck") or {}).get("exists")), str((brief_b.get("starting_deck") or {}).get("path")))
    check("locked slides detected", (brief_b.get("workorder", {}).get("interpreted", {}).get("locked_slides") or []) == [1, n_start], str(brief_b.get("workorder", {}).get("interpreted", {}).get("locked_slides")))
    check("template resolved to starting deck for edit", (brief_b.get("template") or {}).get("source") == "starting_deck", str((brief_b.get("template") or {}).get("source")))
    rc, _ = _run(["prepare", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    check("prepare rc=0 (edit)", rc == 0)
    idx_b = read_json(work_b / "evidence_index.json") or {}
    all_units = idx_b.get("units", [])
    ev_pool = [u["id"] for u in all_units if u.get("kind") in {"paragraph", "table_row"}]

    def edit_plan(titles: dict[int, str]) -> dict[str, Any]:
        slides = []
        for i, src in enumerate(plan_a.get("slides", []), start=1):
            role = src.get("role") or "content"
            entry: dict[str, Any] = {"role": role, "edit": {"source_slide": i, "action": "keep"}}
            if i in titles:
                entry["edit"] = {"source_slide": i, "action": "update", "ops": [{"op": "set_title", "text": titles[i]}], "reason": "workorder: revise title"}
                entry["title"] = titles[i]
                entry["evidence"] = [ev_pool[min(i, len(ev_pool) - 1)]] if ev_pool else []
            slides.append(entry)
        return {
            "schema": "slide-plan/v1",
            "case_id": "SELFTEST-EDIT",
            "mode": "edit",
            "language": "zh",
            "requested_slide_count": n_start,
            "slide_count_policy": "exact",
            "locked_slides": [1, n_start],
            "drop_unreferenced": False,
            "slides": slides,
            "change_requests": [
                {"instruction_id": 1, "status": "applied", "detail": "封面锁定未改动 (slide 1 keep)"},
                {"instruction_id": 2, "status": "applied", "detail": "第2页标题修订" if 2 in titles else "第2页 kept"},
                {"instruction_id": 3, "status": "applied", "detail": "第3页标题修订并保留证据" if 3 in titles else "第3页 kept"},
            ],
            "change_records": [{"slide": k, "change": f"标题改为“{v}”", "reason": f"workorder instruction {k}", "evidence": [ev_pool[0]] if ev_pool else []} for k, v in sorted(titles.items())],
            "uncertainty": ["selftest 使用合成材料，仅用于验证流程。"],
        }

    title2, title3 = "修订后的方法综述：两阶段流程", "结果综述：准确率与运行时间"
    write_json(work_b / "slide_plan.json", edit_plan({2: title2}))
    rc, _ = _run(["validate-plan", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    val_b = read_json(work_b / "plan_validation.json") or {}
    check("edit plan validates", rc == 0, f"errors={[e.get('code') + ':' + e.get('message', '')[:70] for e in val_b.get('errors', [])]} warnings={[w.get('code') for w in val_b.get('warnings', [])]}")
    rc, _ = _run(["build", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--label", "edit-1", "--reason", "revise slide 2"], verbose)
    check("edit build rc=0", rc == 0)
    res_b1 = read_json(out_b / "result.json")  # may be None (finalize not run yet)
    rc, _ = _run(["export", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    rc, _ = _run(["finalize", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    result_b = read_json(out_b / "result.json") or {}
    comp_b = {c["id"]: c for c in result_b.get("compliance_checks", {}).get("checks", [])}
    check("edit scope preservation pass", comp_b.get("edit_scope_preservation", {}).get("status") == "pass", str(comp_b.get("edit_scope_preservation", {}).get("detail"))[:160])
    if (out_b / "presentation.pdf").exists():
        check("export_artifact.exists is True when a PDF was produced", (result_b.get("export_artifact") or {}).get("exists") is True, str((result_b.get("export_artifact") or {}).get("exists")))
        dn_b = (out_b / "DELIVERY_NOTES.md").read_text(encoding="utf-8") if (out_b / "DELIVERY_NOTES.md").is_file() else ""
        check("DELIVERY_NOTES does not claim the PDF is missing", "NOT produced" not in dn_b, dn_b.splitlines()[5] if dn_b else "")
    check("edit slide count = starting count", result_b.get("editable_source", {}).get("slide_count") == n_start, str(result_b.get("editable_source", {}).get("slide_count")))
    check("locked slide untouched (hash equal)", all("src1→out1:unchanged" in str(comp_b.get("edit_scope_preservation", {}).get("actual", {}).get("mapping", [])) for _ in [0]) or "unchanged" in str(comp_b.get("edit_scope_preservation", {}).get("detail", "")), str(comp_b.get("edit_scope_preservation", {}).get("actual"))[:160])
    cr_b = read_json(out_b / "change_records.json") or {}
    check("change record written for edit", len(cr_b.get("rounds", [])) >= 1 and cr_b["rounds"][-1].get("action") == "build")
    # v2: cumulative plan — edits on slide 2 are kept, slide 3 is added
    write_json(work_b / "slide_plan.json", edit_plan({2: title2, 3: title3}))
    rc, _ = _run(["build", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--label", "edit-2", "--reason", "revise slide 3"], verbose)
    versions_b = read_json(work_b / "versions.json") or {}
    check("second build creates v2", rc == 0 and versions_b.get("current") == "v2" and len(versions_b.get("items", [])) == 2, str([v.get("version") for v in versions_b.get("items", [])]))
    v2 = next((v for v in versions_b.get("items", []) if v["version"] == "v2"), {})
    check("v2 diff reports 1 modified slide", (v2.get("diff_summary") or {}).get("modified") == 1, str(v2.get("diff_summary")) + f" changed={v2.get('changed_slides')}")
    rc, out = _run(["diff", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--from", "v1", "--to", "v2"], verbose)
    check("diff command rc=0", rc == 0 and "'modified': 1" in out, out.strip().splitlines()[0] if out.strip() else "")
    v1_item = next((v for v in versions_b.get("items", []) if v["version"] == "v1"), {})
    rc, _ = _run(["rollback", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--version", "v1", "--reason", "selftest rollback"], verbose)
    check("rollback rc=0", rc == 0)
    check("rollback restores v1 hash", sha256_file(out_b / "presentation.pptx") == v1_item.get("pptx_sha256"), f"{sha256_file(out_b / 'presentation.pptx')[:12]} vs {str(v1_item.get('pptx_sha256'))[:12]}")
    rc, _ = _run(["finalize", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    result_b2 = read_json(out_b / "result.json") or {}
    comp_b2 = {c["id"]: c for c in result_b2.get("compliance_checks", {}).get("checks", [])}
    check("finalize after rollback: version check pass", comp_b2.get("version_and_change_records", {}).get("status") == "pass", str(comp_b2.get("version_and_change_records", {}).get("detail"))[:120])
    check("finalize after rollback: edit scope still pass", comp_b2.get("edit_scope_preservation", {}).get("status") == "pass")

    # ------------------------------------------------------------------ case C
    print("C. CJK build without template (default 16:9 template generated, Chinese notes source)")
    in_c, work_c, out_c = base / "in_cjk", base / "work_cjk", base / "out_cjk"
    (in_c / "resources").mkdir(parents=True, exist_ok=True)
    write_text(
        in_c / "resources" / "研究笔记.md",
        "# 方法 M 的准确率评估\n\n"
        "## 研究背景\n\n"
        "自动化幻灯片分析长期受限于证据可追溯性。已有工作在相同基准划分上报告 68.5% 的准确率，但缺少对证据来源的逐条核验。\n\n"
        "## 方法\n\n"
        "方法 M 由检索阶段与核验阶段组成。检索阶段使用 3 个候选窗口，窗口长度为 512 个词元；核验阶段剔除 12.5% 的候选证据，仅保留可核验的证据用于生成。\n\n"
        "## 结果\n\n"
        "表 1. 四种方法在合成基准上的准确率与运行时间。\n\n"
        "方法 M 的准确率达到 91.4%，相对基线（72.0%）提升 19.4 个百分点。消融实验表明，移除核验阶段后准确率下降到 84.1%。\n\n"
        "图 1. 四种方法在合成基准上的准确率对比。\n\n"
        "运行时间为每个样本 2.6 秒，比基线快 1.8 倍，内存占用保持在 3.2 GB 以下。\n\n"
        "## 结论\n\n"
        "方法 M 在提升 19.4 个百分点准确率的同时，将运行时间缩短到每个样本 2.6 秒。\n\n"
        "## 局限\n\n"
        "本基准为合成数据，仅覆盖单一任务类型，外部效度仍需在真实数据上验证。\n",
    )
    write_json(in_c / "case.json", {"case_id": "SELFTEST-CJK", "task": "根据研究笔记制作 6 页中文组会汇报 PPT。", "mode": "build", "language": "zh", "slide_count": 6})
    write_text(in_c / "task.md", "请根据 resources/研究笔记.md 制作 6 页中文组会汇报 PPT，不提供模板。\n")
    write_json(in_c / "material.json", {"title": "方法 M 的准确率评估", "authors": ["Selftest"], "source": "resources/研究笔记.md"})
    write_json(in_c / "artifacts" / "slide-workorder.json", {"mode": "build", "desired_slide_count": 6, "language": "zh", "audience": "组会"})
    rc, _ = _run(["inspect", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
    brief_c = read_json(work_c / "case_brief.json") or {}
    check("inspect rc=0 (CJK)", rc == 0)
    check("no template → generated_default", (brief_c.get("template") or {}).get("source") == "generated_default", str((brief_c.get("template") or {}).get("source")))
    rc, _ = _run(["prepare", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
    rc, _ = _run(["auto-plan", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
    check("CJK auto-plan rc=0", rc == 0)
    plan_c = read_json(work_c / "slide_plan.json") or {}
    check("CJK auto-plan 6 slides", len(plan_c.get("slides", [])) == 6, str([s.get("title") for s in plan_c.get("slides", [])][:6]))
    rc, _ = _run(["build", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c), "--label", "initial", "--reason", "selftest cjk"], verbose)
    check("CJK build rc=0", rc == 0)
    rc, _ = _run(["export", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
    pdf_c = (out_c / "presentation.pdf").exists()
    check(
        "CJK export rc consistent with exporter availability",
        (pdf_c and rc == 0) or ((not pdf_c) and rc in (0, 1)),
        f"rc={rc} pdf={pdf_c}",
    )
    rc, _ = _run(["finalize", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
    result_c = read_json(out_c / "result.json") or {}
    comp_c = result_c.get("compliance_checks", {})
    unexpected_c = [c for c in comp_c.get("checks", []) if c.get("status") == "fail" and c.get("id") != "export_pdf"]
    check("CJK finalize: no unexpected fails", not unexpected_c, str(comp_c.get("summary")) + " " + "; ".join(f"{c['id']}:{c['detail'][:90]}" for c in unexpected_c))
    check(
        "CJK status ok when a PDF was exported (partial only without exporter)",
        result_c.get("status") == ("ok" if pdf_c else "partial"),
        f"{result_c.get('status')} pdf={pdf_c}",
    )
    c_checks = {c["id"]: c for c in comp_c.get("checks", [])}
    check("CJK default-template inheritance pass", c_checks.get("template_inheritance", {}).get("status") == "pass", str(c_checks.get("template_inheritance", {}).get("detail"))[:120])
    check("CJK numeric audit pass", c_checks.get("numeric_audit", {}).get("status") == "pass", str(c_checks.get("numeric_audit", {}).get("detail"))[:120])
    check("TEMPLATE_MISSING declared", any(e.get("code") == "TEMPLATE_MISSING" for e in result_c.get("exceptions", [])))
    titles_c = [c.get("title", "") for c in result_c.get("content_map", [])]
    check("CJK titles present", any(any("\u4e00" <= ch <= "\u9fff" for ch in t) for t in titles_c), str(titles_c[:3]))
    plan_titles_c = [s.get("title", "") for s in plan_c.get("slides", []) if s.get("role") not in {"cover", "closing"}]
    check(
        "CJK auto-plan titles are single sentences (split on 。)",
        bool(plan_titles_c) and all(t.count("。") <= 1 for t in plan_titles_c),
        str(plan_titles_c[:4]),
    )
    max_b_u = max([text_units(b.get("text", "")) for s in plan_c.get("slides", []) for b in s.get("bullets", [])] or [0])
    check("CJK auto-plan bullets fit the bullet width limit", max_b_u <= 66, f"max={max_b_u}")
    if pdf_c:
        ext_pdf = base / "external_render.pdf"
        shutil.copy2(out_c / "presentation.pdf", ext_pdf)
        rc_adopt, _ = _run(["export", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c), "--pdf-source", str(ext_pdf)], verbose)
        rr_c = read_json(work_c / "render_report.json") or {}
        check(
            "export --pdf-source adopts an external PDF",
            rc_adopt == 0 and str((rr_c.get("export") or {}).get("engine", "")).startswith("external:adopted"),
            str((rr_c.get("export") or {}).get("engine")),
        )
        rc_fin2, _ = _run(["finalize", "--input", str(in_c), "--work", str(work_c), "--output", str(out_c)], verbose)
        result_c2 = read_json(out_c / "result.json") or {}
        check(
            "adopted PDF still finalizes as ok",
            rc_fin2 == 0 and result_c2.get("status") == "ok",
            f"{result_c2.get('status')} engine={str((result_c2.get('export_artifact') or {}).get('engine'))}",
        )

    # ------------------------------------------------------------------ case D
    print("D. intake variants + language/mode inference + two-column PDF evidence")
    from .intake import interpret_workorder

    wo_variant = {
        "mode": "edit",
        "slide_instructions": [
            {"slide": 1, "action": "keep", "instruction": "标题页保持不变，不要修改"},
            {"slide": 3, "action": "replace_text", "instruction": "Replace the outdated 68.5% accuracy with the 91.4% result"},
            {"slide": "5", "instruction": "Keep slide 5 as is"},
        ],
        "presentation_directives": {"tone": "neutral academic"},
    }
    interp = interpret_workorder(wo_variant, "/input/artifacts/slide-workorder.json", None, None, "", "/input")
    check("keep-instruction locks slides 1 and 5", interp.get("locked_slides") == [1, 5], str(interp.get("locked_slides")))
    check("replace_text instruction does not lock slide 3", 3 not in (interp.get("locked_slides") or []))
    unmapped_src = " ".join(str(u.get("source")) for u in (interp.get("unmapped") or []))
    check("unrecognised workorder key reported", "presentation_directives" in unmapped_src or "tone" in unmapped_src, unmapped_src[:120])

    # English input without an explicit language key → language inferred as en
    in_e, work_e, out_e = base / "in_lang", base / "work_lang", base / "out_lang"
    (in_e / "resources").mkdir(parents=True, exist_ok=True)
    write_text(in_e / "resources" / "notes.md", "Method M reaches 82.0% accuracy on the benchmark with 5 stages.\n")
    write_json(in_e / "case.json", {"case_id": "SELFTEST-LANG", "task": "Create a 4-slide journal club deck from the notes."})
    write_text(in_e / "task.md", "Create a 4-slide journal club deck from resources/notes.md.\n")
    write_json(in_e / "material.json", {"title": "Method M notes", "source": "resources/notes.md"})
    write_json(in_e / "artifacts" / "slide-workorder.json", {"mode": "build", "slide_count": 4})
    rc, _ = _run(["inspect", "--input", str(in_e), "--work", str(work_e), "--output", str(out_e)], verbose)
    brief_e = read_json(work_e / "case_brief.json") or {}
    check("English input infers language=en", rc == 0 and brief_e.get("language") == "en", f"{brief_e.get('language')} / {str(brief_e.get('language_source'))[:80]}")

    # starting deck under editing/ with no explicit mode → edit
    in_f, work_f, out_f = base / "in_mode", base / "work_mode", base / "out_mode"
    (in_f / "editing").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(out_a / "presentation.pptx", in_f / "editing" / "starting-deck.pptx")
    write_json(in_f / "case.json", {"case_id": "SELFTEST-MODE"})
    write_json(in_f / "artifacts" / "slide-workorder.json", {"slide_instructions": [{"slide": 1, "action": "keep"}]})
    rc, _ = _run(["inspect", "--input", str(in_f), "--work", str(work_f), "--output", str(out_f)], verbose)
    brief_f = read_json(work_f / "case_brief.json") or {}
    check(
        "starting deck under editing/ with no explicit mode → edit",
        rc == 0 and brief_f.get("mode") == "edit" and str(brief_f.get("mode_source", "")).startswith("heuristic"),
        f"{brief_f.get('mode')} / {str(brief_f.get('mode_source'))[:90]}",
    )

    # two-column synthetic PDF: reading order and figure band must respect the columns
    try:
        import pymupdf as fitz
    except Exception:
        import fitz
    in_d, work_d, out_d = base / "in_twocol", base / "work_twocol", base / "out_twocol"
    (in_d / "resources").mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_textbox(fitz.Rect(50, 36, 545, 72), "Two-Column Synthetic Paper on Slide Systems", fontsize=14)
    y = 92
    for t in [
        "Left column one. Our slide system reaches 77.5% accuracy with 4 stages in the two-column layout.",
        "Left column two. The ablation removes the verification stage and accuracy falls to 61.2%.",
    ]:
        page.insert_textbox(fitz.Rect(50, y, 280, y + 60), t, fontsize=9)
        y += 66
    page.draw_rect(fitz.Rect(70, y + 6, 260, y + 86), color=(0.2, 0.3, 0.5), fill=(0.9, 0.92, 0.96))
    page.draw_line(fitz.Point(85, y + 76), fitz.Point(245, y + 30), color=(0.2, 0.2, 0.2), width=1)
    y_cap = y + 92
    page.insert_textbox(fitz.Rect(50, y_cap, 280, y_cap + 30), "Fig. 1. Left-column vector figure of accuracy by stage.", fontsize=9)
    page.insert_textbox(fitz.Rect(50, y_cap + 36, 280, y_cap + 96), "Left column three. Figure 1 shows the stage-wise accuracy of the system.", fontsize=9)
    y2 = 92
    for t in [
        "Right column one. The baseline reports 54.3% accuracy on the same split of 120 slides.",
        "Right column two. Runtime is 2.4 s per slide and memory stays below 2.1 GB.",
        "Right column three. The discussion covers 3 remaining limitations of the study.",
    ]:
        page.insert_textbox(fitz.Rect(315, y2, 545, y2 + 60), t, fontsize=9)
        y2 += 60
    doc.save(str(in_d / "resources" / "paper.pdf"))
    doc.close()
    write_json(in_d / "case.json", {"case_id": "SELFTEST-TWOCOL", "task": "Build a 5-slide English journal-club deck from the two-column paper.", "mode": "build", "language": "en", "slide_count": 5})
    write_text(in_d / "task.md", "Build a 5-slide English journal-club deck from resources/paper.pdf (a two-column paper).\n")
    write_json(in_d / "material.json", {"title": "Two-Column Synthetic Paper on Slide Systems", "authors": ["Selftest"], "source": "resources/paper.pdf"})
    write_json(in_d / "artifacts" / "slide-workorder.json", {"mode": "build", "desired_slide_count": 5, "language": "en"})
    rc, _ = _run(["inspect", "--input", str(in_d), "--work", str(work_d), "--output", str(out_d)], verbose)
    check("two-column inspect rc=0", rc == 0)
    rc, _ = _run(["prepare", "--input", str(in_d), "--work", str(work_d), "--output", str(out_d)], verbose)
    check("two-column prepare rc=0", rc == 0)
    ev_d = read_json(work_d / "evidence_index.json") or {}
    left_idx = [i for i, u in enumerate(ev_d.get("units", [])) if "Left column" in u.get("text", "")]
    right_idx = [i for i, u in enumerate(ev_d.get("units", [])) if "Right column" in u.get("text", "")]
    check(
        "two-column reading order: left column before right column",
        bool(left_idx) and bool(right_idx) and max(left_idx) < min(right_idx),
        f"left={left_idx} right={right_idx}",
    )
    fig_d = read_json(work_d / "figure_index.json") or {}
    fig_boxes = [f.get("bbox_pt") for f in fig_d.get("figures", []) if f.get("bbox_pt")]
    check(
        "two-column figure band stays inside the caption's column",
        bool(fig_boxes) and all(box[2] <= 300.0 for box in fig_boxes),
        str(fig_boxes)[:160],
    )

    # ------------------------------------------------------------------ case E
    print("E. SKILL.md frontmatter parsed as strict YAML (loader contract)")
    skill_md = Path(__file__).resolve().parents[2] / "SKILL.md"
    fm_issues = skill_frontmatter_issues(skill_md.read_text(encoding="utf-8")) if skill_md.is_file() else ["SKILL.md not found"]
    check("packaged SKILL.md frontmatter is valid YAML (name+description ≤500)", not fm_issues, str(fm_issues)[:200])
    bad_fm = "---\nname: weekly-skill\ndescription: Evidence something. Commands: slideskill.py doctor\n---\nbody\n"
    check(
        "plain scalar with 'Commands: ...' is rejected (the 1.1.0 defect)",
        any("not valid YAML" in i or "': '" in i for i in skill_frontmatter_issues(bad_fm)),
        str(skill_frontmatter_issues(bad_fm))[:160],
    )
    long_fm = "---\nname: weekly-skill\ndescription: >-\n  " + "word " * 120 + "\n---\nbody\n"
    check(
        "description over 500 chars is rejected",
        any("chars (> 500" in i for i in skill_frontmatter_issues(long_fm)),
        str(skill_frontmatter_issues(long_fm))[:160],
    )
    good_fm = "---\nname: weekly-skill\ndescription: >-\n  line one\n  line two\n---\nbody\n"
    check("folded block description is accepted", skill_frontmatter_issues(good_fm) == [], str(skill_frontmatter_issues(good_fm)))

    # ------------------------------------------------------------------ case F
    print("F. local naive baseline vs skill deck (synthetic audit comparison)")
    import subprocess
    import sys

    baseline_script = Path(__file__).resolve().parents[2] / "scripts" / "local_baseline.py"
    base_out = base / "out_baseline"
    import os as _os

    child_env = dict(_os.environ)
    child_env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, str(baseline_script), "--work", str(work_a), "--out", str(base_out)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=child_env,
    )
    check("baseline script rc=0 (naive deck built without the pipeline)", proc.returncode == 0 and (base_out / "baseline.pptx").is_file(), (proc.stderr or proc.stdout)[-160:])
    template_a = in_a / "target-template.pptx"
    _run(["audit", "--pptx", str(base_out / "baseline.pptx"), "--work", str(work_a), "--template", str(template_a), "--report", str(base / "audit_base.json")], verbose)
    _run(["audit", "--pptx", str(out_a / "presentation.pptx"), "--plan", str(work_a / "slide_plan.json"), "--work", str(work_a), "--template", str(template_a), "--report", str(base / "audit_skill.json")], verbose)
    ab = read_json(base / "audit_base.json") or {}
    ask = read_json(base / "audit_skill.json") or {}
    b_notes = ((ab.get("checks") or {}).get("notes_coverage") or {}).get("value", 0)
    s_notes = ((ask.get("checks") or {}).get("notes_coverage") or {}).get("value", 0)
    b_claims = ((ab.get("checks") or {}).get("bullets") or {}).get("claim_band_slides", 0)
    s_claims = ((ask.get("checks") or {}).get("bullets") or {}).get("claim_band_slides", 0)
    b_ti = (ab.get("checks") or {}).get("template_inheritance") or {}
    s_ti = (ask.get("checks") or {}).get("template_inheritance") or {}
    b_sq = ((ab.get("checks") or {}).get("static_qa") or {}).get("status")
    s_sq = ((ask.get("checks") or {}).get("static_qa") or {}).get("status")
    check("A/B: skill deck has speaker notes, baseline has none", s_notes >= 0.8 and b_notes == 0, f"skill={s_notes} baseline={b_notes}")
    check("A/B: skill deck has claim bands, baseline has none", s_claims > 0 and b_claims == 0, f"skill={s_claims} baseline={b_claims}")
    check(
        "A/B: skill inherits the template, baseline changes slide size",
        s_ti.get("size_equal") is True and b_ti.get("size_equal") is False,
        f"skill={s_ti} baseline={b_ti}",
    )
    check(
        "A/B: skill deck passes plan validation, baseline has no plan",
        ((ask.get("checks") or {}).get("plan_validation") or {}).get("ok") is True and "plan_validation" not in (ab.get("checks") or {}),
        f"skill={((ask.get('checks') or {}).get('plan_validation'))} baseline_sq={b_sq} skill_sq={s_sq}",
    )

    # ------------------------------------------------------------------ case G
    print("G. correctness regressions (workorder count, contract extras, sparse/auto edit, table numbers, stale PDF)")
    in_g, work_g, out_g = base / "in_contract", base / "work_contract", base / "out_contract"
    (in_g / "resources").mkdir(parents=True, exist_ok=True)
    shutil.copy2(in_c / "resources" / "研究笔记.md", in_g / "resources" / "notes.md")
    write_json(
        in_g / "case.json",
        {"case_id": "SELFTEST-CONTRACT", "task": "Build a deck from the notes.", "mode": "build", "output_contract": ["case_id", "status", "extra_field"]},
    )
    write_text(in_g / "task.md", "Build a deck from resources/notes.md.\n")
    write_json(in_g / "material.json", {"title": "Method M notes", "source": "resources/notes.md"})
    write_json(in_g / "artifacts" / "slide-workorder.json", {"mode": "build", "desired_slide_count": 5})
    rc, _ = _run(["inspect", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    brief_g = read_json(work_g / "case_brief.json") or {}
    check(
        "workorder-only desired_slide_count is parsed",
        brief_g.get("requested_slide_count") == 5 and "slide-workorder" in str(brief_g.get("slide_count_source")),
        f"{brief_g.get('requested_slide_count')} via {brief_g.get('slide_count_source')}",
    )
    check("case output_contract extra field is preserved in the brief", "extra_field" in (brief_g.get("output_contract") or []), str(brief_g.get("output_contract")))
    _run(["prepare", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    rc, _ = _run(["auto-plan", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    plan_g = read_json(work_g / "slide_plan.json") or {}
    check("workorder-only count drives auto-plan length", rc == 0 and len(plan_g.get("slides", [])) == 5, str(len(plan_g.get("slides", []))))
    _run(["build", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    _run(["finalize", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    res_g = read_json(out_g / "result.json") or {}
    comp_g = {c["id"]: c for c in res_g.get("compliance_checks", {}).get("checks", [])}
    check("extra output_contract field is emitted in result.json", "extra_field" in res_g, str([k for k in res_g if k == "extra_field"]))
    check("output_contract check passes against the case contract", comp_g.get("output_contract", {}).get("status") == "pass", str(comp_g.get("output_contract", {}).get("detail"))[:160])

    # sparse edit plan survives finalize (slide_plan.json is not rewritten with defaults)
    rc, _ = _run(["finalize", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    plan_b_after = read_json(work_b / "slide_plan.json") or {}
    s2_prov = (plan_b_after.get("slides") or [{}, {}])[1].get("_provided") if len(plan_b_after.get("slides") or []) > 1 else []
    check("finalize keeps the authored sparse plan (no default fields leak into _provided)", "bullets" not in (s2_prov or []) and "speaker_notes" not in (s2_prov or []), str(s2_prov))

    # auto edit: title-only rewrite must not clear body or notes
    from pptx import Presentation as _Prs

    def _body_texts(pptx_path: Path, idx: int) -> list[str]:
        prs = _Prs(str(pptx_path))
        s = prs.slides[idx]
        out: list[str] = []
        for sh in s.shapes:
            if not getattr(sh, "has_text_frame", False):
                continue
            txt = sh.text_frame.text.strip()
            if not txt:
                continue
            if getattr(sh, "is_placeholder", False) and "TITLE" in str(getattr(sh.placeholder_format, "type", "")):
                continue
            out.append(txt)
        return out

    start_deck_b = in_b / "editing" / "starting-deck.pptx"
    before_body = _body_texts(start_deck_b, 1)
    before_cover = " | ".join(_body_texts(start_deck_b, 0))
    rc, _ = _run(["auto-plan", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--force"], verbose)
    plan_auto_b = read_json(work_b / "slide_plan.json") or {}
    auto_slides = plan_auto_b.get("slides") or []
    check(
        "auto edit plan is sparse (no bullets/speaker_notes defaults injected)",
        bool(auto_slides) and all("bullets" not in (s.get("_provided") or []) and "speaker_notes" not in (s.get("_provided") or []) for s in auto_slides),
        str([s.get("_provided") for s in auto_slides[:2]]),
    )
    rc, _ = _run(["build", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b), "--label", "auto-edit", "--reason", "auto title edit"], verbose)
    check("auto edit build rc=0", rc == 0, str(rc))
    after_body = _body_texts(out_b / "presentation.pptx", 1)
    after_cover = " | ".join(_body_texts(out_b / "presentation.pptx", 0))
    check("auto edit keeps the body of a title-only edited slide", before_body == after_body and bool(before_body), f"before={len(before_body)} after={len(after_body)}")
    check("auto edit keeps the locked cover unchanged", before_cover == after_cover, f"{before_cover[:60]} vs {after_cover[:60]}")
    _run(["finalize", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
    res_auto = read_json(out_b / "result.json") or {}
    comp_auto = {c["id"]: c for c in res_auto.get("compliance_checks", {}).get("checks", [])}
    check(
        "unapplied workorder instructions make the result partial (coverage fails)",
        comp_auto.get("workorder_coverage", {}).get("status") == "fail" and res_auto.get("status") == "partial",
        f"coverage={comp_auto.get('workorder_coverage', {}).get('status')} status={res_auto.get('status')}",
    )

    # native table cells are included in the numeric audit
    from .plan import validate_plan as _validate_plan

    ev_idx_x = {
        "units": [
            {"id": "E-X-1", "text": "Accuracy is 91.4% with 4 methods.", "numbers": ["91.4", "4"], "kind": "paragraph", "source_id": "S1", "page": 1, "section": "Results"}
        ]
    }
    plan_bad = {
        "schema": "slide-plan/v1",
        "mode": "build",
        "language": "en",
        "requested_slide_count": 3,
        "slide_count_policy": "exact",
        "slides": [
            {"role": "cover", "title": "Cover title", "subtitle": "sub", "evidence": ["E-X-1"], "speaker_notes": "Talk track for the cover slide of this synthetic deck.", "bullets": []},
            {
                "role": "result",
                "title": "Table numbers are audited",
                "claim": "Accuracy reaches 91.4% with 4 methods.",
                "bullets": [{"text": "Accuracy is 91.4% with 4 methods.", "evidence": ["E-X-1"]}],
                "table": {"rows": [["Method", "Accuracy"], ["M", "12.3"]], "evidence": ["E-X-1"], "caption": "Table 1. Results"},
                "evidence": ["E-X-1"],
                "speaker_notes": "Talk track for the table slide of this synthetic deck.",
            },
            {"role": "closing", "title": "Thanks", "claim": "", "evidence": ["E-X-1"], "speaker_notes": "Thank the audience and invite questions.", "bullets": []},
        ],
    }
    rep_bad = _validate_plan(plan_bad, ev_idx_x, {}, {"case_id": "T", "mode": "build", "requested_slide_count": 3, "language": "en"})
    miss_fields = [e.get("field") for e in rep_bad.get("errors", []) if e.get("code") == "plan.unmatched_number"]
    check("native table cells are audited for numbers", any(str(f).startswith("table.rows") for f in miss_fields), str(miss_fields))

    # finalize with unmatched numbers: must not crash, writes partial result.json
    write_json(work_g / "plan_bad.json", plan_bad)
    rc_val, _ = _run(["validate-plan", "--plan", str(work_g / "plan_bad.json"), "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    check("plan with an unaudited table number fails validation", rc_val == 1, f"rc={rc_val}")
    rc_bld, _ = _run(["build", "--plan", str(work_g / "plan_bad.json"), "--ignore-validation", "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    rc_fin, _ = _run(["finalize", "--plan", str(work_g / "plan_bad.json"), "--input", str(in_g), "--work", str(work_g), "--output", str(out_g)], verbose)
    res_bad = read_json(out_g / "result.json") or {}
    check(
        "finalize with unmatched numbers does not crash and records them",
        rc_bld == 0 and rc_fin == 0 and res_bad.get("status") == "partial" and bool(((res_bad.get("human_review") or {}).get("unmatched_numbers"))),
        f"rc_fin={rc_fin} status={res_bad.get('status')} unmatched={((res_bad.get('human_review') or {}).get('unmatched_numbers') or [])[:2]}",
    )

    # stale PDF: render report hash no longer matches the current PPTX -> export_pdf fails
    if (out_b / "presentation.pdf").exists() and (work_b / "render_report.json").is_file():
        rr_stale = read_json(work_b / "render_report.json") or {}
        rr_stale["pptx_sha256"] = "0" * 64
        write_json(work_b / "render_report.json", rr_stale)
        _run(["finalize", "--input", str(in_b), "--work", str(work_b), "--output", str(out_b)], verbose)
        res_stale = read_json(out_b / "result.json") or {}
        comp_stale = {c["id"]: c for c in res_stale.get("compliance_checks", {}).get("checks", [])}
        check(
            "stale PDF/render report is rejected (export_pdf fails)",
            comp_stale.get("export_pdf", {}).get("status") == "fail" and res_stale.get("status") == "partial",
            str(comp_stale.get("export_pdf", {}).get("detail"))[:140],
        )

    # role cards: method and conclusion slides with 2-4 text-only bullets render as cards
    try:
        from . import deck as decklib
        from .plan import normalise_plan
        from pptx import Presentation as _P

        cards_work, cards_out = base / "work_cards", base / "out_cards"
        brief_c = read_json(work_a / "case_brief.json") or {}
        plan_c = json.loads((work_a / "slide_plan.json").read_text(encoding="utf-8"))
        plan_c["slides"][3]["title"] = "Method M pairs retrieval with verification"
        plan_c["slides"][3]["claim"] = "Retrieval proposes candidates; verification filters them."
        plan_c["slides"][3]["bullets"] = [
            {"text": "Method M combines a retrieval stage with a verification stage.", "level": 0, "evidence": ["E-S1-P3-02"]},
            {"text": "The retrieval stage uses 3 candidate windows and a window size of 512 tokens.", "level": 0, "evidence": ["E-S1-P3-02"]},
            {"text": "The verification stage rejects 12.5% of candidates and keeps the remaining evidence for generation.", "level": 0, "evidence": ["E-S1-P3-03"]},
        ]
        plan_c["slides"][5]["title"] = "Method M improves accuracy and lowers runtime"
        plan_c["slides"][5]["claim"] = "Gains hold under lower runtime"
        plan_c["slides"][5]["bullets"] = [
            {"text": "Method M improves accuracy by 19.4 percentage points while reducing runtime to 2.6 s per sample.", "level": 0, "evidence": ["E-S1-P6-02"]},
            {"text": "Limitations: the benchmark is synthetic and covers a single task family;", "level": 0, "evidence": ["E-S1-P6-03"]},
            {"text": "external validity remains to be tested.", "level": 0, "evidence": ["E-S1-P6-03"]},
        ]
        decklib.build_deck(
            normalise_plan(plan_c, brief_c),
            brief_c,
            read_json(work_a / "evidence_index.json") or {},
            read_json(work_a / "figure_index.json") or {},
            cards_work,
            cards_out,
        )
        prs_c = _P(str(cards_out / "presentation.pptx"))
        names4 = [sh.name for sh in prs_c.slides[3].shapes]
        names6 = [sh.name for sh in prs_c.slides[5].shapes]
        n_cards = sum(1 for n in names4 + names6 if n.startswith("CARD_") and n[5:].isdigit())
        check(
            "role cards render for method and conclusion slides",
            n_cards == 6 and any(n.startswith("CARD_TEXT_") for n in names4) and any(n.startswith("CARD_BAR_") for n in names6),
            f"cards={n_cards} slide4={[n for n in names4 if n.startswith('CARD')][:4]}",
        )
    except Exception as exc:
        check("role cards render for method and conclusion slides", False, f"{type(exc).__name__}: {exc}")

    # ------------------------------------------------------------------ case H
    print("H. adapt mode with a distinct target template (rebuild on target template, seed text from starting deck)")
    in_h, work_h, out_h = base / "in_adapt", base / "work_adapt", base / "out_adapt"
    (in_h / "adaptation").mkdir(parents=True, exist_ok=True)
    (in_h / "resources").mkdir(parents=True, exist_ok=True)
    shutil.copy2(out_a / "presentation.pptx", in_h / "adaptation" / "starting-deck.pptx")
    shutil.copy2(in_a / "target-template.pptx", in_h / "target-template.pptx")
    shutil.copy2(in_a / "resources" / "paper.pdf", in_h / "resources" / "paper.pdf")
    write_json(in_h / "case.json", {"case_id": "SELFTEST-ADAPT", "task": "Adapt the starting deck to the target template for a shorter talk.", "mode": "adapt", "language": "en", "slide_count": n_start})
    write_text(in_h / "task.md", "Adapt adaptation/starting-deck.pptx to the supplied target-template.pptx, keeping the content.\n")
    write_json(in_h / "material.json", {"title": "Synthetic Benchmark of Method M"})
    write_json(
        in_h / "artifacts" / "slide-workorder.json",
        {"mode": "adapt", "starting_deck": "adaptation/starting-deck.pptx", "template": "target-template.pptx", "desired_slide_count": n_start, "language": "en"},
    )
    rc, _ = _run(["inspect", "--input", str(in_h), "--work", str(work_h), "--output", str(out_h)], verbose)
    brief_h = read_json(work_h / "case_brief.json") or {}
    check("adapt: target template and starting deck both resolved", (brief_h.get("template") or {}).get("source") == "supplied_template" and (brief_h.get("starting_deck") or {}).get("exists") is True, f"{((brief_h.get('template') or {}).get('source'))} deck={((brief_h.get('starting_deck') or {}).get('path'))}")
    _run(["prepare", "--input", str(in_h), "--work", str(work_h), "--output", str(out_h)], verbose)
    rc, _ = _run(["auto-plan", "--input", str(in_h), "--work", str(work_h), "--output", str(out_h), "--force"], verbose)
    check("adapt auto-plan rc=0", rc == 0, str(rc))
    rc, _ = _run(["build", "--input", str(in_h), "--work", str(work_h), "--output", str(out_h), "--label", "adapt", "--reason", "selftest adapt"], verbose)
    check("adapt build rc=0", rc == 0, str(rc))
    btp = read_json(work_h / "build_template_profile.json") or {}
    check("adapt: deck is built on the target template", btp.get("fingerprint") == (brief_h.get("template") or {}).get("fingerprint"), f"{str(btp.get('fingerprint'))[:12]} vs {str((brief_h.get('template') or {}).get('fingerprint'))[:12]}")
    _run(["finalize", "--input", str(in_h), "--work", str(work_h), "--output", str(out_h)], verbose)
    res_h = read_json(out_h / "result.json") or {}
    comp_h = {c["id"]: c for c in res_h.get("compliance_checks", {}).get("checks", [])}
    titles_h = [c.get("title", "") for c in res_h.get("content_map", [])]
    check(
        "adapt finalize: inheritance pass, scope pass, titles seeded",
        comp_h.get("template_inheritance", {}).get("status") == "pass" and comp_h.get("edit_scope_preservation", {}).get("status") == "pass" and any(titles_h),
        f"inherit={comp_h.get('template_inheritance', {}).get('status')} scope={comp_h.get('edit_scope_preservation', {}).get('status')} titles={titles_h[:3]}",
    )
    figs_h = [f.get("id") for c in res_h.get("content_map", []) for f in c.get("figures", [])]
    bullets_h = sum(len(c.get("bullets") or []) for c in res_h.get("content_map", []))
    check(
        "adapt carries content, notes and figures from the starting deck",
        bullets_h > 0 and any(str(f).startswith("ADAPT-FIG") for f in figs_h) and comp_h.get("evidence_integrity", {}).get("status") != "fail",
        f"bullets={bullets_h} figures={figs_h} evidence={comp_h.get('evidence_integrity', {}).get('status')}",
    )

    # ------------------------------------------------------------------ summary
    failed = [c for c in checks if not c["ok"]]
    print(f"selftest: {len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        print("failed checks:")
        for c in failed:
            print(f"  - {c['name']} {c['detail']}")
    report = {"schema": "selftest/v1", "workspace": str(base), "checks": checks, "ok": not failed}
    write_json(base / "selftest_report.json", report)
    if not keep and work_dir is None:
        # keep the report path printed; remove heavy workspace
        try:
            shutil.rmtree(base, ignore_errors=True)
        except Exception:
            pass
    return 0 if not failed else 1

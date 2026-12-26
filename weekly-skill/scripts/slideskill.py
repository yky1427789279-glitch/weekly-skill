#!/usr/bin/env python3
"""academic-slides skill CLI (`slideskill.py`).

Subcommands (see `slideskill.py --help`):
    doctor, inspect, prepare, outline, find-evidence, evidence, plan-template,
    validate-plan, auto-plan, build, export, finalize, all, diff, rollback,
    audit, status, selftest, check-package

Typical autonomous run (input at /input, work at /app/work, output at /app/output):
    python3 scripts/slideskill.py doctor
    python3 scripts/slideskill.py inspect
    python3 scripts/slideskill.py prepare
    python3 scripts/slideskill.py plan-template
    # author work/slide_plan.json (see references/SLIDE_PLAN_SCHEMA.md)
    python3 scripts/slideskill.py validate-plan
    python3 scripts/slideskill.py build
    python3 scripts/slideskill.py export
    python3 scripts/slideskill.py finalize
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from sslib import core, deck, evidence, finalize, intake, plan as planlib, render, versioning  # noqa: E402
from sslib.core import (  # noqa: E402
    DEFAULT_INPUT_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_WORK_DIR,
    dedupe_exceptions,
    exception,
    norm_text,
    now_iso,
    read_json,
    read_text,
    sha256_file,
    stdout_utf8,
    write_json,
    write_text,
)

SKILL_VERSION = core.SKILL_VERSION
ROLLBACK_HINT = "SLIDESKILL_ROLLBACK_HINT"
SKILL_ROOT = str(SKILL_DIR).replace("\\", "/")


# ---------------------------------------------------------------------------
# Paths / state helpers
# ---------------------------------------------------------------------------

def resolve_paths(args) -> tuple[Path, Path, Path]:
    input_dir = Path(getattr(args, "input", None) or os.environ.get("SLIDESKILL_INPUT") or DEFAULT_INPUT_DIR)
    work_dir = Path(getattr(args, "work", None) or os.environ.get("SLIDESKILL_WORK") or DEFAULT_WORK_DIR)
    output_dir = Path(getattr(args, "output", None) or os.environ.get("SLIDESKILL_OUTPUT") or DEFAULT_OUTPUT_DIR)
    return input_dir, work_dir, output_dir


def state_path(work_dir: Path) -> Path:
    return work_dir / "state.json"


def load_state(work_dir: Path) -> dict[str, Any]:
    state = read_json(state_path(work_dir), default=None)
    if not isinstance(state, dict):
        state = {}
    state.setdefault("schema", "academic-slides-state/v1")
    state.setdefault("skill", {"name": "weekly-skill", "version": SKILL_VERSION, "dir": SKILL_ROOT})
    state.setdefault("created_at", now_iso())
    state.setdefault("timeline", [])
    state.setdefault("exceptions", [])
    state.setdefault("events", [])
    return state


def save_state(work_dir: Path, state: dict[str, Any]) -> None:
    state["updated_at"] = now_iso()
    write_json(state_path(work_dir), state)


def add_exceptions(work_dir: Path, items: list[dict[str, Any]] | None) -> None:
    if not items:
        return
    state = load_state(work_dir)
    merged = dedupe_exceptions(list(state.get("exceptions", [])) + [i for i in items if isinstance(i, dict)])
    state["exceptions"] = merged
    save_state(work_dir, state)


def add_events(work_dir: Path, items: list[dict[str, Any]] | None) -> None:
    if not items:
        return
    state = load_state(work_dir)
    state["events"] = list(state.get("events", [])) + [i for i in items if isinstance(i, dict)]
    save_state(work_dir, state)


def timer(work_dir: Path, stage: str) -> core.Timer:
    return core.Timer(state_path(work_dir)).stage(stage)


def load_brief(work_dir: Path) -> dict[str, Any]:
    brief = read_json(work_dir / "case_brief.json")
    if not isinstance(brief, dict):
        raise SystemExit("case_brief.json not found in work dir. Run `slideskill.py inspect` first.")
    return brief


def load_plan(work_dir: Path, plan_arg: str | None = None) -> tuple[dict[str, Any], Path]:
    path = Path(plan_arg) if plan_arg else work_dir / "slide_plan.json"
    plan = read_json(path)
    if not isinstance(plan, dict):
        raise SystemExit(f"slide plan not found or not a JSON object: {path}\nRun `slideskill.py plan-template` or `auto-plan` first.")
    return plan, path


def fix_rollback_hints(work_dir: Path, output_dir: Path) -> None:
    """Replace the CLI placeholder with a runnable rollback command."""
    command_prefix = f"python3 {SKILL_ROOT}/scripts/slideskill.py"
    for path in [work_dir / "change_records.json", output_dir / "change_records.json"]:
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        changed = False
        for rnd in data.get("rounds", []):
            rc = rnd.get("rollback_command")
            if isinstance(rc, str) and ROLLBACK_HINT in rc:
                rnd["rollback_command"] = rc.replace(ROLLBACK_HINT, command_prefix)
                changed = True
            elif isinstance(rc, str) and rc.startswith("python3 <SKILL_DIR>"):
                rnd["rollback_command"] = rc.replace("python3 <SKILL_DIR>", command_prefix)
                changed = True
        if changed:
            write_json(path, data)


def print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------

def _font_inventory() -> list[str]:
    names: set[str] = set()
    roots = []
    system = platform.system()
    if system == "Windows":
        roots = [Path("C:/Windows/Fonts"), Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]
    elif system == "Darwin":
        roots = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    else:
        roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts", Path.home() / ".local/share/fonts"]
    for root in roots:
        if root.exists():
            for ext in ("*.ttf", "*.otf", "*.ttc"):
                for p in root.rglob(ext):
                    names.add(p.stem)
    fc = shutil.which("fc-list")
    if fc:
        run = core.run_cmd([fc, ":", "family"], timeout=20)
        for line in (run.get("stdout") or "").splitlines():
            for part in line.split(","):
                if part.strip():
                    names.add(part.strip())
    return sorted(names, key=str.casefold)


def cmd_doctor(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    work_dir.mkdir(parents=True, exist_ok=True)
    caps: dict[str, Any] = {}

    def mod(name: str, install_hint: str) -> dict[str, Any]:
        try:
            version = core.module_version(name)
            return {"available": version is not None, "version": version, "hint": install_hint}
        except Exception as exc:
            return {"available": False, "version": None, "error": str(exc), "hint": install_hint}

    caps["python_pptx"] = mod("pptx", "pip install python-pptx")
    caps["pymupdf"] = mod("pymupdf", "pip install pymupdf")
    if not caps["pymupdf"]["available"]:
        caps["pymupdf"] = mod("fitz", "pip install pymupdf")
    caps["pillow"] = mod("PIL", "pip install pillow")
    caps["python_docx"] = mod("docx", "pip install python-docx")
    caps["openpyxl"] = mod("openpyxl", "pip install openpyxl")
    caps["numpy"] = mod("numpy", "pip install numpy")

    soffice = core.find_soffice()
    caps["soffice"] = {"available": bool(soffice), "path": soffice, "hint": "install LibreOffice (office-renderer) or set OFFICE_BIN to the soffice binary"}
    office_renderer = core.which_any(["office-renderer", "office_renderer"])
    caps["office_renderer"] = {"available": bool(office_renderer), "path": office_renderer, "hint": "runtime office-renderer CLI (optional); if it can convert pptx to pdf, point OFFICE_BIN at it or at its soffice"}
    for tool, hint in [
        ("pdftoppm", "install poppler-utils"),
        ("pdftotext", "install poppler-utils"),
        ("pdffonts", "install poppler-utils"),
        ("node", "install Node.js (only needed for optional tooling)"),
    ]:
        path = core.which_any([tool])
        caps[tool] = {"available": bool(path), "path": path, "hint": hint}

    # auto-install python-pptx/pymupdf when missing and pip is available (best effort, short timeout)
    if not args.no_install and (not caps["python_pptx"]["available"] or not caps["pymupdf"]["available"]):
        missing = []
        if not caps["python_pptx"]["available"]:
            missing.append("python-pptx")
        if not caps["pymupdf"]["available"]:
            missing.append("pymupdf")
        if missing and shutil.which("pip") or shutil.which("pip3"):
            pip = shutil.which("pip") or shutil.which("pip3")
            run = core.run_cmd([pip, "install", "--quiet", "--disable-pip-version-check", *missing], timeout=120)
            caps["auto_install"] = {"attempted": missing, "ok": run.get("ok"), "stderr_tail": (run.get("stderr") or "")[-300:]}
            if run.get("ok"):
                caps["python_pptx"] = mod("pptx", "pip install python-pptx")
                caps["pymupdf"] = mod("pymupdf", "pip install pymupdf")
                if not caps["pymupdf"]["available"]:
                    caps["pymupdf"] = mod("fitz", "pip install pymupdf")
        else:
            caps["auto_install"] = {"attempted": missing, "ok": False, "note": "pip not found"}

    fonts = _font_inventory()
    cjk_fonts = [f for f in fonts if re.search(r"yahei|msyh|pingfang|source han|sourcehansans|noto sans cjk|noto sans sc|notosanscjk|notosanssc|simhei|simsun|deng|wenquanyi|wqy|hei|song", f, re.IGNORECASE)]
    caps["fonts"] = {"count": len(fonts), "cjk_candidates": cjk_fonts[:20]}

    report = {
        "schema": "academic-slides-doctor/v1",
        "generated_at": now_iso(),
        "skill": {"name": "weekly-skill", "version": SKILL_VERSION, "dir": SKILL_ROOT},
        "environment": {"platform": platform.platform(), "python": sys.version.split()[0], "executable": sys.executable},
        "capabilities": caps,
        "verdict": {
            "can_build_pptx": bool(caps["python_pptx"]["available"]),
            "can_extract_pdf": bool(caps["pymupdf"]["available"] or caps["pdftotext"]["available"]),
            "can_export_pdf": bool(caps["soffice"]["available"]),
            "can_render_previews": bool(caps["pymupdf"]["available"] or caps["pdftoppm"]["available"]),
        },
    }
    write_json(work_dir / "env_report.json", report)
    print(f"doctor: python {report['environment']['python']} | skill {SKILL_ROOT}")
    for key in ("python_pptx", "pymupdf", "pillow", "python_docx", "openpyxl", "soffice", "office_renderer", "pdftoppm", "pdftotext", "pdffonts", "node"):
        c = caps[key]
        mark = "OK  " if c["available"] else "MISS"
        extra = c.get("version") or c.get("path") or ""
        print(f"  [{mark}] {key:<12} {extra}" + ("" if c["available"] else f"  → {c['hint']}"))
    print(f"  [..] cjk fonts: {len(cjk_fonts)} candidate(s) e.g. {cjk_fonts[:6]}")
    v = report["verdict"]
    print(f"verdict: build={v['can_build_pptx']} extract={v['can_extract_pdf']} export={v['can_export_pdf']} preview={v['can_render_previews']}")
    if not v["can_export_pdf"]:
        print("WARNING: LibreOffice not found → `export` will record EXPORT_TOOL_MISSING and deliver a partial result (no PDF).")
        print("  Try: `which soffice libreoffice; ls /usr/lib/libreoffice/program /opt /snap/bin 2>/dev/null` then `export OFFICE_BIN=<soffice path>` and rerun export.")
    print(f"env report: {work_dir / 'env_report.json'}")
    return 0


# ---------------------------------------------------------------------------
# inspect / prepare / outline / evidence lookups
# ---------------------------------------------------------------------------

def cmd_inspect(args) -> int:
    input_dir, work_dir, _ = resolve_paths(args)
    work_dir.mkdir(parents=True, exist_ok=True)
    if not input_dir.exists():
        print(f"ERROR: input directory not found: {input_dir}")
        return 2
    overrides = {"mode": args.mode, "slides": args.slides, "template": args.template, "starting_deck": args.starting_deck}
    with timer(work_dir, "inspect"):
        brief = intake.build_brief(input_dir, work_dir, overrides)
    state = load_state(work_dir)
    state.update({"case_id": brief.get("case_id"), "mode": brief.get("mode"), "input_dir": str(input_dir), "work_dir": str(work_dir)})
    save_state(work_dir, state)
    add_exceptions(work_dir, brief.get("exceptions"))
    print(intake.human_brief(brief))
    print("")
    print("wrote: work/case_brief.json" + (", work/template_profile.json" if brief["template"].get("profile_path") else "") + (", work/starting_deck_profile.json" if brief["starting_deck"].get("exists") else ""))
    print("next: `slideskill.py prepare`")
    return 0


def cmd_prepare(args) -> int:
    input_dir, work_dir, _ = resolve_paths(args)
    brief_path = work_dir / "case_brief.json"
    if not brief_path.is_file():
        rc = cmd_inspect(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=getattr(args, "output", None), mode=None, slides=None, template=None, starting_deck=None))
        if rc != 0:
            return rc
    brief = load_brief(work_dir)
    with timer(work_dir, "prepare"):
        res = evidence.build_evidence_index(brief, work_dir)
    idx = res["index"]
    figs = res["figures"]
    add_exceptions(work_dir, idx.get("exceptions"))
    stats = idx.get("stats", {})
    state = load_state(work_dir)
    state["prepared_at"] = now_iso()
    state["prepare_stats"] = stats
    save_state(work_dir, state)
    print(f"prepare: indexed {stats.get('sources')} source(s), {stats.get('units')} evidence unit(s), {stats.get('numbers_distinct')} distinct numeric tokens")
    print(f"  figures: {stats.get('figures')} (+{stats.get('supplied_images')} supplied images) | pdf tables: {stats.get('pdf_tables')} | data tables: {stats.get('data_tables')}")
    if stats.get("sections"):
        print("  sections: " + " | ".join(stats["sections"][:12]))
    print(f"wrote: work/evidence_index.json, work/figure_index.json, work/outline.md")
    if stats.get("figures"):
        print("  figure ids: " + ", ".join(f"{f['id']}({f.get('label')})" for f in figs.get("figures", [])[:12]))
    if stats.get("data_tables"):
        print("  data table ids: " + ", ".join(t["id"] for t in figs.get("data_tables", [])[:12]))
    if idx.get("exceptions"):
        print(f"exceptions: {len(idx['exceptions'])} (see work/case_brief.json / result exceptions)")
        for e in idx["exceptions"][:6]:
            print(f"  - [{e.get('severity')}] {e.get('code')}: {e.get('message')}")
    print("next: read work/outline.md, run `plan-template`, then author work/slide_plan.json (`find-evidence` helps pick exact evidence ids)")
    output_dir = resolve_paths(args)[2]
    if not (output_dir / "result.json").is_file():
        _write_result_skeleton(output_dir, brief)
        print(f"result-first: preliminary result skeleton written to {output_dir / 'result.json'} (status=partial until finalize)")
    return 0


def cmd_outline(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    text = read_text(work_dir / "outline.md")
    if not text:
        print("outline.md not found. Run `slideskill.py prepare` first.")
        return 2
    print(text)
    return 0


def cmd_find_evidence(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    index = read_json(work_dir / "evidence_index.json")
    if not isinstance(index, dict):
        print("evidence_index.json not found. Run `slideskill.py prepare` first.")
        return 2
    if not args.query:
        print("provide --query \"...\"")
        return 2
    results = evidence.find_evidence(index, args.query, top=args.top, kind=args.kind, numbers_only=args.numbers_only)
    if args.json:
        print_json(results)
    else:
        print(evidence.format_find_results(results, args.query))
    return 0


def cmd_evidence(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    index = read_json(work_dir / "evidence_index.json")
    if not isinstance(index, dict):
        print("evidence_index.json not found. Run `slideskill.py prepare` first.")
        return 2
    units = evidence.index_units_by_id(index)
    ids: list[str] = []
    for value in args.ids or []:
        for part in str(value).split(","):
            if part.strip():
                ids.append(part.strip())
    if not ids:
        print("provide --ids E-...,E-...")
        return 2
    found = 0
    for eid in ids:
        unit = units.get(eid)
        if not unit:
            print(f"[{eid}] NOT FOUND")
            continue
        found += 1
        print(f"[{unit['id']}] {evidence.locator_string(unit)} | kind={unit.get('kind')} | page={unit.get('page')} | section={unit.get('section')}" + (f" | label={unit.get('label')}" if unit.get("label") else ""))
        print(f"  numbers: {', '.join(unit.get('numbers', [])[:20])}")
        print(f"  text: {unit.get('text', '')[:1200]}")
        print("")
    return 0 if found else 1


# ---------------------------------------------------------------------------
# plan commands
# ---------------------------------------------------------------------------

def cmd_plan_template(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    brief = load_brief(work_dir)
    index = read_json(work_dir / "evidence_index.json", default={}) or {}
    figs = read_json(work_dir / "figure_index.json", default={}) or {}
    template_profile = read_json(work_dir / "template_profile.json")
    skeleton = planlib.build_plan_template(brief, index, figs, template_profile)
    target = Path(args.out) if args.out else work_dir / "slide_plan.json"
    if target.exists() and not args.force:
        print(f"{target} already exists. Use --force to overwrite or --out another path.")
        return 1
    write_json(target, skeleton)
    print(f"wrote {target} ({len(skeleton['slides'])} slide slots, mode={skeleton['mode']}, requested_slide_count={skeleton['requested_slide_count']})")
    print("roles: " + " → ".join(f"{s['index']}:{s['role']}" for s in skeleton["slides"]))
    print("guide:")
    for g in skeleton.get("_guide", []):
        print("  - " + g)
    return 0


def _validate(plan: dict[str, Any], brief: dict[str, Any], work_dir: Path) -> dict[str, Any]:
    index = read_json(work_dir / "evidence_index.json", default={}) or {}
    figs = read_json(work_dir / "figure_index.json", default={}) or {}
    template_profile = read_json(work_dir / "template_profile.json")
    starting_profile = read_json(work_dir / "starting_deck_struct_profile.json")
    report = planlib.validate_plan(plan, index, figs, brief, template_profile, starting_profile)
    write_json(work_dir / "plan_validation.json", report)
    return report


def cmd_validate_plan(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    brief = load_brief(work_dir)
    plan, path = load_plan(work_dir, args.plan)
    with timer(work_dir, "validate-plan"):
        report = _validate(plan, brief, work_dir)
    print(planlib.format_validation(report))
    print(f"plan: {path}")
    print(f"report: {work_dir / 'plan_validation.json'}")
    if report["errors"]:
        print("Fix the ERROR items above and rerun validate-plan.")
        return 1
    if args.strict and report["warnings"]:
        print("--strict: warnings treated as failure.")
        return 1
    print("OK: plan is valid. Next: `slideskill.py build`")
    return 0


def cmd_auto_plan(args) -> int:
    _, work_dir, _ = resolve_paths(args)
    brief = load_brief(work_dir)
    index = read_json(work_dir / "evidence_index.json", default={}) or {}
    figs = read_json(work_dir / "figure_index.json", default={}) or {}
    template_profile = read_json(work_dir / "template_profile.json")
    starting_profile = read_json(work_dir / "starting_deck_struct_profile.json")
    with timer(work_dir, "auto-plan"):
        plan = planlib.auto_plan(brief, index, figs, template_profile, starting_profile)
        plan = planlib.normalise_plan(plan, brief)
        report = _validate(plan, brief, work_dir)
    target = Path(args.out) if args.out else work_dir / "slide_plan.json"
    if target.exists() and not args.force:
        print(f"{target} already exists. Use --force to overwrite or --out another path.")
        return 1
    write_json(target, plan)
    print(f"auto-plan: wrote {target} ({len(plan.get('slides', []))} slides) — extractive baseline, refine wording for better quality.")
    print(planlib.format_validation(report))
    if report["errors"]:
        print("auto-plan produced validation errors; inspect and edit work/slide_plan.json, then rerun validate-plan.")
        return 1
    print("next: `slideskill.py build`")
    return 0


# ---------------------------------------------------------------------------
# build / export / finalize / all
# ---------------------------------------------------------------------------

def _run_build(args, brief: dict[str, Any], plan: dict[str, Any], work_dir: Path, output_dir: Path, label: str, reason: str) -> dict[str, Any]:
    index = read_json(work_dir / "evidence_index.json", default={}) or {}
    figs = read_json(work_dir / "figure_index.json", default={}) or {}
    template_profile = read_json(work_dir / "template_profile.json")
    starting_profile = read_json(work_dir / "starting_deck_struct_profile.json")
    if not index:
        print("WARNING: evidence_index.json is empty/missing; run `prepare` first for evidence checks.")
    with timer(work_dir, "build"):
        result = deck.build_deck(plan, brief, index, figs, work_dir, output_dir, label=label, reason=reason)
        # attach baseline path for diff
        if result.get("mode") in {"edit", "adapt"}:
            result["baseline_path"] = (brief.get("starting_deck") or {}).get("path")
        else:
            result["baseline_path"] = result.get("build_template_path") or (brief.get("template") or {}).get("path")
        record = versioning.record_build(output_dir, work_dir, result, plan, brief, label=label, reason=reason)
    if isinstance(result.get("effective_plan"), dict):
        write_json(work_dir / "plan_built.json", result["effective_plan"])
    add_exceptions(work_dir, result.get("exceptions"))
    add_events(work_dir, result.get("events"))
    state = load_state(work_dir)
    state["current_version"] = record["version"]
    state["last_build"] = {"version": record["version"], "pptx": result["pptx_path"], "slide_count": result["slide_count"], "built_at": result["built_at"], "mode": result.get("mode")}
    state["plan_path"] = str(work_dir / "slide_plan.json")
    save_state(work_dir, state)
    fix_rollback_hints(work_dir, output_dir)
    return result | {"version_record": record}


def cmd_build(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    brief = load_brief(work_dir)
    plan, plan_path = load_plan(work_dir, args.plan)
    with timer(work_dir, "validate-before-build"):
        report = _validate(plan, brief, work_dir)
    if report["errors"] and not args.ignore_validation:
        print("Refusing to build: plan has validation errors. Run `validate-plan` and fix:")
        print(planlib.format_validation(report))
        return 1
    write_json(work_dir / "slide_plan.json", plan)
    built = _run_build(args, brief, planlib.normalise_plan(plan, brief), work_dir, output_dir, label=args.label or "initial", reason=args.reason or "")
    rec = built["version_record"]
    diff = rec["diff"]["summary"]
    print(f"build: {built['pptx_path']} — version {rec['version']} ({built['slide_count']} slides, mode={built.get('mode')})")
    print(f"  diff vs {rec['item'].get('baseline')}: {diff}")
    autofit = [e for ev in built.get("slide_events", []) for e in ev.get("autofit", []) if e.get("shrunk")]
    if autofit:
        print(f"  autoshrink events: {len(autofit)} (recorded in exceptions; bullets were shrunk to fit)")
    if built.get("exceptions"):
        print(f"  exceptions: {len(built['exceptions'])}")
        for e in built["exceptions"][:6]:
            print(f"    - [{e.get('severity')}] {e.get('code')}: {e.get('message')}")
    print(f"  change record round: {rec['change_record']['round']} | snapshot: {rec['item']['pptx_rel']} | diff: versions/{rec['diff'].get('schema') and Path(rec['item']['diff_file']).name}")
    print("next: `slideskill.py export`")
    return 0


def cmd_export(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    pptx = output_dir / "presentation.pptx"
    if not pptx.is_file():
        print(f"ERROR: {pptx} not found. Run `slideskill.py build` first.")
        return 2
    with timer(work_dir, "export"):
        pdf_source = getattr(args, "pdf_source", None)
        report = render.export_and_render(pptx, output_dir, work_dir, pdf_source=pdf_source)
    add_exceptions(work_dir, report.get("exceptions"))
    export = report.get("export", {})
    if export.get("ok"):
        pdf = report.get("pdf", {})
        prev = report.get("previews", {})
        print(f"export: {export['pdf_path']} (engine={export.get('engine')}, {export.get('bytes')} bytes)")
        print(f"  pages: {pdf.get('page_count')} | fonts: {len(pdf.get('fonts') or [])} | previews: {prev.get('count')} png (renderer={prev.get('renderer')}) montage={bool(prev.get('montage'))}")
        print(f"  render report: {work_dir / 'render_report.json'}")
    else:
        print("export FAILED:")
        for e in export.get("exceptions", []):
            print(f"  - [{e.get('severity')}] {e.get('code')}: {e.get('message')}")
        print("  (recorded as exceptions; finalize will mark the result partial)")
    print("next: `slideskill.py finalize`")
    return 0 if export.get("ok") else 1


def _write_result_skeleton(output_dir: Path, brief: dict[str, Any]) -> dict[str, Any]:
    """Result-first: a contract-shaped result.json written by `prepare` before any build.

    Keeping the file present from the start means an interrupted run still leaves an honest
    partial result; `finalize` replaces it with the full report."""
    fields: list[str] = []
    for f in list(brief.get("output_contract") or []) + core.OUTPUT_CONTRACT_FIELDS:
        if str(f).strip() and str(f) not in fields:
            fields.append(str(f))
    output_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {f: None for f in fields}
    result.update(
        {
            "schema": "academic-slides-result/v1",
            "case_id": brief.get("case_id"),
            "status": "partial",
            "status_reason": "result skeleton written by prepare; build/export/finalize have not run yet",
            "generated_at": now_iso(),
            "editable_source": {"path": str(output_dir / "presentation.pptx"), "exists": False, "sha256": None},
            "export_artifact": {"exists": False, "path": None},
            "content_map": [],
            "slides": [],
            "compliance_checks": {"schema": "compliance/v1", "generated_at": now_iso(), "overall": "pending", "summary": {"pass": 0, "warn": 0, "fail": 0, "skipped": 0}, "checks": []},
            "exceptions": [exception("RESULT_SKELETON", "No deck has been built yet; this is the result-first skeleton from prepare.", severity="info", effect="Deliverable fields are null until finalize runs.", mitigation="Run build/export/finalize (or `all`) to replace this file.", where="slideskill._write_result_skeleton")],
            "provenance": {"skill": {"name": "weekly-skill", "version": core.SKILL_VERSION, "dir": str(Path(__file__).resolve().parent.parent)}, "generated_by": "slideskill.py prepare (result-first skeleton)"},
        }
    )
    write_json(output_dir / "result.json", result)
    return result


def _write_fallback_result(output_dir: Path, brief: dict[str, Any], status: str, reason: str) -> dict[str, Any]:
    """Contract-shaped result.json written when finalize itself fails or has not run."""
    fields: list[str] = []
    for f in list(brief.get("output_contract") or []) + core.OUTPUT_CONTRACT_FIELDS:
        if str(f).strip() and str(f) not in fields:
            fields.append(str(f))
    pptx = output_dir / "presentation.pptx"
    pdf = output_dir / "presentation.pdf"
    output_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {f: None for f in fields}
    result.update(
        {
            "case_id": brief.get("case_id"),
            "status": status,
            "status_reason": reason,
            "generated_at": now_iso(),
            "editable_source": {"path": str(pptx), "exists": pptx.is_file(), "sha256": sha256_file(pptx) if pptx.is_file() else None},
            "export_artifact": {"exists": pdf.is_file(), "path": str(pdf) if pdf.is_file() else None},
            "content_map": [],
            "compliance_checks": {"schema": "compliance/v1", "generated_at": now_iso(), "overall": "fail", "summary": {"pass": 0, "warn": 0, "fail": 1, "skipped": 0}, "checks": []},
            "exceptions": [exception("FINALIZE_FALLBACK", reason, severity="error", effect="Full compliance report unavailable; result.json is a minimal fallback.", mitigation="Inspect the error, fix it and rerun finalize.", where="slideskill._write_fallback_result")],
        }
    )
    write_json(output_dir / "result.json", result)
    return result


def cmd_finalize(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    brief = load_brief(work_dir)
    plan, _ = load_plan(work_dir, args.plan)
    # adapt mode may rebuild on a distinct target template (or on the starting deck):
    # the built plan carries role/claim/figure/text seeded from the starting deck, so
    # finalize's content_map should use it rather than the sparse authored plan.
    if str(plan.get("mode") or brief.get("mode")) == "adapt":
        _built = read_json(work_dir / "plan_built.json")
        if isinstance(_built, dict) and _built.get("slides"):
            plan = _built
    plan = planlib.normalise_plan(plan, brief)
    # The authored work/slide_plan.json stays untouched (its sparse `_provided` intent
    # must survive for later revisions and rollback); resolved defaults go to a side file.
    write_json(work_dir / "plan_resolved.json", plan)
    fix_rollback_hints(work_dir, output_dir)
    validation = read_json(work_dir / "plan_validation.json")
    render_report = read_json(work_dir / "render_report.json")
    with timer(work_dir, "finalize"):
        try:
            result = finalize.run_finalize(brief, plan, work_dir, output_dir, validation_report=validation, render_report=render_report)
        except Exception as exc:  # a readable PPTX must still produce an honest result.json
            print(f"ERROR: finalize crashed: {type(exc).__name__}: {exc}")
            result = _write_fallback_result(output_dir, brief, "partial", f"finalize crashed: {type(exc).__name__}: {exc}")
    state = load_state(work_dir)
    state["result_status"] = result.get("status")
    state["result_generated_at"] = result.get("generated_at")
    save_state(work_dir, state)
    fix_rollback_hints(work_dir, output_dir)
    comp = result.get("compliance_checks", {})
    print(f"finalize: status={result.get('status')} — {result.get('status_reason')}")
    print(f"  compliance: {comp.get('overall')} {comp.get('summary')}")
    for c in comp.get("checks", []):
        if c.get("status") in {"fail", "warn"}:
            print(f"    {c['status'].upper():4} [{c.get('id')}] {c.get('detail', '')[:160]}")
    print(f"  deliverables: {len(result.get('deliverables', []))} files in {output_dir}")
    print(f"  result: {output_dir / 'result.json'}")
    print(f"  preview montage: {output_dir / 'preview' / 'montage.png'}")
    return 0 if result.get("status") in {"ok", "partial"} else 1


def cmd_all(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    if not (work_dir / "case_brief.json").is_file() or not (work_dir / "evidence_index.json").is_file():
        rc = cmd_inspect(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir), mode=getattr(args, "mode", None), slides=None, template=None, starting_deck=None))
        if rc != 0:
            return rc
        rc = cmd_prepare(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir), no_install=True))
        if rc != 0:
            return rc
    plan_path = Path(args.plan) if args.plan else work_dir / "slide_plan.json"
    if not plan_path.is_file():
        if args.auto:
            rc = cmd_auto_plan(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir), out=str(plan_path), force=True, no_install=True))
            if rc != 0:
                return rc
        else:
            print("No slide plan found. Run `plan-template` + author it, or pass `--auto` for an extractive baseline.")
            return 2
    brief = load_brief(work_dir)
    plan, _ = load_plan(work_dir, str(plan_path))
    report = _validate(plan, brief, work_dir)
    if report["errors"]:
        print("Plan validation errors — fix with `validate-plan`:")
        print(planlib.format_validation(report))
        return 1
    # the authored plan file is not rewritten with resolved defaults
    t0 = time.time()
    budget = float(os.environ.get("SLIDESKILL_BUDGET_SECONDS") or 900)
    built = _run_build(args, brief, planlib.normalise_plan(plan, brief), work_dir, output_dir, label=getattr(args, "label", None) or "initial", reason=getattr(args, "reason", None) or "")
    print(f"build: version {built['version_record']['version']} ({built['slide_count']} slides)")
    # checkpoint: a contract-shaped result exists even if export/finalize never finish
    _write_fallback_result(output_dir, brief, "partial", "preliminary result after build; export/finalize have not completed yet")
    if budget and (time.time() - t0) > max(60.0, budget - 90.0):
        print(f"budget guard: {time.time() - t0:.0f}s elapsed of {budget:.0f}s — skipping export; finalize will record the missing PDF")
        rc_exp = 1
    else:
        rc_exp = cmd_export(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir)))
    rc_fin = cmd_finalize(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir), plan=None))
    return 0 if rc_fin == 0 else rc_fin


# ---------------------------------------------------------------------------
# diff / rollback / audit / status / selftest / check-package
# ---------------------------------------------------------------------------

def cmd_diff(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    versions = versioning.load_versions(work_dir)
    items = {it.get("version"): it for it in versions.get("items", [])}
    old_path = new_path = None
    if args.old and args.new:
        old_path, new_path = Path(args.old), Path(args.new)
    else:
        v_from = args.from_version or (versions.get("items", [{}])[-2].get("version") if len(versions.get("items", [])) >= 2 else None)
        v_to = args.to_version or versions.get("current")
        if not v_from or not v_to or v_from not in items or v_to not in items:
            print(f"cannot resolve versions (from={v_from}, to={v_to}); available: {list(items)}. Use --old/--new or build two versions first.")
            return 2
        old_path = output_dir / items[v_from].get("pptx_rel", "")
        new_path = output_dir / items[v_to].get("pptx_rel", "")
    if not old_path.is_file() or not new_path.is_file():
        print(f"missing deck file: old={old_path} new={new_path}")
        return 2
    diff = versioning.diff_decks(old_path, new_path)
    if args.out:
        write_json(args.out, diff)
    if args.json:
        print_json(diff)
    else:
        print(f"diff: {diff['summary']}")
        for e in diff["slides"]:
            if e["status"] == "unchanged":
                continue
            line = f"  slide {e.get('slide_after')} (was {e.get('slide_before')}): {e['status']}"
            d = e.get("details") or {}
            bits = []
            if d.get("text_changes"):
                bits.append(f"{len(d['text_changes'])} text change(s)")
                for tc in d["text_changes"][:3]:
                    bits.append(f"“{norm_text(tc.get('before'))[:40]}” → “{norm_text(tc.get('after'))[:40]}”")
            if d.get("shapes_added"):
                bits.append("added: " + ", ".join(d["shapes_added"][:5]))
            if d.get("shapes_removed"):
                bits.append("removed: " + ", ".join(d["shapes_removed"][:5]))
            if d.get("image_changed"):
                bits.append("image changed")
            if d.get("notes_changed"):
                bits.append("notes changed")
            if bits:
                line += " | " + "; ".join(bits)
            print(line)
        if args.out:
            print(f"written: {args.out}")
    return 0


def cmd_rollback(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    try:
        res = versioning.rollback(output_dir, work_dir, args.version, reason=args.reason or "")
    except Exception as exc:
        print(f"rollback failed: {exc}")
        return 2
    fix_rollback_hints(work_dir, output_dir)
    state = load_state(work_dir)
    state["current_version"] = res["restored"]
    save_state(work_dir, state)
    print(f"rollback: presentation.pptx restored from {res['from']} → {res['restored']}")
    print("  plan snapshot restored to work/slide_plan.json (if available)")
    if args.re_export:
        rc1 = cmd_export(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir)))
        rc2 = cmd_finalize(argparse.Namespace(input=str(input_dir), work=str(work_dir), output=str(output_dir), plan=None))
        return rc2
    print("next: `slideskill.py export` then `slideskill.py finalize` (or rerun rollback with --re-export)")
    return 0


def cmd_audit(args) -> int:
    """Deterministic deck audit for A/B comparison (with / without skill)."""
    pptx = Path(args.pptx)
    if not pptx.is_file():
        print(f"pptx not found: {pptx}")
        return 2
    deck_info = finalize.inspect_final_deck(pptx)
    report: dict[str, Any] = {
        "schema": "deck-audit/v1",
        "generated_at": now_iso(),
        "pptx": str(pptx),
        "sha256": sha256_file(pptx),
        "slides": deck_info.get("slide_count"),
        "checks": {},
    }
    # notes coverage
    notes_ok = sum(1 for s in deck_info.get("slides", []) if s.get("notes_len", 0) >= 10)
    report["checks"]["notes_coverage"] = {"value": round(notes_ok / max(1, deck_info.get("slide_count", 1)), 3), "detail": f"{notes_ok}/{deck_info.get('slide_count')} slides with notes"}
    # claim-band / body / notes density heuristics
    bullets_total = 0
    max_bullets = 0
    claim_slides = 0
    for s in deck_info.get("slides", []):
        b = [t for t in s.get("texts", []) if "table_cell" not in t and t.get("shape", "").startswith("BODY_")]
        bullets_total += len(b)
        max_bullets = max(max_bullets, len(b))
        if any(t.get("shape", "").startswith("CLAIM_") for t in s.get("texts", [])):
            claim_slides += 1
    report["checks"]["bullets"] = {"total": bullets_total, "max_per_slide": max_bullets, "claim_band_slides": claim_slides, "note": "counts text paragraphs inside BODY_* shapes; claim_band_slides = slides with a visible CLAIM_* takeaway band"}
    # numbers
    all_text = " ".join(s.get("plain_text", "") for s in deck_info.get("slides", []))
    nums = core.extract_numbers(all_text)
    report["checks"]["numbers"] = {"count": len(nums), "distinct": len({n["norm"] for n in nums})}
    # static QA
    try:
        from sslib import static_qa
        sq = static_qa.inspect_pptx(pptx, profile="group-meeting")
        report["checks"]["static_qa"] = {"status": sq.get("status"), "summary": sq.get("summary"), "issues": sq.get("issues", [])[:30]}
    except Exception as exc:
        report["checks"]["static_qa"] = {"status": "skipped", "error": str(exc)}
    # template fingerprint match
    if args.template and Path(args.template).is_file():
        ref = intake.profile_template(args.template)
        out = intake.profile_template(pptx)
        report["checks"]["template_inheritance"] = {
            "fingerprint_equal": ref.get("fingerprint") == out.get("fingerprint"),
            "size_equal": (ref.get("slide_width_emu"), ref.get("slide_height_emu")) == (out.get("slide_width_emu"), out.get("slide_height_emu")),
            "theme_equal": (ref.get("theme") or {}).get("sha256") == (out.get("theme") or {}).get("sha256"),
            "layouts_equal": [l["name"] for l in ref.get("layouts", [])] == [l["name"] for l in out.get("layouts", [])],
        }
    # plan-based evidence/numeric audit (if plan given)
    if args.plan and Path(args.plan).is_file():
        plan_data = read_json(args.plan)
        if isinstance(plan_data, dict):
            ev_idx_path = Path(args.evidence_index) if args.evidence_index else Path("evidence_index.json")
            ev_idx = read_json(ev_idx_path, default=None)
            if ev_idx is None and args.work:
                ev_idx = read_json(Path(args.work) / "evidence_index.json", default={})
            if isinstance(ev_idx, dict):
                from sslib import plan as planlib_mod
                fig_idx: dict[str, Any] = {"figures": [], "tables": [], "data_tables": []}
                if args.work:
                    loaded_fig = read_json(Path(args.work) / "figure_index.json", default=None)
                    if isinstance(loaded_fig, dict):
                        fig_idx = {
                            "figures": loaded_fig.get("figures", []),
                            "tables": loaded_fig.get("tables", []),
                            "data_tables": loaded_fig.get("data_tables", []),
                        }
                v = planlib_mod.validate_plan(plan_data, ev_idx, fig_idx, {"case_id": plan_data.get("case_id"), "mode": plan_data.get("mode", "build")})
                report["checks"]["plan_validation"] = {"ok": v.get("ok"), "errors": len(v.get("errors", [])), "warnings": len(v.get("warnings", [])), "numeric": {k: v.get("stats", {}).get("numeric", {}).get(k) for k in ("checked", "matched", "unmatched", "match_rate")}}
    # pdf fidelity (if pdf given)
    if args.pdf and Path(args.pdf).is_file():
        from sslib import render as render_mod
        info = render_mod.inspect_pdf(args.pdf)
        report["checks"]["pdf"] = {"page_count": info.get("page_count"), "slides": deck_info.get("slide_count"), "fonts": info.get("fonts")}
    write_report = Path(args.report) if args.report else None
    if write_report:
        write_json(write_report, report)
    print(f"audit: {pptx.name} — {deck_info.get('slide_count')} slides, sha256={report['sha256'][:12]}…")
    print(f"  notes coverage: {report['checks']['notes_coverage']['value']:.0%} ({report['checks']['notes_coverage']['detail']})")
    print(f"  bullets total={bullets_total} max/slide={max_bullets} | numeric tokens={len(nums)}")
    sq = report["checks"].get("static_qa", {})
    print(f"  static QA: {sq.get('status')} {sq.get('summary')}")
    if "template_inheritance" in report["checks"]:
        ti = report["checks"]["template_inheritance"]
        print(f"  template inheritance: {ti}")
    if "plan_validation" in report["checks"]:
        pv = report["checks"]["plan_validation"]
        print(f"  plan validation: ok={pv['ok']} errors={pv['errors']} warnings={pv['warnings']} numeric={pv['numeric']}")
    if write_report:
        print(f"  report: {write_report}")
    return 0


def cmd_status(args) -> int:
    input_dir, work_dir, output_dir = resolve_paths(args)
    state = load_state(work_dir)
    brief = read_json(work_dir / "case_brief.json")
    plan_data = read_json(work_dir / "slide_plan.json")
    validation = read_json(work_dir / "plan_validation.json")
    versions = versioning.load_versions(work_dir)
    result = read_json(output_dir / "result.json")
    print(f"paths: input={input_dir} work={work_dir} output={output_dir}")
    print(f"brief: {'yes' if brief else 'no'} | case_id={(brief or {}).get('case_id')} mode={(brief or {}).get('mode')} requested_slides={(brief or {}).get('requested_slide_count')}")
    print(f"evidence: {'yes' if (work_dir / 'evidence_index.json').is_file() else 'no'} | outline: {'yes' if (work_dir / 'outline.md').is_file() else 'no'}")
    print(f"plan: {'yes' if plan_data else 'no'} | validation: {'ok' if validation and validation.get('ok') else ('errors' if validation else 'n/a')}")
    print(f"versions: {[v.get('version') for v in versions.get('items', [])]} current={versions.get('current')}")
    print(f"output: pptx={'yes' if (output_dir / 'presentation.pptx').is_file() else 'no'} pdf={'yes' if (output_dir / 'presentation.pdf').is_file() else 'no'} previews={len(list((output_dir / 'preview').glob('slide-*.png'))) if (output_dir / 'preview').is_dir() else 0}")
    if isinstance(result, dict):
        print(f"result: status={result.get('status')} compliance={result.get('compliance_checks', {}).get('summary')}")
    else:
        print("result: not finalized yet")
    if state.get("exceptions"):
        print(f"exceptions: {len(state['exceptions'])} (codes: {', '.join(sorted({e.get('code','') for e in state['exceptions']}))[:200]})")
    return 0


def cmd_selftest(args) -> int:
    from sslib import selftest as selftest_mod
    work = Path(args.work) if args.work else None
    return selftest_mod.run_selftest(work_dir=work, keep=args.keep, verbose=args.verbose)


def cmd_check_package(args) -> int:
    root = Path(args.dir) if args.dir else SKILL_DIR
    issues: list[str] = []
    files = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]
    rel_files = sorted(p.relative_to(root).as_posix() for p in files)
    total = 0
    for p in files:
        size = p.stat().st_size
        total += size
        if p.is_symlink():
            issues.append(f"symlink not allowed: {p}")
        if size > 500 * 1024:
            issues.append(f"file exceeds 500KB: {p.relative_to(root)} ({size} B)")
        try:
            p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            issues.append(f"non-UTF-8/binary file: {p.relative_to(root)}")
        suffix = p.suffix.lower()
        if suffix in {".pptx", ".pdf", ".docx", ".xlsx", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".tgz"}:
            issues.append(f"binary/office file not allowed in submission: {p.relative_to(root)}")
    if len(files) > 50:
        issues.append(f"too many files: {len(files)} > 50")
    if total > 2 * 1024 * 1024:
        issues.append(f"total size exceeds 2MB: {total} B")
    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        issues.append("SKILL.md missing at package root")
    else:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        issues.extend(core.skill_frontmatter_issues(text, max_description=500))
    subm = root / "SUBMISSION.md"
    if not subm.is_file():
        issues.append("SUBMISSION.md missing (required by task statement)")
    else:
        stext = subm.read_text(encoding="utf-8", errors="replace")
        for section in ("好任务", "好作品", "好效果"):
            if section not in stext:
                issues.append(f"SUBMISSION.md missing section: {section}")
        if re.search(r"(api[_-]?key|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}", stext, re.IGNORECASE):
            issues.append("SUBMISSION.md may contain a credential/token literal")
    print(f"package check: {root}")
    print(f"  files: {len(files)} / 50 | total: {total} B / {2 * 1024 * 1024} B")
    if issues:
        print(f"  FAILED ({len(issues)} issue(s)):")
        for i in issues:
            print(f"    - {i}")
        return 1
    print("  PASSED: text-only, size/file limits, SKILL.md frontmatter, SUBMISSION.md sections OK")
    return 0


# ---------------------------------------------------------------------------
# argparse wiring
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--input", default=None, help=f"input dir (default {DEFAULT_INPUT_DIR}; env SLIDESKILL_INPUT)")
    common.add_argument("--work", default=None, help=f"work dir (default {DEFAULT_WORK_DIR}; env SLIDESKILL_WORK)")
    common.add_argument("--output", default=None, help=f"output dir (default {DEFAULT_OUTPUT_DIR}; env SLIDESKILL_OUTPUT)")

    parser = argparse.ArgumentParser(
        prog="slideskill.py",
        description="Academic slides skill: evidence-bound, template-inheriting, versioned generation and editing of academic PPT decks.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Typical run:\n"
            "  doctor → inspect → prepare → plan-template → (author work/slide_plan.json) → validate-plan → build → export → finalize\n"
            "Edit/adapt: same flow; plan slides carry edit.source_slide (see references/SLIDE_PLAN_SCHEMA.md).\n"
            "Revise: edit plan → validate-plan → build (new version, page-level diff) → export → finalize; rollback with `rollback --version vN`.\n"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", parents=[common], help="probe python-pptx, PyMuPDF, LibreOffice, poppler, fonts")
    p.add_argument("--no-install", action="store_true", help="do not auto-install missing python packages")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("inspect", parents=[common], help="read /input files and workorder; write work/case_brief.json")
    p.add_argument("--mode", choices=["build", "edit", "adapt"], default=None)
    p.add_argument("--slides", type=int, default=None)
    p.add_argument("--template", default=None)
    p.add_argument("--starting-deck", dest="starting_deck", default=None)
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("prepare", parents=[common], help="extract evidence index, figures, tables, outline")
    p.add_argument("--no-install", action="store_true")
    p.set_defaults(func=cmd_prepare)

    p = sub.add_parser("outline", parents=[common], help="print work/outline.md")
    p.set_defaults(func=cmd_outline)

    p = sub.add_parser("find-evidence", parents=[common], help="search evidence units by keywords/numbers")
    p.add_argument("--query", "-q", required=True)
    p.add_argument("--top", type=int, default=6)
    p.add_argument("--kind", default=None, help="filter by kind (paragraph, caption, heading, table_row, ...)")
    p.add_argument("--numbers-only", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_find_evidence)

    p = sub.add_parser("evidence", parents=[common], help="print full evidence unit text by id")
    p.add_argument("--ids", nargs="+", required=True, help="comma-separated evidence ids")
    p.set_defaults(func=cmd_evidence)

    p = sub.add_parser("plan-template", parents=[common], help="write work/slide_plan.json skeleton")
    p.add_argument("--out", default=None)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_plan_template)

    p = sub.add_parser("validate-plan", parents=[common], help="validate plan: structure, evidence ids, numeric audit, edit scope")
    p.add_argument("--plan", default=None)
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_validate_plan)

    p = sub.add_parser("auto-plan", parents=[common], help="deterministic extractive baseline plan")
    p.add_argument("--out", default=None)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_auto_plan)

    p = sub.add_parser("build", parents=[common], help="build/edit presentation.pptx from plan; snapshot version + diff + change record")
    p.add_argument("--plan", default=None)
    p.add_argument("--label", default=None)
    p.add_argument("--reason", default="")
    p.add_argument("--ignore-validation", action="store_true")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("export", parents=[common], help="export PDF via LibreOffice, render PNG previews, inspect PDF")
    p.add_argument("--pdf-source", default=None, help="adopt an externally rendered PDF (e.g. from an office-renderer tool) instead of calling LibreOffice")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("finalize", parents=[common], help="run compliance checks and assemble result.json + records")
    p.add_argument("--plan", default=None)
    p.set_defaults(func=cmd_finalize)

    p = sub.add_parser("all", parents=[common], help="validate → build → export → finalize")
    p.add_argument("--plan", default=None)
    p.add_argument("--auto", action="store_true", help="use auto-plan if no plan exists")
    p.add_argument("--label", default=None)
    p.add_argument("--reason", default="")
    p.add_argument("--mode", choices=["build", "edit", "adapt"], default=None)
    p.set_defaults(func=cmd_all)

    p = sub.add_parser("diff", parents=[common], help="page-level diff between deck versions or two pptx files")
    p.add_argument("--from", dest="from_version", default=None)
    p.add_argument("--to", dest="to_version", default=None)
    p.add_argument("--old", default=None)
    p.add_argument("--new", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("rollback", parents=[common], help="restore a previous version snapshot (and its plan)")
    p.add_argument("--version", required=True)
    p.add_argument("--reason", default="")
    p.add_argument("--re-export", action="store_true")
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("audit", parents=[common], help="deterministic audit metrics for any deck (A/B comparison)")
    p.add_argument("--pptx", required=True)
    p.add_argument("--plan", default=None)
    p.add_argument("--template", default=None)
    p.add_argument("--pdf", default=None)
    p.add_argument("--evidence-index", dest="evidence_index", default=None)
    p.add_argument("--report", default=None)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("status", parents=[common], help="show pipeline state")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("selftest", parents=[common], help="synthetic end-to-end test (build + edit + diff/rollback)")
    p.add_argument("--keep", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser("check-package", parents=[common], help="lint this skill package against submission limits")
    p.add_argument("--dir", default=None)
    p.set_defaults(func=cmd_check_package)
    return parser


def main(argv: list[str] | None = None) -> int:
    stdout_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except SystemExit as exc:
        return int(exc.code or 0)
    except KeyboardInterrupt:
        print("interrupted")
        return 130
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        if os.environ.get("SLIDESKILL_DEBUG"):
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

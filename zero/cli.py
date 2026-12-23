"""Command-line interface for zero."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

from .bundles import create_mentor_bundle, create_route_bundle, create_route_bundle
from .generation import create_note
from .mastery import (
    apply_mastery,
    format_mastery_apply,
    format_mastery_preview,
    format_mastery_report,
    preview_mastery,
    validate_mastery_file,
)
from .maps import (
    DEFAULT_ROOT,
    audit_repository,
    format_audit,
    format_subject_show,
    next_artifact_id,
)
from .session import (
    apply_session,
    format_session_apply,
    format_session_preview,
    format_session_report,
    preview_session,
    validate_session_file,
)
from .plan import build_plan, format_plan
from .workflows import (
    apply_record_draft,
    build_start,
    format_record_apply,
    format_record_preview,
    format_start,
    preview_existing_record,
    preview_new_record,
)
from .messages import RECORD_PASTE_HINT, RECORD_WRITE_NEEDS_DRAFT
from .route import (
    create_default_route_map,
    format_route_audit,
    format_route_show,
    format_route_tracker,
    validate_route_map,
)
from .route import (
    create_default_route_map,
    format_route_audit,
    format_route_show,
    format_route_tracker,
    validate_route_map,
)
from .recall_io import (
    apply_recall,
    collect_recall_queue,
    format_recall_apply,
    format_recall_preview,
    format_recall_queue,
    preview_recall,
)
from .verification import (
    format_verification,
    require_examples_from_map,
    verify_note,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="zero")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("audit")
    show = subparsers.add_parser("show")
    show.add_argument("subject")
    next_id = subparsers.add_parser("next-id")
    next_id.add_argument("subject")
    next_id.add_argument("artifact_type")
    next_id.add_argument("--slug")
    new_note = subparsers.add_parser("new-note")
    new_note.add_argument("subject")
    new_note.add_argument("slug")
    new_note.add_argument("--level", required=True)
    new_note.add_argument("--output-dir", type=Path)
    verify = subparsers.add_parser("verify-note")
    verify.add_argument("path", type=Path)
    recall = subparsers.add_parser("recall")
    recall.add_argument("--budget-min", type=int, required=True)
    recall.add_argument("--date")
    recall.add_argument("--subject")
    preview_recall_parser = subparsers.add_parser("preview-recall")
    preview_recall_parser.add_argument("path", type=Path)
    apply_recall_parser = subparsers.add_parser("apply-recall")
    apply_recall_parser.add_argument("path", type=Path)
    apply_recall_parser.add_argument("--write", action="store_true")
    validate_session = subparsers.add_parser("validate-session")
    validate_session.add_argument("path", type=Path)
    preview = subparsers.add_parser("preview-session")
    preview.add_argument("path", type=Path)
    apply = subparsers.add_parser("apply-session")
    apply.add_argument("path", type=Path)
    apply.add_argument("--write", action="store_true")
    validate_mastery = subparsers.add_parser("validate-mastery")
    validate_mastery.add_argument("path", type=Path)
    preview_mastery_parser = subparsers.add_parser("preview-mastery")
    preview_mastery_parser.add_argument("path", type=Path)
    apply_mastery_parser = subparsers.add_parser("apply-mastery")
    apply_mastery_parser.add_argument("path", type=Path)
    apply_mastery_parser.add_argument("--write", action="store_true")
    bundle = subparsers.add_parser("bundle")
    bundle_subparsers = bundle.add_subparsers(dest="bundle_command", required=True)
    mentor_bundle = bundle_subparsers.add_parser("mentor")
    mentor_bundle.add_argument("subject")
    mentor_bundle.add_argument("--output-dir", type=Path)
    route_bundle = bundle_subparsers.add_parser("route")
    route_bundle.add_argument("--output-dir", type=Path)
    route = subparsers.add_parser("route")
    route_subparsers = route.add_subparsers(dest="route_command", required=True)
    route_subparsers.add_parser("init")
    route_subparsers.add_parser("audit")
    route_subparsers.add_parser("show")
    route_subparsers.add_parser("tracker")
    plan = subparsers.add_parser("plan")
    plan.add_argument("--minutes", type=int, required=True)
    plan.add_argument("--recall-minutes", type=int, default=10)
    plan.add_argument("--date")
    plan.add_argument("--subject")
    start = subparsers.add_parser("start")
    start.add_argument("--minutes", type=int, required=True)
    start.add_argument("--recall-minutes", type=int, default=10)
    start.add_argument("--date")
    start.add_argument("--subject")
    record = subparsers.add_parser("record")
    record.add_argument("--draft")
    record.add_argument("--write", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "audit":
            report = audit_repository(args.root)
            print(format_audit(report))
            return 0 if report.ok else 1
        if args.command == "show":
            print(format_subject_show(args.root, args.subject))
            return 0
        if args.command == "next-id":
            print(
                next_artifact_id(args.root, args.subject, args.artifact_type, args.slug)
            )
            return 0
        if args.command == "new-note":
            path = create_note(
                args.root, args.subject, args.slug, args.level, args.output_dir
            )
            print(f"created: {path}")
            return 0
        if args.command == "verify-note":
            text = args.path.read_text(encoding="utf-8")
            require_examples = require_examples_from_map(args.root, text)
            report = verify_note(
                args.path, require_executable_examples=require_examples
            )
            print(format_verification(report))
            return 0 if report.ok else 1
        if args.command == "recall":
            on_date = args.date or date.today().isoformat()
            queue = collect_recall_queue(
                args.root, on_date, args.budget_min, subject=args.subject
            )
            print(format_recall_queue(queue, on_date, args.budget_min))
            return 0
        if args.command == "preview-recall":
            preview = preview_recall(args.root, args.path)
            print(format_recall_preview(preview))
            return 0 if preview.ok else 1
        if args.command == "apply-recall":
            if not args.write:
                preview = preview_recall(args.root, args.path)
                print(format_recall_apply(preview, False, False))
                return 1 if not preview.ok else 2
            preview, write_performed = apply_recall(args.root, args.path)
            print(format_recall_apply(preview, True, write_performed))
            return 0 if preview.ok else 1
        if args.command == "validate-session":
            report = validate_session_file(args.path)
            print(format_session_report(report))
            return 0 if report.ok else 1
        if args.command == "preview-session":
            preview = preview_session(args.root, args.path)
            print(format_session_preview(preview))
            return 0 if preview.ok else 1
        if args.command == "apply-session":
            if not args.write:
                preview = preview_session(args.root, args.path)
                print(format_session_apply(preview, False, False))
                return 1 if not preview.ok else 2
            preview, write_performed = apply_session(args.root, args.path)
            print(format_session_apply(preview, True, write_performed))
            return 0 if preview.ok else 1
        if args.command == "plan":
            on_date = args.date or date.today().isoformat()
            plan = build_plan(
                args.root,
                on_date,
                args.minutes,
                recall_minutes=args.recall_minutes,
                subject=args.subject,
            )
            print(format_plan(plan))
            return 0
        if args.command == "start":
            on_date = (
                args.date
                if args.date is not None
                else date.today().isoformat()
            )
            plan = build_start(
                args.root,
                on_date,
                args.minutes,
                recall_minutes=args.recall_minutes,
                subject=args.subject,
            )
            print(format_start(plan))
            return 0
        if args.command == "record":
            if args.write and args.draft is None:
                raise ValueError(RECORD_WRITE_NEEDS_DRAFT)
            if args.draft is not None:
                if args.write:
                    preview, write_performed = apply_record_draft(
                        args.root, args.draft
                    )
                    print(format_record_apply(preview, write_performed))
                    return 0 if write_performed else 1
                preview = preview_existing_record(args.root, args.draft)
            else:
                print(RECORD_PASTE_HINT, file=sys.stderr)
                preview = preview_new_record(args.root, sys.stdin.read())
            print(format_record_preview(preview))
            if not preview.ok:
                return 1
            return 2 if preview.changes else 0
        if args.command == "validate-mastery":
            report = validate_mastery_file(args.path)
            print(format_mastery_report(report))
            return 0 if report.ok else 1
        if args.command == "preview-mastery":
            preview = preview_mastery(args.root, args.path)
            print(format_mastery_preview(preview))
            return 0 if preview.ok else 1
        if args.command == "apply-mastery":
            if not args.write:
                preview = preview_mastery(args.root, args.path)
                print(format_mastery_apply(preview, False, False))
                if not preview.ok:
                    return 1
                return 2 if preview.changes else 0
            preview, write_performed = apply_mastery(args.root, args.path)
            print(format_mastery_apply(preview, True, write_performed))
            return 0 if preview.ok else 1
        if args.command == "route":
            if args.route_command == "init":
                path = create_default_route_map(args.root)
                print(f"created: {path}")
                return 0
            report = validate_route_map(args.root)
            if args.route_command == "audit":
                print(format_route_audit(report))
                return 0 if report.ok else 1
            if not report.ok:
                print(format_route_audit(report))
                return 1
            if args.route_command == "show":
                print(format_route_show(args.root))
                return 0
            if args.route_command == "tracker":
                print(format_route_tracker(args.root))
                return 0
        if args.command == "bundle" and args.bundle_command == "route":
            audit = audit_repository(args.root)
            if not audit.ok:
                print(format_audit(audit))
                return 1
            report = validate_route_map(args.root)
            if not report.ok:
                print(format_route_audit(report))
                return 1
            path = create_route_bundle(args.root, args.output_dir)
            print(f"created: {path}")
            return 0
        if args.command == "route":
            if args.route_command == "init":
                path = create_default_route_map(args.root)
                print(f"created: {path}")
                return 0
            report = validate_route_map(args.root)
            if args.route_command == "audit":
                print(format_route_audit(report))
                return 0 if report.ok else 1
            if not report.ok:
                print(format_route_audit(report))
                return 1
            if args.route_command == "show":
                print(format_route_show(args.root))
                return 0
            if args.route_command == "tracker":
                print(format_route_tracker(args.root))
                return 0
        if args.command == "bundle" and args.bundle_command == "route":
            audit = audit_repository(args.root)
            if not audit.ok:
                print(format_audit(audit))
                return 1
            report = validate_route_map(args.root)
            if not report.ok:
                print(format_route_audit(report))
                return 1
            path = create_route_bundle(args.root, args.output_dir)
            print(f"created: {path}")
            return 0
        if args.command == "bundle" and args.bundle_command == "mentor":
            path = create_mentor_bundle(args.root, args.subject, args.output_dir)
            print(f"created: {path}")
            return 0
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    raise AssertionError(f"unhandled command: {args.command}")

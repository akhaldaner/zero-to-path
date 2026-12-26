"""Command-line interface for zero."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

from .bundles import create_mentor_bundle, create_route_bundle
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
from .doctor import format_doctor_report, run_doctor
from .menu import run_menu
from .session import (
    apply_session,
    format_session_apply,
    format_session_preview,
    format_session_report,
    preview_session,
    validate_session_file,
)
from .plan import build_plan, format_plan
from .journal import (
    apply_restore,
    format_restore_apply,
    format_restore_list,
    format_restore_preview,
    preview_restore,
    read_journal,
)
from .workflows import (
    apply_record_draft,
    build_start,
    format_record_apply,
    format_record_preview,
    format_start,
    preview_existing_record,
    preview_new_record,
)
from .messages import RECORD_PASTE_HINT, RECORD_WRITE_NEEDS_DRAFT, RESTORE_WRITE_NEEDS_ENTRY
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
    subparsers = parser.add_subparsers(dest="command", required=False)
    subparsers.add_parser("audit")
    subparsers.add_parser("doctor")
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
    record.add_argument("--allow-duplicate", action="store_true")
    restore = subparsers.add_parser("restore")
    restore.add_argument("--entry")
    restore.add_argument("--write", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command is None:
            return run_menu(args.root)
        if args.command == "doctor":
            doctor_report = run_doctor(args.root)
            print(format_doctor_report(doctor_report))
            return 0 if doctor_report.ok else 1
        if args.command == "audit":
            audit_report = audit_repository(args.root)
            print(format_audit(audit_report))
            return 0 if audit_report.ok else 1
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
            verify_report = verify_note(
                args.path, require_executable_examples=require_examples
            )
            print(format_verification(verify_report))
            return 0 if verify_report.ok else 1
        if args.command == "recall":
            on_date = args.date or date.today().isoformat()
            queue = collect_recall_queue(
                args.root, on_date, args.budget_min, subject=args.subject
            )
            print(format_recall_queue(queue, on_date, args.budget_min))
            return 0
        if args.command == "preview-recall":
            recall_preview = preview_recall(args.root, args.path)
            print(format_recall_preview(recall_preview))
            return 0 if recall_preview.ok else 1
        if args.command == "apply-recall":
            if not args.write:
                recall_preview = preview_recall(args.root, args.path)
                print(format_recall_apply(recall_preview, False, False))
                return 1 if not recall_preview.ok else 2
            recall_preview, write_performed = apply_recall(args.root, args.path)
            print(format_recall_apply(recall_preview, True, write_performed))
            return 0 if recall_preview.ok else 1
        if args.command == "validate-session":
            session_report = validate_session_file(args.path)
            print(format_session_report(session_report))
            return 0 if session_report.ok else 1
        if args.command == "preview-session":
            session_preview = preview_session(args.root, args.path)
            print(format_session_preview(session_preview))
            return 0 if session_preview.ok else 1
        if args.command == "apply-session":
            if not args.write:
                session_preview = preview_session(args.root, args.path)
                print(format_session_apply(session_preview, False, False))
                return 1 if not session_preview.ok else 2
            session_preview, write_performed = apply_session(args.root, args.path)
            print(format_session_apply(session_preview, True, write_performed))
            return 0 if session_preview.ok else 1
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
                    record_preview, write_performed = apply_record_draft(
                        args.root, args.draft, allow_duplicate=args.allow_duplicate
                    )
                    print(format_record_apply(record_preview, write_performed))
                    return 0 if write_performed else 1
                record_preview = preview_existing_record(
                    args.root, args.draft, allow_duplicate=args.allow_duplicate
                )
            else:
                print(RECORD_PASTE_HINT, file=sys.stderr)
                record_preview = preview_new_record(
                    args.root, sys.stdin.read(), allow_duplicate=args.allow_duplicate
                )
            print(format_record_preview(record_preview))
            if not record_preview.ok:
                return 1
            return 2 if record_preview.changes else 0
        if args.command == "restore":
            if args.write and args.entry is None:
                raise ValueError(RESTORE_WRITE_NEEDS_ENTRY)
            if args.entry is None:
                journal_entries_list = read_journal(args.root)
                print(format_restore_list(journal_entries_list))
                return 0
            if not args.write:
                restore_preview = preview_restore(args.root, args.entry)
                print(format_restore_preview(restore_preview))
                if not restore_preview.ok:
                    return 1
                return 2 if restore_preview.has_changes else 0
            restore_preview, restore_performed = apply_restore(args.root, args.entry)
            print(format_restore_apply(restore_preview, restore_performed))
            return 0
        if args.command == "validate-mastery":
            mastery_report = validate_mastery_file(args.path)
            print(format_mastery_report(mastery_report))
            return 0 if mastery_report.ok else 1
        if args.command == "preview-mastery":
            mastery_preview = preview_mastery(args.root, args.path)
            print(format_mastery_preview(mastery_preview))
            return 0 if mastery_preview.ok else 1
        if args.command == "apply-mastery":
            if not args.write:
                mastery_preview = preview_mastery(args.root, args.path)
                print(format_mastery_apply(mastery_preview, False, False))
                if not mastery_preview.ok:
                    return 1
                return 2 if mastery_preview.changes else 0
            mastery_preview, write_performed = apply_mastery(args.root, args.path)
            print(format_mastery_apply(mastery_preview, True, write_performed))
            return 0 if mastery_preview.ok else 1
        if args.command == "route":
            if args.route_command == "init":
                path = create_default_route_map(args.root)
                print(f"created: {path}")
                return 0
            route_report = validate_route_map(args.root)
            if args.route_command == "audit":
                print(format_route_audit(route_report))
                return 0 if route_report.ok else 1
            if not route_report.ok:
                print(format_route_audit(route_report))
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
            route_report = validate_route_map(args.root)
            if not route_report.ok:
                print(format_route_audit(route_report))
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

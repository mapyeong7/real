from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .cases import CaseNumberError
from .config import ConfigError, load_region_areas, load_settings
from .document_workflow import analyze_requested_documents
from .email_notifier import EmailNotifier
from .excel import export_excel, import_cases_from_excel, import_notes_from_excel
from .link_server import DEFAULT_LINK_HOST, DEFAULT_LINK_PORT, run_link_server
from .maintenance import build_db_stats, prune_outside_current_filter
from .runner import run
from .state import StateStore
from .telegram import TelegramNotifier


DEFAULT_CONFIG = "config/config.yaml"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auction")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Search courtauction.go.kr areas and update the DB.")
    _add_config_arg(run_parser)
    run_parser.add_argument("--no-telegram", action="store_true", help="Disable Telegram for this run.")
    run_parser.add_argument(
        "--analyze-requested",
        action="store_true",
        help="After the normal run, analyze rows marked 문서분석요청=Y.",
    )

    areas_parser = subparsers.add_parser("areas", help="List configured court auction search areas.")
    _add_config_arg(areas_parser)

    regions_parser = subparsers.add_parser("regions", help="Search and validate configured region code names.")
    regions_sub = regions_parser.add_subparsers(dest="regions_command", required=True)
    regions_list = regions_sub.add_parser("list", help="List known region names.")
    regions_list.add_argument("--regions-file", default="config/regions.yaml", help="Path to region code YAML.")
    regions_search = regions_sub.add_parser("search", help="Search known region names.")
    regions_search.add_argument("keyword", help="Region keyword, e.g. 수성 or 강남.")
    regions_search.add_argument("--regions-file", default="config/regions.yaml", help="Path to region code YAML.")
    regions_validate = regions_sub.add_parser("validate", help="Validate search.areas in config.")
    _add_config_arg(regions_validate)

    db_parser = subparsers.add_parser("db", help="Inspect and clean the local SQLite database.")
    db_sub = db_parser.add_subparsers(dest="db_command", required=True)
    db_stats = db_sub.add_parser("stats", help="Show item counts by current config filter.")
    _add_config_arg(db_stats)
    db_prune = db_sub.add_parser("prune", help="Delete DB items outside the current config filter.")
    _add_config_arg(db_prune)
    db_prune.add_argument("--current-filter", action="store_true", help="Prune items that do not match filters in config.")
    db_prune.add_argument("--include-notes", action="store_true", help="Also prune items that have manual notes.")
    db_prune.add_argument("--yes", action="store_true", help="Actually delete items. Without this, prune is a dry run.")
    db_backup = db_sub.add_parser("backup", help="Create a SQLite DB backup.")
    _add_config_arg(db_backup)
    db_backup.add_argument("--output-dir", default="data/backups", help="Backup directory.")
    db_snapshots = db_sub.add_parser("prune-snapshots", help="Delete old snapshot history.")
    _add_config_arg(db_snapshots)
    db_snapshots.add_argument("--days", type=int, default=30, help="Keep snapshots newer than this many days.")
    db_snapshots.add_argument("--yes", action="store_true", help="Actually delete snapshots. Without this, dry run.")
    db_logs = db_sub.add_parser("logs", help="Show recent run logs.")
    _add_config_arg(db_logs)
    db_logs.add_argument("--limit", type=int, default=20, help="Number of logs to show.")

    cases_parser = subparsers.add_parser("cases", help="Manage legacy tracked court auction cases.")
    cases_sub = cases_parser.add_subparsers(dest="cases_command", required=True)
    cases_add = cases_sub.add_parser("add", help="Add one legacy tracked case.")
    _add_config_arg(cases_add)
    cases_add.add_argument("--court", required=True, help="Court name, e.g. Seoul Central District Court.")
    cases_add.add_argument("--case-number", required=True, help="Case number, e.g. 2019-tagyeong-28938.")
    cases_import = cases_sub.add_parser("import", help="Import legacy tracked cases from Excel.")
    _add_config_arg(cases_import)
    cases_import.add_argument("path", help="Path to cases Excel.")
    cases_list = cases_sub.add_parser("list", help="List legacy tracked cases.")
    _add_config_arg(cases_list)

    export_parser = subparsers.add_parser("export", help="Export artifacts from the DB.")
    export_sub = export_parser.add_subparsers(dest="export_command", required=True)
    export_excel_parser = export_sub.add_parser("excel", help="Export latest Excel workbook.")
    _add_config_arg(export_excel_parser)
    export_excel_parser.add_argument(
        "--include-expired",
        action="store_true",
        help="Include items whose sale date is before today. By default, expired items stay in the DB but are excluded from Excel.",
    )
    export_excel_parser.add_argument(
        "--include-outside-areas",
        action="store_true",
        help="Include DB items from areas not listed in search.areas. By default, they stay in the DB but are excluded from Excel.",
    )

    notes_parser = subparsers.add_parser("import-notes", help="Import manual note columns from exported Excel.")
    _add_config_arg(notes_parser)
    notes_parser.add_argument("path", help="Path to exported Excel workbook.")

    docs_parser = subparsers.add_parser("docs", help="Analyze requested auction documents.")
    docs_sub = docs_parser.add_subparsers(dest="docs_command", required=True)
    docs_analyze = docs_sub.add_parser("analyze-requested", help="Analyze rows marked 문서분석요청=Y.")
    _add_config_arg(docs_analyze)
    docs_analyze.add_argument("--excel", default="output/latest.xlsx", help="Excel file to import requests from first.")
    docs_analyze.add_argument("--no-telegram", action="store_true", help="Do not send Telegram document analysis results.")

    telegram_test_parser = subparsers.add_parser("telegram-test", help="Send a Telegram connectivity test message.")
    _add_config_arg(telegram_test_parser)

    email_test_parser = subparsers.add_parser("email-test", help="Send an email fallback connectivity test message.")
    _add_config_arg(email_test_parser)

    link_server_parser = subparsers.add_parser("link-server", help="Run the local Excel link helper server.")
    _add_config_arg(link_server_parser)
    link_server_parser.add_argument("--host", default=DEFAULT_LINK_HOST, help=f"Host to bind. Default: {DEFAULT_LINK_HOST}")
    link_server_parser.add_argument("--port", type=int, default=DEFAULT_LINK_PORT, help=f"Port to bind. Default: {DEFAULT_LINK_PORT}")

    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            settings = load_settings(args.config, disable_telegram=args.no_telegram)
            result = run(settings, send_telegram=not args.no_telegram)
            print(
                "Run complete: "
                f"{result.total_cases} cases, {result.total_items} items, "
                f"{result.new_count} new, {result.changed_count} changed, "
                f"telegram_sent={result.telegram_sent}, email_sent={result.email_sent}"
            )
            if result.excel_path:
                print(f"Excel: {result.excel_path}")
            if args.analyze_requested:
                doc_result = analyze_requested_documents(
                    settings,
                    excel_path=settings.app.output_dir / "latest.xlsx",
                    send_telegram=not args.no_telegram,
                )
                print(
                    "Document analysis complete: "
                    f"requested={doc_result.requested_count}, "
                    f"analyzed={doc_result.analyzed_count}, failed={doc_result.failed_count}"
                )
                if doc_result.excel_path:
                    print(f"Excel: {doc_result.excel_path}")
                for failure in doc_result.failures:
                    print(f"Failed: {failure}", file=sys.stderr)
                if doc_result.failed_count:
                    return 1
            return 0
        if args.command == "areas":
            settings = load_settings(args.config, disable_telegram=True)
            for area in settings.search.areas:
                print(f"{area.name}\t{area.sido_code}\t{area.sgg_code}\t{area.emd_code}")
            return 0
        if args.command == "regions":
            if args.regions_command == "list":
                for area in load_region_areas(args.regions_file):
                    print(f"{area.name}\t{area.sido_code}\t{area.sgg_code}")
                return 0
            if args.regions_command == "search":
                keyword = args.keyword.strip().lower()
                for area in load_region_areas(args.regions_file):
                    if keyword in area.name.lower():
                        print(f"{area.name}\t{area.sido_code}\t{area.sgg_code}")
                return 0
            if args.regions_command == "validate":
                settings = load_settings(args.config, disable_telegram=True)
                print(f"Configured areas: {len(settings.search.areas)}")
                for area in settings.search.areas:
                    print(f"{area.name}\t{area.sido_code}\t{area.sgg_code}")
                print("Region config is valid.")
            return 0
        if args.command == "db":
            settings = load_settings(args.config, disable_telegram=True)
            store = _store(settings)
            if args.db_command == "stats":
                _print_db_stats(build_db_stats(store, settings.filters))
                return 0
            if args.db_command == "prune":
                if not args.current_filter:
                    raise ConfigError("db prune requires --current-filter.")
                result = prune_outside_current_filter(
                    store,
                    settings.filters,
                    dry_run=not args.yes,
                    include_notes=args.include_notes,
                )
                mode = "DRY RUN" if result.dry_run else "DELETED"
                print(
                    f"{mode}: scanned={result.scanned}, "
                    f"candidates={result.candidates}, "
                    f"skipped_with_notes={result.skipped_with_notes}, "
                    f"deleted={result.deleted}"
                )
                if result.dry_run:
                    print("Add --yes to delete candidates.")
                return 0
            if args.db_command == "backup":
                backup_path = store.backup_database(Path(args.output_dir))
                print(f"DB backup created: {backup_path}")
                return 0
            if args.db_command == "prune-snapshots":
                if args.days <= 0:
                    raise ConfigError("--days must be greater than 0.")
                count = store.delete_old_snapshots(args.days, dry_run=not args.yes)
                mode = "DRY RUN" if not args.yes else "DELETED"
                print(f"{mode}: snapshots={count}, keep_days={args.days}")
                if not args.yes:
                    print("Add --yes to delete snapshots.")
                return 0
            if args.db_command == "logs":
                for row in store.list_run_logs(limit=args.limit):
                    print(
                        f"{row['started_at']}\t{row['status']}\t"
                        f"items={row['total_items']}\tnew={row['new_count']}\t"
                        f"changed={row['changed_count']}\terror={row['error'] or ''}"
                    )
                return 0
        if args.command == "cases":
            settings = load_settings(args.config, disable_telegram=True)
            store = _store(settings)
            if args.cases_command == "add":
                tracked = store.add_tracked_case(args.court, args.case_number)
                print(f"Added: {tracked.court_name} {tracked.case_number}")
                return 0
            if args.cases_command == "import":
                imported = import_cases_from_excel(Path(args.path))
                for tracked in imported:
                    store.add_tracked_case(tracked.court_name, tracked.case_number, active=tracked.active)
                print(f"Imported {len(imported)} cases.")
                return 0
            if args.cases_command == "list":
                for tracked in store.list_tracked_cases(active_only=False):
                    status = "active" if tracked.active else "inactive"
                    print(f"{tracked.court_name}\t{tracked.case_number}\t{status}")
                return 0
        if args.command == "export" and args.export_command == "excel":
            settings = load_settings(args.config, disable_telegram=True)
            result = export_excel(
                _store(settings),
                settings.app.output_dir,
                item_filter=settings.filters,
                search_areas=[area.name for area in settings.search.areas],
                include_expired=args.include_expired,
                include_outside_areas=args.include_outside_areas,
            )
            print(f"Excel exported: {result.latest_path}")
            return 0
        if args.command == "import-notes":
            settings = load_settings(args.config, disable_telegram=True)
            count = import_notes_from_excel(Path(args.path), _store(settings))
            print(f"Imported notes for {count} items.")
            return 0
        if args.command == "docs" and args.docs_command == "analyze-requested":
            settings = load_settings(args.config, disable_telegram=args.no_telegram)
            result = analyze_requested_documents(
                settings,
                excel_path=Path(args.excel),
                send_telegram=not args.no_telegram,
            )
            print(
                "Document analysis complete: "
                f"requested={result.requested_count}, "
                f"analyzed={result.analyzed_count}, failed={result.failed_count}"
            )
            if result.excel_path:
                print(f"Excel: {result.excel_path}")
            for failure in result.failures:
                print(f"Failed: {failure}", file=sys.stderr)
            return 0 if result.failed_count == 0 else 1
        if args.command == "telegram-test":
            settings = load_settings(args.config, disable_telegram=False)
            if not settings.telegram.enabled:
                raise ConfigError("telegram.enabled must be true for telegram-test.")
            TelegramNotifier(settings.telegram)._post(
                "sendMessage",
                {
                    "chat_id": settings.telegram.chat_id,
                    "text": "[\ubc95\uc6d0\uacbd\ub9e4 \ud14c\uc2a4\ud2b8] "
                    "\ud154\ub808\uadf8\ub7a8 \uc5f0\uacb0 \ud655\uc778 "
                    "\uba54\uc2dc\uc9c0\uc785\ub2c8\ub2e4.",
                },
            )
            print("Telegram test message sent.")
            return 0
        if args.command == "email-test":
            settings = load_settings(args.config, disable_telegram=True)
            if not settings.email.enabled:
                raise ConfigError("email.enabled must be true for email-test.")
            EmailNotifier(settings.email).send_failure(
                "email-test",
                "이메일 fallback 연결 확인 메시지입니다.",
            )
            print("Email test message sent.")
            return 0
        if args.command == "link-server":
            settings = load_settings(args.config, disable_telegram=True)
            run_link_server(settings, host=args.host, port=args.port)
            return 0
    except (ConfigError, CaseNumberError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Command failed: {exc}", file=sys.stderr)
        return 1
    return 2


def _add_config_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default=DEFAULT_CONFIG, help=f"Path to YAML config. Default: {DEFAULT_CONFIG}")


def _store(settings):
    store = StateStore(settings.app.state_db)
    store.initialize()
    return store


def _print_db_stats(stats) -> None:
    print(f"total_items={stats.total_items}")
    print(f"matching_current_filter={stats.matching_current_filter}")
    print(f"outside_current_filter={stats.outside_current_filter}")
    print(f"hidden_items={stats.hidden_items}")
    print("by_area:")
    for area, count in stats.by_area.items():
        print(f"  {area}: {count}")
    print("by_use_type:")
    for use_type, count in stats.by_use_type.items():
        print(f"  {use_type}: {count}")


if __name__ == "__main__":
    raise SystemExit(main())

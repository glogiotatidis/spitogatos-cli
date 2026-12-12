"""Command line interface: `spitogatos search|show|session|info`.

No prompts. Everything an assistant needs is a flag or an environment
variable.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from typing import Any, Optional, Sequence

from . import __version__
from .api import PTYPES, AuthRequired, Client, SiteError

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_INTERRUPTED = 130


class UsageError(Exception):
    def __init__(self, message: str, code: str = "usage") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _Parser(argparse.ArgumentParser):
    """argparse that reports usage errors through the normal error channel."""

    def error(self, message: str) -> None:
        raise UsageError(message)


def json_mode(args: Optional[argparse.Namespace], force: bool = False) -> bool:
    return force or bool(getattr(args, "json", False)) or not sys.stdout.isatty()


def _emit(document: dict[str, Any], args: argparse.Namespace) -> int:
    if json_mode(args):
        json.dump(document, sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        print(_render(document))
    return EXIT_OK


def _fail(
    exc: BaseException,
    args: Optional[argparse.Namespace],
    *,
    code: str,
    exit_code: int,
    details: Any = None,
    force_json: bool = False,
    status: Optional[int] = None,
) -> int:
    if json_mode(args, force_json):
        error: dict[str, Any] = {"code": code, "message": str(exc)}
        if details is not None:
            error["details"] = details
        if status is not None:
            error["status"] = status
        json.dump({"ok": False, "error": error}, sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        print(f"error [{code}]: {exc}", file=sys.stderr)
    return exit_code


def build_client(args: argparse.Namespace) -> Client:
    return Client(
        timeout=getattr(args, "timeout", 30.0),
        verbose=getattr(args, "verbose", False),
    )


def _filters(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "min_price": args.min_price,
        "max_price": args.max_price,
        "min_area": args.min_area,
        "max_area": args.max_area,
        "bedrooms": args.bedrooms,
    }


def cmd_search(args: argparse.Namespace) -> int:
    query = (args.query or "").strip()
    if not query:
        raise UsageError("search query must not be blank", code="invalid_query")
    if args.limit < 1 or args.limit > 100:
        raise UsageError("--limit must be between 1 and 100", code="invalid_query")
    if args.offset < 0:
        raise UsageError("--offset must be >= 0", code="invalid_query")
    if args.min_price is not None and args.max_price is not None \
            and args.min_price > args.max_price:
        raise UsageError("--min-price exceeds --max-price", code="invalid_query")
    if args.min_area is not None and args.max_area is not None \
            and args.min_area > args.max_area:
        raise UsageError("--min-area exceeds --max-area", code="invalid_query")

    client = build_client(args)
    try:
        document = client.search(
            query,
            limit=args.limit,
            listing_type=args.listing_type,
            ptype=args.ptype,
            area_id=args.area_id,
            offset=args.offset,
            **_filters(args),
        )
    finally:
        client.close()
    return _emit(document, args)


def cmd_areas(args: argparse.Namespace) -> int:
    term = (args.term or "").strip()
    if not term:
        raise UsageError("area term must not be blank", code="invalid_query")
    if args.limit < 1 or args.limit > 100:
        raise UsageError("--limit must be between 1 and 100", code="invalid_query")
    client = build_client(args)
    try:
        document = client.areas(term, limit=args.limit)
    finally:
        client.close()
    return _emit(document, args)


def cmd_show(args: argparse.Namespace) -> int:
    if not (args.target or "").strip():
        raise UsageError("listing id must not be blank", code="invalid_id")
    client = build_client(args)
    try:
        document = client.show(args.target)
    finally:
        client.close()
    return _emit(document, args)


def cmd_session_status(args: argparse.Namespace) -> int:
    client = build_client(args)
    try:
        document = client.session_status(check=args.check)
    finally:
        client.close()
    return _emit(document, args)


def cmd_session_import(args: argparse.Namespace) -> int:
    if not (args.cookie or "").strip():
        raise UsageError("--cookie must not be blank", code="no_cookie")
    client = build_client(args)
    try:
        document = client.import_cookie(args.cookie)
    finally:
        client.close()
    return _emit(document, args)


def cmd_session_bootstrap(args: argparse.Namespace) -> int:
    client = build_client(args)
    try:
        document = client.bootstrap(
            headed=args.headed, timeout=max(args.timeout, 60.0)
        )
    finally:
        client.close()
    return _emit(document, args)


def cmd_session_clear(args: argparse.Namespace) -> int:
    client = build_client(args)
    try:
        document = client.clear_session()
    finally:
        client.close()
    return _emit(document, args)


def cmd_info(args: argparse.Namespace) -> int:
    client = build_client(args)
    try:
        document = client.info()
    finally:
        client.close()
    document.update({"ok": True, "command": "info"})
    return _emit(document, args)


def _render(document: dict[str, Any]) -> str:
    command = document.get("command")
    if command == "search":
        lines = [f"{document['count']} results for {document['query']!r}"]
        for row in document["results"]:
            price = "-" if row.get("price_eur") is None else f"€{row['price_eur']:,.0f}"
            area = "-" if row.get("area_sqm") is None else f"{row['area_sqm']}τ.μ."
            lines.append(
                f"{str(row.get('id', '')):>10}  {price:>10}  {area:>7}  "
                f"{(row.get('location') or row.get('title') or '')[:60]}"
            )
        return "\n".join(lines)
    if command == "areas":
        lines = [f"{document['count']} areas for {document['query']!r}"]
        for row in document["results"]:
            lines.append(
                f"{str(row.get('id', '')):>8}  {(row.get('full_name') or row.get('name') or '')[:50]:<50}  {row.get('slug') or ''}"
            )
        return "\n".join(lines)
    if command == "show":
        row = document["listing"]
        return "\n".join(
            [
                f"{row.get('title') or row.get('id')}",
                f"url: {row.get('url')}",
                f"price: {row.get('price_eur')}",
                f"area: {row.get('area_sqm')} τ.μ.  bedrooms: {row.get('bedrooms')}  "
                f"bathrooms: {row.get('bathrooms')}  floor: {row.get('floor')}",
                f"location: {row.get('location')}",
            ]
        )
    if command == "session":
        action = document.get("action")
        if action == "status":
            state = "blocked" if document.get("blocked") else (
                "ok" if document.get("checked") else "saved" if document.get("has_cookie") else "none"
            )
            return f"reese84 cookie: {state} ({document.get('cookie_file')})"
        return f"session {action}: {document.get('saved', document.get('cleared'))}"
    if command == "info":
        return "\n".join(
            [
                f"base_url: {document.get('base_url')}",
                f"config_dir: {document.get('config_dir')}",
                f"cookies: {'saved' if document.get('has_saved_cookies') else 'none'}",
                f"version: {document.get('version')}",
            ]
        )
    return json.dumps(document, ensure_ascii=False, indent=2)


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="spitogatos",
        description="Spitogatos.gr real-estate search in the terminal (agent-first JSON)",
    )
    parser.add_argument("--version", action="version", version=f"spitogatos {__version__}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="one JSON document on stdout")
    common.add_argument("--timeout", type=float, default=30.0, metavar="SECONDS",
                        help="per-request timeout (default: 30)")
    common.add_argument("-v", "--verbose", action="store_true", help="log requests on stderr")

    sub = parser.add_subparsers(dest="command", required=True,
                                metavar="{search,areas,show,session,info}")

    search = sub.add_parser("search", parents=[common],
                            help="search listings by area slug or URL")
    search.add_argument("query", help="area slug, spitogatos search URL, or label with --area-id")
    search.add_argument("-n", "--limit", type=int, default=10, help="max results (default: 10)")
    group = search.add_mutually_exclusive_group()
    group.add_argument("--sale", dest="listing_type", action="store_const", const="sale",
                       help="sale listings (default)")
    group.add_argument("--rent", dest="listing_type", action="store_const", const="rent",
                       help="rent listings")
    search.set_defaults(listing_type="sale")
    search.add_argument("--ptype", choices=sorted(PTYPES), default="apartment",
                        help="property type (default: apartment)")
    search.add_argument("--area-id", type=int, default=None,
                        help="numeric site area id; results via n_api JSON")
    search.add_argument("--offset", type=int, default=0,
                        help="n_api offset (default: 0)")
    search.add_argument("--min-price", type=float, default=None)
    search.add_argument("--max-price", type=float, default=None)
    search.add_argument("--min-area", type=int, default=None)
    search.add_argument("--max-area", type=int, default=None)
    search.add_argument("--bedrooms", type=int, default=None)
    search.set_defaults(func=cmd_search)

    areas = sub.add_parser("areas", parents=[common],
                           help="find site area ids by name (for --area-id)")
    areas.add_argument("term", help="area name, e.g. Παγκράτι or Γλυφάδα")
    areas.add_argument("-n", "--limit", type=int, default=10,
                       help="max areas (default: 10)")
    areas.set_defaults(func=cmd_areas)

    show = sub.add_parser("show", parents=[common], help="show one listing")
    show.add_argument("target", help="numeric listing id or /aggelia/ URL")
    show.set_defaults(func=cmd_show)

    session = sub.add_parser("session", parents=[common],
                             help="manage the Imperva reese84 cookie")
    ssub = session.add_subparsers(dest="session_command", required=True, metavar="{status,import,bootstrap,clear}")

    st = ssub.add_parser("status", parents=[common], help="cookie state (--check: one live request)")
    st.add_argument("--check", action="store_true")
    st.set_defaults(func=cmd_session_status)

    imp = ssub.add_parser("import", parents=[common], help="save a reese84 cookie value")
    imp.add_argument("--cookie", required=True,
                     help="reese84 value, name=value, or full Cookie header")
    imp.set_defaults(func=cmd_session_import)

    boot = ssub.add_parser("bootstrap", parents=[common],
                           help="earn the cookie with Playwright Chromium")
    boot.add_argument("--headed", action="store_true", help="show the browser window")
    boot.set_defaults(func=cmd_session_bootstrap)

    clr = ssub.add_parser("clear", parents=[common], help="delete saved cookies")
    clr.set_defaults(func=cmd_session_clear)

    info = sub.add_parser("info", parents=[common], help="show configuration and session state")
    info.set_defaults(func=cmd_info)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    force_json = "--json" in arguments
    parser = _build_parser()

    try:
        args = parser.parse_args(arguments)
    except SystemExit as exc:  # --help / --version
        return int(exc.code or 0)
    except UsageError as exc:
        return _fail(exc, None, code=exc.code, exit_code=EXIT_USAGE, force_json=force_json)

    try:
        return args.func(args)
    except UsageError as exc:
        return _fail(exc, args, code=exc.code, exit_code=EXIT_USAGE)
    except AuthRequired as exc:
        return _fail(exc, args, code=exc.code, exit_code=EXIT_AUTH)
    except SiteError as exc:
        return _fail(exc, args, code=exc.code, exit_code=exc.exit_code,
                     details=exc.details, status=exc.status)
    except KeyboardInterrupt:
        return _fail(KeyboardInterrupt(), args, code="interrupted", exit_code=EXIT_INTERRUPTED)
    except Exception as exc:  # noqa: BLE001 - errors are data, not tracebacks
        if getattr(args, "verbose", False):
            traceback.print_exc()
        return _fail(exc, args, code="internal_error", exit_code=EXIT_RUNTIME)


if __name__ == "__main__":
    raise SystemExit(main())

"""Two-phase lazy CLI subparser builder & dispatcher for APEX INFINITY scripts."""

from __future__ import annotations

import argparse

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import AbstractSet, Any, Callable, Mapping, Optional, Sequence, Tuple

SubparserBuilder = "Callable[[argparse.ArgumentParser, Optional[str]], None]"
NestedBuilder = "Callable[[argparse.ArgumentParser], None]"


class _PlainArgTheme:
    heading = ""
    usage = ""
    prog = ""
    action = ""
    long_option = ""
    short_option = ""
    label = ""
    reset = ""

    def __getattr__(self, _name: str) -> str:
        return ""


_PLAIN_ARG_THEME = _PlainArgTheme()


class _LazyHelpFormatter(argparse.HelpFormatter):
    """HelpFormatter deferring Python 3.14 `_colorize`, `dataclasses`, and `shutil` until help rendering."""

    def __init__(self, prog: str, indent_increment: int = 2, max_help_position: int = 24, width: Optional[int] = None, **kwargs: Any) -> None:
        self._explicit_width = width
        super().__init__(
            prog,
            indent_increment=indent_increment,
            max_help_position=max_help_position,
            width=80 if width is None else width,
            **kwargs,
        )

    def _set_color(self, color: bool) -> None:
        self._lazy_color = bool(color)
        self._theme = _PLAIN_ARG_THEME
        self._decolor = lambda s: s

    def format_help(self) -> str:
        import os
        import sys

        if self._explicit_width is None:
            try:
                term_cols = os.get_terminal_size().columns
            except OSError:
                term_cols = 80
            cols = max(40, term_cols - 2)
            self._width = cols
            self._max_help_position = min(self._max_help_position, max(cols - 20, self._indent_increment * 2))
        if (
            getattr(self, "_lazy_color", False)
            and hasattr(argparse.HelpFormatter, "_set_color")
            and sys.stdout.isatty()
            and not os.environ.get("NO_COLOR")
        ):
            argparse.HelpFormatter._set_color(self, True)
        return super().format_help()


def attach_output_flags(parser: argparse.ArgumentParser, include_format: bool = True) -> None:
    """Attach -c/--compact (and optionally --format json|human) recursively across subparsers."""
    existing = getattr(parser, "_option_string_actions", {})
    if "--compact" not in existing and "-c" not in existing:
        parser.add_argument(
            "-c",
            "--compact",
            action="store_true",
            default=argparse.SUPPRESS,
            help="Emit token-minimized JSON",
        )
    if include_format and "--format" not in existing:
        parser.add_argument(
            "--format",
            default=argparse.SUPPRESS,
            choices=["json", "human"],
            help="Output format",
        )
    for act in getattr(parser, "_actions", []):
        if isinstance(act, argparse._SubParsersAction):
            for subp in act.choices.values():
                attach_output_flags(subp, include_format=include_format)


def peek_command_tokens(
    argv: Sequence[str],
    *,
    value_flags: AbstractSet[str] = frozenset({"--db", "--format"}),
) -> Tuple[Optional[str], Optional[str], bool]:
    """Identify the primary subcommand, optional nested subcommand, and top-level help intent."""
    cmd_token: Optional[str] = None
    sub_token: Optional[str] = None
    top_help = False
    skip_next = False

    for raw_tok in argv:
        tok = str(raw_tok)
        if skip_next:
            skip_next = False
            continue
        if tok == "--":
            break
        if tok in ("-h", "--help"):
            if cmd_token is None:
                top_help = True
            continue
        if tok.startswith("-"):
            if "=" not in tok and tok in value_flags:
                skip_next = True
            continue
        if cmd_token is None:
            cmd_token = tok
        elif sub_token is None:
            sub_token = tok
            break

    return cmd_token, sub_token, top_help


def add_nested_subparsers(
    parent_parser: argparse.ArgumentParser,
    *,
    dest: str,
    nested_specs: Mapping[str, Tuple[str, NestedBuilder]],
    sub_hint: Optional[str],
) -> None:
    """Register only the invoked nested subparser when targeted, or all nested subparsers for help."""
    sub = parent_parser.add_subparsers(dest=dest, required=True, prog=parent_parser.prog)
    if sub_hint is not None and sub_hint in nested_specs:
        help_text, builder = nested_specs[sub_hint]
        kw: dict[str, Any] = {"formatter_class": _LazyHelpFormatter, "prog": f"{parent_parser.prog} {sub_hint}"}
        if help_text:
            kw["help"] = help_text
        sp = sub.add_parser(sub_hint, **kw)
        builder(sp)
        return
    for name, (help_text, builder) in nested_specs.items():
        kw = {"formatter_class": _LazyHelpFormatter, "prog": f"{parent_parser.prog} {name}"}
        if help_text:
            kw["help"] = help_text
        sp = sub.add_parser(name, **kw)
        builder(sp)


def parse_lazy_cli(
    *,
    prog: str,
    description: str,
    command_specs: Mapping[str, Tuple[str, SubparserBuilder]],
    root_flags_fn: Optional[Callable[[argparse.ArgumentParser], None]] = None,
    value_flags: AbstractSet[str] = frozenset({"--db", "--format"}),
    include_format: bool = True,
    argv: Optional[Sequence[str]] = None,
) -> argparse.Namespace:
    """Parse CLI arguments building only the targeted subcommand parser unless help/unknown fallback."""
    import sys

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    cmd_tok, sub_tok, top_help = peek_command_tokens(raw_argv, value_flags=value_flags)

    parser = argparse.ArgumentParser(prog=prog, description=description, formatter_class=_LazyHelpFormatter)
    if root_flags_fn is not None:
        root_flags_fn(parser)
    sub = parser.add_subparsers(dest="cmd", required=True, prog=prog)

    if not top_help and cmd_tok is not None and cmd_tok in command_specs:
        help_text, builder = command_specs[cmd_tok]
        kw: dict[str, Any] = {"formatter_class": _LazyHelpFormatter, "prog": f"{prog} {cmd_tok}"}
        if help_text:
            kw["help"] = help_text
        sp = sub.add_parser(cmd_tok, **kw)
        builder(sp, sub_tok)
    else:
        for name, (help_text, builder) in command_specs.items():
            kw = {"formatter_class": _LazyHelpFormatter, "prog": f"{prog} {name}"}
            if help_text:
                kw["help"] = help_text
            sp = sub.add_parser(name, **kw)
            builder(sp, None)

    attach_output_flags(parser, include_format=include_format)
    return parser.parse_args(raw_argv)


def bind_required_spec(
    handler: Any,
    *,
    with_project_terms: bool = False,
) -> Any:
    """Return a tiny standard subparser configurator adding `--spec` (and optional `--project-terms`)."""

    def _cfg(p: argparse.ArgumentParser) -> None:
        p.add_argument("--spec", required=True)
        if with_project_terms:
            p.add_argument("--project-terms", default="")
        p.set_defaults(func=handler)

    return _cfg


def cli_entry(main_fn: Any, schema_version: Optional[str] = None) -> int:
    """Run a CLI main function as a subprocess entrypoint, failing closed as JSON on SQLite/OS errors."""
    import _sqlite3
    import sys

    try:
        return int(main_fn())
    except (_sqlite3.Error, OSError, ValueError) as exc:
        import json

        payload: dict[str, Any] = {
            "ok": False,
            "valid": False,
            "error": str(exc),
            "is_authorization_grant": False,
        }
        if schema_version is not None:
            payload["schema_version"] = schema_version
        sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
        return 1

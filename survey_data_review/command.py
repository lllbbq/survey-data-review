"""What both command lines share: settings, loading, messages, and writing files.

Every command returns one JSON object. ``run`` prints it and sets the exit code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import fields
from pathlib import Path

import pandas as pd

from . import __version__, guides
from .cli_texts import TEXT
from .i18n import LANGUAGES, Message, Problem, pick
from .reading import (
    DELIMITERS, ENCODINGS, EXTENSIONS, THOUSANDS, ImportOptions, Survey, extension_of, list_sheets, read_survey,
)
from .review import ReviewOptions

OUTPUT_VERSION = 1
ROW_LIMIT = 200
EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_CONFIRM = 0, 1, 2, 3
Result = dict[str, object]


class CommandError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = EXIT_ERROR) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise CommandError("usage", message, EXIT_USAGE)


def say(code: str, lang: str, **values: object) -> str:
    return pick(TEXT[code], lang).format(**values)


def fail(code: str, lang: str, **values: object) -> CommandError:
    return CommandError(code, say(code, lang, **values))


def warn(code: str, lang: str, **values: object) -> dict[str, object]:
    return {"code": code, "message": say(code, lang, **values)}


def known_error(exc: Exception, lang: str) -> CommandError:
    """Pass on this program's own messages; others could quote an answer."""
    if isinstance(exc, Problem):
        return CommandError("invalid_input", exc.message.told("zh" if lang.startswith("zh") else "en"))
    return fail("unreadable", lang, kind=type(exc).__name__)


# JSON


def plain(value: object, lang: str = "zh") -> object:
    """Make a value valid JSON; missing and infinite numbers become null."""
    if isinstance(value, dict):
        return {str(key): plain(item, lang) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item, lang) for item in value]
    if isinstance(value, Message):
        return value.told(lang)
    if value is None or isinstance(value, (str, bool)):
        return value
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return int(value) if value.is_integer() and abs(value) < 2**53 else value
    if isinstance(value, int):
        return value
    return None if pd.isna(value) else str(value)


def dump(value: object, pretty: bool = True, lang: str = "zh") -> str:
    layout = {"indent": 2} if pretty else {"separators": (",", ":")}
    return json.dumps(plain(value, lang), ensure_ascii=False, **layout)


# Settings


def read_config(path: str | None, lang: str) -> dict[str, dict[str, object]]:
    if path is None:
        return {"import": {}, "review": {}}
    try:
        loaded = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise fail("file_not_found", lang, path=path) from None
    except (OSError, ValueError):
        raise fail("bad_config", lang, reason="JSON") from None
    allowed = {"import": {item.name for item in fields(ImportOptions)}, "review": {item.name for item in fields(ReviewOptions)}}
    if not isinstance(loaded, dict):
        raise fail("bad_config", lang, reason="JSON object")
    unknown = [key for key in loaded if key not in allowed]
    for section, names in allowed.items():
        values = loaded.setdefault(section, {})
        if not isinstance(values, dict):
            raise fail("bad_config", lang, reason=section)
        unknown += [f"{section}.{key}" for key in values if key not in names]
    if unknown:
        raise fail("bad_config", lang, reason=", ".join(unknown))
    return loaded


def check_number(value: object, name: str, low: float, high: float, lang: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise fail("bad_config", lang, reason=f"{name}: {low:g}-{high:g}")


def import_options(args: argparse.Namespace, config: dict) -> ImportOptions:
    """Settings from --config, overridden by options on the command line."""
    given = {item.name: getattr(args, item.name) for item in fields(ImportOptions)}
    options = ImportOptions(**{**config["import"], **{name: value for name, value in given.items() if value is not None}})
    # A config file written by hand may say null or UTF-8.
    options.encoding = str(options.encoding or "auto").casefold()
    options.thousands_mark = options.thousands_mark or "none"
    for name, high in (("header_row", 1_048_576), ("header_rows", 2)):
        check_number(getattr(options, name), name, 1, high, args.lang)
        if not isinstance(getattr(options, name), int):
            raise fail("bad_config", args.lang, reason=name)
    for name, choices in (
        ("encoding", ENCODINGS), ("delimiter", DELIMITERS), ("decimal_mark", (".", ",")), ("thousands_mark", THOUSANDS),
    ):
        if getattr(options, name) not in choices:
            raise fail("bad_config", args.lang, reason=f"{name}: {', '.join(choices)}")
    return options


def read_bytes(path: str, lang: str) -> bytes:
    if not Path(path).is_file():
        raise fail("file_not_found", lang, path=path)
    return Path(path).read_bytes()


def load(args: argparse.Namespace, config: dict) -> tuple[Survey, bytes, list[Result]]:
    lang, name = args.lang, Path(args.file).name
    content, extension = read_bytes(args.file, lang), extension_of(args.file)
    if extension.lstrip(".") not in EXTENSIONS:
        raise fail("unsupported", lang, extension=extension or name)
    options, warnings = import_options(args, config), []
    try:
        if sheets := list_sheets(name, content):
            if options.sheet is None:
                options.sheet = sheets[0]
                if len(sheets) > 1:
                    warnings.append(warn("first_sheet", lang, sheet=sheets[0], sheets=", ".join(sheets)))
            if options.sheet not in sheets:
                raise fail("unknown_sheet", lang, sheet=options.sheet, sheets=", ".join(sheets))
        survey = read_survey(name, content, options)
    except CommandError:
        raise
    except Exception as exc:
        raise known_error(exc, lang) from exc
    if survey.frame.empty:
        raise fail("no_rows", lang)
    if survey.second_header_likely:
        warnings.append(warn("second_header", lang))
    return survey, content, warnings


def open_record(args: argparse.Namespace) -> tuple[Path, dict]:
    source_hash = hashlib.sha256(read_bytes(args.file, args.lang)).hexdigest()
    return Path(args.file), guides.load_record(Path(args.file), source_hash)


# Files


def write_new(path: str, content: bytes, lang: str) -> None:
    try:
        with Path(path).open("xb") as handle:
            handle.write(content)
    except FileExistsError:
        raise fail("draft_exists", lang, path=path) from None


def check_target(target: Path, lang: str) -> None:
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise fail("output_exists", lang, path=str(target))


def list_files(files: dict[str, bytes], roles: dict[str, str]) -> list[dict[str, object]]:
    return [
        {
            "path": name,
            "description": roles[name],
            "contains_individual_answers": name.startswith("analysis_data"),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for name, data in files.items()
    ]


def write_folder(target: Path, files: dict[str, bytes]) -> None:
    # Write beside the target first, so a failure never leaves half a package.
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".survey-build-", dir=target.parent))
    try:
        for name, data in files.items():
            (staging / name).write_bytes(data)
        if target.exists():
            target.rmdir()
        staging.rename(target)
        target.chmod(0o755)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


# Arguments and running


def import_arguments() -> Parser:
    """How to read a data file; the design tool uses the same options."""
    shared = Parser(add_help=False)
    shared.add_argument("file", help="CSV, Excel, ODS, SPSS, Stata, SAS, or JSON file")
    shared.add_argument("--lang", choices=list(LANGUAGES), default="zh", help="language of the report and tables; messages are in Chinese or English")
    shared.add_argument("--config", help="run_config.json from an earlier build; options here override it")
    shared.add_argument("--pretty", action="store_true", help="indent the JSON for people")
    source = shared.add_argument_group("import")
    source.add_argument("--sheet")
    source.add_argument("--encoding", type=str.casefold, choices=list(ENCODINGS))
    source.add_argument("--delimiter", choices=list(DELIMITERS))
    source.add_argument("--header-row", type=int, help="spreadsheet row that holds the names")
    source.add_argument("--header-rows", type=int, choices=(1, 2), help="2 for SurveyMonkey-style headers")
    source.add_argument("--decimal-mark", choices=(".", ","))
    source.add_argument("--thousands-mark", choices=list(THOUSANDS))
    return shared


def run(make: Callable[[], Parser], argv: list[str] | None = None) -> int:
    # Windows consoles often default to CP949 or CP950, which cannot hold every answer.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    command, lang, exit_code = None, "zh", EXIT_ERROR
    try:
        args = make().parse_args(argv)
        command, lang = args.command, args.lang
        result = args.run(args)
        exit_code = {"needs_confirmation": EXIT_CONFIRM, "not_ready": EXIT_ERROR, "failed": EXIT_ERROR}.get(
            str(result["status"]), EXIT_OK
        )
    except CommandError as exc:
        result, exit_code = _error(exc.code, str(exc)), exc.exit_code
    except guides.GuideError as exc:
        result = _error(exc.code, say(exc.code, lang, **exc.values))
    except OSError as exc:
        result = _error("file_access", f"{exc.strerror}: {exc.filename}")
    except Exception as exc:
        # The text of an unexpected error could quote an answer, so only name its type.
        result = _error("unexpected", type(exc).__name__)
    head = {"output_version": OUTPUT_VERSION, "tool_version": __version__, "command": command}
    pretty = "--pretty" in (sys.argv[1:] if argv is None else argv)
    print(dump({**head, **result}, pretty, lang))
    return exit_code


def _error(code: str, message: str) -> Result:
    return {"status": "error", "error": {"code": code, "message": message}}

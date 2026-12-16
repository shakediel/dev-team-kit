"""Helpers for the tests that hold the kit's documents to its tools."""

import contextlib
import io
import re
import shlex
from pathlib import Path
from typing import Iterable, List, Tuple

#: `python -m devteam ...` up to the end of a code span or a line. A trailing backslash joins lines first.
_COMMAND = re.compile(r"python -m devteam\b[^`\n]*")
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_IMAGE = re.compile(r'\b(?:src|srcset)="([^"\s]+)"')


def documented_commands(paths: Iterable[Path]) -> List[Tuple[Path, List[str]]]:
    """Every ``python -m devteam ...`` a document shows, as its argument list after ``devteam``.

    A usage synopsis (it carries ``[`` or ``|``) is not an invocation and is passed over, and so is a bare
    mention of the package with no command after it.
    """
    found = []
    for path in paths:
        text = re.sub(r"\\\n\s*", " ", Path(path).read_text(encoding="utf-8"))
        for match in _COMMAND.finditer(text):
            command = match.group(0).strip().rstrip(".,;:")
            if "[" in command or "|" in command:
                continue
            args = shlex.split(command)[3:]
            if args:
                found.append((Path(path), args))
    return found


def parse_error(parser, args: List[str]) -> str:
    """``""`` when ``args`` parse; otherwise argparse's message. A bare command name (``map``,
    ``track check``) is a mention, not an invocation, and counts as parsing."""
    names = {"check", "roster", "map", "track", "check-all"}
    if args and args[0] in names and (len(args) == 1 or args == ["track", "check"]):
        return ""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            parser.parse_args(args)
    except SystemExit:
        return err.getvalue().strip().splitlines()[-1] if err.getvalue().strip() else "exit"
    return ""


def relative_links(path: Path) -> List[str]:
    """Every markdown link target in ``path`` that points into the repository (no scheme, no bare anchor),
    without its ``#anchor``."""
    targets = []
    for target in _LINK.findall(Path(path).read_text(encoding="utf-8")):
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        targets.append(target.split("#", 1)[0])
    return targets


def image_sources(path: Path) -> List[str]:
    """Every image a document shows through HTML (`<img src>`, `<source srcset>`) that points into the
    repository."""
    return [t for t in _IMAGE.findall(Path(path).read_text(encoding="utf-8")) if not re.match(r"^[a-z]+:", t)]

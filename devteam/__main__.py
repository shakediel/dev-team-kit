"""The devteam command line.

    python -m devteam check <charter>            the storyline parses, the design reads sit above the map,
                                                 and the reviews sit below the code and above the merge
    python -m devteam roster [agents_dir]        each agent file's grant matches its devteam.toml entry
    python -m devteam map --task T --phase P --charter C (--base B [--branch BR] | --delta-file F)
                                                 render the dev map receipt
    python -m devteam track check <page>         a track page's data block is one the page can draw
    python -m devteam imports                    today's imports between the watched modules, printed as
                                                 [map.may_import] rules: the starting table for the rules
    python -m devteam architecture               redraw the architecture file's module map from
                                                 [map.may_import]
    python -m devteam check-all                  all of the above, over the configured folders, for CI,
                                                 with the imports held to [map.may_import], the
                                                 architecture file present and its module map
                                                 matching the rules

Every command but ``track check`` reads ``devteam.toml`` from the current folder, or from ``--config``.
Paths given on the command line resolve against the current folder; paths inside ``devteam.toml``
resolve against the folder that contains it.

Exit codes: 0 clean, 1 problems found, 2 the command could not run (a broken config, a missing file, a
bad git ref). A problem is a finding about your records; a 2 is a finding about the run.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from devteam.architecture import BlockError, block_matches, dependency_block, replace_block
from devteam.checks import design_read_problems, review_problems, roster_problems
from devteam.config import Config, ConfigError, load_config, read_text
from devteam.devmap import (DepGraph, DevMapError, charter_label, git_delta, git_dep_graph, import_breaches,
                            read_delta_file, receipt_path, render_map, source_prefix, tree_dep_graph,
                            write_receipt)
from devteam.storyline import StorylineError, parse_storyline
from devteam.track import page_code_problems, track_problems


class _CannotRun(Exception):
    """The command cannot run; exit 2 with this one-line message."""


def build_parser() -> argparse.ArgumentParser:
    config = argparse.ArgumentParser(add_help=False)
    config.add_argument("--config", default="devteam.toml",
                        help="path to devteam.toml (default: ./devteam.toml)")

    parser = argparse.ArgumentParser(prog="python -m devteam",
                                     description="Checks and receipts for a seven-seat AI dev team.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    check = sub.add_parser("check", parents=[config], help="check one charter's storyline, design reads and reviews")
    check.add_argument("charter", help="path to the charter (markdown with a storyline table)")

    roster = sub.add_parser("roster", parents=[config], help="hold the agent files to the roster")
    roster.add_argument("agents_dir", nargs="?", help="agents folder (default: [paths].agents)")

    map_cmd = sub.add_parser("map", parents=[config], help="render a task's dev map receipt")
    map_cmd.add_argument("--task", required=True, help="the task's label, e.g. T6")
    map_cmd.add_argument("--phase", required=True, help="the storyline step it is rendered at, e.g. pr")
    map_cmd.add_argument("--charter", required=True, help="path to the task's charter")
    source = map_cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--base", help="the git ref the task started from")
    source.add_argument("--delta-file", help="a recorded delta (JSON) instead of git; modules are read from disk")
    map_cmd.add_argument("--branch", default="HEAD", help="the git ref to compare against (default HEAD)")
    out = map_cmd.add_mutually_exclusive_group()
    out.add_argument("--out", help="output path (default: <dev_maps>/<task>-<phase>.md)")
    out.add_argument("--stdout", action="store_true", help="write the receipt to stdout, not to a file")
    map_cmd.add_argument("--note", action="append", default=[], dest="notes",
                         help="a note for the receipt's Notes section; repeatable")

    track = sub.add_parser("track", help="track page commands")
    track_sub = track.add_subparsers(dest="track_command", required=True, metavar="track_command")
    track_check = track_sub.add_parser("check", help="check one track page's data block")
    track_check.add_argument("page", help="path to the track page (.html)")

    sub.add_parser("imports", parents=[config],
                   help="print today's imports between the watched modules as [map.may_import] rules")
    sub.add_parser("architecture", parents=[config],
                   help="redraw the architecture file's module map from [map.may_import]")
    sub.add_parser("check-all", parents=[config],
                   help="every charter, the roster, every track page, the import rules and the "
                        "architecture file's module map, in one pass")
    return parser


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _load(args) -> Config:
    try:
        return load_config(args.config)
    except ConfigError as err:
        if "not found" in str(err):
            raise _CannotRun(f"{err}; run from the folder that contains devteam.toml, or pass --config <path>")
        raise _CannotRun(str(err))


def _read(path: Path) -> str:
    try:
        return read_text(Path(path), error=_CannotRun)
    except OSError as err:
        raise _CannotRun(f"cannot read {path}: {err.strerror or err}") from None


def _listed(folder: Path, suffix: str) -> list:
    """The entries of ``folder`` whose extension is ``suffix`` in any case, on every platform: glob minds case
    on Linux and not on Windows. An entry that is no readable file stays in, so reading it fails loudly, not
    as a smaller count; a folder that cannot be listed cannot be checked."""
    try:
        return sorted(p for p in folder.iterdir() if p.suffix.lower() == suffix)
    except OSError as err:
        raise _CannotRun(f"cannot read {_shown(folder, Path.cwd())}: {err.strerror or err}") from None


def _shown(path: Path, base: Path) -> str:
    """``path`` relative to ``base`` when it is under it, posix either way."""
    try:
        return Path(path).resolve().relative_to(Path(base).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _charter_problems(text: str, config: Config) -> List[str]:
    """The storyline's problems: its grammar, its design reads and its reviews."""
    try:
        storyline = parse_storyline(text, config)
    except StorylineError as err:
        return [str(err)]
    return design_read_problems(storyline, config) + review_problems(storyline, config)


# --- the commands ----------------------------------------------------------------------------------

def _check(args) -> int:
    config = _load(args)
    name = args.charter
    problems = _charter_problems(_read(Path(args.charter)), config)
    for problem in problems:
        print(f"{name}: {problem}")
    if problems:
        return 1
    reads = ", ".join(config.design_reads) or "none configured"
    reviews = ", ".join(config.reviews) or "none configured"
    print(f"{name}: storyline parses; design reads in place ({reads}); reviews in place ({reviews})")
    return 0


def _roster_report(config: Config, agents_dir: Optional[Path]) -> List[str]:
    directory = Path(agents_dir) if agents_dir else config.resolve(config.paths.agents)
    if not directory.is_dir():
        # A problem, not a note: a mistyped [paths].agents must not switch the guard off with CI green.
        print(f"roster: folder {_shown(directory, Path.cwd())} not found, 0 checked")
        return [f"agents folder {_shown(directory, Path.cwd())} not found"]
    listed = _listed(directory, ".md")
    problems = roster_problems(config, directory)
    for problem in problems:
        print(f"roster: {problem}")
    files = sum(1 for p in listed if p.stem in config.seats)
    print(f"roster: {_plural(len(config.seats), 'seat')}, {_plural(files, 'agent file')}, "
          f"{_plural(len(problems), 'problem')}")
    return problems


def _roster(args) -> int:
    config = _load(args)
    if args.agents_dir and not Path(args.agents_dir).is_dir():
        raise _CannotRun(f"agents folder {args.agents_dir} not found")
    return 1 if _roster_report(config, args.agents_dir) else 0


def _git_top(root: Path) -> Path:
    top = _git_top_or_none(root)
    if top is None:
        raise _CannotRun(f"{root} is not inside a git repository; use --delta-file to render without git")
    return top


def _git_top_or_none(root: Path) -> Optional[Path]:
    try:
        run = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True)
    except FileNotFoundError:
        raise _CannotRun("git is not on PATH; install it, or render from a recorded delta with --delta-file") from None
    return Path(run.stdout.decode("utf-8").strip()) if run.returncode == 0 else None


def _map(args) -> int:
    config = _load(args)
    charter = Path(args.charter)
    try:
        storyline = parse_storyline(_read(charter), config)
    except StorylineError as err:
        print(f"{args.charter}: {err}")
        print("no receipt written: the charter's storyline must parse first")
        return 1
    universe = config.map.universe
    if args.delta_file:
        top = None
        delta = read_delta_file(Path(args.delta_file))
        prefix = source_prefix(config, None)
        graph = tree_dep_graph(config.root, prefix, delta.branch, universe) if universe else None
    else:
        top = _git_top(config.root)
        prefix = source_prefix(config, top)
        delta = git_delta(args.base, args.branch, top)
        graph = git_dep_graph(delta.branch, top, prefix, universe) if universe else None
    text = render_map(config=config, task=args.task, phase=args.phase,
                      charter_path=charter_label(charter, config, top), storyline=storyline, delta=delta,
                      graph=graph, source_prefix=prefix, notes=tuple(args.notes))
    if args.stdout:
        sys.stdout.flush()
        sys.stdout.buffer.write(text.encode("utf-8"))     # bytes: no newline translation, no codec surprise
        sys.stdout.buffer.flush()
        return 0
    path = Path(args.out) if args.out else receipt_path(config, args.task, args.phase)
    write_receipt(path, text)
    print(f"wrote {_shown(path, Path.cwd())}")
    return 0


def _track_check(args) -> int:
    page = Path(args.page)
    text = _read(page)
    problems = track_problems(text)
    for problem in problems:
        print(f"{args.page}: {problem}")
    if problems:
        return 1
    print(f"{args.page}: clean")
    return 0


def _check_all(args) -> int:
    config = _load(args)
    total = 0

    charters = config.resolve(config.paths.charters)
    if charters.is_dir():
        files = _listed(charters, ".md")
        found = 0
        for path in files:
            for problem in _charter_problems(_read(path), config):
                print(f"{_shown(path, Path.cwd())}: {problem}")
                found += 1
        print(f"charters: {len(files)} checked, {_plural(found, 'problem')}")
        total += found
    else:
        # A problem, not a note: a mistyped [paths].charters must not switch the checks off with CI green.
        print(f"charters: folder {_shown(charters, Path.cwd())} not found, 0 checked")
        total += 1

    total += len(_roster_report(config, None))

    tracks = config.resolve(config.paths.tracks)
    if tracks.is_dir():
        pages = {path.name: _read(path) for path in _listed(tracks, ".html")}
        found = 0
        for name, text in pages.items():
            for problem in track_problems(text):
                print(f"{_shown(tracks / name, Path.cwd())}: {problem}")
                found += 1
        for problem in page_code_problems(pages):
            print(f"{_shown(tracks, Path.cwd())}/{problem}")
            found += 1
        print(f"tracks: {_plural(len(pages), 'page')}, {_plural(found, 'problem')}")
        total += found
    else:
        # A problem, not a note: setup creates the folder, so a missing one is a mistyped [paths].tracks.
        print(f"tracks: folder {_shown(tracks, Path.cwd())} not found, 0 checked")
        total += 1

    architecture = config.resolve(config.paths.architecture)
    if not architecture.is_file():
        # A problem: the architect reads it first at every design and every conformance pass.
        print(f"architecture: {_shown(architecture, Path.cwd())} not found; start it from the kit's "
              f"templates/architecture.md")
        total += 1
    else:
        total += _map_report(config, architecture)

    total += _imports_report(config)

    print("check-all: " + ("clean" if total == 0 else f"{_plural(total, 'problem')} found"))
    return 1 if total else 0


def _map_report(config: Config, architecture: Path) -> int:
    """Print whether the architecture file's module map matches ``[map.may_import]``; 1 if it does not.

    With no rules, nothing is asked of a file without markers, and a file with them must hold an empty map: a
    drawing of rules that were removed is stale, and nothing else would say so."""
    shown = _shown(architecture, Path.cwd())
    rules = config.map.may_import
    block = dependency_block(config.map.universe, rules)
    try:
        matches = block_matches(_read(architecture), block)
    except BlockError as err:
        if not rules:
            return 0
        print(f"architecture: {shown}: {err}")
        return 1
    if matches:
        if rules:
            print("architecture: the module map matches [map.may_import]")
        return 0
    what = "does not match [map.may_import]" if rules else "draws rules [map.may_import] no longer has"
    print(f"architecture: the module map in {shown} {what}; run python -m devteam architecture")
    return 1


def _architecture(args) -> int:
    config = _load(args)
    rules = config.map.may_import
    path = config.resolve(config.paths.architecture)
    shown = _shown(path, Path.cwd())
    if not path.is_file():
        raise _CannotRun(f"{shown} not found; start it from the kit's templates/architecture.md")
    raw = path.read_bytes()
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    text = _read(path)
    newline = "\r\n" if "\r\n" in text else "\n"
    try:
        drawn = replace_block(text, dependency_block(config.map.universe, rules, newline))
    except BlockError as err:
        raise _CannotRun(f"{shown}: {err}") from None
    if drawn != text:
        path.write_bytes(bom + drawn.encode("utf-8"))
    if not rules:
        done = "emptied the module map in " + shown if drawn != text else \
            f"the module map in {shown} stays empty"
        print(f"architecture: no rules in [map.may_import]; {done}")
    elif drawn != text:
        print(f"architecture: drew the module map in {shown}")
    else:
        print(f"architecture: the module map in {shown} already matches [map.may_import]")
    return 0


def _import_graph(config: Config) -> DepGraph:
    """Today's imports between the watched modules, read from the files under ``[map].source_root``."""
    return tree_dep_graph(config.resolve(config.map.source_root), "", "the working tree", config.map.universe)


def _imports_report(config: Config) -> int:
    """Print each import ``[map].may_import`` does not allow, and a summary line; return the count."""
    if not config.map.universe:
        print("imports: no modules in [map].universe, 0 checked")
        return 0
    if not config.map.may_import:
        print("imports: no rules in [map].may_import, 0 checked")
        return 0
    try:
        graph = _import_graph(config)
    except (DevMapError, OSError) as err:
        # One area that cannot be read is one problem: the other areas' findings and the summary still print.
        print(f"imports: cannot build the import graph: {getattr(err, 'strerror', None) or err}")
        return 1
    breaches = import_breaches(graph, config.map.may_import)
    source = _shown(config.resolve(config.map.source_root), Path.cwd())
    for edge in breaches:
        print(f"{source}: {edge.source} imports {edge.target}, which [map].may_import does not allow")
    print(f"imports: {_plural(len(graph.nodes), 'watched module')}, {_plural(len(graph.edges), 'import')}, "
          f"{len(breaches)} outside [map].may_import")
    return len(breaches)


def _imports(args) -> int:
    config = _load(args)
    if not config.map.universe:
        raise _CannotRun("no modules in [map].universe: declare the modules to watch, then print their "
                         "imports")
    graph = _import_graph(config)
    allowed = {module: [] for module in graph.nodes}
    for edge in graph.edges:
        allowed[edge.source].append(edge.target)
    print("# Today's imports between the watched modules, as rules, so check-all passes on them as they are.")
    print("# Say why each exists in the architecture file. One the design does not want stays here, logged")
    print("# there as a known breach, until a task removes the import and its rule.")
    print("[map.may_import]")
    for module in sorted(allowed):
        targets = ", ".join(f'"{target}"' for target in sorted(allowed[module]))
        print(f'"{module}" = [{targets}]')
    return 0


_COMMANDS = {"check": _check, "roster": _roster, "map": _map, "imports": _imports,
             "architecture": _architecture, "check-all": _check_all}


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")      # a console that cannot show a character
    args = build_parser().parse_args(argv)
    try:
        if args.command == "track":
            return _track_check(args)
        return _COMMANDS[args.command](args)
    except (_CannotRun, ConfigError, DevMapError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

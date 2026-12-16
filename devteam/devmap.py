"""The dev map: a task's architecture receipt, rendered to ``<dev_maps>/<task>-<phase>.md``.

The receipt is the channel between the team and the owner. The architect renders it before
implementation starts, so the owner can say whether the shape of the change is right while changing it
is still cheap, and again at pull-request time, when the change exists and its imports can be read.

Its panels:

* **Loop**: every configured step crossed against the storyline: declared, SKIPPED with its recorded
  reason, or ABSENT.
* **Changes**: every path added, modified or deleted between two refs.
* **Modules**: the Python import graph over a declared module universe, as Mermaid, plus a rot guard
  naming the changed modules the universe does not watch.
* **Project panel**: an optional panel of the project's own, named in ``[map].panel``.

**Design rules.**

* **Structure only, and deterministic.** Names, counts and shapes; never a value read at run time and
  never a timestamp. Two runs over the same inputs give byte-identical files, so a diff in a committed
  receipt is a real change.
* **Verdicts are words.** Every status is ``"<WORD> (<detail>)"`` with exactly one word from
  :data:`VERDICTS`. A bare ``0`` reads as "not measured" to half its readers; ``NONE (0 files)`` cannot.
* **Unknown is not zero.** What was not measured says ``UNMEASURED``, never an empty table that looks
  like a clean result.
* **Refuse rather than degrade.** An input that cannot be read raises :class:`DevMapError`, because
  every degradation available here would render as a finding.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from devteam.config import Config, read_text
from devteam.storyline import SKIPPED, Storyline


@dataclass(frozen=True)
class Panel:
    """One panel of the receipt: its key, and the title that opens its heading."""

    key: str
    title: str


#: The receipt's panels, in order. Each title opens exactly one ``## `` heading; a test holds the
#: rendered receipt to this tuple in both directions, so a panel cannot be added or dropped silently.
PANELS: Tuple[Panel, ...] = (
    Panel("loop", "Loop"),
    Panel("changes", "Changes"),
    Panel("modules", "Modules"),
    Panel("project", "Project panel"),
)

#: Measured, and there are zero instances. Distinct from a bare ``0``, which reads as "not measured".
NONE = "NONE"
#: Measured, and there is at least one instance.
PRESENT = "PRESENT"
#: **Not** measured: the input the status would be computed from is absent. A different fact from a
#: measurement that came back empty.
UNMEASURED = "UNMEASURED"
#: The closed set. Every status this module emits contains exactly one of them.
VERDICTS: Tuple[str, ...] = (NONE, PRESENT, UNMEASURED)

#: "Nothing recorded in this cell", spelled rather than left blank, because a blank reads as an oversight.
NIL = "·"

#: ``git diff --name-status`` codes, spelled out. An unrecognised code raises: ``U`` (unmerged) cannot
#: occur on a two-ref diff, so seeing one means the command did not do what this module thinks it did.
_CHANGES = {"A": "added", "C": "copied", "D": "deleted", "M": "modified", "R": "renamed", "T": "typechange"}
CHANGE_WORDS: Tuple[str, ...] = tuple(sorted(_CHANGES.values()))

#: How a rename's two paths share one display cell. A constant, because the rot guard splits on it again:
#: a renamed path is *two* changed paths.
RENAME_SEP = " -> "


class DevMapError(RuntimeError):
    """The receipt could not read something it needs, and will not guess at it."""


def verdict(word: str, detail: str) -> str:
    """``"<WORD> (<detail>)"``. For a project panel to use, so its statuses read like the rest."""
    if word not in VERDICTS:
        raise ValueError(f"{word!r} is not one of {', '.join(VERDICTS)}")
    return f"{word} ({detail})"


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


# --- the loop panel --------------------------------------------------------------------------------

def render_loop(storyline: Storyline, config: Config) -> str:
    """Every configured step crossed against the storyline, in config order.

    The rows come from ``devteam.toml``, never from the charter, so a step the charter forgot still gets
    a row. This is not a copy of the storyline table: it is keyed by *loop step*, one row per
    obligation, whatever the charter called its own steps.
    """
    by_step: Dict[str, List[str]] = {step.id: [] for step in config.steps}
    for row in storyline.rows:
        for step_id in row.loop_steps:
            by_step[step_id].append(row.step)
    lines = ["## Loop", "",
             "| Loop step | Owner | Loop-step state | Storyline rows | Recorded reason |",
             "|---|---|---|---|---|"]
    for step in config.steps:
        state = storyline.states[step.id]
        reason = storyline.reasons.get(step.id, "") if state == SKIPPED else ""
        owners = ", ".join(f"`{owner}`" for owner in step.owners)
        rows = ", ".join(by_step[step.id]) or NIL
        lines.append(f"| `{step.id}` | {owners} | {state} | {rows} | {reason or NIL} |")
    return "\n".join(lines) + "\n\n" + _LOOP_LEGEND + "\n"


_LOOP_LEGEND = """**How to read this.** One row per loop step in `devteam.toml`, never from the charter, so a step
the storyline forgot still gets a row. `declared` means at least one storyline row instantiates it.
`SKIPPED` means a row deliberately skipped it, and its recorded reason is in the last column. `ABSENT`
means **no row mentioned it at all**. The middle state is not a softer version of the last one: a
charter that turns one into the other has hidden a decision nobody made."""


# --- the changes panel ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Delta:
    """What changed between two refs. :attr:`base` and :attr:`branch` are **resolved** short SHAs, not
    the refs as typed: a committed receipt that says ``HEAD`` names nothing a month later."""

    base: str
    branch: str
    files: Tuple[Tuple[str, str], ...]         #: ``(change word, posix path)``, sorted by path


def delta_status(delta: Delta) -> str:
    """``NONE (0 files)`` or ``PRESENT (<n> files)``: the empty case is a word, because a blank panel is
    indistinguishable from a generator that fell over."""
    n = len(delta.files)
    return verdict(PRESENT if n else NONE, _plural(n, "file"))


def render_changes(delta: Delta) -> str:
    """Every changed path, uncurated: which files matter is the judgement the owner reads this for."""
    lines = [f"## Changes (`{delta.base}` → `{delta.branch}`)", "", f"**Delta:** {delta_status(delta)}", ""]
    if not delta.files:
        lines.append("**No change.** No file differs between these two refs.")
        return "\n".join(lines) + "\n"
    lines += ["| Change | Path |", "|---|---|"]
    lines += [f"| {change} | `{path}` |" for change, path in delta.files]
    return "\n".join(lines) + "\n"


#: How many characters of a commit's SHA a receipt names. Fixed here, never git's `--short`, whose
#: length follows each clone's `core.abbrev`: two clones would otherwise write two different receipts.
SHA_LENGTH = 12


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    except FileNotFoundError:
        raise DevMapError("git is not on PATH; install it, or render from a recorded delta with --delta-file") from None


def _git(repo: Path, *args: str) -> str:
    run = _run_git(repo, *args)
    if run.returncode != 0:
        raise DevMapError(f"git {' '.join(args)} failed: {run.stderr.decode('utf-8', 'replace').strip()}")
    return run.stdout.decode("utf-8", "replace")


def git_delta(base: str, branch: str, repo: Path) -> Delta:
    """The delta between two refs, from ``git diff --name-status``. Paths are relative to the git
    toplevel, and renames are detected explicitly so the result does not depend on local git config."""
    base_full = _git(repo, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
    branch_full = _git(repo, "rev-parse", "--verify", f"{branch}^{{commit}}").strip()
    base_sha, branch_sha = base_full[:SHA_LENGTH], branch_full[:SHA_LENGTH]
    out = _git(repo, "diff", "--name-status", "-z", "-M", f"{base_full}..{branch_full}")
    fields = out.split("\0")
    files: List[Tuple[str, str]] = []
    i = 0
    while i < len(fields) and fields[i]:
        code = fields[i][:1]
        if code not in _CHANGES:
            raise DevMapError(f"unrecognised git status {fields[i]!r}")
        if code in "RC":
            files.append((_CHANGES[code], fields[i + 1] + RENAME_SEP + fields[i + 2]))
            i += 3
        else:
            files.append((_CHANGES[code], fields[i + 1]))
            i += 2
    return Delta(base=base_sha, branch=branch_sha, files=tuple(sorted(files, key=lambda pair: pair[1])))


def read_delta_file(path: Path) -> Delta:
    """A recorded delta: ``{"base": ..., "branch": ..., "files": [[change, path], ...]}``.

    For rendering a receipt without the git history it was measured on (the worked example's receipts
    re-render this way). Paths are posix and relative; a drive letter or a leading slash is refused, so
    no local path can reach a committed receipt.
    """
    path = Path(path)
    try:
        data = json.loads(read_text(path, error=DevMapError))
    except (OSError, json.JSONDecodeError) as err:
        raise DevMapError(f"{path.name}: cannot read the delta file: {err}") from None
    if not isinstance(data, dict):
        raise DevMapError(f"{path.name}: a delta file is a JSON object with base, branch and files")
    for key in ("base", "branch", "files"):
        if key not in data:
            raise DevMapError(f"{path.name}: missing {key!r}")
    if not all(isinstance(data[k], str) and data[k] for k in ("base", "branch")):
        raise DevMapError(f"{path.name}: base and branch must be non-empty strings")
    files = []
    for entry in data["files"] if isinstance(data["files"], list) else [None]:
        if not (isinstance(entry, list) and len(entry) == 2 and all(isinstance(e, str) for e in entry)):
            raise DevMapError(f"{path.name}: each entry of files must be [change, path], got {entry!r}")
        change, rel = entry
        if change not in CHANGE_WORDS:
            raise DevMapError(f"{path.name}: unknown change {change!r}; expected one of {', '.join(CHANGE_WORDS)}")
        if "\\" in rel or rel.startswith("/") or (len(rel) > 1 and rel[1] == ":"):
            raise DevMapError(f"{path.name}: {rel!r} must be a relative posix path")
        files.append((change, rel))
    return Delta(base=data["base"], branch=data["branch"], files=tuple(sorted(files, key=lambda p: p[1])))


# --- the modules panel -------------------------------------------------------------------------------

#: Mermaid's opening line; the one line of the block that is not a measurement.
MERMAID_HEADER = "flowchart TD"
SOLID_ARROW = "-->"
DEFERRED_ARROW = "-.->"
_INDENT = "    "


def mermaid_id(module: str) -> str:
    """A module's Mermaid node id: its dotted name behind ``m_``, so that no Mermaid keyword opens it. A bare
    name would do for most modules, but Mermaid reads ``graph.core``, ``end`` or ``click`` as keywords there,
    and GitHub then draws nothing at all. The node's label is the name itself. The dev map and the
    architecture file's module map both use it, so a module has one id in every drawing."""
    return "m_" + module

#: The modules panel's three limits. They render into its legend, because a reader who does not know
#: what an edge *means* will over-read every one of them.
DEP_LIMITS: Tuple[str, str, str] = (
    "**Static imports only.** Every `import` and `from ... import` statement is resolved to an absolute "
    "dotted module name (relative imports honoured), together with the packages Python loads on the way "
    "(importing `a.b.c` runs `a` and `a.b` first), and tested for membership in the declared universe. A "
    "module's own parent packages are not drawn: they are loaded whenever it runs. Dynamic loading (`importlib.import_module`, `__import__`, any string-named form) is invisible to "
    "this instrument, and no amount of building will change that.",
    "**Induced subgraph.** An edge from a universe member to a module *outside* the universe is not "
    "drawn; otherwise the diagram would grow with every library a module touches and stop diffing like "
    "a table. The universe is declared data, and the rot guard below names what this limit omits.",
    "**Structural classification only.** Solid versus dotted is the whole statement: an import in the "
    "module body is solid, an import with a function ancestor at any depth is deferred. *Why* a deferral "
    "exists is authored knowledge that lives in a comment, which this panel does not read.",
)


@dataclass(frozen=True)
class DepEdge:
    """``source`` imports ``target``. :attr:`deferred` classifies the *pair*: a pair reached by both a
    body-level and a function-level import is solid, because it binds at import time either way."""

    source: str
    target: str
    deferred: bool


@dataclass(frozen=True)
class DepGraph:
    """The induced subgraph over the universe at one ref. :attr:`nodes` is the whole universe, not only
    the modules that have edges: a member with no outgoing edge is a measurement, not a blank.
    :attr:`origin` says where the sources came from: ``"git"`` blobs at :attr:`ref`, or the
    ``"working tree"`` (a receipt rendered from a recorded delta)."""

    ref: str
    nodes: Tuple[str, ...]
    edges: Tuple[DepEdge, ...]
    origin: str


def module_paths(module: str, prefix: str) -> Tuple[str, str]:
    """The two files a dotted module can live in, posix: ``<prefix>/a/b.py`` and the package form
    ``<prefix>/a/b/__init__.py``. Posix on every platform, because they are fed to ``git``."""
    base = module.replace(".", "/")
    if prefix and prefix != ".":
        base = f"{prefix}/{base}"
    return f"{base}.py", f"{base}/__init__.py"


def _import_statements(node, deferred: bool = False):
    """Every ``Import``/``ImportFrom`` under ``node``, with whether it is deferred: a function ancestor
    at any depth defers. A module-body ``if``/``try`` runs at import time, and so does a class body."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child, deferred
            continue
        yield from _import_statements(
            child, deferred or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)))


def _resolved_targets(node, module: str, is_package: bool) -> List[str]:
    """Every absolute dotted name one import statement could be naming.

    One uniform rule, not a dispatch over spellings: resolve, then let universe membership decide. For a
    ``from`` import that means two candidates per name, the resolved module itself and the module plus
    the imported name, because which of them is a module is not decidable from source.
    """
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.level:
        package = module.split(".") if is_package else module.split(".")[:-1]
        keep = len(package) - (node.level - 1)
        if keep < 0:
            return []                              # walks past the root: an import that would not import
        base = ".".join(package[:keep] + ([node.module] if node.module else []))
    else:
        base = node.module or ""
    targets = [base] if base else []
    return targets + [f"{base}.{alias.name}" if base else alias.name for alias in node.names]


def _parents(name: str) -> Tuple[str, ...]:
    """The packages above a dotted name, outermost first: ``a.b.c`` -> ``("a", "a.b")``."""
    parts = name.split(".")
    return tuple(".".join(parts[:i]) for i in range(1, len(parts)))


def module_edges(source: str, module: str, universe: Sequence[str],
                 is_package: bool = False) -> Tuple[DepEdge, ...]:
    """The universe edges out of one module's source. Pure: text in, edges out.

    A ``SyntaxError`` propagates: a file that is present but cannot be parsed is not a state of the graph,
    and swallowing it would render the module as having no dependencies at all.
    """
    members = frozenset(universe)
    own = set(_parents(module)) | {module}          # already loaded whenever this module runs
    deferred_by_target: Dict[str, bool] = {}
    for node, deferred in _import_statements(ast.parse(source)):
        for named in _resolved_targets(node, module, is_package):
            # Importing `a.b.c` runs `a` and `a.b` first, so each package on the way is a dependency too.
            for target in (*_parents(named), named):
                if target in members and target not in own:
                    deferred_by_target[target] = deferred and deferred_by_target.get(target, True)
    return tuple(DepEdge(module, target, deferred_by_target[target]) for target in sorted(deferred_by_target))


def dep_graph(source_of: Callable[[str], Optional[Tuple[str, bool]]], ref: str, universe: Sequence[str],
              origin: str) -> DepGraph:
    """The whole induced subgraph, over an injectable source provider.

    ``source_of`` maps a dotted module to ``(source text, is_package)``, or ``None`` when it is absent at
    the ref. **Every** source is collected before any is parsed, so an absent member is reported even
    when another member would fail to parse first, and the error names all absent members at once, in
    declared order.
    """
    found: Dict[str, Tuple[str, bool]] = {}
    absent: List[str] = []
    for module in universe:
        got = source_of(module)
        if got is None:
            absent.append(module)
        else:
            found[module] = got
    if absent:
        raise DevMapError(
            f"{_plural(len(absent), 'universe member')} absent at {ref}: " + ", ".join(absent)
            + " (each was looked for as <module>.py and <module>/__init__.py under the source root)")
    edges = []
    for module in universe:
        text, is_package = found[module]
        try:
            edges.extend(module_edges(text, module, universe, is_package))
        except SyntaxError as err:
            raise DevMapError(f"{module} at {ref} cannot be parsed: {err.msg} (line {err.lineno})") from None
    return DepGraph(ref=ref, nodes=tuple(sorted(universe)),
                    edges=tuple(sorted(edges, key=lambda e: (e.source, e.target))), origin=origin)


def _blob(repo: Path, ref: str, path: str) -> Optional[bytes]:
    if _run_git(repo, "cat-file", "-e", f"{ref}:{path}").returncode != 0:
        return None
    run = _run_git(repo, "cat-file", "-p", f"{ref}:{path}")
    if run.returncode != 0:
        raise DevMapError(f"git cat-file {ref}:{path} failed: {run.stderr.decode('utf-8', 'replace').strip()}")
    return run.stdout


def _decoded(raw: bytes, module: str, ref: str) -> str:
    """A module's source as text, a byte-order mark dropped; another encoding names the module."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise DevMapError(f"{module} at {ref} is not UTF-8 source (byte {err.start}); save it as UTF-8") from None


def git_dep_graph(ref: str, repo: Path, prefix: str, universe: Sequence[str]) -> DepGraph:
    """:func:`dep_graph` over ``git cat-file`` blobs at ``ref``: never an import of the code, and never a
    read of the working tree, which would measure whatever is on disk instead of the revision."""
    def source_of(module):
        as_module, as_package = module_paths(module, prefix)
        for rel, is_package in ((as_module, False), (as_package, True)):
            raw = _blob(repo, ref, rel)
            if raw is not None:
                return _decoded(raw, module, ref), is_package
        return None
    return dep_graph(source_of, ref, universe, "git")


def tree_dep_graph(root: Path, prefix: str, ref: str, universe: Sequence[str]) -> DepGraph:
    """:func:`dep_graph` over files on disk under ``root``, for a receipt rendered from a recorded delta.
    ``ref`` is the label the receipt shows; the heading says the working tree was read."""
    def source_of(module):
        as_module, as_package = module_paths(module, prefix)
        for rel, is_package in ((as_module, False), (as_package, True)):
            path = Path(root) / rel
            if path.is_file():
                return _decoded(path.read_bytes(), module, ref), is_package
        return None
    return dep_graph(source_of, ref, universe, "working tree")


def source_prefix(config: Config, repo_top: Optional[Path]) -> str:
    """The posix prefix module paths carry: ``[map].source_root`` as seen from the git toplevel (so a
    ``devteam.toml`` in a subfolder still finds its blobs), or as written when there is no git."""
    if repo_top is None:
        return Path(config.map.source_root).as_posix().strip("/") or "."
    source = config.resolve(config.map.source_root)
    try:
        return source.relative_to(Path(repo_top).resolve()).as_posix() or "."
    except ValueError:
        raise DevMapError(
            f"[map].source_root {config.map.source_root!r} resolves to {source}, which is outside the "
            f"repository at {repo_top}") from None


def dep_diagram(graph: DepGraph) -> str:
    """The Mermaid block's own lines and nothing else: the header, one node line per universe member and
    one line per edge, sorted here because determinism is a property of the emitted bytes. Each node is
    :func:`mermaid_id`, labelled with the module's name."""
    lines = [MERMAID_HEADER]
    lines += [f'{_INDENT}{mermaid_id(node)}["{node}"]' for node in sorted(graph.nodes)]
    lines += [f"{_INDENT}{mermaid_id(e.source)} {DEFERRED_ARROW if e.deferred else SOLID_ARROW} "
              f"{mermaid_id(e.target)}"
              for e in sorted(graph.edges, key=lambda e: (e.source, e.target))]
    return "\n".join(lines)


def _is_test_path(path: str) -> bool:
    parts = path.split("/")
    name = parts[-1]
    return "tests" in parts[:-1] or name.startswith("test_") or name.endswith("_test.py")


def rot_paths(delta: Delta, graph: DepGraph, prefix: str) -> Tuple[str, ...]:
    """Changed Python modules under the source root that no universe member resolves to, sorted.

    It reuses the changes panel's file list, so the two panels cannot disagree about what changed. Test
    files are excluded on purpose: QA changes them on every task, and a guard that fired on every run
    would train its reader to skip it. A rename is *two* paths, and each side is filtered on its own.
    """
    watched = {path for module in graph.nodes for path in module_paths(module, prefix)}
    under = "" if prefix in ("", ".") else prefix + "/"
    return tuple(sorted({
        side
        for _change, path in delta.files
        for side in path.split(RENAME_SEP)
        if side.startswith(under) and side.endswith(".py") and not _is_test_path(side[len(under):])
        and side not in watched
    }))


_NO_UNIVERSE = "no module universe in [map].universe"


def rot_status(delta: Delta, graph: Optional[DepGraph], prefix: str) -> str:
    """``NONE``/``PRESENT`` over :func:`rot_paths`, or ``UNMEASURED`` when no universe was declared."""
    if graph is None:
        return verdict(UNMEASURED, _NO_UNIVERSE)
    n = len(rot_paths(delta, graph, prefix))
    return verdict(PRESENT if n else NONE, f"{_plural(n, 'module')} outside the universe changed")


_NO_RULES = "no rules in [map].may_import"


def import_breaches(graph: DepGraph, may_import: Mapping[str, Sequence[str]]) -> Tuple[DepEdge, ...]:
    """The edges the rules do not allow, deferred ones included: a deferred import is still a dependency.
    With no rules, none: an empty ``may_import`` is no rules, not a rule that allows nothing."""
    if not may_import:
        return ()
    return tuple(e for e in graph.edges if e.target not in may_import.get(e.source, ()))


def rules_status(graph: DepGraph, may_import: Mapping[str, Sequence[str]]) -> str:
    """``NONE``/``PRESENT`` over :func:`import_breaches`, or ``UNMEASURED`` when no rules were declared."""
    if not may_import:
        return verdict(UNMEASURED, _NO_RULES)
    n = len(import_breaches(graph, may_import))
    return verdict(PRESENT if n else NONE, f"{_plural(n, 'import')} outside the rules")


def render_modules(graph: Optional[DepGraph], delta: Delta, prefix: str,
                   may_import: Optional[Mapping[str, Sequence[str]]] = None) -> str:
    """The import diagram, its limits, and the two guards on it: the rot guard, and the rules guard over
    ``[map].may_import``. ``None`` (no declared universe) renders ``UNMEASURED`` in words, never an empty
    diagram that would look like a module with no imports."""
    may_import = may_import or {}
    if graph is None:
        return "\n".join([
            "## Modules", "",
            f"**Modules:** {verdict(UNMEASURED, _NO_UNIVERSE)}", "",
            "No module universe is declared, so no import graph was drawn. Declare the modules to watch in "
            "`[map].universe` (dotted names under `[map].source_root`), or use a project panel for code "
            "this panel cannot read.", ""])
    where = f"`{graph.ref}`" if graph.origin == "git" else f"`{graph.ref}`, read from the working tree"
    solid = sum(1 for e in graph.edges if not e.deferred)
    lines = [f"## Modules ({where})", "",
             f"**Universe:** {_plural(len(graph.nodes), 'declared module')} · **Edges:** {len(graph.edges)} "
             f"({solid} top-level, {len(graph.edges) - solid} deferred)", "",
             "```mermaid", dep_diagram(graph), "```", "",
             _MODULES_LEGEND.format(solid=SOLID_ARROW, deferred=DEFERRED_ARROW,
                                    source=("the `git cat-file` blobs at the ref in this heading"
                                            if graph.origin == "git" else "the files on disk")), "",
             "**Three limits bound what an edge above can be read to mean:**", ""]
    lines += [f"{i}. {limit}" for i, limit in enumerate(DEP_LIMITS, start=1)]
    paths = rot_paths(delta, graph, prefix)
    lines += ["", "| Guard | Status |", "|---|---|",
              f"| changed modules outside the universe | {rot_status(delta, graph, prefix)} |",
              f"| imports outside `[map].may_import` | {rules_status(graph, may_import)} |", ""]
    if paths:
        lines += [f"- `{path}`" for path in paths] + [""]
    lines += [_ROT_NOTE, ""]
    breaches = import_breaches(graph, may_import)
    if breaches:
        lines += ["**Outside the rules:**", ""]
        lines += [f"- `{e.source}` imports `{e.target}`" for e in breaches] + [""]
    lines.append(_RULES_NOTE)
    return "\n".join(lines) + "\n"


_MODULES_LEGEND = """**How to read this.** Nodes are the declared universe, and every member gets a node line whether
or not it has an edge, because a module with **no outgoing edge** is a measurement, not a blank. A solid
`{solid}` edge is an import in the module body; a dotted `{deferred}` edge is an import inside a
function, at any depth. Edges are measured by `ast` over {source}, never by importing the code.
Classification is per **pair**: one dependency spelled several ways is one edge."""

_ROT_NOTE = """The rot guard makes limit 2 honest: the modules this change touched that the universe does not
watch are named here instead of going unmentioned. It reuses the changes panel's file list, so the two
panels cannot disagree. Test files are excluded on purpose: they change on every task."""


_RULES_NOTE = """The rules guard reads `[map].may_import`, the architecture file's dependency rules as data:
every import between watched modules must be one its importer's entry lists, a deferred import
included. `check-all` holds the same rules on the working tree, in CI."""


# --- the project panel -----------------------------------------------------------------------------

@dataclass(frozen=True)
class PanelContext:
    """What a project panel is handed: the config, the storyline, the delta and the graph (``None`` when
    no universe is declared)."""

    config: Config
    storyline: Storyline
    delta: Delta
    graph: Optional[DepGraph]


def load_panel(spec: str, root: Path) -> Callable[[PanelContext], str]:
    """The ``function`` in ``module`` (a file under ``root``), for ``spec = "module:function"``.

    Loaded from its file each time, under a private name, so two projects with a panel module of the same
    name never get each other's code from the import cache. ``root`` is on ``sys.path`` only while the
    module executes, so the panel may import its own neighbours.
    """
    module_name, _, function = spec.partition(":")
    path = Path(root) / (module_name.replace(".", "/") + ".py")
    if not path.is_file():
        raise DevMapError(f"project panel {spec}: no file {path.name} under {root}")
    loader_spec = importlib.util.spec_from_file_location(f"_devteam_panel_{abs(hash(str(path)))}", path)
    module = importlib.util.module_from_spec(loader_spec)
    sys.path.insert(0, str(root))
    try:
        loader_spec.loader.exec_module(module)
    except Exception as err:
        raise DevMapError(f"project panel {spec}: importing {path.name} raised {type(err).__name__}: {err}") from None
    finally:
        sys.path.remove(str(root))
    fn = getattr(module, function, None)
    if not callable(fn):
        raise DevMapError(f"project panel {spec}: {module_name} has no callable {function!r}")
    return fn


def render_project(ctx: PanelContext) -> str:
    """The project's own panel under its heading, or one stated sentence when none is configured."""
    spec = ctx.config.map.panel
    if not spec:
        return "## Project panel\n\nNo project panel is configured (`[map].panel` is unset).\n"
    fn = load_panel(spec, ctx.config.root)
    try:
        body = fn(ctx)
    except Exception as err:
        raise DevMapError(f"project panel {spec} raised {type(err).__name__}: {err}") from None
    if not isinstance(body, str):
        raise DevMapError(f"project panel {spec} returned {type(body).__name__}; it must return markdown text")
    return f"## Project panel (`{spec}`)\n\n{body.strip()}\n"


# --- the receipt -----------------------------------------------------------------------------------

def receipt_path(config: Config, task: str, phase: str) -> Path:
    """``<root>/<paths.dev_maps>/<task>-<phase>.md``, phase lowercased: ``T6-PR.md`` and ``T6-pr.md``
    are one file on Windows and two in git, which is a way to commit a receipt that shadows another."""
    return config.resolve(config.paths.dev_maps) / f"{task}-{str(phase).lower()}.md"


def charter_label(path: Path, config: Config, repo_top: Optional[Path] = None) -> str:
    """The charter's path as the receipt names it: posix, relative to the folder of ``devteam.toml``, or,
    for a charter outside that folder (a config kept in a subfolder of a monorepo), relative to the git
    toplevel. A charter outside both is refused rather than named by an absolute local path."""
    resolved = Path(path).resolve()
    bases = [config.root] + ([Path(repo_top).resolve()] if repo_top is not None else [])
    for base in bases:
        try:
            return resolved.relative_to(base).as_posix()
        except ValueError:
            continue
    raise DevMapError(
        f"charter {path} is outside the folder of devteam.toml ({config.root}) and outside the git "
        f"repository; a receipt names its charter by a relative path")


def render_map(*, config: Config, task: str, phase: str, charter_path: str, storyline: Storyline,
               delta: Delta, graph: Optional[DepGraph], source_prefix: str,
               notes: Sequence[str] = ()) -> str:
    """The whole receipt as text. Deterministic over its inputs.

    ``owner_ack: null`` is written unconditionally, on every run, and nothing reads a prior receipt, so
    an ack the owner appended is destroyed by the next regeneration. That is intended: an ack signs
    bytes, and the bytes changed.
    """
    parts = [
        f"# Dev map — {task} · {phase}",
        "",
        "owner_ack: null",
        "",
        _PREAMBLE,
        "",
        f"**Charter:** `{charter_path}` · **Base:** `{delta.base}` · **Branch:** `{delta.branch}`",
        "",
        render_loop(storyline, config),
        render_changes(delta),
        render_modules(graph, delta, source_prefix, config.map.may_import),
        render_project(PanelContext(config, storyline, delta, graph)),
    ]
    notes = tuple(notes)
    if notes:
        parts.append("## Notes\n\n" + "\n".join(f"- {note}" for note in notes) + "\n")
    return "\n".join(parts)


_PREAMBLE = """Generated by `python -m devteam map`; regenerating overwrites this file in place. The receipt
renders **structure only** (names, counts and shapes, never a timestamp), so two runs over the same
inputs produce byte-identical files, and a diff in this file is a real change.

`owner_ack: null` is written on **every** run and never read back. The owner's acknowledgement is a
separate act, appended after it; a regeneration destroys it on purpose, because an ack signs the bytes
that were read, and these bytes have changed."""


def write_receipt(path: Path, text: str) -> None:
    """Write a receipt as UTF-8 with LF line endings, whatever the platform: it is committed and
    byte-compared, so the line ending is not the platform's to choose."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")

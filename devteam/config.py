"""Load and validate ``devteam.toml``: the team's roster and its loop, declared as data.

Every tool in this package reads this one file, so splitting a seat into two (one implementer per
platform, one domain expert per field) is an edit here and a copied prompt, never a code change.

**Why the roster and the loop are data.** A loop derived from anything else (agent file names, a
heading, a prefix) makes adding a step a silent act. Declared here, adding one is a deliberate edit
that a reviewer sees in the diff.

**Why ``owners`` is a list even for one owner.** Some steps genuinely have two: the charter
handshake *is* scrum and the architect iterating against each other. A bare string would also iterate
as characters, so an element-wise check would pass vacuously on every single-owner step. One shape
for both cases costs a pair of brackets, and a bare string is refused.

**Fail loudly.** Every defect raises :class:`ConfigError` naming the file and the key. A config that
loads with a guessed default for a mistyped key would run every later check against the wrong team.

Pure and standard-library only (``tomllib``).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Mapping

#: The literal owner token for the human. The owner is not a seat and has no prompt, but the loop
#: has a step only they perform (reading the map before implementation), and a step with no
#: resolvable owner would be an unowned obligation.
OWNER = "owner"

#: The storyline's word for a row bound to no step. A step may not take this id.
RESERVED_STEP_IDS = frozenset({"none"})

#: The step the design reads must come before. A config that declares design reads needs one.
MAP_STEP = "live_map"

DEFAULT_DESIGN_READS = ("consult_domain", "consult_data")

#: The step that builds the code, the first of :data:`CODE_STEPS`: nothing to review until code exists.
CODE_STEP = "implementation"

#: The steps that change the code: the build, and the pull request worked to green CI. The reviews sit
#: below the last row that binds either, so the code that merges is the code the reviews read.
CODE_STEPS = (CODE_STEP, "pr_review")

#: The step that merges the code. Each merge needs both reviews between it and the last row above it
#: that changes the code, or the merge before it if later: the code is reviewed before it merges, not after.
MERGE_STEP = "squash_merge"

_TOP_LEVEL = ("seats", "forbidden_tools", "steps", "design_reads", "reviews", "paths", "tracker", "map")
_SEAT_KEYS = ("model", "tools", "why")
_STEP_KEYS = ("id", "owners", "what")
_MAP_KEYS = ("source_root", "universe", "panel", "may_import")


class ConfigError(ValueError):
    """A ``devteam.toml`` that cannot be read as a team. The message names the file and the key."""


@dataclass(frozen=True)
class Seat:
    """One seat's declared grant. ``model`` is explicit on purpose: inheriting the session model
    silently downgrades a judgement seat the moment the session runs on a cheaper one."""

    name: str
    model: str
    tools: frozenset
    why: str


@dataclass(frozen=True)
class Step:
    """One obligation of the loop."""

    id: str
    owners: tuple
    what: str


@dataclass(frozen=True)
class Paths:
    """Where the team's records live, relative to the folder that contains ``devteam.toml``."""

    agents: str = ".claude/agents"
    charters: str = "docs/charters"
    dev_maps: str = "docs/dev-maps"
    tracks: str = "docs/tracks"
    loop_log: str = "docs/dev-loop-log.md"
    dev_blog: str = "docs/dev-blog.md"
    architecture: str = "docs/architecture.md"


@dataclass(frozen=True)
class MapSettings:
    """What the dev map's modules panel measures. An empty ``universe`` is *unmeasured*, never an
    empty graph: the receipt says so in words."""

    source_root: str = "src"
    universe: tuple = ()
    panel: str = ""
    #: Each watched module, mapped to the watched modules it may import. Empty: no rules, and nothing is
    #: refused. Set: every import between watched modules must be listed, and a module with no entry may
    #: import none of them.
    may_import: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    path: Path
    seats: Mapping[str, Seat]
    forbidden_tools: tuple
    steps: tuple
    design_reads: tuple
    paths: Paths
    reviews: tuple = ()
    tracker: Mapping[str, object] = field(default_factory=dict)
    map: MapSettings = field(default_factory=MapSettings)

    @property
    def root(self) -> Path:
        """The folder every path in the file resolves against."""
        return self.path.parent

    @property
    def step_ids(self) -> tuple:
        return tuple(step.id for step in self.steps)

    @property
    def known_owners(self) -> frozenset:
        return frozenset(self.seats) | {OWNER}

    def resolve(self, rel: str) -> Path:
        return (self.root / rel).resolve()



def load_config(path: str | os.PathLike) -> Config:
    """Read and validate a ``devteam.toml``. Raises :class:`ConfigError` on any defect."""
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"{path.name}: not found at {path}")
    return parse_config(read_text(path, f"{path.name}: ", ConfigError), path)


def read_text(path: Path, where: str = "", error: type = ValueError) -> str:
    """A text file as UTF-8, with a leading byte-order mark dropped (Windows editors write one).

    A file in another encoding raises ``error`` naming it, rather than a ``UnicodeDecodeError`` that
    would surface as a traceback: an editor's default encoding is not a finding about the content.
    """
    try:
        return Path(path).read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise error(f"{where}{Path(path).name} is not UTF-8 text (byte {err.start}); save it as UTF-8") from None


def parse_config(text: str, path: Path) -> Config:
    """Validate ``text`` as the ``devteam.toml`` at ``path`` (which only names it and roots it)."""
    path = Path(path).resolve()
    where = path.name
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise ConfigError(f"{where}: not valid TOML: {err}") from None
    _known(where, "", data, _TOP_LEVEL)

    seats = _seats(where, data.get("seats"))
    steps = _steps(where, data.get("steps"), frozenset(seats) | {OWNER})
    step_ids = tuple(step.id for step in steps)
    design_reads = _design_reads(where, data.get("design_reads", list(DEFAULT_DESIGN_READS)), step_ids)
    reviews = _reviews(where, data.get("reviews", []), step_ids, design_reads)
    return Config(
        path=path,
        seats=seats,
        forbidden_tools=_strings(where, "forbidden_tools", data.get("forbidden_tools", []), allow_empty=True),
        steps=steps,
        design_reads=design_reads,
        reviews=reviews,
        paths=_paths(where, data.get("paths", {})),
        tracker=_table(where, "tracker", data.get("tracker", {})),
        map=_map(where, data.get("map", {})),
    )


def _known(where: str, prefix: str, table: Mapping, allowed) -> None:
    unknown = sorted(set(table) - set(allowed))
    if unknown:
        raise ConfigError(
            f"{where}: unknown key{'s' if len(unknown) > 1 else ''} "
            f"{', '.join(prefix + k for k in unknown)}; expected one of {', '.join(prefix + k for k in allowed)}")


def _table(where: str, key: str, value) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: {key} must be a table")
    return value


def _string(where: str, key: str, value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: {key} must be a non-empty string")
    return value


def _strings(where: str, key: str, value, allow_empty: bool = False) -> tuple:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"{where}: {key} must be a list of non-empty strings, even for one item")
    if not value and not allow_empty:
        raise ConfigError(f"{where}: {key} must not be empty")
    dupes = sorted({v for v in value if value.count(v) > 1})
    if dupes:
        raise ConfigError(f"{where}: {key} has a duplicate entry: {', '.join(dupes)}")
    return tuple(value)


def _seats(where: str, value) -> dict:
    if not value:
        raise ConfigError(f"{where}: no [seats.<name>] tables; the roster must name at least one seat")
    seats = {}
    for name, body in _table(where, "seats", value).items():
        key = f"seats.{name}"
        _known(where, f"{key}.", _table(where, key, body), _SEAT_KEYS)
        for required in _SEAT_KEYS:
            if required not in body:
                raise ConfigError(f"{where}: {key}.{required} is missing")
        seats[name] = Seat(
            name=name,
            model=_string(where, f"{key}.model", body["model"]),
            tools=frozenset(_strings(where, f"{key}.tools", body["tools"])),
            why=_string(where, f"{key}.why", body["why"]),
        )
    return seats


def _steps(where: str, value, owners: frozenset) -> tuple:
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}: no [[steps]]; the loop must declare at least one step")
    steps, seen = [], set()
    for i, body in enumerate(value, start=1):
        key = f"steps[{i}]"
        _known(where, f"{key}.", _table(where, key, body), _STEP_KEYS)
        for required in _STEP_KEYS:
            if required not in body:
                raise ConfigError(f"{where}: {key}.{required} is missing")
        step_id = _string(where, f"{key}.id", body["id"])
        if step_id in RESERVED_STEP_IDS:
            raise ConfigError(
                f"{where}: {key}.id {step_id!r} is reserved: a storyline row writes it to bind no step")
        if any(c in step_id for c in ", |`"):
            raise ConfigError(
                f"{where}: {key}.id {step_id!r} may not contain a space, comma, pipe or backtick")
        if step_id in seen:
            raise ConfigError(f"{where}: {key}.id {step_id!r} is a duplicate step id")
        seen.add(step_id)
        step_owners = _strings(where, f"steps.{step_id}.owners", body["owners"])
        unknown = [o for o in step_owners if o not in owners]
        if unknown:
            raise ConfigError(
                f"{where}: steps.{step_id}.owners names {', '.join(repr(o) for o in unknown)}, which is "
                f"not a seat; expected a [seats.<name>] name or {OWNER!r}")
        steps.append(Step(id=step_id, owners=step_owners,
                          what=_string(where, f"steps.{step_id}.what", body["what"])))
    return tuple(steps)


def _design_reads(where: str, value, step_ids: tuple) -> tuple:
    reads = _strings(where, "design_reads", value, allow_empty=True)
    unknown = [r for r in reads if r not in step_ids]
    if unknown:
        raise ConfigError(
            f"{where}: design_reads names {', '.join(repr(r) for r in unknown)}, which is not a step "
            f"id; the configured steps are {', '.join(step_ids)}. Set design_reads to the consult "
            f"steps every design must go to before the map.")
    if reads and MAP_STEP not in step_ids:
        raise ConfigError(
            f"{where}: design_reads is set but no step has id {MAP_STEP!r}; the design reads are "
            f"checked against the first {MAP_STEP} row, so the loop needs one")
    return reads


def _reviews(where: str, value, step_ids: tuple, design_reads: tuple) -> tuple:
    """The review steps every storyline must bind below the code. Absent means none: a config written
    before the code reviewer existed keeps loading, and opts in by naming its review steps."""
    reviews = _strings(where, "reviews", value, allow_empty=True)
    unknown = [r for r in reviews if r not in step_ids]
    if unknown:
        raise ConfigError(
            f"{where}: reviews names {', '.join(repr(r) for r in unknown)}, which is not a step id; the "
            f"configured steps are {', '.join(step_ids)}. Set reviews to the steps that review the code.")
    bounds = [r for r in reviews if r in CODE_STEPS + (MERGE_STEP,)]
    if bounds:
        raise ConfigError(
            f"{where}: reviews names {', '.join(repr(r) for r in bounds)}, a step that changes the code or "
            f"merges it; a review sits between the two, so it cannot be either")
    both = [r for r in reviews if r in design_reads]
    if both:
        raise ConfigError(
            f"{where}: {', '.join(repr(r) for r in both)} is in both design_reads and reviews; a design read "
            f"sits above the map and a review below the code, so one step cannot be both")
    missing = [step for step in CODE_STEPS + (MERGE_STEP,) if step not in step_ids]
    if reviews and missing:
        raise ConfigError(
            f"{where}: reviews is set but no step has id {', '.join(repr(m) for m in missing)}; each review "
            f"is checked below the last row that changes the code, the build ({CODE_STEP!r}) or the pull "
            f"request worked to green CI ({CODE_STEPS[1]!r}), and above the merge ({MERGE_STEP!r}), so the "
            f"loop needs all three, by those ids")
    return reviews


def _paths(where: str, value) -> Paths:
    table = _table(where, "paths", value)
    _known(where, "paths.", table, [f.name for f in fields(Paths)])
    return Paths(**{k: _string(where, f"paths.{k}", v) for k, v in table.items()})


def _map(where: str, value) -> MapSettings:
    table = _table(where, "map", value)
    _known(where, "map.", table, _MAP_KEYS)
    source_root = _string(where, "map.source_root", table.get("source_root", "src"))
    universe = _strings(where, "map.universe", table.get("universe", []), allow_empty=True)
    panel = table.get("panel", "")
    if not isinstance(panel, str):
        raise ConfigError(f"{where}: map.panel must be a string")
    if panel:
        module, sep, function = panel.partition(":")
        if not sep or not module.strip() or not function.strip() or ":" in function:
            raise ConfigError(f"{where}: map.panel {panel!r} must have the form module:function")
    may_import = _may_import(where, table.get("may_import", {}), universe)
    return MapSettings(source_root=source_root, universe=universe, panel=panel, may_import=may_import)


def _may_import(where: str, value, universe: tuple) -> dict:
    """The dependency rules over the watched modules: each one, and the watched modules it may import."""
    table = _table(where, "map.may_import", value)
    if table and not universe:
        raise ConfigError(
            f"{where}: map.may_import needs map.universe: the rules are over the watched modules")
    members = set(universe)
    rules = {}
    for module, allowed in table.items():
        if isinstance(allowed, dict):
            inner = next(iter(allowed), "")
            raise ConfigError(
                f'{where}: map.may_import has a table under {module!r}: quote a dotted module name, as '
                f'"{module}.{inner}" = [...], or TOML reads it as nested tables')
        if module not in members:
            raise ConfigError(f"{where}: map.may_import names {module!r}, which is not in map.universe")
        targets = _strings(where, f"map.may_import.{module}", allowed, allow_empty=True)
        outside = [t for t in targets if t not in members]
        if outside:
            raise ConfigError(
                f"{where}: map.may_import.{module} allows {outside[0]!r}, which is not in map.universe")
        if module in targets:
            raise ConfigError(f"{where}: map.may_import.{module} lets the module import itself")
        rules[module] = targets
    return rules

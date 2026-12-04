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

#: The step the reviews must come after: there is nothing to review until code exists.
CODE_STEP = "implementation"

_TOP_LEVEL = ("seats", "forbidden_tools", "steps", "design_reads", "reviews", "paths", "tracker", "map")
_SEAT_KEYS = ("model", "tools", "why")
_STEP_KEYS = ("id", "owners", "what")
_MAP_KEYS = ("source_root", "universe", "panel")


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


@dataclass(frozen=True)
class MapSettings:
    """What the dev map's modules panel measures. An empty ``universe`` is *unmeasured*, never an
    empty graph: the receipt says so in words."""

    source_root: str = "src"
    universe: tuple = ()
    panel: str = ""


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
    return Config(
        path=path,
        seats=seats,
        forbidden_tools=_strings(where, "forbidden_tools", data.get("forbidden_tools", []), allow_empty=True),
        steps=steps,
        design_reads=design_reads,
        reviews=_reviews(where, data.get("reviews", []), step_ids, design_reads),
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
    if CODE_STEP in reviews:
        raise ConfigError(
            f"{where}: reviews names {CODE_STEP!r}, the step the reviews sit below; a review cannot be the "
            f"code it reviews")
    both = [r for r in reviews if r in design_reads]
    if both:
        raise ConfigError(
            f"{where}: {', '.join(repr(r) for r in both)} is in both design_reads and reviews; a design read "
            f"sits above the map and a review below the code, so one step cannot be both")
    if reviews and CODE_STEP not in step_ids:
        raise ConfigError(
            f"{where}: reviews is set but no step has id {CODE_STEP!r}; the reviews are checked against "
            f"the first {CODE_STEP} row, so the loop needs one")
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
    return MapSettings(source_root=source_root, universe=universe, panel=panel)

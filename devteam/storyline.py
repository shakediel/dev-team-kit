"""The storyline: a charter's table of what the task will do, and the parser that reads it.

``devteam.toml`` declares *who* the team is and *what the loop makes them do*. A storyline is one
task's plan, row by row, and every row says which loop step it instantiates. The parser crosses the
two: every configured step ends up in exactly one of three states.

* ``declared``: at least one row instantiates the step.
* ``SKIPPED``: a row deliberately skipped it, with the reason it recorded.
* ``ABSENT``: no row mentioned it at all.

**Keeping SKIPPED apart from ABSENT is the whole point.** A judged skip with its reason on the record
is a decision someone made; an omission is a decision nobody made. Collapsing the two would let a
recorded skip normalise a silent omission, and the dev map's loop panel exists to show the difference.

**Why a row declares its loop step instead of it being inferred.** Owner does not determine step: the
architect owns the live map, conformance *and* the dev blog, and scrum owns the handshake, the merge
*and* the gate. Inference from the Owner cell would be unsound on the first storyline it read.

**What is deliberately not checked.** Not step order, and not whether a row's Owner cell agrees with
its step's configured owners. The dev map renders the sequence and the owner reads it; encoding an
order here would freeze one against a loop whose consults happen when they are needed.

**The storyline grammar**::

    | Step | Owner | What | Loop step | Loop-step state |
    |---|---|---|---|---|
    | S1 | `dev-scrum` + `dev-architect` | Charter handshake. | charter_handshake | declared |
    | S4 | `dev-data` (consult, no code) | ... | consult_data | skipped: <reason> |
    | S9 | `dev-architect` | ... | conformance, live_map | declared |

* **Step**: the task's own label. Free text, non-empty, unique within the table.
* **Owner**: every backtick-quoted span is an owner; text outside the backticks (a ``+``, a
  ``(consult, no code)`` note) is for the reader. Each must be a configured seat or the literal
  ``owner``. A cell with no backticks names nobody and is an error, not an unowned row.
* **Loop step**: comma-separated step ids from ``devteam.toml``, many-to-many in both directions: four
  rows may bind ``implementation``, and one row may bind ``conformance, live_map``. A row bound to no
  step writes the literal ``none``; an *empty* cell is an error, so the format cannot drift back into
  "the binding is obvious from context".
* **Loop-step state**: exactly ``declared``, or ``skipped: <reason>`` with a non-empty reason. No
  emphasis markers, and the reason lives in this cell, not in prose the parser would have to hunt for.

Across rows, many may declare one step, but one row declaring a step while another skips it is a
contradiction and raises, as do two rows skipping it with two reasons. Resolving either by precedence
would pick one row as the defect without being able to know which.

**The table must be contiguous.** A blank line ends a table in rendered markdown, and so does a line of
prose: rows below it show as ordinary text, outside the table. The parser ends the table there too,
because it must read what a reader sees. Rows that *resume* after such a line, under no header of their
own, are refused rather than read as the table ending early: every dropped row would otherwise render
``ABSENT``, indistinguishable from a step the charter never mentioned.

**A known limit.** Rows that resume *with a separator row of their own* under them are a second table
by every structural test there is, and are passed over. Whether they are an unrelated table or the
storyline's own tail re-tabled by an author repairing the render is not something the shape of the
document can answer; closing it would take a grammar change, not a tighter check.

Pure and text-only: no network, no filesystem.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from devteam.config import OWNER, Config

#: The state vocabulary, cased as a charter writes it. ``SKIPPED`` and ``ABSENT`` are the two words the
#: dev map renders literally, so they are the literal words here.
DECLARED = "declared"
SKIPPED = "SKIPPED"
ABSENT = "ABSENT"
STATES = (DECLARED, SKIPPED, ABSENT)

#: The ``Loop step`` cell of a row bound to no step. Spelled out because an empty cell is
#: indistinguishable from a forgotten one.
NO_LOOP_STEP = "none"

#: The table's columns. Cells are addressed by **name**, matched case-insensitively and as a set: a
#: header is a label, and neither its casing nor its column order is worth failing a charter over.
_COLUMNS = ("step", "owner", "what", "loop step", "loop-step state")

#: An owner is a backtick-quoted span, which lets one cell carry separators and notes for the reader.
_BACKTICKED = re.compile(r"`([^`]+)`")

_SKIP_PREFIX = "skipped:"


class StorylineError(ValueError):
    """A storyline table that cannot be read as one.

    Every message locates the defect in the table's own terms (the row's label and what it binds, or
    the step two rows contradict each other about), because the person fixing it is looking at a
    charter, not at a parser.
    """


@dataclass(frozen=True)
class StorylineRow:
    """One row of a task's storyline: what the task actually declared."""

    step: str                       #: the task's own label, e.g. "S9b"
    owners: Tuple[str, ...]
    what: str
    loop_steps: Tuple[str, ...]     #: empty when the row wrote the literal ``none``
    state: str                      #: DECLARED or SKIPPED
    reason: str                     #: the recorded skip reason; "" for a declared row


@dataclass(frozen=True)
class Storyline:
    """A parsed storyline: the rows in document order, and every configured step's state.

    :attr:`states` is keyed by **every** configured step id, never only the ones the document
    mentioned, so a renderer's ``.get(step_id)`` cannot turn an omission into whatever its default
    happens to be. Insertion order is config order, so iterating it is deterministic.
    """

    rows: Tuple[StorylineRow, ...]
    states: Dict[str, str]          #: every configured step id -> a word from STATES
    reasons: Dict[str, str]         #: the recorded skip reason, for SKIPPED steps only


def parse_storyline(text: str, config: Config) -> Storyline:
    """Parse a charter's storyline table and classify every configured step against it.

    ``text`` may be a whole charter; the table is found by its header row. Validated: structure,
    owner resolution against the roster, step ids against the loop, and the three-way
    classification. Not validated: order, and Owner-cell-versus-step-owner agreement.

    ``ABSENT`` is a *state*, never an error: a storyline that omits a step still parses, and the
    omission surfaces where the owner will see it. Everything else that cannot be read raises
    :class:`StorylineError`, because those are the cases where guessing would produce a panel that
    looks fine and says the wrong thing.
    """
    step_ids = config.step_ids
    columns, body = _block(text)
    rows = _parse_rows(columns, body, config)
    bound: Dict[str, List[StorylineRow]] = {step_id: [] for step_id in step_ids}
    for r in rows:
        for step_id in r.loop_steps:
            bound[step_id].append(r)

    states: Dict[str, str] = {}
    reasons: Dict[str, str] = {}
    for step_id in step_ids:                       # config order, not document order
        declared = [r for r in bound[step_id] if r.state == DECLARED]
        skipped = [r for r in bound[step_id] if r.state == SKIPPED]
        if declared and skipped:
            raise StorylineError(
                f"{step_id}: declared by {_labels(declared)} and skipped by {_labels(skipped)}; a step "
                f"cannot be both, and the parser cannot know which of those rows is the defect")
        if len(skipped) > 1:
            raise StorylineError(
                f"{step_id}: skipped by {_labels(skipped)} with {len(skipped)} reasons; the dev map "
                f"renders one recorded reason, so two is the same contradiction in a quieter form")
        if declared:
            states[step_id] = DECLARED
        elif skipped:
            states[step_id] = SKIPPED
            reasons[step_id] = skipped[0].reason
        else:
            states[step_id] = ABSENT
    return Storyline(rows=tuple(rows), states=states, reasons=reasons)


def _labels(rows: List[StorylineRow]) -> str:
    return ", ".join(r.step for r in rows)


def _block(text: str) -> Tuple[Dict[str, int], List[List[str]]]:
    """The storyline table's column positions and its body rows, as split cells.

    Anchored on the header rather than a heading, so the table travels: the same text parses out of a
    charter, an issue body or a fixture. Exactly one table must be present: two would make "the
    task's storyline" ambiguous, and silently picking the first is how a superseded copy comes to be
    the one that is checked.
    """
    lines = text.splitlines()
    headers = [i for i, line in enumerate(lines) if _is_header(_cells(line))]
    if not headers:
        raise StorylineError(
            "no storyline block: expected a table with the header cells "
            + ", ".join(_COLUMNS) + " (matched case-insensitively, in any order)")
    if len(headers) > 1:
        raise StorylineError(
            f"{len(headers)} storyline blocks found (lines "
            f"{', '.join(str(i + 1) for i in headers)}); expected exactly one")

    header = _cells(lines[headers[0]])
    width = len(header)
    columns = {name.lower(): i for i, name in enumerate(header)}
    start = headers[0] + 1
    if start >= len(lines) or not _is_separator(_cells(lines[start]), width):
        raise StorylineError("storyline header is not followed by a |---|---| separator row")

    body = []
    end = len(lines)                # the table runs to the end of the document unless it stops
    for i in range(start + 1, len(lines)):
        cells = _cells(lines[i])
        if not cells:
            end = i                 # the table ends at its first non-row line
            break
        body.append(cells)
    # Before "no rows": a header whose rows sit under a blank line has both defects, and the
    # interruption is the one that says where to put the pen.
    _refuse_orphaned_rows(lines, end, width)
    if not body:
        raise StorylineError("storyline block has a header but no rows")
    return columns, body


def _refuse_orphaned_rows(lines: List[str], end: int, width: int) -> None:
    """Refuse a storyline table that stops and then starts again.

    **Why this raises instead of parsing what it found.** Truncation is silent and its result is well
    formed: the rows below the break are simply not there, so every step they bound renders
    ``ABSENT``, the word reserved for a step the charter never mentioned. A formatting accident would
    render as a confident finding about the process.

    **The rule, stated so it cannot be read the narrower way.** Refused is *a contiguous run of pipe
    rows, after the table's first non-row line, that contains at least one row of the header's width
    and does not itself open a well-formed table*. At least one, not its first: otherwise a literal
    ``|`` in the first orphaned row would split it to six cells and buy the whole run silence.

    What it refuses is an ambiguity, not a known truth: a run this far down may be an unrelated broken
    table rather than the storyline's own rows, and nothing here can tell them apart. The message says
    so rather than claiming the rows for the storyline.
    """
    i = end + 1
    while i < len(lines):
        if not _cells(lines[i]):
            i += 1
            continue
        run = i
        while i < len(lines) and _cells(lines[i]):
            i += 1
        if _opens_a_table(lines[run:i]):
            continue
        if any(len(_cells(line)) == width for line in lines[run:i]):
            raise StorylineError(
                f"storyline table ends at line {end + 1}, interrupted by {lines[end].strip()!r}; line "
                f"{run + 1} begins a run of pipe rows that opens no table of its own and includes rows "
                f"of this table's width, starting {lines[run].strip()}. A blank or prose line ends a "
                f"markdown table, so those rows are outside it. Whether they were meant as storyline "
                f"rows cannot be told from here: reading past the break would invent rows, and dropping "
                f"them would render the steps they bind as ABSENT. Keep the table contiguous.")


def _opens_a_table(run: List[str]) -> bool:
    """Whether a run of pipe rows is a table in its own right: a first row with a separator of its own
    width beneath it, which markdown requires before it renders a table at all."""
    return len(run) > 1 and _is_separator(_cells(run[1]), len(_cells(run[0])))


def _is_header(cells: List[str]) -> bool:
    """Whether a row is *the* header. Compared as a set, so column order is the author's choice. The
    length check is load-bearing for one shape: a sixth column repeating one of the five, where the set
    still matches and only the count does not."""
    return len(cells) == len(_COLUMNS) and {cell.lower() for cell in cells} == set(_COLUMNS)


def _cells(line: str) -> List[str]:
    """A markdown table row's cells, or ``[]`` if the line is not one.

    A literal ``|`` inside a cell is not handled: it lands as an extra cell and fails the column count
    loudly, which is the right outcome for a format whose whole job is to be machine-checkable.
    """
    stripped = line.strip()
    if len(stripped) < 2 or not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _is_separator(cells: List[str], width: int) -> bool:
    """A ``|---|---|`` row of ``width`` cells, the width its caller parsed. Checking it here means a
    column added to the header but not the separator fails at the table, not five rows later."""
    return len(cells) == width and all(cell and set(cell) <= set("-:") for cell in cells)


def _parse_rows(columns: Dict[str, int], body: List[List[str]], config: Config) -> List[StorylineRow]:
    # The width a row needs, from the header actually parsed: the positions read below come from
    # `columns`, so the guard and the read must share one source.
    width = max(columns.values()) + 1
    rows, seen = [], set()
    for i, cells in enumerate(body, start=1):
        if len(cells) != width:
            # Echo the row: "row 3" locates nothing in a long charter, and a row that lost a cell must
            # fail here rather than read as "binds no step", which would manufacture an ABSENT.
            raise StorylineError(
                f"storyline row {i}: {len(cells)} cells, expected {width}: | " + " | ".join(cells) + " |")
        cell = {name: cells[pos] for name, pos in columns.items()}
        label = cell["step"]
        if not label:
            raise StorylineError(f"storyline row {i}: no step label")
        if label in seen:
            raise StorylineError(f"{label}: duplicate step label")
        seen.add(label)
        # Name the binding as well as the label: in a fifteen-row table "S5" alone sends the reader
        # counting, and the step is what the message is about.
        where = f"{label} ({cell['loop step']})" if cell["loop step"] else label
        if not cell["what"]:
            raise StorylineError(f"{where}: no description")
        state, reason = _parse_state(where, cell["loop-step state"])
        rows.append(StorylineRow(
            step=label,
            owners=_parse_owners(where, cell["owner"], config),
            what=cell["what"],
            loop_steps=_parse_binding(where, cell["loop step"], config),
            state=state,
            reason=reason,
        ))
    return rows


def _parse_owners(where: str, cell: str, config: Config) -> Tuple[str, ...]:
    owners = tuple(_BACKTICKED.findall(cell))
    if not owners:
        raise StorylineError(f"{where}: no owner; a name must be backticked, e.g. `dev-implementer`")
    known = config.known_owners
    unknown = [o for o in owners if o not in known]
    if unknown:
        raise StorylineError(
            f"{where}: unknown owner {', '.join(repr(o) for o in unknown)}; expected a seat in "
            f"devteam.toml ({', '.join(sorted(config.seats))}) or {OWNER!r}")
    return owners


def _parse_binding(where: str, cell: str, config: Config) -> Tuple[str, ...]:
    if not cell:
        raise StorylineError(
            f"{where}: empty 'Loop step' cell; a row that instantiates no loop step writes {NO_LOOP_STEP!r}")
    ids = tuple(part.strip() for part in cell.split(",") if part.strip())
    if not ids:
        raise StorylineError(f"{where}: no loop step id in {cell!r}")
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise StorylineError(
            f"{where}: names {', '.join(repr(i) for i in twice)} twice in one 'Loop step' cell; name "
            f"each step once")
    if NO_LOOP_STEP in ids:
        if len(ids) > 1:
            raise StorylineError(f"{where}: {NO_LOOP_STEP!r} cannot be combined with a loop step id")
        return ()
    known = config.step_ids
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise StorylineError(
            f"{where}: unknown loop step {', '.join(repr(i) for i in unknown)}; expected one of the "
            f"steps in devteam.toml: {', '.join(known)}")
    return ids


def _parse_state(where: str, cell: str) -> Tuple[str, str]:
    if cell == DECLARED:
        return DECLARED, ""
    if cell.startswith(_SKIP_PREFIX):
        reason = cell[len(_SKIP_PREFIX):].strip()
        if not reason:
            raise StorylineError(
                f"{where}: skipped with no reason; a skip whose reason is not recorded is "
                f"indistinguishable from an omission")
        return SKIPPED, reason
    raise StorylineError(
        f"{where}: unreadable state {cell!r}; expected {DECLARED!r} or {_SKIP_PREFIX + ' <reason>'!r}")

"""Three checks over the team's records: the design-read check, the review check and the roster guard.

**The design-read check.** Every design goes to the domain expert(s) and to data *before* the live map
goes to the owner. In a storyline that means each configured design read is bound by a row above the
first row that binds ``live_map`` or ``owner_sanity_check``. A read that happened is ``declared``, even
when its answer was "nothing here"; ``skipped: <reason>`` means the seat was not asked, and the reason
is on the record. An ABSENT read is the failure this check exists for: nobody decided to skip it.

What it cannot check: whether a skip's reason is one a reader could verify, and whether a declared
read's answer is actually on the record. Those stay with scrum, at the handshake and at the gate.

**The review check.** Every change is reviewed by two personas, each in its own context: the architect
for conformance to the design, and the code reviewer for the code itself. In a storyline that means each
configured review step (``reviews`` in ``devteam.toml``) is bound, declared or ``skipped: <reason>``, and
bound again strictly below the **last** row that binds ``implementation``: the code that merges is the
code as it last changed, so a fix after a review is reviewed again, by both. An ABSENT review is a review
nobody decided to skip.

What it cannot check: that the two reviews read the same commit, that neither saw the other's verdict,
and that each verdict is on the record. Those stay with scrum, at the gate.

**The roster guard.** A seat legitimately carries Bash, write tools and Agent. The property here is
narrower and blunter: **each agent file's grant must match its ``devteam.toml`` entry, and no seat may
hold a forbidden tool.** The roster is data, not a prefix: a ``dev-``-named file with no entry is drift
worth flagging, and membership is decided by the roster, so a rostered seat named without the prefix is
still checked.

**What this cannot enforce.** Frontmatter grants a tool; it cannot scope one. ``Edit`` and ``Write``
cannot be restricted to a path, so "QA is the only seat that writes tests" is prompt-level for the
implementer. ``Bash`` cannot be narrowed to one command, so "scrum is the only seat that touches the
board" is prompt-level too, and so are the architect's and scrum's edit scopes. Nothing in a repo can
see which seat is writing: a permission rule binds the whole session, and a commit carries no seat
identity. Every one of these rules falls back to the pull request diff, which is the guard. None is an
adversarial boundary, and none should be described as one.

Pure, plus filesystem reads.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from devteam.config import CODE_STEP, Config, read_text
from devteam.storyline import ABSENT, Storyline

#: The rows a design read must come before: the map, and the owner reading it.
DESIGN_ANCHORS = ("live_map", "owner_sanity_check")


def design_read_problems(storyline: Storyline, config: Config) -> List[str]:
    """Each configured design read that is not on the record above the first anchor row; ``[]`` is clean.

    The anchor is the first row, in document order, that binds any of :data:`DESIGN_ANCHORS`, declared
    or skipped (a skipped map still marks where the design would have reached the owner). Each read's
    earliest binding row, declared or skipped, must sit strictly above it.
    """
    if not config.design_reads:
        return []
    rows = storyline.rows
    anchor = next((i for i, row in enumerate(rows) if set(row.loop_steps) & set(DESIGN_ANCHORS)), None)
    found = []
    for read in config.design_reads:
        if storyline.states.get(read) == ABSENT:
            found.append(
                f"{read}: ABSENT; no storyline row binds it. A design read must be on the record before "
                f"the map, as declared (even when the answer is \"nothing here\") or as skipped: <reason>")
            continue
        if anchor is None:
            continue
        first = next(i for i, row in enumerate(rows) if read in row.loop_steps)
        if first >= anchor:
            found.append(
                f"{read}: first bound at {rows[first].step}, which is not above {rows[anchor].step} "
                f"({', '.join(s for s in rows[anchor].loop_steps if s in DESIGN_ANCHORS)}); the design "
                f"read must come before the map goes to the owner")
    if anchor is None:
        found.append(
            f"no row binds {' or '.join(DESIGN_ANCHORS)}, so the design reads have nothing to sit above; "
            f"the map is how the design reaches the owner")
    return found


#: The step every review must sit below: the last row that binds it is the last change to the code.
REVIEW_ANCHOR = CODE_STEP


def review_problems(storyline: Storyline, config: Config) -> List[str]:
    """Each configured review that is ABSENT, or not bound below the last anchor row; ``[]`` is clean.

    The anchor is the **last** row that binds :data:`REVIEW_ANCHOR`, declared or skipped: the code that
    merges is the code as it last changed, so a fix after a review needs both reviews again. Each review's
    last binding row must sit strictly below it.
    """
    if not config.reviews:
        return []
    rows = storyline.rows
    code = [i for i, row in enumerate(rows) if REVIEW_ANCHOR in row.loop_steps]
    anchor = code[-1] if code else None
    found = []
    for review in config.reviews:
        if storyline.states.get(review) == ABSENT:
            found.append(
                f"{review}: ABSENT; no storyline row binds it. Every change is reviewed below the code, as "
                f"declared or as skipped: <reason>")
            continue
        if anchor is None:
            continue
        last = max(i for i, row in enumerate(rows) if review in row.loop_steps)
        if last <= anchor:
            found.append(
                f"{review}: last bound at {rows[last].step}, which is not below {rows[anchor].step}, the last "
                f"{REVIEW_ANCHOR} row; the code that merges needs a review after it last changed")
    if anchor is None:
        found.append(
            f"no row binds {REVIEW_ANCHOR}, so the reviews have no code to sit below; bind it, as declared "
            f"or as skipped: <reason>")
    return found


# --- agent frontmatter ---------------------------------------------------------------------------

def _frontmatter_lines(text: str) -> List[str]:
    """The lines between the opening and closing ``---``. Anchored here so a *body* line beginning
    ``tools:`` (say, prose documenting this very mechanism) is never read as the grant. No frontmatter,
    or an unterminated one, yields ``[]``: trust none of it, and fail closed."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return lines[1:i]
    return []


def _strip_comment(value: str) -> str:
    """Drop a trailing ``#`` comment, so ``tools: Read  # why`` reads as ``Read``."""
    return value.split("#", 1)[0]


def _scalar(lines: List[str], key: str) -> Optional[str]:
    for line in lines:
        if line.startswith(f"{key}:"):
            value = _strip_comment(line[len(key) + 1:]).strip().strip("\"'")
            return value or None
    return None


def _tools(lines: List[str]) -> List[str]:
    """A ``tools:`` value: inline CSV, inline ``[a, b]``, or a block list of ``- Tool`` lines."""
    for i, line in enumerate(lines):
        if not line.startswith("tools:"):
            continue
        value = _strip_comment(line[len("tools:"):]).strip().strip("[]").strip()
        if value:
            return [t.strip().strip("\"'") for t in value.split(",") if t.strip()]
        out = []
        for nxt in lines[i + 1:]:
            stripped = nxt.strip()
            if not stripped.startswith("- "):
                break
            out.append(_strip_comment(stripped[2:]).strip().strip("\"'"))
        return out
    return []


def agent_frontmatter(path: Path) -> dict:
    """An agent file's ``name``, ``description`` and ``model`` (``None`` when absent) and ``tools``
    (``[]`` when absent, which the harness reads as *every* tool)."""
    lines = _frontmatter_lines(read_text(Path(path)))
    return {
        "name": _scalar(lines, "name"),
        "description": _scalar(lines, "description"),
        "model": _scalar(lines, "model"),
        "tools": _tools(lines),
    }


# --- the roster guard -----------------------------------------------------------------------------

def roster_problems(config: Config, agents_dir: Optional[Path] = None) -> List[str]:
    """Every way the agent files depart from the roster, one message each; ``[]`` is clean.

    Checks the files that **exist**. A roster entry with no file yet is not a problem: the roster can
    declare a seat before its prompt lands. A ``dev-``-named file with no entry **is**: an unregistered
    seat is drift.
    """
    directory = Path(agents_dir) if agents_dir is not None else config.resolve(config.paths.agents)
    if not directory.is_dir():
        return []
    markers = [m.lower() for m in config.forbidden_tools]
    found = []
    for path in sorted(directory.glob("*.md")):
        name = path.stem
        seat = config.seats.get(name)
        if seat is None:
            if name.startswith("dev-"):
                found.append(f"{name}: a dev-* agent file with no [seats.{name}] entry in devteam.toml")
            continue
        try:
            meta = agent_frontmatter(path)
        except ValueError as err:                     # not UTF-8: a finding about the file, not a crash
            found.append(f"{name}: {err}")
            continue
        if meta["name"] != name:
            found.append(
                f"{name}: frontmatter name: {meta['name']!r} differs from the file name; the harness "
                f"registers a seat by its name: line, so this seat cannot be spawned as {name!r}")
        tools = meta["tools"]
        if not tools:
            found.append(f"{name}: no tools: line in its frontmatter, so it inherits every tool (unrestricted)")
            continue
        forbidden = [(t, m) for t in tools for m in markers if m in t.lower()]
        for tool, marker in forbidden:
            found.append(f"{name}: holds {tool!r}, which matches {marker!r} in forbidden_tools")
        missing = sorted(seat.tools - set(tools))
        extra = sorted(set(tools) - seat.tools)
        if missing or extra:
            parts = ([f"missing {', '.join(missing)}"] if missing else []) + \
                    ([f"extra {', '.join(extra)}"] if extra else [])
            found.append(f"{name}: tools differ from devteam.toml: {'; '.join(parts)}")
        if meta["model"] is None:
            found.append(f"{name}: no model: line in its frontmatter; devteam.toml says {seat.model!r}")
        elif meta["model"] != seat.model:
            found.append(f"{name}: model {meta['model']!r} in its frontmatter; devteam.toml says {seat.model!r}")
    return found

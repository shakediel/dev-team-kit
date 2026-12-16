"""Three checks over the team's records: the design-read check, the review check and the roster guard.

**The design-read check.** Every design goes to the domain expert(s) and to data *before* the live map
goes to the owner. In a storyline that means each configured design read is bound by a row above the
first row that binds ``live_map`` or ``owner_sanity_check``. A read that happened is ``declared``, even
when its answer was "nothing here"; ``skipped: <reason>`` means the seat was not asked, and the reason
is on the record. An ABSENT read is the failure this check exists for: nobody decided to skip it.

What it cannot check: whether a skip's reason is one a reader could verify, and whether a declared
read's answer is actually on the record. Those stay with scrum, at the handshake and at the gate.

**The review check.** Every change is reviewed by two personas, each in its own context: the architect for
conformance to the design, and the code reviewer for the code itself. In a storyline the check reads each
merge (a row that binds ``squash_merge``) with its stretch: the rows between the last row above it that
changes the code (one that binds ``implementation``, or ``pr_review``, where the pull request is worked to
green CI), or the merge before it if that is later, and the merge. Each configured review step (``reviews`` in
``devteam.toml``) that is declared must be bound strictly inside every stretch, so the code that merges was
reviewed after it last changed: a fix after a review, or a push while the pull request is worked, is reviewed
again, by both, and a review below the merge it should have gated is a problem. Two pull requests open at
once, each reviewed and merged in turn, pass, and so does a charter that merges again after a fix; but the
check reads one line of rows and cannot tell two pull requests apart, so a build of one recorded between the
other's review and its merge counts as a change above that merge. A review bound again after the last merge
gates nothing and is not refused. A review that is skipped is skipped once, for the whole charter, with one
reason (the parser allows no more): its one row sits in the last stretch, where the review would have run
last, and it waives the review for every merge of the charter, so its reason must cover each; scrum holds
that. A review skipped in the row that skips the last change to the code, with no merge between that row and
the last merge, or in the row that skips the merge, passes: nothing to review. A skipped row of a code step
anchors as a declared one does, since it marks where its step would have run, as a skipped map does for the
design reads: put a skipped ``pr_review`` where the pull request would have been. A declared row that both
changes the code and merges it is a problem wherever it sits: it merged a change no review read. A skipped
one, that skips the code and the merge together, is not. An ABSENT review is a review nobody decided to skip,
and a storyline with no row that changes the code, or no merge below the last one, leaves the reviews nothing
to sit between.

What it cannot check: that the storyline records every push (a push with no row of its own leaves the
check green), that the two reviews read the same commit, that neither saw the other's verdict, that the
last round raised no blocking finding, and that each verdict is on the record and was given after the
production code last changed. Those stay with scrum, at the merge and the gate.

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

from devteam.config import CODE_STEP, CODE_STEPS, MERGE_STEP, Config, read_text
from devteam.storyline import ABSENT, DECLARED, SKIPPED, Storyline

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


#: The steps every review must sit below: the last row that binds either is the last change to the code.
REVIEW_ANCHORS = CODE_STEPS


def review_problems(storyline: Storyline, config: Config) -> List[str]:
    """Each configured review that is ABSENT, or missing from a stretch between a change to the code and
    its merge; ``[]`` is clean.

    A stretch runs from the last row above a merge that binds any of :data:`REVIEW_ANCHORS`, declared or
    skipped, or from the merge before it if that is later, to that merge. A declared review must be bound
    strictly inside every stretch; a skipped one, skipped once for the charter, inside the last, unless it
    is skipped in the row where the last stretch starts, when that row skips the code, or in the row that
    skips the merge.
    """
    if not config.reviews:
        return []
    rows = storyline.rows

    def changes(i):
        return ", ".join(s for s in rows[i].loop_steps if s in REVIEW_ANCHORS)

    def start(i, merged):
        if not set(rows[i].loop_steps) & set(REVIEW_ANCHORS):
            return f"{rows[i].step} ({MERGE_STEP}), the merge before it"
        if rows[i].state == SKIPPED:
            return f"{rows[i].step} ({changes(i)}, skipped), where the code would last have changed above it"
        return f"{rows[i].step} ({changes(i)}), the last change to the code above {rows[merged].step}"

    code = [i for i, row in enumerate(rows) if set(row.loop_steps) & set(REVIEW_ANCHORS)]
    anchor = code[-1] if code else None
    merges = [i for i, row in enumerate(rows) if MERGE_STEP in row.loop_steps]
    # A stretch starts at the later of the last change to the code above its merge and the merge before
    # it: two merges back to back each need a review of their own.
    stretches = [(max([c for c in code if c < m] + [p for p in merges if p < m]), m)
                 for m in merges if any(c < m for c in code)]
    found = []
    for review in config.reviews:
        state = storyline.states.get(review)
        if state == ABSENT:
            found.append(
                f"{review}: ABSENT; no storyline row binds it. Every change is reviewed below the code, as "
                f"declared or as skipped: <reason>")
            continue
        bound = [i for i, row in enumerate(rows) if review in row.loop_steps]
        held = stretches if state != SKIPPED else stretches[-1:]
        for change, merged in held:
            if any(change < i < merged for i in bound):
                continue
            skips_code = bound[0] == change and set(rows[change].loop_steps) & set(REVIEW_ANCHORS)
            if state == SKIPPED and (skips_code or bound[0] == merged):
                continue  # skipped in the row that skips the code or the merge: nothing to review
            span = f"between {start(change, merged)}, and {rows[merged].step} ({MERGE_STEP})"
            if merged in bound:
                found.append(
                    f"{review}: bound in {rows[merged].step} with {MERGE_STEP}, the merge's own row; the "
                    f"review is its own row, {span}")
            elif state == SKIPPED:
                found.append(
                    f"{review}: skipped at {rows[bound[0]].step}, which is not {span}; a skip sits where the "
                    f"review would have run last, and its one reason covers the charter")
            else:
                at = ", ".join(rows[i].step for i in bound)
                which = "which is not" if len(bound) == 1 else "none of them"
                why = ("the code that merges needs a review after it last changed, before it merges"
                       if set(rows[change].loop_steps) & set(REVIEW_ANCHORS)
                       else "each merge needs a review of its own")
                found.append(f"{review}: bound at {at}, {which} {span}; {why}")
    if anchor is None:
        found.append(
            f"no row binds {' or '.join(REVIEW_ANCHORS)}, so the reviews have no code to sit below; bind "
            f"{CODE_STEP}, as declared or as skipped: <reason>")
    for i, row in enumerate(rows):
        merges_code = MERGE_STEP in row.loop_steps and set(row.loop_steps) & set(REVIEW_ANCHORS)
        if row.state == DECLARED and merges_code:
            # Wherever it sits, it merged a change no review read: the merge is its own row.
            found.append(
                f"{row.step} binds {MERGE_STEP} with {changes(i)}, which changes the code; the merge is its "
                f"own row, below the code and the reviews")
    merged_last = any(m > anchor for m in merges) if anchor is not None else False
    if anchor is not None and not merged_last and MERGE_STEP not in rows[anchor].loop_steps and (
            storyline.states.get(MERGE_STEP) == SKIPPED):
        # A skipped step has one row, so binding the merge again below would not parse.
        found.append(
            f"no row below {rows[anchor].step}, the last row that changes the code, binds {MERGE_STEP}, so "
            f"the reviews have no merge to sit above; {MERGE_STEP} is skipped at {rows[merges[0]].step}, "
            f"and a skipped step has one row: move that row below {rows[anchor].step}")
    elif anchor is not None and not merged_last and MERGE_STEP not in rows[anchor].loop_steps and merges:
        # Declared above only: a skipped row below would contradict it and not parse.
        found.append(
            f"no row below {rows[anchor].step}, the last row that changes the code, binds {MERGE_STEP}, so "
            f"the reviews have no merge to sit above; {MERGE_STEP} is declared at {rows[merges[-1]].step}, "
            f"above it: bind {MERGE_STEP}, declared, in a row below {rows[anchor].step}")
    elif anchor is not None and not merged_last and MERGE_STEP not in rows[anchor].loop_steps:
        found.append(
            f"no row below {rows[anchor].step}, the last row that changes the code, binds {MERGE_STEP}, so "
            f"the reviews have no merge to sit above; bind {MERGE_STEP}, as declared or as skipped: <reason>")
    elif anchor is None and not merges:
        found.append(
            f"no row binds {MERGE_STEP}, so the reviews have no merge to sit above; bind {MERGE_STEP}, as "
            f"declared or as skipped: <reason>")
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
    # Any case, on every platform: glob minds case on Linux and not on Windows.
    for path in sorted(p for p in directory.iterdir() if p.suffix.lower() == ".md"):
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
        except OSError as err:                        # a folder by that name, or a file it cannot open
            found.append(f"{name}: cannot read {path.name}: {err.strerror or err}")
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

"""Track pages: one HTML page per large effort, drawn entirely from its JSON data block.

A track page shows an effort's dependency map, its steps, the gaps found on the way, the owner's
decisions and a dated log. Scrum edits the data block by hand at every card move, so a stray comma, an
edge to a removed node or two boxes on one cell would leave the owner a blank page or a wrong map. These
checks hold the block's structure, page by page:

* the block parses, and its required fields are there;
* node ids are unique, every edge names two nodes, every node's step, kind and status are known;
* no two map boxes share a cell, and every column exists;
* no map edge passes behind a box it does not connect, under the page's own routing;
* ``as_of`` is the newest log date;
* an ``issue_url``, when given, is https.

And across pages: **every page carries the same page code** (everything except its ``<title>`` and its
data block). A page is made by copying another, so a change to the drawing must reach every page.

Pure, text in, findings out.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Mapping, Tuple

NODE_STATUSES = {"open", "in_progress", "merged", "gap", "reached"}
NODE_KINDS = {"build", "fix", "design", "milestone"}
GAP_STATUSES = {"open", "captured", "closed"}

_REQUIRED = ("title", "as_of", "columns", "steps", "nodes", "edges", "gaps", "log")
_BLOCK = re.compile(r'<script type="application/json" id="track">(.*?)</script>', re.S)
_TITLE = re.compile(r"<title>.*?</title>", re.S)
#: The map's geometry as the page's own drawing code declares it, so the routing rule follows the page.
_GEOMETRY = re.compile(r"var X0 = (\d+), COLW = (\d+), NW = (\d+), NH = (\d+), Y0 = (\d+), ROWH = (\d+);")


class TrackError(ValueError):
    """A page whose data block cannot be read at all."""


def track_data(text: str) -> dict:
    """The page's data block, parsed. Raises :class:`TrackError` when it is missing or does not parse."""
    found = _BLOCK.search(text.lstrip("﻿"))
    if not found:
        raise TrackError('no track data block: expected <script type="application/json" id="track">')
    try:
        data = json.loads(found.group(1))
    except json.JSONDecodeError as err:
        raise TrackError(f"the track data block does not parse: {err}") from None
    if not isinstance(data, dict):
        raise TrackError("the track data block must be a JSON object")
    return data


def track_problems(text: str) -> List[str]:
    """Every way a page's data block is one the page cannot draw correctly; ``[]`` is clean."""
    try:
        data = track_data(text)
    except TrackError as err:
        return [str(err)]
    missing = [key for key in _REQUIRED if key not in data]
    if missing:
        return [f"the data block is missing {', '.join(missing)}"]
    for key in ("columns", "steps", "nodes", "edges", "gaps", "log"):
        if not isinstance(data[key], list):
            return [f"{key} must be a list"]

    # Scrum edits this block by hand, so every entry is checked for its shape before it is read: an entry
    # that is a bare string is a finding, never an AttributeError that hides every other finding.
    found: List[str] = []
    for key, what in (("steps", "step"), ("edges", "edge"), ("gaps", "gap"), ("log", "log entry")):
        found += [f"a {what} is not an object: {entry!r}" for entry in data[key] if not isinstance(entry, dict)]
    steps = {s.get("id") for s in data["steps"] if isinstance(s, dict) and isinstance(s.get("id"), str)}
    nodes: Dict[str, dict] = {}
    for n in data["nodes"]:
        if not isinstance(n, dict):
            found.append(f"a node is not an object: {n!r}")
            continue
        if not isinstance(n.get("id"), str) or not n["id"]:
            found.append(f"a node's id must be a non-empty string: {n.get('id')!r}")
            continue
        if n["id"] in nodes:
            found.append(f"two nodes share an id: {n['id']}")
        nodes[n["id"]] = n
        for field, known in (("kind", NODE_KINDS), ("status", NODE_STATUSES)):
            if n.get(field) not in known:
                found.append(f"node {n['id']}: {field} {n.get(field)!r} is not one of {', '.join(sorted(known))}")
        if n.get("step") not in steps:
            found.append(f"node {n['id']}: step {n.get('step')!r} is not a step id")
    for e in (e for e in data["edges"] if isinstance(e, dict)):
        for end in ("from", "to"):
            if not isinstance(e.get(end), str) or e.get(end) not in nodes:
                found.append(f"edge {e.get('from')!r} -> {e.get('to')!r} names {e.get(end)!r}, which is not a node")

    cells: Dict[Tuple[int, int], str] = {}
    for n in nodes.values():
        if n.get("map") is False:
            continue
        col, row = n.get("col"), n.get("row")
        if not (isinstance(col, int) and 0 <= col < len(data["columns"])):
            found.append(f"node {n['id']}: col {col!r} has no column (there are {len(data['columns'])})")
            continue
        if not (isinstance(row, int) and row >= 0):
            found.append(f"node {n['id']}: row {row!r} must be a whole number, 0 or more")
            continue
        if (col, row) in cells:
            found.append(f"nodes {cells[(col, row)]} and {n['id']} sit on the same cell (col {col}, row {row})")
        cells[(col, row)] = n["id"]

    bad_gaps = sorted({str(g.get("status")) for g in data["gaps"] if isinstance(g, dict)} - GAP_STATUSES)
    if bad_gaps:
        found.append(f"gap status {', '.join(bad_gaps)} is not one of {', '.join(sorted(GAP_STATUSES))}")
    entries = [entry for entry in data["log"] if isinstance(entry, dict)]
    if not entries:
        found.append("the log is empty; every update appends a dated entry and sets as_of")
    else:
        newest = max(str(entry.get("date")) for entry in entries)
        if data["as_of"] != newest:
            found.append(f"as_of {data['as_of']!r} is not the newest log date ({newest!r})")
    url = data.get("issue_url")
    if url is not None and not (isinstance(url, str) and url.startswith("https://")):
        found.append(f"issue_url {url!r} must be an https URL")

    if not found:
        try:
            crossings = edges_behind_boxes(text)
        except TrackError as err:
            return [str(err)]
        found += [f"edge {a} -> {b} is drawn behind {box}, which it does not connect" for a, b, box in crossings]
    return found


def edges_behind_boxes(text: str) -> List[Tuple[str, str, str]]:
    """Each ``(from, to, box)`` where the page's own routing draws an edge behind a box it does not connect.

    Mirrors the map code in the page's script. A same-column edge runs down the box centre. A
    cross-column edge leaves its source's right side on the source's row, turns in a channel 12px left of
    the target (fanned out 6px apart when several enter one target) and runs in at the target's height;
    three or more from one source column share one channel into the target's centre. Boxes are drawn over
    edges, so a segment through a box's interior is hidden by it, and reads as a dependency on that box.
    """
    geometry = _GEOMETRY.search(text)
    if not geometry:
        raise TrackError("the page's map geometry line (var X0 = ..., ROWH = ...;) is missing or changed")
    x0, colw, nw, nh, y0, rowh = map(int, geometry.groups())
    data = track_data(text)
    by_id = {n["id"]: n for n in data["nodes"]}
    shown = [n for n in data["nodes"] if n.get("map") is not False]

    def corner(n):
        return x0 + n["col"] * colw, y0 + n["row"] * rowh

    def box(n):
        x, y = corner(n)
        if n.get("kind") == "milestone":   # the diamond from y - 2, its name to y + 46, its sub-label to y + 60
            return x, y - 2, x + nw, y + (60 if n.get("sub") else 46)
        return x, y, x + nw, y + nh

    found = set()

    def route(s, t, *points):
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            for n in shown:
                left, top, right, bottom = box(n)
                if n["id"] not in (s["id"], t["id"]) and (
                        min(x1, x2) < right and max(x1, x2) > left and min(y1, y2) < bottom and max(y1, y2) > top):
                    found.add((s["id"], t["id"], n["id"]))

    into: Dict[str, list] = {}
    for e in data["edges"]:
        s, t = by_id.get(e["from"]), by_id.get(e["to"])
        if s is None or t is None or s.get("map") is False or t.get("map") is False:
            continue
        if s["col"] != t["col"]:
            into.setdefault(t["id"], []).append(s)
            continue
        (sx, sy), (_, ty) = corner(s), corner(t)
        route(s, t, (sx + nw / 2, sy + nh), (sx + nw / 2, ty - 2 if t.get("kind") == "milestone" else ty))

    for tid, sources in into.items():
        t = by_id[tid]
        tx, ty = corner(t)
        tcy, chx = ty + nh / 2, tx - 12
        groups: Dict[int, list] = {}
        for s in sources:
            groups.setdefault(s["col"], []).append(s)
        one_by_one = [s for col in sorted(groups) if len(groups[col]) < 3 for s in groups[col]]
        entry = {s["id"]: (chx, tcy) for s in one_by_one}
        if len(sources) > 1:
            below = sorted((s for s in one_by_one if s["row"] > t["row"]), key=lambda s: s["row"])
            above = sorted((s for s in one_by_one if s["row"] < t["row"]), key=lambda s: -s["row"])
            for side, sign in ((below, 1), (above, -1)):
                for i, s in enumerate(side):
                    entry[s["id"]] = (chx - 6 * (len(side) - 1 - i), tcy + sign * 6 * (i + 1))
        for s in sources:
            sx, sy = corner(s)
            ex, ey = entry.get(s["id"], (chx, tcy))   # a shared channel enters at the target's centre
            route(s, t, (sx + nw, sy + nh / 2), (ex, sy + nh / 2), (ex, ey), (tx - 2, ey))
    return sorted(found)


def page_code(text: str) -> str:
    """A page minus its ``<title>`` and its data block, line endings normalised: the code common to every page."""
    code = _TITLE.sub("<title></title>", text.lstrip("﻿").replace("\r\n", "\n"), count=1)
    return _BLOCK.sub('<script type="application/json" id="track"></script>', code, count=1)


def page_code_problems(pages: Mapping[str, str]) -> List[str]:
    """Each page whose code differs from the first page's (by sorted name); ``[]`` when all agree."""
    names = sorted(pages)
    if len(names) < 2:
        return []
    reference = page_code(pages[names[0]])
    return [f"{name}: page code differs from {names[0]}; a page is made by copying another, so a change "
            f"to the drawing must reach every page" for name in names[1:] if page_code(pages[name]) != reference]

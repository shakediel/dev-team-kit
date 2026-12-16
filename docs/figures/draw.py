"""Draws the README figures as SVG, each in a light and a dark version for GitHub's <picture> element.

Run it from the kit's root:

    python docs/figures/draw.py

tests/test_figures.py holds every committed figure to what this draws now. The track map is drawn from the
example's track page data and the dev map from the example's two T6 receipts, so a change to either shows
up as a stale figure, never as a picture that quietly disagrees with its data. Standard library only.
"""

import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

#: GitHub's own foreground and canvas colours, so a figure sits on the page like its text does.
THEMES = {
    "light": {"fg": "#1f2328", "muted": "#59636e", "line": "#8c959f", "faint": "#d1d9e0", "stripe": "#f6f8fa",
              "card": "#ffffff", "bad": "#cf222e", "good": "#1a7f37", "tint": 0.10,
              "owner": "#bc4c00", "scrum": "#8250df", "architect": "#0969da", "domain": "#1a7f37",
              "data": "#bf3989", "qa": "#9a6700", "implementer": "#1b7c83", "reviewer": "#6a7a00"},
    "dark": {"fg": "#e6edf3", "muted": "#9198a1", "line": "#656c76", "faint": "#3d444d", "stripe": "#151b23",
             "card": "#0d1117", "bad": "#ff7b72", "good": "#3fb950", "tint": 0.16,
             "owner": "#ffa657", "scrum": "#d2a8ff", "architect": "#79c0ff", "domain": "#7ee787",
             "data": "#ff9bce", "qa": "#e3b341", "implementer": "#56d4dd", "reviewer": "#c3d14f"},
}


def _n(v) -> str:
    return ("%.1f" % v).rstrip("0").rstrip(".")


def text_width(s: str, size: float, mono: bool = False, bold: bool = False) -> float:
    """A generous estimate of a label's drawn width, so a layout can refuse a label that would overflow."""
    if mono:
        return len(s) * size * 0.61
    em = 0.0
    for ch in s:
        if ch in "il.,:;'|!":
            em += 0.27
        elif ch in "fjrt()[]-·\"":
            em += 0.36
        elif ch == " ":
            em += 0.29
        elif ch in "mwMW":
            em += 0.86
        elif ch.isupper():
            em += 0.66
        elif ch.isdigit():
            em += 0.56
        else:
            em += 0.54
    return em * size * (1.07 if bold else 1.0)


def fits(s: str, size: float, room: float, mono: bool = False, bold: bool = False) -> str:
    if text_width(s, size, mono, bold) > room:
        raise ValueError(f"label {s!r} does not fit in {room:g}px at {size:g}px")
    return s


class Svg:
    """A small SVG writer: native shapes and text only, no script, no style sheet, no external resource."""

    def __init__(self, width: float, height: float, label: str, theme: str):
        self.width, self.height, self.label = width, height, label
        self.c = THEMES[theme]
        self.body = []
        self.markers = {}

    def arrow(self, key: str) -> str:
        self.markers[f"arrow-{key}"] = self.c[key]
        return f"url(#arrow-{key})"

    def rect(self, x, y, w, h, *, rx=6, fill="none", opacity=None, stroke="none", sw=1.0, dash=None):
        extra = (f' fill-opacity="{_n(opacity)}"' if opacity is not None else "") + \
                (f' stroke-dasharray="{dash}"' if dash else "")
        self.body.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" rx="{_n(rx)}" '
                         f'fill="{fill}" stroke="{stroke}" stroke-width="{_n(sw)}"{extra}/>')

    def card(self, x, y, w, h, color, *, rx=6, sw=1.25):
        """An opaque card in the canvas colour, tinted and outlined in `color`, so lines never show through."""
        self.rect(x, y, w, h, rx=rx, fill=self.c["card"])
        self.rect(x, y, w, h, rx=rx, fill=color, opacity=self.c["tint"], stroke=color, sw=sw)

    def text(self, x, y, parts, *, size=13, anchor="start", rotate=None):
        """`parts` is a string, or a list of (text, colour key or hex, bold, mono) runs on one baseline."""
        if isinstance(parts, str):
            parts = [(parts, "fg", False, False)]
        runs = []
        for s, color, bold, mono in parts:
            attrs = f' fill="{self.c.get(color, color)}"'
            attrs += ' font-weight="600"' if bold else ""
            attrs += f' font-family="{MONO}"' if mono else ""
            runs.append(f"<tspan{attrs}>{escape(s)}</tspan>")
        turn = f' transform="rotate({rotate} {_n(x)} {_n(y)})"' if rotate else ""
        self.body.append(f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" text-anchor="{anchor}"{turn}>'
                         + "".join(runs) + "</text>")

    def path(self, d, *, stroke, sw=1.25, dash=None, marker=None):
        extra = (f' stroke-dasharray="{dash}"' if dash else "") + (f' marker-end="{marker}"' if marker else "")
        self.body.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{_n(sw)}" '
                         f'stroke-linecap="round" stroke-linejoin="round"{extra}/>')

    def circle(self, cx, cy, r, *, fill, stroke="none", sw=1.0):
        self.body.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{fill}" stroke="{stroke}" '
                         f'stroke-width="{_n(sw)}"/>')

    def render(self) -> str:
        defs = "".join(
            f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
            f'markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" '
            f'fill="{color}"/></marker>' for mid, color in sorted(self.markers.items()))
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(self.width)} {_n(self.height)}" '
                f'width="{_n(self.width)}" height="{_n(self.height)}" role="img" '
                f'aria-label="{escape(self.label, {chr(34): "&quot;"})}" font-family="{SANS}">')
        return "\n".join([head, f"<title>{escape(self.label)}</title>", f"<defs>{defs}</defs>", *self.body,
                          "</svg>"]) + "\n"


# --- The loop ---------------------------------------------------------------------------------------

#: The seats' lanes, left to right: (colour key, header, model).
LANES = (("owner", "owner", "you"), ("scrum", "scrum", "sonnet"), ("architect", "architect", "opus"),
         ("reviewer", "code reviewer", "opus"),
         ("domain", "domain expert", "opus"), ("data", "data", "opus"), ("qa", "QA", "opus"),
         ("implementer", "implementer", "sonnet"))

#: The loop as a task runs it: one row per storyline step, each cell (lane or lanes, label, loop step id).
#: Cells in one row run side by side. The PR-time map is a second live_map row, read by the owner like the
#: first. The template storyline's two design reads (S2, S3) run side by side in one row, so its thirteen
#: rows draw as twelve.
LOOP_ROWS = (
    ((("scrum", "architect"), "charter handshake", "charter_handshake"),),
    (("domain", "design read", "consult_domain"), ("data", "design read", "consult_data")),
    (("architect", "live map", "live_map"),),
    (("owner", "reads the map", "owner_sanity_check"),),
    (("qa", "tests, red first", "qa"),),
    (("implementer", "builds to green", "implementation"),),
    (("implementer", "pull request", "pr_review"), ("architect", "PR-time map", "live_map")),
    (("architect", "conformance", "conformance"), ("reviewer", "code review", "code_review")),
    (("owner", "reads PR map", "owner_sanity_check"),),
    (("scrum", "squash merge", "squash_merge"),),
    (("scrum", "the gate", "gate"),),
    (("architect", "dev blog", "dev_blog"),),
)

#: The hand-offs drawn, as ((row, cell), (row, cell)).
LOOP_FLOW = (((0, 0), (1, 0)), ((0, 0), (1, 1)), ((1, 0), (2, 0)), ((1, 1), (2, 0)), ((2, 0), (3, 0)),
             ((3, 0), (4, 0)), ((4, 0), (5, 0)), ((5, 0), (6, 0)), ((5, 0), (6, 1)), ((6, 0), (7, 0)),
             ((6, 1), (7, 0)), ((6, 0), (7, 1)),
             ((7, 0), (8, 0)), ((7, 1), (8, 0)), ((8, 0), (9, 0)), ((9, 0), (10, 0)), ((10, 0), (11, 0)))

#: Short notes beside a row, in the lanes to its right: (row, [(text, colour, bold, mono), ...]).
LOOP_NOTES = (
    (2, [("◂ every design read sits above this row: ", "muted", False, False),
         ("devteam check", "fg", False, True)]),
    (3, [("◂ the shape of the change, before any code", "muted", False, False)]),
    (7, [("◂ in rounds until neither blocks, below the code, above the merge: ", "muted", False, False),
         ("devteam check", "fg", False, True)]),
    (8, [("◂ the PR-time map, at the reviewed head, before merge", "muted", False, False)]),
    (10, [("◂ every done item, on evidence", "muted", False, False)]),
)

LOOP_PHASES = (("before code", 0, 3), ("build and review", 4, 8), ("ship", 9, 11))


def draw_loop(theme: str) -> str:
    gutter, lane_w, top, pitch, node_h = 44, 120, 60, 48, 30
    width, height = gutter + lane_w * len(LANES), top + pitch * len(LOOP_ROWS) + 8
    svg = Svg(width, height, "The dev loop: thirteen steps, each in its seat's lane, from the charter handshake "
                             "to the dev blog. Once the pull request is open, two personas, the architect and the "
                             "code reviewer, review it in rounds until neither blocks, and the owner reads the dev "
                             "map twice: before code and before merge.",
              theme)
    c = svg.c
    lane_index = {key: i for i, (key, _h, _m) in enumerate(LANES)}

    def lane_x(key):
        return gutter + lane_w * lane_index[key]

    for i, (key, header, model) in enumerate(LANES):
        x = gutter + lane_w * i
        if i % 2 == 0:
            svg.rect(x, 0, lane_w, height, rx=0, fill=c["stripe"])
        svg.text(x + lane_w / 2, 24, [(fits(header, 13, lane_w - 8, bold=True), key, True, False)], anchor="middle")
        svg.text(x + lane_w / 2, 41, [(model, "muted", False, False)], size=11.5, anchor="middle")
    svg.path(f"M{gutter},52 H{width}", stroke=c["faint"], sw=1)

    for label, first, last in LOOP_PHASES:
        y0, y1 = top + pitch * first + 6, top + pitch * (last + 1) - 6
        svg.path(f"M36,{_n(y0)} H30 V{_n(y1)} H36", stroke=c["line"], sw=1)
        svg.text(20, (y0 + y1) / 2, [(fits(label, 11.5, y1 - y0), "muted", False, False)], size=11.5,
                 anchor="middle", rotate=-90)
    for _label, first, _last in LOOP_PHASES[1:]:
        svg.path(f"M{gutter},{_n(top + pitch * first)} H{width}", stroke=c["faint"], sw=1, dash="4 4")

    cells = {}
    for r, row in enumerate(LOOP_ROWS):
        y = top + pitch * r + (pitch - node_h) / 2
        for k, (lanes, label, _step) in enumerate(row):
            lanes = (lanes,) if isinstance(lanes, str) else lanes
            x0, x1 = lane_x(lanes[0]) + 6, lane_x(lanes[-1]) + lane_w - 6
            exit_x = lane_x(lanes[-1]) + lane_w / 2
            cells[(r, k)] = (x0, x1, y, exit_x, lanes[-1], label)

    marker = svg.arrow("line")
    for (src, dst) in LOOP_FLOW:
        sx, sy = cells[src][3], cells[src][2] + node_h
        tx, ty = cells[dst][3], cells[dst][2]
        bend = ty - 12
        d = f"M{_n(sx)},{_n(sy)} V{_n(bend)} H{_n(tx)} V{_n(ty)}" if sx != tx else f"M{_n(sx)},{_n(sy)} V{_n(ty)}"
        svg.path(d, stroke=c["line"], sw=1.25, marker=marker)

    for (r, _k), (x0, x1, y, _ex, key, label) in sorted(cells.items()):
        owner = key == "owner"
        svg.card(x0, y, x1 - x0, node_h, c[key], sw=2 if owner else 1.25)
        svg.text((x0 + x1) / 2, y + node_h / 2 + 4.5, [(fits(label, 12.5, x1 - x0 - 10, bold=owner), "fg", owner, False)],
                 size=12.5, anchor="middle")

    for r, parts in LOOP_NOTES:
        rightmost = max(lane_index[lanes if isinstance(lanes, str) else lanes[-1]]
                        for lanes, _l, _s in LOOP_ROWS[r])
        x = gutter + lane_w * (rightmost + 1) + 8
        fits("".join(p[0] for p in parts), 12, width - x - 6)
        svg.text(x, top + pitch * r + pitch / 2 + 4.5, parts, size=12)
    return svg.render()


# --- The dev map: the example's T6 modules panel, before and after the fix ---------------------------

#: An edge line of a receipt's Mermaid block. Node ids are the module names behind ``m_`` (devmap.mermaid_id).
_EDGE = re.compile(r"^\s*m_(\S+) (-->|-\.->) m_(\S+)\s*$")

#: Where each module of the example sits: centre x, centre y, and the short name drawn in its box.
MODULE_AT = {
    "briefing.api.endpoint": (440, 48, "endpoint"),
    "briefing.sleep.metrics": (105, 198, "metrics"),
    "briefing.wake": (275, 198, "wake"),
    "briefing.consent": (405, 198, "consent"),
    "briefing.forecast.traffic": (565, 198, "traffic"),
    "briefing.forecast.heart_rate": (725, 198, "heart_rate"),
    "briefing.forecast._model": (725, 288, "_model"),
    "briefing.history.store": (440, 400, "store"),
}

#: The packages, drawn as dashed boxes: (name, x, y, width, height).
PACKAGES = (("briefing.api", 376, 14, 128, 82), ("briefing.sleep", 20, 150, 170, 96),
            ("briefing", 210, 150, 260, 96), ("briefing.forecast", 490, 150, 370, 190),
            ("briefing.history", 330, 362, 220, 78))


def receipt_edges(root: Path):
    """The import edges of the example's first PR-time map and of the map after the fix, as
    (importer, imported, "solid" or "deferred")."""
    def edges(name):
        text = (root / "example" / "dev-maps" / name).read_text(encoding="utf-8")
        block = re.search(r"```mermaid\n(.*?)```", text, re.S).group(1)
        found = set()
        for line in block.splitlines():
            m = _EDGE.match(line)
            if m:
                found.add((m.group(1), m.group(3), "deferred" if m.group(2) == "-.->" else "solid"))
        return found
    return edges("T6-pr.md"), edges("T6-pr2.md")


def _clip(cx, cy, tx, ty, w, h):
    """Where the line from a box's centre towards (tx, ty) leaves the box."""
    dx, dy = tx - cx, ty - cy
    scale = min((w / 2) / abs(dx) if dx else float("inf"), (h / 2) / abs(dy) if dy else float("inf"))
    return cx + dx * scale, cy + dy * scale


def draw_devmap(theme: str, root: Path) -> str:
    before, after = receipt_edges(root)
    removed = before - after
    named = {m for e in before | after for m in e[:2]}
    if named != set(MODULE_AT):
        raise ValueError(f"the T6 receipts name modules the figure does not place: {sorted(named ^ set(MODULE_AT))}")
    if {e[:2] for e in removed} != {("briefing.api.endpoint", "briefing.forecast._model")} or after - before:
        raise ValueError("the figure draws one removed edge, endpoint to forecast._model; the receipts changed")
    svg = Svg(880, 452, "The example's module graph at PR time. The endpoint imported the forecast's private "
                        "model, across packages; both reviewers blocked it at the review, and the fix "
                        "removed that one edge.", theme)
    c = svg.c
    node_w, node_h = 104, 30
    for name, x, y, w, h in PACKAGES:
        svg.rect(x, y, w, h, rx=10, stroke=c["line"], sw=1, dash="5 4")
        svg.text(x + 10, y + h - 9, [(fits(name, 11.5, w - 20, mono=True), "muted", False, True)], size=11.5)

    marker, deferred_at = svg.arrow("line"), []
    for src, dst, kind in sorted(after):
        (sx, sy, _a), (tx, ty, _b) = MODULE_AT[src], MODULE_AT[dst]
        x0, y0 = _clip(sx, sy, tx, ty, node_w, node_h)
        x1, y1 = _clip(tx, ty, sx, sy, node_w + 6, node_h + 6)
        svg.path(f"M{_n(x0)},{_n(y0)} L{_n(x1)},{_n(y1)}", stroke=c["line"], sw=1.25,
                 dash="5 4" if kind == "deferred" else None, marker=marker)
        if kind == "deferred":
            deferred_at.append(((x0 + x1) / 2, (y0 + y1) / 2))
    for mx_, my_ in deferred_at:   # a deferred import: imported inside a function, here the consent branch
        label = "only with consent"
        w = text_width(label, 11) + 10
        svg.rect(mx_ - w / 2, my_ - 9, w, 17, rx=8, fill=c["card"], stroke=c["faint"], sw=1)
        svg.text(mx_, my_ + 3.5, [(label, "muted", False, False)], size=11, anchor="middle")

    ex, ey, _ = MODULE_AT["briefing.api.endpoint"]
    mx, my, _ = MODULE_AT["briefing.forecast._model"]
    start, end = (ex + node_w / 2, ey), (mx + node_w / 2 + 3, my)
    svg.path(f"M{_n(start[0])},{_n(start[1])} C845,{_n(ey)} 845,{_n(my)} {_n(end[0])},{_n(end[1])}",
             stroke=c["bad"], sw=2, dash="7 5", marker=svg.arrow("bad"))
    svg.circle(722, 100, 9, fill=c["card"], stroke=c["bad"], sw=2)
    svg.path("M718,96 L726,104 M726,96 L718,104", stroke=c["bad"], sw=2)
    svg.text(690, 24, [(fits("the private import the review caught", 12.5, 300, bold=True), "bad", True, False)],
             size=12.5, anchor="middle")
    svg.text(690, 40, [("first PR-time map; the fix removed it", "muted", False, False)], size=11.5,
             anchor="middle")

    for name, (x, y, short) in MODULE_AT.items():
        private = short.startswith("_")
        svg.card(x - node_w / 2, y - node_h / 2, node_w, node_h, c["bad"] if private else c["architect"])
        svg.text(x, y + 4.5, [(fits(short, 12.5, node_w - 12, mono=True), "fg", False, True)], size=12.5,
                 anchor="middle")
    svg.text(725, 322, [("private to the forecast", "muted", False, False)], size=11, anchor="middle")
    return svg.render()


# --- The track map: the example's track page, drawn from its own data block -----------------------------

#: How each edge is routed, so no line crosses a box or another line: (exit dy, turn before the target's
#: column by this many px or None for a straight line, entry dy).
TRACK_ROUTES = {
    ("T1", "T6"): (0, 10, -15), ("T2", "T6"): (0, 18, -5), ("T4", "T6"): (5, None, 5),
    ("T5", "T6"): (0, 26, 15), ("T3", "T4"): (-6, None, -6), ("T7", "T4"): (0, 12, 6),
    ("T3", "T7"): (4, 10, 0), ("T3", "T5"): (12, 20, 0), ("T6", "M1"): (None, None, None),
}


def track_data(root: Path) -> dict:
    page = (root / "example" / "tracks" / "morning-briefing.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'<script type="application/json" id="track">(.*?)</script>', page, re.S).group(1))


def draw_track(theme: str, root: Path) -> str:
    data = track_data(root)
    edges = {(e["from"], e["to"]): bool(e.get("critical")) for e in data["edges"]}
    if set(edges) != set(TRACK_ROUTES):
        raise ValueError(f"the track's edges changed; route them in TRACK_ROUTES: {sorted(set(edges) ^ set(TRACK_ROUTES))}")
    left, col_w, top, pitch, node_w, node_h = 20, 210, 48, 64, 176, 46
    rows = max(n["row"] for n in data["nodes"]) + 1
    svg = Svg(880, top + pitch * rows + 10, f"The track map of the worked example, {data['title'].lower()}: "
                                            "seven tasks and a milestone, with the critical path drawn bold.",
              theme)
    c = svg.c
    for i, title in enumerate(data["columns"]):
        svg.text(left + col_w * i + 6, 22, [(fits(title, 12.5, col_w - 12, bold=True), "muted", True, False)],
                 size=12.5)
    svg.path(f"M{left},34 H{880 - left}", stroke=c["faint"], sw=1)

    box = {}
    for n in data["nodes"]:
        x, y = left + col_w * n["col"] + 6, top + pitch * n["row"] + (pitch - node_h) / 2
        box[n["id"]] = (x, y, n)

    for (src, dst), critical in sorted(edges.items()):
        sx, sy, _ = box[src]
        tx, ty, _ = box[dst]
        out_dy, turn, in_dy = TRACK_ROUTES[(src, dst)]
        if out_dy is None:
            d = f"M{_n(sx + node_w / 2)},{_n(sy + node_h)} V{_n(ty)}"
        else:
            y0, y1 = sy + node_h / 2 + out_dy, ty + node_h / 2 + in_dy
            x0, x1 = sx + node_w, tx
            d = f"M{_n(x0)},{_n(y0)} H{_n(x1)}" if turn is None else \
                f"M{_n(x0)},{_n(y0)} H{_n(x1 - turn)} V{_n(y1)} H{_n(x1)}"
        svg.path(d, stroke=c["fg"] if critical else c["line"], sw=2.25 if critical else 1.25,
                 marker=svg.arrow("fg" if critical else "line"))

    gaps = {}
    for g in data.get("gaps", []):
        gaps.setdefault(g["where"], []).append(g["id"])
    for node_id, (x, y, n) in box.items():
        milestone = n["kind"] == "milestone"
        svg.card(x, y, node_w, node_h, c["owner"] if milestone else c["architect"], rx=8)
        if milestone:
            cy = y + 17
            svg.path(f"M{_n(x + 16)},{_n(cy - 6)} L{_n(x + 22)},{_n(cy)} L{_n(x + 16)},{_n(cy + 6)} "
                     f"L{_n(x + 10)},{_n(cy)} Z", stroke=c["owner"], sw=1.5)
            title = [(fits(n["name"], 13, node_w - 40, bold=True), "fg", True, False)]
            svg.text(x + 30, y + 21, title, size=13)
            status = f"milestone · {n['status']}"
        else:
            title = [(node_id, "fg", True, False), ("  " + n["name"], "fg", False, False)]
            fits(node_id + "  " + n["name"], 13, node_w - 20)
            svg.text(x + 10, y + 20, title, size=13)
            status = ("fix · " if n["kind"] == "fix" else "") + f"{n['status']} {n.get('merged', '')}".strip()
        svg.circle(x + (16 if milestone else 14), y + 34, 3.5, fill=c["good"])
        svg.text(x + (26 if milestone else 23), y + 38, [(fits(status, 11.5, node_w - 30), "muted", False, False)],
                 size=11.5)
        for k, gap_id in enumerate(gaps.get(node_id, [])):
            gx = x + node_w - 20 - 34 * k
            svg.rect(gx - 15, y - 9, 30, 18, rx=9, fill=c["owner"])
            svg.text(gx, y + 4.5, [(gap_id, "card", True, False)], size=11, anchor="middle")
    return svg.render()


# --- Where the example's catches landed in the loop ----------------------------------------------------

#: The loop steps a catch can land at, in loop order, and how many chip columns each gets.
CATCH_STEPS = (("handshake", "handshake", 1), ("reads", "design reads", 2), ("tests", "tests first", 1),
               ("review", "the review", 2), ("gate", "the gate", 1))
BEFORE_CODE = ("handshake", "reads")

#: Every catch in the worked example: (step, task, seat colour, seat, two short lines).
CATCHES = (
    ("handshake", "T5", "scrum", "scrum", ("legal read", "left out")),
    ("reads", "T1", "domain", "sleep", ("fired on the", "first awakening")),
    ("reads", "T2", "domain", "sleep", ("divided by time", "in bed")),
    ("reads", "T2", "data", "data", ("charging nights", "counted as zero")),
    ("reads", "T4", "data", "data", ("scored on", "shuffled days")),
    ("reads", "T5", "domain", "legal", ("location used", "without consent")),
    ("reads", "T6", "domain", "legal", ("wording read as", "medical advice")),
    ("tests", "T4", "qa", "QA", ("a fixture that", "could never fail")),
    ("review", "T2", "architect", "architect", ("a weight change", "nobody decided")),
    ("review", "T5", "reviewer", "reviewer", ("a copied rule", "that had drifted")),
    ("review", "T6", "architect", "architect", ("a private import,", "on the PR map")),
    ("review", "T6", "reviewer", "reviewer", ("the same import,", "found blind")),
    ("gate", "T4", "scrum", "scrum", ("a claim with", "no number")),
)


def draw_catches(theme: str) -> str:
    left, sub_w, chip_w, chip_h, chips_top, chip_pitch = 6, 124, 116, 56, 84, 64
    width = left * 2 + sub_w * sum(n for _k, _t, n in CATCH_STEPS)
    stacks = {}
    for step, *_rest in CATCHES:
        stacks[step] = stacks.get(step, 0) + 1
    deepest = max(-(-stacks.get(k, 0) // n) for k, _t, n in CATCH_STEPS)
    height = chips_top + chip_pitch * deepest + 26
    before = sum(stacks.get(k, 0) for k in BEFORE_CODE)
    svg = Svg(width, height, f"Where the worked example's {len(CATCHES)} catches landed in the loop: {before} "
                             f"before any code was written, {len(CATCHES) - before} after.", theme)
    c = svg.c

    spans, x = {}, left
    for key, title, n in CATCH_STEPS:
        spans[key] = (x, x + sub_w * n)
        x += sub_w * n
    split = spans[BEFORE_CODE[-1]][1]
    for (x0, x1), label in (((left, split), f"before any code: {before} catches"),
                            ((split, width - left), f"after the code exists: {len(CATCHES) - before} catches")):
        svg.path(f"M{_n(x0 + 4)},28 V22 H{_n(x1 - 4)} V28", stroke=c["line"], sw=1)
        svg.text((x0 + x1) / 2, 15, [(fits(label, 12.5, x1 - x0, bold=True), "fg", True, False)], size=12.5,
                 anchor="middle")

    centres = [(spans[k][0] + spans[k][1]) / 2 for k, _t, _n in CATCH_STEPS]
    svg.path(f"M{_n(centres[0])},64 H{_n(centres[-1] + 30)}", stroke=c["line"], sw=1.25, marker=svg.arrow("line"))
    for (key, title, n), cx in zip(CATCH_STEPS, centres):
        svg.text(cx, 50, [(fits(title, 12.5, sub_w * n - 8), "fg", False, False)], size=12.5, anchor="middle")
        svg.circle(cx, 64, 4, fill=c["card"], stroke=c["fg"], sw=1.5)

    placed = {}
    for step, task, color, seat, lines in CATCHES:
        i = placed.get(step, 0)
        placed[step] = i + 1
        n = dict((k, m) for k, _t, m in CATCH_STEPS)[step]
        x = spans[step][0] + sub_w * (i % n) + (sub_w - chip_w) / 2
        y = chips_top + chip_pitch * (i // n)
        svg.card(x, y, chip_w, chip_h, c[color])
        svg.text(x + 9, y + 17, [(fits(f"{task} · {seat}", 12, chip_w - 14, bold=True), color, True, False)], size=12)
        for k, line in enumerate(lines):
            svg.text(x + 9, y + 33 + 14 * k, [(fits(line, 11.5, chip_w - 14), "fg", False, False)], size=11.5)
    svg.text(left + 4, height - 8, [("T3, the history store: ", "muted", True, False),
                                    ("every read declared, nothing found (the cheap path).", "muted", False, False)],
             size=11.5)
    return svg.render()


def render_all(root: Path) -> dict:
    """Every figure, light and dark, as {file name: SVG text}."""
    root = Path(root)
    figures = {
        "loop": draw_loop,
        "catches": draw_catches,
        "dev-map": lambda theme: draw_devmap(theme, root),
        "track-map": lambda theme: draw_track(theme, root),
    }
    return {f"{name}-{theme}.svg": draw(theme) for name, draw in figures.items() for theme in THEMES}


def main() -> int:
    root = Path.cwd()
    out = root / "docs" / "figures"
    if not (out / "draw.py").is_file() or not (root / "devteam").is_dir():
        print("run this from the kit's root: python docs/figures/draw.py", file=sys.stderr)
        return 2
    drawn = render_all(root)
    for stale in sorted(set(p.name for p in out.glob("*.svg")) - set(drawn)):
        (out / stale).unlink()
    for name, svg in drawn.items():
        (out / name).write_text(svg, encoding="utf-8", newline="\n")
    print(f"drew {len(drawn)} figures into docs/figures/")
    return 0


if __name__ == "__main__":
    sys.exit(main())

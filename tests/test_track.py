"""Track pages: each page's data block is one the page can draw, every page carries the same code, and
what the interactive map lights is exactly what the edges define."""

import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import KIT_ROOT
from devteam.track import (GAP_STATUSES, NODE_KINDS, NODE_STATUSES, TrackError, edges_behind_boxes,
                           page_code, page_code_problems, track_data, track_problems)

TEMPLATE = KIT_ROOT / "templates" / "track.html"
PAGES = [TEMPLATE] + sorted((KIT_ROOT / "example" / "tracks").glob("*.html"))
_BLOCK = re.compile(r'<script type="application/json" id="track">(.*?)</script>', re.S)


def with_data(text, data):
    found = _BLOCK.search(text)
    return text[: found.start(1)] + json.dumps(data, indent=1) + text[found.end(1):]


def template_data():
    return track_data(TEMPLATE.read_text(encoding="utf-8"))


def test_the_vocabularies_are_the_ones_the_page_draws():
    assert NODE_STATUSES == {"open", "in_progress", "merged", "gap", "reached"}
    assert NODE_KINDS == {"build", "fix", "design", "milestone"}
    assert GAP_STATUSES == {"open", "captured", "closed"}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_track_pages_data_block_is_one_the_page_can_draw(page):
    assert track_problems(page.read_text(encoding="utf-8")) == []


def _defect(mutate):
    data = template_data()
    mutate(data)
    return track_problems(with_data(TEMPLATE.read_text(encoding="utf-8"), data))


DEFECTS = {
    "bad status": (lambda d: d["nodes"][0].update(status="done"), "status"),
    "bad kind": (lambda d: d["nodes"][0].update(kind="epic"), "kind"),
    "unknown step": (lambda d: d["nodes"][0].update(step="nowhere"), "step"),
    "edge to a missing node": (lambda d: d["edges"].append({"from": d["nodes"][0]["id"], "to": "ghost"}), "ghost"),
    "duplicate node id": (lambda d: d["nodes"].append(dict(d["nodes"][0], row=9)), "share an id"),
    "two boxes on one cell": (lambda d: d["nodes"][1].update(col=d["nodes"][0]["col"], row=d["nodes"][0]["row"]),
                              "same cell"),
    "column out of range": (lambda d: d["nodes"][0].update(col=99), "col"),
    "bad gap status": (lambda d: d["gaps"].append({"id": "G9", "title": "x", "text": "x", "status": "parked"}),
                       "gap"),
    "stale as_of": (lambda d: d.update(as_of="2000-01-01"), "as_of"),
    "empty log": (lambda d: d.update(log=[]), "log"),
    "issue_url not https": (lambda d: d.update(issue_url="javascript:alert(1)//"), "issue_url"),
    "missing nodes": (lambda d: d.pop("nodes"), "nodes"),
    "an edge that is not an object": (lambda d: d["edges"].append("t1 -> t2"), "edge"),
    "a gap that is not an object": (lambda d: d["gaps"].append("a gap"), "gap"),
    "a log entry that is not an object": (lambda d: d["log"].append("2026-01-10 done"), "log"),
    "a node that is not an object": (lambda d: d["nodes"].append("t9"), "node"),
    "a node id that is not a string": (lambda d: d["nodes"].append(
        {"id": ["x"], "kind": "build", "status": "open", "step": d["steps"][0]["id"], "col": 0, "row": 9}), "id"),
}


@pytest.mark.parametrize("case", sorted(DEFECTS))
def test_track_problems_reports_each_defect(case):
    mutate, needle = DEFECTS[case]
    found = _defect(mutate)
    assert any(needle in p for p in found), found


def test_a_page_with_no_block_or_a_broken_block_is_a_problem_not_a_crash():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert any("no track data block" in p for p in track_problems("<p>nothing</p>"))
    broken = text.replace(_BLOCK.search(text).group(1), "{not json", 1)
    assert any("does not parse" in p for p in track_problems(broken))
    with pytest.raises(TrackError):
        track_data(broken)


def test_an_off_map_node_needs_no_cell():
    found = _defect(lambda d: d["nodes"].append(
        {"id": "side", "label": "S", "name": "Side", "kind": "fix", "status": "open",
         "step": d["steps"][0]["id"], "map": False}))
    assert found == []


# --- the edge routing -------------------------------------------------------------------------------

def _route_edges_behind_boxes(data):
    """Append rows under the map whose edges the routing draws behind boxes; return those crossings.

    mutant-X -> mutant-Z runs along their row behind mutant-Y, mutant-X -> mutant-W runs down their
    column behind mutant-V, and mutant-X -> mutant-Y touches no other box.
    """
    row = 1 + max(n["row"] for n in data["nodes"] if n.get("map") is not False)
    cells = {"X": (0, row), "Y": (1, row), "Z": (2, row), "V": (0, row + 1), "W": (0, row + 2)}
    data["nodes"] += [{"id": f"mutant-{k}", "kind": "build", "col": c, "row": r} for k, (c, r) in cells.items()]
    data["edges"] += [{"from": "mutant-X", "to": f"mutant-{k}"} for k in "ZWY"]
    return [("mutant-X", "mutant-W", "mutant-V"), ("mutant-X", "mutant-Z", "mutant-Y")]


@pytest.mark.parametrize(
    "page, mutate",
    [pytest.param(p, None, id=p.name) for p in PAGES]
    + [pytest.param(TEMPLATE, _route_edges_behind_boxes, id="mutant-edges-behind-boxes")],
)
def test_no_map_edge_passes_behind_a_box_it_does_not_connect(page, mutate):
    """An edge drawn behind a box reads as a dependency on that box. The mutant rows show the rule can fire."""
    text = page.read_text(encoding="utf-8")
    expected = []
    if mutate:
        data = track_data(text)
        expected = mutate(data)
        text = with_data(text, data)
    assert edges_behind_boxes(text) == expected


def test_an_edge_behind_a_box_is_reported_by_track_problems():
    data = template_data()
    _route_edges_behind_boxes(data)
    for n in data["nodes"]:
        if n["id"].startswith("mutant-"):
            n.update(status="open", step=data["steps"][0]["id"])   # structurally valid, so routing is reached
    found = track_problems(with_data(TEMPLATE.read_text(encoding="utf-8"), data))
    assert "edge mutant-X -> mutant-Z is drawn behind mutant-Y, which it does not connect" in found


# --- one page code on every page -------------------------------------------------------------------

def test_every_track_page_carries_the_same_page_code(tmp_path):
    """A page is made by copying another, so a change to the drawing must reach every page."""
    other = with_data(TEMPLATE.read_text(encoding="utf-8"), dict(template_data(), title="Another"))
    other = other.replace("<title>", "<title>Another ", 1)
    pages = {p.name: p.read_text(encoding="utf-8") for p in PAGES}
    pages["copy.html"] = other
    assert page_code_problems(pages) == []


def test_a_page_whose_code_drifted_is_named():
    text = TEMPLATE.read_text(encoding="utf-8")
    found = page_code_problems({"a.html": text, "b.html": text.replace("Critical path", "Critical route", 1)})
    assert len(found) == 1 and found[0].startswith("b.html:")


def test_page_code_ignores_line_endings():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert page_code(text.replace("\n", "\r\n")) == page_code(text)


def test_a_byte_order_mark_changes_neither_the_page_code_nor_the_findings():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert page_code("﻿" + text) == page_code(text)
    assert track_problems("﻿" + text) == []


def test_the_page_code_names_no_repository_and_fetches_nothing():
    code = page_code(TEMPLATE.read_text(encoding="utf-8"))
    assert "github.com" not in code
    assert re.search(r"""(src|href)\s*=\s*["']https?://""", code) is None


def test_the_template_is_a_complete_html_document():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert '<meta charset="utf-8">' in text and text.rstrip().endswith("</html>")


# --- what the map lights, run in node ------------------------------------------------------------

_TITLE = re.compile(r"<title>.*?</title>")
_GRAPH = re.compile(r"// graph:begin[^\n]*\n(.*?)\n[ \t]*// graph:end", re.S)
_LINKS = re.compile(r"// links:begin[^\n]*\n(.*?)\n[ \t]*// links:end", re.S)
NODE = shutil.which("node")
#: Set it where the walk must run (CI), so a machine without node fails, never skips.
REQUIRE_NODE = bool(os.environ.get("DEVTEAM_REQUIRE_NODE"))
_needs_node = pytest.mark.skipif(
    NODE is None and not REQUIRE_NODE, reason="node is not on PATH, so the page's own walk cannot be run")


def _python_walk(data):
    """The walk computed from the `edges` alone, independently of the page's script.

    An edge runs from a prerequisite to the item that needs it. "Ready next" is an open item, not a
    milestone, whose direct needs are all merged (or, for a milestone, reached). The critical set is
    every node flagged `critical` and both ends of every `critical` edge.
    """
    ids = [n["id"] for n in data["nodes"]]
    preds = {i: set() for i in ids}
    succs = {i: set() for i in ids}
    for e in data["edges"]:
        preds[e["to"]].add(e["from"])
        succs[e["from"]].add(e["to"])

    def reach(start, nxt):
        seen, stack = set(), list(nxt[start])
        while stack:
            k = stack.pop()
            if k != start and k not in seen:
                seen.add(k)
                stack.extend(nxt[k])
        return sorted(seen)

    status = {n["id"]: n["status"] for n in data["nodes"]}
    critical = {n["id"] for n in data["nodes"] if n.get("critical")}
    for e in data["edges"]:
        if e.get("critical"):
            critical |= {e["from"], e["to"]}
    return {
        "needs": {i: reach(i, preds) for i in ids},
        "unblocks": {i: reach(i, succs) for i in ids},
        "direct_needs": {i: sorted(preds[i]) for i in ids},
        "direct_unblocks": {i: sorted(succs[i]) for i in ids},
        "ready": sorted(
            n["id"] for n in data["nodes"]
            if n["status"] == "open" and n["kind"] != "milestone"
            and all(status[p] in ("merged", "reached") for p in preds[n["id"]])
        ),
        "critical_nodes": sorted(critical),
        "critical_edges": [i for i, e in enumerate(data["edges"]) if e.get("critical")],
    }


def _python_view(data, state):
    """What the map lights for one view state, by the rules the tracks README states.

    A node is lit when it passes every filter that is on (the selection's chain, "Direct links only",
    "Critical path", "Ready next", the status filter); the selected box always stays lit. An edge is lit
    when both its ends are, it is critical under "Critical path", and, under "Direct links only", it
    touches the selected box.
    """
    w = _python_walk(data)
    nodes = {n["id"]: n for n in data["nodes"]}
    sel, tests, direct = state.get("sel"), [], []
    if sel:
        direct = w["direct_needs"][sel] + w["direct_unblocks"][sel]
        far = direct if state.get("direct") else w["needs"][sel] + w["unblocks"][sel]
        chain = {sel, *far}
        tests.append(lambda i: i in chain)
    if state.get("crit"):
        tests.append(lambda i: i in set(w["critical_nodes"]))
    if state.get("ready"):
        tests.append(lambda i: i in set(w["ready"]))
    hide = set(state.get("hide", []))
    if hide:
        tests.append(lambda i: nodes[i]["kind"] == "milestone" or nodes[i]["status"] not in hide)

    def on(i):
        return not tests or i == sel or all(t(i) for t in tests)

    edges, near_edges = [], []
    for k, e in enumerate(data["edges"]):
        touches = sel is not None and sel in (e["from"], e["to"])
        if (on(e["from"]) and on(e["to"]) and (not state.get("crit") or bool(e.get("critical")))
                and (not (sel and state.get("direct")) or touches)):
            edges.append(k)
            if touches:
                near_edges.append(k)
    return {
        "any": bool(tests),
        "nodes": sorted(i for i in nodes if on(i)),
        "edges": edges,
        "near": sorted(i for i in set(direct) if on(i)),
        "near_edges": near_edges,
    }


def _states(data):
    """The view states held for a block: each toggle alone, and the selection with each filter."""
    linked = sorted(n["id"] for n in data["nodes"]
                    if any(e["to"] == n["id"] for e in data["edges"]) and any(e["from"] == n["id"] for e in data["edges"]))
    sel = (linked or sorted(n["id"] for n in data["nodes"]))[0]
    return [
        {}, {"sel": sel}, {"sel": sel, "direct": True}, {"crit": True}, {"ready": True}, {"hide": ["merged"]},
        {"sel": sel, "crit": True}, {"sel": sel, "direct": True, "hide": ["merged", "open"]}, {"crit": True, "ready": True},
        {"sel": sel, "ready": True}, {"sel": sel, "crit": True, "ready": True},
    ]


#: Runs the page's own `buildGraph` over a data block and prints the walk and each view state's lights.
_HARNESS = r"""
const fs = require("fs");
const [graphPath, dataPath, statesPath] = process.argv.slice(2);
const data = JSON.parse(fs.readFileSync(dataPath, "utf8"));
const states = JSON.parse(fs.readFileSync(statesPath, "utf8"));
const buildGraph = new Function('"use strict";\n' + fs.readFileSync(graphPath, "utf8") + "\nreturn buildGraph;")();
const g = buildGraph(data.nodes, data.edges);
const crit = g.critical();
const out = { needs: {}, unblocks: {}, direct_needs: {}, direct_unblocks: {}, ready: g.ready(), critical_nodes: crit.nodes, critical_edges: crit.edges };
data.nodes.forEach(function (n) {
  out.needs[n.id] = g.needs(n.id); out.unblocks[n.id] = g.unblocks(n.id);
  const d = g.direct(n.id); out.direct_needs[n.id] = d.needs; out.direct_unblocks[n.id] = d.unblocks;
});
out.views = states.map(function (st) {
  const hide = {}; (st.hide || []).forEach(function (s) { hide[s] = true; });
  const v = g.view({ sel: st.sel || null, direct: !!st.direct, crit: !!st.crit, ready: !!st.ready, hide: hide });
  return { any: v.any, nodes: v.nodes, edges: v.edges, near: v.near, near_edges: v.nearEdges };
});
process.stdout.write(JSON.stringify(out));
"""


def _run_node(tmp_path, harness, *files):
    assert NODE is not None, "node is not on PATH, and DEVTEAM_REQUIRE_NODE says the walk must run"
    (tmp_path / "harness.js").write_text(harness, encoding="utf-8")
    run = subprocess.run([NODE, str(tmp_path / "harness.js"), *map(str, files)],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def _page_view(text, data, tmp_path, mutation=None):
    """The page's own graph block, run in node over `data`: its walk and the views of `_states(data)`."""
    graph = _GRAPH.search(text)
    assert graph, "the page's script has no `// graph:begin` ... `// graph:end` block"
    code = graph.group(1)
    if mutation:
        old, new = mutation
        assert old in code, f"the mutation's target {old!r} is not in the graph block"
        code = code.replace(old, new)
    (tmp_path / "graph.js").write_text(code, encoding="utf-8")
    (tmp_path / "data.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "states.json").write_text(json.dumps(_states(data)), encoding="utf-8")
    return _run_node(tmp_path, _HARNESS, tmp_path / "graph.js", tmp_path / "data.json", tmp_path / "states.json")


def _expected(data):
    return {**_python_walk(data), "views": [_python_view(data, st) for st in _states(data)]}


#: A small block that exercises every rule the README states, so no rule rests on page data alone:
#: - a three-hop chain, and an open box (`c`) whose need is still open;
#: - critical edges through an unflagged box (`b`) and an unflagged milestone (`m`);
#: - an open milestone whose needs are all merged (`m2`), which is never "ready";
#: - a box whose only need is a reached milestone (`f`), which is ready, and is not critical;
#: - `b`, the selected box in `_states`, is ready and critical;
#: - an edge between two of `b`'s direct links (`a` -> `c`), which "Direct links only" leaves dark;
#: - a box whose id is a key of `Object.prototype`, which a walk over plain `{}` maps silently drops.
_SYNTHETIC = {
    "nodes": [
        {"id": "a", "label": "A", "kind": "build", "status": "merged"},
        {"id": "b", "label": "B", "kind": "build", "status": "open"},
        {"id": "c", "label": "C", "kind": "build", "status": "open", "critical": True},
        {"id": "d", "label": "D", "kind": "build", "status": "in_progress"},
        {"id": "constructor", "label": "E", "kind": "fix", "status": "open"},
        {"id": "m", "label": "M", "kind": "milestone", "status": "open"},
        {"id": "m2", "label": "M2", "kind": "milestone", "status": "open"},
        {"id": "r", "label": "R", "kind": "milestone", "status": "reached"},
        {"id": "f", "label": "F", "kind": "build", "status": "open"},
    ],
    "edges": [
        {"from": "a", "to": "b"},
        {"from": "b", "to": "c"},
        {"from": "c", "to": "d", "critical": True},
        {"from": "d", "to": "constructor"},
        {"from": "b", "to": "m", "critical": True},
        {"from": "a", "to": "m2"},
        {"from": "r", "to": "f"},
        {"from": "a", "to": "c"},
    ],
}


@_needs_node
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_what_the_map_lights_is_what_the_edges_define(page, tmp_path):
    """The walk and every view state, computed by the page's own script, match `_python_view`."""
    text = page.read_text(encoding="utf-8")
    for data in (track_data(text), _SYNTHETIC):
        assert _page_view(text, data, tmp_path) == _expected(data)


#: Each mutant breaks one rule of the graph block. On `_SYNTHETIC`, every one must change the result.
_MUTANTS = {
    "one-level-walk": ("next[k].forEach", "[].forEach"),
    "ready-ignores-needs": ("preds[n.id].every", "[].every"),
    "direct-is-transitive": ("needs: uniq(preds[id])", "needs: walk(id, preds)"),
    "critical-is-flags-only": ("s[e.from] = true; s[e.to] = true;", ""),
    "ready-includes-milestones": ('return n.status === "open" && n.kind !== "milestone" &&', 'return n.status === "open" &&'),
    "ready-needs-merged-only": ('var DONE = setOf(["merged", "reached"]);', 'var DONE = setOf(["merged"]);'),
    "ready-ignored-with-a-selection": ("if (st.ready) {", "if (st.ready && !sel) {"),
    "critical-ignored-with-ready": ("if (st.crit) {", "if (st.crit && !st.ready) {"),
    "direct-lights-edges-not-touching-the-box": ("(!(sel && st.direct) || touches)", "true"),
    "walk-trusts-inherited-keys": ("if (k === start || seen[k] === true) { continue; }", "if (k === start || seen[k] || {}[k]) { continue; }"),
}


@_needs_node
@pytest.mark.parametrize("name", sorted(_MUTANTS))
def test_the_view_test_catches_a_broken_rule(name, tmp_path):
    """A test that cannot fail checks nothing: each mutant must change what `_SYNTHETIC` lights up."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert _page_view(text, _SYNTHETIC, tmp_path) == _expected(_SYNTHETIC)
    try:
        mutated = _page_view(text, _SYNTHETIC, tmp_path, mutation=_MUTANTS[name])
    except AssertionError as err:          # a mutant that makes the script throw is caught too
        assert "the mutation's target" not in str(err), err
        return
    assert mutated != _expected(_SYNTHETIC)


_LINK_HARNESS = r"""
const fs = require("fs");
const [blockPath, casesPath] = process.argv.slice(2);
const issueLink = new Function('"use strict";\n' + fs.readFileSync(blockPath, "utf8") + "\nreturn issueLink;")();
const cases = JSON.parse(fs.readFileSync(casesPath, "utf8"));
process.stdout.write(JSON.stringify(cases.map(function (c) { return issueLink(c[0], c[1]); })));
"""


@_needs_node
def test_an_issue_links_only_through_an_https_issue_url(tmp_path):
    block = _LINKS.search(TEMPLATE.read_text(encoding="utf-8"))
    assert block, "the page's script has no `// links:begin` ... `// links:end` block"
    (tmp_path / "links.js").write_text(block.group(1), encoding="utf-8")
    cases = [[None, "12"], ["", "#12"], ["https://example.com/acme/app/issues/", 12],
             ["javascript:alert(1)//", "1"], ["https://example.com/i/", "<b>"]]
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    out = _run_node(tmp_path, _LINK_HARNESS, tmp_path / "links.js", tmp_path / "cases.json")
    assert out[0] == "#12" and out[1] == "#12"
    assert out[2] == '<a href="https://example.com/acme/app/issues/12" target="_blank" rel="noopener">#12</a>'
    assert out[3] == "#1"
    assert "<b>" not in out[4] and "%3Cb%3E" in out[4]

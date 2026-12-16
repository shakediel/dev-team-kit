"""The dev map's modules panel (the AST import graph), its rot guard, and the project panel slot."""

import re

import pytest

from conftest import git, make_config, minimal_toml
from devteam.devmap import (DEFERRED_ARROW, MERMAID_HEADER, SOLID_ARROW, Delta, DepEdge, DepGraph,
                            DevMapError, PanelContext, dep_diagram, dep_graph, git_delta, git_dep_graph,
                            mermaid_id, module_edges, module_paths, render_map, render_modules,
                            render_project, rot_paths, rot_status, source_prefix, tree_dep_graph)
from devteam.storyline import parse_storyline

UNIVERSE = ("app.a", "app.b", "app.c")
CHARTER = ("| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|---|\n"
           "| S1 | `dev-lead` | Render the map. | live_map | declared |\n")
DELTA = Delta("1a2b3c4", "5d6e7f8", (("modified", "src/app/a.py"),))
EMPTY = Delta("1a2b3c4", "1a2b3c4", ())


@pytest.fixture
def cfg(tmp_path):
    return make_config(tmp_path)


@pytest.fixture
def storyline(cfg):
    return parse_storyline(CHARTER, cfg)


def sources(mapping, packages=()):
    """A source provider over a dict, the shape dep_graph takes: module -> (text, is_package) or None."""
    return lambda module: (mapping[module], module in packages) if module in mapping else None


def edges_of(graph):
    return {(e.source, e.target, e.deferred) for e in graph.edges}


def blank_graph():
    return dep_graph(sources({m: "" for m in UNIVERSE}), "x", UNIVERSE, "git")


def commit(repo, files, message="c"):
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


# --- resolution --------------------------------------------------------------------------------------

def test_module_paths_give_the_module_file_and_the_package_init():
    assert module_paths("app.forecast", "src") == ("src/app/forecast.py", "src/app/forecast/__init__.py")
    assert module_paths("app", ".") == ("app.py", "app/__init__.py")


def test_one_dependency_spelled_two_ways_collapses_to_a_single_solid_edge():
    edges = module_edges("import app.b\nfrom app import b\nfrom app.b import thing\n", "app.a", UNIVERSE)
    assert edges == (DepEdge("app.a", "app.b", False),)


def test_a_pair_imported_at_body_level_and_inside_a_function_renders_solid_only():
    edges = module_edges("def f():\n    import app.b\nimport app.b\n", "app.a", UNIVERSE)
    assert edges == (DepEdge("app.a", "app.b", False),)


def test_the_import_detector_separates_a_module_scope_import_from_a_scoped_one():
    src = ("class Thing:\n    import app.b\n"
           "def outer():\n    def inner():\n        if True:\n            import app.c\n")
    assert set(module_edges(src, "app.a", UNIVERSE)) == {DepEdge("app.a", "app.b", False),
                                                         DepEdge("app.a", "app.c", True)}


def test_an_async_function_import_is_deferred():
    assert module_edges("async def f():\n    import app.b\n", "app.a", UNIVERSE) == (
        DepEdge("app.a", "app.b", True),)


@pytest.mark.parametrize("src, expected", [
    ("from . import b\n", {"app.b"}),
    ("from .b import thing\n", {"app.b"}),
    ("from .. import app\n", set()),
    ("import app.b as bee\n", {"app.b"}),
    ("from app import b, c\n", {"app.b", "app.c"}),
    ("import importlib\nimportlib.import_module('app.b')\n", set()),
    ("__import__('app.c')\n", set()),
    ("from .... import b\n", set()),
    ("from app.b.deeper import x\n", {"app.b"}),     # importing app.b.deeper runs app.b first
    ("import app\n", set()),
])
def test_the_uniform_resolution_rule_on_shapes_with_no_live_occurrence(src, expected):
    assert {e.target for e in module_edges(src, "app.a", UNIVERSE)} == expected


def test_a_package_member_resolves_to_its_init_and_its_relative_imports_resolve_against_itself():
    universe = ("app.forecast", "app.forecast.model", "app.model")
    graph = dep_graph(sources({"app.forecast": "from . import model\n", "app.forecast.model": "",
                               "app.model": ""}, packages={"app.forecast"}), "x", universe, "git")
    assert edges_of(graph) == {("app.forecast", "app.forecast.model", False)}


def test_a_member_absent_at_the_ref_names_every_absent_member_in_declared_order():
    with pytest.raises(DevMapError) as err:
        dep_graph(sources({"app.b": ""}), "1a2b3c4", ("app.c", "app.b", "app.a"), "git")
    message = str(err.value)
    assert "2 universe members absent at 1a2b3c4" in message
    assert message.index("app.c") < message.index("app.a")


def test_absence_is_reported_even_when_an_earlier_member_would_fail_to_parse():
    with pytest.raises(DevMapError, match="absent"):
        dep_graph(sources({"app.a": "def (:\n"}), "x", UNIVERSE, "git")


def test_an_unparseable_member_is_a_dev_map_error_naming_it():
    with pytest.raises(DevMapError, match="app.b"):
        dep_graph(sources({"app.a": "", "app.b": "def (:\n", "app.c": ""}), "x", UNIVERSE, "git")


# --- the diagram ---------------------------------------------------------------------------------

def test_every_line_of_the_emitted_mermaid_block_is_one_of_three_permitted_shapes():
    graph = dep_graph(sources({"app.a": "import app.b\ndef f():\n    import app.c\n", "app.b": "", "app.c": ""}),
                      "1a2b3c4", UNIVERSE, "git")
    lines = dep_diagram(graph).splitlines()
    node = re.compile(r'^    m_([A-Za-z_][\w.]*)\["\1"\]$')
    edge = re.compile(r"^    m_[A-Za-z_][\w.]* (-->|-\.->) m_[A-Za-z_][\w.]*$")
    assert lines[0] == MERMAID_HEADER
    assert [line for line in lines[1:] if not (node.match(line) or edge.match(line))] == []
    assert f"    m_app.a {SOLID_ARROW} m_app.b" in lines and f"    m_app.a {DEFERRED_ARROW} m_app.c" in lines


def test_a_member_with_no_edges_still_gets_a_node_line():
    assert dep_diagram(blank_graph()).splitlines()[1:] == ['    m_app.a["app.a"]', '    m_app.b["app.b"]',
                                                          '    m_app.c["app.c"]']


def test_a_module_named_like_a_mermaid_keyword_gets_an_id_no_keyword_starts():
    # Mermaid reads graph.core, end or click as keywords when they open a node id; GitHub then draws nothing.
    edges = (DepEdge("graph.core", "end", False), DepEdge("graph.core", "click", True))
    lines = dep_diagram(DepGraph("x", ("click", "end", "graph.core"), edges, "git")).splitlines()
    assert lines[1:] == ['    m_click["click"]', '    m_end["end"]', '    m_graph.core["graph.core"]',
                         f"    m_graph.core {DEFERRED_ARROW} m_click",
                         f"    m_graph.core {SOLID_ARROW} m_end"]


def test_the_module_map_and_the_dev_map_give_a_module_the_same_id():
    from devteam.architecture import rules_diagram
    assert mermaid_id("briefing.wake") in rules_diagram(("briefing.wake",), {"briefing.wake": []})
    assert mermaid_id("briefing.wake") in dep_diagram(DepGraph("x", ("briefing.wake",), (), "git"))


def test_the_diagram_is_sorted_and_independent_of_the_order_the_graph_carries():
    edges = (DepEdge("app.b", "app.c", False), DepEdge("app.a", "app.c", True), DepEdge("app.a", "app.b", False))
    one = DepGraph("x", ("app.c", "app.a", "app.b"), edges, "git")
    two = DepGraph("x", ("app.a", "app.b", "app.c"), tuple(reversed(edges)), "git")
    assert dep_diagram(one) == dep_diagram(two)


# --- git and the working tree ----------------------------------------------------------------------

def test_the_git_graph_measures_the_committed_blob_and_not_the_working_tree(git_repo):
    commit(git_repo, {"src/app/a.py": "import app.b\n", "src/app/b.py": "", "src/app/c.py": ""})
    (git_repo / "src/app/a.py").write_text("import app.c\n", encoding="utf-8")       # uncommitted
    committed = git_dep_graph("HEAD", git_repo, "src", UNIVERSE)
    on_disk = tree_dep_graph(git_repo, "src", "HEAD", UNIVERSE)
    assert edges_of(committed) == {("app.a", "app.b", False)}
    assert edges_of(on_disk) == {("app.a", "app.c", False)}
    assert (committed.origin, on_disk.origin) == ("git", "working tree")


def test_git_mode_prefixes_a_config_in_a_subfolder(git_repo):
    commit(git_repo, {"app/devteam.toml": minimal_toml(), "app/src/app/a.py": "import app.b\n",
                      "app/src/app/b.py": "", "app/src/app/c.py": ""})
    cfg = make_config(git_repo / "app", minimal_toml())
    prefix = source_prefix(cfg, git_repo)
    assert prefix == "app/src"
    graph = git_dep_graph("HEAD", git_repo, prefix, UNIVERSE)
    assert edges_of(graph) == {("app.a", "app.b", False)}
    commit(git_repo, {"app/src/app/new.py": "", "app/src/app/a.py": "import app.c\n"})
    assert rot_paths(git_delta("HEAD~1", "HEAD", git_repo), graph, prefix) == ("app/src/app/new.py",)


def test_source_prefix_without_git_is_the_configured_source_root(cfg):
    assert source_prefix(cfg, None) == "src"


def test_a_source_root_outside_the_repo_is_refused(tmp_path):
    cfg = make_config(tmp_path / "inner", minimal_toml(tail='[map]\nsource_root = "../../elsewhere"'))
    with pytest.raises(DevMapError, match="outside"):
        source_prefix(cfg, tmp_path / "inner")


# --- the rot guard --------------------------------------------------------------------------------

def test_the_rules_guard_names_each_import_the_rules_do_not_allow():
    graph = dep_graph(sources({"app.a": "import app.b\nimport app.c\n", "app.b": "", "app.c": ""}), "x",
                      UNIVERSE, "git")
    text = render_modules(graph, EMPTY, "src", may_import={"app.a": ("app.b",)})
    assert "| imports outside `[map].may_import` | PRESENT (1 import outside the rules) |" in text
    assert "- `app.a` imports `app.c`" in text and "- `app.a` imports `app.b`" not in text


def test_the_rules_guard_is_unmeasured_without_rules_and_none_when_every_import_is_allowed():
    graph = dep_graph(sources({"app.a": "import app.b\n", "app.b": "", "app.c": ""}), "x", UNIVERSE, "git")
    assert "| imports outside `[map].may_import` | UNMEASURED (no rules in [map].may_import) |" in render_modules(
        graph, EMPTY, "src")
    assert "| imports outside `[map].may_import` | NONE (0 imports outside the rules) |" in render_modules(
        graph, EMPTY, "src", may_import={"app.a": ("app.b",)})


def test_the_rot_guard_renders_its_paths_by_name_under_a_verdict_word():
    delta = Delta("a", "b", (("added", "src/app/new.py"), ("modified", "src/app/a.py")))
    text = render_modules(blank_graph(), delta, "src")
    assert "PRESENT (1 module outside the universe changed)" in text
    assert "- `src/app/new.py`" in text


def test_the_rot_guard_skips_tests_non_python_and_paths_outside_the_source_root():
    delta = Delta("a", "b", (("added", "src/app/tests/helper.py"), ("added", "src/app/test_a.py"),
                             ("added", "src/app/a_test.py"), ("added", "src/app/notes.md"),
                             ("added", "scripts/run.py"), ("added", "src/app/c.py")))
    assert rot_paths(delta, blank_graph(), "src") == ()
    assert rot_status(delta, blank_graph(), "src") == "NONE (0 modules outside the universe changed)"


def test_a_rename_is_filtered_as_two_paths():
    delta = Delta("a", "b", (("renamed", "src/app/b.py -> src/app/moved.py"),))
    assert rot_paths(delta, blank_graph(), "src") == ("src/app/moved.py",)


def test_an_empty_universe_is_unmeasured_not_empty():
    text = render_modules(None, DELTA, "src")
    assert "**Modules:** UNMEASURED (no module universe in [map].universe)" in text
    assert "```mermaid" not in text
    assert rot_status(DELTA, None, "src") == "UNMEASURED (no module universe in [map].universe)"


# --- the panel -------------------------------------------------------------------------------------

def test_the_modules_heading_says_when_it_read_the_working_tree():
    tree = DepGraph("5d6e7f8", UNIVERSE, (), "working tree")
    blob = DepGraph("5d6e7f8", UNIVERSE, (), "git")
    assert render_modules(tree, EMPTY, "src").startswith("## Modules (`5d6e7f8`, read from the working tree)\n")
    assert render_modules(blob, EMPTY, "src").startswith("## Modules (`5d6e7f8`)\n")


def test_the_modules_panel_counts_its_universe_and_edges():
    graph = dep_graph(sources({"app.a": "import app.b\ndef f():\n    import app.c\n", "app.b": "", "app.c": ""}),
                      "x", UNIVERSE, "git")
    assert "**Universe:** 3 declared modules \u00b7 **Edges:** 2 (1 top-level, 1 deferred)" in render_modules(
        graph, EMPTY, "src")


def test_the_changes_and_modules_panels_name_the_same_resolved_branch_sha(git_repo):
    commit(git_repo, {"src/app/a.py": "", "src/app/b.py": "", "src/app/c.py": ""})
    commit(git_repo, {"src/app/a.py": "import app.b\n"})
    cfg = make_config(git_repo, minimal_toml())
    delta = git_delta("HEAD~1", "HEAD", git_repo)
    graph = git_dep_graph(delta.branch, git_repo, "src", UNIVERSE)
    text = render_map(config=cfg, task="T1", phase="pr", charter_path="c.md",
                      storyline=parse_storyline(CHARTER, cfg), delta=delta, graph=graph, source_prefix="src")
    assert f"## Changes (`{delta.base}` \u2192 `{delta.branch}`)" in text
    assert f"## Modules (`{delta.branch}`)" in text
    assert f"    m_app.a {SOLID_ARROW} m_app.b" in text


# --- the project panel ---------------------------------------------------------------------------

def panel_config(tmp_path, spec, body):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "panels.py").write_text(body, encoding="utf-8")
    return make_config(tmp_path, minimal_toml(tail=f'[map]\npanel = "{spec}"'))


def test_a_project_panel_is_loaded_and_rendered(tmp_path, storyline):
    cfg = panel_config(tmp_path, "panels:mine", "def mine(ctx):\n    return 'Seen: ' + ctx.delta.branch\n")
    assert render_project(PanelContext(cfg, storyline, DELTA, None)) == (
        "## Project panel (`panels:mine`)\n\nSeen: 5d6e7f8\n")


def test_a_project_panel_that_raises_is_a_dev_map_error_naming_the_spec(tmp_path, storyline):
    cfg = panel_config(tmp_path, "panels:mine", "def mine(ctx):\n    raise KeyError('x')\n")
    with pytest.raises(DevMapError, match="panels:mine"):
        render_project(PanelContext(cfg, storyline, DELTA, None))


@pytest.mark.parametrize("spec, body", [
    ("panels:missing", "def mine(ctx):\n    return 'x'\n"),
    ("nowhere:mine", ""),
    ("panels:mine", "def mine(ctx):\n    return 3\n"),
    ("panels:mine", "mine = 'not callable'\n"),
])
def test_a_project_panel_that_cannot_be_used_is_a_dev_map_error(tmp_path, storyline, spec, body):
    cfg = panel_config(tmp_path, spec, body)
    with pytest.raises(DevMapError, match=spec):
        render_project(PanelContext(cfg, storyline, DELTA, None))


def test_two_configs_with_a_panel_module_of_the_same_name_each_get_their_own(tmp_path, storyline):
    one = panel_config(tmp_path / "one", "panels:mine", "def mine(ctx):\n    return 'one'\n")
    two = panel_config(tmp_path / "two", "panels:mine", "def mine(ctx):\n    return 'two'\n")
    assert render_project(PanelContext(one, storyline, DELTA, None)).endswith("one\n")
    assert render_project(PanelContext(two, storyline, DELTA, None)).endswith("two\n")


def test_no_project_panel_renders_the_stated_sentence(cfg, storyline):
    assert render_project(PanelContext(cfg, storyline, DELTA, None)) == (
        "## Project panel\n\nNo project panel is configured (`[map].panel` is unset).\n")


# --- parent packages, and text in the wild ----------------------------------------------------------

def test_importing_a_submodule_loads_its_parent_package():
    universe = ("notes.api", "notes.search", "notes.search.find")
    edges = module_edges("from notes.search._index import build\n", "notes.api", universe)
    assert edges == (DepEdge("notes.api", "notes.search", False),)


def test_a_dotted_import_loads_each_package_on_the_way():
    universe = ("notes.api", "notes.search", "notes.search.find")
    assert set(module_edges("import notes.search.find\n", "notes.api", universe)) == {
        DepEdge("notes.api", "notes.search", False), DepEdge("notes.api", "notes.search.find", False)}


def test_a_module_draws_no_edge_to_its_own_parent_package():
    universe = ("app", "app.a", "app.b")
    assert module_edges("import app.b\n", "app.a", universe) == (DepEdge("app.a", "app.b", False),)


def test_a_source_file_with_a_byte_order_mark_parses(tmp_path):
    for name, text in (("a.py", "\ufeffimport app.b\n"), ("b.py", ""), ("c.py", "")):
        path = tmp_path / "src" / "app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert edges_of(tree_dep_graph(tmp_path, "src", "x", UNIVERSE)) == {("app.a", "app.b", False)}


def test_a_source_file_that_is_not_utf8_is_a_dev_map_error_naming_the_module(tmp_path):
    for name, raw in (("a.py", "# caf\u00e9\n".encode("cp1252")), ("b.py", b""), ("c.py", b"")):
        path = tmp_path / "src" / "app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    with pytest.raises(DevMapError, match="app.a"):
        tree_dep_graph(tmp_path, "src", "x", UNIVERSE)

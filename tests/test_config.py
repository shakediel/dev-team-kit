"""devteam.toml: the roster and the loop as data, and every way a file can be wrong."""

import pytest

from conftest import KIT_ROOT, THIRTEEN, make_config, minimal_toml
from devteam.config import OWNER, ConfigError, load_config

TEMPLATE = KIT_ROOT / "templates" / "devteam.toml"
SEVEN = {"dev-architect", "dev-scrum", "dev-domain-expert", "dev-data", "dev-implementer", "dev-qa",
         "dev-code-reviewer"}


def test_the_template_loads_and_its_steps_are_the_thirteen_in_order():
    assert load_config(TEMPLATE).step_ids == THIRTEEN


def test_the_template_roster_is_the_seven_seats_with_their_models():
    cfg = load_config(TEMPLATE)
    assert set(cfg.seats) == SEVEN
    on_sonnet = {"dev-scrum", "dev-implementer"}
    assert {name: seat.model for name, seat in cfg.seats.items()} == {
        name: "sonnet" if name in on_sonnet else "opus" for name in SEVEN}


def test_every_template_seat_owns_a_step():
    cfg = load_config(TEMPLATE)
    owning = {owner for step in cfg.steps for owner in step.owners}
    assert sorted(set(cfg.seats) - owning) == []


def test_the_owner_owns_only_the_owner_sanity_check():
    cfg = load_config(TEMPLATE)
    assert [step.id for step in cfg.steps if OWNER in step.owners] == ["owner_sanity_check"]
    assert next(s for s in cfg.steps if s.id == "owner_sanity_check").owners == (OWNER,)


def test_the_template_carries_no_tool_that_publishes_or_reaches_a_hosted_service():
    cfg = load_config(TEMPLATE)
    tools = {tool for seat in cfg.seats.values() for tool in seat.tools}
    assert tools <= {"Read", "Grep", "Glob", "Edit", "Write", "Bash", "Agent"}


def test_design_reads_default_when_the_key_is_absent(tmp_path):
    assert make_config(tmp_path).design_reads == ("consult_domain", "consult_data")


def test_the_template_states_its_design_reads():
    assert load_config(TEMPLATE).design_reads == ("consult_domain", "consult_data")


def test_an_explicit_empty_design_reads_is_kept_empty(tmp_path):
    assert make_config(tmp_path, minimal_toml(head="design_reads = []")).design_reads == ()


def test_reviews_are_empty_when_the_key_is_absent(tmp_path):
    assert make_config(tmp_path).reviews == ()


def test_the_missing_implementation_step_error_names_the_last_row_not_the_first(tmp_path):
    with pytest.raises(ConfigError) as err:
        make_config(tmp_path, minimal_toml(head='reviews = ["code_review"]',
                                           steps=tuple(s for s in THIRTEEN if s != "implementation")))
    assert "last" in str(err.value) and "first" not in str(err.value)


def test_the_template_states_its_reviews_the_architect_and_the_code_reviewer():
    cfg = load_config(TEMPLATE)
    assert cfg.reviews == ("conformance", "code_review")
    assert {step.id: step.owners for step in cfg.steps if step.id in cfg.reviews} == {
        "conformance": ("dev-architect",), "code_review": ("dev-code-reviewer",)}


def test_the_code_reviewer_holds_no_write_tool():
    assert "Write" not in load_config(TEMPLATE).seats["dev-code-reviewer"].tools


def _renamed(old: str, new: str) -> tuple:
    return tuple(new if s == old else s for s in THIRTEEN)


RULES = '[map]\nuniverse = ["app.a", "app.b"]\n\n[map.may_import]\n'

DEFECTS = {
    "invalid toml": (minimal_toml(tail="[seats.dev-lead"), ["not valid TOML"]),
    "unknown top-level key": (minimal_toml(head="deisgn_reads = []"), ["deisgn_reads"]),
    "owners as a bare string": (
        minimal_toml().replace('owners = ["dev-builder"]', 'owners = "dev-builder"', 1), ["owners", "list"]),
    "owner not on the roster": (
        minimal_toml().replace('owners = ["dev-builder"]', 'owners = ["dev-ghost"]', 1), ["dev-ghost"]),
    "duplicate step id": (minimal_toml(steps=THIRTEEN + ("qa",)), ["qa", "duplicate"]),
    "a step named none": (minimal_toml(steps=THIRTEEN + ("none",)), ["none"]),
    "unknown design read": (
        minimal_toml(steps=_renamed("consult_domain", "consult_sleep")),
        ["consult_domain", "consult_sleep"]),
    "design reads with no live_map": (
        minimal_toml(steps=tuple(s for s in THIRTEEN if s != "live_map")), ["live_map"]),
    "unknown review": (minimal_toml(head='reviews = ["code_reveiw"]'), ["code_reveiw", "code_review"]),
    "the code reviewed as its own review": (
        minimal_toml(head='reviews = ["implementation"]'), ["reviews", "implementation"]),
    "a step both a design read and a review": (
        minimal_toml(head='reviews = ["consult_data"]'), ["consult_data", "design_reads", "reviews"]),
    "a step that changes the code named as a review": (
        minimal_toml(head='reviews = ["pr_review"]'), ["reviews", "pr_review"]),
    "reviews with no implementation step": (
        minimal_toml(head='reviews = ["code_review"]', steps=tuple(s for s in THIRTEEN if s != "implementation")),
        ["implementation"]),
    "reviews with no squash_merge step": (
        minimal_toml(head='reviews = ["code_review"]', steps=_renamed("squash_merge", "merge")),
        ["reviews", "squash_merge"]),
    "the merge named as a review": (
        minimal_toml(head='reviews = ["squash_merge"]'), ["reviews", "squash_merge"]),
    "reviews with no pr_review step": (
        minimal_toml(head='reviews = ["code_review"]', steps=_renamed("pr_review", "open_pr")),
        ["reviews", "pr_review"]),
    "seat with no model": (minimal_toml().replace('model = "opus"\n', "", 1), ["dev-lead", "model"]),
    "seat with an empty tools list": (
        minimal_toml().replace('tools = ["Read", "Bash"]', "tools = []", 1), ["dev-builder", "tools"]),
    "unknown seat key": (minimal_toml().replace('why = "Builds it."', 'why = "Builds it."\nmodle = "x"', 1),
                         ["modle"]),
    "no seats": ("[[steps]]\nid = 'a'\nowners = ['owner']\nwhat = 'x'\n", ["seats"]),
    "duplicate universe module": (
        minimal_toml(tail='[map]\nuniverse = ["app.a", "app.a"]'), ["app.a", "duplicate"]),
    "unknown map key": (minimal_toml(tail='[map]\nuniverses = []'), ["universes"]),
    "malformed panel spec": (minimal_toml(tail='[map]\npanel = "panels.p"'), ["panel", "module:function"]),
    "unknown paths key": (minimal_toml(tail='[paths]\ncharter = "x"'), ["charter"]),
    "may_import allowing a module outside the universe": (
        minimal_toml(tail=RULES + '"app.a" = ["app.c"]'), ["map.may_import.app.a", "app.c", "universe"]),
    "may_import keyed by a module outside the universe": (
        minimal_toml(tail=RULES + '"app.z" = []'), ["map.may_import", "app.z", "universe"]),
    "may_import with no universe": (
        minimal_toml(tail='[map]\n\n[map.may_import]\n"app.a" = []'), ["map.may_import", "map.universe"]),
    "may_import letting a module import itself": (
        minimal_toml(tail=RULES + '"app.a" = ["app.a"]'), ["map.may_import.app.a", "itself"]),
}


@pytest.mark.parametrize("case", sorted(DEFECTS))
def test_each_defect_is_a_config_error_naming_its_key(tmp_path, case):
    text, needles = DEFECTS[case]
    with pytest.raises(ConfigError) as err:
        make_config(tmp_path, text)
    message = str(err.value)
    assert [n for n in needles if n not in message] == [], message
    assert message.startswith("devteam.toml"), message


def test_a_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "devteam.toml")


def test_paths_resolve_against_the_config_files_folder(tmp_path):
    cfg = make_config(tmp_path / "sub")
    assert cfg.root == (tmp_path / "sub").resolve()
    assert cfg.resolve(cfg.paths.charters) == (tmp_path / "sub" / "docs" / "charters").resolve()


def test_path_defaults_and_overrides(tmp_path):
    cfg = make_config(tmp_path, minimal_toml(tail='[paths]\ncharters = "plans"'))
    assert cfg.paths.charters == "plans"
    assert cfg.paths.agents == ".claude/agents"
    assert cfg.paths.dev_maps == "docs/dev-maps"


def test_known_owners_are_the_seats_and_the_owner(tmp_path):
    assert make_config(tmp_path).known_owners == frozenset({"dev-lead", "dev-builder", OWNER})


def test_owners_keep_their_order_and_tools_are_a_set(tmp_path):
    cfg = make_config(tmp_path)
    assert cfg.steps[0].owners == ("dev-lead", "dev-builder")
    assert cfg.seats["dev-lead"].tools == frozenset({"Read", "Grep", "Edit"})


def test_the_import_rules_are_read_per_module_and_default_to_none(tmp_path):
    assert make_config(tmp_path / "a").map.may_import == {}
    cfg = make_config(tmp_path / "b", minimal_toml(tail=RULES + '"app.a" = ["app.b"]\n"app.b" = []'))
    assert cfg.map.may_import == {"app.a": ("app.b",), "app.b": ()}
    assert cfg.paths.architecture == "docs/architecture.md"


def test_map_settings_default_to_an_unset_universe(tmp_path):
    cfg = make_config(tmp_path)
    assert (cfg.map.source_root, cfg.map.universe, cfg.map.panel) == ("src", (), "")


def test_a_file_that_is_not_utf8_is_a_config_error_naming_it(tmp_path):
    text = minimal_toml().replace('why = "Leads the design."', 'why = "Caf\u00e9 lead."')
    (tmp_path / "devteam.toml").write_bytes(text.encode("cp1252"))
    with pytest.raises(ConfigError, match="not UTF-8"):
        load_config(tmp_path / "devteam.toml")


def test_a_utf8_byte_order_mark_is_accepted(tmp_path):
    (tmp_path / "devteam.toml").write_bytes(b"\xef\xbb\xbf" + minimal_toml().encode("utf-8"))
    assert load_config(tmp_path / "devteam.toml").step_ids == THIRTEEN


def test_the_template_tracker_names_every_id_the_board_commands_need():
    tracker = load_config(TEMPLATE).tracker
    assert {"project_number", "project_owner", "project_id", "status_field_id"} <= set(tracker)
    assert {"in_progress", "done"} <= set(tracker["status_options"])

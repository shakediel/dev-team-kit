"""The design-read check and the roster tool-grant guard."""

import pytest
from pathlib import Path

from conftest import THIRTEEN, make_config, minimal_toml
from devteam.checks import (DESIGN_ANCHORS, REVIEW_ANCHORS, agent_frontmatter, design_read_problems,
                            review_problems, roster_problems)
from devteam.storyline import parse_storyline

HEADER = "| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|---|"


def story(*rows):
    lines = [HEADER] + [f"| {label} | `{owner}` | {what} | {binding} | {state} |"
                        for label, owner, what, binding, state in rows]
    return "\n".join(lines) + "\n"


def r(label, binding, state="declared", owner="dev-lead"):
    return (label, "owner" if binding == "owner_sanity_check" else owner, f"Row {label}.", binding, state)


@pytest.fixture
def cfg(tmp_path):
    return make_config(tmp_path)


def problems(cfg, *rows):
    return design_read_problems(parse_storyline(story(*rows), cfg), cfg)


# --- the design-read check ---------------------------------------------------------------------

def test_the_anchors_are_the_map_and_the_owners_read():
    assert DESIGN_ANCHORS == ("live_map", "owner_sanity_check")


def test_reads_above_the_map_pass(cfg):
    assert problems(cfg, r("S1", "charter_handshake"), r("S2", "consult_domain"), r("S3", "consult_data"),
                    r("S4", "live_map"), r("S5", "owner_sanity_check")) == []


def test_an_absent_read_is_a_problem(cfg):
    found = problems(cfg, r("S1", "consult_data"), r("S2", "live_map"))
    assert len(found) == 1 and "consult_domain" in found[0] and "ABSENT" in found[0]


def test_a_read_first_bound_below_the_map_is_a_problem_naming_both_rows(cfg):
    found = problems(cfg, r("S1", "consult_domain"), r("S4", "live_map"), r("S6", "consult_data"))
    assert len(found) == 1
    assert "consult_data" in found[0] and "S6" in found[0] and "S4" in found[0]


def test_a_skipped_read_above_the_map_passes(cfg):
    assert problems(cfg, r("S1", "consult_domain", "skipped: a pure rename, nothing in the field changes"),
                    r("S2", "consult_data"), r("S3", "live_map")) == []


def test_a_skipped_map_row_still_anchors(cfg):
    found = problems(cfg, r("S1", "consult_domain"), r("S2", "live_map", "skipped: docs-only change"),
                     r("S3", "consult_data"))
    assert len(found) == 1 and "consult_data" in found[0] and "S2" in found[0]


def test_the_owners_read_anchors_when_it_comes_before_the_map(cfg):
    found = problems(cfg, r("S1", "consult_domain"), r("S2", "owner_sanity_check"), r("S3", "consult_data"),
                     r("S4", "live_map"))
    assert len(found) == 1 and "consult_data" in found[0] and "S2" in found[0]


def test_a_later_code_read_below_the_map_is_fine(cfg):
    assert problems(cfg, r("S1", "consult_domain"), r("S2", "consult_data"), r("S3", "live_map"),
                    r("S4", "implementation", owner="dev-builder"), r("S5", "consult_data")) == []


def test_a_row_binding_the_read_and_the_map_together_is_not_above_the_map(cfg):
    found = problems(cfg, r("S1", "consult_domain"), r("S2", "consult_data, live_map"))
    assert len(found) == 1 and "consult_data" in found[0]


def test_no_anchor_row_is_a_problem(cfg):
    found = problems(cfg, r("S1", "consult_domain"), r("S2", "consult_data"), r("S3", "gate"))
    assert found == ["no row binds live_map or owner_sanity_check, so the design reads have nothing to "
                     "sit above; the map is how the design reaches the owner"]


def test_every_read_is_checked_by_name_on_a_split_config(tmp_path):
    steps = tuple(s for s in THIRTEEN if s != "consult_domain") + ("consult_sleep", "consult_legal")
    split = make_config(tmp_path, minimal_toml(
        head='design_reads = ["consult_sleep", "consult_legal", "consult_data"]', steps=steps))
    found = problems(split, r("S1", "consult_sleep"), r("S2", "consult_data"), r("S3", "live_map"))
    assert len(found) == 1 and "consult_legal" in found[0] and "ABSENT" in found[0]


def test_no_design_reads_configured_means_no_problems(tmp_path):
    none = make_config(tmp_path, minimal_toml(head="design_reads = []"))
    assert problems(none, r("S1", "gate")) == []


# --- the review check ----------------------------------------------------------------------------

@pytest.fixture
def reviewed(tmp_path):
    return make_config(tmp_path, minimal_toml(head='reviews = ["conformance", "code_review"]'))


def reviews(cfg, *rows):
    return review_problems(parse_storyline(story(*rows), cfg), cfg)


def test_the_review_anchors_are_the_steps_that_change_the_code():
    assert REVIEW_ANCHORS == ("implementation", "pr_review")


def test_both_reviews_in_one_row_below_the_code_pass(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "qa"),
                   r("S3", "conformance, code_review"), r("S4", "squash_merge")) == []


def test_an_absent_review_is_a_problem_naming_it(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance"),
                    r("S3", "squash_merge"))
    assert len(found) == 1 and "code_review" in found[0] and "ABSENT" in found[0]


def test_a_skipped_review_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", "skipped: docs-only change, no code"),
                   r("S2", "conformance, code_review", "skipped: docs-only change, no code to review"),
                   r("S3", "squash_merge")) == []


def test_a_skipped_review_above_the_code_is_a_problem(reviewed):
    found = reviews(reviewed, r("S1", "conformance, code_review", "skipped: nothing to review"),
                    r("S2", "implementation", owner="dev-builder"), r("S3", "squash_merge"))
    assert len(found) == 2 and all("S1" in p and "S2" in p for p in found)


def test_a_review_only_above_the_code_is_a_problem_naming_both_rows(reviewed):
    found = reviews(reviewed, r("S1", "conformance"), r("S2", "code_review"),
                    r("S3", "implementation", owner="dev-builder"), r("S4", "conformance"), r("S5", "squash_merge"))
    assert len(found) == 1 and "code_review" in found[0] and "S2" in found[0] and "S3" in found[0]


def test_a_review_bound_in_the_same_row_as_the_code_is_not_below_it(reviewed):
    found = reviews(reviewed, r("S1", "implementation, conformance, code_review"), r("S2", "squash_merge"))
    assert len(found) == 2 and all("S1" in p for p in found)


def test_no_row_that_changes_the_code_is_a_problem(reviewed):
    found = reviews(reviewed, r("S1", "conformance, code_review"), r("S2", "squash_merge"))
    assert found == ["no row binds implementation or pr_review, so the reviews have no code to sit below; "
                     "bind implementation, as declared or as skipped: <reason>"]


def test_a_review_above_the_pull_request_is_a_problem_naming_both_rows(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "pr_review", owner="dev-builder"), r("S4", "squash_merge"))
    assert len(found) == 2 and all("S2" in p and "S3" in p and "pr_review" in p for p in found)


def test_a_review_below_the_pull_request_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                   r("S3", "conformance, code_review"), r("S4", "squash_merge")) == []


def test_a_review_after_the_merge_is_a_problem_naming_both_rows(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                    r("S3", "squash_merge"), r("S4", "conformance, code_review"))
    assert len(found) == 2 and all("S4" in p and "S3" in p and "squash_merge" in p for p in found)


def test_a_review_in_the_same_row_as_the_merge_is_not_above_it(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                    r("S3", "conformance, code_review, squash_merge"))
    assert len(found) == 2 and all("S3" in p and "squash_merge" in p for p in found)


def test_a_second_merge_after_a_fix_reviewed_again_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                   r("S3", "conformance, code_review"), r("S4", "squash_merge"),
                   r("S5", "implementation", owner="dev-builder"), r("S6", "pr_review", owner="dev-builder"),
                   r("S7", "conformance, code_review"), r("S8", "squash_merge")) == []


def test_an_earlier_merge_with_no_review_above_it_is_a_problem_naming_its_rows(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "squash_merge"),
                    r("S3", "implementation", owner="dev-builder"), r("S4", "conformance, code_review"),
                    r("S5", "squash_merge"))
    assert len(found) == 2 and all("S1" in p and "S2" in p and "squash_merge" in p for p in found)


def test_an_earlier_merge_with_both_reviews_above_it_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                   r("S3", "squash_merge"), r("S4", "implementation", owner="dev-builder"),
                   r("S5", "conformance, code_review"), r("S6", "squash_merge")) == []


def test_a_merge_bound_in_the_same_row_as_the_code_is_named_as_such(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "pr_review, squash_merge", owner="dev-builder"))
    merge = [p for p in found if p.startswith("S3 binds squash_merge")]
    assert len(merge) == 1 and "its own row" in merge[0]
    assert not any(p.startswith("no row") for p in found)


@pytest.mark.parametrize("rows", [
    (("S1", "implementation, squash_merge"), ("S2", "conformance, code_review"), ("S3", "squash_merge")),
    (("S1", "implementation"), ("S2", "conformance, code_review"), ("S3", "pr_review, squash_merge"),
     ("S4", "implementation"), ("S5", "conformance, code_review"), ("S6", "squash_merge")),
], ids=["first row", "middle row"])
def test_a_merge_bound_with_a_change_to_the_code_is_a_problem_wherever_it_sits(reviewed, rows):
    found = reviews(reviewed, *(r(label, binding, owner="dev-builder") for label, binding in rows))
    shared = next(label for label, binding in rows if "squash_merge" in binding and "," in binding)
    assert [p for p in found if p.startswith(f"{shared} binds squash_merge")] != [], found


def test_no_merge_below_the_last_change_to_the_code_is_a_problem(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "squash_merge"), r("S4", "pr_review", owner="dev-builder"),
                    r("S5", "conformance, code_review"), r("S6", "gate"))
    # A skipped squash_merge row would contradict the declared one, so the advice is a declared row.
    assert found == ["no row below S4, the last row that changes the code, binds squash_merge, so the "
                     "reviews have no merge to sit above; squash_merge is declared at S3, above it: bind "
                     "squash_merge, declared, in a row below S4"]


def test_no_merge_at_all_below_the_code_is_to_be_bound_declared_or_skipped(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"),
                    r("S2", "conformance, code_review"))
    assert found == ["no row below S1, the last row that changes the code, binds squash_merge, so the "
                     "reviews have no merge to sit above; bind squash_merge, as declared or as skipped: "
                     "<reason>"]


def test_a_review_bound_again_after_the_last_merge_is_not_refused(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                   r("S3", "conformance, code_review"), r("S4", "squash_merge"), r("S5", "code_review")) == []


def test_two_pull_requests_open_at_once_each_reviewed_then_merged_pass(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                   r("S3", "implementation", owner="dev-builder"), r("S4", "pr_review", owner="dev-builder"),
                   r("S5", "conformance, code_review"), r("S6", "squash_merge"),
                   r("S7", "conformance, code_review"), r("S8", "squash_merge")) == []


def test_a_merge_right_after_another_needs_a_review_of_its_own(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                    r("S3", "implementation", owner="dev-builder"), r("S4", "pr_review", owner="dev-builder"),
                    r("S5", "conformance, code_review"), r("S6", "squash_merge"), r("S7", "squash_merge"))
    assert len(found) == 2 and all("S6" in p and "S7" in p for p in found)
    # S5 did review the code after its last change: the reason is the second merge, not the code.
    assert all("each merge needs a review of its own" in p for p in found)
    assert not any("after it last changed" in p for p in found)


def test_a_row_that_skips_the_code_and_the_merge_together_passes(reviewed):
    skip = "skipped: a docs-only change, no code to build, review or merge"
    assert reviews(reviewed, r("S1", "implementation, pr_review, squash_merge", skip, owner="dev-builder"),
                   r("S2", "conformance, code_review", "skipped: no code to review")) == []


def test_a_review_skipped_in_the_same_row_as_the_skipped_code_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation, conformance, code_review", "skipped: no code"),
                   r("S2", "squash_merge")) == []


def test_a_skipped_code_row_anchors_and_is_named_as_skipped_not_as_a_change(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "pr_review", "skipped: no pull request; pushed to the trunk", owner="dev-builder"),
                    r("S4", "squash_merge"))
    assert len(found) == 2 and all("skipped" in p and "the last change to the code" not in p for p in found)


def test_a_skipped_review_in_the_last_stretch_passes_after_two_merges_back_to_back(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "squash_merge"),
                   r("S3", "conformance, code_review", "skipped: a waiver the owner gave"),
                   r("S4", "squash_merge")) == []


def test_a_skipped_review_above_the_code_is_refused_when_the_last_code_row_skips_the_merge(reviewed):
    found = reviews(reviewed, r("S1", "conformance, code_review", "skipped: a waiver the owner gave"),
                    r("S2", "implementation", owner="dev-builder"),
                    r("S3", "pr_review, squash_merge", "skipped: pushed to the trunk", owner="dev-builder"))
    assert len(found) == 2 and all("S1" in p and "S2" in p for p in found)


def test_a_review_skipped_in_the_row_that_skips_the_merge_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", "skipped: docs only", owner="dev-builder"),
                   r("S2", "conformance, code_review, squash_merge", "skipped: no code to review or merge")) == []


def test_a_merge_skipped_above_the_last_code_row_is_to_be_moved_not_bound_again(reviewed):
    # A skipped step has one row, so binding squash_merge again below would be a parse error.
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"),
                    r("S2", "squash_merge, conformance, code_review", "skipped: pushed to the trunk"),
                    r("S3", "pr_review", owner="dev-builder"))
    assert len(found) == 1 and "skipped at S2" in found[0] and "move that row below S3" in found[0]


def test_a_review_skipped_once_covers_a_charter_that_merges_twice(reviewed):
    skip = "skipped: a hotfix the owner waived the review for"
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "squash_merge"),
                   r("S3", "implementation", owner="dev-builder"), r("S4", "conformance, code_review", skip),
                   r("S5", "squash_merge")) == []


def test_a_review_skipped_above_the_last_change_to_the_code_is_a_problem(reviewed):
    skip = "skipped: a hotfix the owner waived the review for"
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review", skip),
                    r("S3", "squash_merge"), r("S4", "implementation", owner="dev-builder"), r("S5", "squash_merge"))
    assert len(found) == 2 and all("S2" in p and "S4" in p and "S5" in p for p in found)


def test_a_review_in_an_earlier_merges_row_is_named_as_sharing_it(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"),
                    r("S2", "conformance, code_review, squash_merge"), r("S3", "implementation", owner="dev-builder"),
                    r("S4", "conformance, code_review"), r("S5", "squash_merge"))
    assert len(found) == 2 and all("S2" in p and "own row" in p for p in found)


def test_a_fix_bound_as_pr_review_after_the_review_needs_the_review_again(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "pr_review", owner="dev-builder"),
                    r("S3", "conformance, code_review"), r("S4", "pr_review", owner="dev-builder"),
                    r("S5", "squash_merge"))
    assert len(found) == 2 and all("S3" in p and "S4" in p for p in found)


def test_a_fix_after_the_review_needs_both_reviews_again(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "implementation", owner="dev-builder"), r("S4", "code_review"), r("S5", "squash_merge"))
    assert len(found) == 1 and "conformance" in found[0] and "S2" in found[0] and "S3" in found[0]


def test_a_fix_reviewed_again_by_both_passes(reviewed):
    assert reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                   r("S3", "implementation", owner="dev-builder"), r("S4", "conformance, code_review"),
                   r("S5", "squash_merge"), r("S6", "gate")) == []


def test_code_merged_after_the_last_review_is_a_problem(reviewed):
    found = reviews(reviewed, r("S1", "implementation", owner="dev-builder"), r("S2", "conformance, code_review"),
                    r("S3", "implementation", owner="dev-builder"), r("S4", "squash_merge"))
    assert len(found) == 2 and all("S3" in p for p in found)


def test_no_reviews_configured_means_no_review_problems(cfg):
    assert reviews(cfg, r("S1", "gate")) == []


# --- agent frontmatter ---------------------------------------------------------------------------

def agent(path, name, tools="Read, Grep, Edit", model="opus", body="The body.", extra=""):
    lines = ["---", f"name: {name}", "description: A seat."]
    if tools is not None:
        lines.append(f"tools: {tools}")
    if model is not None:
        lines.append(f"model: {model}")
    if extra:
        lines.append(extra)
    path.write_text("\n".join(lines + ["---", "", body, ""]), encoding="utf-8")
    return path


@pytest.mark.parametrize("tools, expected", [
    ("Read, Grep, Edit", ["Read", "Grep", "Edit"]),
    ("[Read, Grep]", ["Read", "Grep"]),
    ("Read  # why it reads", ["Read"]),
])
def test_agent_frontmatter_reads_the_inline_tool_forms(tmp_path, tools, expected):
    assert agent_frontmatter(agent(tmp_path / "a.md", "a", tools=tools))["tools"] == expected


def test_agent_frontmatter_reads_a_block_tool_list(tmp_path):
    path = tmp_path / "a.md"
    path.write_text("---\nname: a\ntools:\n  - Read\n  - Bash\nmodel: opus\n---\nbody\n", encoding="utf-8")
    assert agent_frontmatter(path)["tools"] == ["Read", "Bash"]


def test_agent_model_reads_the_declared_model_and_none_when_absent(tmp_path):
    assert agent_frontmatter(agent(tmp_path / "a.md", "a"))["model"] == "opus"
    assert agent_frontmatter(agent(tmp_path / "b.md", "b", model=None))["model"] is None


def test_agent_model_ignores_a_model_line_in_the_body(tmp_path):
    path = agent(tmp_path / "a.md", "a", model=None, body="model: opus\ntools: Bash\n")
    meta = agent_frontmatter(path)
    assert meta["model"] is None and meta["tools"] == ["Read", "Grep", "Edit"]


def test_agent_model_strips_a_trailing_comment(tmp_path):
    assert agent_frontmatter(agent(tmp_path / "a.md", "a", model="opus  # judgement seat"))["model"] == "opus"


def test_unterminated_frontmatter_declares_nothing(tmp_path):
    path = tmp_path / "a.md"
    path.write_text("---\nname: a\ntools: Read\nmodel: opus\nno closing line\n", encoding="utf-8")
    assert agent_frontmatter(path) == {"name": None, "description": None, "model": None, "tools": []}


# --- the roster guard -------------------------------------------------------------------------------

@pytest.fixture
def team(tmp_path):
    """The minimal config's two seats, with matching agent files."""
    cfg = make_config(tmp_path)
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir(parents=True)
    agent(agents / "dev-lead.md", "dev-lead", tools="Read, Grep, Edit", model="opus")
    agent(agents / "dev-builder.md", "dev-builder", tools="Read, Bash", model="sonnet")
    return cfg, agents


def test_a_roster_that_matches_its_files_passes(team):
    cfg, agents = team
    assert roster_problems(cfg) == []
    assert roster_problems(cfg, agents) == []


def test_a_forbidden_tool_substring_is_flagged_case_insensitively(tmp_path):
    cfg = make_config(tmp_path, minimal_toml(head='forbidden_tools = ["deploy"]').replace(
        'tools = ["Read", "Bash"]', 'tools = ["Read", "Bash", "mcp__prod__Deploy-service"]'))
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir(parents=True)
    agent(agents / "dev-lead.md", "dev-lead")
    agent(agents / "dev-builder.md", "dev-builder", tools="Read, Bash, mcp__prod__Deploy-service", model="sonnet")
    found = roster_problems(cfg)
    assert len(found) == 1 and "dev-builder" in found[0] and "Deploy-service" in found[0] and "deploy" in found[0]


def test_a_grant_that_diverges_from_the_roster_names_the_missing_and_extra_tools(team):
    cfg, agents = team
    agent(agents / "dev-builder.md", "dev-builder", tools="Read, Write", model="sonnet")
    found = roster_problems(cfg)
    assert len(found) == 1 and "missing Bash" in found[0] and "extra Write" in found[0]


def test_an_omitted_model_is_flagged(team):
    cfg, agents = team
    agent(agents / "dev-lead.md", "dev-lead", model=None)
    assert any("dev-lead" in p and "model" in p for p in roster_problems(cfg))


def test_a_model_downgrade_is_flagged(team):
    cfg, agents = team
    agent(agents / "dev-lead.md", "dev-lead", model="haiku")
    found = roster_problems(cfg)
    assert len(found) == 1 and "'haiku'" in found[0] and "'opus'" in found[0]


def test_an_undeclared_tools_key_reads_as_unrestricted(team):
    cfg, agents = team
    agent(agents / "dev-lead.md", "dev-lead", tools=None)
    found = roster_problems(cfg)
    assert len(found) == 1 and "unrestricted" in found[0]


def test_an_unregistered_dev_file_is_drift(team):
    cfg, agents = team
    agent(agents / "dev-stray.md", "dev-stray")
    found = roster_problems(cfg)
    assert len(found) == 1 and "dev-stray" in found[0] and "no [seats." in found[0]


def test_an_agent_file_with_a_capital_extension_is_checked_on_every_platform(team, monkeypatch):
    cfg, agents = team
    agent(agents / "dev-rogue.MD", "dev-rogue", tools=None)
    # glob minds case on Linux and not on Windows; the guard must not depend on which.
    monkeypatch.setattr(Path, "glob", lambda self, pattern: iter(()))
    found = roster_problems(cfg)
    assert len(found) == 1 and "dev-rogue" in found[0] and "no [seats." in found[0]


def test_a_seat_entry_that_cannot_be_read_is_a_problem_not_a_crash(team):
    cfg, agents = team
    (agents / "dev-lead.md").unlink()
    (agents / "dev-lead.md").mkdir()
    found = roster_problems(cfg)
    assert len(found) == 1 and "dev-lead" in found[0] and "cannot read" in found[0]


def test_a_non_dev_file_with_no_entry_is_not_the_rosters_business(team):
    cfg, agents = team
    agent(agents / "helper.md", "helper", tools="Bash")
    assert roster_problems(cfg) == []


def test_a_roster_entry_with_no_file_yet_is_not_a_problem(team):
    cfg, agents = team
    (agents / "dev-builder.md").unlink()
    assert roster_problems(cfg) == []


def test_a_rostered_agent_is_checked_regardless_of_its_filename(tmp_path):
    cfg = make_config(tmp_path, minimal_toml().replace("dev-lead", "lead"))
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir(parents=True)
    agent(agents / "lead.md", "lead", tools="Read, Bash")
    found = roster_problems(cfg)
    assert len(found) == 1 and found[0].startswith("lead:")


def test_a_frontmatter_name_that_differs_from_the_file_is_a_problem(team):
    cfg, agents = team
    agent(agents / "dev-lead.md", "dev-leader")
    found = roster_problems(cfg)
    assert len(found) == 1 and "dev-leader" in found[0] and "name:" in found[0]


def test_a_missing_agents_folder_checks_nothing(tmp_path):
    assert roster_problems(make_config(tmp_path)) == []


def test_an_agent_file_with_a_byte_order_mark_reads_like_any_other(team):
    cfg, agents = team
    path = agents / "dev-lead.md"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert roster_problems(cfg) == []


def test_an_agent_file_that_is_not_utf8_is_a_problem_not_a_crash(team):
    cfg, agents = team
    (agents / "dev-lead.md").write_bytes(
        "---\nname: dev-lead\ndescription: Caf\u00e9\ntools: Read, Grep, Edit\nmodel: opus\n---\n".encode("cp1252"))
    found = roster_problems(cfg)
    assert len(found) == 1 and found[0].startswith("dev-lead:") and "UTF-8" in found[0]

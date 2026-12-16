"""The worked example is real: its charters parse, its roster passes, its dev map re-renders byte for byte,
and its track page carries the shared page code. Drift between the example and the tools fails here."""

import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import KIT_ROOT
from devteam.checks import agent_frontmatter, design_read_problems, review_problems, roster_problems
from devteam.config import load_config
from devteam.devmap import read_delta_file, render_map, tree_dep_graph
from devteam.storyline import parse_storyline
from devteam.track import page_code, track_problems
from helpers import relative_links

EXAMPLE = KIT_ROOT / "example"
CONFIG = EXAMPLE / "devteam.toml"
CHARTERS = sorted((EXAMPLE / "charters").glob("*.md"))
SPLIT = ("dev-implementer-backend", "dev-implementer-mobile", "dev-domain-sleep", "dev-domain-legal")
UNSPLIT = ("dev-architect", "dev-scrum", "dev-data", "dev-qa", "dev-code-reviewer")


@pytest.fixture(scope="module")
def cfg():
    return load_config(CONFIG)


def cli(*args, cwd=KIT_ROOT):
    env = dict(os.environ, PYTHONPATH=str(KIT_ROOT))
    done = subprocess.run([sys.executable, "-m", "devteam", *args], cwd=cwd, env=env, capture_output=True)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


def test_the_example_is_the_extended_team(cfg):
    assert set(cfg.seats) == set(SPLIT) | set(UNSPLIT)
    assert cfg.design_reads == ("consult_sleep", "consult_legal", "consult_data")
    assert cfg.reviews == ("conformance", "code_review")
    implementation = next(s for s in cfg.steps if s.id == "implementation")
    assert set(implementation.owners) == {"dev-implementer-backend", "dev-implementer-mobile"}


def test_there_are_six_charters():
    assert [p.stem for p in CHARTERS] == ["T1", "T2", "T3", "T4", "T5", "T6"]


@pytest.mark.parametrize("charter", CHARTERS, ids=lambda p: p.stem)
def test_every_example_charter_parses_with_no_design_read_or_review_problems(cfg, charter):
    story = parse_storyline(charter.read_text(encoding="utf-8"), cfg)
    assert design_read_problems(story, cfg) == []
    assert review_problems(story, cfg) == []


def _review_records(charter):
    return charter.read_text(encoding="utf-8").split("\n## Review records\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("charter", CHARTERS, ids=lambda p: p.stem)
def test_every_example_review_is_recorded_round_by_round_in_each_personas_own_subsection(charter):
    records = _review_records(charter)
    conformance = records.split("### Conformance (`dev-architect`)\n", 1)[1].split("\n### ", 1)[0]
    code = records.split("### Code review (`dev-code-reviewer`)\n", 1)[1].split("\n### ", 1)[0]
    assert "**Round 1," in conformance and "**Round 1," in code
    rounds = [line for line in (conformance + code).splitlines() if line.startswith("- **Round ")]
    assert [r for r in rounds if ", on " not in r.split(":", 1)[0]] == [], "each round names its commit"


@pytest.mark.parametrize("charter", CHARTERS, ids=lambda p: p.stem)
def test_every_example_review_sits_below_the_pull_request(cfg, charter):
    story = parse_storyline(charter.read_text(encoding="utf-8"), cfg)
    rows = [row.loop_steps for row in story.rows]
    first_review = next(i for i, steps in enumerate(rows) if "code_review" in steps)
    assert any("pr_review" in steps for steps in rows[:first_review])


def test_the_example_shows_the_architect_spawning_deep_dives(cfg):
    deep = {}
    for charter in CHARTERS:
        text = charter.read_text(encoding="utf-8")
        labels = [line.split("|")[1].strip() for line in text.splitlines()
                  if line.startswith("| S") and "(deep dive for the architect)" in line.split("|")[2]]
        rows = {row.step: row for row in parse_storyline(text, cfg).rows}
        deep.update({charter.stem: [rows[label].owners for label in labels]} if labels else {})
    assert deep == {"T4": [("dev-data",)], "T6": [("dev-code-reviewer",)]}


def test_every_example_deep_dive_is_bound_none_not_the_step_its_seat_usually_owns(cfg):
    for charter in CHARTERS:
        text = charter.read_text(encoding="utf-8")
        labels = [line.split("|")[1].strip() for line in text.splitlines()
                  if line.startswith("| S") and "(deep dive for the architect)" in line.split("|")[2]]
        rows = {row.step: row for row in parse_storyline(text, cfg).rows}
        assert [label for label in labels if rows[label].loop_steps] == [], charter.stem


def test_the_plain_task_declares_every_design_read(cfg):
    story = parse_storyline((EXAMPLE / "charters" / "T3.md").read_text(encoding="utf-8"), cfg)
    assert {read: story.states[read] for read in cfg.design_reads} == {read: "declared" for read in cfg.design_reads}


def test_the_refused_t5_draft_names_consult_legal_absent():
    code, out, _ = cli("check", "example/charters/refused/T5-v1.md", "--config", "example/devteam.toml")
    problems = [line for line in out.splitlines() if "storyline parses" not in line]
    assert code == 1 and len(problems) == 1
    assert "consult_legal" in problems[0] and "ABSENT" in problems[0]


def test_the_example_roster_is_clean_and_its_unsplit_seats_are_the_kits_seats(cfg):
    assert roster_problems(cfg) == []
    assert sorted(p.stem for p in (EXAMPLE / ".claude" / "agents").glob("*.md")) == sorted(SPLIT)
    for name in UNSPLIT:
        meta = agent_frontmatter(KIT_ROOT / "agents" / f"{name}.md")
        assert (set(meta["tools"]), meta["model"]) == (set(cfg.seats[name].tools), cfg.seats[name].model), name


def _section(path, heading):
    text = path.read_text(encoding="utf-8")
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("split", [s for s in SPLIT if s.startswith("dev-implementer-")])
def test_the_split_implementers_carry_the_kits_code_quality_section_unchanged(split):
    kit = _section(KIT_ROOT / "agents" / "dev-implementer.md", "## Code quality")
    assert _section(EXAMPLE / ".claude" / "agents" / f"{split}.md", "## Code quality") == kit


@pytest.mark.parametrize("split", [s for s in SPLIT if s.startswith("dev-domain-")])
def test_the_split_experts_carry_every_section_of_the_kits_expert_but_the_field_unchanged(split):
    def sections(path):
        text = path.read_text(encoding="utf-8")
        return {chunk.split("\n", 1)[0]: chunk for chunk in text.split("\n## ")[1:]}
    kit = sections(KIT_ROOT / "agents" / "dev-domain-expert.md")
    mine = sections(EXAMPLE / ".claude" / "agents" / f"{split}.md")
    assert set(mine) == set(kit)
    assert [h for h in kit if h != "Your field" and mine[h] != kit[h]] == []


def test_every_example_gate_record_states_every_done_item():
    for charter in CHARTERS:
        text = charter.read_text(encoding="utf-8")
        done = text.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
        items = [line.split(".", 1)[0] for line in done.splitlines() if line[:1].isdigit()]
        gate = text.split("## Gate records", 1)[1].split("\n## ", 1)[0]
        for record in gate.split("\n- **")[1:]:
            flat = " ".join(record.split())
            named = {n for phrase in re.findall(r"\b[Ii]tems? (\d+(?:(?:, | and )\d+)*)", flat)
                     for n in re.findall(r"\d+", phrase)}
            assert [n for n in items if n not in named] == [], (charter.stem, flat[:40])


def _render_t6_pr2(cfg):
    delta = read_delta_file(EXAMPLE / "dev-maps" / "T6-pr2.delta.json")
    story = parse_storyline((EXAMPLE / "charters" / "T6.md").read_text(encoding="utf-8"), cfg)
    return render_map(config=cfg, task="T6", phase="pr2", charter_path="charters/T6.md", storyline=story,
                      delta=delta, graph=tree_dep_graph(cfg.root, "src", delta.branch, cfg.map.universe),
                      source_prefix="src")


def test_t6_pr2_re_renders_byte_for_byte(cfg):
    assert (EXAMPLE / "dev-maps" / "T6-pr2.md").read_bytes() == _render_t6_pr2(cfg).encode("utf-8")


def test_the_cli_renders_the_same_t6_pr2(cfg, tmp_path):
    out = tmp_path / "T6-pr2.md"
    code, _, err = cli("map", "--task", "T6", "--phase", "pr2", "--charter", "example/charters/T6.md",
                       "--delta-file", "example/dev-maps/T6-pr2.delta.json", "--config", "example/devteam.toml",
                       "--out", str(out))
    assert code == 0, err
    assert out.read_bytes() == (EXAMPLE / "dev-maps" / "T6-pr2.md").read_bytes()


S9_RULES_START = "\n# Which watched module may import which"


def test_the_frozen_receipt_is_the_tools_output_for_the_tree_and_storyline_at_s9(tmp_path):
    # T6 at S9, rebuilt: the endpoint imported the forecast's private model and built its sentences
    # itself (the wording module came with the fix), and the storyline held only the rows planned then.
    s9 = tmp_path / "example"
    shutil.copytree(EXAMPLE, s9, ignore=shutil.ignore_patterns("__pycache__"))
    (s9 / "src" / "briefing" / "api" / "wording.py").unlink()
    endpoint = s9 / "src" / "briefing" / "api" / "endpoint.py"
    source = endpoint.read_text(encoding="utf-8")
    assert source.count("from briefing.api import wording\n") == 1
    endpoint.write_text(source.replace("from briefing.api import wording\n", "from briefing.forecast import _model\n"),
                        encoding="utf-8")
    # The rules came at S10d, from this very review: at S9 the config had none.
    config = s9 / "devteam.toml"
    toml = config.read_text(encoding="utf-8")
    assert toml.count(S9_RULES_START) == 1
    config.write_text(toml[:toml.index(S9_RULES_START)], encoding="utf-8")
    charter = s9 / "charters" / "T6.md"
    lines = charter.read_text(encoding="utf-8").splitlines(keepends=True)
    charter.write_text("".join(line for line in lines if not line.startswith("| S10") or line.startswith("| S10 |")),
                       encoding="utf-8")
    note = ("Frozen record of the first PR-time map: the code and the storyline it measured have since changed, "
            "so it is never re-rendered. The map after the fix is T6-pr2.md.")
    out = tmp_path / "T6-pr.md"
    code, _, err = cli("map", "--task", "T6", "--phase", "pr", "--charter", str(charter),
                       "--delta-file", str(s9 / "dev-maps" / "T6-pr.delta.json"), "--config", str(s9 / "devteam.toml"),
                       "--note", note, "--out", str(out))
    assert code == 0, err
    assert out.read_bytes() == (EXAMPLE / "dev-maps" / "T6-pr.md").read_bytes()


def test_the_frozen_receipt_shows_the_private_import_and_the_current_one_does_not():
    frozen = (EXAMPLE / "dev-maps" / "T6-pr.md").read_text(encoding="utf-8")
    current = (EXAMPLE / "dev-maps" / "T6-pr2.md").read_text(encoding="utf-8")
    bad = "m_briefing.api.endpoint --> m_briefing.forecast._model"
    assert bad in frozen and "PRESENT (1 private import across packages)" in frozen
    assert "Frozen record" in frozen
    assert bad not in current and "NONE (0 private imports across packages)" in current
    # The rule T6's review led to came after the frozen map, which has none; the current map holds it.
    assert "UNMEASURED (no rules in [map].may_import)" in frozen and "outside the rules" not in frozen
    assert "NONE (0 imports outside the rules)" in current
    assert "m_briefing.api.endpoint --> m_briefing.forecast.heart_rate" in current
    assert "m_briefing.api.endpoint -.-> m_briefing.forecast.traffic" in current
    assert "- `src/briefing/api/wording.py`" in current


def test_the_example_track_page_is_clean_and_carries_the_template_code():
    page = (EXAMPLE / "tracks" / "morning-briefing.html").read_text(encoding="utf-8")
    assert track_problems(page) == []
    assert page_code(page) == page_code((KIT_ROOT / "templates" / "track.html").read_text(encoding="utf-8"))


def test_check_all_passes_on_the_example():
    code, out, err = cli("check-all", "--config", "example/devteam.toml")
    assert code == 0, out + err
    assert "charters: 6 checked, 0 problems" in out and "check-all: clean" in out


def test_every_relative_link_in_the_walkthrough_resolves():
    readme = EXAMPLE / "README.md"
    links = relative_links(readme)
    assert links, "the walkthrough links no file"
    assert [t for t in links if not (readme.parent / t).exists()] == []


def test_the_walkthrough_says_it_is_illustrative_before_anything_else():
    lines = (EXAMPLE / "README.md").read_text(encoding="utf-8").split("\n\n")
    assert lines[0].startswith("# ") and "illustrative" in lines[1].lower()

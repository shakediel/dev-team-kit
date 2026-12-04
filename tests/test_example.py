"""The worked example is real: its charters parse, its roster passes, its dev map re-renders byte for byte,
and its track page carries the shared page code. Drift between the example and the tools fails here."""

import os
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


@pytest.mark.parametrize("charter", CHARTERS, ids=lambda p: p.stem)
def test_every_example_definition_of_done_asks_for_both_review_verdicts(charter):
    done = charter.read_text(encoding="utf-8").split("## Definition of done", 1)[1].split("\n## ", 1)[0]
    assert "`dev-code-reviewer`" in done and "`dev-architect`" in done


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


def test_the_frozen_receipt_shows_the_private_import_and_the_current_one_does_not():
    frozen = (EXAMPLE / "dev-maps" / "T6-pr.md").read_text(encoding="utf-8")
    current = (EXAMPLE / "dev-maps" / "T6-pr2.md").read_text(encoding="utf-8")
    bad = "briefing.api.endpoint --> briefing.forecast._model"
    assert bad in frozen and "PRESENT (1 private import across packages)" in frozen
    assert "Frozen record" in frozen
    assert bad not in current and "NONE (0 private imports across packages)" in current
    assert "briefing.api.endpoint --> briefing.forecast.heart_rate" in current
    assert "briefing.api.endpoint -.-> briefing.forecast.traffic" in current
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

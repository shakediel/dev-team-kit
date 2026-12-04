"""The kit's own documents, held to its tools: the seats against the roster, the template charter against
the parser, and every command a document shows against the CLI."""

import pytest

from conftest import KIT_ROOT
from devteam.__main__ import build_parser
from devteam.checks import design_read_problems, review_problems, roster_problems
from devteam.config import load_config
from devteam.storyline import ABSENT, SKIPPED, parse_storyline
from helpers import documented_commands, image_sources, parse_error, relative_links

TEMPLATE_CONFIG = KIT_ROOT / "templates" / "devteam.toml"
SEATS = KIT_ROOT / "agents"
SEVEN = ("dev-architect", "dev-scrum", "dev-domain-expert", "dev-data", "dev-implementer", "dev-qa",
         "dev-code-reviewer")
#: The code-quality principles the team holds code to. The implementer writes to them and the code reviewer
#: reviews against them, so both prompts must name every one.
PRINCIPLES = ("clean code", "modularity", "separation of concerns", "design patterns", "reusability")


def documents():
    found = sorted(SEATS.glob("*.md")) + sorted((KIT_ROOT / "templates").glob("*.md"))
    for name in ("README.md", "METHODOLOGY.md", "SETUP.md", "CLAUDE.md"):
        if (KIT_ROOT / name).exists():
            found.append(KIT_ROOT / name)
    found += sorted((KIT_ROOT / "example").rglob("*.md")) if (KIT_ROOT / "example").is_dir() else []
    return found


def test_the_seven_seats_pass_the_template_roster():
    assert sorted(p.stem for p in SEATS.glob("*.md")) == sorted(SEVEN)
    assert roster_problems(load_config(TEMPLATE_CONFIG), SEATS) == []


@pytest.mark.parametrize("seat", SEVEN)
def test_every_seat_states_its_handback_and_checkpoint(seat):
    text = (SEATS / f"{seat}.md").read_text(encoding="utf-8")
    assert [m for m in ("Consults:", "CHECKPOINT", "80 tool calls") if m not in text] == []


def test_the_architect_states_its_design_phase_limit():
    text = (SEATS / "dev-architect.md").read_text(encoding="utf-8")
    assert "RETIRE" in text and "150 tool calls" in text


def test_the_domain_expert_has_a_field_section_to_fill():
    assert "\n## Your field\n" in (SEATS / "dev-domain-expert.md").read_text(encoding="utf-8")


def test_the_template_charter_parses_and_its_design_reads_and_reviews_are_in_place():
    cfg = load_config(TEMPLATE_CONFIG)
    story = parse_storyline((KIT_ROOT / "templates" / "charter.md").read_text(encoding="utf-8"), cfg)
    assert design_read_problems(story, cfg) == []
    assert review_problems(story, cfg) == []
    assert [step for step, state in story.states.items() if state == ABSENT] == []
    assert any(state == SKIPPED for state in story.states.values())


def test_the_template_review_is_one_row_with_two_personas():
    cfg = load_config(TEMPLATE_CONFIG)
    story = parse_storyline((KIT_ROOT / "templates" / "charter.md").read_text(encoding="utf-8"), cfg)
    rows = [row for row in story.rows if set(cfg.reviews) & set(row.loop_steps)]
    assert [(set(row.loop_steps), set(row.owners)) for row in rows] == [
        ({"conformance", "code_review"}, {"dev-architect", "dev-code-reviewer"})]


@pytest.mark.parametrize("seat", ("dev-implementer", "dev-code-reviewer"))
def test_the_seats_that_write_and_review_code_name_every_principle(seat):
    text = (SEATS / f"{seat}.md").read_text(encoding="utf-8").lower()
    assert [p for p in PRINCIPLES if p not in text] == []


def test_the_template_definition_of_done_asks_for_both_review_verdicts():
    charter = (KIT_ROOT / "templates" / "charter.md").read_text(encoding="utf-8")
    done = charter.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
    assert "`dev-code-reviewer`" in done and "`dev-architect`" in done
    assert "\n## Review records\n" in charter


def test_every_documented_command_parses():
    commands = documented_commands(documents())
    assert commands, "no document shows a devteam command"
    parser = build_parser()
    failures = [(path.relative_to(KIT_ROOT).as_posix(), args, parse_error(parser, args)) for path, args in commands]
    assert [f for f in failures if f[2]] == []


def test_the_architect_states_the_receipt_path_the_tool_writes():
    from devteam.devmap import receipt_path

    cfg = load_config(TEMPLATE_CONFIG)
    written = receipt_path(cfg, "<task>", "<phase>").relative_to(cfg.root).as_posix()
    assert f"`{written}`" in (SEATS / "dev-architect.md").read_text(encoding="utf-8")


def test_the_readme_has_its_sections():
    headings = [line.lstrip("#").strip().lower() for line in
                (KIT_ROOT / "README.md").read_text(encoding="utf-8").splitlines() if line.startswith("## ")]
    wanted = ("the team", "the loop", "quick start", "extending the team", "what is enforced", "track map",
              "worked example")
    assert [w for w in wanted if not any(h.startswith(w) or w in h for h in headings)] == []


def test_the_handle_appears_in_the_readme_only_in_the_install_url_and_the_badge():
    import tomllib

    handle = tomllib.loads((KIT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["authors"][0]["name"]
    lines = [line for line in (KIT_ROOT / "README.md").read_text(encoding="utf-8").splitlines() if handle in line]
    assert lines, "the README carries no install URL"
    assert [line for line in lines if f"github.com/{handle}/dev-team-kit" not in line] == []


def test_the_methodology_exists_and_is_linked_from_the_readme():
    assert "(METHODOLOGY.md)" in (KIT_ROOT / "README.md").read_text(encoding="utf-8")


def test_every_relative_link_in_the_kits_documents_resolves():
    broken = [(path.relative_to(KIT_ROOT).as_posix(), target) for path in documents()
              for target in relative_links(path) if target and not (path.parent / target).exists()]
    assert broken == []


def test_every_image_a_document_shows_exists():
    shown = [(path, target) for path in documents() for target in image_sources(path)]
    assert shown, "no document shows a figure"
    assert [(p.relative_to(KIT_ROOT).as_posix(), t) for p, t in shown if not (p.parent / t).is_file()] == []

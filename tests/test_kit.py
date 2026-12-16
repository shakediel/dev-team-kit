"""The kit's own documents, held to its tools: the seats against the roster, the template charter against
the parser, every command a document shows against the CLI, and the few rules only a prompt can hold."""

from conftest import KIT_ROOT
from devteam.__main__ import build_parser
from devteam.checks import design_read_problems, review_problems, roster_problems
from devteam.config import load_config
from devteam.storyline import ABSENT, SKIPPED, parse_storyline
from helpers import documented_commands, image_sources, parse_error, relative_links

TEMPLATE_CONFIG = KIT_ROOT / "templates" / "devteam.toml"
TEMPLATE_CHARTER = KIT_ROOT / "templates" / "charter.md"
SEATS = KIT_ROOT / "agents"
SEVEN = ("dev-architect", "dev-scrum", "dev-domain-expert", "dev-data", "dev-implementer", "dev-qa",
         "dev-code-reviewer")
REVIEWERS = ("dev-architect", "dev-code-reviewer")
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


def seat(name):
    return (SEATS / f"{name}.md").read_text(encoding="utf-8")


def template_storyline():
    cfg = load_config(TEMPLATE_CONFIG)
    return cfg, parse_storyline(TEMPLATE_CHARTER.read_text(encoding="utf-8"), cfg)


# --- the seats and the template charter, against the tools ---------------------------------------------

def test_the_seven_seats_pass_the_template_roster():
    assert sorted(p.stem for p in SEATS.glob("*.md")) == sorted(SEVEN)
    assert roster_problems(load_config(TEMPLATE_CONFIG), SEATS) == []


def test_the_template_charter_parses_and_its_design_reads_and_reviews_are_in_place():
    cfg, story = template_storyline()
    assert design_read_problems(story, cfg) == []
    assert review_problems(story, cfg) == []
    assert [step for step, state in story.states.items() if state == ABSENT] == []
    assert any(state == SKIPPED for state in story.states.values())


def test_the_template_review_is_one_row_with_two_personas_below_the_pull_request():
    cfg, story = template_storyline()
    rows = [row for row in story.rows if set(cfg.reviews) & set(row.loop_steps)]
    assert [(set(row.loop_steps), set(row.owners)) for row in rows] == [
        ({"conformance", "code_review"}, {"dev-architect", "dev-code-reviewer"})]
    steps = [row.loop_steps for row in story.rows]
    review = next(i for i, s in enumerate(steps) if "code_review" in s)
    assert any("pr_review" in s for s in steps[:review])


def test_the_template_charter_asks_for_both_verdicts_and_gives_each_persona_its_own_records():
    charter = TEMPLATE_CHARTER.read_text(encoding="utf-8")
    done = charter.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
    assert "`dev-code-reviewer`" in done and "`dev-architect`" in done
    records = charter.split("\n## Review records\n", 1)[1].split("\n## ", 1)[0]
    headings = [line for line in records.splitlines() if line.startswith("### ")]
    assert headings == ["### Conformance (`dev-architect`)", "### Code review (`dev-code-reviewer`)", "### Rulings"]


# --- the rules only a prompt can hold ------------------------------------------------------------------
# No check sees a seat follow its prompt, so these hold the sentences that state the rules the loop rests
# on. A rewording fails here: change the test with it, and keep the rule.

def test_every_seat_states_its_handback_and_checkpoint():
    missing = {name: [m for m in ("Consults:", "CHECKPOINT", "80 tool calls") if m not in seat(name)]
               for name in SEVEN}
    assert {name: m for name, m in missing.items() if m} == {}


def test_the_architect_states_its_design_phase_limit():
    text = seat("dev-architect")
    assert "RETIRE" in text and "150 tool calls" in text


def test_the_seats_that_write_and_review_code_name_every_principle():
    for name in ("dev-implementer", "dev-code-reviewer"):
        text = seat(name).lower()
        assert [p for p in PRINCIPLES if p not in text] == [], name


def test_each_review_persona_reads_in_a_worktree_at_the_commit_under_review_and_posts_nothing():
    # The branch may already hold the other persona's verdict: a search of the working tree, or a git
    # log past the commit, would find it. A worktree at the commit under review holds neither verdict.
    for name in REVIEWERS:
        text = seat(name)
        assert "git worktree add --detach" in text and "git worktree remove" in text, name
        assert "Do not post" in text, name


def test_only_the_architect_spawns_deep_dives_and_a_deep_dive_spawns_none():
    for path in SEATS.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        if path.stem == "dev-architect":
            assert "**Deep dives.**" in text
        else:
            assert "**Deep dives.**" not in text and "`Agent` is for consults only." in text, path.stem
    section = seat("dev-architect").split("## When you are a deep dive\n", 1)[1].split("\n## ", 1)[0]
    assert "no verdict" in section and "write nothing" in section and "spawn no deep dive" in section


def test_every_place_that_states_the_review_bound_gives_each_merge_its_own_review():
    for path in ("README.md", "METHODOLOGY.md", "SETUP.md", "templates/devteam.toml", "agents/dev-scrum.md"):
        lines = (KIT_ROOT / path).read_text(encoding="utf-8").splitlines()
        text = " ".join(" ".join(line.lstrip("#").strip() for line in lines).split())   # toml comments too
        assert "or the merge before it if later" in text, path


# --- the documents, against the tools and the files ----------------------------------------------------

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
    assert f"`{written}`" in seat("dev-architect")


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


def test_every_relative_link_in_the_kits_documents_resolves():
    broken = [(path.relative_to(KIT_ROOT).as_posix(), target) for path in documents()
              for target in relative_links(path) if target and not (path.parent / target).exists()]
    assert broken == []


def test_every_image_a_document_shows_exists():
    shown = [(path, target) for path in documents() for target in image_sources(path)]
    assert shown, "no document shows a figure"
    assert [(p.relative_to(KIT_ROOT).as_posix(), t) for p, t in shown if not (p.parent / t).is_file()] == []

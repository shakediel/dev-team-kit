"""The devteam CLI, run as a real `python -m devteam` subprocess, exit codes and all."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import KIT_ROOT, git, minimal_toml
from devteam.__main__ import build_parser
from devteam.config import load_config
from devteam.devmap import read_delta_file, render_map, tree_dep_graph
from devteam.storyline import parse_storyline

HEADER = "| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|---|"
CLEAN = HEADER + """
| S1 | `dev-lead` + `dev-builder` | Charter handshake. | charter_handshake | declared |
| S2 | `dev-lead` | The domain read. | consult_domain | declared |
| S3 | `dev-lead` | The data read. | consult_data | skipped: no data is touched |
| S4 | `dev-lead` | Render the live map. | live_map | declared |
| S5 | `owner` | The owner reads the map. | owner_sanity_check | declared |
"""
ABSENT_READ = HEADER + """
| S1 | `dev-lead` | The data read. | consult_data | declared |
| S2 | `dev-lead` | Render the live map. | live_map | declared |
"""
UNIVERSE_TOML = minimal_toml(tail='[map]\nsource_root = "src"\nuniverse = ["app.a", "app.b"]')


def run(args, cwd, env=None):
    full = dict(os.environ, PYTHONPATH=str(KIT_ROOT))
    full.pop("PYTHONIOENCODING", None)
    full.update(env or {})
    done = subprocess.run([sys.executable, "-m", "devteam", *args], cwd=cwd, env=full, capture_output=True)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


def agent(path, name, tools, model):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: A seat.\ntools: {tools}\nmodel: {model}\n---\n\nBody.\n",
                    encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    """A small adopter project: config, one clean charter, matching agent files, one track page, source."""
    root = tmp_path / "proj"
    (root / "docs" / "charters").mkdir(parents=True)
    (root / "devteam.toml").write_text(UNIVERSE_TOML, encoding="utf-8")
    (root / "docs" / "charters" / "T1.md").write_text("# T1\n\n" + CLEAN, encoding="utf-8")
    agent(root / ".claude" / "agents" / "dev-lead.md", "dev-lead", "Read, Grep, Edit", "opus")
    agent(root / ".claude" / "agents" / "dev-builder.md", "dev-builder", "Read, Bash", "sonnet")
    (root / "docs" / "tracks").mkdir(parents=True)
    shutil.copy(KIT_ROOT / "templates" / "track.html", root / "docs" / "tracks" / "one.html")
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "a.py").write_text("import app.b\n", encoding="utf-8")
    (root / "src" / "app" / "b.py").write_text("", encoding="utf-8")
    (root / "delta.json").write_text(json.dumps(
        {"base": "1a2b3c4", "branch": "5d6e7f8", "files": [["modified", "src/app/a.py"]]}), encoding="utf-8")
    return root


# --- check -----------------------------------------------------------------------------------------

def test_check_passes_a_clean_charter_and_fails_an_absent_read(project):
    code, out, _ = run(["check", "docs/charters/T1.md"], project)
    assert code == 0 and "design reads in place (consult_domain, consult_data)" in out
    (project / "bad.md").write_text(ABSENT_READ, encoding="utf-8")
    code, out, _ = run(["check", "bad.md"], project)
    assert code == 1 and "consult_domain: ABSENT" in out


def test_check_holds_the_reviews_below_the_code_and_names_an_absent_one(project):
    (project / "devteam.toml").write_text(minimal_toml(head='reviews = ["conformance", "code_review"]'),
                                          encoding="utf-8")
    reviewed = CLEAN + "| S6 | `dev-builder` | Build it. | implementation | declared |\n" \
                       "| S7 | `dev-lead` | The review. | conformance, code_review | declared |\n"
    (project / "ok.md").write_text(reviewed, encoding="utf-8")
    code, out, _ = run(["check", "ok.md"], project)
    assert code == 0 and "reviews in place (conformance, code_review)" in out
    (project / "bad.md").write_text(reviewed.replace("conformance, code_review", "conformance"), encoding="utf-8")
    code, out, _ = run(["check", "bad.md"], project)
    assert code == 1 and "code_review: ABSENT" in out
    code, out, _ = run(["check-all"], project)   # the project's own T1 has no review rows
    assert code == 1 and "T1.md: conformance: ABSENT" in out and "T1.md: code_review: ABSENT" in out


def test_check_reports_a_storyline_error_as_exit_1(project):
    (project / "bad.md").write_text(HEADER + "\n| S1 | dev-lead | x | qa | declared |\n", encoding="utf-8")
    code, out, err = run(["check", "bad.md"], project)
    assert code == 1 and "no owner" in out and "Traceback" not in err


def test_check_on_a_missing_charter_is_exit_2(project):
    code, _, err = run(["check", "nope.md"], project)
    assert code == 2 and "nope.md" in err


# --- roster ---------------------------------------------------------------------------------------

def test_roster_passes_a_matching_team_and_reports_a_drifted_seat(project):
    assert run(["roster"], project)[0] == 0
    agent(project / ".claude" / "agents" / "dev-builder.md", "dev-builder", "Read, Bash, Write", "sonnet")
    code, out, _ = run(["roster"], project)
    assert code == 1 and "dev-builder: tools differ" in out and "extra Write" in out


def test_roster_takes_an_agents_folder_argument(project, tmp_path):
    other = tmp_path / "other"
    agent(other / "dev-lead.md", "dev-lead", "Read", "opus")
    code, out, _ = run(["roster", str(other)], project)
    assert code == 1 and "dev-lead: tools differ" in out


# --- map ------------------------------------------------------------------------------------------

def _in_process(project):
    cfg = load_config(project / "devteam.toml")
    delta = read_delta_file(project / "delta.json")
    return render_map(config=cfg, task="T1", phase="S4", charter_path="docs/charters/T1.md",
                      storyline=parse_storyline((project / "docs/charters/T1.md").read_text(encoding="utf-8"), cfg),
                      delta=delta, graph=tree_dep_graph(cfg.root, "src", delta.branch, cfg.map.universe),
                      source_prefix="src")


MAP_ARGS = ["map", "--task", "T1", "--phase", "S4", "--charter", "docs/charters/T1.md", "--delta-file", "delta.json"]


def test_map_writes_exactly_what_render_map_renders(project):
    code, out, err = run(MAP_ARGS, project)
    assert code == 0, err
    receipt = project / "docs" / "dev-maps" / "T1-s4.md"
    assert "docs/dev-maps/T1-s4.md" in out
    assert receipt.read_bytes() == _in_process(project).encode("utf-8")


def test_map_to_stdout_touches_no_file(project):
    code, out, _ = run(MAP_ARGS + ["--stdout"], project)
    assert code == 0 and out.replace("\r\n", "\n") == _in_process(project)
    assert not (project / "docs" / "dev-maps").exists()


def test_map_takes_notes_and_an_out_path(project):
    code, _, err = run(MAP_ARGS + ["--note", "First.", "--note", "Second.", "--out", "elsewhere/x.md"], project)
    assert code == 0, err
    assert (project / "elsewhere" / "x.md").read_text(encoding="utf-8").endswith("- First.\n- Second.\n")


def test_map_refuses_a_charter_that_does_not_parse_and_writes_no_receipt(project):
    (project / "docs" / "charters" / "T1.md").write_text("# no storyline yet\n", encoding="utf-8")
    code, out, _ = run(MAP_ARGS, project)
    assert code == 1 and "no storyline block" in out
    assert not (project / "docs" / "dev-maps").exists()


def test_the_same_receipt_from_two_cwds(project):
    assert run(MAP_ARGS + ["--out", "one.md"], project)[0] == 0
    from_parent = ["map", "--task", "T1", "--phase", "S4", "--charter", "proj/docs/charters/T1.md",
                   "--delta-file", "proj/delta.json", "--out", "proj/two.md", "--config", "proj/devteam.toml"]
    code, _, err = run(from_parent, project.parent)
    assert code == 0, err
    assert (project / "one.md").read_bytes() == (project / "two.md").read_bytes()


def test_map_in_git_mode_reads_the_commits(project):
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "one")
    (project / "src" / "app" / "b.py").write_text("import app.a\n", encoding="utf-8")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "two")
    code, out, err = run(["map", "--task", "T1", "--phase", "pr", "--charter", "docs/charters/T1.md",
                          "--base", "HEAD~1", "--stdout"], project)
    assert code == 0, err
    head = git(project, "rev-parse", "HEAD").strip()[:12]
    assert f"## Modules (`{head}`)" in out and "app.b --> app.a" in out and "| modified | `src/app/b.py` |" in out


def test_a_bad_git_ref_is_exit_2(project):
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "one")
    code, _, err = run(["map", "--task", "T1", "--phase", "pr", "--charter", "docs/charters/T1.md",
                        "--base", "no-such-ref"], project)
    assert code == 2 and "no-such-ref" in err and "Traceback" not in err


def test_map_needs_exactly_one_source_of_the_delta(project):
    code, _, err = run(["map", "--task", "T1", "--phase", "pr", "--charter", "docs/charters/T1.md"], project)
    assert code == 2 and "--base" in err


# --- track check ----------------------------------------------------------------------------------

def test_track_check_passes_a_clean_page_and_reports_a_bad_one(project):
    code, out, _ = run(["track", "check", "docs/tracks/one.html"], project)
    assert code == 0 and "clean" in out
    page = project / "docs" / "tracks" / "one.html"
    page.write_text(page.read_text(encoding="utf-8").replace('"status": "merged"', '"status": "done"', 1),
                    encoding="utf-8")
    code, out, _ = run(["track", "check", "docs/tracks/one.html"], project)
    assert code == 1 and "status 'done'" in out


# --- check-all ------------------------------------------------------------------------------------

def test_check_all_counts_each_area_and_passes_a_clean_project(project):
    code, out, err = run(["check-all"], project)
    assert code == 0, out + err
    assert "charters: 1 checked, 0 problems" in out
    assert "roster: 2 seats, 2 agent files, 0 problems" in out
    assert "tracks: 1 page, 0 problems" in out


def test_check_all_fails_on_a_problem_in_any_area(project):
    (project / "docs" / "charters" / "T2.md").write_text(ABSENT_READ, encoding="utf-8")
    page = project / "docs" / "tracks" / "two.html"
    page.write_text((project / "docs" / "tracks" / "one.html").read_text(encoding="utf-8").replace(
        "Critical path", "Critical route", 1), encoding="utf-8")
    code, out, _ = run(["check-all"], project)
    assert code == 1
    assert "docs/charters/T2.md: consult_domain: ABSENT" in out
    assert "charters: 2 checked, 1 problem" in out
    assert "two.html: page code differs" in out


def test_check_all_fails_when_the_charters_or_agents_folder_is_missing_and_says_where_it_looked(tmp_path):
    # A mistyped [paths] entry must not turn the checks off while CI stays green.
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "devteam.toml").write_text(minimal_toml(), encoding="utf-8")
    code, out, _ = run(["check-all", "--config", "tools/devteam.toml"], tmp_path)
    assert code == 1
    assert "charters: folder tools/docs/charters not found" in out
    assert "roster: folder tools/.claude/agents not found" in out


def test_a_missing_tracks_folder_is_a_note_not_a_failure(project):
    shutil.rmtree(project / "docs" / "tracks")
    code, out, _ = run(["check-all"], project)
    assert code == 0 and "tracks: folder docs/tracks not found, 0 checked" in out


def test_files_that_are_not_utf8_are_exit_2_with_one_line_and_no_traceback(project):
    (project / "bad.md").write_bytes(("# T9 café\n\n" + CLEAN).encode("cp1252"))
    code, _, err = run(["check", "bad.md"], project)
    assert code == 2 and "UTF-8" in err and "Traceback" not in err and len(err.strip().splitlines()) == 1
    (project / "devteam.toml").write_bytes(UNIVERSE_TOML.replace("Leads the design.", "Café.").encode("cp1252"))
    code, _, err = run(["check-all"], project)
    assert code == 2 and "UTF-8" in err and "Traceback" not in err


def test_git_not_on_path_is_exit_2_and_says_so(project, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    code, _, err = run(["map", "--task", "T1", "--phase", "pr", "--charter", "docs/charters/T1.md",
                        "--base", "HEAD"], project, env={"PATH": str(empty)})
    assert code == 2 and "git" in err and "Traceback" not in err


def test_map_names_a_charter_outside_the_config_folder_by_its_repo_path(project):
    # A monorepo layout: devteam.toml in tools/, the charters and the code at the repository root.
    (project / "tools").mkdir()
    (project / "tools" / "devteam.toml").write_text(minimal_toml(
        tail='[paths]\ncharters = "../docs/charters"\n\n[map]\nsource_root = "../src"\nuniverse = ["app.a", "app.b"]'),
        encoding="utf-8")
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "one")
    (project / "src" / "app" / "b.py").write_text("import app.a\n", encoding="utf-8")
    git(project, "commit", "-q", "-am", "two")
    code, out, err = run(["map", "--task", "T1", "--phase", "pr", "--charter", "docs/charters/T1.md", "--base", "HEAD~1",
                          "--config", "tools/devteam.toml", "--stdout"], project)
    assert code == 0, err
    assert "**Charter:** `docs/charters/T1.md`" in out and "app.b --> app.a" in out


# --- failures that are not findings ------------------------------------------------------------------

def test_a_broken_config_is_exit_2_with_one_line_and_no_traceback(tmp_path):
    (tmp_path / "devteam.toml").write_text("[seats.dev-lead\n", encoding="utf-8")
    code, out, err = run(["check-all"], tmp_path)
    assert code == 2 and "not valid TOML" in err and "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


def test_a_missing_config_is_exit_2_and_says_how_to_point_at_one(tmp_path):
    code, _, err = run(["check-all"], tmp_path)
    assert code == 2 and "--config" in err


def test_non_ascii_problems_print_on_a_cp1252_console(project):
    (project / "bad.md").write_text(HEADER + "\n| S1 | `dev-ω` | Café → x | qa | declared |\n",
                                    encoding="utf-8")
    code, out, err = run(["check", "bad.md"], project, env={"PYTHONIOENCODING": "cp1252"})
    assert code == 1 and "Traceback" not in err and "unknown owner" in out


# --- the parser and the adopter workflow --------------------------------------------------------------

def test_the_parser_knows_the_five_commands():
    parser = build_parser()
    for args in (["check", "c.md"], ["roster"], ["track", "check", "p.html"], ["check-all"],
                 ["map", "--task", "T", "--phase", "p", "--charter", "c.md", "--base", "HEAD~1"]):
        assert parser.parse_args(args).command == args[0]


def test_the_adopter_workflow_runs_check_all_and_names_no_repository():
    text = (KIT_ROOT / "templates" / "devteam-checks.yml").read_text(encoding="utf-8")
    assert "python -m devteam check-all" in text
    assert "github.com" not in text and "git+" not in text

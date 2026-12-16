"""The dev map receipt: deterministic, structure-only, and honest about what it did not measure."""

import json
import re

import pytest

from conftest import THIRTEEN, git, make_config
from devteam import devmap
from devteam.devmap import (CHANGE_WORDS, NIL, PANELS, VERDICTS, Delta, DevMapError, charter_label,
                            delta_status, git_delta, read_delta_file, receipt_path, render_changes,
                            render_loop, render_map, write_receipt)
from devteam.storyline import parse_storyline

HEADER = "| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|---|"
ROWS = [
    "| S1 | `dev-lead` + `dev-builder` | Charter handshake. | charter_handshake | declared |",
    "| S2 | `dev-lead` | The domain read. | consult_domain | declared |",
    "| S3 | `dev-lead` | The data read. | consult_data | skipped: no data is touched |",
    "| S4 | `dev-lead` | Render the live map. | live_map | declared |",
    "| S5 | `owner` | The owner reads the map. | owner_sanity_check | declared |",
    "| S6 | `dev-builder` | Build it. | implementation | declared |",
    "| S7 | `dev-builder` | Build the rest. | implementation | declared |",
]
CHARTER = "# T1 charter\n\n" + HEADER + "\n" + "\n".join(ROWS) + "\n"


@pytest.fixture
def cfg(tmp_path):
    return make_config(tmp_path)


@pytest.fixture
def storyline(cfg):
    return parse_storyline(CHARTER, cfg)


DELTA = Delta(base="1a2b3c4", branch="5d6e7f8",
              files=(("modified", "src/app/a.py"), ("added", "src/app/b.py"), ("deleted", "docs/old.md")))
EMPTY = Delta(base="1a2b3c4", branch="1a2b3c4", files=())


def receipt(cfg, storyline, delta=DELTA, notes=()):
    return render_map(config=cfg, task="T1", phase="s4", charter_path="docs/charters/T1.md",
                      storyline=storyline, delta=delta, graph=None, source_prefix="src", notes=notes)


def loop_rows(text):
    return [line for line in text.splitlines() if line.startswith("| `")]


# --- the loop panel -------------------------------------------------------------------------------

def test_the_loop_panel_renders_one_row_per_step_even_when_the_charter_forgot_one(cfg, storyline):
    rows = loop_rows(render_loop(storyline, cfg))
    assert [row.split("|")[1].strip().strip("`") for row in rows] == list(THIRTEEN)


def test_the_loop_panel_keeps_skipped_apart_from_absent_and_renders_the_reason(cfg, storyline):
    rows = {row.split("|")[1].strip().strip("`"): [c.strip() for c in row.split("|")[1:-1]]
            for row in loop_rows(render_loop(storyline, cfg))}
    assert rows["consult_data"][2:] == ["SKIPPED", "S3", "no data is touched"]
    assert rows["qa"][2:] == ["ABSENT", NIL, NIL]
    assert rows["implementation"][2:] == ["declared", "S6, S7", NIL]


def test_the_loop_panel_names_each_steps_owners_from_the_config(cfg, storyline):
    rows = {row.split("|")[1].strip().strip("`"): row for row in loop_rows(render_loop(storyline, cfg))}
    assert "| `dev-lead`, `dev-builder` |" in rows["charter_handshake"]
    assert "| `owner` |" in rows["owner_sanity_check"]


# --- the changes panel ---------------------------------------------------------------------------

def test_base_equals_branch_renders_a_stated_empty_delta_and_no_table():
    text = render_changes(EMPTY)
    assert "NONE (0 files)" in text and "| Change | Path |" not in text


def test_the_changes_panel_lists_every_path_uncurated():
    text = render_changes(DELTA)
    assert "PRESENT (3 files)" in text
    assert [line for line in text.splitlines() if line.startswith("| ") and "`" in line] == [
        "| modified | `src/app/a.py` |", "| added | `src/app/b.py` |", "| deleted | `docs/old.md` |"]


@pytest.mark.parametrize("files, status", [
    ((), "NONE (0 files)"),
    ((("added", "a.py"),), "PRESENT (1 file)"),
    ((("added", "a.py"), ("added", "b.py")), "PRESENT (2 files)"),
])
def test_delta_status_is_a_word_never_a_bare_number(files, status):
    assert delta_status(Delta("a", "b", files)) == status


# --- the receipt ----------------------------------------------------------------------------------

def test_independent_runs_give_byte_identical_receipts(cfg, storyline):
    assert receipt(cfg, storyline) == receipt(cfg, storyline)


def test_the_receipt_carries_no_timestamp_shaped_text(cfg, storyline):
    assert re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}", receipt(cfg, storyline)) is None


def test_owner_ack_is_null_on_the_first_line_after_the_title(cfg, storyline):
    lines = receipt(cfg, storyline).splitlines()
    assert lines[0] == "# Dev map \u2014 T1 \u00b7 s4"
    assert [line for line in lines[1:] if line.strip()][0] == "owner_ack: null"


def test_a_regeneration_destroys_an_appended_ack_and_reproduces_the_original_bytes(cfg, storyline, tmp_path):
    out = tmp_path / "T1-s4.md"
    write_receipt(out, receipt(cfg, storyline))
    original = out.read_bytes()
    out.write_bytes(original + b"\nowner_ack: read and approved\n")
    write_receipt(out, receipt(cfg, storyline))
    assert out.read_bytes() == original


def test_a_receipt_path_cannot_shadow_another_by_case(cfg):
    assert receipt_path(cfg, "T6", "PR") == receipt_path(cfg, "T6", "pr")
    assert receipt_path(cfg, "T6", "pr") == cfg.resolve("docs/dev-maps") / "T6-pr.md"


def test_panels_constant_matches_the_rendered_headings(cfg, storyline):
    headings = [line[3:] for line in receipt(cfg, storyline).splitlines() if line.startswith("## ")]
    assert len(headings) == len(PANELS)
    assert [h for h, panel in zip(headings, PANELS) if not h.startswith(panel.title)] == []


def test_notes_render_in_their_own_section(cfg, storyline):
    text = receipt(cfg, storyline, notes=("First note.", "Second note."))
    assert text.endswith("## Notes\n\n- First note.\n- Second note.\n")


def test_the_receipt_names_the_charter_and_both_refs(cfg, storyline):
    assert "**Charter:** `docs/charters/T1.md` \u00b7 **Base:** `1a2b3c4` \u00b7 **Branch:** `5d6e7f8`" in receipt(
        cfg, storyline)


def _statuses(text):
    return re.findall(r"\b(?:" + "|".join(VERDICTS) + r") \([^)]*\)", text)


def test_every_declared_verdict_word_is_reachable_from_producer_shaped_input(cfg, storyline):
    rendered = receipt(cfg, storyline) + receipt(cfg, storyline, delta=EMPTY)
    assert {word for word in VERDICTS if re.search(rf"\b{word} \(", rendered)} == set(VERDICTS)


def test_every_status_string_carries_exactly_one_verdict_word(cfg, storyline):
    for status in _statuses(receipt(cfg, storyline)):
        assert sum(status.count(word) for word in VERDICTS) == 1, status


def test_the_receipt_is_lf_even_from_a_crlf_charter(cfg, tmp_path):
    crlf = parse_storyline(CHARTER.replace("\n", "\r\n"), cfg)
    out = tmp_path / "x.md"
    write_receipt(out, receipt(cfg, crlf))
    assert b"\r" not in out.read_bytes()


def test_the_charter_label_is_posix_and_relative_to_the_config(cfg):
    path = cfg.root / "docs" / "charters" / "T1.md"
    assert charter_label(path, cfg) == "docs/charters/T1.md"


def test_a_charter_outside_the_config_folder_is_refused_so_no_local_path_reaches_a_receipt(cfg, tmp_path):
    with pytest.raises(DevMapError, match="outside"):
        charter_label(tmp_path.parent / "elsewhere.md", cfg)


# --- collecting a delta --------------------------------------------------------------------------

def test_git_delta_resolves_short_shas_and_spells_changes(git_repo):
    for name in ("a.txt", "b.txt", "c.txt"):
        (git_repo / name).write_text(f"{name} has its own distinct content\n" * 5, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "one")
    (git_repo / "a.txt").write_text("changed\n", encoding="utf-8")
    (git_repo / "b.txt").unlink()
    git(git_repo, "mv", "c.txt", "d.txt")
    (git_repo / "e.txt").write_text("new\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "two")

    delta = git_delta("HEAD~1", "HEAD", git_repo)
    assert delta.base == git(git_repo, "rev-parse", "HEAD~1").strip()[:12]
    assert delta.branch == git(git_repo, "rev-parse", "HEAD").strip()[:12]
    assert delta.files == (("modified", "a.txt"), ("deleted", "b.txt"), ("renamed", "c.txt -> d.txt"),
                           ("added", "e.txt"))


def test_git_delta_on_a_bad_ref_is_a_dev_map_error(git_repo):
    (git_repo / "a.txt").write_text("a\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "one")
    with pytest.raises(DevMapError, match="no-such-ref"):
        git_delta("no-such-ref", "HEAD", git_repo)


def test_a_delta_file_reads_back_sorted_by_path(tmp_path):
    path = tmp_path / "delta.json"
    path.write_text(json.dumps({"base": "1a2b3c4", "branch": "5d6e7f8",
                                "files": [["modified", "z.py"], ["added", "a.py"]]}), encoding="utf-8")
    assert read_delta_file(path) == Delta("1a2b3c4", "5d6e7f8", (("added", "a.py"), ("modified", "z.py")))


@pytest.mark.parametrize("payload, needle", [
    ({"base": "a", "branch": "b", "files": [["changed", "x.py"]]}, "changed"),
    ({"base": "a", "files": []}, "branch"),
    ({"base": "a", "branch": "b", "files": [["added"]]}, "files"),
    ({"base": "a", "branch": "b", "files": [["added", "C:\\x.py"]]}, "relative"),
    ([], "object"),
])
def test_a_malformed_delta_file_is_a_dev_map_error(tmp_path, payload, needle):
    path = tmp_path / "delta.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(DevMapError, match=needle):
        read_delta_file(path)


def test_change_words_are_the_six_git_spells_out():
    assert CHANGE_WORDS == ("added", "copied", "deleted", "modified", "renamed", "typechange")


def test_the_module_states_its_panels():
    assert [p.key for p in devmap.PANELS] == ["loop", "changes", "modules", "project"]


def test_git_delta_names_refs_by_twelve_characters_whatever_core_abbrev_says(git_repo):
    (git_repo / "a.txt").write_text("a\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "one")
    (git_repo / "a.txt").write_text("b\n", encoding="utf-8")
    git(git_repo, "commit", "-q", "-am", "two")
    full = git(git_repo, "rev-parse", "HEAD").strip()
    default = git_delta("HEAD~1", "HEAD", git_repo)
    git(git_repo, "config", "core.abbrev", "20")
    assert git_delta("HEAD~1", "HEAD", git_repo) == default
    assert default.branch == full[:12]


def test_git_missing_from_path_is_a_dev_map_error(git_repo, monkeypatch, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(DevMapError, match="git"):
        git_delta("HEAD~1", "HEAD", git_repo)


def test_a_delta_file_that_is_not_utf8_is_a_dev_map_error(tmp_path):
    path = tmp_path / "delta.json"
    path.write_bytes('{"base": "a", "branch": "b", "files": [["added", "caf\u00e9.py"]]}'.encode("cp1252"))
    with pytest.raises(DevMapError, match="UTF-8"):
        read_delta_file(path)

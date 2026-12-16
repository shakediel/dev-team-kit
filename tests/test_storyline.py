"""The storyline grammar: what a charter declares, and the three states the loop reads off it."""

import pytest

from conftest import THIRTEEN, make_config, minimal_toml
from devteam.storyline import (ABSENT, DECLARED, NO_LOOP_STEP, SKIPPED, STATES, StorylineError,
                               parse_storyline)

HEADER = "| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|---|"


def row(label, owner, what, binding, state="declared"):
    return f"| {label} | {owner} | {what} | {binding} | {state} |"


def table(*rows, header=HEADER):
    return header + "\n" + "\n".join(rows) + "\n"


CONTROL = (
    row("S1", "`dev-lead` + `dev-builder`", "Charter handshake.", "charter_handshake"),
    row("S2", "`dev-lead`", "Render the live map.", "live_map"),
    row("S3", "`owner`", "The owner reads the map.", "owner_sanity_check"),
    row("S4", "`dev-lead`", "The gate.", "gate"),
)


@pytest.fixture
def cfg(tmp_path):
    return make_config(tmp_path)


def parse(text, cfg):
    return parse_storyline(text, cfg)


# --- vocabulary --------------------------------------------------------------------------------

def test_the_state_vocabulary_is_closed_and_the_three_words_are_distinct():
    assert STATES == (DECLARED, SKIPPED, ABSENT)
    assert len(set(STATES)) == 3
    assert (DECLARED, SKIPPED, ABSENT) == ("declared", "SKIPPED", "ABSENT")
    assert NO_LOOP_STEP == "none"


# --- owners --------------------------------------------------------------------------------------

def test_owners_are_the_backticked_spans_and_prose_around_them_is_ignored(cfg):
    s = parse(table(row("S1", "`dev-lead` + `dev-builder` (consult, no code)", "x", "qa")), cfg)
    assert s.rows[0].owners == ("dev-lead", "dev-builder")


def test_a_row_with_no_backticked_owner_is_an_error(cfg):
    with pytest.raises(StorylineError, match="no owner"):
        parse(table(row("S1", "dev-lead", "x", "qa")), cfg)


def test_an_unknown_owner_is_named_with_the_configured_ones(cfg):
    with pytest.raises(StorylineError) as err:
        parse(table(row("S1", "`dev-ghost`", "x", "qa")), cfg)
    assert "dev-ghost" in str(err.value) and "dev-lead" in str(err.value)


def test_the_literal_owner_is_a_known_owner(cfg):
    assert parse(table(*CONTROL), cfg).rows[2].owners == ("owner",)


# --- row-level defects ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_row, needle", [
    (row("S7", "`dev-lead`", "x", "qa", "done"), "unreadable state"),
    (row("S7", "`dev-lead`", "", "qa"), "no description"),
    (row("S7", "`dev-lead`", "x", "qa, qaa"), "unknown loop step"),
    (row("S7", "`dev-lead`", "x", "qa, qa", "skipped: x"), "'qa' twice"),
    (row("S7", "`dev-lead`", "x", "qa, qa"), "'qa' twice"),
    (row("S7", "`dev-lead`", "x", "qa", "skipped:"), "no reason"),
])
def test_every_row_level_defect_names_its_row_and_the_thing_that_is_wrong(cfg, bad_row, needle):
    with pytest.raises(StorylineError) as err:
        parse(table(*CONTROL, bad_row), cfg)
    message = str(err.value)
    assert "S7" in message and needle in message, message


def test_a_row_with_the_wrong_cell_count_is_an_error_that_echoes_the_row(cfg):
    with pytest.raises(StorylineError) as err:
        parse(table(*CONTROL, "| S5 | `dev-lead` | x | qa |"), cfg)
    assert "4 cells, expected 5" in str(err.value) and "S5" in str(err.value)


def test_a_row_can_declare_that_it_maps_to_no_loop_step(cfg):
    s = parse(table(*CONTROL, row("S5", "`dev-lead`", "A side task.", "none")), cfg)
    assert s.rows[-1].loop_steps == ()


def test_none_cannot_be_combined_with_a_step(cfg):
    with pytest.raises(StorylineError, match="cannot be combined"):
        parse(table(row("S1", "`dev-lead`", "x", "none, qa")), cfg)


def test_an_empty_loop_step_cell_is_an_error_that_names_none(cfg):
    with pytest.raises(StorylineError, match="'none'"):
        parse(table(row("S1", "`dev-lead`", "x", "")), cfg)


def test_duplicate_row_labels_are_an_error(cfg):
    with pytest.raises(StorylineError, match="duplicate step label"):
        parse(table(*CONTROL, row("S2", "`dev-lead`", "again", "qa")), cfg)


def test_an_empty_label_is_an_error(cfg):
    with pytest.raises(StorylineError, match="no step label"):
        parse(table(row("", "`dev-lead`", "x", "qa")), cfg)


# --- the header and the block -------------------------------------------------------------------

def test_column_order_does_not_change_the_parse(cfg):
    header = "| Loop-step state | What | Step | Loop step | Owner |\n|---|---|---|---|---|"
    rows = ["| declared | Charter handshake. | S1 | charter_handshake | `dev-lead` + `dev-builder` |",
            "| declared | Render the live map. | S2 | live_map | `dev-lead` |",
            "| declared | The owner reads the map. | S3 | owner_sanity_check | `owner` |",
            "| declared | The gate. | S4 | gate | `dev-lead` |"]
    assert parse(table(*rows, header=header), cfg) == parse(table(*CONTROL), cfg)


def test_header_case_does_not_matter(cfg):
    header = "| STEP | owner | What | LOOP STEP | Loop-Step State |\n|---|---|---|---|---|"
    assert parse(table(*CONTROL, header=header), cfg).states == parse(table(*CONTROL), cfg).states


def test_a_document_with_no_storyline_table_is_an_error(cfg):
    with pytest.raises(StorylineError, match="no storyline block"):
        parse("# A charter\n\nNo table here.\n", cfg)


def test_two_storyline_tables_in_one_document_is_an_error(cfg):
    with pytest.raises(StorylineError, match="2 storyline blocks"):
        parse(table(*CONTROL) + "\n" + table(*CONTROL), cfg)


@pytest.mark.parametrize("header", [
    "| Step | Owner | What | Loop step |\n|---|---|---|---|",
    "| Step | Owner | What | Loop step | Loop-step status |\n|---|---|---|---|---|",
    "| Step | Owner | What | Loop step | Loop-step state | Step |\n|---|---|---|---|---|---|",
    "| Step | Owner | What | Loop step | Loop step |\n|---|---|---|---|---|",
])
def test_a_header_that_is_close_but_not_the_storyline_header_is_not_parsed_as_one(cfg, header):
    with pytest.raises(StorylineError, match="no storyline block"):
        parse(header + "\n" + "| a | b | c | d | e |\n", cfg)


def test_a_header_with_no_separator_is_an_error(cfg):
    with pytest.raises(StorylineError, match="separator"):
        parse(HEADER.splitlines()[0] + "\n" + CONTROL[0] + "\n", cfg)


def test_a_header_with_no_rows_is_an_error(cfg):
    with pytest.raises(StorylineError, match="no rows"):
        parse(HEADER + "\n\nProse after the header.\n", cfg)


MALFORMED = [
    "",
    "|",
    "||",
    HEADER,
    HEADER + "\n|",
    HEADER + "\n| | | | | |",
    HEADER + "\n| S1 | `` | x | qa | declared |",
    HEADER + "\n| S1 | `dev-lead` | x | , | declared |",
    HEADER + "\n| S1 | `dev-lead` | x | qa | skipped:   |",
    HEADER + "\n| S1 | `dev-lead` | x | qa | declared | extra |",
    HEADER + "\n| S1 | `dev-lead` | x | qa | declared |\n\n| S2 | `dev-lead` | x | gate | declared |",
    "| Step | Owner | What | Loop step | Loop-step state |\n|---|---|---|---|",
    "| Step | Owner | What | Loop step | Loop-step state |\n| not | a | separator | row | here |",
    "é— | é |\n" + HEADER + "\n| S1 | `é` | x | qa | declared |",
]


@pytest.mark.parametrize("text", MALFORMED)
def test_no_malformed_document_escapes_as_anything_but_a_storyline_error(cfg, text):
    with pytest.raises(StorylineError):
        parse(text, cfg)


# --- contiguity -----------------------------------------------------------------------------------

def test_the_contiguous_four_row_control_parses_and_declares_every_step_it_names(cfg):
    s = parse(table(*CONTROL), cfg)
    named = {"charter_handshake", "live_map", "owner_sanity_check", "gate"}
    assert {k for k, v in s.states.items() if v == DECLARED} == named
    assert {k for k, v in s.states.items() if v == ABSENT} == set(THIRTEEN) - named


@pytest.mark.parametrize("break_line", ["", "Some prose in the middle."])
def test_an_interrupted_storyline_table_is_refused_and_the_message_locates_the_break(cfg, break_line):
    text = "\n".join([HEADER, CONTROL[0], CONTROL[1], break_line, CONTROL[2], CONTROL[3]]) + "\n"
    with pytest.raises(StorylineError) as err:
        parse(text, cfg)
    message = str(err.value)
    assert "line 5" in message and "contiguous" in message, message


def test_an_orphan_run_is_refused_on_any_row_of_the_header_width_not_just_its_first(cfg):
    # The first orphaned row carries a literal pipe and splits to six cells; the second is five wide.
    six = "| S3 | `owner` | reads a | b | owner_sanity_check | declared |"
    text = "\n".join([HEADER, CONTROL[0], CONTROL[1], "", six, CONTROL[3]]) + "\n"
    with pytest.raises(StorylineError, match="contiguous"):
        parse(text, cfg)


def test_a_well_formed_table_after_the_storyline_leaves_the_document_parseable(cfg):
    later = "\n## Order challenge\n\n| Risk | Answer | Owner |\n|---|---|---|\n| a | b | c |\n"
    s = parse(table(*CONTROL) + later, cfg)
    assert len(s.rows) == 4


def test_the_table_may_sit_inside_a_longer_document(cfg):
    text = "# T9 charter\n\n## Storyline\n\n" + table(*CONTROL) + "\n## Consults\n\nNone yet.\n"
    assert [r.step for r in parse(text, cfg).rows] == ["S1", "S2", "S3", "S4"]


# --- the three states ----------------------------------------------------------------------------

def test_states_is_keyed_by_exactly_the_configured_step_ids_in_config_order(cfg):
    assert list(parse(table(*CONTROL), cfg).states) == list(cfg.step_ids)


@pytest.mark.parametrize("step", THIRTEEN)
def test_every_step_id_is_reachable_in_all_three_states(cfg, step):
    base = [r for r in CONTROL if f"| {step} |" not in r]
    owner = "`owner`" if step == "owner_sanity_check" else "`dev-lead`"
    declared = parse(table(*base, row("X1", owner, "x", step)), cfg)
    skipped = parse(table(*base, row("X1", owner, "x", step, "skipped: not needed here")), cfg)
    absent = parse(table(*base), cfg)
    assert (declared.states[step], skipped.states[step], absent.states[step]) == (DECLARED, SKIPPED, ABSENT)


def test_many_rows_may_declare_the_same_step(cfg):
    s = parse(table(*CONTROL, row("S5", "`dev-builder`", "a", "implementation"),
                    row("S6", "`dev-builder`", "b", "implementation")), cfg)
    assert s.states["implementation"] == DECLARED
    assert [r.step for r in s.rows if "implementation" in r.loop_steps] == ["S5", "S6"]


def test_one_row_may_declare_several_steps(cfg):
    s = parse(table(row("S1", "`dev-lead`", "x", "conformance, live_map")), cfg)
    assert s.rows[0].loop_steps == ("conformance", "live_map")
    assert s.states["conformance"] == s.states["live_map"] == DECLARED


def test_a_step_both_declared_and_skipped_is_an_error_naming_both_rows(cfg):
    with pytest.raises(StorylineError) as err:
        parse(table(row("S1", "`dev-lead`", "x", "qa"), row("S2", "`dev-lead`", "y", "qa", "skipped: no tests")), cfg)
    assert "qa" in str(err.value) and "S1" in str(err.value) and "S2" in str(err.value)


def test_two_rows_skipping_one_step_with_two_reasons_is_an_error(cfg):
    with pytest.raises(StorylineError, match="2 reasons"):
        parse(table(row("S1", "`dev-lead`", "x", "qa", "skipped: a"),
                    row("S2", "`dev-lead`", "y", "qa", "skipped: b")), cfg)


@pytest.mark.parametrize("state", [
    "Declared", "*declared*", "declared.", "`declared`", "skipped:", "skipped:   ", "skip: no tests",
    "skipped - no tests", "SKIPPED: no tests", "Skipped: no tests", "absent", "ABSENT",
])
def test_the_near_miss_forms_a_human_actually_writes_are_rejected(cfg, state):
    with pytest.raises(StorylineError):
        parse(table(row("S1", "`dev-lead`", "x", "qa", state)), cfg)


def test_reasons_carries_only_skipped_steps(cfg):
    s = parse(table(*CONTROL, row("S5", "`dev-lead`", "x", "dev_blog", "skipped: a docs-only change")), cfg)
    assert s.reasons == {"dev_blog": "a docs-only change"}
    assert s.rows[-1].reason == "a docs-only change" and s.rows[0].reason == ""


def test_a_row_owner_that_differs_from_its_steps_template_owner_is_not_an_error(cfg):
    s = parse(table(row("S1", "`dev-builder`", "The builder runs the gate this time.", "gate")), cfg)
    assert s.states["gate"] == DECLARED


def test_step_order_is_not_enforced(cfg):
    s = parse(table(CONTROL[3], CONTROL[2], CONTROL[1], CONTROL[0]), cfg)
    assert [r.step for r in s.rows] == ["S4", "S3", "S2", "S1"]


# --- the config is the vocabulary -----------------------------------------------------------------

def test_unknown_ids_and_owners_are_named_against_the_config(tmp_path):
    renamed = tuple("consult_sleep" if s == "consult_domain" else s for s in THIRTEEN)
    split = make_config(tmp_path, minimal_toml(head='design_reads = ["consult_sleep", "consult_data"]',
                                               steps=renamed))
    with pytest.raises(StorylineError) as err:
        parse(table(row("S1", "`dev-lead`", "x", "consult_domain")), split)
    assert "consult_domain" in str(err.value) and "consult_sleep" in str(err.value)
    assert parse(table(row("S1", "`dev-lead`", "x", "consult_sleep")), split).states["consult_sleep"] == DECLARED


# --- text in the wild -----------------------------------------------------------------------------

def test_a_crlf_charter_parses_exactly_as_its_lf_twin(cfg):
    lf = "# Charter\n\n" + table(*CONTROL) + "\n## Consults\n"
    assert parse(lf.replace("\n", "\r\n"), cfg) == parse(lf, cfg)


def test_non_ascii_cells_survive(cfg):
    s = parse(table(row("S1", "`dev-lead`", "Café — the ménu", "qa", "skipped: déjà fait")), cfg)
    assert s.rows[0].what == "Café — the ménu" and s.reasons == {"qa": "déjà fait"}

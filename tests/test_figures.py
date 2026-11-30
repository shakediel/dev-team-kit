"""The README figures, held to the data they draw: each committed SVG is exactly what the generator draws
now, from the template loop, the example's dev-map receipts and its track page."""

import importlib.util

import pytest

from conftest import KIT_ROOT
from devteam.config import load_config

FIGURES = KIT_ROOT / "docs" / "figures"


def _draw():
    spec = importlib.util.spec_from_file_location("_kit_figures_draw", FIGURES / "draw.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_committed_figure_is_what_the_generator_draws_now():
    drawn = _draw().render_all(KIT_ROOT)
    on_disk = {p.name: p.read_text(encoding="utf-8") for p in FIGURES.glob("*.svg")}
    assert sorted(on_disk) == sorted(drawn), "run: python docs/figures/draw.py"
    assert [name for name in drawn if on_disk[name] != drawn[name]] == [], "run: python docs/figures/draw.py"
    for name, svg in drawn.items():   # self-contained: no code, no embedded page, no fetched resource
        assert [bad for bad in ("<script", "<foreignObject", "<image", "https:") if bad in svg] == [], name
        assert svg.count("http:") == svg.count("http://www.w3.org/2000/svg"), name


def test_every_figure_comes_in_both_themes():
    names = {p.name for p in FIGURES.glob("*.svg")}
    assert names, "no figures"
    assert sorted(n for n in names if n.replace("-light.", "-dark.") not in names
                  and n.replace("-dark.", "-light.") not in names) == []


def test_the_loop_figure_draws_every_step_of_the_template_loop():
    drawn = {step for row in _draw().LOOP_ROWS for _lane, _label, step in row}
    assert drawn == {s.id for s in load_config(KIT_ROOT / "templates" / "devteam.toml").steps}


def test_the_dev_map_figure_marks_the_one_edge_the_fix_removed():
    before, after = _draw().receipt_edges(KIT_ROOT)
    assert {e[:2] for e in before - after} == {("briefing.api.endpoint", "briefing.forecast._model")}
    assert after - before == set()

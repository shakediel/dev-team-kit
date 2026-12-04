"""Shared fixtures: the kit root, a minimal valid devteam.toml, and a throwaway git repo."""

import subprocess
from pathlib import Path

import pytest

KIT_ROOT = Path(__file__).resolve().parent.parent

#: The template loop, in order. Written out here, not read from the template, so a test can hold the
#: template to it: the check and the thing checked need separate sources.
THIRTEEN = (
    "charter_handshake", "live_map", "owner_sanity_check", "implementation", "consult_domain",
    "consult_data", "qa", "conformance", "code_review", "pr_review", "squash_merge", "gate", "dev_blog",
)

_OWNERS = {
    "charter_handshake": ["dev-lead", "dev-builder"],
    "owner_sanity_check": ["owner"],
    "implementation": ["dev-builder"],
    "pr_review": ["dev-builder"],
}


def minimal_toml(head: str = "", tail: str = "", steps=THIRTEEN) -> str:
    """A valid devteam.toml with two seats and the thirteen steps. `head` goes above the first table
    (where top-level keys must sit in TOML), `tail` after the last."""
    parts = [head, "",
             "[seats.dev-lead]", 'model = "opus"', 'tools = ["Read", "Grep", "Edit"]', 'why = "Leads the design."', "",
             "[seats.dev-builder]", 'model = "sonnet"', 'tools = ["Read", "Bash"]', 'why = "Builds it."', ""]
    for step in steps:
        owners = ", ".join(f'"{o}"' for o in _OWNERS.get(step, ["dev-lead"]))
        parts += ["[[steps]]", f'id = "{step}"', f"owners = [{owners}]", f'what = "The {step} step."', ""]
    parts.append(tail)
    return "\n".join(parts) + "\n"


def make_config(tmp_path: Path, text: str | None = None, name: str = "devteam.toml"):
    from devteam.config import load_config

    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / name
    path.write_text(minimal_toml() if text is None else text, encoding="utf-8")
    return load_config(path)


def git(repo: Path, *args: str) -> str:
    """git in `repo` with a fixed identity, so no test depends on the machine's global config."""
    run = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr
    return run.stdout


@pytest.fixture
def git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    return repo

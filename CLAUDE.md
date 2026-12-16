# dev-team-kit

This repository is the kit, not a project that runs the team. Its `agents/` folder is the master copy of the
seven seats; nothing here loads them.

- **To install the team into another repository, or to change a team:** follow [SETUP.md](SETUP.md).
- **To change the kit itself:** tests first. Run `python -m pytest -q` (set `DEVTEAM_REQUIRE_NODE=1` so the
  track map's view tests fail instead of skipping without node). After changing the example, redraw the
  figures with `python docs/figures/draw.py`.

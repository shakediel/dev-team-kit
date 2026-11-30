"""The example's own dev-map panel: imports of another package's private module.

`devteam.toml` names it as `[map].panel = "devmap_panels:private_imports"`. A project panel takes a
`PanelContext` (the config, the storyline, the delta and the module graph) and returns markdown. This one
reads the graph the modules panel already measured, so it adds a rule without a second measurement.
"""

from devteam.devmap import NONE, PRESENT, UNMEASURED, verdict


def _package(module: str) -> str:
    return module.rsplit(".", 1)[0]


def private_imports(ctx) -> str:
    """Every edge into a module whose name starts with `_`, from a module in a different package."""
    if ctx.graph is None:
        return "**Private imports across packages:** " + verdict(UNMEASURED, "no module universe declared")
    hits = [e for e in ctx.graph.edges
            if e.target.rsplit(".", 1)[-1].startswith("_") and _package(e.source) != _package(e.target)]
    noun = "private import" + ("" if len(hits) == 1 else "s")
    lines = ["**Private imports across packages:** "
             + verdict(PRESENT if hits else NONE, f"{len(hits)} {noun} across packages"), ""]
    lines += [f"- `{e.source}` imports `{e.target}`" for e in hits]
    if hits:
        lines.append("")
    lines.append("A module whose name starts with `_` is private to its package. Importing one from another "
                 "package couples the importer to an internal its owner may change without notice; the "
                 "package's public module is the way in.")
    return "\n".join(lines)

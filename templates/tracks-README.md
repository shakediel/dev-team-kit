# Track maps

Every large effort keeps a track map from the day it is picked up: an epic, or any run of three or more
issues built toward one outcome. Its progress is updated through the map, new issues are added to it, and
the gaps found on the way are captured on it. Copy this file to your tracks folder (`docs/tracks/` by
default) as `README.md`, with the kit's `templates/track.html` beside it as `template.html`, and list each
page in the table at the end.

## What a track holds

One HTML page per effort, for example `docs/tracks/<slug>.html`. The page shows:
- a summary strip (builds merged, in progress, fixes still open, gaps open), computed from the data;
- the dependency map, with the critical path and the milestones;
- the steps in build order, each item in plain words;
- the gaps found on the way, and where each is now carried;
- the owner's decisions along the way;
- the checks that run after landing;
- what is off the path;
- a dated progress log.

**Everything on the page is drawn from one JSON block, `<script type="application/json" id="track">`.**
An update is a data edit, never a hand-placed drawing. The page's code is shared and stays unchanged. If
the block does not parse, the page shows one error line instead of the track.

**One page code on every track.** Every page carries the same code: everything except its `<title>` and
its data block. A new page is a copy of an existing one (the first, of `template.html`), so it starts
with the current code. A change to the code is made on one page and copied to every page;
`python -m devteam check-all` holds them identical.

## Reading the map

The map is interactive, so a dense dependency map can be followed one box at a time.
- **Select a box:** click it, or tab to it and press Enter. The box, everything it needs and everything it
  unblocks light up, and the rest dims. Its direct links, one hop away, are drawn in blue.
- **The panel below the map** names the box, its status and its issues (linked when the data names an
  `issue_url`). It lists the direct needs and unblocks first, and folds the rest of the chain under
  "N more". Click any entry to move there.
- **Direct links only** lights the selected box, its one-hop neighbours and the edges that touch them. Use
  it on a map where every box's full chain is the whole map.
- **Critical path** lights every box flagged `critical`, both ends of every `critical` edge, and the
  critical edges. A path often runs through a merged box or a milestone that carries no flag of its own.
- **Ready next** lights the open items, not milestones, whose direct needs are all merged or reached, and
  lists them.
- **Show** filters by status. Click a status to dim it. Milestones are never filtered out.
- **The filters combine.** A box stays lit only when it passes every one that is on, and the selected box
  always stays lit.
- **Find** takes an issue number (`42`, `#42`) or a label, and selects that box.
- **Zoom** (`-`, `Fit`, `+`) keeps the view's centre. When zoomed in, drag the map to pan.
- **Escape** or a click on the map's background clears the selection; the toggles stay as they are.
  **Clear** resets everything.
- **A link can carry the selected box:** selecting a box writes a plain `#<id>` to the address, so a copied
  link opens on that box. The long form `#node=<id>&direct&crit&ready&hide=merged,gap&zoom=1.5` carries the
  toggles too.

**What lights up is decided by one pure function,** `view(state)` in the page's script, between
`// graph:begin` and `// graph:end`. The rest of the script only applies its answer. The kit's tests run
that block in `node` on each page's data and on a small synthetic block, for each toggle alone and for the
selection combined with each filter, and compare the result with the same rules computed in Python from
the edges alone. A mutation test breaks one rule at a time and checks that the test notices.

## The data

| Field | What it holds |
|---|---|
| `title`, `eyebrow`, `as_of`, `intro` | The header. `as_of` is the date of the latest update. |
| `map_intro`, `map_caption`, `steps_intro`, `steps_note`, `decisions_intro` | Text around the map and the steps. |
| `issue_url` | Optional. The base an issue key is appended to, for example `https://github.com/<owner>/<repo>/issues/`. Without it, issue keys show as plain text. Must be https. |
| `columns` | The map's column headers, left to right. |
| `zone` | Optional. A shaded column: `col`, `rows` and a two-line `caption`. |
| `nodes` | One per issue, build, milestone, or a gap not yet on an issue. See below. |
| `edges` | `from` and `to` (node ids), with optional `critical`, `label`, `bus_label`, and `"style": "owner"` for a dashed hand-back to the owner. |
| `steps` | `id`, `title`, `sub`, optional `note`, `done`, and a `milestone` with `title`, `text`, `list` and `after`. |
| `gaps` | `id`, `title`, `status` (`open`, `captured` or `closed`), `where`, `found`, `text` and `resolution`. |
| `decisions`, `checks` | `at` and `text`. |
| `offpath` | Lines of text. |
| `log` | `date` and `text`, one entry per update. The page shows them newest first. |
| `sources` | One line naming what the data was read from. |

**A node:**
- `id`, `label` (for example `T4 #42`), `name` (two to four words for the map box), `issue`, or `issues`
  when one node carries several issues built as one task.
- `kind`: `build`, `fix`, `design` or `milestone`.
- `status`: `open`, `in_progress`, `merged`, `gap` (not on any issue yet) or, for a milestone, `reached`.
- `merged` (its date), `critical`, `step` (a step id), and `col` and `row` on the map.
- `headline`, `desc` and `tags` (`{"t": text, "k": "crit" | "owner" | ""}`).
- `"map": false` keeps a node off the map and lists it only in its step.

Text fields take two marks only, `` `code` `` and `**bold**`. No two map nodes may share a `col` and `row`.
An edge runs from a prerequisite to the item that needs it, and the map's walk reads every edge that way,
the dashed owner hand-backs included.

`python -m devteam track check <page>` holds a page's block to this shape:
- the block parses, and its required fields are present;
- node ids are unique, and every edge names two nodes;
- every node's `step`, `kind` and `status` are known;
- no two map nodes share a cell, and every `col` has a column;
- no map edge passes behind a box it does not connect, under the page's own routing;
- `as_of` is the newest `log` date;
- an `issue_url`, when given, is https.

## Who updates it, and when

Scrum owns each effort's track map end to end: its data block, its dependencies (nodes, edges, the
critical path and the owner hand-backs) and its currency. It updates the block:
- **at every card move** of an issue on the track: In progress, merged, closed;
- **when a new issue is filed** under the effort: it gets a node, its edges and its step;
- **when a gap is found,** by any seat or by the gap check below;
- **after every completed loop step** on a tracked issue;
- **after an owner decision or action** on the effort.

When a decision moves scope between issues, the same update changes the edges and both issues' nodes.
Each update also appends a `log` entry and sets `as_of`, then runs `python -m devteam track check`.

**At every update, scrum re-runs the gap check.** It asks four questions:
1. Does an issue's own text imply a "needs" edge that its node omits?
2. Is there an owner decision that no issue carries?
3. Did a merged build hand on an owed item that no open issue holds?
4. Is an issue under the effort missing from the map?

Each finding becomes a `gaps` entry, `open` until an issue carries it.

## Tracks

| Effort | Page |
|---|---|
| (your first effort) | (its page) |

# dev-team-kit

[![tests](https://github.com/shakediel/dev-team-kit/actions/workflows/tests.yml/badge.svg)](https://github.com/shakediel/dev-team-kit/actions/workflows/tests.yml)

A copy-in kit for running an AI dev team in Claude Code: seven seats with separate jobs, a loop that makes
every handoff explicit, and small checks that hold the loop to what it says.

One agent that writes both the code and its tests agrees with itself, so a green suite and a clean review
can be wrong in the same direction. The kit gives the design, the build, the tests, the review and the
field knowledge to separate contexts, and every step leaves a record the next seat starts from. Why each
rule exists: [METHODOLOGY.md](METHODOLOGY.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/loop-dark.svg">
  <img alt="The dev loop: thirteen steps, each in its seat's lane, from the charter handshake to the dev blog. The code is reviewed by two personas, the architect and the code reviewer, and the owner reads the dev map twice: before code and before merge." src="docs/figures/loop-light.svg">
</picture>

## The team

| Seat | Owns | Never |
|---|---|---|
| `dev-architect` | the design and its structure, the task breakdown, conformance, the dev map, the dev blog | implements |
| `dev-scrum` | the gate, the charter handshake, scope, the board, the track maps | softens a done item |
| `dev-domain-expert` | whether the code implements the right concept in your field | runs code |
| `dev-data` | aggregation, missing data, and whether a test or study is valid | gives a verdict without the control |
| `dev-implementer` | production code, against a design it did not author | writes or edits tests |
| `dev-qa` | the whole test system, including deleting a test | changes a test to make code pass |
| `dev-code-reviewer` | the code itself: clean code, modularity, separation of concerns, design patterns, reusability | edits code or tests |

Scrum runs on `sonnet`, since a checker should follow instructions literally; the rest run on `opus`. Each
seat is spawned fresh for one step and works from the record, never from history pasted into its brief.
The exception is the architect, which holds a design from its first draft to the owner's sign-off.

## The loop

Each task has a **charter** ([template](templates/charter.md)): a description, a definition of done whose
every item is checkable, the design, and a **storyline** with one row per step. Each row binds a step of
the loop declared in `devteam.toml`, so every step reads one of three states:

| State | Means |
|---|---|
| `declared` | a row ran it, even when the answer was "nothing here" |
| `SKIPPED` | a row skipped it, with a reason a reader can check |
| `ABSENT` | no row mentions it: a decision nobody made |

### The review: two personas

Every change is reviewed twice, on the same commit, by two seats, neither of which reads the other's verdict
before writing its own:

| Persona | Judges | Against |
|---|---|---|
| `dev-architect`, conformance | the design: the module boundaries, the dependency direction, the reuse planned, the pattern named | the charter's design and its `### Structure` |
| `dev-code-reviewer` | the code: clean code, modularity, separation of concerns, design patterns, reusability | the diff, the code around it, and the project's own patterns |

Each verdict is APPROVE or CHANGES_REQUESTED, with every finding at a file and line, and lands in the
charter's review records. A blocking finding is fixed or disputed to the architect, which rules on it,
with the owner as the last word if the reviewer contests the ruling; either way a fresh code reviewer then
gives a new verdict. A fix is reviewed again by fresh spawns. The template config lists both steps in `reviews`, and `check`
refuses a storyline that leaves either ABSENT or does not bind it below the last `implementation` row,
so a fix after a review is reviewed again by both. Scrum
merges only when both approve the code at the head, and the gate checks it again.

### The dev map

The architect renders the **dev map** twice, before code and at pull-request time, against the same base:

```bash
python -m devteam map --task T1 --phase s5 --charter docs/charters/T1.md --base main
python -m devteam map --task T1 --phase pr --charter docs/charters/T1.md --base main
```

Each receipt shows the loop as run, the changed files and the module import graph. The second is where the
owner sees the imports the code actually made:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/dev-map-dark.svg">
  <img alt="The worked example's module graph at PR time. The endpoint imported the forecast's private model, across packages; the owner caught it on the map before merge, and the fix removed that one edge." src="docs/figures/dev-map-light.svg">
</picture>

*From the worked example: every test passed, and the map showed the endpoint reaching into another
package's private model. The fix removed that one edge.*

## Code quality

Five principles the code is held to, each by more than one seat:

| Principle | Designed in | Written to | Reviewed by |
|---|---|---|---|
| Clean code | not a design question | the implementer | the code reviewer |
| Modularity | the design's structure: the modules, what each owns, the dependency direction | the implementer | the architect, against the structure and the modules panel; the code reviewer, within it |
| Separation of concerns | the design's structure: one concern per module | the implementer | both personas |
| Design patterns | the design names the codebase's own pattern, never a speculative one | the implementer | both personas |
| Reusability | the design names the code to extend | the implementer, reuse before write | both personas |

"The code is clean" is not a definition-of-done item, since nobody can check it. "Both reviewers approve
the merged code" is: the template charter carries it as item 4, and scrum's gate holds it.

## Quick start

**With Claude Code:** clone this kit next to your repository, open your repository in Claude Code, and say
*"Set up the dev team from ../dev-team-kit, following its SETUP.md."* [SETUP.md](SETUP.md) is written for
the session: it asks what the repository cannot tell it, installs the seats, and runs the checks. It also
covers changing the team later.

**By hand:**

1. Copy [agents/](agents/) into `.claude/agents/`. Claude Code loads subagents only from there (or
   `~/.claude/agents/`), and reads them when a session starts.
2. Copy [templates/devteam.toml](templates/devteam.toml) to the repository root; set `[paths]`, `[tracker]`
   and, for Python, the modules to watch in `[map].universe`.
3. Copy [dev-loop-log.md](templates/dev-loop-log.md) and [dev-blog.md](templates/dev-blog.md) to their
   `[paths]`, and [tracks-README.md](templates/tracks-README.md) into the tracks folder as `README.md`.
4. Fill in `## Your field` in `dev-domain-expert.md`, and the constraints in `dev-implementer.md`.
5. Paste [templates/CLAUDE.md](templates/CLAUDE.md) into your `CLAUDE.md`.
6. Copy [devteam/](devteam/) into your repo, or install it:
   `pip install git+https://github.com/shakediel/dev-team-kit`.
7. Copy [templates/devteam-checks.yml](templates/devteam-checks.yml) to `.github/workflows/`, start your
   first charter from [templates/charter.md](templates/charter.md), and check it:

```bash
python -m devteam check docs/charters/T1.md
python -m devteam check-all
```

`check-all` checks every charter, the roster and every track page, and fails on a folder it cannot find.

## Extending the team

Split a seat when one context is not enough: an implementer per platform (`dev-implementer-backend`,
`dev-implementer-mobile`), or a domain expert per field (`dev-domain-clinical`, `dev-domain-legal`). A split
is a copied prompt with its scope or field filled in, plus `devteam.toml` edits: one `[seats.<name>]` entry
each, the new seats as owners of the steps they share, and, for experts, one consult step per field listed
in `design_reads`. No code changes. [SETUP.md](SETUP.md) has the steps; the worked example runs exactly
this team ([example/devteam.toml](example/devteam.toml)).

- **A model or a tool:** change the seat's frontmatter and its `[seats.<name>]` entry together; the roster
  check refuses a seat whose two halves differ. List tools no seat may hold in `forbidden_tools`.
- **Other languages:** everything but the dev map's modules panel is language-agnostic. Leave
  `[map].universe` empty (the panel then reads `UNMEASURED`) and write a project panel, named in
  `[map].panel`, that reads your own import graph; [example/devmap_panels.py](example/devmap_panels.py)
  shows the shape.

## What is enforced, and what is not

| Rule | How it holds |
|---|---|
| The storyline's grammar: owners, step ids, the three states, a contiguous table | `check`, in CI |
| Every design read is bound above the first map row | `check`, in CI |
| Both reviews are bound below the last implementation row | `check`, in CI |
| Each seat's tools and model match the roster; no forbidden tool; `name:` matches the file | `roster`, in CI |
| Track pages draw correctly and carry one shared page code | `track check`, `check-all`, in CI |
| The loop as run, the changed files, what imports what | the dev map; the owner reads it |
| A skip's reason can be checked; a declared read has its answer on the record | scrum, at the handshake and the gate |
| Both review verdicts approve the merged code, and every blocking finding is closed | scrum, at the merge and the gate |
| The two personas review blind to each other | prompt-level: each reads the charter at a commit before either verdict, and the second to record its verdict appends below the first's |
| One spawn per step, checkpoints, consults only, scrum alone on the board | prompt-level; the record shows a breach |
| The implementer never writes tests; the code reviewer never edits code; each seat's edit scope | prompt-level; the pull request diff shows a breach |

Frontmatter grants a tool but cannot scope it, and nothing in a repository can see which seat wrote a line,
so none of the prompt-level rules is an adversarial boundary.

## Reading the track map

Every large effort keeps a track map: one HTML page drawn from its JSON data block, with the dependency
map, the steps, the gaps found on the way, the owner's decisions and a dated log. Select a box to light
what it needs and what it unblocks. Scrum keeps it current, and `python -m devteam track check` holds its
data. How to read one: [templates/tracks-README.md](templates/tracks-README.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/track-map-dark.svg">
  <img alt="The track map of the worked example: seven tasks and a milestone, with the critical path drawn bold." src="docs/figures/track-map-light.svg">
</picture>

*The worked example's map ([open the page](example/tracks/morning-briefing.html)): the critical path in
bold, and the two gaps found on the way. G1 became its own task, T7.*

## The worked example

A fictional health app's morning briefing, run by an extended team: two implementers, three design reads
(sleep, legal, data) and the two-persona review. Each catch is told in loop order, with which seat caught
it, why one agent alone tends to miss it, and the file to open. It is illustrative, but its dev maps are real output of the tool.
Start at [example/README.md](example/README.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/catches-dark.svg">
  <img alt="Where the worked example's twelve catches landed in the loop: seven before any code was written, five after." src="docs/figures/catches-light.svg">
</picture>

## What's in the kit

```
agents/        the seven seats; copy into .claude/agents/
templates/     devteam.toml, the CLAUDE.md block, charter, track page, CI workflow, loop log, dev blog
devteam/       the checks and the dev map (Python 3.11+, standard library only)
example/       the worked example: an extended team, six charters, two dev maps, a track page
docs/figures/  these figures, drawn by draw.py from the example's data
SETUP.md       installing or changing the team, written for a Claude Code session
```

## Requirements and tests

Python 3.11 or later, standard library only. The tests need pytest, and node for the track map's view
tests (they skip without node, and fail instead with `DEVTEAM_REQUIRE_NODE=1`, as CI sets):

```bash
python -m pip install pytest
python -m pytest -q
```

After changing the example, redraw the figures with `python docs/figures/draw.py`; a test fails until you do.

## License

MIT. See [LICENSE](LICENSE).

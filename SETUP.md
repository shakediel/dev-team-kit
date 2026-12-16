# Setting up the team: instructions for a Claude Code session

This page is written for a Claude Code session that has been asked to install the dev team into a
repository, or to change the team in one that already has it. "The kit" below means this repository,
cloned somewhere the session can read (for example `../dev-team-kit`). Work in the target repository;
read from the kit.

## What Claude Code loads, and when

- **Subagents load only from `.claude/agents/`** in the repository (or `~/.claude/agents/` for one user, or
  a plugin). The kit's [agents/](agents/) folder is the master copy: nothing in it is live until copied.
- **A seat registers under its frontmatter `name:`,** not its file name. Keep them equal; the roster check
  refuses a seat whose `name:` differs.
- **Quote the `description:` value.** An unquoted `": "` inside it breaks the YAML, and the seat silently
  fails to register.
- **Agent files are read when a session starts.** A seat copied or edited mid-session may not be spawnable,
  or may run the old prompt, until a new session starts. Say so to the owner rather than assume.

## Install the team

Ask the owner only what the repository cannot tell you, one question at a time:

1. **The field or fields** the code must be right about (sleep science, building codes, radio protocols...). One
   domain-expert seat per field that needs its own judgement.
2. **The platforms** the code spans, if they want one implementer per platform (backend, web, mobile).
   One implementer is the default.
3. **The tracker**, if any: a GitHub Project's IDs, or none.
4. **The record locations**, if the defaults in the template do not suit: charters, dev maps, tracks,
   the loop log, the dev blog.

Then:

1. Copy the kit's [devteam/](devteam/) package into the repository root (Python 3.11+, standard library
   only): the steps below run it.
2. Copy every file in the kit's `agents/` to `.claude/agents/`. Split seats now if the answers to questions
   1 or 2 call for it (see *Change the team* below).
3. Copy the kit's [templates/devteam.toml](templates/devteam.toml) to the repository root. Fill `[paths]`,
   `[tracker]`, and for Python code `[map].universe` (the modules to watch, read from the source tree).
   Leave the universe empty for other languages: the map then says `UNMEASURED`. With a universe, append
   the block `python -m devteam imports` prints, its `[map.may_import]` header included: the rules start
   from today's imports, so `check-all` passes. An import the owner says the structure should not have
   stays in the table, logged in the architecture file as a known breach, until a task removes it.
4. Copy the records to their `[paths]` locations: [templates/dev-loop-log.md](templates/dev-loop-log.md),
   [templates/dev-blog.md](templates/dev-blog.md),
   [templates/architecture.md](templates/architecture.md), and, in the tracks folder,
   [templates/tracks-README.md](templates/tracks-README.md) as `README.md` and
   [templates/track.html](templates/track.html) as `template.html`, the page each track map starts from.
   Draft the architecture file from the repository: the modules and what each owns, the rules and the
   reason for each, the patterns you find. Mark it a draft for the architect's first design and the owner
   to confirm; `check-all` fails while it is missing. With rules in `[map.may_import]`, draw its module map
   with `python -m devteam architecture`; `check-all` fails until it matches them. Leave the data flow to
   the architect's first design.
5. Fill the `## Your field` section of each domain-expert seat and the constraints section of each
   implementer, from the owner's answers and the repository. Read the repository's own linters,
   formatters and conventions, and name them in the constraints, so the implementer writes to them and
   the code reviewer runs them. Never invent a field's rules: write what the
   owner said, and mark anything unconfirmed as a question for the owner.
6. Append [templates/CLAUDE.md](templates/CLAUDE.md) to the repository's `CLAUDE.md` (create it if absent).
   It is the rulebook the coordinating session runs the loop by.
7. Copy [templates/devteam-checks.yml](templates/devteam-checks.yml) to `.github/workflows/`, and create
   the charters folder with its first charter from [templates/charter.md](templates/charter.md). With no
   task yet, keep the folder with an empty `.gitkeep`: git does not keep an empty folder, and `check-all`
   fails on a charters folder it cannot find.
8. Run the checks and fix every problem they name:

```bash
python -m devteam roster
python -m devteam check-all
```

9. Tell the owner what was installed, which sections still need their words, and to start a new session
   before the first seat is spawned. In that session, spawn each seat once with a no-op brief ("run no
   tool; reply with your name and your tools") to confirm it registered with the tools the roster says.

## Change the team

A seat is a prompt file plus an entry in `devteam.toml`. The checks hold these rules, so run them after
every change:

| Rule | Held by |
|---|---|
| file name = frontmatter `name:` = the `[seats.<name>]` key | `roster` |
| the frontmatter `tools:` and `model:` equal the seat's `tools` and `model` | `roster` |
| no seat holds a tool listed in `forbidden_tools` | `roster` |
| every `dev-*` file in the agents folder has a `[seats.*]` entry | `roster` |
| every step's `owners` are seats, or `owner` (the human) | loading the config |
| every `design_reads` entry is a step id, and the loop has a `live_map` step | loading the config |
| each design read is bound above the first map row of a storyline | `check` |
| every `reviews` entry is a step id that neither changes the code nor merges it, and the loop has the `implementation`, `pr_review` and `squash_merge` steps, by those ids | loading the config |
| every merge has both reviews bound between it and the last row above it that changes the code (`implementation` or `pr_review`), or the merge before it if later; a skipped review once, in the last stretch, or in the row that skips the last change to the code when no merge sits between it and the last merge, or in the row that skips the merge; a skipped code row counts where it sits; the last such row has a merge below it; no declared row both changes the code and merges it | `check` |
| every `[map.may_import]` entry is a watched module, quoted, allowing only watched modules and never itself | loading the config |
| every import between watched modules is one `[map.may_import]` allows | `check-all` |
| the architecture file exists at `[paths].architecture` | `check-all` |
| the architecture file's module map matches `[map.may_import]` | `check-all` |

**Split the implementer** (one per platform):
1. Copy `dev-implementer.md` once per platform, renamed (`dev-implementer-backend.md`, ...). Set `name:`,
   and in each, the paths it owns and the paths it must not touch.
2. In `devteam.toml`, replace `[seats.dev-implementer]` with one entry per copy, and list every copy in
   the `owners` of `implementation` and `pr_review`.
3. Delete the original file, or the roster flags it as an unregistered seat.

**Split the domain expert** (one per field):
1. Copy `dev-domain-expert.md` once per field (`dev-domain-legal.md`, ...), with `name:` and its
   `## Your field` section filled for that field.
2. In `devteam.toml`, replace the seat entry as above, and replace the `consult_domain` step with one
   consult step per field (`consult_legal`, ...), each owned by its seat.
3. List every consult step in `design_reads`. The check then requires each one, by name, above the map.

**Add a new kind of seat** (a security reviewer, say): write its prompt in the shape the seven share: the
frontmatter, what it is for, what it must never do, what it may edit, *How you are run* (one spawn per
step, `CHECKPOINT` at about 80 tool calls, `Agent` for consults only) and *What you hand back*. Give it the
fewest tools its job needs. Add its `[seats.*]` entry, and a step if it has one; if it should read every
design, make that step a design read, and if it should review every change, list it in `reviews`.

**Change a model or a tool:** change both the frontmatter and the `[seats.*]` entry, in one commit. The
roster refuses a seat whose two halves differ.

The worked example runs a split team (two implementers, two experts) with the code reviewer:
[example/devteam.toml](example/devteam.toml) and [example/.claude/agents/](example/.claude/agents/).

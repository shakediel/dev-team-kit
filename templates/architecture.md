# Architecture

The repository's structure, kept by `dev-architect`. It is read first at every design and every
conformance pass, and it changes only in the pull request whose design changes the structure. A charter's
`### Structure` says what one change does; this file says what the repository is, so a fresh architect
does not have to re-derive it from the code. The dependency rules themselves are data, in
`[map.may_import]` of `devteam.toml`, which `check-all` holds on every push; this file says why each one
exists.

## Modules

One row per watched module or package: the one concern it owns, and the public surface it offers the
others.

| Module | Owns | Public surface |
|---|---|---|

## Module map

The dependency rules, drawn: every watched module, and an arrow for each import `[map.may_import]` allows.
The modules of one package share a box, and a private module is outlined dashed.
`python -m devteam architecture` draws it between the two markers below, and `check-all` fails when it no
longer matches the rules. Change the rules, never the drawing, and run the command in the same commit. It
stays empty while there are no rules.

<!-- devteam:module-map:start -->
<!-- devteam:module-map:end -->

## Dependency rules

Which module may import which, and what stays private, each with its reason. The rules `check-all` holds are
`[map.may_import]` in `devteam.toml`: a rule written here and not there is a rule nobody checks.
`python -m devteam imports` prints the import graph as it is today, as a starting table. An import the design
does not want stays in the table until a task removes it: list it here as a known breach, with that task.

## Data flow

How data moves through the system, drawn by the architect at the first design: one Mermaid
`flowchart LR`, read left to right from where data comes from, to where it is kept, to what computes on
it, to what goes out. One box per component, not per function, with a box around each stage that holds
several. Each arrow is labelled with what moves, and a dotted arrow (`-.->`) is a flow that runs only
sometimes: behind consent, a flag or a schedule. Under it, one row per arrow. No tool checks this drawing:
the design that changes how data moves changes it, in the design's commit, and the conformance pass holds
the code to it. The kit's `example/architecture.md` shows one.

| Flow | From | To | What moves |
|---|---|---|---|

## Patterns

Where the codebase solves one kind of problem one way (a repository, an adapter, a strategy): the way, and
a file that shows it. New code follows it, and a second way is a design question first.

## Decisions

Newest first: the date, the charter, the decision and why. A decision is never edited away; a later one
supersedes it and says so.

| Date | Charter | Decision | Why |
|---|---|---|---|

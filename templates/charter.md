# <task label>: <one-line title>

The task's charter: the committed record every seat reads. Scrum and the architect write it together at the
charter handshake, and no implementation starts without it. Each pen amends its own column with `Edit`, in a
commit: the description and the definition of done are scrum's, the design and the storyline are the
architect's. `python -m devteam check <charter>` must pass before the live map is rendered.

Issue: <link or number> · Effort: <epic or track page> · Branch: <branch>

## Description

What changes in behaviour, in two to five sentences. Not how it is implemented.

## Definition of done

Every item is checkable: a command to run or an artifact to point at. Never "works correctly".

1. `<command>` passes, and its output shows <what>.
2. <artifact> exists and shows <what>.
3. The dev map at PR time shows <the expected shape>, and the owner has read it.
4. `dev-architect` (conformance) and `dev-code-reviewer` (the code) both APPROVE the production code that
   merged: each persona's last verdict is APPROVE, given after that code last changed, and every earlier
   blocking finding is closed by a fix, a recorded ruling or an approved design change.

## Design

The architect's design, at the level a competent implementer could follow without guessing: the outcome,
the constraints, the seams and the invariants across them, and how success will be checked.

### Structure

What the review reads the code against: the modules and the one concern each owns, the dependency direction
(which may import which, and what stays private), the existing code that is reused or extended, and the
pattern followed where the codebase already has one. It is stated against the repository's architecture file
(`[paths].architecture`): say what this change alters there, and in `[map.may_import]`, if anything; the
architect updates both in the design's commit.

### Pinned interface

The names, signatures and types where two steps meet, so neither side guesses the other's.

## Storyline

One row per step, through merge, card and blog. `Loop step` binds each row to the steps in `devteam.toml`
(comma-separated, or `none`). `Loop-step state` is `declared`, or `skipped: <a reason a reader can check>`.
Every design read sits above the first `live_map` row, and both reviews sit below the last row that changes
the code (`implementation`, or `pr_review`) and above the merge. A skipped `implementation` or `pr_review` row
counts where it sits, so put it where the step would have run, above the reviews. The review runs in rounds: a
round that raises a blocking finding is followed by a fix (a new `implementation` row) and a fresh round (a
new review row), until a round raises none. The architect, whose column this is, adds the fix row with the
next round's review row below it, declared before the round runs, in the same commit: `check-all` reads this
table in CI on the pull request. A deep dive the architect spawns is a lettered row under its round, bound
`none`. Keep the table contiguous: a blank line ends it.

| Step | Owner | What | Loop step | Loop-step state |
|---|---|---|---|---|
| S1 | `dev-scrum` + `dev-architect` | Charter handshake: description, definition of done, storyline, order challenge. The card moves to In progress. | charter_handshake | declared |
| S2 | `dev-domain-expert` (consult, no code) | Reads the design: the concept, its units and conventions. | consult_domain | declared |
| S3 | `dev-data` (consult, no code) | Not asked. | consult_data | skipped: a wording change; no aggregate, no sample and no test of an effect |
| S4 | `dev-architect` | Renders the live map: `python -m devteam map --task <task> --phase s4 --charter <charter> --base <base-ref>`. | live_map | declared |
| S5 | `owner` | Reads the map and says whether the shape is right. | owner_sanity_check | declared |
| S6 | `dev-qa` | Writes the failing tests first, from the definition of done, and shows each one red. | qa | declared |
| S7 | `dev-implementer` | Builds against the design until the tests pass; consults on the code as it lands. | implementation | declared |
| S8 | `dev-implementer` + `dev-architect` | Opens the pull request and works it to green CI; the architect renders the PR-time map: `python -m devteam map --task <task> --phase pr --charter <charter> --base <base-ref>`. | pr_review, live_map | declared |
| S9 | `dev-architect` + `dev-code-reviewer` | The review, round 1, on the pull request's head: two personas, each blind to the other: the architect's conformance to the design and its structure (it may spawn deep dives), and the code reviewer's verdict on the code. A blocking finding is fixed or ruled on, and a fresh round follows, until a round raises none. | conformance, code_review | declared |
| S10 | `owner` | Reads the PR-time map, re-rendered first if the code changed after S8, and says whether the shape is still right. | owner_sanity_check | declared |
| S11 | `dev-scrum` | Squash-merges once CI is green on the head, which carries the last verdicts, and each persona's last verdict approved the production code there, after it last changed. | squash_merge | declared |
| S12 | `dev-scrum` | The gate: the definition of done, item by item, on evidence. Closes the issue, moves the card, appends the loop-log row. | gate | declared |
| S13 | `dev-architect` | The dev blog entry, with every consult decision. | dev_blog | declared |

## Order challenge

Scrum re-reads the storyline against the definition of done and says whether the order should change, and
why. A charter that survives this pass unchanged is more likely un-reviewed than correct.

## Consults

Each seat's `Consults:` block, cited: who was asked, the question, the answer, and where any ruling landed
(the commit).

## Review records

Round by round, each on a named commit. Each persona writes its verdict (APPROVE or CHANGES_REQUESTED) at the
end of its own subsection, and reads only its own subsection when it does, so neither sees the other's verdict
for the round. Every finding at a file and line, blocking first, and how each blocking one closed: the fix
commit the next round saw, a ruling, or an approved design change. The review ends at a round in which neither
persona raised a blocking finding.

### Conformance (`dev-architect`)

- **Round 1, S9, on `<commit>`: <verdict>.** Each divergence from the design and its structure, and each
  deep dive the pass spawned: who, the one concern, the answer.

### Code review (`dev-code-reviewer`)

- **Round 1, S9, on `<commit>`: <verdict>.** Each finding with its principle and its cost, blocking first.

### Rulings

Each disputed finding: the architect's ruling on a code-review finding (upheld, or dismissed with its
reason), or its answer to a disputed conformance finding (kept, or a design change approved); and the
owner's word when either was contested.

## Gate records

Each gate, dated: the verdict, the evidence for each item (the command and the tail of its output), and,
on a NO, what is missing.

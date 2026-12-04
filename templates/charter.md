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
   merged, each verdict in the review records, and every blocking finding is closed by a fix or a recorded
   ruling.

## Design

The architect's design, at the level a competent implementer could follow without guessing: the outcome,
the constraints, the seams and the invariants across them, and how success will be checked.

### Structure

What the review reads the code against: the modules and the one concern each owns, the dependency
direction (which may import which, and what stays private), the existing code that is reused or extended,
and the pattern followed where the codebase already has one.

### Pinned interface

The names, signatures and types where two steps meet, so neither side guesses the other's.

## Storyline

One row per step, through merge, card and blog. `Loop step` binds each row to the steps in `devteam.toml`
(comma-separated, or `none`). `Loop-step state` is `declared`, or `skipped: <a reason a reader can check>`.
Every design read sits above the first `live_map` row, and both reviews sit below the first
`implementation` row. Keep the table contiguous: a blank line ends it.

| Step | Owner | What | Loop step | Loop-step state |
|---|---|---|---|---|
| S1 | `dev-scrum` + `dev-architect` | Charter handshake: description, definition of done, storyline, order challenge. The card moves to In progress. | charter_handshake | declared |
| S2 | `dev-domain-expert` (consult, no code) | Reads the design: the concept, its units and conventions. | consult_domain | declared |
| S3 | `dev-data` (consult, no code) | Not asked. | consult_data | skipped: a wording change; no aggregate, no sample and no test of an effect |
| S4 | `dev-architect` | Renders the live map: `python -m devteam map --task <task> --phase s4 --charter <charter> --base <base-ref>`. | live_map | declared |
| S5 | `owner` | Reads the map and says whether the shape is right. | owner_sanity_check | declared |
| S6 | `dev-qa` | Writes the failing tests first, from the definition of done, and shows each one red. | qa | declared |
| S7 | `dev-implementer` | Builds against the design until the tests pass; consults on the code as it lands. | implementation | declared |
| S8 | `dev-architect` + `dev-code-reviewer` | The review, two personas on the same commit, each blind to the other: the architect's conformance to the design and its structure, and the code reviewer's verdict on the code. A divergence is an approved design change or a fix; a fix is reviewed again, fresh. | conformance, code_review | declared |
| S9 | `dev-implementer` + `dev-architect` | Opens the pull request and works the review to green CI; the architect renders the PR-time map. | pr_review, live_map | declared |
| S10 | `dev-scrum` | Squash-merges once CI is green and both review verdicts approve the code at the head commit. | squash_merge | declared |
| S11 | `dev-scrum` | The gate: the definition of done, item by item, on evidence. Closes the issue, moves the card, appends the loop-log row. | gate | declared |
| S12 | `dev-architect` | The dev blog entry, with every consult decision. | dev_blog | declared |

## Order challenge

Scrum re-reads the storyline against the definition of done and says whether the order should change, and
why. A charter that survives this pass unchanged is more likely un-reviewed than correct.

## Consults

Each seat's `Consults:` block, cited: who was asked, the question, the answer, and where any ruling landed
(the commit).

## Review records

Each review round, dated, on a named commit: the architect's conformance verdict and the code reviewer's
verdict (APPROVE or CHANGES_REQUESTED), each written by its own seat. Every finding at a file and line,
blocking first, and how each blocking one closed: the fix commit the next round saw, or the architect's
ruling.

## Gate records

Each gate, dated: the verdict, the evidence for each item (the command and the tail of its output), and,
on a NO, what is missing.

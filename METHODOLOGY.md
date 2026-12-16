# Methodology: why each rule exists

Each section states a rule and the failure it prevents. The failures are general ones: they come from how
models, tests and reviews behave, not from any one codebase. Sources are listed at the end.

## Independence comes from separate contexts

**The rule:** the seat that designs, the seat that builds, the seat that tests and the seat that reviews
the code are different contexts, and none of them judges its own work.

**Why:** tests written by the author of the code share the author's picture, so they agree with the code
instead of with reality. A change can ship through many green tests and several review rounds with its
defects intact when the tests, the code and the review all reason from that same picture. More tests of the
same kind do not help; a second picture does.

So QA writes its tests from the definition of done, not from the implementer's account of the code; the
architect's conformance pass is a fresh spawn that reads the charter and the diff, not the conversation
that produced the design; the code reviewer reads the diff without having written it or designed it; and
the implementer never writes tests. This is the evaluator-optimizer pattern
of *Building effective agents* [2], with the evaluator kept out of the generator's context.

## Seats are goldfish; the coordinating session is the elephant

**The rule:** each seat is spawned fresh for one storyline step and ends when it is done. The record (the
charter, the commits, the track map) is the memory. The one exception is the architect's design phase. The
names come from Google's Elephant-Goldfish Model [1]: an elephant holds the context and drafts, and a
goldfish reviews with fresh eyes, without the earlier conversation.

**Why:** every turn re-reads the whole context, so a long run costs more on every turn it takes, and token
use is what drives both the cost and the results of multi-agent work [3]. A seat resumed for a new step
carries all of its history into that step: it pays for context the step does not need, and it reasons from
the earlier step's picture instead of the record's. A run that keeps going reaches the context limit, where
the context is compacted: an elephant with no limit forgets anyway, at a higher price.

So a seat **checkpoints at about 80 tool calls** and a fresh seat continues from the record, and the
coordinator **never resumes a finished seat for a new step**. The split is at steps, not actions: every
spawn pays a fixed floor of context, so cutting finer than a step only pays that floor more often.

**The architect's design phase is the exception** because a design is argued out over several rounds (the
consults, the first map, the owner's review), and the reasoning behind it is worth keeping with its author.
It retires at the owner's sign-off, at about 150 tool calls, or at the end of the session, whichever comes
first, and it writes every ruling into the charter as it goes, so a fresh architect can continue.

## The domain expert and data read every design, before the map

**The rule:** every design goes to the domain expert(s) and to data before the live map reaches the owner.
The storyline binds each read above the first map row, and `python -m devteam check` holds it.

**Why:** the defects these seats catch are engineering defects with domain meaning: a ratio over the wrong
denominator, a missing value counted as zero, a forecast scored on data it had already seen. Caught in a
design, they cost one consult. Caught in code, they cost a rebuild, and often they are not caught at all,
because the code that carries them is correct-looking code with passing tests. A read that depends on
someone remembering to ask is skipped exactly when everyone is busy; a rule asks every time.

**Why three states, not two:** a read that happened is `declared`, even when the answer was "nothing here".
`skipped: <reason>` means the seat was not asked, and the reason is on the record. ABSENT means no row
mentioned it. If skipped and absent collapsed into one, a judged skip would normalise a silent omission,
which is the one distinction the loop exists to keep.

## The owner reads a map before code, and again before merge

**The rule:** the architect renders the dev map once the design has settled and before implementation
starts, and again at pull-request time against the same base.

**Why:** the owner's sanity check is cheapest while the shape of the change is still cheap to change, and a
loop that does not name it as a step can run end to end without it. The second rendering exists because
some defects exist only once code does: an import that couples one package to another's internals is
invisible in a design and easy to miss in a diff of a hundred lines, and one look at the module graph
shows it. The
first review round reads that rendering, and the owner reads it last, re-rendered if the review changed
the code, so the owner's acknowledgement signs the code that merges.

**Why the receipt is structure only and deterministic:** two runs over the same inputs give byte-identical
files, so a diff in a committed receipt is a real change. `owner_ack: null` is written on every run and
never read back, so an acknowledgement signs the bytes the owner read; a regeneration destroys it on
purpose, because the bytes changed.

## Every change is reviewed by two personas

**The rule:** once the pull request is open, the code is reviewed by two seats in two contexts, on the same
commit. The architect judges conformance to the design and its structure. The code reviewer judges the code
itself: clean code, modularity, separation of concerns, design patterns and reusability. Neither reads the
other's verdict before writing its own. The review runs in rounds: a blocking finding in either verdict means
a fix and a fresh round, until a round raises none. The storyline binds both reviews between each merge and
the last row above it that changes the code (the build, or the pull request worked to green CI), or the merge
before it if later, which `python -m devteam check` holds; a review skipped once, with its reason, waives it
for every merge. That each review is blind to the other, and that the last round was clean, are prompt-level,
and scrum holds the second at the merge and the gate.

**Why two:** a reviewer reads with a picture, and finds what its picture lets it see. The architect's
picture is the design, so it catches a divergence from it, such as a weight changed to fit a test or an
import across a boundary the design drew. It cannot see past its own design: a module can sit exactly
where the design put it and still be one long function that copies a rule from the module next door. The
code reviewer has no design to defend and reads the code as code. If one reviewer read the other's verdict
first, the two would share a picture again, and two reviews that agree because one read the other are one
review. So each reads in a worktree at the commit under review, where neither verdict of the round exists yet,
writes in its own subsection of the review records and reads only that one, and the two run one after the
other, since both write to the same file: the architect first, since its pass records the round in the
storyline.

**Why rounds, and the whole change every time:** a verdict is about the code at one commit, and a fix is
new code. A fix can close the finding it was written for and break something an earlier round approved,
so a fresh round reads the whole change at the new head, with the earlier findings in hand to check each
one closed, rather than only the lines the fix touched. The review ends at a round in which neither
persona raises a blocking finding, never at a round that merely closed the last round's findings. The
pull request is opened before the review for the same reason: code pushed to turn CI green is a change
like any other, and a review read before it reviewed other code.

**Why the architect may spawn deep dives:** a conformance pass meets questions its own context cannot
settle, such as what a private call actually skips, or whether a value still means what the design read
agreed. Guessing makes the verdict wrong, and stretching one context to answer makes it expensive. So the
architect may spawn a fresh seat on that one concern, the seat whose picture the concern needs, as a
second picture on a point, the same reason the review has two personas. It bends the one-spawn-per-step
rule on purpose and narrowly: a deep dive answers one named concern, never reviews the whole change, never
sees the code reviewer's verdict, and blocks only when the architect makes its answer a finding of its own
verdict.

**Why principles and not taste:** a finding blocks only when it names the principle it breaks and a cost
someone can state, such as the copy that will drift, the module that cannot be tested without a
database, or the private name another package now depends on. Taste never blocks. A review is there to
keep the code's health improving, not to make the code look like the reviewer's own [8]. The five
principles are old ones. Clean code: names and functions that say what they do, because code is read far
more often than it is written [11]. Modularity: decompose by what each module hides, so that a change
stays inside one module [9]. Separation of concerns: keep concerns apart, so each can be reasoned about
alone [10]. Design patterns: solve a recurring problem the way the codebase already solves it, so a reader
recognises the shape [12]. Reusability: reuse what exists before adding a second way of doing the same
thing. The brake on all five is the implementer's own rule: no speculative abstraction. An abstraction is
earned by a second caller, not anticipated.

**Who settles a dispute:** the architect rules on a code-review finding the implementer disputes,
because most disputes are about where code belongs, and the design says. That makes the architect a judge
in a review it also sits on, so a ruling the code reviewer still contests goes to the owner. A disputed
conformance finding is the architect's own, and no one judges their own finding: it is a design question,
which the architect answers by keeping the finding or approving a design change, and the owner settles it
if the implementer still contests. After any ruling, a fresh
code reviewer gives a new verdict that treats a dismissed finding as closed, so a ruling never leaves a
CHANGES_REQUESTED at the gate that nobody can lift.

**Why the verdict and not "is clean":** "the code is clean" is a definition-of-done item nobody can check,
so the gate would wave it through. "Both reviewers approve the production code that merged" is an item
the gate can check, by reading the review records against the merged commit.

## Scrum is the gate, and nothing auto-advances

**The rule:** a task moves forward only when scrum finds the definition of done met, item by item, on
evidence. Every item is checkable: a command to run or an artifact to point at.

**Why:** a pipeline that advances on a completion claim closes issues whose cards never moved, and reports
fixes that an end-to-end run then disproves. "Done" has to be a verdict somebody reached by looking, and an
item nobody can check is an item that gets waved through. The Scrum Guide's Definition of Done [4] makes
the same cut: work that does not meet it is not part of the increment. A NO that names what is missing is
a successful outcome of the gate.

Closing an issue is not finishing it: the board's status is a separate field, and moving the card is the
step most easily missed. Done is three writes: close the issue, move the card, and see the dev blog entry
exists.

## Scope discipline belongs to the seat outside the work

**The rule:** scrum rules each found item into the task or out to its own issue, and says why.

**Why:** a capable loop finds more than it was asked to fix. The architect is invested in its design, the
implementer and QA are inside the work, and a specialist answers the question it was handed; the seat
outside the work is the one that can see its edges. "It was already ruled in scope" is not a reason:
reassess on today's facts. A task that keeps revising its own plan should have been split.

## Decisions are recorded where the work is

**The rule:** every ruling (a consult's answer, an approved design change) lands in the charter at a commit,
with who decided it and why.

**Why:** a fresh seat has only the record. A decision that lives in a conversation is lost to the next
spawn, and so is its reason, which is what a later reader needs to tell whether the decision still holds.
This is an architecture decision record [5] kept per task: the context, the decision, the consequences.

## The repository's structure has one record, and its rules are data

**The rule:** the architect keeps one architecture file: the repository's modules, what each owns, the
dependency rules, the patterns in use and the decisions behind them. It is read first at every design and
every conformance pass, and changes only in the pull request whose design changes the structure. Its
dependency rules are also data, `[map.may_import]` in `devteam.toml`, which `check-all` holds on every push.
It carries two drawings: the module map, which the tool draws from the rules and `check-all` holds to
them, and the data flow, which the architect draws and the conformance pass holds the code to.

**Why:** a charter records one change, so a decision about the structure would otherwise live in the charter
that made it, and a fresh architect three tasks later would find it only by luck, or by re-deriving it from
the code. One file, read first, gives every spawn the same picture of the repository, and its log keeps the
reasons a later reader needs to tell whether a rule still holds. A rule written only in prose is read only
when someone opens it; the same rule as data fails on the push that breaks it, before a reviewer reads the
diff. The rules are the design's, so an implementer who widens one to turn CI green has changed the design,
and the conformance pass treats it as it treats a weight changed to fit a test. They see only imports between
declared modules: what a module does with what it imports, and code the universe does not watch, stay the
reviewers' to read. A drawing the tool makes from the rules cannot drift from them; the data flow shows what
no import graph can, which way the data goes, so the seat that designs it draws it.

## Tests first, and a new test must fail first

**The rule:** tests are written before the code, and a new test is run against the old code before the
fix lands.

**Why:** a test that passes before the fix exists does not test what its author thinks, and it looks
exactly like one that works. The worked example shows the shape (illustrative, like the rest of it): a
forecast test passed on a fixture of seventy identical days, where a version that peeked at the answer
also scored perfectly, so it could never have failed. Watching a test fail is the cheapest check that it
can see the defect it was written for. Red first is Kent Beck's [6].

## The property governs, not the test

**The rule:** never change production code to make a test pass. When a test and the property it encodes
disagree, the test is the defect; if making it pass would change behaviour the task did not name, stop and
report it.

**Why:** the quickest way to turn a test green is to bend the code toward it: resize something until a
measurement fits its tolerance, reword something until a string check passes. Each makes the suite green
and changes behaviour nobody asked to change, and review then has to find it and revert it.

## Test value ordering, and real producers

**The rule:** the next test goes to the highest tier that does not yet exist: a live run or a real
artifact, then end to end through the real producers, then integration, then unit tests for logic.

**Why:** the defects that matter most live at the seams, where two pieces each correct on their own meet
and disagree, and a unit test sees one side of a seam at a time. A suite can cover every line and still
let most of its mutants survive: coverage measures what the tests run, mutation testing [7] measures what
they would notice. Unit tests are cheap and valuable for logic, and the weakest evidence about behaviour.

Three habits follow:
- **A block under test comes from its real producer,** never a hand-written dict. Two producers can emit
  the same field in two formats (an ISO date and a prose period); if every test builds its own dict, no test
  ever puts the two side by side.
- **Never supply a field no producer emits.** A test that passes a field by hand keeps alive a branch that
  real data can never reach.
- **Assert that every outcome is reachable,** not only the refusal. A guard whose pass branch cannot be
  reached looks exactly like a guard that works.

## Structure over tolerances

**The rule:** assert the structure (an element exists, a value is a midpoint) rather than a number inside a
margin.

**Why:** a tolerance is a budget someone can spend by moving the code, which is the move the previous
sections warn about. An exact structural assertion removes the invitation.

## Absent is not zero

**The rule:** a value that was not measured reads as unknown, never as a measured zero. Verdicts in the
receipts are words (`NONE`, `PRESENT`, `UNMEASURED`), never bare numbers.

**Why:** the mistake is easy to make and hard to see: a missing field read with a default of zero, a record
written by older code read by newer code, an empty measurement rendered as a clean result. A bare `0` reads
as "not measured" to half its readers and as "measured, none" to the other half. `NONE (0 files)` and
`UNMEASURED (no module universe)` cannot be confused.

## Saying what is not enforced

**The rule:** the kit's README separates what code enforces from what the prompts ask for.

**Why:** frontmatter grants a tool but cannot scope it, and nothing in a repository can see which seat
wrote a line. Most of the loop's rules are therefore prompt-level, held by the coordinating session's own
dispatch and visible afterwards in the seats' `Consults:` blocks, the board's history and the pull request
diff. A rule described as enforced when it is not invites exactly the trust it cannot carry.

## References

1. Google, *Elephant-Goldfish Model*: an elephant holds the context and drafts, and goldfish reviewers read
   without the earlier conversation. https://github.com/google/elephant-goldfish-model
2. Anthropic, *Building effective agents* (2024): the orchestrator-workers pattern behind the coordinating
   session, and the evaluator-optimizer pattern behind separate QA and conformance.
   https://www.anthropic.com/engineering/building-effective-agents
3. Anthropic, *How we built our multi-agent research system* (2025): token use explains most of the
   variance in results, and subagents work in their own context windows.
   https://www.anthropic.com/engineering/multi-agent-research-system
4. Ken Schwaber and Jeff Sutherland, *The Scrum Guide* (2020): the Definition of Done the gate holds.
   https://scrumguides.org/scrum-guide.html
5. Michael Nygard, *Documenting Architecture Decisions* (2011): a decision recorded with its context and
   consequences. https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions
6. Kent Beck, *Test-Driven Development: By Example* (Addison-Wesley, 2002): red, then green.
7. Goran Petrović and Marko Ivanković, *State of Mutation Testing at Google* (ICSE SEIP, 2018): mutants
   measure whether tests would notice a fault, which coverage cannot.
   https://research.google/pubs/state-of-mutation-testing-at-google/
8. Google, *Engineering Practices: The Standard of Code Review*: approve a change once it improves the
   code's overall health, and mark a point of taste as a nit that does not block.
   https://google.github.io/eng-practices/review/reviewer/standard.html
9. David Parnas, *On the Criteria To Be Used in Decomposing Systems into Modules* (Communications of the
   ACM, 1972): a module hides a decision that is likely to change.
10. Edsger W. Dijkstra, *On the role of scientific thought* (EWD 447, 1974): the separation of concerns.
    https://www.cs.utexas.edu/~EWD/transcriptions/EWD04xx/EWD447.html
11. Robert C. Martin, *Clean Code: A Handbook of Agile Software Craftsmanship* (Prentice Hall, 2008):
    names, small functions, and code written for the reader.
12. The "Gang of Four", *Design Patterns: Elements of Reusable Object-Oriented Software* (Addison-Wesley,
    1994): a named, recurring solution to a recurring problem.

<!-- Paste this block into your project's CLAUDE.md. It is the rules the coordinating session follows when it
     runs the dev team; the seats' own prompts carry the rules for each seat. Edit it to fit your project. -->

## The dev team

Work that changes architecture or behaviour runs through the seven-seat loop declared in `devteam.toml`:
architect, scrum, domain expert, data, implementer, QA and code reviewer. Small, mechanical changes may
skip it; say so in the pull request, with the reason.

- **Seats are goldfish, and the coordinating session is the elephant** (Google's Elephant-Goldfish Model,
  https://github.com/google/elephant-goldfish-model).
  - **One spawn per step.** Spawn each `dev-*` seat fresh for one storyline step, and let it end. Never
    resume a finished seat for a new step; a short clarification of the same step is fine.
  - **The one exception is the architect's design phase.** Keep one architect for an effort's design, from
    the first draft to the owner's sign-off, and send it each round. It retires at the first of: the
    owner's sign-off, about 150 tool calls, or the end of the session, and returns `RETIRE`. After the
    sign-off, every architect step is a fresh spawn.
  - **The brief names the record.** It gives the charter at a commit, the step, the files to read and the
    output wanted. It never pastes history: the charter, the architecture file, the commits and the track
    map are the memory.
  - **Continue a `CHECKPOINT` with a fresh seat.** A seat checkpoints at about 80 tool calls; brief a fresh
    seat of the same kind with the list of what remains.
  - **Consults only.** Seats keep `Agent` for consults alone: one question, asked in the foreground. The
    one exception is the architect's conformance pass, which may spawn deep dives: fresh seats, each on
    one named concern, which may run side by side.
- **The domain expert and data read every design** before the live map goes to the owner. The storyline
  binds each design read (`design_reads` in `devteam.toml`) above the first row that binds `live_map`.
  A read that happened is `declared`, even when the answer is "nothing here"; `skipped: <reason>` means
  the seat was not asked.
- **Every change is reviewed by two personas, in rounds, until a round raises no blocking finding.** The
  review runs once the pull request is open and green, on its head commit. Each round, spawn `dev-architect`
  (conformance to the design) and `dev-code-reviewer` (the code: clean code, modularity, separation of
  concerns, design patterns, reusability) as two fresh seats on the same commit, one after the other and the
  architect first, each reading in a worktree at that commit, and never pass one's verdict to the other. Each
  reviews the whole change, from the base to the head. A seat that commits during the review (a verdict, a
  ruling, a re-rendered map) pushes it to the pull request's branch, so the head scrum merges carries the last
  verdicts. A blocking finding in either verdict means a fix and a fresh round of both; when the code did not
  change (a ruling, an approved design change), only the persona that did not approve reviews again. The
  architect records a fix's storyline row with the next round's review row below it, declared, in the same
  commit, at that round's conformance pass, so `check-all` stays green on the pull request; a round only the
  code reviewer runs, after a ruling, is recorded by the ruling's commit. A blocking code-review finding the
  implementer disputes goes to a fresh architect, which rules; a ruling the code reviewer contests goes to the
  owner. A disputed conformance finding is a design question: the architect keeps it or approves a design
  change, and the owner decides if the implementer still contests it. Scrum merges only after a clean round on
  the code at the head.
- **The live map comes before code, and again at PR time.** `python -m devteam map` renders the receipt;
  the owner reads it before implementation starts, and reads the PR-time map, at the reviewed head, before
  merge.
- **The architect keeps the architecture file** (`[paths].architecture`): the repository's modules,
  dependency rules, patterns and decisions, read first at every design and every conformance pass. It holds
  two drawings: the module map, which `python -m devteam architecture` draws from `[map.may_import]`, and
  the data flow, which the architect draws by hand. It and `[map.may_import]` in `devteam.toml` change only in
  a pull request, by the architect's hand; an import the rules refuse is a design question, never a rule to
  widen.
- **Scrum is the gate and the only seat that touches the board.** Nothing auto-completes: a task moves only
  when scrum finds the definition of done met, on evidence. Closing an issue is not finishing it: close it,
  move the card, and append the loop-log row; the architect's dev blog entry follows the gate.
- **TDD.** Tests first, and a new test must fail against the old code before the fix lands.
- **The property governs, not the test.** Never change production code to make a test pass. If making a
  test pass would change behaviour the task did not name, stop and report it as a plan defect.
- **A green suite is necessary, not sufficient.** Before calling a fix verified, exercise the real path:
  run the real thing, render the real artifact, check one number by hand.
- **Test value ordering.** The next test goes to the highest tier that does not yet exist: a live run or a
  real artifact, then end to end through the real producers, then integration, then unit tests for logic.
- **What is enforced, and what is not.** `python -m devteam check-all` (run in CI by
  `.github/workflows/devteam-checks.yml`) holds the storyline grammar, the design reads, the reviews' place,
  between each merge and the last change to the code or merge above it, the roster's tool grants, the track
  pages, the imports between watched modules against `[map.may_import]`, that the architecture file exists,
  and that its module map matches `[map.may_import]`. Everything else here is prompt-level: the data flow
  drawing, one spawn per step, the checkpoints, consults only (and the architect's deep dives), scrum's board
  monopoly, the two reviewers not reading each other's verdict, the review ending at a clean round, the
  implementer never writing tests, the code reviewer never editing code, the seats' edit scopes. The
  coordinating session's own dispatch is the guard for those, and the seats' `Consults:` blocks and the pull
  request diff show a breach.

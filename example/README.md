# Worked example: the morning briefing

Everything in this folder is illustrative: a fictional health app, a fictional effort, and catches written
for the example. The files are real, though. The charters parse, the roster passes the guard, the current
dev map re-renders byte for byte from `src/`, and `python -m devteam check-all --config example/devteam.toml`
passes in the kit's CI.

## The app and the team

Each morning, once the user wakes, a health app scores last night's sleep (deep and REM separately) and
forecasts the day from the user's own history: when the heart rate tends to run higher than usual, and how
busy the commute will be. That is six tasks across a phone app and a backend, with sleep science,
statistics and health-data law in play, so the kit's seven seats are extended: one implementer per
platform, one domain expert per field.

| Seat | Here for | Prompt |
|---|---|---|
| `dev-architect` | the design, the breakdown, conformance, the dev map | [kit](../agents/dev-architect.md) |
| `dev-scrum` | the gate, the handshake, the track map | [kit](../agents/dev-scrum.md) |
| `dev-data` | missing data, the forecast's holdout and baseline | [kit](../agents/dev-data.md) |
| `dev-qa` | the tests, in a context separate from both implementers | [kit](../agents/dev-qa.md) |
| `dev-code-reviewer` | the code itself, the second persona of every review | [kit](../agents/dev-code-reviewer.md) |
| `dev-implementer-backend` | `src/briefing/`: metrics, history, forecasts, endpoint | [split](.claude/agents/dev-implementer-backend.md) |
| `dev-implementer-mobile` | `mobile/`: the wake-up trigger and the screen | [split](.claude/agents/dev-implementer-mobile.md) |
| `dev-domain-sleep` | stages, awakenings, the score's weights and denominator | [split](.claude/agents/dev-domain-sleep.md) |
| `dev-domain-legal` | consent per purpose, and no medical advice | [split](.claude/agents/dev-domain-legal.md) |

Every design goes to `consult_sleep`, `consult_legal` and `consult_data` before the map reaches the owner
([devteam.toml](devteam.toml)), and `python -m devteam check` refuses a storyline that leaves one out.
Every change is then reviewed once its pull request is open, by two personas, the architect and the code
reviewer, in rounds until neither blocks. Each round is a storyline row, and each verdict lands in that
persona's own subsection of the charter's review records.

## The plan

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/figures/track-map-dark.svg">
  <img alt="The track map of the worked example: seven tasks and a milestone, with the critical path drawn bold." src="../docs/figures/track-map-light.svg">
</picture>

*Drawn from the track page's data ([tracks/morning-briefing.html](tracks/morning-briefing.html); open it
in a browser and click a box). The critical path is bold. G1 and G2 are gaps found on the way; G1 became
T7, which was not in the first plan.*

## What the loop caught

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/figures/catches-dark.svg">
  <img alt="Where the worked example's thirteen catches landed in the loop: seven before any code was written, six after." src="../docs/figures/catches-light.svg">
</picture>

Each task below: what was caught, why one agent alone tends to miss it, and where to look.

### T1, the wake-up trigger: sleep

The draft fired when the watch first reported the user awake. Most nights hold several brief awakenings,
so the briefing would have started at 3 a.m. "Woke up" sounds like one event, and a test night with one
awakening passes; it takes someone who knows what a night looks like to ask *which* awakening.
**Look:** [charters/T1.md](charters/T1.md) (Consults) and [src/briefing/wake.py](src/briefing/wake.py).

### T2, the sleep metrics: sleep, data, the architect

- **Sleep:** deep and REM were divided by time in bed, so a restless night looked short of deep sleep. The
  denominator is time asleep.
- **Data:** nights with the watch off charging arrived as zero minutes of every stage and were averaged in
  as bad nights. They are missing, not zero. The fix belonged in the history store, which T4 reads too, so
  scrum made it its own task, T7 (gap G1).
- **The architect, at the review (conformance):** the implementer had tuned the score's weights until a
  fixture night scored as expected, the one thing its prompt forbids. A divergence has two legitimate
  outcomes, revert or approve: the sleep expert, asked fresh, found the new weights better, so they became
  an approved design change, and QA, not the implementer, re-derived the fixture. The code reviewer,
  blind to the architect's verdict, approved the code and raised the weights to the architect as a design
  question: a value the design owns is the architect's to judge.

Each is a correct-looking line that passes its author's tests, because the tests encode the author's
picture. **Look:** [charters/T2.md](charters/T2.md): the conformance finding is in round 1 (S10), the
approved design change is S10a, and round 2 (S10b) is conformance alone, because the code did not change
and the code reviewer's approval of that code still stood.

### T3, the history store: nobody

The cheap path. Every design read happened and found nothing, and the storyline records each as
`declared` with its one-line answer: an omission and a "nothing here" look the same in code, but not in
the storyline. **Look:** [charters/T3.md](charters/T3.md).

### T4, the heart-rate forecast: data, QA, scrum

- **Data:** the draft scored the forecast on a random 20% of days, so the model trained on days after the
  ones it was scored on: it had seen the future. Data required a time-ordered holdout, a naive baseline
  (the same weekday last week), and "not enough history" below 14 days.
- **QA, writing the tests first:** its own first fixture repeated one day seventy times. On identical days
  a forecast that peeks scores perfectly too, so the test could not fail. The new fixture fails against
  the leaky version.
- **Scrum, at the gate:** the pull request said the forecast "beats the baseline", with no number on the
  record. The second gate passed with both: 6.1 against 8.4 beats per minute of error.

A shuffled split is the default in most tooling, a fixture that cannot fail looks like one that passes, and
an author who believes a result writes the claim without the number. At the review the architect spent one
deep dive on the data finding: it spawned data on that one concern, whether the built code still kept the
holdout, and recorded the answer (it did) in its verdict. **Look:** [charters/T4.md](charters/T4.md), with
both gate records and the deep dive, S10a.

### T5, the commute forecast: scrum, then legal

The first charter joined location data with health data and left the legal read out entirely. Scrum
refused it at the handshake, and the check says so mechanically:

```bash
python -m devteam check example/charters/refused/T5-v1.md --config example/devteam.toml
```

It prints one problem: `consult_legal` is ABSENT. Legal, asked, found that consent is per purpose: the user
had agreed to sleep and heart-rate tracking, not to location use. The forecast now checks consent before it
reads anything. To an engineer, location is one more input; whether you may use it is a question about the
user.

Then the code reviewer, at the review: `traffic.py` carried its own copy of "the usual commute", beside
the history store's `commute_mornings`, and the copy counted a morning with no trip as a zero-minute trip,
the rule data had ruled out at the design read. The architect approved the same commit, because the
imports were the ones designed; every test passed, because the fixture user commutes every weekday. A
copied rule is where two versions drift apart, and the reviewer, who neither designed nor wrote it, is the
seat that went looking for the original. The fix reads the store's mornings as they come, and round 2,
fresh spawns of both personas reading the whole change again, approved it. **Look:**
[charters/refused/T5-v1.md](charters/refused/T5-v1.md), then [charters/T5.md](charters/T5.md) (Review
records).

### T6, the briefing screen: legal, then both reviewers

- **Legal:** the draft's "Heart-rate spike risk: 2 p.m. to 4 p.m." read as a medical warning. The approved
  wording describes the user's own history, and every sentence the app shows lives in one module,
  [src/briefing/api/wording.py](src/briefing/api/wording.py), so the legal seat sees every change to it.
- **Both reviewers, at the first round:** the PR-time map drew the endpoint importing the forecast's
  private model to show its raw numbers. The architect, reading the map against the structure, spent a
  deep dive on what that call skipped: the 14-day minimum, so a user with nine days of history would have
  seen a forecast. The code reviewer, blind to all of that, blocked the same import as a modularity
  finding, and both blocked the endpoint building two sentences itself, outside the wording module. Every
  test passed: none drove the endpoint with under 14 days, until QA added one.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/figures/dev-map-dark.svg">
  <img alt="The worked example's module graph at PR time. The endpoint imported the forecast's private model, across packages; both reviewers blocked it at the review, and the fix removed that one edge." src="../docs/figures/dev-map-light.svg">
</picture>

The frozen first map, [dev-maps/T6-pr.md](dev-maps/T6-pr.md), draws the red edge, and the example's project
panel, [devmap_panels.py](devmap_panels.py), names it: `PRESENT (1 private import across packages)`. After the
fix and a clean second round, the architect rendered the map again at the reviewed head for the owner:
[dev-maps/T6-pr2.md](dev-maps/T6-pr2.md) reads `NONE (0 private imports across packages)`. Its rot guard also
names `src/briefing/api/wording.py`, a module the declared universe does not watch: left out on purpose (it
holds sentences, not logic), and the guard makes that a decision someone can see. An import that works is easy
to miss in a diff of a hundred lines; on the module graph it is one red edge. Two reviewers who never read
each other blocking the same line is as strong as a review gets: each saw it. Then the architect made the
catch a rule: [architecture.md](architecture.md) has said since T4 that the model is private to the forecast,
and `[map.may_import]` in [devteam.toml](devteam.toml) now holds it, so the next such import fails `check-all`
before any review. The frozen map predates the rule, so its rules guard reads `UNMEASURED`; the code it
measured, checked against today's rules, fails `check-all`, naming that import. The same file draws the rules
as a module map, which `check-all` holds to them, and the morning's data flow, from the watch and the
phone to the briefing screen, which the architect draws.
**Look:** [charters/T6.md](charters/T6.md), then the two maps side by side.

## Try it

From the kit's root:

```bash
python -m devteam check-all --config example/devteam.toml
python -m devteam roster --config example/devteam.toml
python -m devteam track check example/tracks/morning-briefing.html
python -m devteam imports --config example/devteam.toml
python -m devteam architecture --config example/devteam.toml
python -m devteam map --task T6 --phase pr2 --charter example/charters/T6.md --delta-file example/dev-maps/T6-pr2.delta.json --config example/devteam.toml --stdout
```

The last one prints `dev-maps/T6-pr2.md` exactly. It reads the modules from `src/` on disk and the changes
from the recorded delta, because the example has no git history of its own; in your repository you pass
`--base <ref>` instead. Every finished task's row is in [dev-loop-log.md](dev-loop-log.md).

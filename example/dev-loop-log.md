# Dev loop log

One row per task that reached the gate, appended by scrum at the gate. Illustrative, like the rest of the
example.

| Task | Merged | Gate | Skipped steps (reason) | What the loop caught | Charter |
|---|---|---|---|---|---|
| T1 wake-up trigger | 2025-03-07 | YES, first pass | none | sleep: fired on the first awakening, not the final one | [T1](charters/T1.md) |
| T3 history store | 2025-03-10 | YES, first pass | none | nothing; every design read declared, each "nothing here" | [T3](charters/T3.md) |
| T2 sleep metrics | 2025-03-11 | YES, first pass | consult_legal (no new data, no new wording) | sleep: the denominator; data: charging nights as zero (captured as T7); architect: an unplanned weight change, approved | [T2](charters/T2.md) |
| T7 missing nights | 2025-03-14 | YES, first pass | none | the fix for G1, found by data in T2's design read | (not in the example) |
| T4 heart-rate forecast | 2025-03-20 | NO, then YES | none | data: a shuffled split; QA: a fixture that could not fail; gate: a claim with no number | [T4](charters/T4.md) |
| T5 commute forecast | 2025-03-21 | YES, first pass | consult_sleep (reads no sleep data) | scrum: refused the first charter, consult_legal ABSENT; legal: per-purpose consent; code reviewer: a copied rule that had drifted | [T5](charters/T5.md) |
| T6 briefing screen | 2025-03-27 | YES, first pass | none | legal: medical-advice wording; architect and code reviewer, blind to each other: a private import on the PR-time map | [T6](charters/T6.md) |

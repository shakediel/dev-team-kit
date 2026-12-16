# Architecture

The morning briefing's structure, kept by `dev-architect`. It is read first at every design and every
conformance pass, and it changes only in a pull request, by the architect's hand. A charter's design says
what one change does; this file says what the code is. The dependency rules themselves are data, in
`[map.may_import]` of [devteam.toml](devteam.toml), which `check-all` holds on every push; this file says
why each one exists.

## Modules

| Module | Owns | Public surface |
|---|---|---|
| `briefing.wake` | when the user woke for good, from the watch's sleep epochs (T1) | `final_awakening` |
| `briefing.consent` | what the user has agreed to | `has_consent` |
| `briefing.history.store` | the user's stored records, in time order; it computes nothing (T3) | `nights`, `heart_rate_days` |
| `briefing.sleep.metrics` | the night's time in each sleep stage, and its score (T2) | `stage_shares`, `sleep_score`, `WEIGHTS` |
| `briefing.forecast.heart_rate` | the day's heart-rate forecast (T4) | `forecast_day`, `NotEnoughHistory` |
| `briefing.forecast._model` | the model the forecast fits; private to the forecast package (T4) | none outside the package |
| `briefing.forecast.traffic` | the commute forecast, behind consent (T5) | `forecast_commute` |
| `briefing.api.endpoint` | the briefing response, composed from the public modules (T6) | `morning_briefing` |
| `briefing.api.wording` | every sentence the app shows (T6); not watched, since it holds sentences, not logic | the sentence functions |

## Module map

The rules below, drawn by `python -m devteam architecture` from `[map.may_import]`; `check-all` fails when it
no longer matches them. The model is dashed: it is private to the forecast package.

<!-- devteam:module-map:start -->
```mermaid
%% Drawn by python -m devteam architecture from [map.may_import]: change the rules, then run it again.
flowchart TD
    subgraph 0pkg1["briefing"]
        m_briefing.consent["consent"]
        m_briefing.wake["wake"]
    end
    m_briefing.api.endpoint["briefing.api.endpoint"]
    subgraph 0pkg2["briefing.forecast"]
        m_briefing.forecast._model["_model"]:::private
        m_briefing.forecast.heart_rate["heart_rate"]
        m_briefing.forecast.traffic["traffic"]
    end
    m_briefing.history.store["briefing.history.store"]
    m_briefing.sleep.metrics["briefing.sleep.metrics"]
    m_briefing.api.endpoint --> m_briefing.consent
    m_briefing.api.endpoint --> m_briefing.forecast.heart_rate
    m_briefing.api.endpoint --> m_briefing.forecast.traffic
    m_briefing.api.endpoint --> m_briefing.sleep.metrics
    m_briefing.api.endpoint --> m_briefing.wake
    m_briefing.forecast.heart_rate --> m_briefing.forecast._model
    m_briefing.forecast.heart_rate --> m_briefing.history.store
    m_briefing.forecast.traffic --> m_briefing.consent
    m_briefing.forecast.traffic --> m_briefing.history.store
    m_briefing.sleep.metrics --> m_briefing.history.store
    classDef private stroke-dasharray: 5 4
```
<!-- devteam:module-map:end -->

## Dependency rules

- **The store depends on no watched module.** It stores and returns; anything that computes reads
  through it, so a change to how records are kept touches one module.
- **`briefing.forecast._model` is imported by `briefing.forecast.heart_rate` alone.** Every caller goes
  through `forecast_day`, which refuses a forecast on under 14 days of history; the model checks
  nothing. T6's first review round caught the endpoint importing the model directly, and the rule has
  held it in CI since.
- **The commute forecast imports consent, and checks it before it reads.** Location history is read only
  for a user who agreed (T5, the legal read).
- **The endpoint imports public modules only,** and the commute forecast inside the consent branch, so it
  is not even loaded for a user who has not agreed (T6).
- **`briefing.wake` and `briefing.consent` import no watched module.**

## Data flow

How a morning's data moves, from the watch and the phone to the briefing screen, with each module named
without its `briefing.` prefix. The dotted arrows run only for a user who agreed to the commute forecast.

```mermaid
flowchart LR
    subgraph sources["Comes from"]
        watch["the watch, through the phone app"]
        phone["the phone's location history"]
        user["the user"]
    end
    subgraph kept["Kept in"]
        store["history.store"]
        consent["consent"]
    end
    subgraph computed["Computed by"]
        wake["wake"]
        metrics["sleep.metrics"]
        heart["forecast.heart_rate"]
        traffic["forecast.traffic"]
    end
    subgraph out["Goes out through"]
        endpoint["api.endpoint"]
        app["the app's briefing screen"]
    end
    watch -->|"sleep epochs"| wake
    watch -->|"nights, heart-rate samples"| store
    phone -.->|"commute trips"| store
    user -->|"consent, per purpose"| consent
    store -->|"last night"| metrics
    store -->|"past days' heart rate"| heart
    store -.->|"past commute mornings"| traffic
    consent -->|"agreed?"| traffic
    consent -->|"agreed?"| endpoint
    wake -->|"final awakening"| endpoint
    metrics -->|"score, deep and REM proportions"| endpoint
    heart -->|"forecast, or not enough history"| endpoint
    traffic -.->|"commute forecast"| endpoint
    endpoint -->|"GET /briefing, in api.wording's sentences"| app
```

| Flow | From | To | What moves |
|---|---|---|---|
| Sleep events | the watch | `wake` | the night's sleep stages, in 30-second epochs (T1) |
| Recording | the watch | `history.store` | each night, and each day's heart-rate samples; a night the watch missed is stored as missing (T2, T3) |
| Location, dotted | the phone | `history.store` | the commute trips, from the location history, kept only for a user who agreed (T5) |
| Consent | the user | `consent` | what the user agreed to, purpose by purpose (T5) |
| Last night | `history.store` | `sleep.metrics` | last night's record (T2) |
| Heart-rate history | `history.store` | `forecast.heart_rate` | past days' samples, in time order (T4) |
| Commute history, dotted | `history.store` | `forecast.traffic` | past commute mornings, read only after the consent check (T5) |
| Consent check | `consent` | `forecast.traffic` | whether the user agreed to the commute forecast, asked before any read (T5) |
| Consent check | `consent` | `api.endpoint` | the same answer, so the commute forecast is not even loaded without it (T6) |
| Trigger | `wake` | `api.endpoint` | the final awakening: the briefing is assembled after it, never before (T1) |
| Score | `sleep.metrics` | `api.endpoint` | the sleep score and the deep and REM proportions, or `None` for a missing night (T2) |
| Heart-rate forecast | `forecast.heart_rate` | `api.endpoint` | the day's forecast, or `NotEnoughHistory` below 14 days (T4) |
| Commute forecast, dotted | `forecast.traffic` | `api.endpoint` | the commute forecast, only with consent (T5, T6) |
| Briefing | `api.endpoint` | the app | `GET /briefing`: the morning briefing, every sentence of it from `api.wording` (T6) |

## Patterns

- **A missing value is `None`, everywhere:** a night the watch did not record is absent, never zero
  (T2). See `briefing.sleep.metrics.stage_shares`.
- **A forecast that cannot be made says why, as a value:** `forecast_day` returns `NotEnoughHistory`
  rather than raising or guessing (T4).
- **Consent first:** a module that reads personal data checks `has_consent` before the first read
  (T5). See `briefing.forecast.traffic.forecast_commute`.
- **One place for the app's sentences:** `briefing.api.wording`, which the legal seat reads (T6).

## Decisions

| Date | Charter | Decision | Why |
|---|---|---|---|
| 2025-03-27 | [T6](charters/T6.md) | The model's privacy is a rule in `[map.may_import]`, not only a sentence here | Both reviewers caught the endpoint importing it; a rule makes the next one fail in CI, before review |
| 2025-03-27 | [T6](charters/T6.md) | Every sentence lives in `briefing.api.wording` | The legal read: a sentence elsewhere is one the legal seat does not see |
| 2025-03-21 | [T5](charters/T5.md) | The commute forecast checks consent before it reads location | The legal read: location history is personal data |
| 2025-03-20 | [T4](charters/T4.md) | `_model` is private to the forecast; callers go through `forecast_day` | The 14-day minimum lives in `forecast_day`, and the model checks nothing |
| 2025-03-11 | [T2](charters/T2.md) | A missing night is `None`, everywhere | The data read: a charging night counted as zero drags every average down |
| 2025-03-10 | [T3](charters/T3.md) | The store computes nothing | One module knows how records are kept; every aggregate lives with its owner |

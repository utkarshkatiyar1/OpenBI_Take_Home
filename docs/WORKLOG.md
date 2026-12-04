# Agent worklog (DRAFT — owner must rewrite in their own words before submitting)

Agent: Claude Code. Context file: `CLAUDE.md`. Plan handed over: `docs/PLAN.md`. The facts below are from the actual session; the judgement lines marked **[YOU]** need your own words — they will ask about them line by line.

## Delegated, and it worked
- Profiling the seven files and testing identity rules against the control (email 574 / phone 560 / union 533). Fast, and the control total made it checkable instead of a matter of taste.
- Bronze/Silver/Gold SQL, the star-schema DDL, the FastAPI endpoints and the tamper tests, once the decisions were fixed in `docs/PLAN.md` first.
- Finding the paise unit problem: all 111 outliers are Engineering, none lie between 3M and 90M, and /100 lands on 200,700,000 exactly.

## Deliberately NOT delegated
- **[YOU]** Person identity rule (phone, not email). The agent can compute candidates; choosing which one means "a person" is a business definition.
- **[YOU]** Treating `current_stage` as untrusted; quarantining orphans rather than deleting; treating >=10M as paise.
- **[YOU]** The access-control model (scope from DB on every request, never from the token/params). You own what "cannot be bypassed" means — you wrote the CASL equivalent at work.
- **[YOU]** What to drop (extensions, UI polish, CRUD).

## One thing the agent got wrong, and how it was caught
The first version of Gold computed `days_to_hire`, `is_decided`, `is_accepted` and `is_hired` as columns in `pipeline/gold.py`, while the metric layer read them. All five controls still passed, and the README already claimed "one file defines each metric". A grep for `median|datediff|accepted` outside `metrics/` found them: a change to time-to-hire would have touched two files, which is exactly what the brief forbids.
Fix: Gold keeps raw facts only (`applied_at`, `hired_at`, `status`); the arithmetic moved into `metrics/definitions.py`.
Changed prompting: after any change, **[YOU: confirm]** ask the agent to run the "no second copy" grep as an acceptance step, and keep the rule in `CLAUDE.md` (rule 1) rather than relying on it to remember.

Smaller catches: DuckDB `round()` gave 51.3 for control 5 (exact value 51.25, tie). The agent's first reaction was to adjust the number; the rule in CLAUDE.md is that a control is never adjusted, so the fix was a documented rounding rule in one place plus a note in the reconciliation. A multi-line shell heredoc failed silently on Windows; file writes went through the editor tool instead.

## Honest limits
- Deployment: **[YOU]** state here whether you deployed (URL) or ran locally.
- I did not verify behaviour in a browser beyond serving `/` (200) and calling the API; the UI is untested by a human click-through.

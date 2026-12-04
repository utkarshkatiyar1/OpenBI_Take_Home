# Estimate versus actual

Estimates were set before I started coding. Actuals are **approximate and reconstructed afterwards** from commit timestamps and memory of the session. I did not keep a live time log, so treat them as rough (about ±1 hour per line).

| Section | Estimate (h) | Actual, approx. (h) |
|---|---|---|
| Profiling, reconciliation spike, agent context | 2.0 | 1.5 |
| Pipeline (Bronze, Silver, Gold) | 3.0 | 1.0 |
| Metric layer | 1.5 | 0.5 |
| API, access control, tests | 3.0 | 1.0 |
| Frontend | 1.0 | 1.5 |
| Deployment | 1.0 | 1.0 |
| Docs (reconciliation, worklog, README) | 1.5 | 1.5 |
| **Total** | **13.0** | **8.0** |

## Where I was most wrong
1. **The pipeline and API took far less time than estimated** because the hard part was deciding the rules (person identity, paise, orphans, stage history), not writing the SQL once the rules were fixed. I priced it as if I would be writing the code myself.
2. **The frontend took longer than estimated.** I built a plain version, then reworked it for readability and structure, which I had not budgeted. The reconciliation, with its half-to-even rounding fix, also took more care than its line count suggests.

## Note on commit timestamps
The agent produced most of the build quickly and I committed at milestones, so the first six commits are minutes apart on 4 December. The later commits (docs rewrite, frontend rework) came in separate rounds, hours afterwards.

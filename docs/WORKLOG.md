# Agent worklog

Agent: Claude Code. Context file: `CLAUDE.md`. Plan: `docs/PLAN.md`. Commits are one per step so the order matches how it was built.

## What I delegated and it worked
- **Profiling.** I had the agent test identity rules against the control total: email gave 574, phone 560, email-or-phone union 533. Because the answer was a known number, I could check the result myself instead of trusting it.
- **Finding the paise problem.** It showed all 111 oversized salaries were Engineering, none fell between 3M and 90M, and dividing by 100 landed on 200,700,000 exactly.
- **The SQL for Bronze, Silver and Gold, the FastAPI endpoints and the access-control tests**, once the decisions were already written down in `docs/PLAN.md`. Writing the plan first is what made this fast.

## What I did not delegate, and why
- **What counts as one person.** The agent can compute candidates, but picking phone over email is a business definition, and it decides control 1.
- **Not trusting `current_stage`, quarantining orphans instead of deleting them, and the paise rule.** Each one changes the numbers, so each had to be my call.
- **The access-control design.** I have built role and scope checks before, so I decided the rule: scope comes from the database on every request, never from the token or the request. The agent wrote the code and the tamper tests, but did not choose the model.
- **What to drop.** I left out the extensions, CRUD and UI polish on purpose.

## One thing the agent got wrong, and how I caught it
The first version put `days_to_hire`, `is_decided`, `is_accepted` and `is_hired` as columns in `pipeline/gold.py`, and the metric layer read them. All five controls passed, and the README already said each metric was defined in one file.

I caught it by grepping the repo for `median|datediff|accepted` outside `metrics/`. It found the derivations in Gold. That meant changing the time-to-hire definition would have touched two files, which is the thing the brief says must not happen. Passing control totals did not show it, because the numbers were right.

**The fix:** Gold keeps raw facts only (`applied_at`, `hired_at`, offer `status`), and the arithmetic moved into `metrics/definitions.py`.

**What I changed in how I prompt:** I now treat "no second copy of a definition" as something to check with a grep after each change, not something the agent will remember. The rule is in `CLAUDE.md` (rule 1).

## Smaller catches
- **Control 5 came out 51.3, not 51.2.** The exact value is 164/320 = 51.25, a tie, and DuckDB's `round()` rounds half up. The agent's first instinct was to change the number. My rule is that a control is never adjusted, so I put one documented half-to-even rounding rule in the metric layer and wrote it up in `docs/RECONCILIATION.md`.
- **A multi-line shell heredoc failed on Windows.** I switched to writing files through the editor tool.

## Commit history
The agent produced the first working build quickly and I committed at milestones, so the first six commits are only minutes apart. The docs rewrite and the frontend rework are later commits from separate rounds. I have not rewritten or backdated anything.

## Deployment and verification
- **Deployed at** https://northbeam-hiring-metrics.onrender.com/ on Render's free tier (the warehouse is built into the image). Free instances sleep when idle, so the first request after a gap can be slow.
- **UI check.** I ran the app locally in a headless browser as the admin, a hiring manager and a recruiter. The admin sees 560 / 32 / 58 days / 51.2% and ₹200,700,000; the hiring manager sees 3 requisitions and the recruiter 9, with no console errors and no page-level horizontal scroll at phone width. I have not yet repeated this against the deployed URL.
- **Known gaps.** The candidate table shows at most 200 rows with no pagination. The Docker image was built by Render, not tested locally by me.

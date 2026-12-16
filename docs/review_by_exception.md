# Review by exception

Releasing a batch means confirming the record matches the recipe. Reading every page by hand is
slow and finds less than an automated check, because a person cannot scan 600 samples per tag.

`batchlab` checks three things and reports only what failed:

1. **Critical process parameters against recipe limits.** Each parameter names the historian tag
   that measures it and the fraction of the phase over which the limit applies — a sterilisation
   temperature limit is meaningless during heat-up, so it is enforced over the hold window only.
   More than 5% of the window outside limits is critical, less is major.
2. **Phase durations against the recipe window.** Major: the batch was still made, but the
   deviation needs a report.
3. **Golden-band comparison.** Reference batches give a mean trajectory and a standard deviation
   per phase and tag. A new batch that leaves a 4-sigma envelope for more than 12% of a phase is
   flagged even if it never breached a hard limit — this is what catches a drifting controller
   before it becomes an excursion.

## Disposition

| Worst finding | Disposition |
|---|---|
| critical | REJECT — quality review before disposition |
| major | HOLD — deviation report required |
| minor | RELEASE with comment |
| none | RELEASE — no exceptions |

## Why the golden band needs a floor on sigma

With five reference batches the estimate of sigma is poor, and a quiet tag such as headspace
pressure estimates it as almost zero. Without a floor, the envelope collapses to a hairline and
every later batch "deviates" — the classic way an SPC dashboard gets switched off in its first
month. The floor used here is the larger of the typical scatter and 2% of the trajectory's own
range, which leaves the reference batches clean and still catches a 29-sigma temperature upset.

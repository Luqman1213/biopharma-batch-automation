# batchlab — manufacturing automation toolkit for biopharmaceutical batch production

Four jobs that an automation team does over and over, as one documented tool instead of a folder
of one-off spreadsheets:

| | |
|---|---|
| **Standardisation** | audit the control-system tag register against an ISA-5.1 naming standard, and propose the conforming name |
| **Recipe integrity** | validate an ISA-88 master recipe against the equipment that has to execute it |
| **Alarm rationalisation** | measure console load against ISA-18.2: rate, floods, chattering, bad actors, standing alarms |
| **Batch review by exception** | check a batch record against its recipe and a golden-batch envelope, and report only what deviated |
| **Documentation** | generate the batch report, tag register and alarm tables as one self-contained HTML file |

```bash
pip install -r requirements.txt
python tools/generate_data.py      # 7 simulated batches + an alarm log, reproducible
python -m batchlab all             # recipe + tags + alarms + review + reports
pytest -q                          # 48 tests
```

## What it finds in the sample plant

```
=== RECIPE =====================================================
Monoclonal antibody production, 2000 L fed-batch  [RCP-MAB-2000L v3.2]
  1 unit procedure(s), 6 phases, nominal duration 8.2-13.3 h
  0 finding(s)

=== TAGS =======================================================
Tag register: 16 entries, 68.8% conforming
  br2001_tic101_op:    [case]      must be upper case          -> BR2001_TIC101_OP
  BR2001-AIC102-SP:    [format]    wrong separators            -> BR2001_AIC102_SP
  BR2001_XIC108_PV:    [isa-5.1]   'X' is not a measured variable
  BR2001_TIC101_VALUE: [attribute] 'VALUE' not allowed         -> BR2001_TIC101_PV
  BR9999_TIC101_PV:    [register]  unit not in the equipment register
  BR2001_AIC102_PV:    [duplicate] already defined

=== ALARMS =====================================================
  52 activations across 9 tags, 0.9 per 10 min -> acceptable
  2 flood periods, 1 chattering tag, 1 standing alarm
  BR2001_AIC102_PV alone is 25% of the load and chatters 7 times in its worst minute
  flood: 2026-11-14 07:30-07:40, 24 alarms   (the inoculation transfer)

=== REVIEW =====================================================
  B2026-101  RELEASE - no exceptions
  B2026-201  REJECT  - critical: BR2001_TIC101_PV outside 36.5-37.5 degC for 11.1% of GROWTH,
                       worst 38.3 degC; golden band exceeded by 29 sigma
  B2026-202  HOLD    - major: FEED ran 265 min against a window of 150-240 min
```

`build/batch_report_<id>.html` is a single self-contained file — verdict, exceptions, phase
table, trend chart, alarm rationalisation and the expanded tag register, with no external
assets. CI attaches it to every run.

## How each part works

**ISA-88 recipe model** (`s88.py`). Procedure → unit procedures → operations → phases, parsed
from YAML. Validation is against the equipment register: a phase addressing a unit that cannot
execute that phase class, a setpoint outside its own limits, a duration window that is not a
range, a parameter with no engineering unit or no historian tag. All of these are things that
pass review on paper and fail at two in the morning.

**Tag naming standard** (`tags.py`). `<UNIT>_<FUNCTION><LOOP>_<ATTRIBUTE>`, with the function
letters taken from ISA-5.1, so `BR2001_TIC101_PV` expands to *temperature indicating controller
101 on bioreactor 2001, process value* — and the tool prints that expansion into the
documentation. The audit returns a rule, a message and a suggested conforming name per finding,
and the CLI exits non-zero so it can gate a release.

**Alarm rationalisation** (`alarms.py`). ISA-18.2 metrics: average rate per 10 minutes against
the 1-per-10-min target, flood windows above 10 alarms, chattering at 3+ transitions in a
minute, ranked bad actors, standing alarms, priority distribution.

**Golden batch** (`golden.py`). Reference batches are resampled onto a phase-normalised grid; a
new batch is scored against mean ± 4σ per phase and tag. σ has a floor — with five reference
batches a quiet tag estimates σ as nearly zero, the envelope collapses to a hairline, and every
later batch "deviates". That is how monitoring dashboards get switched off in their first month.
The floor is the larger of the typical scatter and 2% of the trajectory's range, which leaves
reference batches clean and still catches the seeded 29σ upset.

**Review by exception** (`review.py`). Each recipe parameter carries the tag it is measured by
*and the fraction of the phase its limits apply over*, because a sterilisation temperature limit
is meaningless during heat-up. Findings are graded critical / major / minor and roll up to a
disposition: REJECT, HOLD, RELEASE with comment, or RELEASE.

## The sample plant

A 2000 L mAb fed-batch on BR2001: CHARGE → STERILISE → INOCULATE → GROWTH → FEED → HARVEST, 7
tags at 1-minute resolution, about 620 minutes per batch. Five clean reference batches, plus two
with seeded faults (a jacket-control upset during GROWTH, and a FEED phase that overruns) and an
alarm log containing a transfer flood, a chattering pH limit and a standing alarm. All generated
from a fixed seed, so every number in this README is reproducible.

## Repository

```
batchlab/
  s88.py         ISA-88 recipe model, parsing and validation
  tags.py        ISA-5.1 naming standard: check, explain, repair, audit
  historian.py   batch loading, phase slicing, durations, resampling
  alarms.py      ISA-18.2 metrics
  golden.py      golden-batch profiles and excursion scoring
  review.py      review by exception and disposition
  report.py      self-contained HTML and Markdown documentation
  __main__.py    CLI
tools/           reproducible data generator
data/            recipe, tag register, batches, alarm log
docs/            naming standard, alarm rationalisation, review by exception
tests/           48 tests
```

Python 3.10+, pandas, numpy, pyyaml, matplotlib. CI runs the tests, the tag gate, the recipe
validation, the alarm report and all three batch reviews on every push.

## Scope

Everything here runs on simulated data and is a demonstration, not a validated GMP system: no
Part 11 audit trail, no electronic signatures, no connection to a real DCS or historian. The
standards it implements (ISA-88, ISA-5.1, ISA-18.2) are applied as described in the docs folder,
which is also where the reasoning behind each threshold is written down.

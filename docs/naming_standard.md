# Tag naming standard

```
<UNIT>_<FUNCTION><LOOP>_<ATTRIBUTE>          BR2001_TIC101_PV
```

| Part | Rule | Example |
|---|---|---|
| UNIT | 2-3 letters identifying the equipment class, then a 4-digit number | `BR2001`, `CF3010` |
| FUNCTION | 2-4 ISA-5.1 letters: measured variable first, then function | `TIC`, `PT`, `FIC`, `AIC` |
| LOOP | 3 digits, unique within the unit | `101` |
| ATTRIBUTE | one of `PV SP OP MODE ALM CMD STS` | `PV` |

ISA-5.1 letters in use:

| Measured variable | | Function | |
|---|---|---|---|
| A | analysis | I | indicator |
| C | conductivity | C | controller |
| D | density | T | transmitter |
| F | flow | V | valve |
| L | level | S | switch |
| P | pressure | E | element |
| Q | quantity | R | recorder |
| S | speed | A | alarm |
| T | temperature | Y | relay / compute |
| W | weight | | |
| Z | position | | |

So `BR2001_TIC101_PV` reads as *temperature indicating controller 101 on bioreactor 2001,
process value*, and `batchlab` prints exactly that expansion in the documentation it generates.

## Why it is worth enforcing

A historian query, an alarm database, a batch report and an OEE dashboard only line up without
a per-site translation table if they all use the same tag. The usual failure is not one bad name
but a slow drift: a legacy `_VALUE` suffix here, a hyphen instead of an underscore there, and
after two projects nobody can join the two systems without a mapping file that no one maintains.

`python -m batchlab tags` audits the register, reports each violation with its rule, and
proposes the conforming name. It exits non-zero, so it can run as a gate in CI before a tag
list is released.

## Common findings and what they mean

| Rule | Meaning | Action |
|---|---|---|
| `case` | lower case or padding | normalise, no functional change |
| `format` | separators or structure wrong | rename in the DCS and the historian together |
| `isa-5.1` | letter is not a recognised variable or function | choose the correct letter; `X` is not a variable |
| `attribute` | suffix outside the allowed set | map legacy suffixes (`_VALUE` to `_PV`) |
| `register` | unit is not in the equipment register | either the tag or the register is wrong |
| `duplicate` | two rows define the same tag | resolve before release; a duplicate silently wins somewhere |

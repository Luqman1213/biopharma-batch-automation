# Alarm rationalisation (ISA-18.2)

An alarm is a signal that requires an operator *response*. Anything that does not is an event,
and putting it on the alarm console costs attention that the real alarms need.

## Targets

| Metric | Acceptable | Maximum manageable |
|---|---|---|
| Average alarm rate per operator console | 1 per 10 min | 2 per 10 min |
| Alarm flood | more than 10 alarms in 10 minutes | — |
| Chattering alarm | 3 or more transitions in 1 minute | — |
| Priority distribution | roughly 80% low, 15% medium, 5% high | — |

## What the tool reports

* **Rate and band** — activations per 10 minutes against the table above.
* **Floods** — the 10-minute windows where the console went past 10 alarms. On a batch plant these
  cluster at transfers and phase transitions, which is exactly when the operator has least
  attention to spare.
* **Chattering** — tags that transition repeatedly within a minute. Almost always a deadband or
  on-delay problem at a limit that sits on top of normal process noise, not a process problem.
* **Bad actors** — the ranked tags. The top ten usually carry most of the load, so the first
  rationalisation pass is short.
* **Standing alarms** — active and never cleared. They train operators to ignore the console.

## The order of work

1. Fix the chattering tags: deadband or on-delay. Cheapest fix per alarm removed.
2. Clear the standing alarms, or suppress them by state if the equipment is genuinely out of service.
3. Rationalise the top ten bad actors: does each one need an operator response, and is there one
   to take? If not, it is an event.
4. Then look at floods, which are usually a sequence design question rather than a limits question.

In the sample log the pH loop alone produces a quarter of all activations and chatters at its
limit, and the inoculation transfer produces a 24-alarm flood in ten minutes. Those two findings
are the whole first week of work.

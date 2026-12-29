# Capacity formula

The capacity script prints N, the number of new builders the machine can take now. N is the smallest of:

| Limit | Formula (defaults, tune to your machine) |
|---|---|
| CPU | cores minus the 1-minute load average, rounded down |
| Memory | (free GB minus a 3 GB reserve) divided by memory per builder |
| Disk | 0 below 5 GB free; above that, 1 builder that runs a full build per 2 GB over 5 GB |
| Cap | a fixed ceiling, for example 8 |

## Memory per builder
Start with a provisional 2 GB. Replace it with the measured peak memory of builders' process trees after the first
week. Report the measured figure in each weekly review.

## Use
- The dispatcher runs the script before each wave and launches at most N builders.
- Only launch parallel builders whose files do not overlap.
- If N is 0, launch none and say why in one line (which limit bound).

## Output shape

```text
builders this machine can take now: 2 (bound by disk: 9.1 GB free)
```

## The cap is machine-wide

- Count heavy jobs (test suites, evals, browsers, builds, renders) across every agent session on the machine, not
  per session. Two sessions each under their own cap can still freeze the machine together.
- When sessions overlap, cap test workers per session (default 2, `overlap_test_workers`).
- Run 3D or render jobs on the CPU at low priority with a thread cap, with at most two light builders beside them.

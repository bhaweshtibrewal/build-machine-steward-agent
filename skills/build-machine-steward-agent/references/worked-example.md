# Worked example (invented)

A shared build machine runs coding agents for a small team. 10 cores, 32 GB memory, a 500 GB disk.

## Morning: capacity before the first wave

```text
$ python3 S/capacity.py --path ~/work --per-builder-gb 2.5
builders this machine can take now: 1 (bound by disk: 7.4 GB free)
```

Disk binds. The dispatcher launches one builder and holds the rest.

## Dry run

```text
$ python3 S/sweep.py --repo ~/work/shop --temp-dir /tmp --exclude-file excludes.txt --log sweep-log.csv
would-delete  browser-profile  tmp/puppeteer_dev_profile-a1  412.0 MB
would-delete  build-cache      worktrees/cart-fix/.next  1830.0 MB
would-trash   worktree         worktrees/cart-fix  0.0 MB
skipped       worktree         worktrees/search-v2  0.0 MB  branch not merged
skipped       browser-profile  tmp/puppeteer_dev_profile-b7  0.0 MB  in use by a process
would free 2242.0 MB; 2 skipped; dry run, nothing removed (pass --apply to act)
looked at 2 worktree(s) in 1 repo(s) and 2 browser profile(s) in 1 temp folder(s)
```

Every line has a reason. The reviewed sweep runs with `--apply`.

## After apply

```text
builders this machine can take now: 2 (bound by disk: 9.6 GB free)
```

## Weekly report (excerpt)

| Kind | Freed this week | Skipped | Top skip reason |
|---|---|---|---|
| build-cache | 11.2 GB | 3 | in use by a process |
| browser-profile | 2.9 GB | 1 | owner process alive |
| worktree | 0 (trashed: 4) | 6 | branch not merged |

Trash holds 6.1 GB. A human empties it. Measured peak memory per builder: 2.4 GB, so `--per-builder-gb 2.5` stays.

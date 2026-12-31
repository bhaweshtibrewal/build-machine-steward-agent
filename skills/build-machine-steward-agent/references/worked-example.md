# Worked examples (invented)

## 1. One founder, one laptop, 6 GB left

Mira Holt builds an app alone and wants 25 GB back. She cannot give her agent access to her home folder, so she runs the line
from `disk_map.py --du-command` herself and pastes the output (`scripts/sample-sizes.txt`).

```text
$ python3 -I S/disk_map.py --du S/sample-sizes.txt --need 25
From pasted sizes: not checked whether anything is in use. Close editors, builds and agents first.
1 THE TOOL EMPTIES IT: 34.4 GB
     15.0 GB  npm downloads
              npm cache clean --force
              cost: the next install downloads again
      9.7 GB  pnpm store
              pnpm store prune   (removes only the unused part)
              cost: nothing for projects in use
      6.4 GB  uv cache
              uv cache prune   (removes only the unused part)
              cost: nothing for projects in use
      3.2 GB  npx packages
              npm cache npx rm
              cost: the next npx call downloads again
2 COSTS A DOWNLOAD OR A BUILD: 36.5 GB
     19.3 GB  Ollama models
              ollama ls   # then for each one you do not use: ollama rm <name>
              cost: a download per model
     11.8 GB  Xcode DerivedData
              its maker names no command: quit the tool, then drag ~/Library/Developer/Xcode/DerivedData to the trash (free once you empty it)
              cost: one full rebuild per app
      5.4 GB  Playwright browsers
              npx playwright uninstall --all
              cost: npx playwright install in each project
3 YOURS: LOOK, NEVER BY A SCRIPT: 50.5 GB
     42.9 GB  Docker disk image
              docker system df -v   # look first; docker system prune keeps volumes
              cost: a volume can be your only database
      7.5 GB  Xcode archives
              keep one for every version users still have
              cost: crash reports of that version become unreadable
looked at 10 place(s) that exist; 1 under 0.5 GB not listed (0.2 GB)

PLAN FOR 25 GB
  First, gain unknown until it ran (counted as 0): pnpm store prune; uv cache prune
  You choose which ones, so not counted: Ollama models
     15.0 GB  npm downloads
     11.8 GB  Xcode DerivedData
     26.8 GB  in total
ENOUGH. Nothing of group 3 is needed.
```

Two lines are enough: 15.0 + 11.8 = 26.8 GB. The biggest item, 42.9 GB of Docker, stays: her test database is a volume in it. It is
the first thing the eye goes to and the only line here that could lose work. Next Tuesday she asks for 60 GB instead: the same map says
"NOT ENOUGH: 24.4 GB short", so the choice is about Docker and old Xcode archives, not about more caches.

## 2. A machine with many builders
A shared build machine runs coding agents for a small team. 10 cores, 32 GB memory, a 500 GB disk.

### Morning: capacity before the first wave

```text
$ python3 S/capacity.py --path ~/work --per-builder-gb 2.5
builders this machine can take now: 1 (bound by disk: 7.4 GB free)
```

Disk binds. The dispatcher launches one builder and holds the rest.

### Dry run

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

### After apply

```text
builders this machine can take now: 2 (bound by disk: 9.6 GB free)
```

### Weekly report (excerpt)

| Kind | Freed this week | Skipped | Top skip reason |
|---|---|---|---|
| build-cache | 11.2 GB | 3 | in use by a process |
| browser-profile | 2.9 GB | 1 | owner process alive |
| worktree | 0 (trashed: 4) | 6 | branch not merged |

Trash holds 6.1 GB. A human empties it. Measured peak memory per builder: 2.4 GB, so `--per-builder-gb 2.5` stays.

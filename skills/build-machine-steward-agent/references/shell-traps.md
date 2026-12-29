# Shell traps

Mistakes that break cleanup scripts and wait loops. Each one has cost a real run somewhere.

## A timeout can kill the thing you wanted

Wrapping a headless browser in `timeout` kills the whole process group when the limit hits. A screenshot that was
still writing is lost and the profile is left locked. Give the browser its own timeout flag or a limit well above the
normal run. Then check the output file exists before you trust the run.

## A `pgrep -f` wait loop can match itself

```bash
while pgrep -f "build-site" >/dev/null; do sleep 5; done   # can match this very shell line
```

The loop's own command line contains the pattern, so it waits forever. Match a pid file, use `pgrep -x` on the exact
process name or put the pattern in brackets (`pgrep -f "[b]uild-site"`).

## Unquoted variables behave differently in zsh and bash

bash splits an unquoted `$path` on spaces; zsh does not, but zsh expands globs in other places. A path with a space
or a star then means different files in each shell. Quote every variable: `rm -- "$path"`. Use `--` before paths.

## Other short ones

- `rm -rf "$DIR/"` with an empty `DIR` targets `/`. Guard with `: "${DIR:?}"`.
- `cd somewhere && rm -rf build` is safer than `cd somewhere; rm -rf build`: the `;` form still runs when `cd` fails.
- macOS screenshot names hold a narrow no-break space before AM or PM. Match on the time with a glob.

## Scans that pass when they should fail

- On BSD grep, `grep "a\|b"` matches nothing and exits quietly, so a leak or privacy scan passes. Use `grep -E` or
  a script, and prove each scan with a planted canary that must match.

## zsh traps

- `PIPESTATUS` is empty in zsh. Use `pipestatus`, or judge the output lines.
- `grep -c` exits 1 on a zero count, which breaks a `&&` chain.
- A glob with no match aborts the whole command, including an `rm` over several patterns.
- Quote globs such as `[slug]` and `--include=*.ts`.

## Case-insensitive file systems

- `handoff.md` and `HANDOFF.md` are the same file. Name builder notes `HANDOFF-<piece>.md`.
- A file named like an agent instruction file in any case loads as instructions. Name exports `answer-<tool>.md`.

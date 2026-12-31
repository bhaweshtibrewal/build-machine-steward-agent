# Sweep rules

## What the sweep may clear (each only after the safety checks pass)
1. **Headless browser temp profiles** (Chrome, Puppeteer, Playwright) in the system temp folders and agent scratch
   folders, whose owning process is gone. Deleted: they are temporary.
2. **Scratch previews** in agent scratch folders, once the hand-back that made them is reviewed. Inside a repo, only
   files the hand-back lists as temp. They go to the trash.
3. **Build caches in worktrees:** `.next/`, `.turbo/`, `coverage/`, `dist/`, `*.tsbuildinfo`. Deleted: they rebuild. A
   folder that holds a file git tracks is not a cache and stays.
   The main checkout's caches only when no dev server or build runs there.
4. **Finished worktrees,** only when the branch is merged into the main branch, `git status` is clean and no process
   has its working folder or an open file inside. Delete caches first, move the checkout to the trash, then
   remove the record of that one worktree. Never run a general `git worktree prune`: a worktree on a disk that is not plugged
   in would lose its records. Keep the branch.

## Safety checks before every removal
- The path is not on the exclusion list.
- No process has an open file or working folder under it. `lsof +D <path>` is slow on large trees and absent on
  Windows. `sweep.py` takes one snapshot per sweep instead: on Linux it reads `/proc/*/cwd` and `/proc/*/fd`; elsewhere
  it runs one `lsof -nP -Fn` listing and matches paths under the candidate. When neither exists it skips the item and
  logs "cannot prove idle".
- All files are in the last commit, no edit in a build folder included. `sweep.py` compares the content itself, because
  `git status` can start programs that a repo's own `.git/config` names. What it cannot say for sure is not clean: a worktree
  with a submodule, with another repo inside or with files that go through a filter (Git LFS) stays.
- The worktree is not locked and does not hold the main branch. A main branch that only `.crew/` names does not decide alone:
  work must also be in the branch `origin/HEAD` names, or you type `--main-branch`.
- No running agent's working folder is under it.
- A symlink is removed as a link, never followed.

## Never
- Delete a file that git tracks. `sweep.py` cannot know a hand-written file in a `dist` or `coverage` folder that git does
  not track, so put such a folder on the exclusion list.
- Empty the trash.
- Remove an unmerged or dirty worktree, or delete a branch.
- Touch shared dependency folders that other worktrees link to.
- Clean global package-manager caches while an agent session runs.
- Touch anything outside the workspace and its temp folders.

## Log row (CSV)

```text
timestamp,kind,path_label,bytes_freed,action,skipped_reason
<iso time>,browser-profile,tmp/profile-x,182000000,deleted,
<iso time>,worktree,worktrees/feature-y,0,skipped,branch not merged
```

# Fake-tree test for the sweep

Prove the sweep removes only what it should before it ever runs on a real tree.

## Build a temp tree with
- an **excluded path** (for example a shared dependency folder);
- a **busy path** (hold a file open in it during the test);
- a **merged, clean worktree** with a `.next/` cache;
- an **unmerged worktree**;
- a **dirty worktree** (an uncommitted change);
- a **symlink** pointing outside the tree;
- a **stale browser profile** whose process is gone.

## Assert after a dry run
- Nothing was removed.
- The plan lists only the stale profile, the cache and the merged clean worktree.

## Assert after `--apply`
- The stale profile and the cache are gone.
- The merged clean worktree is in the test's fake trash folder, not deleted.
- The excluded path, the busy path, the unmerged and dirty worktrees are untouched.
- The symlink target still exists.
- The log has one row per item, each with a kind, a size and a reason.

Point the sweep at a fake trash folder during tests so the real trash is never used.

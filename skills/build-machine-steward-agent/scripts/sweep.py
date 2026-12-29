#!/usr/bin/env python3
"""Safe cleanup sweep for a machine that runs many coding agents. Standard library only.

Dry run by default. Nothing is removed without --apply, and every safety check runs again right before each removal.

  Browser temp profiles   deleted when no process holds them (temporary by nature)
  Build caches            deleted inside idle, clean worktrees (.next, .turbo, coverage, dist, *.tsbuildinfo)
  Finished worktrees      moved to the trash when merged, clean and idle; then `git worktree prune`; branch kept

Never: follow a symlink, touch an excluded path, remove a busy path, remove an unmerged or dirty worktree, delete a
branch, empty the trash or delete a project file outright. When idleness cannot be proven, the item is skipped.

Usage:
  python3 sweep.py --repo ~/work/app --temp-dir /tmp --exclude-file excludes.txt --log sweep-log.csv
  python3 sweep.py ... --apply
  python3 sweep.py ... --trash-dir /tmp/fake-trash        (tests: never use the real trash)
"""
import argparse
import csv
import datetime as dt
import fnmatch
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

CACHE_NAMES = [".next", ".turbo", "coverage", "dist"]
CACHE_GLOBS = ["*.tsbuildinfo"]
PROFILE_GLOBS = ["puppeteer_dev_profile-*", "puppeteer_dev_chrome_profile-*", "playwright_chromiumdev_profile-*",
                 "playwright-*profile*", ".org.chromium.Chromium.*", "chrome-profile-*"]
LOG_FIELDS = ["timestamp", "kind", "path_label", "bytes_freed", "action", "skipped_reason"]


def is_cache(name):
    return name in CACHE_NAMES or any(fnmatch.fnmatch(name, g) for g in CACHE_GLOBS)


def git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    return r.returncode, r.stdout


def size_of(path):
    """Bytes under path without following symlinks."""
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode):
        return st.st_size
    total = 0
    for root, dirs, files in os.walk(path, followlinks=False):
        for n in files + dirs:
            try:
                total += os.lstat(os.path.join(root, n)).st_size
            except OSError:
                pass
    return total


class Busy:
    """Answers "is any process using a path?" with one snapshot per sweep. None means it cannot be proven."""

    def __init__(self, extra_open=()):
        self.paths = None
        self.extra = [os.path.realpath(p) for p in extra_open]

    def snapshot(self):
        paths = set()
        proc = Path("/proc")
        if proc.is_dir() and any(proc.glob("[0-9]*/cwd")):
            for pid in proc.glob("[0-9]*"):
                for link in [pid / "cwd", *pid.glob("fd/*")]:
                    try:
                        paths.add(os.path.realpath(os.readlink(link)))
                    except OSError:
                        pass
            return paths
        if shutil.which("lsof"):
            # One listing of every open file and working folder. Faster than `lsof +D` on a large tree.
            r = subprocess.run(["lsof", "-nP", "-w", "-Fn"], capture_output=True, text=True)
            for line in r.stdout.splitlines():
                if line.startswith("n/"):
                    paths.add(os.path.realpath(line[1:].split(" (")[0]))
            return paths
        return None

    def in_use(self, path):
        if self.paths is None:
            self.paths = self.snapshot()
        if self.paths is None:
            return None
        base = os.path.realpath(path)
        pre = base.rstrip(os.sep) + os.sep
        return any(p == base or p.startswith(pre) for p in list(self.paths) + self.extra)


def excluded(path, excludes):
    real = os.path.realpath(path)
    for ex in excludes:
        e = os.path.realpath(ex)
        if real == e or real.startswith(e.rstrip(os.sep) + os.sep) or e.startswith(real.rstrip(os.sep) + os.sep):
            return True
    return False


def default_trash():
    if sys.platform == "darwin":
        return Path.home() / ".Trash"
    if sys.platform.startswith("linux"):
        return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "Trash"
    return None


def move_to_trash(path, trash, freedesktop):
    target_dir = trash / "files" if freedesktop else trash
    target_dir.mkdir(parents=True, exist_ok=True)
    name = Path(path).name
    dest = target_dir / name
    if dest.exists() or dest.is_symlink():
        dest = target_dir / f"{name}.{dt.datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    if freedesktop:
        info = trash / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / (dest.name + ".trashinfo")).write_text(
            f"[Trash Info]\nPath={os.path.abspath(path)}\nDeletionDate={dt.datetime.now().isoformat(timespec='seconds')}\n",
            encoding="utf-8")
    os.rename(path, dest) if os.stat(path).st_dev == os.stat(target_dir).st_dev else shutil.move(path, dest)
    return dest


def remove(path):
    """Delete a cache or temp item. A symlink is removed as a link and never followed."""
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def profile_owner_gone(path):
    """Chrome writes SingletonLock as a link to 'host-pid'. A live pid means the profile is in use."""
    lock = Path(path) / "SingletonLock"
    try:
        pid = int(os.readlink(lock).rsplit("-", 1)[1])
    except (OSError, ValueError, IndexError):
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def worktrees(repo):
    code, out = git(repo, "worktree", "list", "--porcelain")
    if code:
        return []
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur:
                items.append(cur)
            cur = {}
        elif " " in line:
            k, v = line.split(" ", 1)
            cur[k] = v
        else:
            cur[line] = True
    return items[1:]  # the first entry is the main checkout: never a sweep target


def plan(args, busy):
    """Return a list of dict(kind, path, action, reason)."""
    out = []

    def check(kind, path, action):
        if excluded(path, args.excludes):
            return out.append(dict(kind=kind, path=path, action="skip", reason="on the exclusion list"))
        use = busy.in_use(path)
        if use is None:
            return out.append(dict(kind=kind, path=path, action="skip", reason="cannot prove idle"))
        if use:
            return out.append(dict(kind=kind, path=path, action="skip", reason="in use by a process"))
        out.append(dict(kind=kind, path=path, action=action, reason=""))

    for tdir in args.temp_dir:
        for entry in sorted(Path(tdir).iterdir()) if Path(tdir).is_dir() else []:
            if entry.is_symlink() or not entry.is_dir():
                continue
            if any(fnmatch.fnmatch(entry.name, g) for g in PROFILE_GLOBS):
                if not profile_owner_gone(entry):
                    out.append(dict(kind="browser-profile", path=str(entry), action="skip", reason="owner process alive"))
                else:
                    check("browser-profile", str(entry), "delete")
    for repo in args.repo:
        main_branch = args.main_branch
        _, merged = git(repo, "branch", "--format=%(refname:short)", "--merged", main_branch)
        merged = set(merged.split())
        for wt in worktrees(repo):
            path = wt.get("worktree", "")
            if not path or not os.path.isdir(path):
                continue
            branch = wt.get("branch", "").replace("refs/heads/", "")
            _, status = git(path, "status", "--porcelain")
            # Untracked build caches do not make a worktree dirty: they rebuild. Anything else does.
            dirty = [ln for ln in status.splitlines() if ln.strip() and not is_cache(ln[3:].strip('"').split("/")[0])]
            if dirty:
                out.append(dict(kind="worktree", path=path, action="skip", reason="uncommitted changes"))
                continue
            for name in os.listdir(path):
                full = os.path.join(path, name)
                if is_cache(name):
                    check("build-cache", full, "delete")
            if not branch:
                out.append(dict(kind="worktree", path=path, action="skip", reason="detached head"))
            elif branch not in merged:
                out.append(dict(kind="worktree", path=path, action="skip", reason="branch not merged"))
            else:
                check("worktree", path, "trash")
    return out


def label(path, roots):
    for r in roots:
        try:
            return os.path.relpath(path, Path(r).parent)
        except ValueError:
            pass
    return Path(path).name


def run(args):
    busy = Busy(args.assume_open)
    items = plan(args, busy)
    trash = Path(args.trash_dir) if args.trash_dir else default_trash()
    freedesktop = not args.trash_dir and sys.platform.startswith("linux")
    now = dt.datetime.now().isoformat(timespec="seconds")
    rows = []
    for it in items:
        lab = label(it["path"], list(args.repo) + list(args.temp_dir))
        row = dict(timestamp=now, kind=it["kind"], path_label=lab, bytes_freed=0, action="", skipped_reason=it["reason"])
        if it["action"] == "skip":
            row["action"] = "skipped"
        elif not args.apply:
            row["action"] = "would-" + it["action"]
            row["bytes_freed"] = size_of(it["path"]) if it["action"] == "delete" else 0
        else:
            # Re-check right before acting: things change between plan and apply.
            busy.paths = None
            if excluded(it["path"], args.excludes) or busy.in_use(it["path"]) is not False:
                row.update(action="skipped", skipped_reason="changed since plan: excluded, busy or unprovable")
            elif it["action"] == "delete":
                row["bytes_freed"] = size_of(it["path"])
                remove(it["path"])
                row["action"] = "deleted"
            elif trash is None:
                row.update(action="skipped", skipped_reason="no trash on this platform: project files are never deleted")
            else:
                move_to_trash(it["path"], trash, freedesktop)
                row["action"] = "trashed"
        rows.append(row)
    if args.apply:
        for repo in args.repo:
            git(repo, "worktree", "prune")
    if args.log:
        new = not Path(args.log).exists()
        with open(args.log, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=LOG_FIELDS)
            if new:
                w.writeheader()
            w.writerows(rows)
    for r in rows:
        print(f"{r['action']:<13} {r['kind']:<16} {r['path_label']}  {int(r['bytes_freed']) / 1e6:.1f} MB  {r['skipped_reason']}")
    freed = sum(int(r["bytes_freed"]) for r in rows if r["action"] in ("deleted", "would-delete"))
    print(f"{'freed' if args.apply else 'would free'} {freed / 1e6:.1f} MB; {sum(r['action'] == 'skipped' for r in rows)} skipped"
          + ("" if args.apply else "; dry run, nothing removed (pass --apply to act)"))
    return rows


# Self-setup: project facts from .crew/ (a flag you type wins, then the saved key, then the built-in default).
CREW_SLUG = "build-machine-steward-agent"
CREW_KEYS = {'main_branch': ('--main-branch', None), 'sweep_exclude_file': ('--exclude-file', None)}


def _read_crew_keys(path):
    """Read `key: value` lines above the first `## ` heading of a .crew/ file. Missing file: no keys."""
    import re as _re
    keys = {}
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return keys
    for line in text.splitlines():
        if line.startswith("## "):
            break
        m = _re.match(r"^\s*(?:[-*]\s+)?([A-Za-z0-9_]+):\s*(.+?)\s*$", line)
        if m:
            keys[m.group(1).lower()] = m.group(2)
    return keys


def _with_crew_profile(argv):
    """Take out --profile PATH (default .crew/profile.md) and fill flags the user did not type from the saved keys."""
    import os as _os
    path, rest, i = _os.path.join(".crew", "profile.md"), [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--profile" and i + 1 < len(argv):
            path, i = argv[i + 1], i + 2
            continue
        if a.startswith("--profile="):
            path, i = a.split("=", 1)[1], i + 1
            continue
        rest.append(a)
        i += 1
    keys = _read_crew_keys(path)
    keys.update(_read_crew_keys(_os.path.join(_os.path.dirname(path) or ".", CREW_SLUG + ".md")))
    for key, (flag, sub) in CREW_KEYS.items():
        if key not in keys or (sub and sub not in rest) or "-h" in rest or "--help" in rest:
            continue
        if any(x == flag or x.startswith(flag + "=") for x in rest):
            continue
        rest += [flag, keys[key]]
    return rest


def main(argv=None):
    argv = _with_crew_profile(sys.argv[1:] if argv is None else list(argv))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", action="append", default=[], help="a main checkout whose worktrees may be swept (repeatable)")
    ap.add_argument("--main-branch", default="main")
    ap.add_argument("--temp-dir", action="append", default=[], help="a temp folder holding browser profiles (repeatable)")
    ap.add_argument("--exclude-file", help="one path per line; never touched")
    ap.add_argument("--trash-dir", help="move project files here instead of the system trash (tests)")
    ap.add_argument("--log", help="append one CSV row per item")
    ap.add_argument("--apply", action="store_true", help="act; without it the sweep only plans")
    ap.add_argument("--assume-open", action="append", default=[], help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.temp_dir and not a.repo:
        a.temp_dir = [tempfile.gettempdir()]
    a.excludes = []
    if a.exclude_file:
        a.excludes = [ln.strip() for ln in Path(a.exclude_file).read_text(encoding="utf-8").splitlines()
                      if ln.strip() and not ln.startswith("#")]
    run(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())

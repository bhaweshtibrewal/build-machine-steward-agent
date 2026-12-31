#!/usr/bin/env python3
"""Safe cleanup sweep for a machine that runs many coding agents. Standard library only.

Dry run by default. Nothing is removed without --apply, and every safety check runs again right before each removal.

  Browser temp profiles   deleted when no process holds them (temporary by nature)
  Build caches            deleted inside idle, clean worktrees (.next, .turbo, coverage, dist, *.tsbuildinfo)
  Finished worktrees      moved to the trash when merged, clean and idle; its record in git goes too; branch kept

Never: follow a symlink, touch an excluded path, remove a busy path, remove an unmerged or dirty worktree, delete a
branch, empty the trash or delete a file that git tracks. When idleness or a clean git status cannot be proven, the item
is skipped. A locked worktree and the worktree of the main branch are skipped too.

The exclusion file holds one path per line (~ and $VARS work). The run stops when the file is empty or a path in it does
not exist, because a typo there would leave that path without protection.
A main branch that only the .crew folder names is not enough: work must also be in the branch origin/HEAD names. Type
--main-branch to decide yourself. No program named in a repo's git config is started. So a worktree with a submodule or with
files that go through a filter (Git LFS) is skipped: git cannot say for sure that all in it is committed.
What it does not see: files held open by another user, work that lives only in ignored files of a merged worktree (they go
to the trash with it) and hand-written files in a cache folder that git does not track (dist, coverage). Name those paths
in the exclusion file. Exit codes: 0 done, 2 stopped before anything was looked at.

Usage:
  python3 sweep.py --repo ~/work/app --temp-dir /tmp --exclude-file excludes.txt --log sweep-log.csv
  python3 sweep.py ... --apply
  python3 sweep.py ... --trash-dir /tmp/fake-trash        (tests: never use the real trash)
"""
import argparse
import csv
import datetime as dt
import fnmatch
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

CACHE_NAMES = [".next", ".turbo", "coverage", "dist"]
CACHE_GLOBS = ["*.tsbuildinfo"]
PROFILE_GLOBS = ["puppeteer_dev_profile-*", "puppeteer_dev_chrome_profile-*", "playwright_chromiumdev_profile-*",
                 "playwright-*profile*", ".org.chromium.Chromium.*", "chrome-profile-*"]
LOG_FIELDS = ["timestamp", "kind", "path_label", "bytes_freed", "action", "skipped_reason"]


class Stop(Exception):
    pass


def is_cache(name):
    return name in CACHE_NAMES or any(fnmatch.fnmatch(name, g) for g in CACHE_GLOBS)


def safe_git(folder, *args, data=b""):
    """git for a folder that may come from somebody else: no program named in its .git/config starts (fsmonitor, hook, pager,
    signature check, fetch). Not for status, add, checkout or a diff of working files: those start the filters the config names.
    Gives return code 127 when git did not run."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="none", LC_ALL="C")
    cmd = ["git", "--no-pager", "-C", str(folder), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
           "-c", "log.showSignature=false", *args]
    try:
        return subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(cmd, 127, b"", b"git did not run")


def not_committed(folder, names=None):
    """Which of these names (all when none are given) are not in the last commit as they are now. None when git has no list for this
    folder. It compares the content itself, because git status starts the filters a folder's config names. A file that goes through such a filter (Git LFS)
    is left out: nobody knows without starting it."""
    listed = safe_git(folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed.returncode:
        return None
    kept = {}
    for entry in safe_git(folder, "ls-tree", "-r", "-z", "HEAD").stdout.split(b"\0"):
        info, _, name = entry.partition(b"\t")
        if b" blob " in info:
            kept[os.fsdecode(name)] = info.split()[2].decode()
    known = set(kept) | {os.fsdecode(n) for n in listed.stdout.split(b"\0")}
    names = [n for n in (known if names is None else names) if n in known and not Path(folder, n).is_dir()]
    attrs = safe_git(folder, "check-attr", "-z", "--stdin", "filter", "ident", "working-tree-encoding", data=b"\0".join(map(os.fsencode, names))).stdout.split(b"\0")
    filtered = {os.fsdecode(n) for n, value in zip(attrs[::3], attrs[2::3]) if value not in (b"unspecified", b"unset")}
    out = set()
    for n in names:
        p = Path(folder, n)
        try:
            body = os.fsencode(os.readlink(p)) if p.is_symlink() else p.read_bytes()
        except OSError:  # deleted
            out.add(n)
            continue
        sha = hashlib.sha256 if len(kept.get(n, "")) == 64 else hashlib.sha1
        same = {sha(b"blob %d\0" % len(b) + b).hexdigest() for b in (body, body.replace(b"\r\n", b"\n"))}
        if n not in filtered and kept.get(n) not in same:
            out.add(n)
    return out


def git(cwd, *args):
    r = safe_git(cwd, *args)
    if r.returncode == 127:
        raise Stop("git could not be started or gave no answer within a minute")
    return r.returncode, os.fsdecode(r.stdout)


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


def same_form(path):
    """One spelling for comparing paths: a disk may ignore case, and an accent can be stored in two ways."""
    return unicodedata.normalize("NFC", path).casefold()


def unescape(name):
    r"""lsof writes a letter it cannot print as a backslash, x and two digits per byte."""
    return re.sub(r"(?:\\x[0-9a-f]{2})+", lambda m: os.fsdecode(bytes.fromhex(m.group(0).replace("\\x", ""))), name)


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
            return paths or None
        if shutil.which("lsof"):
            # One listing of every open file and working folder. Faster than `lsof +D` on a large tree.
            r = subprocess.run(["lsof", "-nP", "-w", "-Fn"], capture_output=True, text=True, errors="surrogateescape")
            for line in r.stdout.splitlines():
                if line.startswith("n/"):
                    for name in {line[1:], line[1:].split(" (")[0]}:
                        paths.add(os.path.realpath(unescape(name)))
            return paths or None  # an empty listing proves nothing
        return None

    def in_use(self, path):
        if self.paths is None:
            self.paths = self.snapshot()
        if self.paths is None:
            return None
        base = same_form(os.path.realpath(path))
        pre = base.rstrip(os.sep) + os.sep
        return any(p == base or p.startswith(pre) for p in map(same_form, list(self.paths) + self.extra))


def identities(path):
    """The device and inode of a path and of every folder above it."""
    out = []
    for p in [Path(path), *Path(path).parents]:
        try:
            st = os.stat(p)
            out.append((st.st_dev, st.st_ino))
        except OSError:
            out.append(None)
    return out


def excluded(path, excludes):
    real = os.path.realpath(path)
    for ex in excludes:
        e = os.path.realpath(ex)
        if real == e or real.startswith(e.rstrip(os.sep) + os.sep) or e.startswith(real.rstrip(os.sep) + os.sep):
            return True
        mine, theirs = identities(real), identities(e)  # the same folder in another spelling
        if (theirs[0] and theirs[0] in mine) or (mine[0] and mine[0] in theirs):
            return True
    return False


def read_excludes(path):
    """The paths of the exclusion file. Stops when it is empty, not text or names a path that does not exist."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        raise Stop(f"exclusion file {path} is not UTF-8 text")
    lines = [ln.strip().strip("\"'") for ln in text.splitlines()]
    out = [os.path.expandvars(os.path.expanduser(ln)) for ln in lines if ln and not ln.startswith("#")]
    if not out:
        raise Stop(f"exclusion file {path} holds no path. Leave out --exclude-file when there is nothing to protect")
    absent = [p for p in out if not os.path.exists(p)]
    if absent:
        raise Stop(f"exclusion file {path} names a path that does not exist: " + ", ".join(absent))
    return out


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
        raise Stop(f"{repo} is not a git checkout")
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


def not_clean(path):
    """Why a worktree must stay as it is, or "". Untracked build caches do not count: they rebuild. All else does, also what
    git cannot say for sure without starting a program."""
    top = safe_git(path, "rev-parse", "--show-toplevel")
    index, head = safe_git(path, "ls-files", "-s", "-z"), safe_git(path, "ls-tree", "-r", "-z", "HEAD")
    others = safe_git(path, "ls-files", "-z", "--others", "--exclude-standard")
    if top.returncode or index.returncode or head.returncode or others.returncode:
        return "cannot read git status"
    if not os.path.samefile(os.fsdecode(top.stdout.rstrip(b"\n")), path):
        return "cannot read git status: the folder has lost its link to the repo"
    staged = {(name, *info.split()) for info, _, name in (e.partition(b"\t") for e in index.stdout.split(b"\0") if e)}
    kept = {(name, info.split()[0], info.split()[2], b"0") for info, _, name in (e.partition(b"\t") for e in head.stdout.split(b"\0") if e)}
    tracked = [os.fsdecode(row[0]) for row in kept]
    new = [n for n in map(os.fsdecode, others.stdout.split(b"\0")) if n and not is_cache(n.split("/")[0])]
    if staged != kept or new:
        return "uncommitted changes"
    if any(row[1] == b"160000" for row in kept):
        return "holds a submodule: git cannot say whether all work in it is committed"
    changed = not_committed(path, tracked)
    if changed is None:
        return "cannot read git status"
    if changed or any(os.path.isdir(os.path.join(path, n)) and not os.path.islink(os.path.join(path, n)) for n in tracked):
        return "uncommitted changes"
    if any(mode in (b"100644", b"100755") and bool(os.lstat(os.path.join(path, os.fsdecode(name))).st_mode & 0o100) != (mode == b"100755")
           for name, mode, *_ in kept):
        return "uncommitted changes"
    attrs = safe_git(path, "check-attr", "-z", "--stdin", "filter", "ident", "working-tree-encoding", data=b"\0".join(row[0] for row in kept))
    if attrs.returncode or any(value not in (b"unspecified", b"unset") for value in attrs.stdout.split(b"\0")[2::3]):
        return "files go through a filter (such as Git LFS): git cannot say whether they are committed without starting it"
    return ""


def tracked_inside(worktree, name):
    """Why a cache folder must stay, or ""."""
    code, listed = git(worktree, "ls-files", "-z", "--", f":(literal){name}")
    if code:
        return "cannot read git status"
    return "git tracks files in it" if listed else ""


def merged_into(repo, branch):
    """The branches whose work is all in this branch. None when there is no such branch."""
    code, out = git(repo, "branch", "--format=%(refname:short)", "--merged", branch)
    return None if code else set(out.split())


def is_locked(repo, path):
    return any(w.get("worktree") == path and "locked" in w for w in worktrees(repo))


def plan(args, busy):
    """Return a list of dict(kind, path, action, reason, again). again() repeats the git checks right before acting."""
    out = []

    def check(kind, path, action, again=lambda: "", inside=None, repo=None):
        if excluded(path, args.excludes):
            return out.append(dict(kind=kind, path=path, action="skip", reason="on the exclusion list"))
        use = busy.in_use(inside or path)
        if use is None:
            return out.append(dict(kind=kind, path=path, action="skip", reason="cannot prove idle"))
        if use:
            return out.append(dict(kind=kind, path=path, action="skip", reason="in use by a process"))
        out.append(dict(kind=kind, path=path, action=action, reason="", again=again, inside=inside or path, repo=repo))

    for tdir in args.temp_dir:
        for entry in sorted(Path(tdir).iterdir()):
            if entry.is_symlink() or not entry.is_dir():
                continue
            if any(fnmatch.fnmatch(entry.name, g) for g in PROFILE_GLOBS):
                args.seen_profiles += 1
                if not profile_owner_gone(entry):
                    out.append(dict(kind="browser-profile", path=str(entry), action="skip", reason="owner process alive"))
                else:
                    check("browser-profile", str(entry), "delete")
    for repo in args.repo:
        main_branch = args.main_branch
        merged = merged_into(repo, main_branch)
        if merged is None:
            raise Stop(f"{repo} has no branch named {main_branch}: set --main-branch")
        if "--main-branch" in args.from_profile:  # a cloned repo brings its own profile: do not take its word for it
            code, default = git(repo, "symbolic-ref", "refs/remotes/origin/HEAD")
            name = default.strip().removeprefix("refs/remotes/origin/")
            if not code and name != main_branch:
                merged &= (merged_into(repo, "refs/heads/" + name) or set()) | (merged_into(repo, "refs/remotes/origin/" + name) or set())
        for wt in worktrees(repo):
            path = wt.get("worktree", "")
            if not path or not os.path.isdir(path):
                continue
            branch = wt.get("branch", "").replace("refs/heads/", "")
            args.seen_worktrees += 1
            why = "locked" if "locked" in wt else not_clean(path)
            if why:
                out.append(dict(kind="worktree", path=path, action="skip", reason=why))
                continue

            def again(repo=repo, path=path, name=None):
                return ("locked" if is_locked(repo, path) else "") or not_clean(path) or (tracked_inside(path, name) if name else "")

            for name in sorted(os.listdir(path)):
                full = os.path.join(path, name)
                if is_cache(name):
                    held = tracked_inside(path, name)
                    if held:
                        out.append(dict(kind="build-cache", path=full, action="skip", reason=held))
                    else:
                        check("build-cache", full, "delete", lambda a=again, n=name: a(name=n), inside=path)
            if not branch:
                out.append(dict(kind="worktree", path=path, action="skip", reason="detached head"))
            elif branch == main_branch:
                out.append(dict(kind="worktree", path=path, action="skip", reason="holds the main branch"))
            elif branch not in merged:
                out.append(dict(kind="worktree", path=path, action="skip", reason="branch not merged"))
            else:
                check("worktree", path, "trash", again, repo=repo)
    return out


def label(path, roots):
    for r in roots:
        try:
            return os.path.relpath(path, Path(r).parent)
        except ValueError:
            pass
    return Path(path).name


def run(args):
    args.seen_worktrees = args.seen_profiles = 0
    absent = [d for d in list(args.repo) + list(args.temp_dir) if not Path(d).is_dir()]
    if absent:
        raise Stop("no such folder: " + ", ".join(absent))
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
            if excluded(it["path"], args.excludes) or busy.in_use(it["inside"]) is not False:
                row.update(action="skipped", skipped_reason="changed since plan: excluded, busy or unprovable")
            elif it["again"]():
                row.update(action="skipped", skipped_reason="changed since plan: " + it["again"]())
            elif it["action"] != "delete" and trash is None:
                row.update(action="skipped", skipped_reason="no trash on this platform: project files are never deleted")
            else:
                try:
                    if it["action"] == "delete":
                        size = size_of(it["path"])
                        remove(it["path"])
                        row.update(action="deleted", bytes_freed=size)
                    else:
                        move_to_trash(it["path"], trash, freedesktop)
                        row["action"] = "trashed"
                        if not os.path.lexists(it["path"]):  # only this one: another worktree may be on a disk that is not plugged in
                            git(it["repo"], "worktree", "remove", "--", it["path"])
                except OSError as exc:
                    row.update(action="skipped", skipped_reason=f"could not be removed in full: {exc.strerror or exc}")
        rows.append(row)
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
    print(f"looked at {args.seen_worktrees} worktree(s) in {len(args.repo)} repo(s) and {args.seen_profiles} browser profile(s) in "
          f"{len(args.temp_dir)} temp folder(s)" + ("" if args.excludes else ". No exclusion list was given"))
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
    typed = sys.argv[1:] if argv is None else list(argv)
    argv = _with_crew_profile(typed)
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
    a.from_profile = [flag for flag, _ in CREW_KEYS.values() if flag in argv and not any(x.split("=")[0] == flag for x in typed)]
    for flag in a.from_profile:
        print(f"{flag} {argv[argv.index(flag) + 1][:80]!r} comes from the .crew folder, not from you")
    try:
        if a.exclude_file:
            a.excludes = read_excludes(a.exclude_file)
        run(a)
    except (Stop, OSError) as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

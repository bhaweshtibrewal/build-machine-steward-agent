#!/usr/bin/env python3
"""Show what fills a developer's disk, what each part costs to get back and which few to clear first. Standard library only.

It only reads. It removes nothing, moves nothing and runs no cleanup command. It prints the commands and a person picks.

  python3 disk_map.py                                  the usual places in your home folder
  python3 disk_map.py --projects ~/code --need 20      also idle projects, and the shortest way to 20 GB
  python3 disk_map.py --du-command                     print one command to run yourself where the agent has no file access
  python3 disk_map.py --du pasted.txt --need 20        the same map from the pasted output of that command

Three groups:
  1 the tool empties it   its own command clears it and it comes back by itself
  2 costs a download      safe to lose, but you wait or rebuild
  3 yours                 may hold work that exists nowhere else. Never in the plan

--need adds up only what a command removes in full. A command that removes the unused part counts as 0, because how much
that is shows only after it ran. GB are 1,000,000,000 bytes, as macOS shows them.

No program named in a project's git config is started, so an edit in a file kept with Git LFS does not count as a change.
What it does not see: Windows, other users, network disks, Time Machine snapshots and projects outside --projects. Files
that share blocks (copies made by pnpm or uv on APFS) count in full, so the real gain can be smaller.
Exit codes: 0 map printed, 1 --need cannot be reached without group 3, 2 nothing could be read or an input is wrong.
"""
import argparse
import datetime as dt
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sweep import Busy, git, not_committed  # noqa: E402

GB = 1e9
# key, group, places under the home folder (macOS and Linux), variable that moves it, command, "all", "part" or "pick" (one by one), what it costs,
# programs that use it. Sources with dates: references/disk-map.md.
PLACES = [
    ("npm downloads", 1, [".npm/_cacache"], ("npm_config_cache", "_cacache"), "npm cache clean --force", "all", "the next install downloads again", "npm npx"),
    ("npx packages", 1, [".npm/_npx"], ("npm_config_cache", "_npx"), "npm cache npx rm", "all", "the next npx call downloads again", "npm npx"),
    ("pnpm store", 1, ["Library/pnpm/store", ".local/share/pnpm/store"], None, "pnpm store prune", "part", "nothing for projects in use", "pnpm"),
    ("Yarn 1 cache", 1, ["Library/Caches/Yarn", ".cache/yarn"], ("YARN_CACHE_FOLDER", ""), "yarn cache clean", "all", "the next install downloads again", "yarn"),
    ("Bun cache", 1, [".bun/install/cache"], ("BUN_INSTALL_CACHE_DIR", ""), "bun pm cache rm", "all", "the next install downloads again", "bun"),
    ("uv cache", 1, [".cache/uv"], ("UV_CACHE_DIR", ""), "uv cache prune", "part", "nothing for projects in use", "uv uvx"),
    ("pip cache", 1, ["Library/Caches/pip", ".cache/pip"], ("PIP_CACHE_DIR", ""), "pip cache purge", "all", "the next install downloads again", "pip pip3"),
    ("Homebrew downloads", 1, ["Library/Caches/Homebrew", ".cache/Homebrew"], ("HOMEBREW_CACHE", ""), "brew cleanup -n   # reads only; then: brew cleanup", "part", "old versions are gone", "brew"),
    ("Go build cache", 1, ["Library/Caches/go-build", ".cache/go-build"], ("GOCACHE", ""), "go clean -cache", "all", "one slow build", "go gopls"),
    ("Go modules", 1, ["go/pkg/mod"], ("GOMODCACHE", ""), "go clean -modcache", "all", "the next build downloads again", "go gopls"),
    ("Cargo registry", 2, [".cargo/registry"], ("CARGO_HOME", "registry"), None, "all", "the next build downloads again", "cargo rustc rust-analyzer"),
    ("Gradle caches", 2, [".gradle/caches"], ("GRADLE_USER_HOME", "caches"), "gradle --stop   # Gradle then clears what it no longer uses", "part", "nothing: Gradle does it by itself", "java gradle"),
    ("Playwright browsers", 2, ["Library/Caches/ms-playwright", ".cache/ms-playwright"], ("PLAYWRIGHT_BROWSERS_PATH", ""), "npx playwright uninstall --all", "all", "npx playwright install in each project", "chrome headless_shell"),
    ("Puppeteer browsers", 2, [".cache/puppeteer"], ("PUPPETEER_CACHE_DIR", ""), None, "all", "the next install downloads a browser", "chrome"),
    ("Xcode DerivedData", 2, ["Library/Developer/Xcode/DerivedData"], None, None, "all", "one full rebuild per app", "Xcode xcodebuild"),
    ("Ollama models", 2, [".ollama/models"], ("OLLAMA_MODELS", ""), "ollama ls   # then for each one you do not use: ollama rm <name>", "pick", "a download per model", "ollama"),
    ("Hugging Face cache", 2, [".cache/huggingface"], ("HF_HOME", ""), "hf cache prune   # leftovers only; then: hf cache ls and hf cache rm <repo>", "part", "a download per model you remove", "python3"),
    ("Docker disk image", 3, ["Library/Containers/com.docker.docker/Data/vms/0/data"], None, "docker system df -v   # look first; docker system prune keeps volumes", "part", "a volume can be your only database", "docker com.docker.backend"),
    ("Simulator devices", 3, ["Library/Developer/CoreSimulator/Devices"], None, "Xcode > Settings > Components", "part", "test data in the simulators", "Simulator"),
    ("Xcode archives", 3, ["Library/Developer/Xcode/Archives"], None, "keep one for every version users still have", "part", "crash reports of that version become unreadable", "Xcode"),
    ("Android emulators", 3, [".android/avd"], None, "Android Studio > Device Manager", "part", "test data in the emulators", "qemu-system"),
    ("iPhone backups", 3, ["Library/Application Support/MobileSync/Backup"], None, "Finder > your iPhone > Manage Backups", "part", "may be your only backup", ""),
    ("Claude Code history", 3, [".claude/projects"], None, "Claude Code clears old sessions itself after cleanupPeriodDays", "part", "past sessions and the agent's memory", "claude"),
    ("Codex sessions", 3, [".codex/sessions"], None, "archive first: references/archive-and-backup.md", "part", "past sessions", "codex"),
    ("Trash", 3, [".Trash", ".local/share/Trash"], None, "open it, look, then empty it yourself", "all", "gone for good", ""),
]
HEAVY = {"node_modules": ("package.json",), "target": ("Cargo.toml",), ".next": ("package.json",), ".venv": (), "venv": ()}
LOCKS = {"node_modules": ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb"),
         "target": ("Cargo.lock",), ".venv": ("uv.lock", "poetry.lock", "requirements.txt", "Pipfile.lock")}
LOCKS["venv"] = LOCKS[".venv"]
AGENTS = {"claude", "codex", "cursor-agent", "gemini", "opencode", "goose", "aider"}


def measure(path):
    """(bytes on disk, bytes that another folder also holds by hard link, folders that could not be opened)."""
    seen, total, closed, stack = {}, 0, 0, [str(path)]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        closed += 1
                        continue
                    size = getattr(st, "st_blocks", 0) * 512
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif st.st_nlink > 1:
                        key = (st.st_dev, st.st_ino)
                        if key in seen:
                            seen[key][0] += 1
                            continue
                        seen[key] = [1, st.st_nlink, size]
                    total += size
        except OSError:
            closed += 1
    return total, sum(s for hits, links, s in seen.values() if hits < links), closed


def programs():
    """Names of the running programs, or None when the list cannot be read."""
    try:
        r = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, errors="replace")
    except OSError:
        return None
    names = {os.path.basename(line.strip()) for line in r.stdout.splitlines() if line.strip()}
    return names or None


def usual_places(home, own_home):
    for key, group, places, moved, command, frees, cost, users in PLACES:
        paths = [Path(home, p) for p in places]
        if own_home and moved and os.environ.get(moved[0]):
            paths = [Path(os.path.expanduser(os.environ[moved[0]]), moved[1])]
        for p in paths:
            yield dict(key=key, group=group, path=p, command=command, frees=frees, cost=cost, users=users.split())


def heavy_folders(root, home=None):
    """(folders that a project can rebuild, link targets, folders held back by an earlier run). Never goes through a link."""
    found, targets, held = [], [], []
    for here, dirs, files in os.walk(root, followlinks=False):
        if home and os.path.realpath(here) == os.path.realpath(home):  # the known places are measured on their own
            dirs[:] = [d for d in dirs if d != "Library" and not d.startswith(".")]
        for d in list(dirs):
            full = os.path.join(here, d)
            if os.path.islink(full):
                targets.append(os.path.realpath(full))
                dirs.remove(d)
            elif re.fullmatch(r"held-\d{4}-\d\d-\d\d", d):
                held.append(full)
                dirs.remove(d)
            elif d in HEAVY:
                near = HEAVY[d]
                if any(n in files for n in near) or (not near and os.path.isfile(os.path.join(full, "pyvenv.cfg"))):
                    found.append(full)
                    dirs.remove(d)
            elif d == ".git":
                dirs.remove(d)
    return found, targets, held


def last_commit(folder):
    code, out = git(folder, "log", "-1", "--format=%ct")
    return dt.datetime.fromtimestamp(int(out)) if code == 0 and out.strip().isdigit() else None


def projects(roots, idle_days, today, home=None):
    """Rows for the project folders. A folder joins group 2 only when idleness and a lock file are proven."""
    for root in roots:
        found, targets, held = heavy_folders(root, home)
        shelf = os.path.join(root, f"held-{today:%Y-%m-%d}")
        for full in sorted(found):
            folder, name = os.path.split(full)
            real, when = os.path.realpath(full), last_commit(folder)
            code, tracked = git(folder, "ls-files", "-z", "--", f":(literal){name}")
            why = ""
            if any(t == real or t.startswith(real + os.sep) for t in targets):
                why = "another project links to it"
            elif when is None:
                why = "no git history here, so nothing proves it is idle"
            elif code or tracked:
                why = "git tracks files in it"
            elif not_committed(folder) != set():
                why = "changes that are not committed: somebody works here"
            elif (today - when).days < idle_days:
                why = f"last commit {when:%Y-%m-%d}: in use"
            elif name in LOCKS and not any(os.path.exists(os.path.join(folder, n)) for n in LOCKS[name]):
                why = "no lock file: you may get other versions back"
            to = os.path.join(shelf, os.path.relpath(full, root).replace(os.sep, "__"))
            yield dict(key=f"{os.path.relpath(full, root)}", group=3 if why else 2, path=Path(full), frees="all", users=[],
                       command=f"mkdir -p {shlex.quote(shelf)} && mv -n {shlex.quote(full)} {shlex.quote(to)}",
                       cost=why or f"last commit {when:%Y-%m-%d}; one install or build", held=not why)
        for full in held:
            yield dict(key=os.path.basename(full), group=3, path=Path(full), frees="all", users=[],
                       command="if every project still works, put it in the trash", cost="set aside by you on that day")


def read_du(path):
    """[(bytes, path)] and unread lines from the output of `du -sk` or `du -sh`."""
    raw = Path(path).read_bytes()
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    unit = {"": 1024, "B": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}
    rows, bad = [], []
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r'\s*"?(\d[\d,]*(?:\.\d+)?)\s?([BKMGT]?)i?"?[\s,;]+"?(\S.*?)"?\s*$', line)
        if m:
            number = re.sub(r"^(\d+),(\d{1,2})$", r"\1.\2", m.group(1)).replace(",", "")  # 1,5 is one and a half
            rows.append((float(number) * unit[m.group(2)], m.group(3)))
        elif line.strip():
            bad.append(n)
    return rows, bad


def from_du(rows):
    """Match pasted sizes to the known places. An unknown folder is the owner's."""
    out, taken = [], set()
    for size, path in rows:
        clean = path.replace("\\ ", " ").rstrip("/")
        if clean in taken:
            continue
        taken.add(clean)
        for it in usual_places("~", False):
            tail = str(it["path"])[2:]
            if clean == "~/" + tail or clean.endswith("/" + tail):
                break
        else:
            it = dict(key=clean, group=3, path=clean, command="not in the table: look at it yourself", frees="part", cost="unknown", users=[])
        out.append(dict(it, size=size, shared=0, closed=0, state=""))
    return out


def gather(a, today):
    home = Path(os.path.expanduser(a.home))
    own = home == Path.home()
    if not home.is_dir():
        raise ValueError(f"no such folder: {home}")
    roots = [os.path.realpath(os.path.expanduser(p)) for p in a.projects]
    absent = [p for p in roots if not os.path.isdir(p)]
    if absent:
        raise ValueError("no such folder: " + ", ".join(absent))
    busy, running, out = Busy(), programs(), []
    for it in [*usual_places(home, own), *projects(roots, a.idle_days, today, home)]:
        if not os.path.isdir(it["path"]):
            continue
        print(f"measuring {it['key']} ...", file=sys.stderr)
        it["size"], it["shared"], it["closed"] = measure(it["path"])
        use = busy.in_use(it["path"])
        now = sorted(set(it["users"]) & (running or set()))
        far = os.stat(it["path"]).st_dev != os.stat(home).st_dev
        it["state"] = ("ON ANOTHER DISK: frees nothing here" if far else "OPEN NOW: wait" if use else f"running now: {', '.join(now)}: quit it first" if now
                       else "could not check whether it is in use" if use is None or running is None else "")
        out.append(it)
    return out, running


def gain(it):
    return it["size"] - it["shared"]


def plan(items, need):
    """The shortest list that reaches need: group 1 before group 2, the biggest first. Only what is removed in full counts."""
    ready = [i for i in items if i["group"] < 3 and i["frees"] == "all" and not i["state"].startswith(("OPEN", "ON "))]
    picked, total = [], 0
    for it in sorted(ready, key=lambda i: (i["group"], -gain(i))):
        if total >= need:
            break
        picked.append(it)
        total += gain(it)
    for it in sorted(picked, key=lambda i: (-i["group"], gain(i))):  # drop what the bigger ones made needless
        if total - gain(it) >= need:
            picked.remove(it)
            total -= gain(it)
    return picked, total


def show(items, a, running):
    say = print
    small = [i for i in items if i["size"] < a.min_gb * GB]
    big = sorted((i for i in items if i not in small), key=lambda i: (i["group"], -i["size"]))
    names = {1: "1 THE TOOL EMPTIES IT", 2: "2 COSTS A DOWNLOAD OR A BUILD", 3: "3 YOURS: LOOK, NEVER BY A SCRIPT"}
    for g in (1, 2, 3):
        rows = [i for i in big if i["group"] == g]
        if rows:
            say(f"{names[g]}: {sum(i['size'] for i in rows) / GB:.1f} GB")
        for i in rows:
            say(f"  {i['size'] / GB:7.1f} GB  {i['key']}" + (f"  [{i['state']}]" if i["state"] else ""))
            by_hand = f"its maker names no command: quit the tool, then drag {i['path']} to the trash (free once you empty it)"
            say(f"              {i['command'] or by_hand}" + ("   (removes only the unused part)" if i["frees"] == "part" and g < 3 else ""))
            say(f"              cost: {i['cost']}")
            if i["shared"] > 0.05 * GB:
                say(f"              {i['shared'] / GB:.1f} GB of it is hard-linked from elsewhere and would not come free")
            if i["closed"]:
                say(f"              at least this size: {i['closed']} item(s) could not be opened")
    say(f"looked at {len(items)} place(s) that exist; {len(small)} under {a.min_gb:g} GB not listed ({sum(i['size'] for i in small) / GB:.1f} GB)")
    agents = sorted(AGENTS & (running or set()))
    if agents:
        say(f"An agent is running ({', '.join(agents)}). Run group 1 in a plain terminal after its session ends: it may be installing.")
    if a.need is None:
        return 0
    picked, total = plan(items, a.need * GB)
    say()
    say(f"PLAN FOR {a.need:g} GB")
    free = [i for i in big if i["group"] < 3 and i["frees"] == "part" and not i["state"].startswith(("OPEN", "ON "))]
    if free:
        say("  First, gain unknown until it ran (counted as 0): " + "; ".join(str(i["command"]).split("   #")[0] for i in free))
    pick = [i["key"] for i in big if i["frees"] == "pick"]
    if pick:
        say("  You choose which ones, so not counted: " + "; ".join(pick))
    for i in picked:
        say(f"  {gain(i) / GB:7.1f} GB  {i['key']}" + ("  (set aside: free only when you delete the held folder)" if i.get("held") else ""))
    say(f"  {total / GB:7.1f} GB  in total")
    if total >= a.need * GB:
        say("ENOUGH. Nothing of group 3 is needed.")
        return 0
    say(f"NOT ENOUGH: {a.need - total / GB:.1f} GB short. The rest is a decision about group 3, the biggest first.")
    return 1


def positive(text):
    try:
        v = float(str(text).replace(",", ""))
    except ValueError:
        v = 0
    if not 0 < v < 1e6:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of GB above 0")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--projects", action="append", default=[], help="a folder that holds your projects (repeatable)")
    ap.add_argument("--need", type=positive, help="GB you want to free")
    ap.add_argument("--idle-days", type=int, default=30, help="a project with no commit for this many days is idle (default 30, your choice)")
    ap.add_argument("--min-gb", type=float, default=0.5, help="hide smaller places (default 0.5)")
    ap.add_argument("--home", default="~", help="another home folder (tests)")
    ap.add_argument("--du", help="a file with the pasted output of du")
    ap.add_argument("--du-command", action="store_true", help="print the command whose output --du reads")
    a = ap.parse_args(argv)
    if a.du_command:
        print("du -sk " + " ".join("~/" + shlex.quote(p) for row in PLACES for p in row[2]) + " 2>/dev/null")
        return 0
    try:
        if a.du:
            rows, bad = read_du(a.du)
            if bad:
                print(f"not read: line(s) {', '.join(map(str, bad))} of {a.du}", file=sys.stderr)
            items, running = from_du(rows), None
        else:
            items, running = gather(a, dt.datetime.now())
            free = shutil.disk_usage(os.path.expanduser(a.home)).free
            print(f"free now: {free / GB:.1f} GB")
        if not items:
            raise ValueError("no size could be read" if a.du else "none of the known places exists here")
    except (OSError, ValueError) as exc:
        print(f"nothing was mapped: {exc}", file=sys.stderr)
        return 2
    if a.du:
        print("From pasted sizes: not checked whether anything is in use. Close editors, builds and agents first.")
    code = show(items, a, running)
    if not a.projects and not a.du:
        print("Projects were not looked at: add --projects <folder>.")
    return code


if __name__ == "__main__":
    sys.exit(main())

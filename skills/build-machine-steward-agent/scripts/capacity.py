#!/usr/bin/env python3
"""Print how many new builders this machine can take now. Standard library only.

N is the smallest of four limits (defaults from references/capacity-formula.md, all tunable):
  CPU     cores minus the 1-minute load average, rounded down
  Memory  (free GB minus a reserve) divided by memory per builder
  Disk    0 below the floor; above it, 1 builder per GB step over the floor
  Cap     a fixed ceiling

Usage:
  python3 capacity.py                      one line: builders this machine can take now: N (bound by <limit>)
  python3 capacity.py --json               the same figures as JSON
  python3 capacity.py --per-builder-gb 3.5 --cap 6 --path /work

What it does not see: swap in use, the graphics card and what a running builder is about to take. A limit that cannot be
read on this platform is named as not checked and does not lower the number.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

GB = 1024 ** 3


def free_memory_gb():
    """Available memory in GB, or None when it cannot be read on this platform."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024 / GB
    except OSError:
        pass
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        page = int(re.search(r"page size of (\d+)", out).group(1)) if "page size of" in out else 4096
        pages = 0
        for key in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
            m = re.search(re.escape(key) + r":\s+(\d+)", out)
            pages += int(m.group(1)) if m else 0
        return pages * page / GB
    return None


def compute(cores, load1, mem_gb, disk_gb, reserve_gb=3.0, per_builder_gb=2.0, disk_floor_gb=5.0,
            disk_per_builder_gb=2.0, cap=8):
    """Return (n, bound_by, detail) from measured figures. mem_gb None means memory is not a limit we can read."""
    limits = {"cpu": max(0, int(cores - load1)), "cap": cap}
    detail = {"cpu": f"{cores} cores, load {load1:.1f}", "cap": f"ceiling {cap}"}
    if mem_gb is not None:
        limits["memory"] = max(0, int((mem_gb - reserve_gb) // per_builder_gb))
        detail["memory"] = f"{mem_gb:.1f} GB free"
    limits["disk"] = 0 if disk_gb < disk_floor_gb else int((disk_gb - disk_floor_gb) // disk_per_builder_gb)
    detail["disk"] = f"{disk_gb:.1f} GB free"
    order = ["disk", "memory", "cpu", "cap"]
    bound = min((k for k in order if k in limits), key=lambda k: (limits[k], order.index(k)))
    return limits[bound], bound, detail[bound], limits


# Self-setup: project facts from .crew/ (a flag you type wins, then the saved key, then the built-in default).
CREW_SLUG = "build-machine-steward-agent"
CREW_KEYS = {'max_builders': ('--cap', None), 'reserve_gb': ('--reserve-gb', None), 'per_builder_gb': ('--per-builder-gb', None), 'disk_floor_gb': ('--disk-floor-gb', None)}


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
    ap.add_argument("--path", default=os.getcwd(), help="the disk the builds write to (default: this folder)")
    ap.add_argument("--reserve-gb", type=float, default=3.0)
    ap.add_argument("--per-builder-gb", type=float, default=2.0, help="measured peak memory per builder")
    ap.add_argument("--disk-floor-gb", type=float, default=5.0)
    ap.add_argument("--disk-per-builder-gb", type=float, default=2.0)
    ap.add_argument("--cap", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.per_builder_gb <= 0 or a.disk_per_builder_gb <= 0:
        ap.error("--per-builder-gb and --disk-per-builder-gb must be above 0")
    unread = []
    cores = os.cpu_count() or 1
    try:
        load1 = os.getloadavg()[0]
    except (OSError, AttributeError):
        load1 = 0.0
        unread.append("CPU load")
    try:
        disk_gb = shutil.disk_usage(a.path).free / GB
    except OSError as exc:
        print(f"disk space of {a.path} could not be read: {exc.strerror}", file=sys.stderr)
        return 2
    mem_gb = free_memory_gb()
    if mem_gb is None:
        unread.append("free memory")
    n, bound, detail, limits = compute(cores, load1, mem_gb, disk_gb, a.reserve_gb, a.per_builder_gb,
                                       a.disk_floor_gb, a.disk_per_builder_gb, a.cap)
    if a.json:
        print(json.dumps(dict({"builders": n, "bound_by": bound, "detail": detail, "limits": limits},
                              **({"not_checked": unread} if unread else {}))))
    else:
        print(f"builders this machine can take now: {n} (bound by {bound}: {detail})")
        if unread:
            print("not checked, could not be read on this machine: " + ", ".join(unread))
    return 0


if __name__ == "__main__":
    sys.exit(main())

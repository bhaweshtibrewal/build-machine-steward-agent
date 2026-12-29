"""Fake-tree test for sweep.py, exactly the tree in references/fake-tree-test.md. Plain asserts, no network."""
import contextlib
import csv
import io
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "build-machine-steward-agent" / "scripts"))
import capacity  # noqa: E402
import sweep  # noqa: E402

GIT = ["git", "-c", "user.name=Test", "-c", "user.email=tester@localhost", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false"]


def g(cwd, *args):
    subprocess.run(GIT + ["-C", str(cwd), *args], check=True, capture_output=True)


def build_tree(base):
    base = pathlib.Path(base)
    repo, tmp, trash, outside = base / "repo", base / "tmp", base / "trash", base / "outside"
    for d in (repo, tmp, outside):
        d.mkdir()
    (outside / "keep.txt").write_text("keep")
    g(repo, "init", "-q")
    (repo / "a.txt").write_text("a")
    g(repo, "add", "a.txt")
    g(repo, "commit", "-q", "-m", "init")
    for name in ("merged", "unmerged", "dirty"):
        g(repo, "worktree", "add", "-q", "-b", name, str(base / f"wt-{name}"))
    g(base / "wt-unmerged", "commit", "-q", "--allow-empty", "-m", "not merged yet")
    (base / "wt-dirty" / "a.txt").write_text("changed")
    nxt = base / "wt-merged" / ".next"
    nxt.mkdir()
    (nxt / "cache.bin").write_bytes(b"x" * 1000)
    os.symlink(outside, nxt / "link-out")
    for name in ("stale", "excluded", "busy"):
        p = tmp / f"puppeteer_dev_profile-{name}"
        p.mkdir()
        (p / "Prefs").write_text("{}")
    excl = base / "excludes.txt"
    excl.write_text(str(tmp / "puppeteer_dev_profile-excluded") + "\n")
    return repo, tmp, trash, outside, excl


def run(base, repo, tmp, trash, excl, apply):
    args = ["--repo", str(repo), "--temp-dir", str(tmp), "--exclude-file", str(excl), "--trash-dir", str(trash),
            "--log", str(pathlib.Path(base) / "log.csv")]
    with contextlib.redirect_stdout(io.StringIO()):
        sweep.main(args + (["--apply"] if apply else []))
    with open(pathlib.Path(base) / "log.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def test_fake_tree_dry_run_then_apply():
    with tempfile.TemporaryDirectory() as base:
        repo, tmp, trash, outside, excl = build_tree(base)
        held = open(tmp / "puppeteer_dev_profile-busy" / "Prefs")  # a busy path: a file held open
        try:
            rows = run(base, repo, tmp, trash, excl, apply=False)
            acting = sorted((r["kind"], pathlib.Path(r["path_label"]).name) for r in rows if r["action"].startswith("would-"))
            assert acting == [("browser-profile", "puppeteer_dev_profile-stale"), ("build-cache", ".next"),
                              ("worktree", "wt-merged")], acting
            assert (tmp / "puppeteer_dev_profile-stale").exists() and (pathlib.Path(base) / "wt-merged" / ".next").exists()
            reasons = {pathlib.Path(r["path_label"]).name: r["skipped_reason"] for r in rows if r["action"] == "skipped"}
            assert reasons["puppeteer_dev_profile-excluded"] == "on the exclusion list"
            assert reasons["puppeteer_dev_profile-busy"] in ("in use by a process", "cannot prove idle")
            assert reasons["wt-unmerged"] == "branch not merged"
            assert reasons["wt-dirty"] == "uncommitted changes"

            run(base, repo, tmp, trash, excl, apply=True)
        finally:
            held.close()
        b = pathlib.Path(base)
        assert not (tmp / "puppeteer_dev_profile-stale").exists()
        assert not (b / "wt-merged").exists() and (trash / "wt-merged" / "a.txt").exists()
        assert not (trash / "wt-merged" / ".next").exists()
        for kept in (tmp / "puppeteer_dev_profile-excluded", tmp / "puppeteer_dev_profile-busy", b / "wt-unmerged",
                     b / "wt-dirty"):
            assert kept.exists(), kept
        assert (b / "wt-dirty" / "a.txt").read_text() == "changed"
        assert (outside / "keep.txt").exists(), "the symlink target must survive"
        rows = run(base, repo, tmp, trash, excl, apply=False)  # log keeps appending: every row has kind and reason
        for r in rows:
            assert r["kind"] and r["action"] and (r["action"] != "skipped" or r["skipped_reason"])


def test_capacity_bound_by_the_smallest_limit():
    n, bound, _, _ = capacity.compute(cores=10, load1=2.0, mem_gb=16, disk_gb=9.1)
    assert (n, bound) == (2, "disk")
    n, bound, _, _ = capacity.compute(cores=10, load1=0.0, mem_gb=6.5, disk_gb=100)
    assert (n, bound) == (1, "memory")
    n, bound, _, _ = capacity.compute(cores=4, load1=3.5, mem_gb=None, disk_gb=100)
    assert (n, bound) == (0, "cpu")
    n, bound, _, _ = capacity.compute(cores=64, load1=0.0, mem_gb=500, disk_gb=900, cap=8)
    assert (n, bound) == (8, "cap")


def test_capacity_zero_below_disk_floor():
    assert capacity.compute(cores=8, load1=0, mem_gb=32, disk_gb=4.9)[:2] == (0, "disk")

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


# Mistakes found on 2026-12-31: edits in tracked build folders were deleted, and some protected paths were not protected.
def sweep_it(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = sweep.main(list(map(str, args)))
    return code, out.getvalue() + err.getvalue()


def repo_with_dist(base):
    base = pathlib.Path(base)
    repo = base / "repo"
    (repo / "dist").mkdir(parents=True)
    g(repo, "init", "-q")
    (repo / "dist" / "index.js").write_text("built")
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "init")
    g(repo, "worktree", "add", "-q", "-b", "w1", str(base / "w1"))
    return repo, base / "w1", base / "trash"


def test_an_edit_in_a_tracked_dist_folder_is_never_removed():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        (wt / "dist" / "index.js").write_text("edited by hand")
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        assert code == 0 and "uncommitted changes" in said, said
        assert (wt / "dist" / "index.js").read_text() == "edited by hand"


def test_a_tracked_dist_folder_is_not_deleted_outright():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        assert code == 0 and "git tracks files in it" in said and "deleted" not in said, said
        assert (trash / "w1" / "dist" / "index.js").read_text() == "built"


def test_exclusion_list_with_a_tilde_a_mark_and_another_case():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        excl, old = pathlib.Path(base) / "x.txt", os.environ.get("HOME")
        os.environ["HOME"] = base
        try:
            lines = ["~/w1", "$HOME/w1/"] + (["~/W1"] if (pathlib.Path(base) / "W1").exists() else [])
            for body in [(ln + "\r\n").encode("utf-8-sig") for ln in lines] + ["  # note\n~/w1\n".encode("utf-16")]:
                excl.write_bytes(body)
                code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--exclude-file", excl, "--apply")
                assert code == 0 and "on the exclusion list" in said and wt.exists(), (body, said)
        finally:
            os.environ["HOME"] = old or ""


def test_an_exclusion_list_that_protects_nothing_stops_the_run():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        excl = pathlib.Path(base) / "x.txt"
        for body in ("", "# only a note\n", str(wt) + "-typo\n"):
            excl.write_text(body)
            code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--exclude-file", excl, "--apply")
            assert code == 2 and wt.exists(), (body, said)


def test_locked_and_main_branch_worktrees_stay():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        g(repo, "worktree", "lock", str(wt))
        g(repo, "checkout", "-q", "-b", "other")
        g(repo, "worktree", "add", "-q", str(pathlib.Path(base) / "m"), "main")
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        assert "locked" in said and "holds the main branch" in said and wt.exists() and (pathlib.Path(base) / "m").exists(), said


def test_nothing_is_proven_by_an_empty_listing_or_a_failed_git_status():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        real_run, real_git = sweep.subprocess.run, sweep.git

        class Empty:
            stdout, returncode = "", 1
        if not pathlib.Path("/proc").is_dir():
            sweep.subprocess.run = lambda cmd, **kw: Empty if cmd[0] == "lsof" else real_run(cmd, **kw)
            try:
                code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
            finally:
                sweep.subprocess.run = real_run
            assert "cannot prove idle" in said and wt.exists(), said
        sweep.git = lambda cwd, *a: (128, "") if a[0] == "status" else real_git(cwd, *a)
        try:
            code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        finally:
            sweep.git = real_git
        assert "cannot read git status" in said and wt.exists(), said


def test_a_cache_stays_while_its_worktree_is_in_use():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        (wt / ".next").mkdir()
        (wt / ".next" / "c").write_text("x")
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--assume-open", wt / "src.js", "--apply")
        assert (wt / ".next" / "c").exists() and "in use by a process" in said, said


def test_an_edit_made_after_the_plan_is_kept():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        real = sweep.plan

        def late(args, busy):
            items = real(args, busy)
            (wt / "new.txt").write_text("just written")
            return items
        sweep.plan = late
        try:
            code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        finally:
            sweep.plan = real
        assert (wt / "new.txt").exists() and "changed since plan: uncommitted changes" in said, said


def test_wrong_folders_stop_with_exit_2():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        plain = pathlib.Path(base) / "plain"
        plain.mkdir()
        for args in (["--repo", str(repo) + "x"], ["--temp-dir", str(repo) + "x"], ["--repo", plain],
                     ["--repo", repo, "--main-branch", "trunk"]):
            assert sweep_it(*args)[0] == 2, args


def test_capacity_names_what_it_could_not_read():
    real = capacity.free_memory_gb
    capacity.free_memory_gb = lambda: None
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert capacity.main([]) == 0
    finally:
        capacity.free_memory_gb = real
    assert "not checked" in out.getvalue() and "free memory" in out.getvalue()
    with contextlib.redirect_stderr(io.StringIO()):
        assert capacity.main(["--path", "/no/such/folder"]) == 2

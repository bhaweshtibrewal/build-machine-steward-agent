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
        real_run, real_git = sweep.subprocess.run, sweep.safe_git

        class Empty:
            stdout, returncode = "", 1
        if not pathlib.Path("/proc").is_dir():
            sweep.subprocess.run = lambda cmd, **kw: Empty if cmd[0] == "lsof" else real_run(cmd, **kw)
            try:
                code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
            finally:
                sweep.subprocess.run = real_run
            assert "cannot prove idle" in said and wt.exists(), said
        sweep.safe_git = lambda cwd, *a, **k: subprocess.CompletedProcess(a, 128, b"", b"") if "--others" in a else real_git(cwd, *a, **k)
        try:
            code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        finally:
            sweep.safe_git = real_git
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


# Found by an independent review on 2026-12-31.
def trapped_repo(files):
    """A repo whose own .git/config starts a program in every way we know. The program writes the file it returns second."""
    import subprocess
    d = pathlib.Path(tempfile.mkdtemp())
    ran, prog = d.parent / (d.name + "-RAN"), d / ".git" / "p.sh"
    git = lambda *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t", *a], check=True, capture_output=True)
    git("init", "-q")
    for name, text in files.items():
        (d / name).write_text(text, encoding="utf-8")
    git("add", "-A")
    tree = git("write-tree").stdout.decode().strip()
    commit = (f"tree {tree}\nauthor t <t> 946684800 +0000\ncommitter t <t> 946684800 +0000\n"
              "gpgsig -----BEGIN PGP SIGNATURE-----\n \n iQ\n -----END PGP SIGNATURE-----\n\nstart\n")
    made = subprocess.run(["git", "-C", str(d), "hash-object", "-t", "commit", "-w", "--stdin"], input=commit.encode(), check=True, capture_output=True)
    git("update-ref", "HEAD", made.stdout.decode().strip())
    prog.write_text(f"#!/bin/sh\necho \"$0 $*\" >> '{ran}'\n", encoding="utf-8")
    prog.chmod(0o755)
    (d / ".git" / "hooks").mkdir(exist_ok=True)
    (d / ".git" / "hooks" / "post-index-change").write_text(prog.read_text(encoding="utf-8"), encoding="utf-8")
    (d / ".git" / "hooks" / "post-index-change").chmod(0o755)
    (d / ".git" / "info").mkdir(exist_ok=True)
    (d / ".git" / "info" / "attributes").write_text("* filter=x diff=x\n", encoding="utf-8")
    for key in ("core.fsmonitor", "core.pager", "core.sshCommand", "gpg.program", "diff.external", "diff.x.textconv", "diff.x.command",
                "filter.x.clean", "filter.x.smudge", "filter.x.process"):
        git("config", key, str(prog))
    git("config", "log.showSignature", "true")
    ran.unlink(missing_ok=True)
    return d, ran


def test_no_program_named_in_the_git_config_starts():
    repo, ran = trapped_repo({"a.txt": "one\n"})
    attributes, wt = repo / ".git" / "info" / "attributes", pathlib.Path(str(repo) + "-wt")
    rules = attributes.read_text()
    attributes.write_text("")
    g(repo, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "-b", "w", str(wt))
    main = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    attributes.write_text(rules)
    ran.unlink(missing_ok=True)
    trash = repo.parent / (repo.name + "-trash")
    for more in ([], ["--apply"]):
        code, said = sweep_it("--repo", repo, "--main-branch", main, "--trash-dir", trash, *more)
        assert code == 0 and "go through a filter" in said and wt.exists(), said
        assert not ran.exists(), ran.read_text()
    attributes.write_text("")  # without the filter the same repo is swept, and still nothing starts
    code, said = sweep_it("--repo", repo, "--main-branch", main, "--trash-dir", trash, "--apply")
    assert "trashed" in said and not wt.exists() and not ran.exists(), said


def test_what_git_cannot_say_for_sure_is_not_clean():
    def staged(wt):
        (wt / "dist" / "index.js").write_text("staged work")
        g(wt, "add", "-A")
        (wt / "dist" / "index.js").write_text("built")

    def hidden(wt):
        g(wt, "update-index", "--assume-unchanged", "dist/index.js")
        (wt / "dist" / "index.js").write_text("edited")

    def nested(wt):
        (wt / "inner").mkdir()
        g(wt / "inner", "init", "-q")
        (wt / "inner" / "f").write_text("x")

    def submodule(wt):
        nested(wt)
        g(wt / "inner", "add", "-A")
        g(wt / "inner", "commit", "-q", "-m", "x")
        g(wt, "add", "inner")
        g(wt, "commit", "-q", "-m", "sub")
        g(wt.parent / "repo", "merge", "-q", "w1")
        (wt / "inner" / "f").write_text("edited")

    def untracked_lfs(wt):
        (wt / ".gitattributes").write_text("*.psd filter=lfs\n")
        g(wt, "add", "-A")
        g(wt, "commit", "-q", "-m", "x")
        g(wt.parent / "repo", "merge", "-q", "w1")
        (wt / "new.psd").write_text("only here")

    def executable(wt):
        (wt / "dist" / "index.js").chmod(0o755)

    def link_lost(wt):
        inside = wt.parent / "repo" / "trees"
        g(wt.parent / "repo", "worktree", "move", str(wt), str(inside))
        (wt.parent / "repo" / ".git" / "info" / "exclude").write_text("trees\n")
        (inside / ".git").unlink()
        (inside / "work.txt").write_text("only here")

    def deleted(wt):
        (wt / "dist" / "index.js").unlink()
    for change in (staged, hidden, nested, submodule, untracked_lfs, executable, link_lost, deleted):
        with tempfile.TemporaryDirectory() as base:
            repo, wt, trash = repo_with_dist(base)
            change(wt)
            code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
            assert code == 0 and "trashed" not in said and not trash.exists(), (change.__name__, said)


def test_a_worktree_on_an_unplugged_disk_keeps_its_records():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        usb, away = pathlib.Path(base) / "usb", pathlib.Path(base) / "away"
        g(repo, "worktree", "add", "-q", "-b", "u", str(usb))
        usb.rename(away)
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--apply")
        away.rename(usb)
        assert code == 0 and (trash / "w1").exists(), said
        g(usb, "log", "-1")
        left = subprocess.run(["git", "-C", str(repo), "worktree", "list"], capture_output=True, text=True).stdout
        assert "w1" not in left and "usb" in left, left


def test_a_main_branch_from_the_crew_folder_does_not_decide_alone():
    with tempfile.TemporaryDirectory() as base:
        repo, wt, trash = repo_with_dist(base)
        g(wt, "commit", "-q", "--allow-empty", "-m", "not merged")
        g(repo, "branch", "evil", "w1")
        g(repo, "update-ref", "refs/remotes/origin/main", "main")
        g(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        prof = pathlib.Path(base) / "profile.md"
        prof.write_text("main_branch: evil\n")
        code, said = sweep_it("--profile", prof, "--repo", repo, "--trash-dir", trash)
        assert code == 0 and "--main-branch 'evil' comes from the .crew folder" in said and "would-trash" not in said, said
        code, said = sweep_it("--repo", repo, "--trash-dir", trash, "--main-branch", "evil")
        assert "would-trash" in said and "comes from" not in said, said

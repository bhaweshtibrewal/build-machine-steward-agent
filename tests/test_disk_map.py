"""Tests for disk_map.py. Every folder is built in a temp folder. Nothing on the real machine is measured."""
import contextlib
import io
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "build-machine-steward-agent"
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import disk_map  # noqa: E402

GIT = ["git", "-c", "user.name=Test", "-c", "user.email=tester@localhost", "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]


def go(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = disk_map.main([str(a) for a in args])
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def du(text, *args, raw=None):
    with tempfile.TemporaryDirectory() as t:
        f = pathlib.Path(t, "du.txt")
        f.write_bytes(raw if raw is not None else text.encode())
        return go("--du", f, *args)


def make_project(base, name, date="2020-01-01T00:00:00", lock=True, commit=True):
    p = pathlib.Path(base, name)
    (p / "node_modules" / "left").mkdir(parents=True)
    (p / "node_modules" / "left" / "i.js").write_bytes(b"x" * 300_000)
    (p / "package.json").write_text("{}")
    (p / ".gitignore").write_text("node_modules\n")
    if lock:
        (p / "package-lock.json").write_text("{}")
    if commit:
        env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
            subprocess.run(GIT + ["-C", str(p), *args], check=True, capture_output=True, env=env)
    return p


def rows(base, **kw):
    a = dict(home=str(base), projects=[str(base)], idle_days=30)
    a.update(kw)
    with contextlib.redirect_stderr(io.StringIO()):
        items, _ = disk_map.gather(type("A", (), a), disk_map.dt.datetime.now())
    return {i["key"]: i for i in items}


def test_nothing_read_is_exit_2():
    assert du("")[0] == 2
    assert du("hello\nworld\n")[0] == 2
    assert go("--du", "/nonexistent/du.txt")[0] == 2
    assert go("--home", "/nonexistent")[0] == 2
    with tempfile.TemporaryDirectory() as t:
        assert go("--home", t)[0] == 2
        assert go("--home", t, "--projects", t + "/none")[0] == 2


def test_one_row_and_the_sum():
    code, out, _ = du("14680064\t~/.npm/_cacache\n", "--need", "15")
    assert code == 0 and "15.0 GB  npm downloads" in out and "ENOUGH" in out, out
    code, out, _ = du("14680064\t~/.npm/_cacache\n", "--need", "16")
    assert code == 1 and "NOT ENOUGH: 1.0 GB short" in out, out


def test_number_forms_quotes_spaces_and_windows_marks():
    rows, bad = [], []
    with tempfile.TemporaryDirectory() as t:
        f = pathlib.Path(t, "d")
        f.write_text('1,234.50\t~/a\n"2,048","~/b, c"\n1.5G\t~/d\n1,5G\t~/e\n2026-12-31 done\n  12\t~/Library/Application Support/x\n')
        rows, bad = disk_map.read_du(f)
        f.write_bytes("1024\t~/.npm/_cacache\r\n".encode("utf-16"))
        assert disk_map.read_du(f)[0] == [(1024 * 1024, "~/.npm/_cacache")]
    assert rows[0] == (1234.5 * 1024, "~/a") and rows[1] == (2048 * 1024, "~/b, c")
    assert rows[2][0] == rows[3][0] == 1.5 * 1024 ** 3
    assert rows[4][1].endswith("Support/x") and bad == [5]


def test_a_line_that_could_not_be_read_is_named():
    _, _, err = du("no size here\n14680064\t~/.npm/_cacache\n")
    assert "line(s) 1" in err


def test_a_bad_need_stops():
    for bad in ("0", "-3", "lots", "nan"):
        assert du("14680064\t~/.npm/_cacache\n", "--need", bad)[0] == 2, bad


def test_group_3_and_unknown_folders_never_enter_the_plan():
    big = 90_000_000
    code, out, _ = du(f"{big}\t~/Library/Containers/com.docker.docker/Data/vms/0/data\n{big}\t~/Movies\n{big}\t~/.ollama/models\n", "--need", "5")
    plan = out.split("PLAN FOR")[1]
    assert code == 1 and "NOT ENOUGH: 5.0 GB short" in plan and "Docker" not in plan and "Movies" not in plan, out


def test_the_plan_drops_what_the_bigger_items_made_needless():
    items = [dict(key=k, group=g, size=s * 1e9, shared=0, frees="all", state="") for k, g, s in
             (("a", 1, 3), ("b", 1, 1), ("c", 2, 10))]
    picked, total = disk_map.plan(items, 10e9)
    assert [i["key"] for i in picked] == ["c"] and total == 10e9


def test_a_folder_listed_twice_counts_once():
    _, out, _ = du("14680064\t~/.npm/_cacache\n14680064\t~/.npm/_cacache/\n")
    assert "looked at 1 place" in out


def test_idle_projects_and_the_reasons_to_keep_one():
    with tempfile.TemporaryDirectory() as t:
        t = os.path.realpath(t)
        make_project(t, "old")
        make_project(t, "it's old, too")
        make_project(t, "nolock", lock=False)
        make_project(t, "nogit", commit=False)
        make_project(t, "fresh", date=disk_map.dt.datetime.now().isoformat())
        dirty = make_project(t, "dirty")
        (dirty / "package.json").write_text('{"a": 1}')
        make_project(t, "shared")
        user = pathlib.Path(t, "user")
        user.mkdir()
        os.symlink(pathlib.Path(t, "shared", "node_modules"), user / "node_modules")
        got = rows(t)
        assert got["old/node_modules"]["group"] == 2
        for name, word in (("nolock", "no lock file"), ("nogit", "no git history"), ("fresh", "in use"),
                           ("dirty", "not committed"), ("shared", "links to it")):
            it = got[f"{name}/node_modules"]
            assert it["group"] == 3 and word in it["cost"], (name, it["cost"])
        assert "user/node_modules" not in got, "a link is never listed as a folder"
        # The printed command is real: it moves the folder aside, and the next map finds it there.
        subprocess.run(["sh", "-c", got["it's old, too/node_modules"]["command"]], check=True)
        assert not pathlib.Path(t, "it's old, too", "node_modules").exists()
        held = [k for k in rows(t) if k.startswith("held-")]
        assert len(held) == 1 and len(list(pathlib.Path(t, held[0]).iterdir())) == 1


def test_an_open_file_keeps_a_folder_out_of_the_plan():
    with tempfile.TemporaryDirectory() as t:
        p = make_project(t, "old")
        with open(p / "node_modules" / "left" / "i.js"):
            it = rows(t)["old/node_modules"]
        assert it["state"].startswith(("OPEN", "could not")), it["state"]
        if it["state"].startswith("OPEN"):
            assert disk_map.plan([it], 1)[0] == []


def test_hard_links_from_elsewhere_are_not_counted_as_gain():
    with tempfile.TemporaryDirectory() as t:
        p = make_project(t, "old")
        pathlib.Path(t, "store").mkdir()
        os.link(p / "node_modules" / "left" / "i.js", pathlib.Path(t, "store", "i.js"))
        it = rows(t)["old/node_modules"]
        assert it["shared"] >= 300_000 and disk_map.gain(it) < 100_000


def test_it_changes_nothing():
    with tempfile.TemporaryDirectory() as t:
        make_project(t, "old")
        cache = pathlib.Path(t, ".npm", "_cacache")
        cache.mkdir(parents=True)
        (cache / "f").write_bytes(b"x" * 1000)
        before = sorted(str(p) for p in pathlib.Path(t).rglob("*") if ".git/" not in str(p))
        code, out, _ = go("--home", t, "--projects", t, "--min-gb", "0", "--need", "0.0001")
        assert code == 0 and "npm cache clean --force" in out, out
        assert before == sorted(str(p) for p in pathlib.Path(t).rglob("*") if ".git/" not in str(p))


def test_every_place_has_its_row_and_source_in_the_reference():
    text = (SKILL / "references" / "disk-map.md").read_text()
    for row in disk_map.PLACES:
        assert f"| {row[0]} |" in text, row[0]
    assert go("--du-command")[1].strip() in text


def test_the_worked_example_is_what_the_script_prints():
    text = (SKILL / "references" / "worked-example.md").read_text()
    _, out, _ = go("--du", SKILL / "scripts" / "sample-sizes.txt", "--need", "25")
    assert out.strip() in text


def test_no_program_named_in_a_project_git_config_starts():
    from test_sweep import trapped_repo
    p, ran = trapped_repo({"package.json": "{}", "package-lock.json": "{}", ".gitignore": "node_modules\n"})
    (p / "node_modules").mkdir()
    (p / "node_modules" / "i.js").write_bytes(b"x" * 300_000)
    items = rows(p.parent, projects=[str(p)], home=str(p))
    assert items["node_modules"]["group"] == 2, items
    assert not ran.exists(), ran.read_text()
    (p / ".git" / "info" / "attributes").write_text("")
    (p / "new.txt").write_text("x")
    assert rows(p.parent, projects=[str(p)], home=str(p))["node_modules"]["group"] == 3

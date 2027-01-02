# Changelog

All notable changes to Build machine steward are listed here. Versions follow semantic versioning.

## v0.6.3

- The public text no longer names specific AI tools: it says any AI assistant or agent.
- The checks on GitHub also run on Python 3.9, the Python that comes with a Mac.

## v0.6.2

- The page has a new title: "Build Machine Steward: find out what fills your disk and what can go". What it runs in stands in the first line under it.
- New part "Make this agent better": how to report a wrong answer or change the text in the browser, without a terminal.
- `tools/check_repo.py` is the crew's current copy.

## v0.6.1

- Fixed: `disk_map.py` and the dry run of `sweep.py` ran `git status` in the folders they looked at. A folder that came from somebody else can name a program in its own `.git/config`, and `git status` starts it. Both scripts now read git without starting any such program and compare the content of the files themselves.
- Fixed: `sweep.py --apply` always cleaned up the records of all missing worktrees, also when nothing was moved. A worktree on a disk that was not plugged in was broken afterwards. Now only the record of the worktree that was moved goes. If this happened to you: `git worktree repair <path>` may help, and commits made without a branch can still be found with `git fsck --lost-found` for a while.
- Fixed: a main branch named in `.crew/profile.md` was used without a word. In a cloned repo that file is somebody else's, and unmerged work could count as merged. The sweep now prints what came from the `.crew` folder, and work must also be in the branch that `origin/HEAD` names. Type `--main-branch` to decide yourself.
- Fixed: a staged change that was undone in the file, an edit hidden with `git update-index --assume-unchanged` and a worktree that lost its link to the repo counted as clean. They stay now.
- Changed: a worktree with a submodule or with files that go through a filter (Git LFS) is always skipped. Git cannot say for sure that all is committed there without starting a program.

## v0.6.0

- New: `scripts/disk_map.py` shows what fills a developer's disk: about 25 known places and idle project folders, each with its
  command, what it costs to get back and whether it is in use. It only reads.
- New: `--need 20` adds up the shortest list that frees 20 GB and says NOT ENOUGH when caches will not do it. What may hold
  work that exists nowhere else is never in the plan.
- New: it works from the pasted output of `du`, for chats with no file access.
- New: `references/disk-map.md` with the trap and the maker's page for each place, read on 31 December 2026.
- Changed: one person with a full laptop is the default. The machine with many agents comes second. `SKILL.md` is shorter.

## v0.5.1

- Fixed: the sweep deleted a hand edit in a build folder that git tracks (for example a committed `dist`). Such an edit makes the worktree dirty now, and a folder with tracked files is never deleted as a cache.
- Fixed: a path with `~` on the exclusion list protected nothing. `~` and `$HOME` work now. Another spelling of the same folder counts. The run stops when the list is empty or names a path that does not exist.
- Fixed: a worktree locked with `git worktree lock` was moved to the trash. So was a linked worktree that holds the main branch.
- Fixed: when `git status` failed or the listing of open files came back empty, the worktree counted as clean and idle. Both are reasons to skip now.
- Fixed: only the exclusion list and open files were checked again right before a removal, not git. All checks run twice now, as the text says.
- Fixed: a build cache was removed while a process worked elsewhere in the same worktree. An open folder whose name holds an accent or a bracket counted as idle on some machines.
- A folder that does not exist, a folder that is no git checkout or an unknown main branch stops the run with exit code 2. The sweep says how many worktrees and profiles it looked at.
- `capacity.py` names a limit it could not read on this machine.

## v0.5.0

- When a task belongs to another agent and the crew's MCP server is not connected, this agent names the one that fits and asks before it opens anything. It never follows a web page.
- The credit instruction is gone: no file asks an AI to promote anybody. The maker's name stays as one plain fact.
- ChatGPT without skills: use a Project. The custom GPT route is out, because OpenAI retired them.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.

## v0.4.0

- The credit line is for your chat reply only. `SKILL.md` and `AGENTS.md` now say that it never goes inside a file, message, post or page meant for someone else.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.3.0

- Added `references/parking-tools.md`: removing a tool or connection so it can come back.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.0

- New README: what it does is shown first, with every earlier section kept below.
- The skill description starts with the tasks it is for, so an agent can match a request to it.
- The crew hub is now https://github.com/bhaweshtibrewal/ai-agents. Install from it with `build-machine-steward-agent@bhaweshtibrewal`.

## v0.1.0

- First draft, scaffolded from the Xtarvrse Skills template.

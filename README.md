<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.png">
  <img src="assets/header-light.png" alt="Build Machine Steward Agent: See what fills your disk, what is safe to clear and the shortest way to 20 GB. A free, open-source AI agent by Bhawesh Tibrewal." width="100%">
</picture>

# Build Machine Steward: find out what fills your disk and what can go

AI build machine maintenance agent: an AI agent skill for Claude, ChatGPT and Gemini. Works in Claude Code, Codex, Cursor and GitHub Copilot too.

<h3>See what fills your disk, what is safe to clear and the shortest way to 20 GB.</h3>

<a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badge-licence-dark.svg"><img src="assets/badge-licence-light.svg" alt="Licence: APACHE-2.0" height="30"></picture></a> <a href="CHANGELOG.md"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badge-version-dark.svg"><img src="assets/badge-version-light.svg" alt="Version: 0.6.2" height="30"></picture></a> <a href="https://www.npmjs.com/package/bhaweshtibrewal-crew"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badge-mcp-dark.svg"><img src="assets/badge-mcp-light.svg" alt="Mcp: ON NPM" height="30"></picture></a> <a href="https://bhaweshtibrewal.com/ai-agents/build-machine-steward-agent/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badge-site-dark.svg"><img src="assets/badge-site-light.svg" alt="Website of the crew" height="30"></picture></a>

<h3><a href="#quick-install">Install</a> &nbsp;·&nbsp; <a href="https://github.com/bhaweshtibrewal/ai-agents">The whole AI crew</a></h3>

<p><picture><source media="(max-width: 600px)" srcset="assets/demo-phone.svg"><img src="assets/demo.svg" alt="A captured run of disk_map.py: two lines free 25 GB, then the same disk is asked for 60 GB and the answer is NOT ENOUGH." width="100%"></picture></p>

</div>

**Build Machine Steward Agent** is a free, open-source AI agent skill. It maps what fills a developer's disk with a command and a cost per place. It also keeps a machine with many agents clean with a dry-run-first sweep and a capacity figure. It works in any agent that loads the open Agent Skills format: Claude Code and the Claude apps, ChatGPT, Gemini, Codex, Cursor, GitHub Copilot and local agents (see [Use it with](#use-it-with)). An `AGENTS.md` copy covers other coding agents.

## What it does

<h3>What each line costs you</h3>

<img align="right" src="assets/row-1.svg" alt="What each line costs you: a captured run" width="470">

The biggest item is often the one that may hold work that exists nowhere else, so it is never in the plan.

<br clear="all">

<h3>A reason on every skipped item</h3>

<img align="right" src="assets/row-2.svg" alt="A reason on every skipped item: quoted from the worked example" width="470">

Anything unmerged, dirty or in use is skipped and the line says why.

<br clear="all">

<h3>Know how many builders fit</h3>

<img align="right" src="assets/row-3.svg" alt="Know how many builders fit: quoted from the worked example" width="470">

It takes the smallest of four limits and names the one that binds.

<br clear="all">

**What it won't do:** deciding which agent gets which task (use the [Agent Fleet Dispatcher Agent](https://github.com/bhaweshtibrewal/agent-fleet-dispatcher-agent)) or the daily company checks (use the [Operations Manager Agent](https://github.com/bhaweshtibrewal/operations-manager-agent)).

<details>
<summary><b>Everything it does, in full</b></summary>

The skill finds what fills a developer's disk and keeps a machine with many coding agents clean. It:

- Ships `disk_map.py`, which only reads. It measures about 25 known places (npm, pnpm, uv, Docker, Xcode, simulators, Ollama and
  Hugging Face models, idle `node_modules`), gives each its command and its cost and adds up the shortest list that frees what
  you need. It says NOT ENOUGH when caches will not do it. It does not see Windows, other users or Time Machine snapshots.
  Copies that share blocks count in full, so the real gain can be smaller.
- Names what may hold work that exists nowhere else (a database in a Docker volume) and keeps it out of the plan.

For a machine with many agents it also:

1. Ships `sweep.py`: a cleanup sweep that is a dry run by default and moves project files to the trash instead of
   deleting them.
2. Runs safety checks before every removal, and again right before acting: exclusion list, open files and working
   folders, dirty, locked or unmerged worktrees and symlinks. A build folder with files that git tracks stays. It does
   not see files held open by another user or hand-written files in a build folder that git does not track.
3. Ships the fake-tree test that proves the sweep before it ever touches a real tree.
4. Ships `capacity.py`: how many builders the machine can take now from disk, memory and CPU. It also names the limit that binds.
5. Logs every sweep to CSV and reviews the log weekly.
6. Archives old transcripts and media off the machine: copy, read each checksum back, ask again, then delete only
   unchanged files.
7. Backs up skill, plugin and machine-wide instruction stores into bare git repositories with a tested restore order.

</details>

<details>
<summary><b>Repeat the runs on this page</b></summary>

Every terminal on this page is a captured run of the files in this repo. Nothing in it was edited, long lines are only
wrapped. To repeat them:

```bash
git clone https://github.com/bhaweshtibrewal/build-machine-steward-agent
cd build-machine-steward-agent/skills/build-machine-steward-agent
python3 scripts/disk_map.py --du scripts/sample-sizes.txt --need 25 | tail -8
python3 scripts/disk_map.py --du scripts/sample-sizes.txt --need 60 | tail -1
python3 scripts/disk_map.py --du scripts/sample-sizes.txt | grep -A2 Docker
```

</details>

## Quick install

```bash
npx skills add bhaweshtibrewal/build-machine-steward-agent
```

It works as a Claude skill and a Claude Code plugin. The routes for ChatGPT, Gemini, Codex, Cursor, GitHub Copilot
and local agents are under [Use it with](#use-it-with). Every install route is under [Install](#install).

## Quick start

```bash
python3 skills/build-machine-steward-agent/scripts/disk_map.py --projects ~/work --need 20
python3 skills/build-machine-steward-agent/scripts/capacity.py --path ~/work
python3 skills/build-machine-steward-agent/scripts/sweep.py --repo ~/work/app --temp-dir /tmp --exclude-file excludes.txt --log sweep-log.csv
python3 skills/build-machine-steward-agent/scripts/sweep.py --repo ~/work/app --temp-dir /tmp --exclude-file excludes.txt --log sweep-log.csv --apply
```

The first line only reads: you run the lines you pick. Run the last line only after you read every line of the dry run. Tests:
`python3 -I tests/run_all.py`.

## Use it over MCP

Load this agent, or the whole AI crew, into any MCP client (Claude Code, Claude Desktop, Cursor, Codex,
Gemini CLI and more) with the free local MCP server [bhaweshtibrewal-crew](https://github.com/bhaweshtibrewal/bhaweshtibrewal-crew).
It runs on your own machine and checks every file against the hub catalogue.

```bash
# this agent only
claude mcp add build-machine-steward -- npx -y bhaweshtibrewal-crew --only build-machine-steward-agent
# the whole crew
claude mcp add crew -- npx -y bhaweshtibrewal-crew
```

Setup lines for other clients are in the [MCP server README](https://github.com/bhaweshtibrewal/bhaweshtibrewal-crew#readme).

<details>
<summary><b>First run, how it works and the rules it follows</b></summary>

## First run

On first use in a project the skill sets itself up. It reads `.crew/profile.md` (shared by every crew member) and
`.crew/build-machine-steward-agent.md`, or detects what it can from your project and asks at most 3 short questions with suggested
defaults, after it gave the first result. Skip any question, or say "reconfigure" later. No secrets are stored, only environment
variable names.

## How it works

1. The skill is one folder: `skills/build-machine-steward-agent/SKILL.md` plus 8 reference files that load only when a step needs them.
2. The agent loads it when a request matches the skill's description, or when it is asked for by name.
3. It follows the written workflow step by step and asks only for what is missing.
4. The skill is plain Markdown: no binary, no background process and no account.

## Rules it follows

From `SKILL.md`, word for word:

- **You never delete, empty or prune on your own.** Not even with a yes to "clean up": the person picks lines, not a mood.
- **Dry run by default.** The sweep acts only with `--apply`, after a dry run the person has read.
- **Never delete a project file.** Project files go to the system trash or a dated folder. Never empty the trash.
- **Never touch a path in use** or an excluded path. Never remove an unmerged or dirty worktree. Never delete a branch.
- **Never follow a symlink** when removing. Remove the link itself.
- Never clean a shared package cache while any agent session might be installing. Never use `uv cache` with `--force`.
- Never call Docker volumes, app archives, phone backups, past sessions or models they trained "safe".
- Never print a file's contents or a secret. Never invent a size: every number comes from a script or their paste.

</details>

<details>
<summary><b>When to use it and example prompts</b></summary>

## When to use it

The skill loads when a request looks like one of these:

- "My disk is almost full. What can I delete?"
- "I need 25 GB. What is the shortest way there?"
- "Can I run docker system prune, or do I lose something?"
- "How many builders can this machine take right now?"
- "Set up a cleanup sweep for finished worktrees and temp browser profiles."
- "Review this week's sweep log."
- "The sweep skipped things. Why?"

## Example prompts

```text
My disk is full. Map what fills it and give me the shortest plan for 30 GB. Do not delete anything.
Here is the output of du. Which of these are safe to clear, and what does each cost me?
Disk is under 5 GB free. Run a dry-run sweep and tell me what it would clear.
Set up the shipped sweep for this workspace: write the exclusion list and run the fake-tree test.
How many builders can this machine take right now?
Old agent transcripts take 30 GB. Plan an archive to our storage that deletes nothing until each checksum is read back.
Back up our skills and plugins into bare git repositories and write the restore order.
```

</details>

<details>
<summary><b>Use it with Claude, ChatGPT, Gemini, Codex, Cursor, GitHub Copilot and local agents</b></summary>

## Use it with

Build Machine Steward Agent is one folder in the open Agent Skills format (`skills/build-machine-steward-agent/SKILL.md`), so any agent that loads that format can use it as a skill. The routes below follow each tool's own docs. This repo's CI checks the format with the Agent Skills validator.

| Where | How to add it | Docs |
|---|---|---|
| Claude Code | Run `/plugin marketplace add bhaweshtibrewal/ai-agents` then `/plugin install build-machine-steward-agent@bhaweshtibrewal` or copy `skills/build-machine-steward-agent/` into `~/.claude/skills/` | [Skills](https://code.claude.com/docs/en/skills) |
| Claude apps (web, desktop, mobile) | Zip `skills/build-machine-steward-agent/` and upload it as a skill, with code execution on | [Using skills](https://support.claude.com/en/articles/12512180-using-skills-in-claude) |
| Claude API | Upload the folder with the Skills API (`/v1/skills`) | [Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) |
| ChatGPT (Business, Enterprise, Healthcare and Edu) | Skills, then Add, then Upload from your computer | [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) |
| ChatGPT (other plans) | Add `SKILL.md` to a Project (or as a skill where your plan has them) and ask it to follow the file | n/a |
| Gemini app (web, Mac, mobile; 18 or over) | Upload `SKILL.md`, the folder or a `.zip` of it on the Skills page | [Skills for Gemini Apps](https://support.google.com/gemini/answer/17094296) |
| Codex (CLI, IDE extension, app) | Copy the folder into `.agents/skills/` in the repo or `~/.agents/skills/` | [Codex skills](https://learn.chatgpt.com/docs/build-skills) |
| Antigravity and Gemini CLI | Copy the folder into `.agents/skills/` in the workspace or `~/.agents/skills/` | [Antigravity skills](https://antigravity.google/docs/skills), [Gemini CLI skills](https://geminicli.com/docs/cli/skills/) |
| Cursor (now Grok Build) | Copy the folder into `.agents/skills/` or `~/.cursor/skills/` | [Skills](https://docs.grok.com/build/agents-window/skills) |
| GitHub Copilot (VS Code, CLI, cloud agent, JetBrains) | Copy the folder into `.github/skills/`, `.agents/skills/` or `~/.copilot/skills/` | [About agent skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |
| Windsurf (now Devin Desktop) | Copy the folder into `.agents/skills/` or `~/.agents/skills/` | [Skills](https://docs.devin.ai/desktop/cascade/skills) |
| OpenCode, goose and other local agents | Copy the folder into `.agents/skills/` or `~/.agents/skills/`; on a local model run `ollama launch opencode` | [OpenCode skills](https://opencode.ai/docs/skills/), [goose skills](https://goose-docs.ai/docs/guides/context-engineering/using-skills), [Ollama](https://docs.ollama.com/integrations) |
| Any other agent | Point it at `AGENTS.md`, or paste `SKILL.md` into its instructions | [AGENTS.md](https://agents.md) |

One copy into the shared `.agents/skills/` folder serves Codex, Antigravity, Gemini CLI, GitHub Copilot, Devin Desktop, OpenCode and goose:

```bash
git clone https://github.com/bhaweshtibrewal/build-machine-steward-agent
mkdir -p ~/.agents/skills && cp -R build-machine-steward-agent/skills/build-machine-steward-agent ~/.agents/skills/
```

Helper scripts run only where the agent can run code. The Gemini app and the Claude API give them no internet access.

</details>

<details>
<summary><b>FAQ</b></summary>

## FAQ

### What is Build Machine Steward Agent?

Build Machine Steward Agent is a free, open-source AI agent skill published as part of Bhawesh Tibrewal's AI Crew. It maps what fills a developer's disk with a command and a cost per place. It also keeps a machine with many agents clean with a dry-run-first sweep and a capacity figure.

### Is Build Machine Steward Agent a Claude skill?

Yes. Build Machine Steward Agent is a Claude skill in the open Agent Skills format: Claude Code, the Claude apps and the Claude API all load `SKILL.md` folders. It also installs as a Claude Code plugin from the crew marketplace.

### Does Build Machine Steward Agent work with ChatGPT and Gemini?

Yes. ChatGPT Business, Enterprise, Healthcare and Edu workspaces can upload it as a skill. The Gemini app (web, Mac and mobile, signed in, 18 or over) takes a `SKILL.md`, folder or `.zip` upload. On other ChatGPT plans, add `SKILL.md` to a Project (or as a skill where your plan has them) and ask it to follow the file. Every route is under [Use it with](#use-it-with).

### Does Build Machine Steward Agent work with Codex, Cursor, GitHub Copilot or Gemini CLI?

Yes. Each of them loads Agent Skills folders, per its own docs. Copy `skills/build-machine-steward-agent/` into `.agents/skills/` in your project, or into `~/.agents/skills/` for every project. Cursor is now called Grok Build, and Gemini CLI is being replaced by Antigravity, which reads the same folder. Any other coding agent can follow `AGENTS.md`.

### Can Build Machine Steward Agent run with a local model?

Yes, through a local agent that loads skills, such as OpenCode or goose. Copy the folder into `~/.agents/skills/`, then start the agent on a local model, for example with `ollama launch opencode`.

### How is Build Machine Steward Agent installed?

Run `npx skills add bhaweshtibrewal/build-machine-steward-agent`. The other routes are under [Install](#install): the Claude Code plugin marketplace, a manual copy or `AGENTS.md`.

### Is Build Machine Steward Agent free?

Yes. It is licensed under Apache-2.0, so it can be used, changed and shared, in commercial work too.

</details>

<details>
<summary><b>Every install route</b></summary>

## Install

### 1. From the crew marketplace (all agents)

```text
/plugin marketplace add bhaweshtibrewal/ai-agents
/plugin install build-machine-steward-agent@bhaweshtibrewal
```

### 2. From this repo alone

```text
/plugin marketplace add bhaweshtibrewal/build-machine-steward-agent
/plugin install build-machine-steward-agent@build-machine-steward-agent
```

### 3. `npx skills add`

```bash
npx skills add bhaweshtibrewal/build-machine-steward-agent
```

### 4. Manual copy

```bash
git clone https://github.com/bhaweshtibrewal/build-machine-steward-agent
cp -R build-machine-steward-agent/skills/build-machine-steward-agent ~/.claude/skills/
```

For one project only, copy into `<project>/.claude/skills/` instead.

### 5. Codex, Gemini CLI, Cursor, Copilot and other agents

Copy `skills/build-machine-steward-agent/` into `.agents/skills/` (one project) or `~/.agents/skills/` (all projects). The route for each
tool is under [Use it with](#use-it-with). An agent that does not load skills can follow `AGENTS.md`.

Installer commands change between versions. If one fails, check it against your tool's docs.

</details>

<details>
<summary><b>Repo layout and checks</b></summary>

## Repo layout

```text
skills/build-machine-steward-agent/SKILL.md          the workflow (Agent Skills format)
skills/build-machine-steward-agent/references/playbooks, templates and checklists
skills/build-machine-steward-agent/scripts/    disk_map.py, capacity.py and sweep.py (standard library)
tests/                            disk map, fake-tree and capacity tests: python3 -I tests/run_all.py
AGENTS.md                         the same workflow for other agents
tools/check_repo.py               lint: leaks, ids, contact details, house style
.claude-plugin/plugin.json        plugin manifest
.claude-plugin/marketplace.json   single-plugin marketplace
.github/workflows/check.yml       CI: lint, skill format check, tests, gitleaks
CHANGELOG.md                      release notes
assets/                           header, demo and social preview images
llms.txt                          a short map of this repo for coding agents
CITATION.cff                      how to cite this repo
.github/repo-meta.json            GitHub description and topics
```

## Checking the repo

```bash
export CHECK_BANNED_WORDS=path/to/banned-words.txt   # your own private list, one word per line, never committed
python3 tools/check_repo.py --generic   # --generic turns off checks that only apply to video-study repos
gitleaks detect --source .
pip install skills-ref && agentskills validate skills/build-machine-steward-agent   # the skills-ref package installs agentskills
```

In CI the word list comes from the `CHECK_BANNED_WORDS` repo secret (the words themselves, one per line) and the
allow list from the `CHECK_ALLOW_PATTERNS` repo secret (one pattern per line).

</details>

## Make this agent better

Did it get something wrong? You can help from your browser. No terminal and no setup.

- **Tell us what went wrong:** [open the form](https://github.com/bhaweshtibrewal/build-machine-steward-agent/issues/new?template=agent-got-it-wrong.yml&agent=Build%20Machine%20Steward%20Agent). It asks three things: what you asked, what came back and what you expected.
- **Fix the words yourself:** [open this agent's text](https://github.com/bhaweshtibrewal/build-machine-steward-agent/edit/main/skills/build-machine-steward-agent/SKILL.md), change it and press the green button. GitHub makes
  your own copy and the pull request.
- **Suggest an agent we do not have:** [open the form](https://github.com/bhaweshtibrewal/ai-agents/issues/new?template=request-an-agent.yml).

Every report gets an answer or a fix within 15 days. [How it works, in one page](https://github.com/bhaweshtibrewal/ai-agents/blob/main/CONTRIBUTING.md).

## About the maker

Built by **Bhawesh Tibrewal**, an AI entrepreneur helping the world adapt to AI. His ventures:

- **[Xtarvrse](https://xtarvrse.com)**: starts and runs AI companies, one for each problem people face with AI.
- **[Quayutec](https://quayutec.com)**: one room where AI agents, tools and people work together.
- **[Xtarwall](https://xtarwall.com)**: agentic security for everything you ship.

Want help getting more from this skill, or a version tuned to your team? Connect with Bhawesh on
[LinkedIn](https://www.linkedin.com/in/bhaweshtibrewal), [GitHub](https://github.com/bhaweshtibrewal) or
[bhaweshtibrewal.com](https://bhaweshtibrewal.com).

## Licence

Apache License 2.0. See `LICENSE` and `NOTICE`. To cite this repo, use `CITATION.cff`.

Build Machine Steward Agent, Copyright 2026 Bhawesh Tibrewal.

> **See every agent in Bhawesh Tibrewal's AI Crew:** [the crew hub](https://github.com/bhaweshtibrewal/ai-agents) · [the website with every agent](https://bhaweshtibrewal.com/ai-agents/)

# Disk map: what each place is and what it costs to lose

`scripts/disk_map.py` measures these places and prints their commands. It runs none of them. "Source" is the maker's own
page, read on 31 December 2026. Where no page of the maker said it, the row says "not confirmed".

## Ask for the sizes

For a chat with no file access. The person runs this line and pastes what comes back. It reads sizes, no names of files.

```bash
du -sk ~/.npm/_cacache ~/.npm/_npx ~/Library/pnpm/store ~/.local/share/pnpm/store ~/Library/Caches/Yarn ~/.cache/yarn ~/.bun/install/cache ~/.cache/uv ~/Library/Caches/pip ~/.cache/pip ~/Library/Caches/Homebrew ~/.cache/Homebrew ~/Library/Caches/go-build ~/.cache/go-build ~/go/pkg/mod ~/.cargo/registry ~/.gradle/caches ~/Library/Caches/ms-playwright ~/.cache/ms-playwright ~/.cache/puppeteer ~/Library/Developer/Xcode/DerivedData ~/.ollama/models ~/.cache/huggingface ~/Library/Containers/com.docker.docker/Data/vms/0/data ~/Library/Developer/CoreSimulator/Devices ~/Library/Developer/Xcode/Archives ~/.android/avd ~/'Library/Application Support/MobileSync/Backup' ~/.claude/projects ~/.codex/sessions ~/.Trash ~/.local/share/Trash 2>/dev/null
```

Save the paste and run `disk_map.py --du <file> --need <GB>`. Where nothing can run, sort the lines by the three tables below. A
number is in units of 1,024 bytes: divide by 976,563 for GB.

## 1. The tool empties it

| Place | Command | Worth knowing | Source |
|---|---|---|---|
| npm downloads | `npm cache clean --force` | npm asks for `--force` because the cache repairs itself. Disk space is the only reason to clear it | [npm cache](https://docs.npmjs.com/cli/v11/commands/npm-cache) |
| npx packages | `npm cache npx rm` | Not cleared by the line above. Tool servers started with `npx` live here | [npm cache](https://docs.npmjs.com/cli/v11/commands/npm-cache) |
| pnpm store | `pnpm store prune` | Removes only packages no project uses. Not too often, says pnpm: a branch switch may need them again | [pnpm store](https://pnpm.io/cli/store) |
| Yarn 1 cache | `yarn cache clean` | Yarn 1 only. Newer versions keep their cache elsewhere | [Yarn 1](https://classic.yarnpkg.com/lang/en/docs/cli/cache/) |
| Bun cache | `bun pm cache rm` | | [Bun](https://bun.com/docs/pm/global-cache) |
| uv cache | `uv cache prune` | Never remove files in it by hand. Never add `--force` while another uv command runs: that skips the lock | [uv](https://docs.astral.sh/uv/concepts/cache/) |
| pip cache | `pip cache purge` | | [pip](https://pip.pypa.io/en/stable/topics/caching/) |
| Homebrew downloads | `brew cleanup -n`, then `brew cleanup` | Also removes old versions of what you installed. The first line only shows them | [Homebrew](https://docs.brew.sh/Manpage) |
| Go build cache | `go clean -cache` | | [go](https://pkg.go.dev/cmd/go) |
| Go modules | `go clean -modcache` | Needs the network at the next build | [go](https://pkg.go.dev/cmd/go) |

## 2. Costs a download or a build

| Place | Command | Worth knowing | Source |
|---|---|---|---|
| Cargo registry | none | Any part may go. Cargo fetches it again | [Cargo home](https://doc.rust-lang.org/cargo/guide/cargo-home.html) |
| Gradle caches | `gradle --stop` | Gradle clears unused files itself after 7 or 30 days, when its daemon stops | [Gradle](https://docs.gradle.org/current/userguide/directory_layout.html) |
| Playwright browsers | `npx playwright uninstall --all` | `--all` also hits browsers of your other projects. Playwright removes versions nobody uses by itself | [Playwright](https://playwright.dev/docs/browsers) |
| Puppeteer browsers | none | | [Puppeteer](https://pptr.dev/guides/configuration) |
| Xcode DerivedData | none | Build output. Quit Xcode first | not confirmed |
| Ollama models | `ollama ls`, `ollama rm <name>` | A model you trained or changed yourself is not a download: keep it | [Ollama](https://docs.ollama.com/cli) |
| Hugging Face cache | `hf cache prune`, `hf cache ls`, `hf cache rm <repo>` | `prune` takes leftovers only. Not every file here is a model: data sets live here too | [Hugging Face](https://huggingface.co/docs/huggingface_hub/guides/manage-cache) |

An idle `node_modules`, `.venv`, `target` or `.next` is in this group only when all of this is true: the last commit is older
than `--idle-days`, nothing is uncommitted, a lock file is there, git tracks nothing in it, no other project links to it and
no program has it open. The printed line moves it into a folder `held-<date>`. That frees nothing yet. Work for a few days. When
every project still runs, put the held folder in the trash.

## 3. Yours: look, never by a script

| Place | What to do | What you can lose | Source |
|---|---|---|---|
| Docker disk image | `docker system df -v` first | A volume can be your only database. `docker system prune` leaves volumes alone unless you add `--volumes`. `docker volume prune --all` also takes the named ones | [Docker](https://docs.docker.com/engine/manage-resources/pruning/) |
| Simulator devices | Xcode > Settings > Components | Test data. Simulator systems are listed there with the space you get back | [Apple](https://developer.apple.com/documentation/xcode/downloading-and-installing-additional-xcode-components) |
| Xcode archives | Keep the archive of every version you gave out | Without it you may not be able to read its crash reports, says Apple | [Apple](https://developer.apple.com/documentation/xcode/building-your-app-to-include-debugging-information) |
| Android emulators | Android Studio > Device Manager | Test data | [Android](https://developer.android.com/tools/variables) |
| iPhone backups | Finder > your iPhone > Manage Backups | Perhaps the only backup of a phone | [Apple](https://support.apple.com/en-us/108809) |
| Claude Code history | Set `cleanupPeriodDays` | Past sessions. The agent's memory is in the same folder. Old sessions go by themselves after 30 days unless you changed it | [Claude Code](https://code.claude.com/docs/en/claude-directory) |
| Codex sessions | Archive them (`archive-and-backup.md`) | Past sessions | not confirmed |
| Trash | Open it, look, empty it | Everything in it, for good | |

## Four ways the numbers mislead

- **Docker's disk image** shows its maximum size in many tools. The map counts the blocks it really uses. After a prune the space
  can take minutes to come back ([Docker Desktop for Mac](https://docs.docker.com/desktop/troubleshoot-and-support/faqs/macfaqs/)).
- **Shared files.** pnpm and uv link one file into many projects. Files with a hard link elsewhere are taken off the gain. Copies that
  share blocks on APFS cannot be told apart, so trust `df -h` before and after, not the sum.
- **Moving is not freeing.** The trash and a held folder still fill the disk.
- **Time Machine snapshots** keep removed files for a while on a Mac with Time Machine
  ([Apple](https://support.apple.com/en-us/102154)). How soon that space comes back is not confirmed here.
